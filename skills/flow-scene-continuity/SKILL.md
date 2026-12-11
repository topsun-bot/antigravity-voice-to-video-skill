---
name: flow-scene-continuity
description: >-
  Single Source of Truth for operating Google Flow (https://flow.google.com/)
  with Google AI Ultra: Fast-Path auth check, Manual Mode, mandatory pre-spend
  credit checkpoint, in-Flow Nano Banana 3 cast_sheet & layer/cutout editing, calm anti-bot
  batching, Omni 1.2 Flash 15s workflow, duration-reset guard, Inline Edit +
  clean-plate compositing, p=speech_edit boundary, and 1080p/4K archiving.
---

# Google Flow 制片与连续性操控规范（唯一真相源 · v4.3）

本技能统一定义在 **`https://flow.google.com/`** 内进行全流程 AI 视频制片的操作规范与避坑红线（通过 Antigravity `browser` 子智能体 `Model: "flash"` 执行，零额外 API 费用）。

---

## 1. 入口、Fast-Path 登录快检与手动模式

1. **规范入口与会话复用**：直接打开 **`https://flow.google.com/`**（跳过旧跳转链）；多步操作一律用 `send_message` 复用同一已登录的 `browser` 子智能体标签页，不要在步骤之间销毁空闲子智能体。
2. **语义化定位**：向浏览器子智能体下达可见按钮文字与视觉状态目标，避免硬编码脆弱 CSS 选择器。
3. **登录态快检（Fast-Path）**：
   - 凭首屏 DOM（右上角 `Account details` 头像、`ULTRA`/`PRO` 徽章、`+ New project` / `新建项目`、无 `Sign in`）+ URL 停留在 `https://flow.google.com/` + `batchexecute` 返回 HTTP `200` 三重信号秒判已登录。
   - **安全禁令**：严禁通过 `page.evaluate` 读取 `document.cookie`、`localStorage` 或 `sessionStorage`；遇登录页（`accounts.google.com`）、CAPTCHA、异常活动拦截（`异常活动`）或 `PAYMENT_REQUIRED` 立即停止上报，交由用户亲自处理，严禁绕过。
4. **关闭 Flow Agent（Manual Mode）**：新建项目后第一时间关闭会自动改词的 `Flow Agent` / `Flow 智能体` 开关，保证精准导演提示词不被篡改。

---

## 2. 首选模型、时长重置防呆、实时积分与防风控分批

- **首选模型（已适配 2026-12-05 旧模型退场）**：
  - **`Omni 1.2 Flash`（主力）**：单次直出 **`3–15 秒`** 长镜头（`720p · 8s` 约 24 积分、`10s` 约 30 积分、`15s` 约 60 积分；`1080p` 重塑 `<=10s` 免费 `+0`，`11–15s` 仅 `+5` 积分），原生支持参考图与长连贯动作。
  - **`Veo 3.1 - Lite`**：纯基础镜头的低成本备选。
  - *退场提醒*：`Veo 3.1 - Fast`、`Veo 3.1 - Quality`、`Omni 1.1 Flash` 已停用，新项目不再选用。
- **时长自动重置防呆（必查）**：Flow 每次提交生成后，**时长滑块会自动复位回 `8 秒`**！提交 `15 秒`、`10 秒` 或 `9 秒` 等非 8 秒镜头前，**每镜必须显式核对并重新选中目标时长**。
- **开拍前点数确认（`checkpoint` 强门禁 · 默认必执行）**：
  - 在提交**任何扣分视频生成**（或 `4K` 超分）之前，必须先估算总点数（或读取页面实时 `Generating will use <N> credits` / `生成将消耗 <N> 个点数`），把总镜数、预估点数与 0 积分人物卡一并汇报给用户，**获用户确认后再扣第 1 点**；
  - 仅当用户明确要求「全自动 / 不用确认直接拍完」时进入 `auto` 模式。
- **防风控稳步分批（大项目铁律）**：
  - 严禁一口气高频连发 10–20 镜（极易触发 Flow `异常活动` 拦截）；
  - 统一按 **每批 3–4 镜** 推进，单批内每次提交间隔 **8–10 秒**，单批下载后自然停顿做 **2fps 逐帧精检**（既给账号自然冷却窗口，又能早发现早修，同时避免 `browser` 子智能体长指令触发上下文截断）。

---

## 3. 主体一致性：站内 0 积分 `cast_sheet`、Characters 与背景覆盖法

1. **站内 `Nano Banana 3` `cast_sheet`、局部精修与透明底切图（彻底规避浏览器上传拦截 · 强烈推荐）**：
   - Antigravity 浏览器沙盒在 Google 认证页禁止自动化 `setInputFiles` 上传本地图片；
   - **零人工全自动解法**：先在 Flow 项目内切到 **`图片`（默认选 `Nano Banana 3`，若账号未推送则回退 `Nano Banana 2.1`；`16:9`，`x1`，以页面实时点数提示为准）** 直接生成统一的多造型全身人物参考卡 `cast_sheet`（如左居家装 + 中商务装 + 右配角，均标明饰品佩戴具体手指），下载后用 `read_file` 验图通过，即可直接从站内素材库挂载到全部 **`视频 → 素材 (Ingredients)`** 镜头，无需任何外部文件上传！
   - **Nano Banana 3 实用编辑操作**：局部物件/配色/饰品不符时直接用局部精准改图或蒙版定向修改（背景与主体其余部分保持不动，不必整张重抽）；需前景/背景分离或单图转 3D 时，可直接生成原生透明底 RGBA PNG 或拆分图层。
   - **佩戴手位对齐**：验图时务必按**人物自身左右手**核对戒指/手表/配饰实际落在哪只手（面对镜头时画面右侧 = 人物左手），同步统一所有分镜提示词手位描述，防止模型与参考图打架。
2. **专用角色建档（Characters）**：也可在 `/project/<id>/character` 为核心主角建档锁定多角度外观，或用 `Collection` 分组管理。
3. **单参考图跨场景「背景与光影强制覆盖法」**：
   - 挂单张灰底/白底锁定角色卡跨场景换光影时，在提示词开头显式写死：
     > `Matching ONLY the [left/center/right] figure (...) from the reference image; completely ignore the reference image's grey studio background and the other figures, placing only him/her inside [目标光影/场景/机位]...`

---

## 4. 镜头连续性与局部精修

- **`Extend` 无缝延长（连续动作/一镜到底）**：在 `Scenes` 或 Clip Editor（`/project/<id>/edit/<clipId>`）选中满意镜头点击 `Extend`，延续同一光影/运镜/动作至 15–30 秒。
- **`Save frame` 尾帧接续**：对上一镜满意尾帧点击 `Save frame` 存进素材库，下一镜切至 **`视频 → 帧 (Frames)`** 设为起始帧，实现零跳切切镜。
- **「先尾后首」关键帧法**：需同时锁死首尾帧时，**先生成信息量最满的尾帧，再局部修改退回首帧**（纯推进直接将首帧裁剪放大作为尾帧），构图与机位 100% 不漂移。
- **在线局部修改（Inline Video Edit）+ 干净底板合成**：
  - 镜头演技与构图均已 10/10 仅局部有小瑕疵（如多出一枚多余戒指、多出一个杯子）时，优先在 Clip Editor 用简短指令定向修单一要素并追加 `"Keep everything else the same."`；
  - 若 Inline Edit 在修复目标瑕疵的同时顺带把旁边本该保留的小物件（如食指智能戒指）抹淡，因两版镜头像素 1:1 对齐，可用本地 Python/OpenCV 仅把新版修复区域的干净像素羽化合成回原版（Clean-Plate Compositing），零积分浪费实现电影级无痕修复。

---

## 5. V2V 上传边界：真人 `.mp4` 禁传 vs 无声 3D 灰模 `.mp4` 可用

- **真人实拍 / 带人声 `.mp4`（硬拦截）**：Google Flow 网页端对上传的真人 `.mp4` 强执行 **`p=speech_edit`** 拦截；即便提前用 `ffmpeg -an` 剥离全部音轨，也会因网页端缺少无声开关而报 `音频生成失败`。遇到真人参考视频/舞蹈 MV 翻拍，直接本地跑 `prep_v2v_segments.py` 提取完整原音轨（`master_audio.m4a`）和全片分镜接触表 → 在 Flow 内**仅挂载角色参考图**用 `Omni 1.2 Flash` 生成 → `build_video.py` 用 `bgm.replace_audio: true` 直贴完整原音轨。
- **无声 3D 灰模 / Blender Previs `.mp4`（`-an`，非真人素模/机甲/载具/场景）**：可走 Flow `Omni 1.2 Flash` V2V 精确锁定运镜、空间布局与多镜切点（步骤见 `voice-to-video/references/v2v-3d-pipeline.md`）。因受保护认证页禁止浏览器自动化上传，需将无声 `.mp4` 放至 `browser_sandbox/uploads/` 后请用户在 Flow 面板手动点击 1 次 `上传媒体`，再配合参考卡与提示词提交生成。

---

## 6. 下载、超分与防错位归档

- **`1080p`（默认推荐）**：下载 **`1080p 已高清重塑`**（`1–10s` 免费 `+0 积分`，`11–15s` 仅 `+5 积分/镜`）；无需额外再跑本地 Real-ESRGAN 超分。
- **`4k`（仅用户明确选择时）**：点击 **`4K` 超分（`+50 积分/镜`）** 下载。
- **逐镜防错位**：多镜下载必须逐个下载并立刻记录 UUID 文件名与分镜号映射，归档为 `<project_dir>/work/generated_videos/scene_01.mp4`...，严禁混序。
