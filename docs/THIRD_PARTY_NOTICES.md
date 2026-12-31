# 第三方组件、素材与许可

本项目自己的代码采用 **MIT License**（见根目录 `LICENSE`）。第三方组件/素材各有自己的许可；分发或商用前请逐项核对。**本文件不是法律意见。**

## 1. Python 包（由 `requirements.txt` 安装）

| 包 | 版本 | 许可（以发行包为准） | 用途 |
|---|---|---|---|
| numpy | 2.2.6 | BSD-3-Clause | 数值/数组（需 <2.3 以匹配 OpenCV 4.12 的依赖约束） |
| opencv-contrib-python | 4.12.0.88 | Apache-2.0 | 视频解码、图像处理 |
| mediapipe | 0.10.33 | Apache-2.0 | Pose/Face Landmarker |
| imageio-ffmpeg | 0.8.2 | BSD-2-Clause（包本身）；内置 FFmpeg 为 **GPLv3** 构建 | 读取 RTSP/文件音频 |
| pillow | 13.0.0 | MIT-CMU / HPND | 中文标注、图像处理 |
| matplotlib（MediaPipe 传递依赖） | 按 pip 解析 | PSF-based / 各依赖许可 | MediaPipe 的 drawing_utils 导入；本应用不直接使用 |
| sounddevice（MediaPipe 传递依赖） | ~0.5 | MIT | MediaPipe 依赖；本应用不直接使用 |
| absl-py、flatbuffers、certifi、cffi、pycparser 等 | 按 pip 解析 | Apache/BSD/MIT/MPL 等 | 传递依赖 |

> `imageio-ffmpeg` 的 wheel 内置的是 Gyan.dev 的 **FFmpeg 9.0.2 essentials GPLv3** 构建（`--enable-gpl --enable-version3`）。本应用通过子进程管道调用它，不链接其库；但**再分发该 wheel/二进制**时需遵守其 GPL 条款（或改为使用系统安装的 FFmpeg，并遵守相应许可）。学校/商业发行前请让法务确认。若只在本机安装使用，通常不涉及再分发。

### 1.1 MediaPipe 版本说明（隐私相关）

- `mediapipe==0.10.35` 及 1.x 的官方 wheel 被公开指出加入了**未公开的 Clearcut 遥测**（发送使用指标到 Google），且存在关闭/GC 死锁问题（见 [mediapipe#6291](https://github.com/google-ai-edge/mediapipe/issues/6291)、[mediapipe#6412](https://github.com/google-ai-edge/mediapipe/issues/6412)）。
- 本项目固定 **0.10.33**（同一 Tasks API、无 Clearcut/无遥测），以避免在“本地隐私”产品中引入未披露的数据出站。**请勿随意升级到 0.10.35/1.x**；如必须升级，先确认遥测/许可/关闭行为。
- MediaPipe Tasks 官方隐私说明（较新版本）：<https://developers.google.com/edge/mediapipe/solutions/privacy>。

## 2. 模型文件（`models/`）

- `pose_landmarker_lite.task`：MediaPipe Pose Landmarker（lite, float16）
- `face_landmarker.task`：MediaPipe Face Landmarker（float16）
- `face_detection_yunet_2023mar.onnx`：YuNet 轻量人脸**检测**模型（OpenCV Zoo）
- `yolox_nano.onnx`：YOLOX-nano COCO 目标检测模型（仅用于人物/椅子/桌子候选，辅助座位识别）

### 2.1 MediaPipe 模型

来源：<https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker>、<https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker>。  
这些模型随 MediaPipe 以 Apache-2.0 发布；再分发/商用前请核对对应 model card 与 MediaPipe 条款。模型仅用于姿态/人脸/手部关键点与表情系数，不做人脸身份识别；本应用不下载/不保存任何人脸 embedding。

### 2.2 YuNet（低清晰度/模糊人脸检测）

- 文件：`models/face_detection_yunet_2023mar.onnx`（232,589 字节）
- SHA-256：`8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`
- 来源：OpenCV Zoo `models/face_detection_yunet`，<https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet>；上游训练项目 <https://github.com/ShiqiYu/libfacedetection.train>
- 许可：**MIT License**（Copyright (c) 2020 Shiqi Yu）；许可全文见 `models/LICENSE-yunet.txt`。
- 用途：仅输出人脸框，用于低分辨率/模糊画面中的人脸检测、自动标定和座位识别；**不做身份比对、不生成/不保存人脸 embedding**。
- 注意：模型卡为 MIT，但公开 issue 对训练数据（WIDER FACE 等）的商用/再分发范围有讨论；正式商业分发前请核实训练数据许可。本项目仅将其用于教育/研究原型。

### 2.3 YOLOX-nano（人物/椅子/桌子候选）

- 文件：`models/yolox_nano.onnx`（3,659,407 字节）
- SHA-256：`c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d`
- 来源：Megvii YOLOX 0.1.1rc0 官方发布，<https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0>；推理代码参考/改写自 OpenCV Zoo YOLOX demo（Apache-2.0），<https://github.com/opencv/opencv_zoo/tree/main/models/object_detection_yolox>。
- 许可：**Apache License 2.0**；许可全文见 `models/LICENSE-yolox.txt`。
- 用途：只检测 COCO 的 `person`/`chair`/`bench`/`couch`/`dining table` 类别，作为“座位识别（含空座）”的人物与椅子候选；模型输出不参与身份识别。双文件版的模型位于 Media-Pack，核心安装器不包含。
- 注意：YOLOX-nano 常见权重在 COCO 上训练；正式商业分发前请核实权重/训练数据许可与归属。

## 3. 示例视频

### 3.1 `assets/samples/classroom.mp4`

- 来源：Intel IoT DevKit `sample-videos` 仓库的 `classroom.mp4`；<https://github.com/intel-iot-devkit/sample-videos>
- 许可：**CC BY 4.0**（Creative Commons Attribution 4.0 International）；<https://creativecommons.org/licenses/by/4.0/>
- 修改：本包未修改视频内容（仅在运行时缩放/叠加标注）。使用时请保留署名：*“classroom.mp4” by Intel IoT DevKit sample-videos, CC BY 4.0.*
- 内容：4 名成年人在教室场景；无音频；33 秒。用于验证人物/座位/关键点/直播流。

### 3.2 `assets/samples/talking_pair_demo.mp4`

- 来源：Mixkit，标题 “Two coworkers talking and laughing”（素材 ID 4872）；<https://mixkit.co/free-stock-video/two-coworkers-talking-and-laughing-4872/>
- 许可：**Mixkit Stock Video Free License**；<https://mixkit.co/license/#videoFree>（可商用/个人使用；无需署名；具体以 Mixkit 许可为准）
- 修改：本包未修改视频内容；用于验证“疑似交头接耳”事件/快照/CSV 流程。**不是课堂录像**，仅作模拟演示；其中人物为素材演员，不是学生。

### 3.3 `assets/samples/classroom_real.mp4`（真实教室低清晰度示例）

- 来源：Mixkit，条目 **“Group of college students working together in a classroom”**（素材 ID 48166）；<https://mixkit.co/free-stock-video/group-of-college-students-working-together-in-a-classroom-48166/>
- 许可：**Mixkit Stock Video Restricted License**；<https://mixkit.co/license/#videoRestricted>（仅个人/教育等非商业项目；**不得用于商业项目、广告、公司社媒或付费产品**；无需强制署名，但感谢署名）。
- 修改：本包将原 720p 素材降采样到 **640×360**、轻微高斯模糊（模拟低像素摄像头）、重新编码并移除音频（11.1 秒）；不改变场景与人物。
- 用途：演示“真实教室”座位识别、低清晰度/模糊人脸检测与含空座候选。**仅限非商业教育/个人演示**；如需商业分发，请删除该文件并从设置中移除入口后重新打包，或替换为自有授权素材。
- 素材中人物为演员，不是真实学生；仅作演示，不应作为真实课堂监控素材传播。

> 如果你将本软件用于真实课堂，请不要把示例视频/截图当作真实学生素材传播；涉及真实学生的素材按学校数据管理规定处理。

## 4. 希沃（Seewo）/EasiNote

- 本项目**不包含**希沃的代码、SDK 二进制、资源或账号数据；不修改/不注入/不自动化希沃白板。
- 悬浮窗只读取本机 `EasiNote.exe` 的进程是否存在（`tasklist` 只读查询）并显示提示；产品名称仅用于说明兼容场景，不表示希沃官方认可/合作。
- 希沃白板/EasiNote 的商标与软件许可归其权利人所有。若后续使用 `EasiPlugin` SDK 做本地插件，须遵守其 SDK/软件许可及希沃的书面许可/上架规定。
- 参考：[EasiNote/EasiPlugin.Sample](https://github.com/EasiNote/EasiPlugin.Sample)、[希沃开放平台](https://open.seewo.com/)。

## 4.1 打包与运行时组件（v0.1.2 `.exe`）

| 组件 | 许可/说明 |
|---|---|
| PyInstaller（构建工具；bootloader 随主程序 exe 分发） | GPL-2.0-or-later **with bootloader exception**；应用自身代码仍为 MIT；详见 <https://pyinstaller.org/en/stable/license.html> |
| Windows .NET Framework 4.x / WinForms / `csc.exe`（编译安装程序；不随包分发运行时） | Windows 系统组件；安装程序 exe 需要机器上已有的 .NET Framework 4.x（Windows 10/11 自带）。源码见 `installer.cs`；无需安装额外运行库 |
| `installer.py`（旧版 PyInstaller/Tkinter 安装程序，仅源码备用） | 同 PyInstaller / Python / Tcl-Tk；官方安装包自 v0.1.4 起使用原生 C# 版本 |
| Python 3.12 运行时（捆绑） | PSF License；安装包内不再单独提供 Python 安装器 |
| Tcl/Tk（悬浮窗、安装程序界面） | Tcl/Tk License（BSD 风格）；随 Python 打包 |
| MediaPipe / OpenCV / NumPy / Pillow / imageio-ffmpeg / FFmpeg | 同第 1、2 节；FFmpeg 为 GPLv3 构建，随 `imageio-ffmpeg` 二进制分发 |
| Microsoft Edge / Google Chrome | **不随包分发**；主程序只调用系统已安装的 Edge/Chrome 以 `--app` 打开本地界面；找不到则回退系统默认浏览器 |
| 图标（`assets/icon.ico/png`） | 本项目自绘，随项目 MIT 许可 |

> 安装包/主程序当前**未做代码签名**；SmartScreen/杀毒软件可能提示。商业分发/学校正式采购前请让法务核对 PyInstaller bootloader、FFmpeg GPLv3、MediaPipe/模型等再分发义务，并做代码签名。

## 5. 字体

- 画面中文标注使用系统已安装的中文字体（优先 `Microsoft YaHei` / `SimHei`）；**不随包分发字体文件**。若在无中文字体的系统上运行，回退到 Pillow 默认字体，中文可能显示为方框；Windows 10/11 中文环境正常。

## 6. 开发期工具（不在交付包）

- `jsdom`（UI 冒烟测试，开发期使用，MIT）；`mediapipe` 的 `matplotlib` 依赖在开发期为测试仅用 stub 替代，交付给用户的 `requirements.txt` 会安装真实包。
- 本机测试用的其他下载素材/临时文件不在发布包内。

## 7. 免责声明

- 本项目是研究/原型软件，不提供任何准确性、适销性或特定用途保证；不得作为纪律处分、取证或法律依据。
- 真实课堂/未成年人场景的合规责任由使用学校/教师/部署方承担；请先完成授权、告知、同意、PIA/DPIA 与伦理审查。
- 第三方许可可能随版本变化；发布前请以实际安装包中的 LICENSE/METADATA 为准。
