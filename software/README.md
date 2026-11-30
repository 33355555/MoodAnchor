# MoodAnchor 软件模块

本目录为 Android App 与 Python 本地后端，独立于仓库现有算法、仪表盘、固件和硬件目录。

## 目录
- `AndroidApp/`：Kotlin Android 工程、XML/原创资源、Gradle Wrapper。
- `backend/`：Python 标准库后端、Coze 双 Bot 路由、临时会话、遗留历史/记忆兼容接口与测试。

## Android 构建
JDK 21、Android SDK 35、Gradle Wrapper 8.9。设置 `JAVA_HOME`、`ANDROID_HOME`（或自行创建本机 `local.properties`，禁止提交）：
```powershell
cd software/AndroidApp
.\gradlew.bat assembleDebug -PMOODANCHOR_ENV=CLOUD
# 本地模拟器开发：
.\gradlew.bat assembleDebug -PMOODANCHOR_ENV=LOCAL
.\gradlew.bat testDebugUnitTest
```
Linux/macOS 使用 `bash gradlew`。APK 输出 `app/build/outputs/apk/debug/app-debug.apk`。现有 Android 单元测试目录为空，任务可能为 NO-SOURCE，不能当作运行了单元测试。

## 当前实际功能与边界
- 开放小猫 `cat`、能天使 `ark_exusiai`；选择持久化，首页与聊天头像同步。其余角色暂隐藏，代码保留。
- **素材说明**：游戏立绘的再分发授权尚未确认，本仓库不包含阿米娅、德克萨斯和能天使的第三方PNG，角色以明确标注的临时文字头像显示；路由功能保留。原招财猫与原创占位资源保留。正式素材需团队确认权限后单独添加，不要给现有素材套用未经确认的开源许可。
- 当前聊天只作临时会话，不提供历史列表或自动长期记忆入口。用户主动保存的情绪笔记位于手机内部 SQLite；正文使用 AndroidKeyStore/AES-GCM，日期元数据明文。系统标准备份/迁移已排除，卸载或密钥丢失可能无法恢复。笔记不自动上传。
- BLE 扫描/连接、事件与耳机音频代码保留；具体固件协议、真机检测和耳机路由仍需与硬件联合验证，不将模拟事件当作硬件成功。

## 腾讯云双函数通信
CLOUD 为默认编译模式。`BackendEnvironment.kt` 映射两个公开函数URL，`POST /chat`，JSON包含 `message`、`provider=coze`、匿名且按会话/角色隔离的 `client_id`、`role_id`、`new_conversation`，续聊发送 `conversation_id`。解析 `reply`、`provider`、`conversation_id`、`bot_id`。Coze Token仅留服务端。
聊天页“云端访问”可手动填写临时测试访问码，使用 `Authorization: Bearer ...`；不写磁盘或APK，进程结束/客户端两小时期限后失效。服务器关闭校验时可留空；客户端失败不会回退本地，也不盲目重试POST。
当前函数协议来自团队提供的 `server.py`。无有效测试码时已实际验证过401。最近无访问码测试：默认函数返回上游模型失败502，能天使仍401；**不能认定两个云端Bot已完成稳定联调**。需要函数负责人核对实际版本/环境变量、有效客户端认证及模型端日志。共享访问码不是正式用户认证方案。
Coze 服务端 `auto_save_history=True` 仍可能保存上下文；App不保存聊天不代表云端数据全部删除。须团队确认留存与日志规则。未在本次提交中部署或修改云函数生产环境。

## Python 本地后端
Python3.10+，当前仅标准库：
```powershell
cd software/backend
python -m unittest discover -v
python coze_local_backend.py --interactive
# Windows也可双击start.cmd
```
设置现有 `COZE_API_TOKEN`（或启动时隐藏输入），不要写到源码；`COZE_BOT_ID`/`COZE_MEMORY_BOT_ID`仅为遗留提取用途，不统一控制角色聊天。`bot_routes.json` 配置非敏感Bot ID，`COZE_BOT_DEFAULT`、`COZE_BOT_EXUSIAI`可覆盖。缺失或错误配置明确失败。
LOCAL App使用 `http://10.0.2.2:6006`，发送前检查 `ephemeral_chat`。新版临时请求在内存中维护按用户/会话/角色/Bot隔离的Coze会话，不写聊天/记忆数据库。Windows启动脚本可用SDK ADB reverse作本地历史GET兼容路径；SDK安装位置不同须自行调整脚本，不提交个人配置。
遗留历史与长期记忆API保留以避免破坏旧数据；旧客户端仍可能使用这些持久接口，当前新App不调用。数据目录启动时自动创建，仓库不包含数据库。不得为排错清库。
Docker/Compose/Caddy为小规模部署配置准备，需服务器、域名、认证与持久化审核；不能视为已上线。`cloud_backend.py` 是HTTP服务认证适配器，不可直接冒充SCF handler。

## 验证与待办
后端使用临时数据库和FakeCoze的回归，不能替代真实模型人格、线上认证、跨地区网络或真机验证。`verify_dual_bot_live.py`、`evaluate_personas.py`只在明确配置真实凭据后运行，输出应私密保留。
待办：正式用户/短期令牌认证、双函数稳定性与云端留存策略、硬件联合验证、用户确认后的记录邀请提示词、授权正式素材。后续个性化提醒/IP人格优化保留在开发计划。

## 提交约束
不提交 `.env`、Token/访问码、用户SQLite、签名私钥、`local.properties`、APK/ZIP、构建缓存或测试私人输出。`.env.example`仅为配置结构，填写后不要提交。分享测试结果前移除原始聊天与标识。
