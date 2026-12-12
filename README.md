# TRON2 Pose Studio

让 AI 助手帮你配置时，直接告诉它「请先阅读 [AGENTS.md](AGENTS.md)，帮我连接 TRON2。」

为 LimX **DACH TRON2A 双臂夹爪版**制作的浏览器示教器。连接控制器后，实心模型跟随真机，蓝色模型显示你正在编辑的目标。支持左右臂 TCP 输入与拖拽、关节调节、头部、双夹爪、Prepare、停车、多段预设和头相机 TCP 标注。

Independent browser teach pendant for DACH TRON2A hardware. [English quick start](docs/quickstart.en.md) · [接入与验收](docs/hardware.md) · [来源与许可](NOTICE.md)

**v0.1.0 已在一台 DACH TRON2A 上完成控制验收。** 适配范围是 DACH_TRON2A、标准双夹爪和兼容的控制器 WebSocket 协议。其他 TRON2 机型、末端工具和固件组合未经验证。详见[验收记录与范围](docs/hardware.md#v010-验收记录)。

![左右 TCP 标记、工具抓取点、左臂 IK 蓝色目标与中英双语关节](docs/studio.png)

图中为断开设备时的姿态预览。连接真机后底图显示实际反馈。截图中的角度只用于说明界面。

## 连接你的 TRON2

准备一台能访问控制器的电脑，确认控制器 IP、设备编号 accid 和控制器服务端口。设备编号应取自你自己的控制器配置。基本示教无需 CaP-X、ROS、相机标定、GPU 或大模型服务。

1. 安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，从 [Releases](https://github.com/bcTiann/tron2-pose-studio/releases/latest) 下载源码 ZIP，解压并进入包含 `pyproject.toml` 的目录。
2. 运行下面的命令。在终端输入控制器 IP 和完整设备编号，如 `DACH_TRON2A_XXX`，请把 XXX 替换为实际编号。

```bash
uv run --locked tron2-pose-studio
```

可将 IP 和设备编号分别设为环境变量 `TRON2_ROBOT_HOST` 和 `TRON2_ROBOT_ID`，省去每次输入。

3. 程序会从 LimX 官方仓库获取约 53 MiB 模型并校验文件，浏览器自动打开 [本地示教器](http://127.0.0.1:8767/)。确认页面显示「只读」和正确设备编号，检查双臂、头部与夹爪反馈。若没有显示连接成功，请先排查[网络与协议](docs/hardware.md)。
4. 点击「将蓝色目标对齐真机」，选手臂，修改位置或姿态，点击「求解 IK」。检查目标、误差和关节角。只读模式可以调姿和保存预设。
5. 需要真机运动时，先看[下发前检查](docs/hardware.md)。在终端按 Ctrl+C 结束只读会话，使用下列命令重新启动。确认设备和环境后，再在页面选择执行并核对弹窗。

```bash
uv run --locked tron2-pose-studio --enable-motion
```

开启控制模式不会自动执行动作。应用只监听本机 127.0.0.1。请使用可信的本地浏览器与隔离的机器人网络，勿公网暴露、转发或多人共用控制页面。点击「停止后续段」可取消尚未发出的指令。关闭或刷新最后一个页面也会断开 SDK 并取消剩余段。已发出的动作仍可能执行，软件按钮无法替代急停。

## 如何输入末端位姿

全部位置使用 `base_Link` 坐标系，单位为米。方向与位置一起切换，建议先选参考点再输入。支持空格或逗号分隔。

| 参考点 | 位置 | 姿态 |
| --- | --- | --- |
| SDK TCP | 原厂工具中心点 | 单位四元数 W X Y Z，标量在前 |
| 工具前移 42 mm (PYR) | 沿 SDK 局部 −Z 前移 0.042 m | Pitch, Yaw, Roll，单位为度 |
| 工具前移 30 mm (PYR) | 沿 SDK 局部 −Z 前移 0.030 m | Pitch, Yaw, Roll，单位为度 |

这两种工具参考点兼容 CaP-X 中的 Fast-RUA 抓取约定。工具的 +X 对应 SDK 的 −Z，+Y 保持一致。工具旋转按 Rz(yaw) Ry(pitch) Rx(roll) 组合。使用 RUA 任务指令时，选择该任务实际采用的抓取偏移。求解失败保留上一组蓝色预览，修改输入后请重新求解。

## 常用操作

- 左侧单臂 MoveJ 会把目标臂的 7 轴解与下发前另一臂的实测值合并。双臂 MoveJ 会使用整组蓝色目标。两种操作都按关节插值。
- 右侧单独控制头部、双夹爪或全部部位。全部下发按双臂、头部、夹爪的顺序执行。双臂多段路径只下发手臂关节。Prepare 与停车根据当前关节和 TCP 选段。
- 在「姿态与多段预设」里保存蓝色目标或实测姿态。预设按设备编号存放在 `~/.config/tron2-pose-studio/`。同名保存会替换已有条目。
- [头相机与标定](docs/hardware.md)需要为当前设备单独配置。没有相机也能使用完整的手臂、头部和夹爪控制。
- 用 `uv run --locked tron2-pose-studio --help` 查看所有参数。运行完整测试前先执行 `uv run --locked tron2-pose-studio --fetch-model`，再执行 `uv run --locked --extra camera python -m unittest discover -s tests`。测试无需连接控制器。
