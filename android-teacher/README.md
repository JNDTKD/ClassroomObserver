# 课堂观察助手 · Android 教师端（0.3.0 正式版）

> 版本：`0.3.0-teacher`（**发布签名正式版**，非 debug）
> 许可：**MIT License**，见根目录 `LICENSE`。
> 定位：**局域网教师控制端**。视觉识别仍在 Windows 宿主上运行，Android 不加载 MediaPipe/YOLOX，不做端侧识别。
> 宿主对应版本：课堂观察助手 `0.1.9-rc1`（`/api/v1/*`；含 `POST /pairing` 与 `/auth/pair`）。

## 交付文件

- `dist/ClassroomObserver-Teacher-0.3.0.apk`：301,036 字节；SHA256 `e63f5cddd3b08a613448199e83edbb964ba4b02b0da481a0a061f5f5e6884842`
- 开源 Android 源码包：`ClassroomObserver-Android-Source-0.3.0.zip`（完整工程、文档和截图；**不含发布签名密钥**、本机 SDK 路径/构建缓存/local.properties）
- 截图：`android-teacher/docs/screenshots/`

> **发布签名密钥**：维护者用于签名 0.3.0 正式 APK 的私钥（证书 SHA256 `AE:76:59:E4:30:90:26:83:D3:45:FF:3F:75:21:A4:7F:18:B1:40:1B:4A:AE:72:1B:29:01:BF:ED:EE:FC:1A:E6`）不随开源源码公开。开源构建请复制 `signing.properties.example` 为自己的 `signing.properties`，并用 `keytool` 生成自己的 key。没有被维护者私钥覆盖升级需求时，也可以构建 unsigned release。

## 已实现功能

- 连接 Windows 教师主机（IP/端口；模拟器用 `10.0.2.2:8765`；真机填教室 PC 局域网 IP）
- **二维码教师配对**：扫描电脑端右上角“手机配对”生成的二维码，自动填入主机/端口/配对码并换教师 token
- **手动配对码兜底**：扫码失败时输入二维码下方 8 位配对码；输入框禁用联想/自动分词并自动转大写
- 管理员密码登录 / 邀请码登录（`teacher` 角色）
- 配对码一次性、5 分钟有效；旧码在新二维码生成时自动失效；token 绑定手机 IP
- 首次登录/配对安全提醒并调用 `/api/v1/auth/ack-notice`
- 只保存 token，**不保存密码**；停止 App 后重新打开自动恢复登录（同一 IP）
- 2 秒轮询 `/api/v1/state`；1 秒刷新 `/api/v1/live.jpg`
- 标注画面 / 干净画面切换；点击画面切换 300dp/560dp 高度
- 已确认事件可点「查看确认快照」（打码后的宿主确认快照）
- 开始观察 / 停止观察
- 暂停提醒 / 恢复提醒
- 事件列表：标题、座位、状态、时长、置信度
- 事件审核：确认 / 误报 / 忽略
- `admin` 与 `teacher` 角色均支持上述观察和审核操作
- 仅校园内网 HTTP；`network_security_config` 允许明文本地连接
- 品牌化 UI：蓝色渐变页头、圆角卡片、状态色、主/次/描边按钮
- 应用图标：A 方案「开卷 + 琥珀书签」；无眼睛/无小点/无文字；Android 使用 adaptive icon（渐变背景 + 透明前景），并保留全出血 legacy 图标，避免白边和歪斜
- 相机扫码：平台 Camera + ZXing core 3.5.3，不依赖 Play Services；首次使用申请 CAMERA 权限
- 正式发布签名（APK Signature Scheme v2）；版本 `0.3.0-teacher` / versionCode 5

## 截图

- 登录页（含扫码/手动配对入口）：[docs/screenshots/teacher_qr_login.png](docs/screenshots/teacher_qr_login.png)
- 相机扫码页：[docs/screenshots/teacher_qr_scan.png](docs/screenshots/teacher_qr_scan.png)
- 配对成功后的仪表盘：[docs/screenshots/teacher_qr_dashboard.png](docs/screenshots/teacher_qr_dashboard.png)
- 登录页（旧版）：[docs/screenshots/teacher_login.png](docs/screenshots/teacher_login.png)
- 事件待审核：[docs/screenshots/teacher_event.png](docs/screenshots/teacher_event.png)
- 教师端仪表盘：[docs/screenshots/teacher_dashboard.png](docs/screenshots/teacher_dashboard.png)
- 启动器图标：[docs/screenshots/teacher_launcher.png](docs/screenshots/teacher_launcher.png)
- 确认快照：[docs/screenshots/teacher_snapshot.png](docs/screenshots/teacher_snapshot.png)

## 工程信息

- 应用 ID：`com.classroomobserver.teacher`
- 语言：Java 17 + Android SDK；第三方仅 ZXing core 3.5.3（MIT/Apache 2.0，用于二维码解码）
- minSdk：26（Android 8.0）
- targetSdk / compileSdk：35
- 构建：Gradle 8.10.2 + Android Gradle Plugin 8.7.3
- 源码：`app/src/main/java/com/classroomobserver/teacher/MainActivity.java`、`QrScanActivity.java`
- 下载依赖：ZXing core（Gradle 会在首次构建时从 Maven Central 拉取）
- 签名配置模板：`signing.properties.example`；实际 `signing.properties` 和 keystore 被 `.gitignore` 排除，不随源码发布
- 最小 SDK 组件：platform-tools、platforms;android-35、build-tools;35.0.0、emulator、system-images;android-35;google_apis;x86_64

## 本机安装的安卓模拟环境

为避免管理员安装程序，本机采用官方 Android 命令行工具 + Android Emulator（不是第三方模拟器）：

- 命令行工具：`commandlinetools-win-13114758_latest.zip`（sdkmanager 19.0）
- SDK 路径：`%LOCALAPPDATA%\Android\Sdk`
- 模拟器：37.3.10，WHPX 可用（`emulator-check accel`）
- AVD：`Teacher_API35`（medium_tablet，API 35 Google APIs x86_64）
- JDK：`C:\Program Files\Java\jdk-17.0.21.1`
- Gradle：`%USERPROFILE%\Downloads\gradle-8.10.2`

### 启动模拟器

```powershell
$sdk="%LOCALAPPDATA%\Android\Sdk"
& "$sdk\emulator\emulator.exe" -avd Teacher_API35 -no-snapshot-load -no-boot-anim
# 等 adb 设备启动
& "$sdk\platform-tools\adb.exe" wait-for-device
& "$sdk\platform-tools\adb.exe" shell getprop sys.boot_completed   # 1
```

### 构建、安装

```powershell
$proj="<repo>\android-teacher"
cd $proj
.\gradlew.bat :app:assembleRelease --no-daemon
& "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" install -r .\app\build\outputs\apk\release\app-release.apk
& "%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe" shell am start -n com.classroomobserver.teacher/.MainActivity
```

调试构建也可用 `:app:assembleDebug`。没有 `signing.properties` 时，`:app:assembleRelease` 会生成 `app/build/outputs/apk/release/app-release-unsigned.apk`；需要安装/分发时请按 `signing.properties.example` 提供自己的签名。有签名配置时输出为 `app-release.apk`。

若 `local.properties` 中的 SDK 路径不存在，请改成自己的 SDK 路径。

## 已做的端到端验证（2026-12-31，Windows 11 / API 35 模拟器）

宿主：`ClassroomObserver 0.1.9-rc1`，`192.0.2.100:8765`；历史列表含 1h 的 V2 26 座验证。

| 项目 | 结果 |
|---|---|
| 模拟器到宿主网络 `10.0.2.2:8765` | 可访问 |
| 管理员登录（演示管理员） | 成功，弹出首次安全提醒，确认后 ack |
| 自动登录 | 强制停止并重开 App，仍自动连接 |
| 状态轮询 | 显示观察中/已结束、源文件、座位数、待确认数 |
| 画面刷新 | 标注画面与干净画面切换正常 |
| 开始观察 | 成功启动宿主离线分析 |
| 事件 | 显示 `疑似交头接耳 · 1排2座、1排3座` |
| 确认事件 | 状态变更为“已确认”，按钮消失 |
| 暂停/恢复提醒 | 宿主状态同步 |
| 停止观察 | 返回“离线分析已停止” |
| 邀请码登录 | 生成/使用邀请码 `DUQL-9CAB`，以 `teacher` 角色登录成功 |
| 查看确认快照 | 确认后成功拉取并显示 `/api/events/{id}/snapshot` 的打码快照 |
| UI 改版 | 品牌渐变页头、卡片、主/次/描边按钮、状态徽章、自定义图标；已验证登录/事件/快照弹窗 |
| 构建/安装 | Gradle `assembleDebug` 成功；APK 可安装运行 |
| 应用图标 | 干净重装后启动器和应用信息页显示「开卷 + 琥珀书签」自适应图标，无白边/无小点 |
| 相机扫码入口 | 点击“扫码配对”申请 CAMERA 权限、打开全屏相机预览和扫码框；模拟器虚拟相机可预览（真实二维码解码需真机实拍验证） |
| 手动配对码 E2E | PC 1j 生成配对码 → App 手动输入 → `POST /api/v1/auth/pair` 成功 → 首次安全提醒 → 进入“Android教师 (teacher)”仪表盘 |
| 配对码一次性 | 同一配对码第二次使用返回 401；新生成二维码使旧码失效（自动化测试） |
| 发布签名 | `apksigner verify` 通过（v2）；versionName `0.3.0-teacher` / versionCode 5；非 debug 签名 |

## 安全与限制

- 发布的 0.3.0 APK 是**维护者本地自签的发布版**（非 debug），不是应用商店签名；维护者私钥不随开源源码发布。如需让自己的构建覆盖升级已安装的 0.3.0，必须使用维护者的原私钥；否则请卸载旧版后安装自己的签名包。
- 传输为明文 HTTP，仅限校园可信内网；不要把 8765 暴露到公网。需要公网/跨网时再加 HTTPS/VPN。
- token 保存在普通 SharedPreferences（非加密）；没有密码、没有 RTSP 密码。后续可迁移到 Android Keystore/EncryptedSharedPreferences。
- 配对码借助相机读取；首次使用需要 CAMERA 权限。拒绝权限仍可返回登录页手动输入配对码或使用密码/邀请码。
- 未实现：SSE/WebSocket 事件推送（现在 2 秒轮询）、Android 后台通知、座位标定编辑、多主机管理、HTTPS、学生只读角色。
- 教师日常建议使用二维码配对或邀请码；管理员密码仅用于主机管理。管理员密码不会写入源码或安装包。
- 真实设备上的二维码相机解码尚未在真机实拍确认；模拟器已确认相机预览与扫码入口，配对 API 与手动配对码已完成 E2E。
- 事件是“疑似提醒”，必须由教师人工确认，不是纪律处分依据。

## 下一步

1. `/api/v1` 增加 SSE/WebSocket 推送事件和状态，减少轮询，并配合 Android 通知。
2. 在真机实拍验证二维码解码；增加更明显的扫码框/手电筒/对焦反馈。
3. 座位标定预览/编辑、多主机管理、HTTPS/VPN。
4. 如有需要再做学生只读端；端侧视觉识别暂不移植，28–50 座不适合普通 Android 平板。
