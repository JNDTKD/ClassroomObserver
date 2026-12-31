# 移动端 / Android 接口预留（v1）

> 状态：**接口已落地并可用；Android 教师端 0.3.0 正式版已发布**（`android-teacher/`，发布签名）。当前是局域网教师控制端，不运行端侧视觉模型；二维码教师配对已落地；学生端/SSE 推送仍待开发。当前教师后台 Web、原生“学生模式”窗口都走同一套本机 HTTP API；Android 客户端直接复用，不需要改后端架构。
> 版本：v0.1.9-rc1；API 版本：`v1`（`/api/v1/*` 与无版本 `/api/*` 等价；新客户端请用 `/api/v1/*`）。

## 1. 连接、发现与登录

- 主机：教室 PC，程序默认监听 `0.0.0.0:8765`（8765 被占用会顺延；以界面/日志/`/api/v1/info` 为准）。
- 发现：`GET http://<主机IP>:<端口>/api/v1/info`（公开，无需登录）返回 `api_version`、`app_version`、`web_version`、`easter_egg_version`、登录方式、能力与端点列表。`/api/v1/health` 同样公开。
- 版本：程序/安装包 `0.1.9-rc1`；教师后台 Web `Web 0.1.5 Alpha.1a`；彩蛋版本号 `0.14 Alpha.1a-Beta6-rc1-25th Dec 2026`（Web 关于弹窗默认隐藏，连点版本号 3 次显示；接口中保留字段，不属于 API 版本）。
- 自动标定：`POST /api/v1/calibration/auto`；返回 `seats/face_count/rows/cols/method/note/preview_ts/saved`。只对可见正脸给候选，教师/客户端应允许人工检查/删除后保存；不保存人脸图或身份。
- **直达地址**：`http://<主机IP>:<端口>/` 就是教师后台登录页；不再使用 `?token=`/访问码。
- 认证方式（浏览器用 Cookie，原生/Android 用 Header）：
  - 网页：先调用登录接口拿到 `co_session` HttpOnly Cookie（浏览器自动管理）；未登录访问 `/` 显示登录/首次设置页。
  - 原生：登录成功响应中带 `token`；之后请求加 `Authorization: Bearer <token>`（或 `X-Session-Token: <token>`）。
- 会话：
  - `auto_login=true` → 14 天、**绑定当前客户端 IP**；`false` → 12 小时（浏览器为会话 Cookie，关闭浏览器失效）。
  - 换 IP、超过有效期、撤销/删除会话后请求返回 `401`；需重新登录。
  - 连续 5 次密码错误会锁定该 IP 60 秒（`429`）。
- 角色：
  - `admin`：首次设置的管理员；全部功能（设置/标定/邀请码/退出/防火墙/完整 RTSP）。
  - `teacher`：通过邀请码登录；查看画面/提醒、确认/误报/忽略、暂停/开始/停止观察；不能改设置/标定/邀请码/退出/防火墙；`/api/v1/state` 的 RTSP 密码打码。
- 本机 `127.0.0.1` 无浏览器会话时视为**内部通道**（原生学生窗口/悬浮窗/本机测试依赖），拥有内部管理员权限；网页 `GET /` 即使本机也要求登录。Android 没有这个通道。
- **首次访问**：直接打开 `http://IP:端口/` 会要求设置管理员名称+密码（≥8 位）；请管理员在可信设备上尽快完成。之后其他老师用邀请码登录；管理员可在教师后台“设置 → 登录与邀请码”生成/撤销。
- **目前是 HTTP 明文**，仅限可信校园内网；若要走公网需加 HTTPS/VPN/反向代理。没有 HTTPS、找回密码、多管理员、审计日志；`auth.db` 中邀请码与配对码为明文（供管理员显示/复制配对码）。二维码配对已实现（见第 2 节）。

## 2. 登录/会话端点（v1）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/info` | 发现/能力（公开） |
| GET | `/api/v1/health` | 健康检查（公开） |
| GET | `/api/v1/auth/status` | 首次设置/登录状态：`setup_required`、`authenticated`、`user`、`first_login_notice` |
| POST | `/api/v1/auth/setup` | 仅首次：`{"name","password","auto_login"}`；成功后自动登录并返回 token；已设置再调返回 409 |
| POST | `/api/v1/auth/login` | 管理员：`{"name","password","auto_login"}` |
| POST | `/api/v1/auth/invite` | 邀请码：`{"code","name","auto_login"}`；`name` 可选；角色 teacher |
| POST | `/api/v1/auth/pair` | **一次性配对码换教师 token**：`{"code","name","auto_login"}`；`name` 可选；角色 teacher；配对码过期/已使用 → 401 |
| POST | `/api/v1/pairing` | **仅 admin**：生成一次性配对码和二维码；`{"ttl_seconds":300}`（60–600，默认 300）；返回 `code/expires_at/host/port/payload/qr_svg` |
| POST | `/api/v1/auth/logout` | 撤销当前会话（带 token/Cookie） |
| POST | `/api/v1/auth/ack-notice` | 确认首次登录提醒（需已登录） |
| GET | `/api/v1/invites` | 列出邀请码（仅 admin） |
| POST | `/api/v1/invites` | 生成：`{"label","days"}`（默认 7、1–30；仅 admin） |
| POST | `/api/v1/invites/{id}/revoke` | 撤销邀请码（仅 admin） |

登录成功响应示例：

```json
{
  "ok": true,
  "app_version": "0.1.9-rc1",
  "web_version": "Web 0.1.5 Alpha.1a",
  "user": {"name": "张老师", "role": "admin"},
  "auto_login": true,
  "expires_at": 1798244616.0,
  "first_login_notice": true,
  "token": "…随机 token…"
}
```

- 管理员首次设置/首次登录、邀请码首次使用时 `first_login_notice=true`；App 应展示提醒并调用 `/auth/ack-notice`，之后不再弹出。
- 错误：`400` 参数错误；`401` 名称/密码错误、邀请码无效/过期/撤销、未登录/会话失效；`403` 角色不足；`409` 管理员已设置；`429` 尝试次数过多。
- `setup` 是首个访问者即可完成的；Android App 不应自动替用户设置管理员，设置应由管理员在可控设备上完成。

### 二维码配对

管理员在教师后台右上角点“手机配对”，再点“生成配对二维码”后，调用：

```http
POST /api/v1/pairing
Authorization: Bearer <admin token>
Content-Type: application/json

{"ttl_seconds": 300}
```

返回（`qr_svg` 为由本机 qrcodegen 离线生成的 SVG 字符串）：

```json
{
  "ok": true,
  "pairing": {
    "code": "ABCD-EFGH",
    "ttl_seconds": 300,
    "expires_at": 1799999999.0,
    "host": "192.168.1.235",
    "port": 8765,
    "payload": "classroom-observer://pair?host=192.168.1.235&port=8765&code=ABCD-EFGH&v=1",
    "qr_svg": "<svg …>…</svg>"
  }
}
```

App 扫描二维码后解析 `classroom-observer://pair`，也可以手动输入 8 位配对码，然后调用：

```http
POST /api/v1/auth/pair
Content-Type: application/json

{"code": "ABCD-EFGH", "name": "Android教师", "auto_login": true}
```

- 二维码载荷只包含主机 IP、端口、一次性配对码和 `v=1`；不含管理员密码、token 或邀请码。
- 配对码默认 5 分钟有效（60–600 秒），**只能使用一次**；使用后或过期后返回 401。
- 同一时间只有一张有效二维码；管理员重新生成时，旧的未使用配对码会立即失效。
- 配对成功创建 `teacher` 会话；`first_login_notice=true` 时 App 应展示安全提醒并调用 `/api/v1/auth/ack-notice`。
- token 仍绑定客户端 IP；换网络后要重新扫码/登录。
- `/api/v1/pairing` 需要 admin；`/api/v1/auth/pair` 公开（配对码本身就是一次性凭据）。

## 3. 端点（v1，均需登录）

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/api/v1/student` | **学生模式/监控状态**（最小字段，不含事件/配置/密码） |
| GET | `/api/v1/state` | 教师后台状态（含事件、配置、网络、`auth`、`can_manage`、`first_login_notice`；teacher 的 RTSP 打码） |
| GET | `/api/v1/live.jpg?clean=1` | 当前**干净**实时画面（无座位框/提醒标记）；未开始时回退抓拍预览 |
| GET | `/api/v1/live.jpg` | 当前标注实时画面（座位框/疑似标记） |
| GET | `/api/v1/stream.mjpg?clean=1` / `?` | MJPEG 流（干净 / 标注）；仅在观察中推送，结束/停止即断开 |
| GET | `/api/v1/preview.jpg`、`/api/preview` | 抓拍预览图/状态（无观察时） |
| GET | `/api/v1/events`、`/api/v1/events.csv` | 事件列表 / CSV（`?session_id=` 可选） |
| GET | `/api/v1/events/{id}/snapshot` | 已确认的打码快照 JPEG（未确认 404） |
| POST | `/api/v1/events/{id}/review` | 审核：`{"action":"confirm"|"false_positive"|"ignore","note":"..."}`（teacher 也可） |
| POST | `/api/v1/session/start`、`/api/v1/session/stop` | 开始/停止观察（teacher 也可） |
| POST | `/api/v1/alerts` | 暂停/恢复提醒：`{"enabled":false}`（不停止观察；teacher 也可） |
| POST | `/api/v1/calibration/auto` | 从当前预览自动建议座位（**仅 admin**；`{"save":false}` 仅返回候选，`{"save":true}` 校验后保存；无人脸 422；观察中 409） |
| GET/POST | `/api/v1/config`、`/api/v1/seats` | 视频源/设置/座位（**仅 admin**） |
| POST | `/api/v1/source/upload`、`/api/v1/data/clear` | 上传/清数据（**仅 admin**） |
| POST | `/api/v1/network/allow-firewall`、`/api/v1/app/quit` | **仅 admin**（本机内部通道也可） |

### `/api/v1/student` 示例

```json
{
  "ok": true, "api_version": "v1", "app_version": "0.1.9-rc1",
  "running": true, "alerts_enabled": true,
  "session": {"elapsed_seconds": 32.0, "started_at": "...", "ended_at": null},
  "source": {"label": "教室 RTSP", "connected": true, "error": "", "ended": false},
  "audio": {"mode": "audio", "speech": true, "available": true, "reason": ""},
  "model_ready": true, "vision_error": null, "last_error": "", "ended_reason": "",
  "seats_count": 24, "server_time": 1798xxx.0
}
```

- `audio.mode`: `audio`（摄像头有音频；`speech=true` 语音活动，否则环境声）、`visual`（仅视觉无音频）、`unknown`（检测中）、`idle`（未开始）。
- 不含 `events`、`pending_count`、`config`、`network`、`access_code`；适合学生模式/教室投屏/Android 学生端。
- 字段只增不改；App 应忽略未知字段。

### 事件对象（简）

`id, type("talking_pair"|"talking_single"), title, seat_ids, seat_labels, start_ts, end_ts, duration, confidence, reasons[], status("pending"|"confirmed"|"false_positive"|"ignored"), snapshot_url, session_id, ...`。完整字段以 `/api/v1/events` 实际返回为准。

## 4. Android 接入建议（预留）

- 网络：Kotlin + OkHttp/Retrofit；`BuildConfig`/用户输入保存主机 IP+端口；先 `/api/v1/info` 探活。
- 登录：`/api/v1/auth/login`（管理员）、`/api/v1/auth/invite`（邀请码）或二维码配对 `/api/v1/auth/pair`；保存返回的 `token` 和过期时间（`expires_at`），**不要保存密码**；token 放 `Authorization: Bearer` 或 `X-Session-Token`，收到 `401` 重新登录。IP 变化会使自动登录失效。
- 教师端：`/api/v1/state` 轮询（1–2s）或后续 SSE/WebSocket；事件确认用 `/api/v1/events/{id}/review`；画面用 `/api/v1/live.jpg?clean=1`（简单）或 MJPEG 播放器；打码快照用 `/api/v1/events/{id}/snapshot`。根据 `user.role`/`can_manage` 隐藏设置/标定/邀请码。
- 学生端：只调 `/api/v1/student` + `/api/v1/live.jpg?clean=1`，不展示事件/配置；仍需要有效登录会话（或由管理员发放受限邀请码/后续只读 token）。
- 媒体：Android 原生对 `multipart/x-mixed-replace` 需 MJpeg 解码库，或直接周期拉 `/api/v1/live.jpg?clean=1`（足够监看）。
- 首次提醒：登录后若 `first_login_notice=true`，展示一次性安全提示并调 `/api/v1/auth/ack-notice`。
- 安全：只允许校园内网；HTTPS 未实现；不要在 App 里保存 RTSP 密码；后期可加设备配对/只读角色/审计、HTTPS/证书固定、token 刷新。
- 复用：当前 Web 教师后台已适配手机竖屏；若先要“安卓可用”，可直接用手机浏览器打开 `http://IP:端口/` 登录；原生 App 作为后续项目。

## 5. 已预留/未实现

- 已预留：`/api/v1/*` 版本前缀、`/api/v1/info` 发现、`/api/v1/student` 学生状态、`clean` 干净画面与 MJPEG、登录/邀请码/自动登录、token Header 认证、角色 `admin`/`teacher`、CORS-free 原生客户端调用。
- 未实现（后续）：token 刷新/设备管理、SSE/WebSocket 推送、HTTPS、找回密码/多管理员、只读/学生角色、审计日志、应用内更新。
- 当前 Web 使用 `/api/*` 子集（与 `/api/v1/*` 等价）；Android 可用全部 v1 端点。字段/端点变更遵循只增不改；不兼容变更会升 `/api/v2/`。

## 6. 快速自测

```bash
# 局域网（把 IP/端口换成主机卡片显示的）
curl http://192.168.1.235:8765/api/v1/info

# 1) 管理员登录，取得 token
TOKEN=$(curl -s -X POST http://192.168.1.235:8765/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"name":"张老师","password":"你的管理员密码","auto_login":false}' | \
  python -c "import sys,json;print(json.load(sys.stdin)['token'])")

# 2) 登录后访问（同一 IP；换 IP 会话失效）
curl -H "Authorization: Bearer $TOKEN" http://192.168.1.235:8765/api/v1/state
curl -H "Authorization: Bearer $TOKEN" http://192.168.1.235:8765/api/v1/student
curl -H "Authorization: Bearer $TOKEN" -o live.jpg "http://192.168.1.235:8765/api/v1/live.jpg?clean=1"

# 3) 管理员生成邀请码；受邀老师用邀请码登录（返回 teacher token）
curl -X POST http://192.168.1.235:8765/api/v1/invites \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"label":"李老师","days":7}'
curl -X POST http://192.168.1.235:8765/api/v1/auth/invite \
  -H "Content-Type: application/json" -d '{"code":"ABCD-EFGH","name":"李老师","auto_login":false}'
```
