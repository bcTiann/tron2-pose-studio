"""Start the local browser teach pendant for DACH TRON2A."""

import argparse
import os
import re
import signal
import sys
from pathlib import Path

from . import assets

SIDES = ("left", "right")


def load_visual_urdf(assembly: Path, vendor: Path):
    """Use measured joint frames, filling missing body meshes and fitting the OEM claws."""
    import xml.etree.ElementTree as ET
    from copy import deepcopy
    from io import BytesIO

    import yourdfpy

    def branch(tree, mount):
        joints = tree.findall("joint")
        root = tree.find(f"joint[@name='{mount}']")
        if root is None:
            raise ValueError(f"URDF 缺少夹爪安装关节 {mount}")
        selected = {root}
        links = {root.find("child").attrib["link"]}
        for _ in joints:
            downstream = {joint for joint in joints if joint.find("parent").attrib["link"] in links}
            if downstream <= selected:
                break
            selected.update(downstream)
            links.update(joint.find("child").attrib["link"] for joint in downstream)
        return [
            node for node in tree if node in selected or (node.tag == "link" and node.get("name") in links)
        ]

    assembly, vendor = assembly.resolve(strict=True), vendor.resolve(strict=True)
    model, native = ET.parse(assembly).getroot(), ET.parse(vendor).getroot()
    world_to_base = model.find("joint[@name='world_to_base']")
    if world_to_base is not None:
        model.remove(world_to_base)
        model.remove(model.find("link[@name='world']"))
    for side in SIDES if assembly != vendor else ():
        for part in branch(model, f"{side}_adapter_mount"):
            model.remove(part)
        for part in branch(native, f"grasper_base_{side[0].upper()}_Joint"):
            model.append(deepcopy(part))

    assets = vendor.parent.parent / "meshes"
    for link in model.findall("link"):
        for visual in link.findall("visual"):
            mesh = visual.find("geometry/mesh")
            if mesh is None:
                continue
            name = Path(mesh.attrib["filename"])
            local, fallback = assembly.parent / name, assets / name.name
            if assembly != vendor and local.is_file():
                mesh.set("filename", str(local))
            elif fallback.is_file():
                mesh.set("filename", str(fallback))
            elif name.parts[:2] in {("meshes", "cameras"), ("meshes", "wrist_camera_brackets")}:
                link.remove(visual)  # Retain the calibrated camera and optical frames.
            else:
                raise FileNotFoundError(f"{link.get('name')} 缺少网格：{name}")
    return yourdfpy.URDF.load(
        BytesIO(ET.tostring(model, encoding="utf-8")),
        filename_handler=yourdfpy.filename_handler_null,
        load_collision_meshes=False,
        build_collision_scene_graph=False,
    )


def parse_options(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--read-only", action="store_true", help="Read joint, TCP and gripper feedback only (default)"
    )
    modes.add_argument("--enable-motion", action="store_true", help="Enable confirmed hardware motion")
    modes.add_argument("--offline", action="store_true", help="Inspect targets without an SDK connection")
    modes.add_argument(
        "--fetch-model", action="store_true", help="Download, verify and cache the model, then exit"
    )
    parser.add_argument("--port", type=int, default=8767, help="Local UI port")
    parser.add_argument("--robot-host", help="TRON2 controller IPv4 address or hostname")
    parser.add_argument("--robot-port", type=int, default=5000, help="Controller SDK WebSocket port")
    parser.add_argument("--robot-id", help="Your controller's DACH_TRON2A_... accid")
    parser.add_argument("--model-dir", type=Path, help="Existing verified DACH_TRON2A directory")
    parser.add_argument(
        "--calibration-root", type=Path, help="Directory containing sp_vision/configs calibration data"
    )
    parser.add_argument("--bundle", type=Path, help="Matching calibration_bundle.json")
    parser.add_argument("--camera-host", help="SSH [user@]host for synchronized ROS 2 head capture")
    parser.add_argument("--initial-preview", type=Path, help="Single pose JSON with robot_accid")
    parser.add_argument("--preset-file", type=Path, help="Override the per-device preset file")
    parser.add_argument("--no-browser", action="store_true", help="Print URL without opening a browser")
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535 or not 1 <= args.robot_port <= 65535:
        parser.error("Ports must be in 1..65535.")
    if args.fetch_model:
        if args.model_dir:
            parser.error("--fetch-model installs to the default cache. Use --model-dir for existing models.")
        return args
    args.read_only = not args.enable_motion
    args.connect = not args.offline
    if args.offline:
        if args.camera_host or args.robot_host:
            parser.error("--offline cannot use a hardware host.")
        args.robot_id = args.robot_id or "offline"
    else:
        args.robot_host = args.robot_host or os.environ.get("TRON2_ROBOT_HOST")
        args.robot_id = args.robot_id or os.environ.get("TRON2_ROBOT_ID")
        if sys.stdin.isatty():
            args.robot_host = args.robot_host or input("控制器 IP / Controller IP: ").strip()
            args.robot_id = args.robot_id or input("设备编号 / Controller accid (DACH_TRON2A_...): ").strip()
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", args.robot_host or ""):
            parser.error("Provide --robot-host with the SDK controller's IP or hostname.")
    if not (args.offline and args.robot_id == "offline") and not re.fullmatch(
        r"DACH_TRON2A_[A-Za-z0-9_-]+", args.robot_id or ""
    ):
        parser.error("Provide --robot-id DACH_TRON2A_... matching this controller.")
    if bool(args.calibration_root) != bool(args.bundle):
        parser.error("Use --calibration-root and --bundle together.")
    if args.camera_host and (
        not args.bundle or not re.fullmatch(r"(?:[\w.]+@)?[\w][\w.-]*", args.camera_host)
    ):
        parser.error("--camera-host needs [user@]host and the device calibration options.")
    default_file = Path.home() / ".config" / "tron2-pose-studio" / f"{args.robot_id}.json"
    args.preset_file = (args.preset_file or default_file).expanduser()
    return args


def models(args):
    from types import SimpleNamespace

    from .calibration import Tron2Calibration

    directory = args.model_dir.expanduser() if args.model_dir else assets.CACHE
    print(f"Verifying DACH_TRON2A model · {directory}", flush=True)
    vendor, args.collision_xml = assets.full_model(directory, fetch=args.model_dir is None)
    assembly = vendor
    calibration = SimpleNamespace(base_link="base_Link", provenance={"urdf": {"path": str(vendor)}})
    camera = None
    if args.bundle:
        root = args.calibration_root.expanduser().resolve(strict=True)
        calibration = Tron2Calibration(args.bundle, root)
        if calibration.provenance["robot_accid"] != args.robot_id or calibration.base_link != "base_Link":
            raise ValueError("Calibration robot ID or base frame does not match.")
        assembly = Path(calibration.provenance["urdf"]["path"])
        if args.camera_host:
            camera = root / "sp_vision/configs/head_config.json"
    return calibration, load_visual_urdf(assembly, vendor), camera


def main():
    args = parse_options()
    try:
        if args.fetch_model:
            assets.full_model(assets.CACHE, fetch=True)
            print(f"Verified {assets.CACHE}")
            return
        calibration, urdf, camera = models(args)
    except (ValueError, OSError, ImportError, KeyError) as exc:
        raise SystemExit(f"TRON2 setup failed: {exc}") from exc

    import viser

    server = viser.ViserServer(host="127.0.0.1", port=args.port, label="TRON2 Pose Studio")
    studio = None
    try:
        if server.get_port() != args.port:
            raise SystemExit(f"Port {args.port} busy. Set --port to another local port.")
        from .studio import Studio

        studio = Studio(server, args, calibration, urdf, camera)
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: studio.stop.set())
        studio.start()
        url = f"http://127.0.0.1:{server.get_port()}/"
        mode = "OFFLINE" if args.offline else "READ ONLY" if args.read_only else "HARDWARE CONTROL"
        print(f"{args.robot_id} · {mode} · {url}", flush=True)
        if not args.no_browser:
            import webbrowser

            webbrowser.open(url)
        studio.stop.wait()
    finally:
        if studio is not None:
            studio.close()
        server.stop()


if __name__ == "__main__":
    main()
