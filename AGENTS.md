# TRON2 Pose Studio 配置与开发

在仓库根目录用 Bash 或 Zsh 执行以下命令。

## 接入 DACH TRON2A

1. 用 `uv --version` 检查环境。缺少时按 [uv 安装指南](https://docs.astral.sh/uv/getting-started/installation/) 安装，macOS 可用 `brew install uv`。
2. 运行 `uv run --locked tron2-pose-studio --fetch-model`。无法访问 GitHub 时，在联网电脑执行这一步，将打印出的整个模型目录复制到目标机，启动时加 `--model-dir /path/to/DACH_TRON2A`。只预览模型可加 `--offline`。
3. 询问用户控制器 IP 和完整设备编号，用实际值替换下方占位符，在同一终端启动。

```bash
export TRON2_ROBOT_HOST='CONTROLLER_IP'
export TRON2_ROBOT_ID='DACH_TRON2A_XXX'
uv run --locked tron2-pose-studio
```

4. 打开 [本地页面](http://127.0.0.1:8767/)，默认只读。确认显示「16 轴已同步」，点击「将蓝色目标对齐真机」核对 TCP。用户确认需要运动后，按 Ctrl+C 退出，再运行 `uv run --locked tron2-pose-studio --enable-motion`，保留自定义端口和模型参数。

## 排障速查

| 现象 | 操作 |
| --- | --- |
| 无反馈 | 检查「连接 SDK」、IP、设备编号和控制器服务。SDK 默认端口为 5000，可用 `--robot-port` 指定。 |
| 页面端口被占用 | 加 `--port 8768`，访问 http://127.0.0.1:8768/。 |
| 本地模型找不到 | `--model-dir` 指向直接包含 `urdf/`、`xml/`、`meshes/` 的目录。 |
| 找不到预设 | 按设备编号查看 `~/.config/tron2-pose-studio/<设备编号>.json`，或检查 `--preset-file`。 |

## 可选头相机

沿用上面的设备变量。配置 SSH 公钥登录并核对主机密钥，确认远端 ROS 2 环境有 `rclpy` 和 `sensor_msgs`。用同一设备的[标定数据](docs/hardware.md)启动，`--extra camera` 会安装相机依赖。

```bash
uv run --locked --extra camera tron2-pose-studio \
  --calibration-root /path/to/tron2_camera_calibration \
  --bundle /path/to/calibration_bundle.json \
  --camera-host USER@CAMERA_HOST
```

在标定目录的 `sp_vision/configs/head_config.json` 中检查 `capture` 下的 `ros_setup`、`ros_domain_id`、`color_topic` 和 `joint_topic`。默认话题为 `/camera/top/color/image_raw/compressed` 和 `/joint_states`。自定义密钥用 `ssh_identity_file` 指定。

## 开发

`src/tron2_pose_studio/` 中，`cli.py` 和 `assets.py` 负责启动与模型，`studio.py` 和 `client.py` 负责界面与 SDK，`tcp.py`、`ik.py` 和 `self_collision.py` 负责位姿与碰撞检查，`prepare.py` 和 `presets.py` 管理路径与预设，`camera.py`、`ros_snapshot.py`、`calibration.py` 和 `projection.py` 负责采集与投影。

预下载模型后运行全量测试和构建，无需连接机器人。

```bash
uv run --locked --extra camera python -m unittest discover -s tests
uv build
```

不要将真机配置、标定数据、模型或打包产物提交到 Git。
