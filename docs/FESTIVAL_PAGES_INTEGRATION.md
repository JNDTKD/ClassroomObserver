# 节日小站（festival-pages）接入记录

> 接入日期：2026-12-27  
> 目标：课堂观察助手教师后台新增两个节日彩蛋；单文件完整版内置，双文件安装版随 Beta.3d2f 媒体组件包安装。  
> 源目录：`festival-pages/`（冻结，未修改；由交付方提供）  
> 目标副本：`static/games/festival-pages/`（仅运行文件，未修改）  
> 目标形态：本地 Python `ThreadingHTTPServer` + 原生 Tkinter 学生模式 + 原生 WinForms 安装器 + 原生教师后台 Web（vanilla HTML/CSS/JS，无 SPA 路由、无框架、无严格 CSP）。

## 1. 接入方案（≤10 行，先方案后实施）

1. 目标形态：本地静态 HTTP（`/static/`）承载教师后台，无 SPA 路由、无组件框架、无严格 CSP。
2. 接入方式：**整目录静态副本 + 同源 iframe**（`#neonGameFrame`，`allow="autoplay; fullscreen"`，不加限制性 sandbox）；不把页面 HTML/CSS 内联进宿主 DOM。
3. 复制到 `static/games/festival-pages/` 的只有运行三页：`index.html`、`andy-lau-thaw.html`、`christmas-tree.html`；不复制 `qa/`、报告、截图、浏览器 profile 或文档。
4. 两个主题保持独立；`index.html` 只做并列入口；宿主彩蛋面板分别打开两个主题 iframe，页内互链由随目录复制的首页/另一主题页承接。
5. 不改页面内部：源页保持冻结，副本文件 SHA-256 与源一致；音频由 iframe 内页面自己的按钮/手势启动，宿主不自动播放、不替用户点击。
6. 宿主改动只在容器层：彩蛋面板新增两个入口；打开前用 GET `/static/games/festival-pages/index.html` 探测可用性；缺失（核心版未装媒体包）时禁用按钮并提示。
7. 分发差异：单文件 `v0.1.9-Beta.1i1f` 内嵌三页；双文件 `v0.1.9-Beta.1i2f` 把三页放入 Media-Pack，核心安装器不包含；媒体包缺失时 NEON CORE 仍可用、两个新入口禁用。
8. 验证：三页 HTTP 200、无外链/无失败请求、同源 API 可读、解冻页预览与音频手势、圣诞树点击/灯/音乐/祝福、390×844/320×568 无横向溢出、无控制台错误。
9. 版本/界面：教师后台与安装器显示 `0.1.9-Beta.1i1f`（单文件）或 `0.1.9-Beta.1i2f`（双文件）；安装器/教师后台/学生模式窗口右下角加红色小字“此程序仍处于测试版，出现问题请及时反馈”。
10. 回滚：删除 `static/games/festival-pages/`、去掉宿主三按钮与探测逻辑、把三页从单文件/媒体包负载中移除；恢复版本常量与安装器版本后重打包。源目录无需回滚（从未改动）。

## 2. 源文档阅读与哈希记录

按顺序阅读：

1. `festival-pages/AGENTS.md`
2. `festival-pages/AI-INTEGRATION.md`
3. `festival-pages/ai-manifest.json`
4. 背景/口径：`README.md`、`QA-REPORT.md`（按需）
5. `HANDOFF-PROMPT.md`（提示词标准版）

源页面哈希（复制前记录；与 manifest §files.runtime、AI-INTEGRATION §8 一致）：

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| `index.html` | 44,972 | `04c974ab46ce8c7890326c72dadfecef4c806662cda300ff4816aa6bdfb58b9b` |
| `andy-lau-thaw.html` | 126,638 | `4dcc9c0a504dc525e734e0c4a12e743a5d7bff066be7ae6302ef4f54f848c421` |
| `christmas-tree.html` | 122,843 | `21f98d297963a4ff31b2275e3fb35036555c9c94a92b0f2bb89ad0b61388625c` |

副本哈希（部署后复验；与上表逐字节一致，页面未修改）：

| 副本文件 | SHA-256 | 与源一致 |
|---|---|---|
| `static/games/festival-pages/index.html` | `04c974ab46ce8c7890326c72dadfecef4c806662cda300ff4816aa6bdfb58b9b` | 是 |
| `static/games/festival-pages/andy-lau-thaw.html` | `4dcc9c0a504dc525e734e0c4a12e743a5d7bff066be7ae6302ef4f54f848c421` | 是 |
| `static/games/festival-pages/christmas-tree.html` | `21f98d297963a4ff31b2275e3fb35036555c9c94a92b0f2bb89ad0b61388625c` | 是 |

结论：**页面基于冻结原版，未做任何页面级适配**；`ai-manifest.json` 的运行时文件哈希无需更新。宿主层改动不改变三页声明。

## 3. 文件清单

### 新增

- `static/games/festival-pages/index.html`
- `static/games/festival-pages/andy-lau-thaw.html`
- `static/games/festival-pages/christmas-tree.html`
- `docs/FESTIVAL_PAGES_INTEGRATION.md`（本文件）
- 媒体包 Beta.3d2f 新增上述三页；单文件完整版负载包含上述三页。

### 修改（宿主容器/打包）

- `static/index.html`：彩蛋面板标题/说明改为三入口；新增 `#btnPlayThaw`、`#btnPlayTree`、`#festivalEggsNote`；弹窗内 iframe 标题改为动态 `#easterGameTitle`；页脚新增红色 `.beta-warning`。
- `static/app.js`：新增三彩蛋映射、`openEasterFrame(kind)`、`openEasterThaw()`、`openEasterTree()`；`showEasterPrompt()` 探测节日页是否可用；缺失时禁用两个新按钮并提示；保留 NEON CORE 入口与既有 ID；版本回退字符串更新。
- `static/style.css`：`.beta-warning` 红色小字样式；footer 右下对齐。
- `app/student_window.py`：底部右下角红色测试版提示。
- `app/__init__.py`、`tests/test_pipeline_api.py`、`installer.py`：单文件默认版本 `0.1.9-Beta.1i1f`；Web 版本保持 `Web 0.1.5 Alpha.1a`。
- `installer.cs`：`CORE_ONLY` 编译分支为 `0.1.9-Beta.1i2f`（媒体包名 `ClassroomObserver-Media-Pack-0.1.9-Beta.1i2f.zip`）；默认分支为 `0.1.9-Beta.1i1f` 单文件完整版；Assembly 版本 0.1.8.7/0.1.8.6；窗口高度 520，底部右下角红色测试版提示；媒体包识别与进度页逻辑沿用。
- `installer.manifest`：版本 0.1.8.6（双文件构建使用临时 0.1.8.7 manifest）。
- `README.md`、`RELEASE_NOTES.md`、`CHANGELOG.md`、`docs/TESTING.md`、`docs/DESIGN.md` 等：版本、打包、接入说明。
- 源目录 `festival-pages/`：**未修改**。

### 未复制/未部署

- `qa/`、`QA-REPORT.md`、`README.md`、`AI-INTEGRATION.md`、`AGENTS.md`、`ai-manifest.json`、`HANDOFF-PROMPT.md`、`screenshots/` 均不在目标静态目录中；不会在程序内暴露源 QA 或本机路径。

## 4. 宿主集成细节

- 彩蛋面板（“关于”中三击 Web 版本或顶栏版本触发）提供三个入口：
  - NEON CORE（核心包内置 `static/games/neon-core/`）
  - 刘德华解冻进度（iframe：`/static/games/festival-pages/andy-lau-thaw.html`）
  - 互动圣诞树（iframe：`/static/games/festival-pages/christmas-tree.html`）
- 打开新彩蛋前，宿主 GET `/static/games/festival-pages/index.html`（带 `cache: 'no-store'`）判断三页是否存在；成功才启用按钮；失败显示“当前安装未包含新彩蛋（双文件版需安装媒体包；单文件完整版已内置）”，NEON CORE 不受影响。核心版无媒体包时 fetch 会得到 404，按钮保持 `disabled`。
- iframe 同源、未使用 `sandbox`；`allow="autoplay; fullscreen"`。宿主不自动播放，不调用页面音频 API，不替用户点击。
- 页面内部链接使用相对路径；因为整目录三页都部署，页内“首页/另一主题”的跳转不会 404。
- 无 postMessage bridge；同源 iframe 可读 `window.__thawDebug` / `window.__xmas`，本宿主不依赖这些 API 来驱动页面，但验证时确认可读。
- 媒体包 Beta.3d2f 额外包含三页（并在 3d 版中同时包含 `models/yolox_nano.onnx` 与 `assets/samples/classroom_real.mp4`），核心安装器 `payload_3d2f_core.zip` 不含 `static/games/festival-pages/`、YOLOX 模型与示例视频；单文件 `payload_3d1f_full.zip` 全部包含。

## 5. 验证命令与结果

环境：本机默认安装目录的测试目标、Edge 无头（`--headless=new`、`--disable-gpu`、`--mute-audio`、CDP），教师后台用隔离数据目录的测试实例；无真实移动设备/真实音频监听。

### 5.1 页面可达性与哈希

```powershell
# 复制前后
Get-FileHash festival-pages\andy-lau-thaw.html -Algorithm SHA256
Get-FileHash classroom-observer\static\games\festival-pages\andy-lau-thaw.html -Algorithm SHA256
# 运行中
Invoke-WebRequest http://127.0.0.1:8765/static/games/festival-pages/index.html
```

结果：三页 HTTP 200；源/副本哈希一致（见 §2）。本版在隔离目录的负载解压验证：单文件 1302 文件、双文件核心 1262 文件 + 媒体包 14 文件，安装目录均存在 `festival-pages` 三页；核心负载本身不含三页。

### 5.2 Edge/CDP 页面最小验证（§7）

| 检查 | 结果 |
|---|---|
| 无控制台错误/异常/失败请求 | hub / andy / tree / 移动端全部 0 |
| 外部请求 | 全部 0（只加载同源 HTML） |
| `window.__thawDebug.getState()` | 可读；实时进度约 88.65%，stage=imminent |
| 解冻页 `?preview=0` / `?preview=100` | pctText=0.00 / 100.00；previewing=true；complete=true（100 时），stage=frozen/thawed |
| 解冻页恢复实时 | `previewing=false`、`previewPct=null`、`complete=false` |
| 解冻页音频 | 真实 CDP 点击 `#btn-bgm` 后 `musicOn=true`，再点 `false` |
| 圣诞树 `?now=2026-12-25T12:00:00+08:00&freeze=1` | `phase=christmas`、`isChristmas=true`；`wishCount` 点击后 0→1；`#btn-music` 开/关状态正确；点击 `#btn-lights` 后 `lightsOn=false` |
| 同源 iframe API | 父页面 iframe 加载 `andy-lau-thaw.html?preview=42`，`window.__thawDebug.getState().pctText=42.00`，API 对象可读 |
| 390×844 移动端 | hub/andy/tree 的 `documentElement.scrollWidth` 均等于 390，无横向溢出 |
| 320×568 移动端 | andy/tree 的 scrollWidth 均等于 320，无横向溢出 |
| 入口页 | `#hub-pct` 有值；卡片链接指向解冻/圣诞树，页脚指向 index |

### 5.3 教师后台彩蛋菜单（真实浏览器 + 隔离数据目录）

- 隔离数据目录创建管理员后打开教师后台；三击版本号打开“彩蛋”面板：三个入口可用。
- 点击“刘德华解冻进度”：`#neonGameModal` 可见，iframe src=`/static/games/festival-pages/andy-lau-thaw.html`，`#easterGameTitle=节日彩蛋 · 刘德华解冻进度`，iframe 内 `__thawDebug` 可读（88.66）。
- 点击“互动圣诞树”：iframe src=`.../christmas-tree.html`，`#easterGameTitle=节日彩蛋 · 互动圣诞树`，`__xmas` 可读（phase=after，isChristmas=false，当日非 12/25）。
- NEON CORE 仍可打开：src=`/static/games/neon-core/index.html`。
- 核心-only 实例（无媒体包）：面板显示提示“当前安装未包含新彩蛋（双文件版需安装媒体包；单文件完整版已内置）”，`#btnPlayThaw`/`#btnPlayTree` 均为 disabled；NEON CORE 仍可用。控制台仅有探测请求的 404（属预期）。
- 教师后台页脚 `beta-warning` 文案精确为“此程序仍处于测试版，出现问题请及时反馈”；学生模式窗口、安装器窗口相同。
- 彩蛋面板截图（Edge 无头、隔离测试数据）：`docs/images/easter_menu.png`。

### 5.4 自动化测试与安装验证

- `python -m unittest discover -s tests`：43 项通过（版本断言为 `0.1.9-Beta.1i1f`）。
- 本版负载解压（隔离目录、asInvoker 测试构建；最终安装包为 requireAdministrator）：单文件 1302 文件；双文件核心 1262 文件 + 媒体包 14 文件；均含 `festival-pages` 三页与 FFmpeg/示例；`/api/info` 版本为 0.1.9-Beta.1i1f/3d2f。
- 核心-only 负载不含三节日页/YOLOX/示例视频；无媒体包时两个新彩蛋入口禁用提示沿用旧验证逻辑（本版未重装最终提权包到 Program Files）。

## 6. 已知限制与未验证项

- 源包 QA 结论仅对冻结页面有效；本次页面未修改，因此未重跑源 QA 的 237 项；这里只按 AI-INTEGRATION §7 做了宿主目标环境最小验证。
- 真实移动设备、真实触控与音频听感、Safari/Firefox、真实 GPU 帧率、屏幕阅读器、1900–2019/2036–2100 农历、长时间挂机未复核。
- 无跨域 iframe/postMessage/自动高度：当前集成假设同源，目标程序本身就是同源静态服务；如未来远程嵌入需在副本加 bridge 并更新声明/哈希。
- 教师后台核心-only 模式对缺失节日页做 GET 探测，会在控制台出现预期 404；功能行为已正确处理，不影响界面。
- 媒体包与安装器版本绑定（名称含 `0.1.9-Beta.1i2f`）；不要用旧媒体包。双语/其他主题内容未改。
- 节日小站页面未声明开源许可证；对外分发前请确认授权。NEON CORE 许可未声明同样需确认。

## 7. 回滚方法

1. 删除 `classroom-observer/static/games/festival-pages/`（三页副本；源目录不受影响）。
2. 还原宿主改动：`static/index.html` 彩蛋面板/页脚、`static/app.js` 三彩蛋映射与探测、`static/style.css` `.beta-warning`、`app/student_window.py` 红字；还原 `installer.cs` 版本/红字与 `app/__init__.py`、`static/index.html`、`static/app.js` 版本回退字符串（如回到 Previous）。
3. 重新生成 `payload_3d1f_full.zip`、`payload_3d2f_core.zip`、`media_pack_3d2f.zip` 时不再排除/包含 `static/games/festival-pages/` 的对应项；重编译安装器并重新签写 SHA256SUMS。
4. 发布目录回滚到上一版 `ClassroomObserver-Setup-...` / Media-Pack 文件；本次源目录 `festival-pages/` 未改动，无需恢复。
