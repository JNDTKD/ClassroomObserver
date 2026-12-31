# 调研摘要：课堂行为识别 × 希沃协作（截至 2026-12-24）

> 结论先行：**没有找到**同时满足“教师个人可装 + 摄像头识别具体谁在讲话/传纸条 + 与希沃白板原生协作”的量产成品。下面是查到的几类方案、差距和来源；完整厂商/价格/采购细节可再整理。

## 1. 四类现有方案

| 类别 | 代表 | 摄像头/行为识别 | 与希沃白板协作 | 关键差距 |
|---|---|---|---|---|
| 希沃系 | 希沃课堂智能反馈（专业版/标准版/轻量版）、班级优化大师 AI 观察、掌上看班/设备巡视 | 专业版：4K 教师 + 多目学生 + 阵列麦 + AI 算力；抬头率、举手、专注度/情绪、参与度、师生互动、课堂热力图 | 原生在希沃账号/白板/信鸽/魔方体系内 | **没有公开宣称识别“偷偷讲话/交头接耳/传纸条”**；专业版要校级部署；AI 观察要人脸库/学校开通；掌上看班是人工看 |
| 校级行为分析 | 大华智慧教室/课堂摄像机、海康 AI 课堂观察、鸿合智瞳/AI 智慧屏、燧机、中视天威、AVA、轶伦等 | 大华公开写“交头接耳”，考场模式写“扭头张望/物品传递”；海康 8 类行为（抬头/举手/趴桌/玩手机等，不含讲话）；鸿合实时分心/趴睡/手机告警；燧机课堂“交头接耳”、考场“传递纸条” | 未发现原生协作；最多 RTSP/数据级接入 | 要专用摄像头/服务器/学校采购；没有独立第三方精度评测；“传纸条”多在考场/论文/专利，不在日常课堂 |
| 通用课堂管理 | ClassDojo、Classroomscreen、ClassIn、GoGuardian、Lightspeed、NetSupport、Ativion 等 | 基本不做摄像头视觉纪律识别；ClassIn 摄像头用于录播/互动；GoGuardian/Lightspeed 是设备/屏幕管控 | 未发现原生协作 | 不是“抓讲话/传纸条”；ClassDojo 是行为积分/家校沟通 |
| 开源/项目 | `smart-classroom`、创客中国项目、高校大创项目 | `smart-classroom`：按人评估说话（嘴部运动）、手机、低头、举手、转身；考试有相邻对向告警与教师复核 | 无 | 无传纸条、无希沃/中文、仓库无许可证、偏高校项目；可参考不可直接当成品 |

## 2. 希沃生态的关键事实

- **课堂智能反馈**：专业版才配“多目学生观察摄像机”和学生专注度/情绪/抬头率/举手等；标准版只有阵列麦；轻量版是纯软件上传分析。官方定位是教研/学情，不是纪律。公开采购示例：软件/套装约 0.4–1.6 万元/间（如 6,000 元/套、10,000 元/套、15,900 元/套），硬件/部署另计。
- **班级优化大师 AI 观察**：可到学生个人专注度/情绪/参与度，但需要学校开通、绑定教室设备，并上传学生人脸照片；属于敏感个人信息场景。
- **掌上看班/设备巡视**：管理员开启、教师申请/审核，实时看画面、远程喊话、截图/录制；**是人工巡视，不是 AI 自动事件**。现实教师确实会用“监控 + 掌上看班”看睡觉/玩手机/交头接耳，这证明需求真实；也说明“自动事件层”是空白。
- **开放平台**：开发者认证要求企业/事业单位，个人不能自助接入；API 主要是统一登录、教育数据/课表、三方资源、三率/RTSP 数据；没看到把“学生讲话事件”注入白板的能力。
- **EasiPlugin**：希沃白板有公开的原生插件 SDK（官方 EasiNote 组织仓库，.NET 6/WPF，可加工具栏/侧栏/窗口；`.exe`/`.enp` 分发）；但 SDK 仍是 alpha、版本耦合；正式分发/上架需希沃许可。可作为后续本地 PoC，不作为第一版前提。
- **ToS 红线**：不逆向/不注入/不自动操作希沃；摄像头可能被希沃巡视/AI 观察占用，建议外接 USB 摄像头。

## 3. 为什么“传纸条/谁在讲”不能当成成品卖点

- 普通 1080p、70° 视场，5–10 米处：脸约 20–40px、嘴部开合 2–4px、手 14–27px、A5 纸 20–41px；嘴部/手部/纸条检测不可靠。4K 只能线性改善，仍难支撑教室后排。
- 单麦克风没有方向；4 麦阵列在混响教室也只能区域级；2026 年真实中文课堂 4 通道说话人日志研究里，通用模型 DER 34.88%，域适应后 16.95%，且只分“教师/学生”，不分具体学生。
- 传纸条是稀疏事件；即使假阳性低，基率也会把精确率拉到很低；没有公开数据集；不建议做成自动认定/处分。
- 现实做法：**前 2–3 排座位级候选 + 后排区域级 + 相邻互动/疑似递物候选 + 教师确认**；本版先做“持续讲话/交头接耳”。

## 4. 对自研 MVP 的启示

- 买/复用摄像头、边缘算力；不要自研硬件。
- 自己做“事件层 + 教师确认 + 证据链 + 座位级去标识化 + 希沃旁路协作”。
- 默认不做人脸/声纹；不做公开排名/自动处分；本地处理、短留存；真实课堂先取得学校授权/家长同意。
- 先做独立应用 + 悬浮窗/热键；等验证需求后，再评估希沃原生插件/开放平台合作。
- 产品定位：教师课堂观察/教学反思助手，而不是“纪律监控/取证”。政策支持“分析课堂教学行为、开展循证教研”，不支持“纪律监控”。

## 5. 主要来源

**希沃**

- 专业版/标准版/轻量版差异：<https://help.seewo.com/edulyse/OIQHmJnioD>（2026-08-27）
- 希沃 AI 课堂方案（多模态/3D 课堂孪生）：<https://www.seewo.com/article/detail/2936>（2026-06-03）
- 班级优化大师 AI 观察：<https://help.seewo.com/student-growth/3DWRvqBrZQ>
- 掌上看班：<https://help.seewo.com/hugo/vpklc0551u>；设备巡视：<https://help.seewo.com/hugo/R5CnrAFhzI>
- 希沃开放平台：<https://open.seewo.com/>；平台概述：<https://open.seewo.com/document/555>
- EasiPlugin 示例：<https://github.com/EasiNote/EasiPlugin.Sample>
- 采购价格示例：[6,000 元/套](https://zfcg.szexgrp.com/jyfw/details.html?contentId=20797452)、[10,000 元/套](http://www.ccgp.gov.cn/cggg/dfgg/zbgg/202604/t20260430_26488070.htm)

**行为分析/硬件**

- 大华智慧教室（“交头接耳”）：<https://www.dahuatech.com/cn/cases/info/95.html>
- 大华 WizMind 课堂摄像机（考场 looking around / passing object）：<https://www.dahuasecurity.com/de/products/network-products/network-cameras/WizMind-8-Series/8-Series/Classroom-Series/IPC-HDBW8841H-Z-LB>
- 鸿合智瞳/AI 智慧屏：<https://www.honghe-tech.com/index/CompanyNews/1036.html>
- 燧机考场行为：<https://www.sjzrobot.com/news/hyzx/12405.html>；课堂行为：<https://www.sjzrobot.com/fangan/11741.html>
- 中视天威智慧云录播巡课（含“交头接耳”）：<https://www.bjzstw.com/system/news.html?id=686>
- 海康课堂人脸（行为）分析服务器手册（8 类行为；2022）：<https://www.hikvision.com/content/dam/hikvision/products/S000000365/S000000641/S000003776/S000004217/OFR001621/M000014942/%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8C/UD26939B_%E6%B5%B7%E5%BA%B7%E5%A8%81%E8%A7%86%E8%AF%BE%E5%A0%82%E4%BA%BA%E8%84%B8%EF%BC%88%E8%A1%8C%E4%B8%BA%EF%BC%89%E5%88%86%E6%9E%90%E6%9C%8D%E5%8A%A1%E5%99%A8_%E6%93%8D%E4%BD%9C%E6%89%8B%E5%86%8C_4.51.100_20220122.PDF>
- 奥威亚 AI 循证教研：<https://www.ava.com.cn/index.php/news_1/1111.html>

**开源/研究**

- smart-classroom：<https://github.com/fsaidov11/smart-classroom>
- SCB-Dataset3（举手/阅读/写作/手机/低头/趴桌；不含传纸条）：<https://arxiv.org/abs/2310.02522>
- MediaPipe Pose/Face：<https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker>、<https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker>
- Silero VAD：<https://github.com/snakers4/silero-vad>

**法规/合规**

- 《个人信息保护法》：<http://www.npc.gov.cn/npc/c2/c30834/202108/t20210820_313088.html>
- 《人脸识别技术应用安全管理办法》：<https://www.cac.gov.cn/2025-03/21/c_1744174262156096.htm>
- 《公共安全视频图像信息系统管理条例》：<https://www.gov.cn/zhengce/content/202502/content_7003024.htm>
- 2026 年个人信息保护系列专项行动：<https://www.cac.gov.cn/2026-04/02/c_1776867645836849.htm>
- 教育部等五部门《“人工智能+教育”行动计划》：<http://www.moe.gov.cn/srcsite/A16/s3342/202604/t20260410_1433240.html>
- 全国教育辟谣：“智慧教室”会侵犯学生隐私系误读：<https://ah12377.cn/index.php/newsDetail/2770>（2026-11-06）

> 价格为公开采购/标书示例，不是厂商报价；行为识别准确率均无独立第三方评测。以上是桌面研究，未做实机/课堂实测。
