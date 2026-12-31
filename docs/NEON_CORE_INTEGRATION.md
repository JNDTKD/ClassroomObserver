# 彩蛋小游戏 NEON CORE 集成记录

> 集成对象：`C:\Users\Admin\Documents\deepseek-harness\default-workspace\neon-core`（由另一个 AI 编写）
> 集成依据：`neon-core/AGENTS.md`、`neon-core/ai-manifest.json`（声明版本 1.0.0）
> 宿主版本：课堂观察助手 `0.1.9-Beta.1i1f`，教师后台 Web `Web 0.1.5 Alpha.1a`
> 集成日期：2026-12-26

## 1. 集成方式（按契约）

- **原样复制整个 `neon-core/`** 到 `classroom-observer/static/games/neon-core/`：
  - 运行时三文件 `index.html`、`style.css`、`game.js` 同目录，相对路径不变；
  - 说明/许可/启动脚本/截图也一并复制（`AGENTS.md`、`ai-manifest.json`、`README.md`、`screenshots/`、`*.bat`）。
- **未修改 neon-core 运行时文件 / DOM / 存储键 / URL 行为**，因此不需要修改 `AGENTS.md` 或 `ai-manifest.json` 的声明内容；集成说明只写在本宿主文档中。
- 宿主用 **独立 iframe 文档** 加载游戏：
  - 生产路径：`/static/games/neon-core/index.html`（**不带 `?debug`**）；
  - iframe 明确宽高：`height: calc(100dvh - 44px)`、`width:100%`；
  - `allow="autoplay; fullscreen"` + `allowfullscreen`，`title` 已设置。
- 没有 `import/require/eval`、没有把游戏标记注入宿主 DOM、没有 blob/data URL、没有修改游戏文件；宿主与游戏同源，但没有依赖跨域 `postMessage`（游戏本来就没有）。
- 音频仍需用户在游戏内点击“开始作战”后才能播放；iframe 首次加载后需要点击游戏区域获得键盘焦点（游戏自身契约）。

### 文件完整性（复制前后 SHA-256 一致）

| 文件 | SHA-256 |
|---|---|
| `index.html` | `6a5a3b532802936cc45269a01738030e6a94e350925a10ec6565b2f8af521538` |
| `style.css` | `bb90774e0141cb07a8e665e8f50212962bc46b01eb7b5e97d89fde717e28db23` |
| `game.js` | `b526f92194f5d0bd82159fae420f1a550d41a67121560a9bc7b615b11e3831d8` |

## 2. 宿主交互

1. 在“关于”里连续点击 **Web 版本号 3 次**（或连续点击顶栏 Web 版本 3 次）→ 彩蛋版本号出现。
2. 彩蛋版本号**出现时**弹出 `#easterPromptModal`，标题“彩蛋小游戏”，正文 **“是否游玩彩蛋小游戏？”**，按钮：
   - **开始小游戏**（`#btnPlayEaster`）：关闭提示，打开全屏 `#neonGameModal`，设置 `#neonGameFrame.src = /static/games/neon-core/index.html`；
   - **先不玩**（`data-close="easterPromptModal"`）：只关闭提示，保留“关于”与彩蛋版本号显示。
3. 游戏覆盖层顶部是宿主工具栏（标题 + “关闭游戏”），下方 iframe 独立运行游戏。
4. 点“关闭游戏”（`#btnCloseGame`）：iframe `src` 置 `about:blank`（停止游戏/音频），隐藏覆盖层，回到教师后台/关于。
5. 游戏只使用自己的 Canvas/Web Audio 与浏览器 `localStorage` 的 `neoncore.best.v1`、`neoncore.sound.v1`；**不读取课堂画面、座位、账号、邀请码或事件**。宿主不向游戏传任何课堂数据。

> 说明：`?debug` 只在自动化验证时由测试探针临时使用；生产集成代码始终加载不带 `?debug` 的 URL，也不依赖 `window.NeonCore` 做计分/权限判断。

## 3. 目标 WebView 验证（Microsoft Edge / Chromium 无头，159.0.4402.78）

- [x] 三文件 HTTP 200，MIME 正确（html/css/js）；`/static/games/neon-core/` 可从宿主静态服务访问。
- [x] 独立 iframe 文档加载；未注入宿主 DOM；`allow-scripts` 无须（不使用 sandbox）；同源 localStorage 正常。
- [x] 彩蛋出现 → 提示“是否游玩彩蛋小游戏？”；开始小游戏 → `game_src=/static/games/neon-core/index.html`（生产 URL，无 debug）。
- [x] 游戏菜单可见、`#btn-start` 可点击；开始后 `#hud` 显示；暂停/继续按钮有效；关闭游戏后 iframe 为 `about:blank`。
- [x] 仅测试用的 `?debug` 探针：`start_state=playing`、升级三选一出现（`levelup=true, opts=3`）、点击卡牌后回到 `playing`、Boss 生成、`killBoss` 后 `over=true / win=true`、结算界面出现（最终得分 10700，测试 profile）。
- [x] 390×844 手机视口（宿主 iframe 390px）下彩蛋提示和游戏 iframe 可加载；游戏自身的 360×640/390×844 触屏验证见 neon-core 声明。
- [x] 关闭游戏后无残留游戏 iframe 播放；宿主关闭提示不触发游戏加载。
- [ ] 未验证：Firefox/Safari、具体 Android/iOS WebView、真实触屏设备、完整 2 分钟人工通关；这些是 neon-core 自身声明的未验证项。
- 未改动游戏代码，未重新运行 neon-core 的完整自动游玩（其声明记录了 2026-12-21 的完整通关验证）。

## 4. 许可与分发提醒

neon-core 的 `AGENTS.md`/`ai-manifest.json` 标注 **license: unspecified**（原创代码、无正式许可证文件）。把它随本安装包分发前，请先确认作者/学校的授权与再分发范围；本集成只按现有声明原样打包，不代表取得再分发许可。

## 5. 维护注意

- 如果以后修改了 neon-core 的 `index.html` / `style.css` / `game.js`：必须同时更新 `AGENTS.md`、`ai-manifest.json`，并按 neon-core 第 10 节检查清单重新验证；宿主侧的 `docs/NEON_CORE_INTEGRATION.md` 也需同步。
- 如果只是升级 neon-core 文件：重新复制整个目录并更新上面三文件 SHA-256、重新做目标 WebView 验证。
- 如果以后改了宿主的三击逻辑、提示弹窗 ID、iframe 路径或关闭行为：同步更新本文件与 README。
- 确保静态服务器继续提供 `index.html`/`style.css`/`game.js` 的正确 MIME，且没有阻止同源 iframe 的 CSP/X-Frame-Options/COEP/COOP。当前宿主没有设置这些限制。
