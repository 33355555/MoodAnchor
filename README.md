# MoodAnchor

MoodAnchor 是基于 CYT2BL3 目标平台的腕带工程。固件从皮电、脉搏光学信号和 IMU 采集数据，在板端运行实验性压力打分，通过 BT311 蓝牙传给电脑。

## 进度（2026-11-30）

- **实板通信。** 11 月 24 日在 COM6 收到 UART0 状态日志，BT311 短测约 20 帧/秒传感器数据和 1 帧/秒电池状态，观察段内无序号丢帧。电压仍为未校准换算值。早期 IMU 一度无效，当前驱动支持 MPU6050/MPU6500 与 0x68/0x69 探测，需用最新固件复测。
- **压力算法。** C 推理核已加入 IAR 工程。当前实时路径使用皮电：按 4 Hz 输入，120 秒静息校准后累积约 36 秒特征历史，首次出分后每 5 秒更新。皮电失效时清除结果，外推分数在上位机单独标记。双路皮电/心率融合、触发与反馈随固定回放提供。
- **验证。** 主机 C 回归包含 16 个固定用例、实时皮电流程、ADC 与 FIFO 故障和 BLE 混合帧。16 个固定用例全部通过，最大分差约 1.2×10⁻⁷。最新实时版本的实板压力分数、中断耗时和独立佩戴识别指标待验证。[算法说明](algorithm/README.md)

## 运行上位机

Windows 安装 Python 3.10+ 与 Tcl/Tk。双击 `01_setup.bat` 安装依赖，再双击 `02_dashboard.bat` 打开界面。在蓝牙波形页连接 BT311，数据页可显示传感器、电池和压力状态。也可用 `04_receive_ble.bat` 查蓝牙通知，用 `05_receive_uart0.bat` 接收 115200/8N1 调试日志。

## 固件工程

1. 从原交接工程复制该版本配套的 `firmware/libraries/` 到本仓库同名位置。编译依赖 Cypress SDK 和 SEEKFREE 板级库，使用原交接包及其许可文件。
2. 在 IAR Embedded Workbench for Arm 打开 `firmware/maplepilot/iar/maplepilot.eww`，构建 Debug 或 Release。烧录前按芯片丝印核对设备选项与下载配置。
3. UART0 提供设备状态、板端回放和实时皮电进度。板端回放的验收日志应出现 `REPLAY=16/16 ERR=0 FB=6 TRIG=1`。

验证入口（Windows，主机 C 测试需要 Visual Studio C 工具链）：

```powershell
python -m unittest discover -s dashboard -p 'test_receivers.py'
python firmware/maplepilot/code/run_wearable_tests.py
```

[算法与固定向量](algorithm/README.md) · [固件架构与协议历史](docs/固件双中断改造.md) · [皮电电阻标定记录](docs/gsr_calibration_20261130.json)

## 腕带硬件设计

[硬件目录](hardware/)包含 KiCad 接线原理图、A3 UART1 转接板 PCB 与 Gerber 制造文件，以及腕带外壳的 OpenSCAD 源文件和 STL 打印件。各外壳版本见[硬件说明](hardware/README.md)。


## Android 软件模块

Android App 与 Python 本地后端位于 [software](software/README.md)，包含构建、配置及当前验证边界说明。
