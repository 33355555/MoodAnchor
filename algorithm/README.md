# 压力识别

应用直接编译 [推理核](../firmware/maplepilot/code/wa_deploy.c)、[权重](../firmware/maplepilot/code/wa_weights.h) 和 [固定向量](../firmware/maplepilot/code/wa_vectors.h)。[实时皮电](../firmware/maplepilot/code/wearable_stress.c) 在主循环处理，和 [BLE 发送](../firmware/maplepilot/code/wearable_stream.c) 共用状态。压力帧长 20 字节，类型 3，携带数据有效性、外推、校准进度、分数和实际出分时刻。

实时分数属于工程联调输出。默认使用替换后的 GSR 模块及其标定常数；超出电阻标定范围时标记外推。脱落或断采使旧分数失效。当前实时路径仅使用皮电，心率融合、触发和反馈由固定回放检查。

`wa_board_replay.c` 和 `wa_board_replay.ld` 是独立的 SRAM 回放源码，所需头文件在固件源码目录，常规 IAR 工程使用自己的 `wearable_replay.c` 入口。[原导出记录](manifest.json) 留存构建地址、历史产物摘要和对照结果，[ARM 模拟器记录](arm_emulation.json) 给出 16 个用例的结果。常规实板验证以当前固件的 UART0 输出为准。

固定向量来自公开的 [Wearable Device Dataset from Induced Stress and Structured Exercise Sessions，v1.0.1](https://physionet.org/content/wearable-device-dataset/1.0.1/) 的去身份特征窗口。数据库采用 [ODC-By 许可](ITBA-ODC-BY.txt)。本项目提供推理权重和用于验证的特征向量。
