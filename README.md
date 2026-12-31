# 课堂观察助手

本地运行的课堂互动提醒助手：在 Windows 教室电脑上按座位分析“疑似持续讲话 / 交头接耳”，把线索交给教师确认；Android 教师端用于移动查看画面、审核事件和启停观察。

**本地运行 · 座位级 · 不认脸 · 教师确认 · 不保存原始音视频**

| 组件 | 版本 | 说明 |
|---|---|---|
| Windows 教师端 | `0.1.9-rc1` | 安装版，单文件/双文件两种交付；本地识别 + 教师后台 + 学生模式窗口 |
| Web 教师后台 | `Web 0.1.5 Alpha.1a` | 本地网页；提醒、确认、标定、设置、二维码配对 |
| Android 教师端 | `0.3.0-teacher` | **发布签名正式版**；扫码/手动配对码、画面、事件审核、启停观察 |

> `rc1` 是发布候选版：功能与配对流程已实测，但 Windows 界面右下角仍保留“测试版”提示。详细历史、构建/发布流程和 FAQ 见 [README_DETAILED.md](README_DETAILED.md)。

## 界面

| Windows 教师后台：右上角“手机配对” | 手机配对弹窗：一次性二维码 + 配对码 |
|---|---|
| ![右上角配对入口](docs/screenshots/pc_pairing_topbar.jpg) | ![配对弹窗](docs/screenshots/pc_pairing_modal.jpg) |

| Android 扫码/手动配对入口 | Android 扫码页 | 已确认事件快照 |
|---|---|---|
| ![Android 配对登录](android-teacher/docs/screenshots/teacher_qr_login.png) | ![Android 扫码](android-teacher/docs/screenshots/teacher_qr_scan.png) | ![确认快照](android-teacher/docs/screenshots/teacher_snapshot.png) |

更多截图见 [docs/images](docs/images) 和 [Android 截图](android-teacher/docs/screenshots)。

## 主要功能

- **座位级提醒**：按座位观察疑似持续讲话/交头接耳；支持示例视频、上传视频、USB 摄像头和 RTSP 摄像头。
- **不认脸**：只做座位级判断，不建立人脸库、不认学生身份、不自动处分。
- **教师确认**：事件先进入“待确认”，由教师点“确认 / 误报 / 忽略”；确认后才保留打码快照。
- **本地处理**：视频、音频、事件和登录数据都在教室电脑本机；不依赖云端，不上传原始音视频。
- **离线视频加速**：上传的视频按时间采样全部座位，多进程分组分析；本机 28 座单任务约 22–23 秒。
- **快速标定**：人脸 + YOLOX 人物/椅子候选；支持自动标定、座位识别、拖拽/右键修正。
- **希沃协作**：独立悬浮窗，不修改、不注入希沃白板；支持暂停/恢复提醒。
- **教师端登录**：首次设置管理员；教师可用邀请码或二维码配对获得 `teacher` 角色。
- **二维码配对**：管理员在右上角“手机配对”生成一次性、5 分钟有效的二维码；Android 扫码或输入 8 位配对码即可换教师 token。
- **Android 教师端**：状态/画面轮询、事件审核、确认/误报/忽略、查看确认快照、开始/停止、暂停/恢复提醒。
- **数据管理**：事件列表、CSV 导出、确认快照、本机数据清理。

## 快速开始

### 1. 安装 Windows 教师端

Windows 10/11 x64，普通 CPU 办公机即可。安装版**不需要 Python**。

- **推荐单文件版**：运行 `ClassroomObserver-Setup-0.1.9-rc1.exe`。
- 或双文件版：把 `ClassroomObserver-Setup-0.1.9-rc1-core.exe` 和 `ClassroomObserver-Media-Pack-0.1.9-rc1.zip` 放在同一文件夹，再运行核心安装器。双文件版核心 `<80MB`，完整功能需要媒体包（音频检测、示例视频、YOLOX 模型和彩蛋）。

安装完成后会打开原生“学生模式”窗口（只显示实时画面和监控状态），教师后台通过以下方式打开：

- 点击悬浮窗；或
- 按 `Ctrl + Alt + Shift + O`；或
- 在同一局域网设备浏览器打开 `http://<本机IP>:<端口>/`。

首次访问教师后台需要设置**管理员名称 + 密码**，之后其他老师用管理员生成的邀请码或二维码配对登录。

### 2. 手机扫码配对

需要 Android 教师端 `0.3.0` 或以上。

1. 手机和电脑连接同一校园局域网。
2. 电脑教师后台右上角点击蓝色 **“手机配对”**。
3. 点击 **“生成配对二维码”**。
4. 手机打开教师端，在登录页点 **“扫码配对”** 对准二维码；也可以点 **“输入配对码”**，输入二维码下方的 8 位配对码。
5. 配对成功后获得 `teacher` 角色，可查看画面、确认事件、启停观察。

配对码**一次性、默认 5 分钟有效**；管理员重新生成二维码后，旧码立即失效。token 绑定手机当前 IP，换网络后需要重新配对。

### 3. 先跑一遍演示

建议先用示例视频验证流程：

1. 教师后台 → 设置 → 载入“双人对话模拟（演示）”或示例视频。
2. 打开“标定座位”，抓拍并框选学生区域，生成/保存座位。
3. 点击“开始观察”；约几秒后会出现“疑似交头接耳”提醒。
4. 点“确认 / 误报”；确认后可查看打码快照。
5. 完成后“停止观察”，可导出 CSV。

## 下载文件

全部在 [`dist/`](dist)：

| 文件 | 大小 | SHA256 |
|---|---:|---|
| `ClassroomObserver-Setup-0.1.9-rc1.exe`（单文件完整版） | 166,757,376 字节 | `62e74a446eac3241e08b994a8084bfcabfaad446a9ad96b7076a9a2c7835f287` |
| `ClassroomObserver-Setup-0.1.9-rc1-core.exe`（双文件核心） | 79,447,552 字节 | `5e94713b88928ea5d79e3b411b2c6c7321872ac29d429bd73063d5b1a8ce4b72` |
| `ClassroomObserver-Media-Pack-0.1.9-rc1.zip`（双文件媒体包） | 77,739,827 字节 | `3282490ca4f3d2a1b327902e862f223878e606758a2d6b1b032e7d638890e5f8` |
| `ClassroomObserver-Teacher-0.3.0.apk`（Android 正式版） | 301,036 字节 | `e63f5cddd3b08a613448199e83edbb964ba4b02b0da481a0a061f5f5e6884842` |

源码包（分别打包，均不含本机数据、构建缓存或 Android 发布私钥；许可为 MIT，见下）：
- Windows/PC 源码：`ClassroomObserver-PC-Source-0.1.9-rc1.zip`
- Android 源码：`ClassroomObserver-Android-Source-0.3.0.zip`

版本更新见 [RELEASE_NOTES.md](RELEASE_NOTES.md) 和 [CHANGELOG.md](CHANGELOG.md)。

## 安全与隐私边界

- **仅限校园可信内网**：使用明文 HTTP，不要把 8765 端口暴露到公网；需要跨网时使用 HTTPS/VPN。
- **不保存原始音视频**：只保存事件元数据；确认后保存打码快照，误报/忽略不保留画面。
- **不认脸、不建人脸库**：事件只是“疑似提醒”，不是纪律处分依据。
- **教师确认**：只有教师确认的事件才计入“已确认”，并保留打码快照。
- **账号**：管理员密码用 PBKDF2 哈希存储；邀请码/会话 token 在 `auth.db`；二维码配对码为一次性、短时有效。
- **Android 发布密钥**：维护者私钥不随源码包公开；源码包只有 `signing.properties.example`。发布的 0.3.0 APK 由维护者密钥签名。请维护者单独备份原密钥（丢失后无法覆盖升级已安装的 0.3.0）；其他人请先卸载旧版再安装自己的签名包。
- **Android 权限**：网络、网络状态、相机（仅扫码时使用）；拒绝相机权限仍可手动输入配对码。
- **当前仍用轮询**：Android 每 2 秒拉状态、每 1 秒拉画面；SSE/WebSocket 推送尚未实现。

## 已知限制

- 尚未在真实教室、真实 IP 摄像头和希沃白板上完成现场验证；准确率/延迟以实际教室环境为准。
- 这是“疑似讲话/交头接耳”线索，不是取证或处分系统；小组讨论、齐读、课堂活动时请暂停提醒。
- 对 28–50 座大班，实时采样吞吐和识别准确率仍有上限；座位识别可能漏检/误检，需要教师检查。
- 真实手机上“相机对真实二维码”的扫码解码尚未做真机实拍验收；模拟器已验证相机预览/权限入口，手动配对码和配对 API 已完成 E2E。
- 当前没有 SSE、后台通知、座位标定编辑器、多主机管理、HTTPS、学生只读端。
- 发布候选版 Windows 界面仍显示“测试版”红字；正式版状态以 RELEASE_NOTES 为准。
- API 版本 `v1` 与旧版 `/api/*` 等价；复杂行为见 [docs/ANDROID_API.md](docs/ANDROID_API.md)。

## 从源码运行 / 构建

### Windows（开发运行）

需要 Windows 10/11 x64、Python 3.11/3.12。

```powershell
cd classroom-observer
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

也可运行 `start.bat`（先运行 `install.bat` 安装依赖）。打包为 `.exe`、生成安装器和发布流程见 [README_DETAILED.md](README_DETAILED.md) 与 [RELEASE_NOTES.md](RELEASE_NOTES.md)。

### Android（发布签名）

需要 JDK 17、Android SDK 35、Gradle wrapper（工程已带）。

```powershell
cd classroom-observer\android-teacher
.\gradlew.bat :app:assembleRelease
```

没有 `signing.properties` 时会输出 `app/build/outputs/apk/release/app-release-unsigned.apk`。需要签名安装包时，复制 `signing.properties.example` 为 `signing.properties`，生成并配置自己的 keystore。

### 测试

```powershell
# Windows 宿主与 API 测试（52 项）
python -m unittest discover -s tests -p "test_*.py"
```

Android 构建、安装及模拟器命令见 [android-teacher/README.md](android-teacher/README.md)。当前测试覆盖宿主/API/登录/邀请码/自动标定/存储/二维码配对等；Android 的 `assembleRelease` 与发布签名已构建验证。

## 项目结构

```text
classroom-observer/
├─ app/                     Windows 宿主：识别、事件、存储、HTTP API、认证
├─ static/                  Web 教师后台
├─ assets/                  图标、示例素材
├─ models/                  YuNet / YOLOX 模型
├─ docs/                    API、隐私、测试、设计、截图
├─ android-teacher/         Android 教师端（Java + ZXing core）
├─ tests/                   52 项自动化测试
├─ dist/                    安装包、APK、源码 zip
├─ run.py                   本地启动入口
├─ installer.cs             单窗口 Windows 安装器
├─ install.bat / start.bat  源码版安装/启动
└─ README_DETAILED.md       详细说明（历史实现、完整 FAQ、构建/发布流程）
```

## 文档

- [Android 教师端说明](android-teacher/README.md)
- [Android / v1 API](docs/ANDROID_API.md)
- [隐私与限制](docs/PRIVACY_AND_LIMITS.md)
- [测试说明](docs/TESTING.md)
- [真实课堂测试报告](docs/REAL_CLASSROOM_TEST_REPORT.md)
- [设计说明](docs/DESIGN.md)
- [发布说明](RELEASE_NOTES.md)
- [详细 README（历史与完整构建流程）](README_DETAILED.md)

## 路线图

1. SSE/WebSocket 状态与事件推送，配合 Android 通知。
2. 真机实拍验证二维码解码，优化扫码对焦/手电筒/弱光体验。
3. 真实教室、IP 摄像头、希沃白板现场校准与准确率评估。
4. 座位标定编辑器、多主机管理、HTTPS/VPN、学生只读端。

## 许可

本项目采用 **[MIT License](LICENSE)**。第三方组件、模型、示例素材和彩蛋页面各自保留其许可，详见 [docs/THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md)、[README_DETAILED.md](README_DETAILED.md) 与文件头。
