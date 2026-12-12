"""WebSocket client for the LimX TRON2 controller protocol."""

from __future__ import annotations

import json
import math
import re
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
import websocket

# Official 16-axis wire order (NOTE: head_pitch is 14, head_yaw is 15)
PROTOCOL_JOINT_NAMES: tuple[str, ...] = (
    "proximal_pitch_L_Joint",
    "proximal_roll_L_Joint",
    "proximal_yaw_L_Joint",
    "elbow_L_Joint",
    "wrist_yaw_L_Joint",
    "wrist_pitch_L_Joint",
    "wrist_roll_L_Joint",
    "proximal_pitch_R_Joint",
    "proximal_roll_R_Joint",
    "proximal_yaw_R_Joint",
    "elbow_R_Joint",
    "wrist_yaw_R_Joint",
    "wrist_pitch_R_Joint",
    "wrist_roll_R_Joint",
    "head_pitch_Joint",
    "head_yaw_Joint",
)


class Tron2MotionRejection(RuntimeError):
    """The controller returned a valid response declining a motion."""

    def __init__(self, motion: str, response: dict[str, Any]) -> None:
        self.response = response
        super().__init__(f"{motion} rejected by controller: {response}")


class Tron2JointLimitRejection(Tron2MotionRejection):
    """A declined motion whose response identifies a joint position limit."""

    def __init__(
        self,
        motion: str,
        response: dict[str, Any],
        *,
        joint_index: int | None = None,
        planned_point: str | None = None,
    ) -> None:
        super().__init__(motion, response)
        self.joint_index = joint_index
        self.planned_point = planned_point


_MOVE_J_POSITION_LIMIT = re.compile(r"(?:WARN:\s*)?moveJ joint\[(?P<joint>\d+)\] out of range", re.IGNORECASE)


def _raise_if_motion_rejected(
    motion: str,
    data: dict[str, Any],
    position_limit_message: re.Pattern[str] | None = None,
) -> None:
    result = data.get("result")
    if result == "success":
        return
    message = data.get("message")
    if not (isinstance(result, str) and result and isinstance(message, str) and message):
        raise RuntimeError(f"Invalid {motion} response from controller: {data}")
    limit = position_limit_message.fullmatch(message.strip()) if position_limit_message is not None else None
    if limit is not None:
        raise Tron2JointLimitRejection(
            motion, data, joint_index=int(limit["joint"]), planned_point=limit.groupdict().get("point")
        )
    raise Tron2MotionRejection(motion, data)


@dataclass
class Tron2MovePose:
    left_pos: np.ndarray  # (3,) in base_Link frame (meters)
    left_quat: np.ndarray  # (4,) wxyz
    right_pos: np.ndarray  # (3,) in base_Link frame (meters)
    right_quat: np.ndarray  # (4,) wxyz


class Tron2OfficialClient:
    """Thread-safe WebSocket client for LimX Tron2_controller (ws://host:5000)."""

    def __init__(
        self,
        host: str,
        port: int,
        accid: str,
        timeout_sec: float = 5.0,
    ) -> None:
        self.url = f"ws://{host}:{port}"
        self.accid = accid
        self.timeout_sec = timeout_sec

        self._ws: websocket.WebSocket | None = None
        self._recv_thread: threading.Thread | None = None
        self._closed = threading.Event()
        self._cond = threading.Condition()
        self._send_lock = threading.Lock()
        self._pending_requests: set[str] = set()
        self._responses: dict[str, dict[str, Any]] = {}

    def connect(self) -> None:
        self._ws = websocket.create_connection(self.url, timeout=self.timeout_sec)
        self._closed.clear()
        self._recv_thread = threading.Thread(target=self._recv_loop, daemon=True)
        self._recv_thread.start()

    def close(self) -> None:
        self._closed.set()
        if self._ws is not None:
            try:
                self._ws.close()
            except Exception:
                pass
            self._ws = None
        if self._recv_thread is not None and self._recv_thread.is_alive():
            self._recv_thread.join(timeout=1.0)

    def _recv_loop(self) -> None:
        ws = self._ws
        while ws is not None and self._ws is ws and not self._closed.is_set():
            try:
                raw = ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except Exception:
                break
            if not raw:
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(msg, dict) or msg.get("accid") not in (None, "", self.accid):
                continue
            title = str(msg.get("title", ""))
            guid = msg.get("guid")
            with self._cond:
                if title.startswith("response_") and isinstance(guid, str) and guid in self._pending_requests:
                    self._responses[guid] = msg
                    self._cond.notify_all()

    def _send_request(self, title: str, data: dict[str, Any] | None, guid: str) -> None:
        payload = {
            "accid": self.accid,
            "title": title,
            "timestamp": int(time.time() * 1000),
            "guid": guid,
            "data": data or {},
        }
        with self._send_lock:
            ws = self._ws
            if ws is None or self._closed.is_set():
                raise RuntimeError("Tron2OfficialClient is not connected.")
            ws.send(json.dumps(payload, ensure_ascii=False))

    def request(
        self, title: str, data: dict[str, Any] | None = None, timeout_sec: float | None = None
    ) -> dict[str, Any]:
        if self._ws is None:
            raise RuntimeError("Tron2OfficialClient is not connected.")
        if not title.startswith("request_"):
            raise ValueError(f"Expected title starting with 'request_', got: {title}")

        guid = str(uuid.uuid4())
        expected_title = "response_" + title[len("request_") :]
        with self._cond:
            self._pending_requests.add(guid)
        try:
            self._send_request(title, data, guid)
            deadline = time.perf_counter() + (timeout_sec or self.timeout_sec)
            with self._cond:
                while time.perf_counter() < deadline:
                    resp = self._responses.get(guid)
                    if resp is not None and resp.get("title") == expected_title:
                        return resp
                    rem = max(0.0, deadline - time.perf_counter())
                    self._cond.wait(timeout=min(0.05, rem))
        finally:
            with self._cond:
                self._pending_requests.discard(guid)
                self._responses.pop(guid, None)
        raise TimeoutError(f"Timed out waiting for {expected_title} (guid={guid})")

    def get_joint_state(self) -> np.ndarray:
        """Return current 16-axis joint angles (rad) in PROTOCOL_JOINT_NAMES order."""
        resp = self.request("request_get_joint_state", {})
        data = resp.get("data", {})
        q = data.get("q", [])
        if np.shape(q) != (16,) or not np.isfinite(np.asarray(q, dtype=float)).all():
            raise RuntimeError("Expected 16 finite joint values")
        return np.asarray(q, dtype=np.float64)

    def get_move_pose(self) -> Tron2MovePose:
        """Return current dual-arm TCP poses in base_Link frame."""
        resp = self.request("request_get_move_pose", {})
        data = resp.get("data", {})
        pose = Tron2MovePose(
            left_pos=np.asarray(data["left_position"], dtype=np.float64),
            left_quat=np.asarray(data["left_quat"], dtype=np.float64),
            right_pos=np.asarray(data["right_position"], dtype=np.float64),
            right_quat=np.asarray(data["right_quat"], dtype=np.float64),
        )

        for pos, quat in ((pose.left_pos, pose.left_quat), (pose.right_pos, pose.right_quat)):
            if (
                pos.shape != (3,)
                or quat.shape != (4,)
                or not np.isfinite(pos).all()
                or not np.isclose(np.linalg.norm(quat), 1, atol=1e-3)
            ):
                raise ValueError("Expected finite TCP positions and unit quaternions")
        return pose

    def get_gripper_state(self) -> dict[str, Any]:
        """Return the controller's actual left and right claw feedback."""
        data = self.request("request_get_limx_2fclaw_state")["data"]
        if data.get("result") != "success":
            raise RuntimeError(f"Gripper feedback rejected by controller: {data}")
        return data

    def set_gripper(self, side: str, opening: int, speed: int = 50) -> dict[str, Any]:
        """Send one OEM claw command in native opening and speed units (0–100)."""
        if side not in {"left", "right"}:
            raise ValueError("Expected the left or right gripper.")
        return self._set_gripper_openings({side: opening}, speed)

    def set_grippers(self, left_opening: int, right_opening: int, speed: int = 50) -> dict[str, Any]:
        """Send both OEM claw targets in one controller request."""
        return self._set_gripper_openings({"left": left_opening, "right": right_opening}, speed)

    def _set_gripper_openings(self, openings: dict[str, int], speed: int) -> dict[str, Any]:
        if any(type(v) is not int or not 0 <= v <= 100 for v in (*openings.values(), speed)):
            raise ValueError("Expected integer gripper commands in 0..100")
        targets = {}
        for side, opening in openings.items():
            targets.update({f"{side}_opening": opening, f"{side}_speed": speed, f"{side}_force": 50})
        data = self.request("request_set_limx_2fclaw_cmd", targets)["data"]
        if data.get("result") != "success" or data.get("success") is False:
            raise Tron2MotionRejection("Gripper", data)
        return data

    def move_j(self, arm_q14: list[float] | np.ndarray, duration_sec: float = 2.5) -> dict[str, Any]:
        """Send official MoveJ (14 arm joints in rad) and return server response data."""
        joint = [float(x) for x in arm_q14]
        if len(joint) != 14:
            raise ValueError(f"MoveJ expects 14 arm joints, got {len(joint)}")
        if not all(map(math.isfinite, joint)) or not math.isfinite(duration_sec) or duration_sec <= 0:
            raise ValueError("Expected finite angles and a positive duration")
        resp = self.request("request_movej", {"time": float(duration_sec), "joint": joint})
        data = resp.get("data", {})
        _raise_if_motion_rejected("MoveJ", data, _MOVE_J_POSITION_LIMIT)
        return data

    def move_h(self, head_q2: list[float] | np.ndarray, duration_sec: float = 2.5) -> dict[str, Any]:
        """Move the head in pitch/yaw wire order and keep the controller in position hold."""
        joint = [float(value) for value in head_q2]
        duration = float(duration_sec)
        if len(joint) != 2 or not all(math.isfinite(value) for value in joint):
            raise ValueError("MoveH expects two finite joint angles in pitch/yaw order")
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("MoveH expects a finite positive duration")
        response = self.request("request_moveh", {"time": duration, "joint": joint})
        data = response.get("data", {})
        _raise_if_motion_rejected("MoveH", data)
        return data
