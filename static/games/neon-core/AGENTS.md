# AGENTS.md — 星核幸存者 · NEON CORE 集成声明

> **本文件是给“集成方 AI Agent”的声明与契约，不是玩家教程。** 玩家说明见 [README.md](README.md)；机器可读摘要见 [ai-manifest.json](ai-manifest.json)。
>
> - 声明版本：**1.0.0**（2026-12-26）
> - 运行时代码最后验证：**2026-12-21**，Microsoft Edge 159（Chromium）无头模式，含桌面/手机视口与触控模拟
> - 优先级：**实际代码 > ai-manifest.json > 本文件 > README.md**。若发现不一致，以代码为准，并同步更新本文件和 manifest。
> - 本文所有路径都相对于本目录（`neon-core/`）。

> **English summary for AI agents:** This is a zero-dependency, static browser game shipped as an HTML document (`index.html` + `style.css` + `game.js`). **Run it as its own document** (iframe, WebView, or standalone page); do not import `game.js` as a module or inject its markup into an existing host DOM, because it owns global CSS, fixed DOM IDs, and boots immediately. There is **no build step, no server API, no network access, and no package manager**. `window.NeonCore` exists **only** when the URL contains `?debug`, and only for same-origin/automation access; there is **no postMessage or event API** for cross-origin hosts. Best score and sound preference live in `localStorage` under origin-scoped keys. See the sections below for the exact DOM contract, debug methods, integration recipes, and constraints.

---

## 1. 项目概览

- **类型**：单机、单人、俯视角 Roguelite 生存街机游戏，一局通常 2–3 分钟。
- **核心循环**：走位（自动瞄准/自动开火）→ 击杀掉落星尘 → 升级三选一 → 活到 02:00 → Boss「终焉核心」降临 → 击败 Boss 通关；生命归零失败。
- **运行时形态**：一个独立 HTML 文档 + 两个静态资源（CSS、JS）。全部逻辑在一个 `game.js` IIFE 中，加载后自动 `boot()`。
- **画面与声音**：Canvas 2D 即时绘制；Web Audio API 程序化合成音效与背景音乐；运行时没有图片、字体、音频文件或 CDN 请求。
- **平台**：现代桌面与移动浏览器。支持键鼠、触屏、竖屏、横屏。界面语言为简体中文。
- **数据**：无账号、无服务器、无遥测；仅用浏览器 `localStorage` 保存最高分和音效开关。
- **版本标识**：运行时代码中没有版本号，也没有 `package.json`；本文件的 `1.0.0` 是声明版本，不是游戏内 API。
- **来源/许可**：为本项目生成的原创代码；无第三方库/素材。未附带正式开源许可证文件，对外再分发前由宿主项目自行确认许可。

---

## 2. 硬性规则（MUST / MUST NOT）

1. **MUST** 把 `index.html`、`style.css`、`game.js` 作为同一目录下的整体加载。不要改这三个文件名（除非你同步修改 `index.html` 中的引用）；目录名可以改，路径均为相对路径。
2. **MUST** 在**独立文档**中运行游戏：`iframe`、WebView、Electron 独立窗口或新标签页。**MUST NOT** 把 `index.html` 的标记或 `game.js` 直接注入宿主页面已有的 DOM，也 **MUST NOT** 用 `import` / `require` / `eval` 加载 `game.js`——它会立即启动，并且依赖固定的全局 DOM ID 与全局 CSS 类（如 `.hidden`、`.card`、`.overlay`）。
3. **MUST** 给嵌入容器明确的宽高。游戏按视口自适应；iframe 不设高度时默认只有约 150px。推荐让游戏占满视口或宿主容器；如果要做成小组件，先按第 3 节的已验证视口评估。
4. **MUST** 让音频在用户手势后启动。浏览器自动播放策略会阻止无交互的声音；`allow="autoplay"` 不能替代用户点击。程序化点击按钮（`element.click()`）通常可以启动游戏，但音频可能保持静音直到真实用户交互。
5. **MUST** 仅在需要自动化/调试时给 URL 加 `?debug`。`window.NeonCore` 只在该查询参数存在时挂载；它是测试/集成辅助接口，不承诺长期稳定。生产环境不要依赖它进行计分、结算或权限判断。
6. **MUST NOT** 假设存在跨域事件通道。游戏**没有** `postMessage`、`CustomEvent`、Webhook、SDK、全局事件总线，也没有对外导出的函数。跨域 iframe 的宿主只能展示游戏，不能读取内部状态；需要结果回调时必须按第 7 节自行扩展。
7. **MUST NOT** 假设最高分可跨设备/跨源同步。存档在 `localStorage` 中按源（origin）隔离；同源下同一浏览器的多份游戏副本共享这两个存档键。
8. **MUST NOT** 把游戏放到 `blob:`、`data:` URL 或需要重写的虚拟路径中加载而不处理相对资源，否则 `style.css` / `game.js` 会找不到。不要用 SPA 回退把 `/style.css` 等资源重写成 HTML。
9. **MUST NOT** 依赖未在本文/代码中出现的 API、方法、事件或 DOM ID。需要新能力时，优先修改游戏代码并更新本文件、`ai-manifest.json` 和 README，再重新验证。
10. **MUST** 在改动游戏代码、DOM 结构、存储键或 URL 行为后重新执行第 10 节的检查清单；不要只改文档。

---

## 3. 建议集成方式

| 场景 | 推荐方式 | 关键注意事项 |
| --- | --- | --- |
| 已有网站 / React / Vue / 管理后台 | 复制整个 `neon-core/` 到静态资源目录，用 `<iframe>` 引入 `index.html` | CSS 与 ID 隔离在 iframe 内；父页面用 `frame-src` 放行；iframe 需有明确高度 |
| Electron / Tauri / WebView2 / Android WebView / iOS WKWebView | 将整个目录作为本地资源打包，由独立 WebView 页面加载 `index.html` | 启用 JavaScript；如需存档则启用 DOM storage；本地 `file://` 加载方式各平台不同，优先用本地 HTTP 或平台资源加载器 |
| 独立启动 / Windows 桌面 | 双击 `启动游戏.bat`（或 `play.bat`），或直接打开 `index.html` | `.bat` 只是调用默认浏览器打开 `index.html`，不启动服务器，不支持 Linux/macOS |
| 手机浏览器 | 把 `neon-core/` 放到静态托管或局域网 HTTP 服务器，然后打开对应 URL | 竖屏、横屏、触屏均支持；不要直接把 `index.html` 用 `file://` 发给手机 |
| 自动化测试 / 需要读取内部状态 | 同源 iframe 或浏览器自动化，加载 `index.html?debug` | `window.NeonCore` 只在 `?debug` 下存在；跨域父页面不能读取它 |
| 需要把结算结果回传给跨域宿主 | 没有内置支持；按第 7 节扩展并自行测试 | 不要假设未实现的 `postMessage` 存在 |

### 最小 iframe 示例

```html
<iframe
  id="neon-core"
  src="/games/neon-core/index.html"
  title="星核幸存者 · NEON CORE"
  allow="autoplay; fullscreen"
  style="display:block; width:100%; height:100dvh; border:0; background:#040713"
></iframe>
```

- 需要程序化读取/控制且同源时，把 `src` 改为 `/games/neon-core/index.html?debug`。
- `allow="autoplay"` 只是给音频播放策略的提示；游戏自身仍会在点击「开始作战」后解锁音频。需要宿主全屏按钮时再加 `allowfullscreen` / `fullscreen` 权限。
- 若宿主通过 `sandbox` 限制 iframe：至少需要 `allow-scripts`；要保存最高分或让同源父页面访问 DOM，需要再加 `allow-same-origin`。不加 `allow-same-origin` 时 `localStorage` 访问会失败并被代码静默降级（可玩，但不保存最高分）。
- iframe 首次加载后，键盘事件只有在焦点进入 iframe 内才生效；用户点击游戏区域后即可获得焦点。

### 静态托管注意

- 运行必需文件：`index.html`、`style.css`、`game.js`。其余文件是说明、启动器或截图，不影响运行。
- 建议按扩展名返回正确的 MIME 类型：`.html` → `text/html`，`.css` → `text/css`，`.js` → `text/javascript`。
- 无需构建，无需 `npm install`，无需服务端接口；没有 `package.json`、`node_modules` 或打包产物。
- 可以部署在子路径下（例如 `/games/neon-core/`），所有运行时资源都使用相对路径。
- 不要用 `data:` / `blob:` 包裹 HTML；相对资源无法解析。
- `file://` 直接打开在 Microsoft Edge 中可用，且已测试最高分可持久化；但某些浏览器/WebView 的 `file://` 存储行为不同。需要稳定存档或移动端访问时优先使用 HTTP(S) 或本地服务器。
- 宿主若设置了 CSP / X-Frame-Options / COEP / COOP：
  - 父页面 CSP 的 `frame-src` 必须放行游戏来源或 `'self'`；游戏响应不能带拒绝嵌入的 `X-Frame-Options`，或需用 `frame-ancestors` 放行宿主。
  - 游戏没有内联 `<script>`，脚本只有本地 `game.js`；但升级卡牌/芯片在运行时通过 `innerHTML` 生成带 `style="..."` 的元素，且 HUD 会通过 JS 设置行内样式。严格 `style-src` 可能屏蔽这些内联样式（外观异常），必要时允许 `style-src 'unsafe-inline'` 或改为 CSS 类。
  - favicon 是 `data:image/svg+xml` 内联 URI；严格 `img-src` 需要允许 `data:`（否则仅图标缺失，不影响游戏）。
  - 在跨源隔离（`Cross-Origin-Embedder-Policy: require-corp`）的宿主中，还需按常规静态资源规则配置 CORP/CORS。
- 游戏没有 Service Worker、路由或缓存逻辑；离线由宿主/浏览器缓存负责。

### WebView / 手机说明

- **竖屏支持**：已测试 360×640、390×844（手机竖屏）；横屏 844×390；平板 768×1024；桌面 800×600 到 1440×900。游戏没有强制方向锁定。
- 游戏使用 `env(safe-area-inset-*)` 并带像素回退，适配刘海屏安全区；触摸摇杆可在画布任意空白处发起。
- 移动端必须启用 JavaScript 和触控；如需最高分持久化则开启 DOM storage。Android WebView 建议用 `WebViewAssetLoader` 或本地 HTTP 提供资源；iOS WKWebView 建议用本地资源加载器或本地服务器，避免直接依赖 `file://` 的跨目录加载。
- WebView 宿主负责系统返回键、前台/后台切换、屏幕方向策略；游戏自身不处理 Android 返回键或浏览器历史。
- 传给手机测试时，不要只发一个 HTML 文件：必须同时保留 `game.js`、`style.css`（截图和 BAT 不需要）。
- `.bat` 仅适用于 Windows；在手机或服务器集成中可忽略。

---

## 4. 状态机、输入与 DOM 契约

### 4.1 状态机

| 状态值 | 可见界面 | 进入条件 | 离开方式 |
| --- | --- | --- | --- |
| `menu` | `#menu`；`#hud.hidden` | 首次加载；结算后返回主菜单 | `Enter` / 点击 `#btn-start` → `playing` |
| `playing` | HUD + 游戏画面 | 开始、继续、选择完强化 | XP 满 → `levelup`；`P`/`Esc`/暂停按钮/窗口失焦或隐藏 → `paused`；玩家死亡 → `over`；Boss 死亡 → `over` |
| `levelup` | `#levelup` 与三张 `.card` | 经验达到升级线 | 点击卡牌或按 `1`/`2`/`3`；若还有待处理升级则继续停留，否则 → `playing` |
| `paused` | `#pause` | 战斗中暂停 | `P`/`Esc`/`Enter` 或 `#btn-resume` → `playing`；重开或回主菜单则离开本局 |
| `over` | `#result`（带 `.win` 或 `.lose`） | Boss 被击败或玩家生命归零 | `Enter` / `#btn-again` → `playing`；`Esc` / `#btn-result-menu` → `menu` |

- 以上状态名同时是调试接口 `getState().state` 的返回值。
- 升级弹窗、暂停、结算都会冻结游戏时间（`G.time` 不推进）。
- 处于 `playing` 时，窗口失焦（`window.blur`）或标签页隐藏（`visibilitychange`）会自动暂停；宿主切走焦点后，回来应点击「继续作战」或调用对应按钮。
- 没有“中途存档”：刷新/重新加载会回到 `menu`，本局进度丢失，但最高分和音效开关保留。

### 4.2 键鼠与触屏输入

| 动作 | 键鼠 | 触屏 |
| --- | --- | --- |
| 移动 | `W` `A` `S` `D` 或方向键（按住） | 在画布空白处按住拖动，出现虚拟摇杆 |
| 冲刺（带无敌帧） | `Space`、左/右 `Shift` | 右下角 `#btn-dash` |
| 自动开火 / 自动瞄准 | 无需输入 | 无需输入 |
| 自动电磁脉冲 | 无需输入 | 无需输入 |
| 选择强化 | `1` `2` `3` / 小键盘 `1` `2` `3`，或点击卡牌 | 点击卡牌 |
| 暂停 / 继续 | `P`、`Esc` | 右上角 `#btn-pause`；暂停后点「继续作战」 |
| 音效开关 | `M` 或 `#btn-sound` / `#btn-sound-menu` | 右上角喇叭按钮 |
| 开始 / 重开 | `Enter`，或点击「开始作战 / 再来一局」 | 点击相应按钮 |
| 结算返回菜单 | `Esc` 或「返回主菜单」 | 点击「返回主菜单」 |

- 键盘处理使用 `event.code`（`KeyW`、`KeyA`、`Space` 等）；当焦点位于 `<button>` 上时，`Enter`/`Space` 会交给浏览器原生激活按钮，不会触发全局快捷键。
- 合成 `KeyboardEvent`（`code` 正确）在自动化测试中有效；模拟点击 `element.click()` 也可触发已绑定的按钮逻辑。
- 游戏仅对 `pointerType !== 'mouse'` 的画布指针使用触屏摇杆；鼠标在画布上不会产生虚拟摇杆。
- 在 iframe 内，键盘事件只在 iframe 获得焦点后生效。父页面若也监听 WASD/方向键/Space，应该避免与其冲突；游戏在自身处理时会 `preventDefault()`，但不会影响 iframe 外的按键。
- 触屏设备在 `(pointer: coarse)` 下会隐藏键鼠操作提示并显示触屏提示；这只是 CSS 响应式行为，不影响桌面窄窗口。

### 4.3 稳定选择的 DOM 契约

自动化与集成只应依赖 **ID** 和这里列出的类名/属性，不要依赖中文按钮文字或像素坐标。

**可见性与浮层**

| 选择器 | 含义 |
| --- | --- |
| `#game` | 全屏 Canvas；`aria-label` 存在 |
| `#hud` | HUD 容器；`hidden` 类表示隐藏 |
| `#menu` | 主菜单浮层 |
| `#levelup` | 三选一浮层 |
| `#pause` | 暂停浮层 |
| `#result` | 结算浮层；胜利时多 `.win`，失败时多 `.lose` |
| `#boss-bar` | Boss 血条容器；无 Boss 时带 `.hidden` |
| `#toast` | 顶部提示条；显示时带 `.show`，危险提示带 `.danger` |
| `#upgrade-cards` | 三张强化卡片的容器 |
| `#upgrade-cards .card[data-index="0\|1\|2"]` | 第 1/2/3 张卡片；点击即选择对应强化 |

**按钮（全部是 `<button type="button">`）**

| ID | 动作 | 生效状态/说明 |
| --- | --- | --- |
| `#btn-start` | 开始新一局 | 菜单；直接调用 `startGame()` |
| `#btn-again` | 再来一局（新一局） | 结算浮层内 |
| `#btn-restart` | 重新开始（新一局） | 暂停浮层内 |
| `#btn-resume` | 继续 | 暂停浮层内 |
| `#btn-pause` | 暂停 | HUD 内；仅在 `playing` 生效 |
| `#btn-pause-menu` | 放弃本局并回主菜单 | 暂停浮层内 |
| `#btn-result-menu` | 回主菜单 | 结算浮层内 |
| `#btn-sound`、`#btn-sound-menu` | 切换音效开关（同步状态） | HUD / 菜单内，图标按钮；`.muted` 表示关闭 |
| `#btn-dash` | 冲刺 | HUD 内；仅在 `playing` 且冷却完毕时生效 |

**主要读值**

| 选择器 | 含义 |
| --- | --- |
| `#hud-score`、`#hud-kills`、`#hud-time`、`#hud-level`、`#hud-objective` | 分数、击杀、时间 `mm:ss`、等级、当前目标文本 |
| `#hp-text`、`#hp-fill`、`#hp-bar` | 生命文本（如 `100 / 100`）、生命条宽度、低血量样式标记 |
| `#xp-fill`、`#xp-bar` 无 ID，但胶囊样式位于 `.xp-bar` | 经验条宽度（0–100%） |
| `#boss-fill` | Boss 血条宽度（0–100%） |
| `#chips` | 已获取强化图标列表（仅显示图标与数量，`title` 带名称/等级） |
| `#menu-best` | 主菜单显示的历史最高分（带千分位逗号） |
| `#res-title`、`#res-eyebrow`、`#res-sub` | 结算标题、英文小标题、说明文本 |
| `#res-time`、`#res-kills`、`#res-level`、`#res-score` | 结算的时间、击杀、等级、最终得分 |
| `#res-best`、`#res-newbest` | 历史最高分与新纪录标记（`#res-newbest` 非新纪录时带 `.hidden`） |
| `#levelup-sub`、`#upgrade-cards` | 升级副标题与卡牌容器 |
| `#toast` | 提示消息文本 |

- 没有全局的 `body[data-state]` 或 URL 路由来暴露状态；同源程序化读取请用 `?debug` 的 `getState()`，或直接读取上述 DOM。
- 浮层切换通过添加/移除 `.hidden` 完成，没有其他页面跳转。
- 这些 ID、`data-index`、`.hidden`、`.win`/`.lose` 是集成契约的一部分。改动它们必须同步更新本文件、`ai-manifest.json` 和测试。

### 4.4 程序化控制（同源 DOM 路径）

对于同源宿主，最稳定的“控制”方式是触发与用户点击相同的按钮：

```js
const frame = document.getElementById('neon-core');
const gameWin = frame.contentWindow;
const gameDoc = gameWin.document;

gameDoc.getElementById('btn-start').click();   // 开始
gameDoc.getElementById('btn-pause').click();   // 暂停（仅 playing 生效）
gameDoc.getElementById('btn-resume').click();  // 继续
gameDoc.getElementById('btn-again').click();   // 结算后再来一局
gameDoc.getElementById('btn-result-menu').click();
```

- 按钮即使在隐藏的浮层内，绑定仍然存在；`startGame()` 等入口会直接生效。为保证状态一致，请仍按当前状态触发正确的按钮。
- **没有** `start()`/`pause()`/`resume()`/`restart()`/`setMuted()` 这样的公开 API。需要稳定的宿主控制 API 时，应在修改 `game.js` 时自行封装，并同步文档。
- 自动化中若需要键盘输入，优先使用浏览器驱动的真实按键（如 Playwright `keyboard`/CDP `Input.dispatchKeyEvent`）；在页面内合成的 `KeyboardEvent` 对移动键和 `click()` 也有效，但音频仍受真实用户手势限制。

---

## 5. 调试/自动化接口（`?debug`）

在 URL 查询串中**存在** `debug` 键时（`?debug`、`?debug=1` 均可；其值被忽略），`boot()` 会在 `window` 上挂载 `window.NeonCore`。其他查询参数对游戏行为没有影响，也没有 hash 路由。

> **注意**：该接口是为测试/集成辅助设计的，不是稳定的产品 API；不要在真实用户流程中依赖它计分或保存结果。它只存在于当前文档窗口，跨域 iframe 的父页面不能访问。测试后若要清理最高分，请使用独立的浏览器 profile 或单独 origin。

### 5.1 方法

| 方法 | 返回 | 说明 / 生效条件 |
| --- | --- | --- |
| `getState()` | `object` | 返回下方字段快照；可在任何状态调用 |
| `getEnemies()` | `array` | 存活敌人（含 Boss）：`{type,x,y,r,hp,maxHp,kx,ky,phase}`；Boss 的 `phase` 为 1–3，普通敌人为 0 |
| `getEnemyBullets()` | `array` | 敌方子弹：`{x,y,vx,vy,r}` |
| `getOrbs()` | `array` | 可拾取物：`{x,y,type,value}`；`type` 为 `xp` 或 `heal` |
| `getOptions()` | `string[]` | 当前升级选项的强化 ID（最多 3 个）；仅在 `levelup` 状态非空 |
| `addXp(amount)` | `undefined` | 仅当 `state === 'playing'`；可能触发升级（随后由主循环打开升级界面） |
| `setTime(seconds)` | `undefined` | 直接把游戏时间设为非负秒数；可能触发 10 秒警告、Boss 出现等里程碑 |
| `spawnBoss()` | `undefined` | 仅当 `state === 'playing'` 且尚未生成过 Boss；会把时间至少设为 120 并生成 Boss（含清除普通敌人） |
| `setBossHp(value)` | `undefined` | 仅当 Boss 存在；把血量限制在 `[1, maxHp]`；可能触发阶段切换 |
| `killBoss()` | `undefined` | 仅当 Boss 存在；对 Boss 造成致死伤害，下一步主循环进入胜利结算 |
| `hurt(amount)` | `undefined` | 仅当玩家存在、`state === 'playing'` 且不处于无敌/`godMode` 时扣血；会清除玩家 `invuln` |
| `killPlayer()` | `undefined` | 仅当玩家存在且 `state === 'playing'`；造成致死伤害，下一步主循环进入失败结算 |
| `setGod(value)` | `undefined` | `true` 时玩家不受伤害；新开一局时重置为 `false`。仅用于测试 |
| `giveUpgrade(id)` | `undefined` | 立即应用指定强化并增加 `upgradeLevels`；**不检查** `max`、不消耗升级机会、不推进升级队列 |
| `finish(win)` | `undefined` | 直接调用结算流程并进入 `over`；会按正常结算保存最高分。仅用于 UI/自动化测试，勿用于生产 |

### 5.2 `getState()` 字段

```js
{
  state: 'menu' | 'playing' | 'levelup' | 'paused' | 'over',
  time: number,              // 游戏秒数（暂停/升级时为冻结值）
  level: number,             // 当前等级，初始 1
  xp: number, xpNext: number,
  pendingLevels: number,     // 刚获得、尚未处理的升级次数
  kills: number, killScore: number, liveScore: number,
  hp: number | null, maxHp: number | null,   // menu 无玩家时为 null
  px: number | null, py: number | null,      // 玩家中心坐标（CSS 像素）
  enemies: number, bullets: number, enemyBullets: number, orbs: number,
  bossSpawned: boolean, bossDefeated: boolean,
  bossHp: number | null, bossMaxHp: number | null, bossPhase: number | null,
  finalScore: number, resultWin: boolean,    // 结算后才有意义
  upgradeLevels: { [upgradeId: string]: number },
  best: number,                              // 当前最高分（数字）
  particles: number, texts: number           // 仅统计数量，不返回对象
}
```

- `liveScore = killScore + (level - 1) * 100 + floor(time) * 5`；`finalScore` 在结算时额外加上通关奖励 5000（若胜利）。
- `getState()` 不包含当前升级选项（用 `getOptions()`）、玩家子弹数组、粒子详情或随机种子。
- 所有 `set*`/`kill*`/`finish` 方法没有返回值；它们在调用后由游戏主循环异步推进状态，因此请轮询 `getState().state`，不要假设下一行就已是新状态。

### 5.3 快速冒烟脚本（同源 iframe，父页面执行）

```js
const frame = document.getElementById('neon-core');
await new Promise((resolve) => frame.addEventListener('load', resolve, { once: true }));
const w = frame.contentWindow;
const d = w.document;

d.getElementById('btn-start').click();
await new Promise((r) => setTimeout(r, 300));
console.assert(w.NeonCore.getState().state === 'playing', 'game did not start');

// 走升级流程
w.NeonCore.addXp(w.NeonCore.getState().xpNext);
// 轮询直到 state === 'levelup'，然后：
d.querySelector('.card[data-index="0"]').click();

// 快速验证 Boss 与结算（仅测试）
w.NeonCore.setGod(true);
w.NeonCore.spawnBoss();
w.NeonCore.killBoss();
// 轮询 w.NeonCore.getState().state === 'over'
console.log(w.NeonCore.getState().resultWin, w.NeonCore.getState().finalScore);
```

> 该脚本假设父页面与游戏同源，且 iframe 的 `src` 带 `?debug`。调试方法会真实修改该 origin 下的最高分；在正式宿主中使用独立测试 profile/origin。

---

## 6. 持久化与隐私

| 存储键 | 值 | 写入时机 | 说明 |
| --- | --- | --- | --- |
| `neoncore.best.v1` | 十进制整数字符串（例如 `"14797"`） | 结算时且 `finalScore > best` | 最高分；`G.best` 在内存中同步 |
| `neoncore.sound.v1` | `"1"` 或 `"0"` | 用户切换音效时 | 默认音效开启；`"0"` 表示静音 |

- 所有读写都包在 `try/catch` 中；`localStorage` 不可用、被隐私模式禁止或 iframe 为 opaque origin 时，游戏继续运行，但存档/音效偏好不持久化。
- 存档按 **origin** 隔离：同源的多个副本（例如 `/games/a/` 和 `/games/b/`）共享同一最高分与音效状态。如果需要各自独立，使用不同 origin，或修改上面两个存储键。
- 结算界面和主菜单会展示最高分；`#res-newbest` 在新纪录时显示；菜单每次显示时读取内存中的 `best`。
- 重置最高分没有 UI 入口；可清除站点数据，或在调试场景中移除对应 localStorage 键后刷新。
- 调试方法 `finish(true/false)`、`killBoss()`、`killPlayer()` 都可能触发正常结算并写入最高分；自动化测试请使用独立 profile。
- 无 Cookie、无 IndexedDB、无服务器请求、无第三方统计、无设备权限请求。鼠标/触摸坐标只在本地用于输入处理，不发送到网络。
- 刷新页面不会恢复进行中的对局；音效开关与最高分会保留（若存储可用）。

---

## 7. 跨域宿主与结算回传（未内置，需要自行扩展）

当前没有跨域宿主 API。如果宿主无法与游戏同源，或者必须在宿主程序中接收“游戏结束”事件、开始/暂停命令，则需要修改 `game.js` 并重新测试。建议的最小扩展方式：

1. **结果回传**：在 `finishGame(win)` 计算出 `finalScore`、写入 `G.state = 'over'` 之后，向 `window.parent` 发送消息：
   ```js
   if (window.parent !== window) {
     window.parent.postMessage({
       source: 'neon-core', type: 'result', win,
       finalScore, time: G.time, kills: G.kills, level: G.level, best: G.best
     }, HOST_ORIGIN); // 用宿主的准确 origin，生产环境不要用 '*'
   }
   ```
2. **命令接入**：在 boot 阶段添加 `message` 监听，只接受来自 `window.parent` 且 `event.origin === HOST_ORIGIN` 的消息，然后复用现有流程或 DOM 按钮（`btn-start`、`btn-pause`、`btn-resume`、`btn-result-menu`、`.card` 等）。
3. **不要**把 `?debug` 下的 `window.NeonCore` 直接暴露到跨域父页面；跨域窗口无法访问它。即使同源，也建议把宿主 API 与调试 API 分开，保持 `window.NeonCore` 仅作测试。
4. 如果宿主需要自动选卡、跳过菜单、修改键位或设置中文以外的语言，目前没有现成接口，需要改代码并更新本文件。
5. 修改后必须重新运行第 10 节检查，并在本文件记录新增的消息协议、origin 限制和版本。

> 如果只是为了展示游戏，同源不是必需的：只需 iframe/WebView 承载页面，无需任何跨域 API。

---

## 8. 规则与数值速查（验证/二次实现用）

> 这一节便于集成方 Agent 核对状态与自动化断言，不是让宿主重写游戏。数值常量位于 `game.js` 顶部（`BASE`、`ENEMY_DEFS`、`UPGRADE_DEFS`、`BOSS_TIME`、`MAX_ENEMIES` 等）。改数值后请更新本节。

### 玩家初始值

| 属性 | 值 |
| --- | --- |
| 最大生命 | 100 |
| 移动速度 | 268 px/s |
| 自动开火间隔 | 0.36 s（伤害 15，子弹速度 940，半径 5，寿命 1.5 s） |
| 初始弹数 / 穿透 | 1 / 0 |
| 暴击 | 5% 概率，2 倍伤害 |
| 拾取半径 | 105 px |
| 冲刺 | 冷却 2.6 s，速度 1080 px/s，持续 0.16 s，期间无敌 |
| 自动电磁脉冲 | 冷却 5.2 s，半径 150 px，伤害 28；范围内有敌人或敌弹时触发，并清除半径内敌弹 |
| 升级经验 | `9 + (level - 1) * 8`；升级后暂停并三选一 |

### 敌人

| 类型 | 出现 | HP | 速度 | 半径 | 接触伤害 | 经验 | 分数 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `stalker` 追猎者 | 开局 | 28 | 66 | 12 | 12 | 3 | 10 | 开局有 4 只 |
| `darter` 疾行者 | 15 s 起 | 16 | 148 | 10 | 9 | 3 | 12 | 蛇形突进 |
| `bulwark` 重装者 | 35 s 起 | 96 | 47 | 21 | 20 | 7 | 32 | 高血量 |
| `spitter` 炮击者 | 55 s 起 | 38 | 58 | 14 | 10 | 6 | 26 | 发射慢速弹，弹伤 10 |
| `boss` 终焉核心 | 120 s | 3300 | 36 | 46 | 30 | 0 | 5000 | 三阶段 |

- 随时间缩放：HP 倍率 `1 + (min(t, 120) / 120)^1.15 * 1.4`；伤害倍率 `1 + t / 360`；速度倍率 `1 + t / 600`（`t` 为游戏秒数，最高按 120 计）。Boss 使用固定 HP 3300，不套用普通敌人 HP 缩放。
- 普通刷怪（Boss 前）：`interval = max(0.72, 1.3 - 0.0048 * t)` 秒，`batch = 1 + floor(t / 60)`，实际计时乘 `rand(0.85, 1.15)`；Boss 出现后不再走这个公式。
- Boss 阶段增援：`interval = 3.2 / 2.7 / 2.3` 秒（阶段 1/2/3），`batch = 2 / 2 / 3`。
- 强化选项从“未满级强化”中随机不重复抽取 3 个；若所有强化都满级（正常一局不可能），会直接加 10 最大生命并跳过选择。
- 玩家受伤后有 0.8 s 无敌；被击中会清除附近 112 px 的敌弹。治疗包回复 18 HP；普通敌人掉落治疗包概率 4%，玩家生命低于 40% 时为 10%。
- 星尘在 10 s 后自动吸附；玩家死亡/通关都会立即结算。

### 强化 ID（供 `giveUpgrade` / `getOptions` 使用）

| ID | 名称 | 上限 | 每级效果 |
| --- | --- | --- | --- |
| `damage` | 脉冲增幅 | 5 | 子弹伤害 ×1.25 |
| `rate` | 超频线圈 | 5 | 自动开火速度 ×1.18 |
| `multi` | 分裂弹道 | 4 | 每次射击额外 1 枚子弹 |
| `pierce` | 贯穿射线 | 3 | 子弹额外穿透 1 个敌人 |
| `hp` | 星核护盾 | 5 | 生命上限 +25，并回复 25 |
| `speed` | 跃迁引擎 | 4 | 移速 ×1.12，冲刺冷却 ×0.88 |
| `magnet` | 引力磁场 | 4 | 拾取半径 ×1.35，经验获取 ×1.1 |
| `crit` | 暴击透镜 | 5 | 暴击率 +8% |
| `emp` | 电磁脉冲 | 4 | 脉冲冷却 ×0.82，范围 ×1.15，伤害 ×1.25 |
| `regen` | 纳米修复 | 4 | 每秒回复 0.6 HP |

### Boss 行为

- 存活到 `t >= 120` 时出现（`window.NeonCore.spawnBoss()` 可跳过等待，仅 `?debug`）。
- **降临清除**：生成 Boss 时，所有场上普通敌人会被标记死亡、不再计分/计击杀，但会在原地掉落对应的星尘；所有敌方子弹被清除；现有星尘保留。这个机制是为了避免 Boss 被随机小怪遮挡，同时不浪费已获得的经验。
- 出现后约 2.6 s 的入场阶段以 108 px/s 下降，随后进入正常追击和攻击。
- 阶段：HP > 66% 为 1；> 33% 为 2；否则为 3。环形弹数量 12/16/20，扇形追踪弹数量 3/5/5；弹幕速度与伤害随阶段上升。
- 自动瞄准对 Boss 的距离权重为 0.62（平方距离），因此 Boss 存在时会优先锁定 Boss，同时仍会分弹攻击离玩家更近的杂兵。
- 只有击败 Boss 才算胜利；不存在 02:00 自动结束或超时判负。未击败 Boss 时游戏可继续进行，直到玩家死亡或击杀 Boss。

### 分数与上限

- `killScore` 累加击杀敌人的分数（追猎者 10、疾行者 12、重装者 32、炮击者 26、Boss 5000）。
- `liveScore = killScore + (level - 1) * 100 + floor(time) * 5`。
- `finalScore = max(0, floor(killScore + (level - 1) * 100 + floor(time) * 5 + (win ? 5000 : 0)))`。
- 上限/预算：同屏敌人 130、粒子 700、浮动文字 70、扩散环 80；Canvas 像素预算约 500 万（DPR 同时上限 2，最小 0.75）；主循环 `dt` 最大 0.05 s。

---

## 9. 已知限制（不要凭空假设）

- 没有 `package.json`、构建流程、TypeScript、模块导出、组件或类库接口；`game.js` 不是可 `import` 的模块。
- 没有 `postMessage`、自定义事件、宿主回调、Webhook 或跨域 API。
- 没有内置的 `start()`/`pause()`/`resume()`/`mute()`/`setBest()` 公开方法（只有 `?debug` 的测试方法和 DOM 按钮）。
- 没有后端、账号、在线排行榜、云存档或反作弊；最高分仅在本机当前 origin 的 `localStorage` 中。
- 没有随机种子控制、回放、录像或确定性 RNG；每次开局结果不同。
- 没有进行中对局存档；刷新即回主菜单。
- 不支持手柄；不支持自定义键位；不支持简体中文以外的界面语言。
- 没有 PWA/Service Worker、桌面安装包、iOS/Android 原生项目或 `.exe` 构建。
- 没有全屏 API 调用、方向锁定或 Android 系统返回键处理；这些由宿主负责。
- 不支持多人或联网。
- 没有内建的宿主控制界面；在嵌入场景中，玩家看到的仍是游戏自己的菜单、HUD、暂停和结算浮层。
- 没有在 Firefox、Safari、各版本移动 WebView 上做过本项目的逐项验证；只在 Edge 159（Chromium）做过运行验证。现代浏览器通常可用，但宿主应在目标 WebView 中自测。
- 没有正式开源许可证文本；对外分发前请自行确认授权。
- 游戏面向整屏/接近整屏体验；小于已验证尺寸的嵌入小组件（尤其是极窄或极矮的 iframe）不保证所有浮层无需滚动即可完整显示。
- 内联样式在运行时会用于卡牌/芯片/HUD；严格 CSP 可能需要放宽 `style-src`（见第 3 节）。
- 键盘快捷键在 iframe 内需要焦点；游戏失焦会自动暂停。宿主若在切换焦点后不恢复，玩家需要点击继续。
- 调试接口可以修改分数、Boss、无敌状态和结算结果，因此不能看作安全边界或防作弊接口。

---

## 10. 集成后验收清单

- [ ] 整个 `neon-core/` 已被复制；`index.html`、`style.css`、`game.js` 三者同目录且可访问（HTTP 200，MIME 正确）。
- [ ] 游戏运行在独立文档（iframe/WebView/新标签页），没有把 `game.js` 当模块导入，也没有把标记注入宿主 DOM。
- [ ] 嵌入容器有明确宽高；手机竖屏和桌面按第 3 节方式验证；iframe 的 `frame-src`、`X-Frame-Options`/`frame-ancestors` 已配置。
- [ ] `#btn-start` 可开始游戏；`P`/`Esc` 可暂停并继续；`Enter` 可在结算后重开；`Esc` 可从结算回菜单。
- [ ] 升级弹窗可出现并可用鼠标/触摸点击卡牌，`1`/`2`/`3` 也有效；三选一后继续战斗。
- [ ] 移动、冲刺、自动开火、02:00 Boss 和胜利/失败结算都可用。
- [ ] 用户手势后音效可播放；静音按钮和 `M` 生效；刷新后音效偏好随 `localStorage` 保留（存储可用时）。
- [ ] 结算后最高分更新，刷新后仍存在；如使用沙箱 iframe，已确认是否允许 `allow-same-origin` 及存储是否符合宿主期望。
- [ ] 如果父页面使用 `?debug`：父页面与游戏同源，`window.NeonCore` 已挂载且只用于测试/受控集成。
- [ ] 如果宿主跨域：没有依赖不存在的 `window.NeonCore`/`postMessage` 行为；确有结果回传需求时按第 7 节实现并自测。
- [ ] 移动端竖屏（至少 360×640）触控摇杆、冲刺按钮、卡牌点击可用。
- [ ] 目标 WebView 中无控制台错误；没有额外网络请求；加载的只有本地文件。
- [ ] 如修改了代码/DOM/存储键/接口：README、本文件、`ai-manifest.json` 已同步更新。

---

## 11. 验证记录

- **2026-12-21**：在 Microsoft Edge 159（Chromium）无头模式中用真实浏览器进行运行验证：
  - 脚本自动游玩完整对局并击败 Boss（最终验证版本约 2 分 10 秒一局；早前版本约 2 分 23 秒）。
  - 验证开始、移动、冲刺、升级三选一（键盘和点击）、暂停/继续、胜负结算、从结算重开、返回主菜单。
  - 验证最高分与音效开关写入/读取 `localStorage`，刷新后保留。
  - 验证桌面视口 800×600、1024×768、1280×720、1366×768、1440×900，移动/横屏 360×640、390×844、768×1024、844×390；无横向溢出或控制台报错。
  - 触屏模拟下验证了虚拟摇杆移动、点击卡牌选择强化和结果页布局。
- 2026-12-26 仅新增本集成声明、`ai-manifest.json` 与 README 入口，未改动运行时代码；因此上列运行验证仍对应同一份 `index.html` / `style.css` / `game.js`。
- 未验证：Firefox、Safari、各平台 WebView 的具体版本、屏幕阅读器完整流程、大规模并发、极小（低于 360×640）视口、跨源扩展后的消息桥（尚未内置）。

---

## 12. 文件与源码入口

```text
neon-core/
├─ index.html              独立页面、全部 DOM ID、favicon、加载 style.css 和 game.js
├─ style.css               菜单、HUD、卡牌、浮层、响应式与动画样式（全局 CSS）
├─ game.js                 游戏逻辑：配置、渲染、输入、音频、主循环、调试挂载
├─ AGENTS.md               ← 本文件（AI 集成声明）
├─ ai-manifest.json         机器可读的契约摘要
├─ README.md                面向玩家的运行/玩法/改造说明
├─ 启动游戏.bat             Windows 默认浏览器启动器（调用 index.html）
├─ play.bat                 同一启动器的英文文件名版本
└─ screenshots/             文档用截图（menu.png、levelup.png、boss.png）
```

- `game.js` 内部按注释分区：工具函数 → 游戏数据（`BASE`、`UPGRADE_DEFS`、`ENEMY_DEFS`）→ DOM/Canvas → 音效 → 输入 → 对局初始化（`startGame`/`showMenu`/`pauseGame`/`resumeGame`）→ 升级流程 → `finishGame` → 粒子和环 → 玩家/敌人/AI → 子弹与伤害 → 拾取物 → 渲染 → HUD → 事件绑定 → `exposeDebug` → 主循环/boot。
- 需要通过代码修改扩展时，优先复用现有函数（`startGame`、`pauseGame`、`resumeGame`、`showMenu`、`chooseUpgrade`、`finishGame`），不要复制一套新的状态机。
- 修改任何对外行为后，先更新本文件与 `ai-manifest.json`，再更新 README、重新验证并重新打包 ZIP。
