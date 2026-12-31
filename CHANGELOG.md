# Changelog

## 2026-12-31 — License: MIT

- Project license is the **MIT License** (see `LICENSE`).
- Open-source source archives exclude the Android release signing key and include `signing.properties.example`; the maintainer's key is kept outside the public source tree.
- Earlier MITNC-1.0 source packages were an interim change and remain under MITNC-1.0 for recipients of those copies; current source archives are MIT.

## v0.1.9-rc1 — 2026-12-31（配对入口到右上角 + PC 版本号）

- PC 版本号统一为 `0.1.9-rc1`；单文件 `...-rc1.exe`，双文件核心 `...-rc1-core.exe` + `Media-Pack-0.1.9-rc1.zip`；程序内显示与 Web 关于弹窗均为 `0.1.9-rc1`。
- 配对入口整合到顶部右上角蓝色“手机配对”按钮，打开专用配对弹窗；设置弹窗移除重复的配对区。仅管理员可见。
- 配对接口、一次性码、二维码逻辑不变；Android 0.3.0 不改。
- 52 项测试通过。

## v0.1.9-Beta.1j1f / v0.1.9-Beta.1j2f — 2026-12-31（二维码教师配对）

- 管理员 Web“设置 → 手机扫码配对”：生成一次性、5 分钟有效教师配对码与离线 SVG 二维码；新生成会使旧码失效；显示局域网 IP/端口、配对码、有效期。
- 新增 `POST /api/v1/pairing`（管理员）和 `POST /api/v1/auth/pair`（配对码换教师 token）；配对码只存本机 auth.db，一次性使用、过期拒绝。
- 内置 qrcodegen（MIT）离线生成二维码，无外部服务请求。
- Android 教师端 0.3.0：相机扫码 + 手动 8 位配对码兜底；新增 CAMERA 权限与 ZXing core；正式版使用发布密钥签名。
- 修复手动输入配对码可能被键盘自动分词/空格破坏的问题（改用无联想输入 + 全大写过滤）。
- 未实现 SSE；二维码配对与事件推送解耦，SSE 可作为下一轮。

## v0.1.9-Beta.1i1f / v0.1.9-Beta.1i2f — 2026-12-31（新图标）

- 图标 A「开卷 + 琥珀书签」：无眼睛/无小点/无文字；PC 端 assets/icon.ico + icon.png 已替换并重建安装包；Android 教师端使用 adaptive icon + 全出血 legacy 图标。
- 版本：单文件 0.1.9-Beta.1i1f（Assembly 0.1.9.16）；双文件 0.1.9-Beta.1i2f（Assembly/Manifest 0.1.9.17）；Web 不变。
- Android 教师端 0.2.2 同步更换图标，并重新卸载重装验证启动器显示（无白边、居中）。

## v0.1.9-Beta.1h1f / v0.1.9-Beta.1h2f — 2026-12-30（多进程分组加速）

- 版本：单文件 0.1.9-Beta.1h1f（Assembly 0.1.9.14）；双文件 0.1.9-Beta.1h2f（Assembly 0.1.9.15）；Web 不变。
- 新增 `vision_parallel.py`：按列/行顺序均衡分成 N 组，每组独立 spawn 进程 + 独立 MediaPipe；父进程全局匹配人脸并发任务；失败回退单线程；`analysis.parallel_workers` / `parallel_axis` 可配置。
- Windows 打包版加入 `multiprocessing.freeze_support()` 并实测 8 个子进程正常启动/回收。
- 1h1f 打包 E2E：V2 单任务 22.9 秒（CPU 平均 49.7%/峰值 63.1%），V1/V2 并发 28.3/28.1 秒；V1 3 对、V2 1 对（思考者未触发）；49 tests OK。

## v0.1.9-Beta.1f1f / v0.1.9-Beta.1f2f — 2026-12-30（全局人脸分配 + Pose 缓存）

- 版本：单文件 0.1.9-Beta.1f1f（Assembly 0.1.9.10）；双文件 0.1.9-Beta.1f2f（Assembly 0.1.9.11）；Web 不变。
- 新增 `assign_faces_to_seats` / `VisionEngine.begin_frame`：每帧全局 YuNet 人脸按座位头部锚点几何一对一分配；未分配座位跳过 FaceLandmarker，不产生嘴部证据；Pose 选择同步以目标脸为锚。
- 新增 Pose ~1s 原始关键点缓存（0.9s 窗口），离线/大班仍跳过 YuNet 兜底。
- 真实 E2E（1f1f）：V1 28 座/58.4s/3 对；V2 26 座/58.5s/1 对（1排2/3），思考者未触发；48 tests OK。
- 工具验证：OpenCV 标注确认 28/28、23/23 人脸一对一分配，无重复；VSDLM 仍未纳入（思考侧嘴开概率高）。

## v0.1.9-Beta.1d1f / v0.1.9-Beta.1d2f — 2026-12-30（打包端到端校准修复）

- 版本：单文件 0.1.9-Beta.1d1f（Assembly 0.1.9.6）；双文件 0.1.9-Beta.1d2f（Assembly 0.1.9.7）；Web 不变。
- 发现：1c 打包版 E2E 标定读到预览 JPEG（视频第 2 帧）→ V1 27 座、V2 8 排并误报远端 7排1/2。
- 修复：`grab_preview_frame` 多时间点（0/0.75s/1.5s）按人脸数选优；标定使用原始帧；`preview_frame` 与 `preview_jpeg` 分离；新增 `refresh_preview` 原始帧路径。
- 验证：1d1f 打包 E2E：V1 28 座/71.8s/3 对；V2 26 座/76.2s/1 对（1排2/3）；47 tests OK；已记录 VSDLM 作为下一步评估候选（MIT，112KB–6.4MB，嘴部开合）。

## v0.1.9-Beta.1c1f / v0.1.9-Beta.1c2f — 2026-12-29（快速标定 + 准确/速度优化）

- **版本**：单文件 `0.1.9-Beta.1c1f`（Assembly `0.1.9.4`）；双文件 `0.1.9-Beta.1c2f`（Assembly `0.1.9.5`）；Web 不变。
- **快速标定**：`detect_objects_tiled` 分块 YOLOX 人物；按 `person_count-face_count` 补人物候选；YuNet 高度上限 2.6×→6×，修复前排大人脸被误删；座位行按头部 y + 头高自适应分组。本机 0.7–1.2s；V1 28 座、V2 26 座（25 人 + 1 疑似空座）。
- **讲话检测**：大班/离线跳过 YuNet 兜底（仅占用/可见，无嘴部），保留 Pose+Face+增强；实际离线 V1 81s 得 3 对 6 人（1排1/2、3排1/2、6排8/9），V2 86s 得 1 对 2 人（1排2/3），思考者未触发；47 tests OK。
- **UI**：默认“自动标定”按钮改名“快速标定”并调用识别模式；标定说明同步。
- **打包**：单文件 166,425,088 字节；双文件核心 79,114,752 字节（<80MB）；媒体包 77,739,827 字节。

## v0.1.9-Beta.1b1f / v0.1.9-Beta.1b2f — 2026-12-29（上传视频离线加速分析）

- **版本**：单文件 `0.1.9-Beta.1b1f`（Assembly/Manifest `0.1.9.2`）；双文件 `0.1.9-Beta.1b2f`（Assembly `0.1.9.3`，`/define:CORE_ONLY`）；Web `Web 0.1.5 Alpha.1a` 不变。
- **离线分析**：上传视频（file）启动后走 `_run_offline`：按视频时间 0.5 秒步进、同一时刻分析全部座位，不再受 10 秒播放/CPU 采样预算限制；完成后 `ended_reason=离线分析完成`；音频采用离线视觉规则（pair 可用视觉证据，single 仍门控）。
- **实测**：V1 27 座 141 秒，命中 3 对共 6 人（1排1/2、3排1/2、5排11/12）；V2 21 座 181 秒，命中 1 对共 2 人，最左后排思考者未触发；47 项测试通过。
- **打包**：单文件安装器 166,421,504 字节；双文件核心 79,111,168 字节（<80MB）；媒体包 77,739,827 字节（14 文件）；payload 1302 / 1262+14。
- **限制**：离线仍约 2–3 分钟，不是实时；实时大班吞吐未解决；空座仍为 0。

## v0.1.9-Beta.1a1f / v0.1.9-Beta.1a2f — 2026-12-29（密集教室讲话检测优化；单文件/双文件）

- **版本**：单文件 `0.1.9-Beta.1a1f`（Assembly/Manifest `0.1.9.0`）；双文件 `0.1.9-Beta.1a2f`（Assembly `0.1.9.1`，`/define:CORE_ONLY`）；Web `Web 0.1.5 Alpha.1a` 不变；彩蛋版本号不变。
- **座位识别**：修复 `recognize_seats` 对人脸候选过度去重的问题；相邻/后排人脸不再合并。V1 27 个、V2 21 个可见人脸候选；空座仍依赖椅子检测，当前测试视频为 0。
- **讲话检测**：`_mouth_open` 改为 `max(jawOpen, 唇部几何比例)`；新增座位上半身运动量；有音频轨但 VAD 无语音时允许 pair 视觉证据（需运动量）；新增后排相邻“双嘴明显运动”路径；single 仍音频门控，避免思考反例。
- **验证**：47 项自动化测试通过；0.5 秒采样算法级验证 V1 命中 3 对共 6 人（含最后一排 `5排11/5排12`）、V2 命中 2 人且最左后排思考者未触发；打包版 `/api/info` 版本核对通过。实际 CPU 管线在 28 座 10 秒/35 秒循环仍可能为 0 条，属于已知大班吞吐限制。
- **打包**：单文件 payload 1302 文件，安装器 166,420,480 字节；双文件核心 payload 1262 + 媒体包 14，安装器 79,110,144 字节（<80MB），媒体包 77,739,827 字节。模型/素材许可不变。
- **发布文件**：`dist/ClassroomObserver-Setup-0.1.9-Beta.1a1f.exe`、`dist/ClassroomObserver-Setup-0.1.9-Beta.1a2f.exe`、`dist/ClassroomObserver-Media-Pack-0.1.9-Beta.1a2f.zip`、`classroom-observer-v0.1.9-Beta.1a1f.zip`、更新内容文本。

## v0.1.8-Beta.3d1f / v0.1.8-Beta.3d2f — 2026-12-28（座位识别含空座；低清晰度/模糊人脸检测；真实教室低清晰示例）

- **版本**：单文件完整安装版 `0.1.8-Beta.3d1f`（Assembly/manifest 0.1.8.6）；双文件 `0.1.8-Beta.3d2f`（Assembly/manifest 0.1.8.7，`/define:CORE_ONLY`）；Web 版本保持 `Web 0.1.5 Alpha.1a`；彩蛋版本号不变。
- **座位识别（含空座）**：标定弹窗新增“座位识别（含空座）”，主界面座位卡片新增“座位识别”；综合 YuNet 人脸框 + YOLOX-nano 人物/椅子/桌子候选，按行列聚类生成候选，可补充侧脸/低头/模糊脸与疑似空座；候选需教师右键移除误检后保存。新增 `/api/calibration/auto {mode:"recognize"}`（返回 `person_count/chair_count/empty_count/seat_model`），旧的无 mode 请求仍为纯人脸自动标定。
- **低清晰度/模糊人脸检测**：新增 `app/face_detect.py`，引入 OpenCV Zoo YuNet（MIT，232,589 字节）；自动放大到 1280 宽、CLAHE + 轻锐化、多次推理合并；模型缺失回退 Haar。`app/autocalib.py` 人脸自动标定优先 YuNet；`app/vision.py` 在 MediaPipe 未检出脸时先试增强再试 YuNet 兜底（仅占用/人脸可见，`mouth_open=None`，不单独触发讲话事件）；仍不做身份识别/embedding。
- **真实教室示例**：新增 `assets/samples/classroom_real.mp4`（Mixkit 条目 48166，Restricted License 仅个人/教育非商业；640×360、轻微模糊、11 秒、无音频）。设置 → 视频源新增“真实教室示例（低清晰度）”，载入后清空旧座位并打开标定；旧四人 Intel 示例与默认视频源保留。`sample_real` 视频源类型、配置校验、播放/音频适配、UI 卡片与 JS 入口均已接入（`classroom_real.mp4` 双文件版随媒体包）。
- **打包**：YuNet 保留在核心；**YOLOX-nano（3,659,407 字节）移入媒体包**；媒体包新增真实教室示例；核心安装器 79,105,536 字节（仍 <80MB），媒体包 77,739,827 字节（14 文件），单文件安装器 166,414,336 字节。核心仍排除 FFmpeg/示例/YOLOX/festival-pages/numpy.libs 重复副本/未用 Haar 级联/游戏文档截图等。
- **验证**：43 项自动化测试通过（新增模糊低清人脸、座位识别、recognize API、sample_real 配置用例）；打包版 Edge 实测载入真实教室示例 → 座位识别 8 候选（脸 6/人 8/椅子 4/疑似空座 1）→ 保存成功，无控制台错误/外部请求；单座位模糊脸 YuNet 兜底 `face_seen=true`、`mouth_open=None`；隔离目录安装器负载解压：单文件 1302 文件、双文件核心 1262 + 媒体包 14 = 1276 文件，含 YuNet/YOLOX/classroom_real/festival-pages；移除 YOLOX 后回退 6 个纯人脸候选（`seat_model=false`）。
- **发布文件**：`dist/ClassroomObserver-Setup-0.1.8-Beta.3d1f.exe`、`dist/ClassroomObserver-Setup-0.1.8-Beta.3d2f.exe`、`dist/ClassroomObserver-Media-Pack-0.1.8-Beta.3d2f.zip`、`dist/classroom-observer-v0.1.8-Beta.3d1f.zip`、`dist/更新内容-v0.1.8-Beta.3d1f.txt`、`dist/更新内容-v0.1.8-Beta.3d2f.txt`。
- **许可注意**：真实教室示例为 Mixkit Restricted License（仅个人/教育非商业）；YuNet 为 MIT（训练数据商用范围有讨论）；YOLOX 为 Apache-2.0；详见 `docs/THIRD_PARTY_NOTICES.md`。商业分发前请替换受限素材并核实模型许可。

## v0.1.8-Beta.3c1f / v0.1.8-Beta.3c2f — 2026-12-27（新增两个节日彩蛋；单文件/双文件版本分离；红字测试版提示）

- **版本**：单文件完整安装版 `0.1.8-Beta.3c1f`；双文件安装版 `0.1.8-Beta.3c2f`（核心 + Media-Pack）。Web 版本保持 `Web 0.1.5 Alpha.1a`；彩蛋版本号不变。安装器标题/欢迎页/Assembly/manifest、学生模式标题、“关于”、资源文件名同步更新（单文件 Assembly 0.1.8.4；双文件 0.1.8.5）。
- **两个新彩蛋**：接入冻结的 `festival-pages` 两个独立主题页：
  - `static/games/festival-pages/andy-lau-thaw.html` —— 刘德华解冻进度（北京时间农历年 0→100%，实时封顶 99.99%，100% 仅时光机；农历表 1900–2100；原创卡通 + 原创合成 BGM）。
  - `static/games/festival-pages/christmas-tree.html` —— 互动圣诞树（本地时间、12/25 节日态、Canvas 旋转树/祝福/树灯/飘雪、公版 Jingle Bells 音乐盒合成）。
  - 三页整目录复制（含 `index.html` 入口处理互链），**源文件未修改、哈希与冻结源一致**；同源 iframe 加载，两个主题仍各自独立，不合并 DOM；`allow="autoplay"` 但音频只能由页面内用户手势启动。
  - 教师后台彩蛋面板新增两个按钮：NEON CORE / 刘德华解冻进度 / 互动圣诞树。**单文件版内置；双文件版随媒体包安装**；媒体包缺失时检测 `/static/games/festival-pages/index.html` 失败，两按钮禁用并显示提示；NEON CORE 仍可用。
  - 源 AGENTS/AI-INTEGRATION/ai-manifest 已按顺序阅读；接入方案、源/副本哈希、验证与回滚见 `docs/FESTIVAL_PAGES_INTEGRATION.md`。
- **红字测试版提示**：安装程序窗口右下角、教师后台页脚右下角、学生模式窗口右下角均显示“此程序仍处于测试版，出现问题请及时反馈”（红色小字）。
- **打包**：
  - 单文件 `ClassroomObserver-Setup-0.1.8-Beta.3c1f.exe`：162,622,976 字节；含媒体与两个新彩蛋，不需要媒体包。
  - 双文件：`ClassroomObserver-Setup-0.1.8-Beta.3c2f.exe` 78,876,672 字节（<80MB）+ `ClassroomObserver-Media-Pack-0.1.8-Beta.3c2f.zip` 74,175,560 字节；核心移出媒体文件与 `static/games/festival-pages/`，媒体包包含 12 个文件（含两个新彩蛋三页）；共享剩余优化（移除重复 `numpy.libs`、只留两个 Haar 级联、不打包彩蛋文档/截图）。
- **验证**：
  - 单文件静默安装：解压 1297 个文件，含 FFmpeg/示例视频/festival-pages；`/api/info` 返回 app_version=0.1.8-Beta.3c1f。
  - 双文件含媒体包静默安装：核心 1259 文件 + 媒体包 12 文件；安装目录有 FFmpeg/示例视频/视频解码 DLL/festival-pages；`/api/info` 返回 app_version=0.1.8-Beta.3c2f。
  - 双文件核心-only：安装/启动成功，无 FFmpeg/示例视频/festival-pages；彩蛋菜单两个新按钮禁用并提示。
  - 教师后台实测（隔离测试数据）：三击版本 → 彩蛋面板 → 打开解冻页/圣诞树页同源 iframe，可读取 `window.__thawDebug` / `window.__xmas`；NEON CORE 仍可打开；控制台无异常、无外链。
  - festival 页面 Edge 无头 §7 验证：桌面/390×844/320×568 无控制台错误/无外部请求/无横向溢出；解冻实时/预览 0・100/恢复实时/音乐开关；圣诞树 `phase=christmas`、祝福计数、音乐、树灯；同源 iframe 状态可读。
  - 40 项自动化测试通过。
- **发布文件**：`dist/ClassroomObserver-Setup-0.1.8-Beta.3c1f.exe`、`dist/ClassroomObserver-Setup-0.1.8-Beta.3c2f.exe`、`dist/ClassroomObserver-Media-Pack-0.1.8-Beta.3c2f.zip`、`dist/更新内容-v0.1.8-Beta.3c1f.txt`、`dist/更新内容-v0.1.8-Beta.3c2f.txt`、源码 zip。旧的 Beta.2a / Beta.3b 安装包和媒体包已被当前版本替代。

## v0.1.8-Beta.3b — 2026-12-26（双文件安装版：核心安装器 <80MB + 媒体组件包）

- **版本**：程序/学生模式/安装器 `0.1.8-Beta.3b`；Web 版本保持 `Web 0.1.5 Alpha.1a`；彩蛋版本号不变。
- **修正版本分工**：`v0.1.8-Beta.2a` 是**纯单文件完整安装版**（不需要媒体包）；`v0.1.8-Beta.3b` 是**双文件安装版**，完整功能必须安装媒体包。
- **核心安装器**：`ClassroomObserver-Setup-0.1.8-Beta.3b.exe`（78,875,136 字节，约 78.9MB，**<80MB**）；含程序、运行时、OpenCV、MediaPipe、模型、自动标定、彩蛋小游戏；自动识别同目录 `ClassroomObserver-Media-Pack-0.1.8-Beta.3b.zip` 并安装（`--media-pack` 可显式指定）。
- **媒体组件包**：`ClassroomObserver-Media-Pack-0.1.8-Beta.3b.zip`（74,093,728 字节，约 74.1MB）；含 FFmpeg、示例视频、`opencv_videoio_ffmpeg4120_64.dll`、PIL AVIF/WebP/ImageCms 插件。缺媒体包时核心可安装/启动，但音频降级仅视觉、示例视频不可用；完整功能必须装媒体包。
- **核心压到 80MB 的做法**：媒体文件全部移入媒体包；移除 `numpy.libs` 重复副本（保留启动必需的顶层 `libscipy_openblas64_*`）；只保留自动标定使用的两个 Haar 级联；不打包彩蛋文档/截图；仍用 ZIP/Deflate，C# 自行解压。
- **实现**：`installer.cs` 增加编译期 `CORE_ONLY`：版本 Beta.3b、启用媒体包检测、媒体包名 Beta.3b；不定义时为 Beta.2a 单文件完整版（`EnableMediaPack=false`，`FullEmbedded=true`）。Beta.3b 应用的版本号由临时构建覆盖，源码默认仍为 Beta.2a。
- **验证**：Beta.3b 含媒体包静默安装成功（核心 1259 文件 + 媒体包 9 文件 + RESULT ok=True）；安装目录有 FFmpeg、示例视频、视频解码 DLL；`/api/info` 返回 `app_version=0.1.8-Beta.3b`、`web_version=Web 0.1.5 Alpha.1a`；示例画面/开始/停止观察正常。不含媒体包安装也成功并可启动。
- **发布文件**：`dist/ClassroomObserver-Setup-0.1.8-Beta.3b.exe`、`dist/ClassroomObserver-Media-Pack-0.1.8-Beta.3b.zip`、`dist/更新内容-v0.1.8-Beta.3b.txt`。

## v0.1.8-Beta.2a — 2026-12-26（单窗口安装向导；修复任务栏 Python 默认图标；Web 版本不变）

- **单文件完整安装版（版本仍为 `0.1.8-Beta.2a`）**：
  - `ClassroomObserver-Setup-0.1.8-Beta.2a.exe`（162,539,520 字节，约 162.5MB）：纯单文件；已内嵌 FFmpeg、示例视频、模型、OpenCV、MediaPipe 等全部运行依赖，**不需要媒体组件包**。
  - 安装页注明“单文件完整安装版：音频检测 + 示例视频已内嵌，无需媒体组件包”；`--media-pack` 不会生效。
  - 验证：静默安装解压 1294 个文件；安装目录有 FFmpeg 与示例视频；`/api/info` 返回 app_version=0.1.8-Beta.2a、web_version=Web 0.1.5 Alpha.1a；示例画面刷新正常。
  - 源码/脚本版保留；不再提供旧的双文件 Beta.2a 媒体包。
- **版本**：程序/学生模式/安装包 `0.1.8-Beta.2a`；教师后台 Web 保持 `Web 0.1.5 Alpha.1a`；彩蛋版本号不变。
- **安装程序改为单窗口四页向导**（`installer.cs` `SetupForm` 重写；不再有独立开始/日志/完成窗口，也不使用 FolderBrowserDialog）：
  1. 欢迎页：“欢迎使用课堂观察助手 v0.1.8-Beta.2a 安装程序”，换行稍小字体“点击下一步以开始安装”；右下角“下一步”。
  2. 安装目录页：“请选择安装目录”；可编辑路径或下拉选磁盘（自动填 `<盘符>\ClassroomObserver`）；右下角“下一步”。
  3. 进度页：进度条上方“正在复制文件…”，下方显示已复制/总文件数（`ExtractPayload` 进度回调）；完成后自动进入完成页。
  4. 完成页：“安装完成”；下方小字体选项默认全部勾选：创建桌面快捷方式、创建开始菜单快捷方式、放行 Windows 防火墙；右下角“完成”。点击后应用选项、刷新图标缓存、关闭安装器并启动课堂观察助手。
  - 静默参数 `--silent --target --no-shortcuts --no-firewall --no-launch --log` 保持可用（静默仍按参数执行并启动）。
- **修复任务栏显示 Python/Tk 默认图标**：新增 `app/winicon.py`；主程序/学生模式/悬浮窗在创建窗口前设置 `AppUserModelID=ClassroomObserver.Teacher.Desktop`；学生模式与悬浮窗同时使用 `iconbitmap`、`iconphoto` 和 Win32 `WM_SETICON` 显式设置图标；安装器 exe 内嵌 `assets/icon.ico`、快捷方式 `IconLocation=exe,0`，完成后调用 `ie4uinit.exe -show` + `SHChangeNotify` 刷新 Shell 图标缓存。
- **安装器启动**：点击完成 → 关闭安装器 → 通过 explorer 以普通用户身份启动。安装日志已实测显示完整流程：复制完成 → 完成选项（desktop/startmenu/firewall=True）→ 快捷方式 → 防火墙 → 已启动。
- **界面截图**：`docs/images/installer_gui.png` 更新为新欢迎页；README 安装章节更新为四页流程与图标说明。
- **测试**：40 项自动化测试通过（app_version 断言更新为 `0.1.8-Beta.2a`）；打包版/安装器在 Program Files 安装并启动验证；任务栏/标题栏图标检查（旧版图标缓存可能需重启资源管理器/注销一次）。
- **已知**：快捷方式/防火墙只在点击“完成”时应用；若失败会提示但不阻止启动；安装程序仍无代码签名；自动标定与彩蛋小游戏限制同前。

## v0.1.8 Alpha.1a — 2026-12-26（自动标定座位；Web 0.1.5 Alpha.1a；彩蛋三击显示）

- **自动标定座位**（新增 `app/autocalib.py`、`POST /api/calibration/auto`、标定 UI）：
  - 从当前预览画面用 OpenCV Haar（default + alt2；gray/CLAHE；1.0/1.5 缩放；NMS、尺度离群过滤）检测可见正脸；按脸中心 y 聚类行、x 排序列；最上行为最大排号、最下行为 1 排（与手动标定一致）；每张脸扩成“头 + 桌面”候选座位框。
  - 返回 `seats/face_count/rows/cols/method/note/preview_ts`；默认只给候选，`save=true` 才校验保存；运行中 409、无人脸 422、teacher 403；不保存人脸图/身份。
  - UI：主界面“座位标定”卡片新增“自动标定”；标定弹窗新增“自动标定（识别人脸）”，候选填入画布；教师检查后“保存座位”。画布**右键座位框可移除单个座位**（处理误检）。
  - 限制（UI/文档明确）：只检测可见正脸；空座、侧脸/低头、遮挡、后排小脸可能漏检；海报/照片/门口/光影可能误检；自动结果是候选，需教师检查。
- **彩蛋小游戏 NEON CORE 集成**（按 `neon-core/AGENTS.md` + `ai-manifest.json` 契约）：
  - 整个 `neon-core/` 原样复制到 `static/games/neon-core/`；运行时 `index.html`/`style.css`/`game.js` **未修改**（SHA-256 与源一致），未改 neon-core 的声明；集成记录见 `docs/NEON_CORE_INTEGRATION.md`。
  - 彩蛋版本号**出现时**弹 `#easterPromptModal` 问“是否游玩彩蛋小游戏？”；选“开始小游戏”在独立 `iframe` 中加载 `/static/games/neon-core/index.html`（生产不带 `?debug`），显式高度；选“先不玩”只关闭提示。
  - 游戏覆盖层有“关闭游戏”，关闭时 iframe 置 `about:blank`，不读取课堂画面/座位/账号/邀请码；游戏只用自己的 Canvas/Web Audio/localStorage（`neoncore.best.v1`/`neoncore.sound.v1`），无网络请求。
  - Edge 159 无头验证：提示/iframe/开始/暂停/继续/关闭；`?debug` 测试升级三选一/Boss/胜利/结算；390px 手机宿主视口加载；未验证 Firefox/Safari/Android WebView。
- **版本**：程序/安装包/学生模式 → **0.1.8 Alpha.1a**；教师后台 Web → **Web 0.1.5 Alpha.1a**；彩蛋版本号保持 `0.14 Alpha.1a-Beta6-rc1-25th Dec 2026`。
- **彩蛋版本号改为点击版本号 3 次显示**：关于弹窗默认不显示彩蛋行；连续点击 **Web 版本号** 3 次（或连续点击顶栏 Web 版本 3 次）显示；关闭再打开恢复隐藏。顶栏/登录页/页脚/关于同步 Web 0.1.5 Alpha.1a。
- **安装程序**：AppVersion `0.1.8 Alpha.1a`、AssemblyVersion/FileVersion `0.1.8.0`、manifest `0.1.8.0`；文件名 `0.1.8-Alpha.1a`。
- **测试**：40 项通过（39 + neon-core 三运行时文件/宿主 iframe 标记静态检查 1 项；自动标定 3 项；版本断言更新；teacher 自动标定 403）。
- 本机验证：示例画面自动标定可识别 3 个真实正脸并出现误检（截图诚实地展示候选结果）；API 保存/不保存/无人脸/权限；右键移除；UI 三击彩蛋、默认隐藏、关闭重开恢复隐藏；打包版回归。
- 已知：自动标定为启发式候选，非高精度检测；真实教室/摄像头/希沃仍需实测；neon-core 许可为 unspecified（对外分发前请确认授权）；游戏仅在 Edge 验证，其他 WebView 需自测。其他登录/HTTP/权限限制同前。

## v0.1.7 Alpha.1a — 2026-12-25（学生模式状态移到右上角；Web“关于”/版本号）

- **程序版本改为 0.1.7 Alpha.1a**：`app/__init__.py`、窗口标题/左上角、`/api/info`、`/api/state`、登录/邀请码响应、`/api/health`、安装程序（标题/Assembly 0.1.7.0/文件名）统一；文件名 `0.1.7-Alpha.1a`。
- **学生模式状态显示改到右上角**：观察状态/时钟在右上角第一行，音频/模型/摄像头/观察时长在右上角第二行；底部只保留“仅显示画面与状态”说明和 `F11 全屏 · Esc` 提示。标题栏/左上角显示 `v0.1.7 Alpha.1a`。
- **教师后台 Web 版本 = Web 0.1.4 Alpha.1a**：顶栏版本标签、登录页版本、帮助/页脚、关于弹窗统一显示；`/api/state`、`/api/info`、`/api/auth/status`、登录响应新增 `web_version`。
- **顶栏新增“关于”**：弹窗显示 **Web 版本 Web 0.1.4 Alpha.1a**，下面增加**彩蛋版本号** `0.14 Alpha.1a-Beta6-rc1-25th Dec 2026`（黄色虚线小字），以及程序/安装包版本 `0.1.7 Alpha.1a`；`/api/state`、`/api/info` 新增 `easter_egg_version`。
- **安装程序**：AppVersion `0.1.7 Alpha.1a`、AssemblyVersion/FileVersion `0.1.7.0`、manifest `0.1.7.0`；安装提示仍含“首次设置管理员/邀请码/自动登录”；输出文件名 `0.1.7-Alpha.1a`。
- **测试**：36 项通过（新增版本字符串断言：`/api/info` 的 app/web/彩蛋版本、`/api/auth/status` 的 web_version）；本机 Edge 验证学生模式右上角状态、Web 顶栏 Web 0.1.4 Alpha.1a、关于弹窗、登录页 Web 版本；打包版登录/邀请码/学生模式/悬浮窗/停止观察回归通过。
- 已知：Web 版本与程序版本独立维护；彩蛋版本号仅展示，不参与接口/升级判断；登录/邀请码/HTTP 明文等限制同 v0.1.6 Beta 登录更新。

## v0.1.6 Beta — 2026-12-25（登录/邀请码/自动登录更新；仍按指定版本号 v0.1.6 Beta）

- **Web 登录界面**：新增 `static/login.html`。直接访问 `http://本机IP:端口/` 不再需要访问码；未登录时显示登录/首次设置页，登录后才加载教师后台。
- **首次访问设置管理员**：要求填写管理员**名称 + 密码**（≥8 位；PBKDF2-HMAC-SHA256 + 随机盐，明文不落盘；数据在本机 `auth.db`）；首次设置后自动登录并显示一次性**首次登录提醒**（密码保管/自动登录/邀请码/直达地址说明）。
- **登录页**：管理员登录（名称+密码）与**邀请码登录**两个标签；均可勾选**自动登录**；支持手机竖屏；登录错误/锁定/邀请码失效有明确提示。
- **自动登录**：勾选后下发 HttpOnly `co_session` Cookie，Max-Age **14 天**（1209600 秒），服务端会话绑定**客户端 IP**；同一 IP + 同一浏览器 2 周内免登录；未勾选时为 12 小时浏览器会话 Cookie，关闭浏览器需重新登录；换 IP/清 Cookie/换浏览器/超期需重新登录。连续 5 次密码错误锁定该 IP 60 秒。
- **首次登录提醒**：管理员首次设置/首次登录、邀请码首次使用时在后台弹出一次性安全提醒，点“我知道了”后由服务端记录不再弹出。
- **邀请码**：管理员在教师后台“设置 → 登录与邀请码”生成（默认 7 天、1–30 天可调、可多次使用、可复制/撤销）；登录页“邀请码登录”填写邀请码+可选名称即可进入。**角色权限**：受邀教师 `teacher` 可查看画面/提醒、确认/误报/忽略、暂停/开始/停止观察；不能改设置/标定/邀请码/退出程序/防火墙/读取完整 RTSP，状态中 RTSP 打码；管理员 `admin`（含手机/局域网登录）保留全部权限。
- **直达地址**：局域网卡片/日志/悬浮窗复制均为 `http://本机IP:端口/`，不再带 `?token=`；日志不再打印访问码；已移除旧的每启动访问码/`co_token`/`X-Access-Token` 机制。
- **会话/接口**：Cookie `co_session`；API 支持 `Authorization: Bearer <token>` / `X-Session-Token`；新增 `/api/auth/status|setup|login|invite|logout|ack-notice`、`/api/invites`（GET/POST）、`/api/invites/{id}/revoke`；`/api/v1/*` 同步可用。管理员接口（设置/标定/上传/清数据/邀请码/防火墙/退出/完整配置）对 teacher 返回 403；`/api/state` 返回 `auth`、`can_manage`、`first_login_notice`，teacher 的 RTSP 打码。
- **本机内部通道**：`127.0.0.1` 无浏览器会话时仍作为内部管理员通道，供原生学生模式窗口/悬浮窗使用；网页 `GET /` 即使本机也要求登录。这使本机学生窗口、悬浮窗无需保存密码即可继续工作；本机调试 API 仍可用。
- **UI**：顶栏显示登录用户与角色、退出登录；受邀教师隐藏设置/标定/邀请码/局域网卡片；设置新增“登录与邀请码”管理；登录页与手机版适配；修复远程管理员 `renderLan` 的 JS 变量初始化错误（会导致提示“连接中断”）。
- **安装器**：提示/完成文案更新为“首次访问设置管理员名称+密码/邀请码登录/自动登录 2 周”；版本/文件名仍为 v0.1.6 Beta。
- **测试**：36 项（33 → 36：新增 `tests/test_auth.py` 2 项（密码哈希/会话/IP 绑定/14 天/锁定/邀请码）；LAN 测试由 1 项拆为 2 项（首次设置/自动登录/角色/本机内部通道 + 邀请码/teacher 权限）；首页测试改为验证登录页）。打包版登录/邀请码/手机/权限/首次提醒已实测；测试后清理安装。
- **已知/限制**：仍为 HTTP 明文（无 HTTPS/证书）；首个访问者可设置管理员，需尽快在可信设备完成；没有找回密码/多管理员/审计日志/二维码配对；`auth.db` 中邀请码为明文（供管理员显示/复制），泄露请撤销；自动登录不是“同一 IP 任意浏览器免登录”，而是同一 IP + 同一浏览器的 14 天会话；删除 `auth.db` 可重置管理员（丢失邀请码/会话）；学生窗口/悬浮窗依赖本机内部信任。

## v0.1.6 Beta — 2026-12-25（原生学生模式窗口 + 教师 Web 后台 + 手机竖屏 + Android 预留）

- **版本号**：显示/API/安装程序统一为 **v0.1.6 Beta**（文件名为 `0.1.6-Beta`）。
- **主程序改为“真正的程序”**：新增原生 Tkinter“**学生模式**”窗口（`app/student_window.py`）——只显示**干净摄像头实时画面**（无座位框/提醒标记）+ 监控状态（观察中/提醒已暂停/未开始/已结束、音频模式、AI 模型、摄像头连接、观察时长）；支持 F11 全屏、Esc 退出、关闭确认退出；不再自动打开浏览器。
- **保留教师 Web 后台**：提醒/确认/误报/忽略/标定/设置/CSV/退出全部保留在 Web；点击悬浮窗或热键 `Ctrl+Alt+Shift+O` 打开本机教师后台；手机/另一台电脑用悬浮窗“复制局域网链接（手机教师后台）”；远程仍隐藏设置/标定/退出。
- **停止观察**：主界面 `停止观察` 按钮**始终可见**（未开始置灰、观察中红色可点）；`暂停提醒` 只暂停新提醒、观察/采集继续，toast/帮助明确区分；悬浮窗右键新增“停止观察（结束本场）”；停止观察可由教师后台/手机/悬浮窗操作。启动时自动把上次“暂停提醒”重置为开启（按场次而非永久偏好），避免第二天没提醒。
- **手机竖屏适配**：390px 视口单列布局、按钮换行/放大点按区、全屏弹窗、统计两列、事件按钮自适应；远程手机隐藏局域网卡片/设置/标定/标定卡片；视频控件保留“停止观察”“暂停提醒”。用同源 iframe 以真实 390px 视口验证（无头 Edge 最小窗口约 500px 会裁切，不能直接用 390 窗口截图）。
- **Android 预留**：新增版本化 `/api/v1/*`（与 `/api/*` 等价）、`/api/v1/info` 发现、`/api/v1/student` 最小监控状态（不含事件/配置/访问码）、`/api/live.jpg?clean=1` 干净画面、`/stream.mjpg?clean=1` 干净 MJPEG、`X-Access-Token` 认证；文档 `docs/ANDROID_API.md`。
- **安装器**：默认 Program Files/UAC 不变；提示与完成弹窗更新为“学生模式 + 教师后台入口”；快捷方式仍为“课堂观察助手”。
- **测试**：33 项（新增 `/api/v1` 别名、`/api/student` 最小字段、`/api/live.jpg?clean=1`、`/api/info`）；打包版实测：Program Files 安装/防火墙/公共快捷方式、启动学生模式窗口+悬浮窗、教师后台访问、`/api/v1/student` + Header 认证 + clean live（LAN）、停止观察/暂停提醒、关闭/退出。手机竖屏 390px 真实渲染截图通过。
- 已知：学生模式窗口是 Tkinter 原生窗口（不是 WPF/WebView2）；教师后台仍是 Web；未在真实摄像头/希沃/真实课堂/第二台真机上验证；未签名；无卸载器/自动更新。

## v0.1.5 — 2026-12-25（默认安装到 Program Files；修复 LocalAppData 访问被拒绝）

- **问题**：v0.1.4 默认安装到 `%LOCALAPPDATA%\ClassroomObserver`，部分机器/环境下该路径访问被拒绝，安装失败。
- **修复**：
  - 原生 C# 安装程序默认安装位置改为 **`C:\Program Files\ClassroomObserver`**（由 `Environment.SpecialFolder.ProgramFiles` 获取，32 位系统回落 Program Files (x86)）；带 **UAC `requireAdministrator`** 清单，双击请求管理员权限；同时支持改路径/“浏览…”选择可写目录（如 `D:\ClassroomObserver`）。
  - 快捷方式改为**公共桌面/公共开始菜单**（所有用户可见）；安装程序提权后直接添加防火墙规则（不再二次 UAC）；启动主程序时通过 Explorer 以**普通用户权限**启动，避免应用继承管理员令牌。
  - **程序数据与安装目录解耦**：Program Files 下不可写时，数据自动放到 `%LOCALAPPDATA%\ClassroomObserverData`（失败则 `%USERPROFILE%\ClassroomObserverData` → `%PROGRAMDATA%\ClassroomObserverData`）；旧的 LocalAppData/便携版安装若程序目录 `data\` 已存在且可写，继续沿用，避免丢数据。
  - 安装程序提示与错误信息更新：访问被拒绝时提示确认 UAC 或改用“浏览”选择可写目录。
- **验证**：在开发机（Admin，非提升进程；UAC 策略允许自动提权）实际静默安装到 `C:\Program Files\ClassroomObserver`：1282 文件解压、公共快捷方式创建、防火墙规则添加均成功；以普通用户跑 Program Files 中的 exe：数据目录自动为 `%LOCALAPPDATA%\ClassroomObserverData`，局域网 IP/端口自动获取正常；安装器 GUI（默认 Program Files、浏览按钮、数据说明）截图正常；32 项测试全过。
- 版本 0.1.5；安装程序/主程序仍无代码签名（SmartScreen 提示）。

## v0.1.4 — 2026-12-25（修复安装程序 “Could not create temporary directory”）

- **问题**：v0.1.2/v0.1.3 的安装程序是 PyInstaller `--onefile`，启动时要把自身运行库/载荷解压到 `%TEMP%`；在 TEMP 不可写/不存在/被安全软件或组策略限制的机器上，双击会报 `Could not create temporary directory!`（已在本机用无效 TEMP 复现）。
- **修复**：新增原生 **C#/WinForms 安装程序** `installer.cs`（用 Windows 自带 .NET Framework `csc.exe` 编译）：把 `payload.zip` 作为资源内嵌在安装 exe 中，**直接解压到 `%LOCALAPPDATA%\ClassroomObserver`，完全不使用 TEMP 目录**；保留原安装功能（选择快捷方式、UAC 放行防火墙、安装后启动、保留已有 `data\`、静默安装参数、日志）。
- 安装日志改写到 `%LOCALAPPDATA%\ClassroomObserver-install.log`（可用 `--log` 指定），不再依赖 TEMP。
- **验证**：在 `TEMP=Z:\NoSuchTemp` 下：原生安装程序静默安装成功（1282 个文件）；快捷方式创建成功（FullLanguage PowerShell）；GUI 启动/布局正常；安装后的 `ClassroomObserver.exe` 在同样 broken-TEMP 下正常启动并显示自动 IP/端口；32 项自动化测试仍全过。防火墙 UAC 仍无法在开发环境自动化验证。
- 主程序本身保持 onedir（无需 TEMP 解压）；Portable zip 仍作为备用。旧 `installer.py` 保留在源码中作为开发参考，不再作为官方安装包。
- 版本号 0.1.4（主程序/安装程序/发布包）。

## v0.1.3 — 2026-12-25（IP/端口自动获取强化）

- 明确“程序自动获取”：局域网卡片的字段改为 **本机IP（自动）**、**端口（自动）**，说明改为“IP 来自 ipconfig、端口为实际监听端口，无需手动填写”；换网/换端口后卡片随状态轮询自动刷新。
- **修复 Windows 端口占用检测**：`ObserverHTTPServer` 在 Windows 上不再启用 `SO_REUSEADDR`（此前可能与已占用 8765 的其他程序同时绑定，导致“显示 8765 但连不上/被别的程序接走”）；现在 8765 被其他监听占用时会可靠地自动顺延到 8766、8767…，卡片/日志显示实际端口。
- 实测：无参数启动 → 自动 `ipconfig` IP + 8765；独占占用 8765 后无参数启动 → 自动顺延 8766 且卡片/日志/状态为 8766（源码版与打包 exe 均验证）；新增端口独占/回退测试（32 项测试全过）。
- 版本号同步到 0.1.3（主程序/安装程序/发布包）；其余功能同 v0.1.2。

## v0.1.2 — 2026-12-25（Windows exe 安装版 + 局域网访问）

- **新增 Windows 安装程序**：`dist/ClassroomObserver-Setup-0.1.2.exe`（PyInstaller/Tkinter；安装到 `%LOCALAPPDATA%\ClassroomObserver`，无需管理员权限；桌面/开始菜单快捷方式；可选 UAC 放行防火墙；保留已有 `data\`；静默安装参数）。
- **新增主程序 `.exe`**：`ClassroomObserver.exe`（onedir，捆绑 Python 3.12、numpy/opencv/mediapipe/pillow/imageio-ffmpeg、模型、示例、Tkinter/FFmpeg；套壳启动本机服务 + Edge/Chrome app 窗口 + 悬浮窗；同一 exe 以 `--overlay` 运行悬浮窗；`--no-browser/--no-overlay/--port/--host` 保留）。
- **新增局域网访问卡片**：界面顶部显示“连上学校网络后访问 本机IP＋端口 即可访问”；本机 IP 通过真实 `ipconfig` 输出解析（中英文/虚拟网卡过滤/默认网关优先）；端口为实际监听端口（8765 起自动顺延）；显示访问码与完整链接、一键复制；支持 `ipconfig` 其他 IP 提示。
- **局域网安全**：默认监听 `0.0.0.0`；非本机请求必须携带每次启动随机生成的访问码（`?token=` 或 Cookie）；仅本机回环免码；远程端隐藏设置/标定/退出按钮；远程 `/api/state` 中 RTSP 密码打码；`/api/app/quit`、防火墙放行等仅本机可调用。新增登录页。
- **防火墙/退出**：界面“放行端口（管理员）”通过 UAC 添加规则；安装程序用 `New-NetFirewallRule` 添加程序级规则；新增 `/api/app/quit` 与界面/悬浮窗“退出课堂观察助手”，避免无控制台时无法退出。
- **打包适配**：冻结运行时资源从 `_MEIPASS` 读取、数据写到 exe 同级 `data/`；上传路径相对可写目录；默认主程序/源码均局域网模式；日志/错误弹窗适配 windowed exe。
- **测试**：31 项自动化测试（新增 `ipconfig` 解析与 LAN 访问码/远程状态/RTSP 打码测试）；本机通过真实 LAN IP 验证登录页/访问码/Cookie/远程与本地视图；PyInstaller onedir 主程序实测：LAN 卡片、真实模型双人模拟（约 4.3 秒）、确认/打码快照、CSV、`--overlay` 子进程、`/api/app/quit` 同时退出主程序与悬浮窗；Edge 无头模式实际渲染主界面并截图确认局域网卡片（IP/端口/访问码/复制/放行按钮）；安装程序 onefile 静默安装（含保留 data/覆盖、快捷方式测试路径）、GUI 启动与布局、安装后 exe 启动均验证。**未验证**：防火墙 UAC 弹窗/实际规则生效（开发环境无法自动化 UAC）、第二台真机跨设备访问、真实 IP 摄像头/希沃。
- 已知：安装包/主程序未签名（SmartScreen 提示）、无独立卸载器/自动更新；主程序仍是浏览器引擎外壳（非原生 UI）；`onefile` 安装程序在开发沙箱内需提升权限才能解压（普通 Windows 不受此限制；另提供免安装 Portable zip）；真实 IP 摄像头/希沃/第二台设备访问待用户实测。

## v0.1.1 — 2026-12-24（安装修复）

- **修复 `install.bat` 依赖解析失败**：原 `numpy==2.5.5` 与 `opencv-contrib-python==4.12.0.88`（要求 `numpy<2.3`）冲突；改为 `numpy==2.2.6`。已用该组合重跑 27 项测试与真实模型/示例视频验证。
- `requirements.txt` 改为纯 ASCII 注释，避免部分 Windows/pip 的 GBK 解码问题；`install.bat`/`start.bat` 增加 `PYTHONUTF8=1`。
- 重写 `install.bat` 的错误分支（改用标签，避免批处理括号内 `exit /b` 的路径提示），新增依赖 import 检查。
- 其余功能与 v0.1.0 相同。

## v0.1.0 — 2026-12-24（首个可测原型）

### 新增

- 本地 Windows 教师端：视频源（示例/上传/RTSP/USB）、座位标定、实时 MJPEG 标注、提醒卡片、确认/误报/忽略、统计、CSV、设置、隐私说明。
- 检测管线：按座位裁剪 → MediaPipe Pose + Face → 头部朝向/嘴部开合/人脸可见性；FFmpeg 音频管道 + 声学 VAD（不录音）；事件引擎（配对/单人、冷却、证据窗口、仅视觉降级）。
- 证据：确认后保存自动人脸打码快照；误报/忽略不留画面；默认 7 天保留；一键清除事件/快照。
- 希沃旁路：独立置顶悬浮窗、待确认数量、右键暂停/恢复/退出、全局热键 `Ctrl+Alt+Shift+O`、只读检测 `EasiNote.exe`、仅希沃运行时显示。
- 模拟演示：内置“双人对话模拟”（非课堂，约 5–10 秒触发一次疑似交头接耳）。
- 文档：README、调研摘要、测试指南、隐私与边界、设计与阈值、第三方许可。
- 自动化测试 27 项（事件/配置/存储/HTTP API/FakeVision 端到端）；开发期 jsdom UI 冒烟 25 项。
- 真实模型/媒体手动验证：4 人课堂示例（4 脸/visual-only/直播流）；双人对话模拟（真实管线触发事件 → 确认 → 打码快照 → CSV）；合成音频 VAD；RTSP 6s 失败路径；上传/预览/音频模式。

### 决策/限制

- 不做传纸条/递物自动检测；不做人脸身份/声纹/情绪/专注度评分；不自动处分/公开点名。
- 不包含希沃白板原生插件；仅旁路悬浮窗/热键。
- 单麦无方向；后排/侧脸/遮挡可靠度有限；仅视觉模式可信度上限更低。
- 未在真实教室/真实 IP 摄像头/希沃全屏投屏实测；需用户测试机验证。
- 未做登录鉴权/加密/审计/多用户/免安装包；真实试点前需补齐或由学校环境控制。
- MediaPipe 固定 0.10.33（规避 0.10.35+/1.x 的未公开遥测与退出死锁）。
- 在 Windows PowerShell 开发环境验证；`install.bat` 依赖官方 Python/pip 正常网络（当前开发机的 pip/venv 受本机沙箱限制，无法完整走一遍交互式安装脚本；已用等价依赖环境验证 `run.py`、API、模型与示例视频）。

### 已知问题

- 仅视觉模式对后排/侧脸/低头容易漏报；有音频时对老师讲话/齐读可能误报。
- 座位为规则网格生成，不规则座位需重新生成/调整区域；暂无逐个拖拽。
- 上传视频不会随“清除事件”删除；需手动清理 `data/uploads/`。
- 事件快照未加密；配置中 RTSP 密码明文；仅适合受控本机。
- 视频大于约 4K/30 人时 CPU 可能吃紧；以界面/日志为准。
