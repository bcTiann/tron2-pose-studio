# TRON2 Pose Studio for DACH TRON2A

Ask your AI assistant to read [AGENTS.md](../AGENTS.md) and set up your TRON2 connection.

This community tool targets the physical DACH TRON2A dual-arm platform with the standard grippers and a compatible controller WebSocket service. Version 0.1.0 was tested on one robot, including grippers, head yaw, a single wrist, OpenPI Prepare and return to park. Live camera capture remains unverified. The controls use Chinese labels with English joint names.

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), extract the source archive, and run the following command in the project root.

```bash
uv run --locked tron2-pose-studio --read-only
```

Enter your controller IP and full accid at the prompts. The SDK port defaults to 5000. The app verifies and caches the pinned LimX model on first use and opens http://127.0.0.1:8767/. For noninteractive startup supply `--robot-host` and `--robot-id`. Use `--fetch-model` to prefetch the model on a connected computer and `--model-dir` to point to a local copy. No camera setup is needed for joint or TCP control.

Check the robot identity, measured joints, grippers and TCPs before enabling motion. Align the blue preview to the robot, select an arm and enter XYZ in metres in base_Link. SDK orientation is a unit WXYZ quaternion. The optional offset tool frame uses pitch, yaw, roll in degrees and a grasp point 30 or 42 mm along local SDK −Z. Solve IK and review the blue pose and residuals.

Stop the read-only process, then launch with `--enable-motion` for confirmed commands. Follow the vendor's operating procedures, keep emergency stop available, verify the complete swept volume and use a trusted local browser and isolated control network. MoveJ interpolates joints. Sampled robot self-collision checks do not include the table, other objects or people. The red Stop sequence button cancels pending steps. Closing or refreshing the last page disconnects the SDK and cancels pending steps. Commands already sent may still execute. Use hardware emergency stop when required. Never expose the UI or share the control session.

The [hardware guide](hardware.md) includes optional camera setup, per-device presets and the verification checklist. Use only a trusted, matching calibration checkout. The loader reads JSON and URDF data. The optional snapshot feature runs the bundled ROS 2 subscriber over SSH on your camera host.
