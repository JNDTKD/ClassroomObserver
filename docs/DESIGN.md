# 设计与实现说明（v0.1.9-Beta.1i1f）

## 1. 架构

```
┌──────────────── 教室 PC（本地，默认 127.0.0.1:8765）────────────────┐
│                                                                      │
│  视频源                 分析管线                          教师端       │
│  ┌───────────┐     ┌───────────────────────┐      ┌────────────────┐  │
│  │ 示例/文件  │────▶│ VideoSource（实时播放）│      │ 浏览器 UI       │  │
│  │ RTSP 摄像头│     │          │            │      │ - 实时画面     │  │
│  │ USB 摄像头 │     │          ▼            │      │ - 提醒/确认    │  │
│  └───────────┘     │ VisionEngine（按座位）  │      │ - 标定/设置    │  │
│                    │  Pose + Face (MediaPipe)│      │ - CSV          │  │
│  音频（可选）       │          │            │      └───────▲────────┘  │
│  ┌───────────┐     │          ▼            │              │           │
│  │ FFmpeg    │────▶│ TalkingEventEngine     │      HTTP API / MJPEG      │
│  │ 16k PCM   │     │ 配对/单人/冷却/证据窗口 │      ┌───────┴────────┐  │
│  │ VAD（不存）│     └──────────┬────────────┘      │ http.server     │  │
│  └───────────┘                │                   │ 静态页面/API     │  │
│                               ▼                   └───────┬────────┘  │
│                    ┌────────────────────┐                │           │
│                    │ Store (SQLite)      │◀───────────────┘           │
│                    │ 事件/快照/CSV/保留   │                            │
│                    └────────────────────┘                            │
│                                                                      │
│  独立进程：overlay.py（Tkinter 悬浮窗 + 热键）──读取 /api/overlay      │
└──────────────────────────────────────────────────────────────────────┘
```

- 单进程 Python + 标准库 `ThreadingHTTPServer`（无 FastAPI/Node 依赖）；教师后台为无构建的静态 HTML/CSS/JS；可离线运行（安装后）。
- **v0.1.9-Beta.1i1f 双界面**：主程序启动原生 Tkinter“学生模式”窗口（独立子进程 `app/student_window.py`，只显示干净实时画面 + 监控状态）与悬浮窗；教师后台 Web 保留全部教师功能。学生窗口通过本机 `/api/v1/student` + `/api/v1/live.jpg?clean=1` 读取数据；不再自动打开浏览器。悬浮窗点击/热键打开教师后台。
- 所有画面/音频在本机处理；不调用云服务；不发送遥测（MediaPipe 固定 0.10.33；见第三方声明）。
- 登录/邀请码/角色见第 9.2 节；默认监听 `0.0.0.0` 供局域网（非本机请求需登录），本机回环内部通道用于学生窗口/悬浮窗。

## 2. 采集

### 2.1 视频源（`app/video_source.py`）

- `sample`：内置 Intel 四人示例；`sample_real`：真实教室低清晰示例（`classroom_real.mp4`，Mixkit 受限许可）；`file`：上传/本地视频；`rtsp`：教室 IP 摄像头；`webcam`：本机/USB 摄像头。
- RTSP：`cv2.VideoCapture(url, CAP_FFMPEG, [CAP_PROP_OPEN_TIMEOUT_MSEC=6000, CAP_PROP_READ_TIMEOUT_MSEC=6000])`，强制 TCP；失败约 6 秒返回可读错误；运行中断线会尝试重连。
- **文件实时播放**：分析循环只有 ~5 fps，而视频 25–30 fps；不能“每个分析 tick 读一帧”（17 秒视频会变 100 秒）。实现按墙钟计算目标帧并向前解码跳过，保证 17.5 秒片约 17.5 秒播完；`loop` 可循环；`speed` 可调。
- 预览抓拍：`grab_preview()` 取首帧；RTSP 最多尝试 5 帧；超时 6 秒。
- 显示/分析帧宽度上限 1600（4K 输入会等比缩小；1080p 不缩）。

### 2.2 音频（`app/audio.py`）

- 仅 `file/sample/sample_real/rtsp` 支持；`webcam` 不读音频（当前没有独立麦克风入口）。真实教室示例无音轨，会显示仅视觉/无音频。
- `imageio-ffmpeg` 自带 FFmpeg（找不到则系统 `ffmpeg`）；参数：16 kHz、单声道、s16le；文件源加 `-re` 按原速；RTSP 加 TCP + `-timeout 6s`。
- 每 100ms 计算 RMS→dBFS；VAD：
  - 噪声底 = 最近 30s 的 20 分位；阈值 = `max(-42 dB, 噪声底+8 dB)`；
  - 连续/高噪声时用 2s 窗口 dB 标准差（≥1.5 dB）作为“语音包络”补充；
  - 200ms 连续超阈值才置 speech=true，1.2s 静音才置 false。
- **只保留 dB/噪声底/语音活动状态在内存**；不录音、不转写、不建声纹；不写文件。
- 单麦没有方向；音频只做辅助证据，不用于座位定位/单独触发提醒。
- 已用合成音（断续正弦、连续正弦）验证 VAD 开关；真实课堂噪声/童声/重叠需校准。

## 3. 座位级视觉（`app/vision.py`）

- 每个座位框扩展：左右 10% 宽、上 12% 高、下 5% 高；裁剪后按高度缩放到 480–720px（低于 480 放大，高于 720 缩小；Face Landmarker 在 <400px 时漏检明显）。
- MediaPipe Tasks（IMAGE 模式，CPU）：
  - `PoseLandmarker` lite：`num_poses=2`、检测/存在/跟踪置信度 0.25；
  - `FaceLandmarker`：`num_faces=2`、置信度 0.20、`output_face_blendshapes=True`。
- 头部转向：优先用 pose 双耳-鼻尖相对位置（耳朵不可见时用肩-鼻）；退化用 Face Mesh 鼻尖/双颊；`turn = (nose.x - 中线.x)/跨度`，±1.6 截断；+ 表示朝画面右。
- 嘴部：优先 `jawOpen` 表情系数；没有 blendshape 时退化用内外唇/嘴角几何比。
- 不做身份 embedding/人脸比对；但会处理面部关键点（属个人信息，见隐私文档）。
- **低清晰度/模糊画面增强（v0.1.9-Beta.1i1f）**：首选 MediaPipe 未检出脸时，对裁剪图做 CLAHE+轻锐化后再跑一次 FaceLandmarker；仍未检出时调用 `app/face_detect.py` 的 YuNet 在裁剪图上兜底，得到人脸框并设置 `present/face_seen/face_visible`。该兜底不产生 `mouth_open`；`turn` 仍可来自 Pose。因此模糊脸只用于占用/可见性，不单独触发提醒。
- 性能（本机）：模型初始化 ~0.36s；每座位 pose+face 约 80–90ms；4 人示例每分析 tick 约 30–200ms；低清兜底/空座会额外跑 YuNet，实测单座位约 0.5–1.0s（CPU）。你的 CPU 可能不同；以界面“循环 xx ms”/日志为准。
- 失败兜底：某个座位分析异常只跳过该座位；全部模型失败时在 UI 显示错误，不崩溃。

## 4. 采样与事件（`app/pipeline.py`、`app/events.py`）

### 4.1 采样预算

- 目标分析帧率 5 fps（可 2–8）；总座位分析速率 `rate = min(10, max(8, N/0.8))` 次/秒；座位间隔 `max(0.65, N/rate)` 秒；每 tick 最多 `ceil(rate/fps)` 个座位。
  - 小班（2–8 人）：两个座位常在同 tick 处理，约每 0.8s 一轮；
  - 30 人：约 10 次分析/秒，每座约 3s 一轮（事件证据窗口相应加宽到 5s）；
  - 更多座位：仍约 10 次/秒，避免 CPU 被占满。
- 每次 tick 把各座位最新观测交给事件引擎；相同时间戳不重复入历史；超过 `stale_seconds` 的观测失效。

### 4.2 线索与阈值

灵敏度（`app/config.py`）：

| 灵敏度 | 最短触发 | 冷却 | 嘴部幅度阈值 | 转头阈值 | 配对最大中心距 |
|---|---:|---:|---:|---:|---:|
| low | 4.0s | 30s | 0.20 | 0.28 | 0.28 |
| medium（默认） | 3.0s | 20s | 0.14 | 0.22 | 0.30 |
| high | 2.2s | 15s | 0.10 | 0.16 | 0.32 |

- `stale_seconds = clamp(N/6, 3, 6)`；`mouth_memory = max(4, stale)`；嘴部窗口 = `stale+0.5`；转头取最近 3 个样本中位数；静音宽限 1.6s。
- **配对**（同排、相邻列、中心距≤阈值）：
  - 两人都朝向对方：`ta ≥ 0.35*阈值` 且 `tb ≤ -0.35*阈值`，且至少一边 `≥ 阈值`（允许一人是较弱的倾听者）；
  - 至少一人嘴部运动（近期范围≥阈值，或处于 mouth_memory 内）；
  - 有音频：需在最近 2s 有语音活动，或两人都在动嘴；无音频：仅视觉，阈值/可信度上限更保守；
  - 触发后同一段持续交流只出一条；冷却从触发时刻起算。
- **单人**：
  - 嘴部运动 + 头部偏离前方（`|turn| ≥ 0.8*阈值`）；有音频还需语音活动；无音频时仅视觉；
  - 同样持续约 3s 后触发；被配对占用的座位不重复出单人事件。
- **仅视觉模式**：无音频；可信度上限 0.68–0.70，原因带“仅视觉判断，可靠度有限”；UI 会标“仅视觉”。
- **不做**：以音频单独触发、以人脸身份触发、以“有声音”直接点名座位。

### 4.3 事件状态机

- 每个候选（pair/single）维护 `active/since/last_true/emitted/event_id/cooldown/peak/reasons`。
- 证据首次满足 → 开始计时；持续到最短时长且冷却已过 → 产出事件（pending）。
- 事件持续期间每约 1s 更新 end_ts/duration/confidence；证据消失超过 grace → 结束，更新最终时长。
- 同一段只发一次事件；结束后需过冷却才可能再发。
- 规则是工程近似，不是行为科学结论；老师确认是最终判断。

## 5. 证据与存储（`app/draw.py`、`app/store.py`、`app/pipeline.py`）

- 事件触发瞬间：取当前帧 → 对**所有座位**的人脸/头部框（没有则座位上部）做马赛克（18px 强度，带轻微模糊）→ 叠加座位框/“疑似交谈”标签/时间/“人脸已打码”水印 → JPEG(78) 存内存。
- 老师确认 → 写 `data/evidence/<session>/<event>.jpg` 并记录；误报/忽略 → 丢弃；未确认 → 内存最多保留 `evidence_hold_seconds`（默认 180s）和 80 条；会话停止后仍可短期确认（服务重启会丢）；不写磁盘。
- 事件元数据（含 pending）写 SQLite；确认快照路径才写。CSV 含状态/座位/时间/时长/可信度/原因/备注；默认保留 7 天；启动清理；UI 可清除全部事件/快照。
- **v0.1 未做**：证据加密、访问审计、逐条删除、导出水印、HTTPS、找回密码/多管理员、审计日志（v0.1.9-Beta.1i1f 已有基础登录/邀请码/角色）。

## 6. HTTP API（`app/server.py`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/`、`/static/*` | 未登录返回 `login.html`；登录后教师后台；静态资源公开 |
| GET | `/api/auth/status` | 首次设置/登录状态（公开） |
| POST | `/api/auth/setup`、`/login`、`/invite`、`/logout`、`/ack-notice` | 首次设置管理员/登录/邀请码/退出/确认首次提醒 |
| GET/POST | `/api/invites`、`/api/invites/{id}/revoke` | 邀请码管理（仅 admin） |
| GET | `/api/state` | 运行/会话/源/音频/统计/事件/配置/希沃状态 + `auth`/`can_manage`/`first_login_notice` + `web_version`/`easter_egg_version` |
| GET | `/api/overlay` | 悬浮窗轻量状态 |
| GET | `/api/events`、`/api/events.csv` | 事件/CSV |
| GET | `/api/events/{id}/snapshot` | 已确认打码快照 |
| GET | `/api/preview.jpg`、`/api/preview` | 抓拍图/状态 |
| GET | `/stream.mjpg` | MJPEG 实时流 |
| POST | `/api/session/start`、`/stop` | 开始/停止 |
| POST | `/api/config` | 修改源/灵敏度/隐私/希沃设置；切换源会清空座位（示例视频自动载入 4 座；显式提供 seats 可保留）；仅 admin |
| POST | `/api/seats` | 保存座位（停用时）；仅 admin |
| POST | `/api/calibration/auto` | 从当前预览自动建议座位（仅 admin；默认候选，`save:true` 校验保存；运行中 409；无人脸 422）；`{mode:"recognize"}` 启用座位识别（人脸+人物/椅子，返回 person/chair/empty_count 与 `seat_model`） |
| POST | `/api/preview/refresh` | 抓拍首帧 |
| POST | `/api/source/upload?name=...` | 上传视频（原始 body，≤600MB）；仅 admin |
| POST | `/api/alerts` | 暂停/恢复提醒（可运行中调用） |
| POST | `/api/events/{id}/review` | `confirm` / `false_positive` / `ignore` |
| POST | `/api/data/clear` | 清除事件/快照/会话；仅 admin |
| POST | `/api/network/allow-firewall` | 仅 admin：UAC 放行当前端口（`netsh`） |
| POST | `/api/app/quit` | 仅 admin（或本机内部通道）：停止服务/悬浮窗/学生窗口并退出主程序 |
| GET | `/api/health` | 健康检查（局域网也可见，仅版本/时间） |
| GET | `/api/info` | Android/移动端发现：API v1、能力、端点（公开） |
| GET | `/api/student` | 学生模式最小监控状态（无事件/配置/密码） |
| GET | `/api/live.jpg`、`?clean=1` | 当前标注/干净实时 JPEG（未开始时回退预览） |
| GET | `/api/v1/*` | 版本化别名（与 `/api/*` 等价）；`/api/v1/stream.mjpg` → MJPEG；Android 预留 |

- 默认监听 `0.0.0.0`；网页请求需登录（Cookie `co_session`；原生端 `Authorization: Bearer`/`X-Session-Token`）；首次访问设置管理员；详第 9 节。未登录时 `/` 返回 `login.html`；未登录 API 返回 401（`/api/auth/status`、`/api/health`、`/api/info` 除外）。本机回环无会话时为内部通道（学生窗口/悬浮窗/本机测试）；网页 `/` 即使本机也要求登录。
- RTSP 密码不会写日志；`/api/state`/`/api/config` 会返回给本地 UI（同机用户可见）。
- MJPEG 画面为带标注的 JPEG；无原始流接口。

## 7. 希沃旁路（`app/overlay.py`）

- 独立 Tkinter 进程；`overrideredirect` + 置顶 + 0.97 透明；可拖动；点击打开面板；右键菜单暂停/恢复/退出。
- 轮询 `/api/overlay`（1.5s）；显示待确认/观察中/已暂停/已结束/服务未连接；可“仅希沃运行时显示”；可选提示音（新待确认增加时 `MessageBeep`）。
- 热键：`Ctrl+Alt+Shift+O`，Win32 `RegisterHotKey` + `GetMessageW`；失败静默（仍可点击悬浮窗/浏览器）。
- `EasiNote.exe` 检测：`tasklist` 查询，缓存 3s；只读，不注入/不修改。
- 未做：原生插件、UI 自动化、UIAccess 置顶；全屏/投屏被遮挡是已知限制。

## 8. 测试

- 单元/集成（`tests/`，43 项）：
  - `test_events.py`：配对（有/无音频、倾听者）、视觉-only 上限、单人需转头、正面不触发（含音频）、冷却/重启、嘴部恒定不触发、示例座位配对；
  - `test_config.py`：座位校验/裁剪、灵敏度、源类型、URL 脱敏；
  - `test_store.py`：确认/误报/快照删除/CSV/保留/清空/无效 action；
  - `test_pipeline_api.py`：FakeVision 驱动完整 API（预览、开始、事件、确认、快照、CSV、暂停/恢复、误报、配置/座位、清除）；Mock 真实 HTTP 服务器；
  - `test_network.py`：`ipconfig` 中英文输出解析、真实网卡优先/虚拟网卡过滤；LAN 首次设置/登录 Cookie（Max-Age=14 天）/会话 IP 绑定/管理员接口/邀请码登录/受邀教师 403/RTSP 打码/退出/本机内部通道（本机经 LAN IP 实测）；端口被其他监听独占时 `create_server` 必须抛 `OSError`（Windows 禁用 `SO_REUSEADDR`，保证自动顺延）。
  - `test_auth.py`：PBKDF2 哈希不落明文、首次设置一次性、错误密码/锁定、14 天 vs 12 小时会话、IP 绑定、首次提醒确认、邀请码生成/复用/撤销/过期、teacher 角色、token 哈希不落盘。
  - `test_pipeline_api.py` 新增：`/api/info` 版本断言（`0.1.9-Beta.1i1f` / `Web 0.1.5 Alpha.1a` / 彩蛋版本号）、`/api/student` 最小字段（无 events/config/network/pending_count）、`/api/live.jpg?clean=1`、`/api/v1/*` 别名（GET/POST）；首页无会话时是登录/设置页。`test_network.py` 另断言 `/api/auth/status` 的 `web_version`。
- 开发期 UI 验证（交付包已移除探针）：Edge 无头模式加载真实服务+真实页面，检查首次设置页、登录页、管理员/受邀教师界面、首次登录提醒弹窗、设置→登录与邀请码、手机 390px 登录/管理员/受邀教师界面；同源探针仅用于截图。
- `.exe` 验证：PyInstaller onedir 构建；首次设置管理员、登录/自动登录/邀请码/受限角色、学生模式窗口+悬浮窗同时启动；真实模型运行双人模拟（约 4.3 秒触发）、确认、打码快照、CSV；`/api/app/quit` 同时退出主程序与悬浮窗。安装程序静默安装、覆盖安装（保留 data/ 与 auth.db）、快捷方式、GUI 启动/布局截图；安装后 exe 启动与 API 验证。未验证：防火墙 UAC/规则生效、第二台真机/校园 Wi-Fi 访问。
- 真实模型/媒体手动验证（本机）：
  - 4 人课堂示例：4 座位均有 pose，4 张脸（480px crop 下）；visual-only；无事件；直播流正常；
  - 双人对话模拟：真实管线约 3–8 秒产出“疑似交头接耳”，确认后打码快照、CSV、悬浮窗正常；
  - 合成音频：断续正弦 VAD 开关正常；连续正弦不误判为语音；
  - RTSP 失败：约 6s 返回错误，不崩溃；上传视频路径/预览/音频模式正常。
- **未验证**：真实教室、真实 IP 摄像头画面/音频、希沃真实全屏/投屏、真实学生误报/漏报、长期运行/多用户/断电恢复。

## 9. 局域网访问、认证与 `.exe` 打包

### 9.1 本机 IP 与端口

- `app/network.py` 运行 `ipconfig`，按空行/适配器头分块解析 `IPv4` 行；支持中文/英文 Windows；过滤 `127.*`、`169.254.*`、`0.0.0.0` 等。
- 评分：有默认网关 +100；非虚拟网卡 +50；虚拟网卡（VMware/VirtualBox/vEthernet/WSL/Hyper-V/VPN/TAP/Tailscale/ZeroTier 等）-200；有线/无线 +10；私网段加分；`ipconfig` 解析不到时才用路由探测兜底。本机实测：`192.168.1.235`（真实以太网）排在 `192.168.233.1`/`192.168.199.1`（VMware）之前。
- 端口为 `create_server` 实际绑定的端口（8765 起顺延）；`AppState.port` 在绑定后更新；`run.py` 传给日志/界面；LAN URL 使用实际端口。
- `network` 状态包含 `lan_ip`、`lan_ips`、`adapters`、`port`、`lan_url`（纯 `http://IP:端口/`，无访问码）、`local_url`、`login_required`、`firewall`。IP 缓存 8 秒、防火墙状态缓存 20 秒。

### 9.2 认证模型（v0.1.9-Beta.1i1f 登录/邀请码）

- 服务默认监听 `0.0.0.0`；`GET /` 未登录时返回 `static/login.html`；登录后才返回教师后台。API 未登录返回 401（`/api/auth/*`、`/api/health`、`/api/info` 除外）。本机回环无会话时为**内部通道**（学生窗口/悬浮窗/本机测试依赖，权限等同 admin）；网页 `/` 即使本机也要求登录。这意味着能本机运行任意程序的人仍可绕过 Web 登录（本机信任边界）。
- `app/auth.py` + `auth.db`（位于数据目录）：`meta`（管理员名称/盐/哈希/迭代次数/首次提醒待确认）、`sessions`（token SHA-256、role/name/IP/创建/过期/auto_login/first_login/invite_id）、`invites`（code/code_norm/label/创建/过期/撤销/使用次数/最后使用）。
  - 密码：`PBKDF2-HMAC-SHA256`，260,000 次 + 16 字节随机盐；仅存哈希。登录失败按 IP 计数，5 次锁定 60 秒（内存计数）。
  - 会话：`secrets.token_urlsafe(32)`，DB 只存 SHA-256；`auto_login` 14 天、`false` 12 小时；`co_session` 为 HttpOnly + SameSite=Lax；**绑定 IP**（`get_session` 校验 IP，不符即失效）；浏览器用 Cookie，原生端用 `Authorization: Bearer` 或 `X-Session-Token`。
  - 角色：`admin`（名称/密码）/`teacher`（邀请码；可看/确认/暂停/开始/停止；admin-only 路径返回 403；RTSP 打码）。
  - 邀请码：8 位 `ABCD-EFGH`（字母表去掉易混字符）；默认 7 天（1–30），可多次使用，管理员可撤销；首次使用时 session `first_login=1`。`auth.db` 中为明文（供管理员显示/复制）。
  - 首次提醒：`meta.first_login_pending` 在首次设置时置 1；登录/创建会话时带入；`/api/auth/ack-notice` 清除（邀请码为每个会话首次使用有 1 次提醒）。
  - 首次设置 `/api/auth/setup` 仅当无管理员时成功；首个访问者可设置（安全边界：请在可信设备上尽快完成）；`/api/auth/status` 公开。
  - 忘记密码：删除 `auth.db` 重置（丢失邀请码/会话；事件/快照/配置保留）。
- 角色/路径守卫：admin-only = `/api/config`、`/api/seats`、`/api/calibration/auto`、`/api/source/upload`、`/api/data/clear`、`/api/invites*`、`/api/network/allow-firewall`、`/api/app/quit`；GET `/api/config`、`/api/invites` 也仅 admin。teacher 可使用 state/events/live/stream/review/session/alerts/snapshot/CSV。admin 远程可管理全部；teacher 远程 UI 隐藏设置/标定/退出/邀请码/局域网卡片。
- `/api/state` 增加 `auth{role,name,auto_login,expires_at,internal}`、`can_manage`、`first_login_notice`；admin 状态含完整 RTSP，teacher 打码；`client_local`/`remote` 保留。`/api/auth/status` 返回 `setup_required`、`authenticated`、`user`、`first_login_notice`。
- 登录/邀请码错误：`400` 参数、`401` 凭据/邀请码/未登录、`403` 角色、`409` 已设置、`429` 锁定。邀请码登录返回 `teacher` 会话。
- 仍为 **HTTP 未加密**；仅限可信校园内网；无 HTTPS/找回密码/多管理员/审计/二维码配对。这是原型安全边界，正式部署需补 HTTPS、审计、设备管理。
- 防火墙：安装程序用 `New-NetFirewallRule` 添加程序级入站规则（UAC 一次）；教师后台按钮用 `netsh` 添加当前端口规则（UAC）；状态用 `netsh show rule` 查询，无权限时为 unknown，界面显示放行按钮；仅 admin 可调用。

### 9.3 `.exe` 打包

- `PyInstaller` onedir 构建 `ClassroomObserver.exe`：捆绑 Python 3.12、numpy/opencv/mediapipe/pillow/imageio-ffmpeg、FFmpeg、Tcl/Tk、模型/示例/静态资源；约 366MB 解压。`--windowed` 无控制台；异常用 MessageBox 提示并写日志。
- 冻结路径：`util.ROOT = _MEIPASS`（资源：`static/assets/models`，onedir 下为 `_internal`）；`util.APP_HOME = exe 目录`（数据优先 exe 同级 `data/`；Program Files 安装时改用用户目录，见下）；`config.resolve_path` 同时查 APP_HOME 与 ROOT；上传路径相对 APP_HOME。
- 同一 exe 作为子进程：`run.py` 检测 `--overlay` → 调用 `app.overlay.main()`；检测 `--student-window` → 调用 `app.student_window.main()`；主进程用 `[sys.executable, "--overlay"/"--student-window", "--port", N]` 启动；退出时终止学生窗口与悬浮窗。
- **教师后台打开方式**：默认不再自动打开浏览器；点击悬浮窗/热键 `Ctrl+Alt+Shift+O` 由 `webbrowser.open` 打开本机教师后台；`--open-web` 可在启动时同时打开；手机用局域网链接。检测/存储仍全在本机；不是云端页面。学生模式窗口是原生 Tkinter，不是 WebView/浏览器。
- **原生安装程序（v0.1.9-Beta.1i1f，`installer.cs`）**：C#/.NET Framework 4.x WinForms，使用 Windows 自带 `csc.exe` 编译；把 `payload.zip` 作为托管资源内嵌在 Setup exe 中，用 `ZipArchive` **直接解压到安装目录**，不经过 `%TEMP%`；因此不会出现 PyInstaller onefile 的 `Could not create temporary directory`。
  - 默认安装目录 `C:\Program Files\ClassroomObserver`（`SpecialFolder.ProgramFiles`，32 位回落 `ProgramFilesX86`）；`installer.manifest` 声明 `requireAdministrator`，双击弹 UAC；目录页可编辑路径/下拉选择磁盘（**不使用 FolderBrowserDialog，保证流程只有一个窗口**）。
  - **单窗口四页向导**（`SetupForm` 内四个 Panel 切换；不弹第二个安装窗口）：欢迎页（“欢迎使用课堂观察助手 v0.1.9-Beta.1i1f 安装程序”+ 稍小“点击下一步以开始安装”）→ 目录页（“请选择安装目录”）→ 进度页（进度条上方“正在复制文件…”/已复制数；`ExtractPayload` 回调进度）→ 完成页（“安装完成”；小字选项默认全选：桌面快捷方式/开始菜单快捷方式/防火墙）。点击“完成”后应用所选选项、刷新 Shell 图标缓存、关闭窗口并启动主程序；不再区分“开始安装/重新安装”按钮。
  - 提权后：快捷方式写公共桌面/公共开始菜单（WScript.Shell，所有用户可见）；防火墙直接 `New-NetFirewallRule`（不再二次 UAC）；安装后通过 `explorer.exe` 启动主程序，避免应用继承管理员令牌。完成页选项在点击“完成”时应用（复制在进度页完成）。
  - **图标/任务栏**：`app/winicon.py` 在创建 Tk 窗口前设置 `SetCurrentProcessExplicitAppUserModelID("ClassroomObserver.Teacher.Desktop")`；学生模式与悬浮窗都调用 `iconbitmap` + `iconphoto` + Win32 `WM_SETICON`；安装程序 exe 嵌入 `assets/icon.ico`、快捷方式 `IconLocation=exe,0`，完成后调用 `ie4uinit.exe -show`/`SHChangeNotify` 刷新图标缓存。用于修复任务栏显示 Python/Tk 默认图标。
  - **版本分工**：`v0.1.9-Beta.1i1f` = 纯单文件完整安装版，不需要媒体包；`v0.1.9-Beta.1i2f` = 双文件安装版，完整功能必须安装媒体包。
  - **单文件完整版 Beta.3d1f**：`installer.cs` 默认编译；`AppVersion=0.1.9-Beta.1i1f`、`EnableMediaPack=false`、`FullEmbedded=true`；`payload_3d1f_full.zip` 包含完整应用（FFmpeg、两个示例、OpenCV、MediaPipe、YuNet+YOLOX 模型、全部运行依赖与两个节日彩蛋三页）。安装器 **166,414,336 字节**；目录页/完成页注明“音频检测 + 示例视频已内嵌，无需媒体包”；不会读取外部媒体包。
  - **双文件版 Beta.3d2f**：`installer.cs` 用 `/define:CORE_ONLY` 编译；`AppVersion=0.1.9-Beta.1i2f`、`EnableMediaPack=true`、`FullEmbedded=false`；`MediaPackName=ClassroomObserver-Media-Pack-0.1.9-Beta.1i2f.zip`。核心负载约 **79.1MB（<80MB）**：移出 FFmpeg、两个示例视频、`opencv_videoio_ffmpeg4120_64.dll`、PIL AVIF/WebP/ImageCms、**YOLOX-nano 模型**，并排除 `static/games/festival-pages/`；移除 `numpy.libs` 重复副本（保留顶层 `libscipy_openblas64_*`）；只保留自动标定/回退使用的两个 Haar 级联；不打包游戏文档/截图；**保留 YuNet（约 0.23MB）在核心**。媒体包约 **77.7MB（14 个文件，含 YOLOX-nano、真实教室示例、两个节日彩蛋三页）**。Setup 在自身目录/当前目录查找 Beta.3d2f 媒体包（或 `--media-pack`），找到后在同一进度页显示“正在安装媒体组件…”并复制；找不到时核心仍安装，但音频降级仅视觉、示例视频不可用、两个新彩蛋入口禁用、座位识别回退为纯人脸候选（`audio.find_ffmpeg` 回退系统 FFmpeg）。
  - **Beta.3d2f 压缩结果**：核心安装器 **79,105,536 字节**（约 75.4 MiB）；媒体包 **77,739,827 字节**（约 74.1 MiB）；ZIP/Deflate 由 C# 自行解压，不依赖 7-Zip。
  - 媒体包缺失/更新说明：覆盖安装会清空 `_internal` 再重装，完整功能应把 Beta.3d2f 媒体包与 Setup 放在同目录；`--silent` 同样自动查找；日志记录“已安装媒体组件”或“未找到媒体组件包”。Beta.3d1f 不需要此步骤。
  - 验证：使用隔离目录与 asInvoker 测试构建（同一源码/负载，交付安装器为 requireAdministrator）验证安装负载：单文件解压 1302 文件，安装目录有 FFmpeg/两个示例/YuNet/YOLOX/festival-pages；双文件核心 1262 文件 + 媒体包 14 文件 = 1276 文件，安装目录有 FFmpeg/两个示例/视频解码 DLL/YuNet/YOLOX/festival-pages；核心-only（无媒体包）不包含 YOLOX/示例/彩蛋，`/api/info` 返回 `app_version=0.1.9-Beta.1i2f`。当前会话无交互式 UAC，未把最终 requireAdministrator 安装包安装到 Program Files。节日彩蛋的浏览器验证见 `docs/FESTIVAL_PAGES_INTEGRATION.md`。
  - **节日彩蛋与测试版提示**：教师后台“关于”三击彩蛋版本后，彩蛋面板提供 NEON CORE / 刘德华解冻进度 / 互动圣诞树三个入口；节日页面以同源 iframe 加载，源页未修改。安装器窗口、教师后台页脚、学生模式窗口右下角显示红色小字“此程序仍处于测试版，出现问题请及时反馈”。
  - 静默参数 `--silent --target <目录> --no-shortcuts --no-firewall --no-launch --log <文件>`；日志默认 `%LOCALAPPDATA%\ClassroomObserver-install.log`。
  - 编译命令示例（Beta.3d1f 单文件）：`csc /target:winexe /codepage:65001 /win32icon:assets\icon.ico /win32manifest:installer.manifest /resource:payload_3d1f_full.zip,payload.zip ... /out:ClassroomObserver-Setup-0.1.9-Beta.1i1f.exe installer.cs`；Beta.3d2f 双文件：同命令加 `/define:CORE_ONLY`，资源为 `payload_3d2f_core.zip`，manifest 版本 0.1.8.7；媒体包 `ClassroomObserver-Media-Pack-0.1.9-Beta.1i2f.zip` 是独立文件，不内嵌。最终两个安装程序均已嵌入 `assets/icon.ico` 与 UTF-8 代码页。
- **数据目录解耦**：冻结版启动时选择可写数据目录（`config._default_data_dir`）：`CO_DATA_DIR` → 程序目录 `data\`（若已存在且可写，或不在 Program Files 且可写）→ `%LOCALAPPDATA%\ClassroomObserverData` → `%USERPROFILE%\ClassroomObserverData` → `%PROGRAMDATA%\ClassroomObserverData`。因此 Program Files 安装不会往 Program Files 写数据，便携版/源码版仍用程序目录 `data\`；界面/日志显示实际数据目录。
- 旧 `installer.py`（PyInstaller onefile/Tkinter）保留作开发参考，不再作为官方安装包；其 onefile 需要 TEMP。当前发布不含单文件 Portable zip。
- 验证记录：`TEMP=Z:\NoSuchTemp` 下的原生安装器静默安装（历史 Beta.3c 版）通过；本版在隔离目录用 asInvoker 测试构建验证负载解压与运行：单文件 1302 文件、双文件 1262 + 媒体包 14 = 1276 文件；启动打包版并完成真实模型座位识别/保存（Edge 无头，隔离数据目录），43 项测试通过；节日彩蛋的浏览器验证见 `docs/FESTIVAL_PAGES_INTEGRATION.md`。**v0.1.9-Beta.1i1f/3d2f 最终提权安装包未在本机 Program Files 重装**（当前会话无 UAC）；此前版本在 Program Files 的安装/启动、数据目录落到 `%LOCALAPPDATA%\ClassroomObserverData`、学生模式+悬浮窗、登录/邀请码、LAN 认证、`/api/v1/student`、clean live 等验证记录仍适用（相关逻辑本版未改）。安装程序/主程序均无代码签名。
- 退出：`/api/app/quit` 延迟 0.35s 调 `server.shutdown()`；主进程 finally 停管线/学生窗口/悬浮窗/存储；学生窗口关闭确认、教师后台设置与悬浮窗菜单均可退出。
- 当前未做：代码签名、独立卸载器、自动更新、单实例检测、托盘、原生 WebView2/Tauri 外壳。安装包/主程序可能触发 SmartScreen/杀毒误报。

### 9.4 学生模式窗口、手机竖屏与 Android 预留

- **学生模式窗口**（`app/student_window.py`）：Tkinter 原生窗口（非 WebView/浏览器），由 `run.py` 以子进程启动（冻结版 `ClassroomObserver.exe --student-window --port N`，源码 `python -m app.student_window --port N`）；默认最大化，F11 全屏 / Esc 退出全屏；关闭按钮确认后调用 `/api/app/quit` 退出整个程序。
  - 数据来源：轮询本机 `/api/v1/student`（约 0.8s）与 `/api/v1/live.jpg?clean=1`（约 8–9fps，JPEG）；走本机内部通道，不直接访问摄像头，不读事件/配置/密码/邀请码。
  - 画面：`pipeline.latest_clean_jpeg`（分析线程在标注前额外编码的干净帧，无座位框/提醒标记）；主程序退出时 `run.py` 终止学生窗口与悬浮窗。
  - 状态：观察中/提醒已暂停/未开始/已结束、音频（语音活动/环境声/仅视觉/检测中）、模型（AI 就绪/异常/未加载）、摄像头（已连接/连接中/异常/待机）、观察时长、错误提示；**v0.1.9-Beta.1i1f 起全部显示在窗口右上角**（第一行状态+时钟，第二行音频/模型/摄像头/时长），底部只保留说明与 F11 提示；不显示事件、名单、设置、账号或邀请码。
- **教师后台**：Web 保留全部功能；学生窗口关闭/教师后台退出/悬浮窗退出都会结束程序。启动时强制 `alerts_enabled=True`（暂停提醒按场次，不跨次启动保留）。
- **停止观察 vs 暂停提醒**：`btnStop` 始终可见，未开始置灰、观察中可点；`btnPause` 只切 `alerts_enabled`；悬浮窗右键“停止观察（结束本场）”；帮助/Toast 明确说明。旧版无停止按钮的问题由“始终可见 + 禁用态”修复。
- **手机竖屏**：媒体查询 `max-width: 1120/760/480px`；单列、按钮换行/最小 38px 点按高度、全屏弹窗（480px 以下）、统计两列、事件按钮自适应；登录页独立适配。按角色隐藏：受邀教师隐藏设置/标定/邀请码/局域网卡片/退出程序；管理员（含手机/远程）可管理；手机远程隐藏局域网卡片。用同源 iframe 以真实 390px 视口渲染截图验证（无头 Edge 最小窗口约 500px，直接 390 窗口会被裁切）。
- **版本与“关于”（v0.1.9-Beta.1i1f）**：程序/安装包/学生模式版本 `0.1.9-Beta.1i1f`；教师后台 Web 版本 `Web 0.1.5 Alpha.1a`（顶栏标签、登录页、关于弹窗）；顶栏“关于”按钮显示 Web 版本与程序/安装包版本。**彩蛋版本号 `0.14 Alpha.1a-Beta6-rc1-25th Dec 2026` 默认隐藏**（`#aboutEggRow[hidden]`）；在关于弹窗连续点击 Web 版本号 3 次，或连续点击顶栏 Web 版本 3 次，才显示；关闭后恢复隐藏。`app.__init__` 集中定义 `__version__`、`WEB_VERSION`、`EASTER_EGG_VERSION`；`/api/state`、`/api/info`、`/api/auth/status` 返回 `web_version`，`/api/state`、`/api/info` 返回 `easter_egg_version`。
- **自动标定（v0.1.9-Beta.1i1f 升级）**：`POST /api/calibration/auto`（仅 admin；运行中 409；无预览会先 `refresh_preview`；无脸 422）；`Pipeline.auto_calibrate()` 解码预览 → `app/autocalib.py` 优先用 **YuNet**（`face_detect.py`：短边不足 960 时放大到 1280 宽、CLAHE+锐化、多遍合并；模型缺失回退 OpenCV Haar default+alt2）检测人脸框 → 按脸中心 y 聚类行、x 排序列（最上行为最大排号，最下行为 1 排，与手动标定一致）→ 每张脸扩成“头+桌面”座位框。响应含 `seats/face_count/rows/cols/method/model/note/preview_ts`；`save=true` 才校验保存（否则仅候选）；不保存人脸图/身份。UI：“自动标定”主界面按钮 + 标定弹窗“自动标定（识别人脸）”按钮；候选填入画布，右键座位框可移除单个座位；教师点“保存座位”才生效。限制：空座/侧脸/低头/遮挡/后排小脸可能漏检，海报/照片可能误检；示例画面会给出候选但可能有误检，需教师检查。
- **座位识别（含空座，v0.1.9-Beta.1i1f 新增）**：同一端点 `{mode:"recognize"}` → `Pipeline.recognize_seats()` → `autocalib.recognize_seats()`。人脸候选（YuNet，高优先） + YOLOX-nano 人物候选（无匹配人脸时） + 椅子候选（无人物占用时）→ 过滤多人合并框/过大椅子 → 按中心 y/x 聚类行/列 → 候选座位。响应含 `person_count/chair_count/empty_count/seat_model/method`；YOLOX 模型位于媒体包，核心-only 自动退化为纯人脸候选并 `seat_model=false`。UI：主界面/标定弹窗各新增按钮；候选可右键移除，保存前不写配置。模型只检测，不做身份识别；不保证空座/椅子准确，可能把老师站位/杂物算入候选。
- **真实教室示例（v0.1.9-Beta.1i1f 新增）**：`source.type="sample_real"` → `assets/samples/classroom_real.mp4`（Mixkit 48166，Restricted License，640×360、轻微模糊、11 秒循环、无音频）。视频/音频模块按文件源处理；UI 设置卡片“载入真实教室示例”会清空座位并打开标定，方便直接测试座位识别。默认源仍为 `sample`（Intel 四人示例，CC BY 4.0）。
- **彩蛋小游戏（NEON CORE，2026-12-26）**：`static/games/neon-core/` 原样复制整个游戏；宿主通过独立 iframe 加载 `index.html`（生产不带 `?debug`），显式高度 `calc(100dvh - 44px)`；彩蛋版本号首次出现时弹 `#easterPromptModal` 问“是否游玩彩蛋小游戏？”；开始→`#neonGameModal` 显示并设 iframe src；关闭→src 置 `about:blank` 并隐藏。游戏不读取课堂数据，只用自己的 Canvas/Web Audio/localStorage（`neoncore.best.v1`/`neoncore.sound.v1`）；无网络请求。未修改 neon-core 运行时代码/DOM/存储键/接口，所以未改其 `AGENTS.md`/`ai-manifest.json`；集成记录见 `docs/NEON_CORE_INTEGRATION.md`。验证：Edge 159 无头（本机 159.0.4402.78）桌面+390px 手机宿主，生产 URL 菜单/开始/暂停/继续/关闭；测试用 `?debug` 验证升级三选一/Boss/胜利结算；关闭后 iframe 清空。
- **Android 预留**：`/api/v1/*`、`/api/v1/info`、`/api/v1/student`、`clean` 媒体、登录/邀请码、Bearer token 与角色；详见 `docs/ANDROID_API.md`。当前 Web 与原生学生窗口都走同一 HTTP API，Android 原生客户端可直接登录接入；未实现 QR 配对、推送、HTTPS、找回密码、审计日志、Android 工程。
- **验证**：打包版在 Program Files 安装后正常启动学生模式窗口 + 悬浮窗（无浏览器）；教师后台“停止观察”可见可用；首次设置/登录/自动登录/邀请码/受限角色与首次提醒、LAN Header 认证、`/api/v1/student`、clean live 实测；自动标定示例画面/API/右键移除/版本号三击彩蛋经源码+打包版验证；彩蛋小游戏在 Edge 桌面/390px 手机宿主、开始/暂停/继续/关闭及 `?debug` 升级/Boss/胜利流程验证；手机 390px 登录/管理员/教师界面真实渲染截图通过；43 项测试通过（含低清模糊人脸、座位识别、sample_real 与 recognize API）。本版在隔离数据目录的打包版中实测真实教室示例/座位识别/保存，详见 README 与 RELEASE_NOTES。

## 10. 性能估算

- 本机（CPU 未知具体型号）：模型 init 0.36s；每座位 80–90ms；4 人示例每 tick 30–200ms（含解码/采样/绘制）；2 人演示 47–157ms。
- 小班 2–8 人：总分析约 8–10 次/秒，CPU 约 0.7–0.9 核；加 UI 编码/绘制；建议 4 核以上。
- 30 人：10 次/秒，CPU 与上面同量级；每座约 3s 一轮；事件最短 3s；可能延迟 2–4s 才形成候选。
- 4K 输入：缩到 1600 宽分析；大座位数仍受 CPU 限制；不承诺实时。
- 真实机器请观察界面 `循环 xx ms` 与任务管理器；若持续 >500ms，降低 fps/减少座位数/换更高主频 CPU。

## 11. 路线图

1. 真实 RTSP + 希沃实测与阈值校准；按误报场景加“课堂模式”（讲授/自习/讨论）。
2. 可选希沃原生插件 PoC（本地 `.exe`；需 EasiNote 5/.NET 6/VS；不承诺上架）或 Web 插件嵌入报告。
3. 传纸条/递物：仅在采集 2–5 米前排数据后做“相邻互动候选”；不自动认定。
4. 可选 USB 麦/阵列麦、DOA 区域；多机位/后排；只做区域级。
5. 隐私与部署：登录/权限/审计/加密/导出水印/DPIA 模板；PyInstaller 免安装包。
6. 若学校有需求：多教室管理、与希沃开放平台的数据级对接（企业/事业单位主体）。
