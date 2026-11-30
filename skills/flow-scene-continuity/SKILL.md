---
name: flow-scene-continuity
description: >-
  Single Source of Truth for operating Google Flow (https://flow.google.com/)
  with Google AI Ultra: Fast-Path auth check, Manual Mode, Omni 1.2 Flash 15s
  workflow, duration-reset guard, Flow Characters (/character), Background
  Override, Extend, Save-frame start/end chaining, Inline Edit, live credit
  reading, p=speech_edit boundary, and 1080p/4K ordered archiving.
---

# Google Flow 制片与连续性操控规范（唯一真相源 · v4.0）

本技能统一定义在 **`https://flow.google.com/`** 内进行全流程 AI 视频制片的操作规范与避坑红线（通过 Antigravity `browser` 子智能体 `Model: "flash"` 执行，零额外 API 费用）。

---

## 1. 入口、Fast-Path 登录快检与手动模式

1. **规范入口与会话复用**：直接打开 **`https://flow.google.com/`**（跳过旧跳转链）；多步操作一律用 `send_message` 复用同一已登录的 `browser` 子智能体标签页，不要在步骤之间销毁空闲子智能体。
2. **语义化定位**：向浏览器子智能体下达可见按钮文字与视觉状态目标，避免硬编码脆弱 CSS 选择器。
3. **登录态快检（Fast-Path）**：
   - 凭首屏 DOM（右上角 `Account details` 头像、`ULTRA`/`PRO` 徽章、`+ New project` / `新建项目`、无 `Sign in`）+ URL 停留在 `https://flow.google.com/` + `batchexecute` 返回 HTTP `200` 三重信号秒判已登录。
   - **安全禁令**：严禁通过 `page.evaluate` 读取 `document.cookie`、`localStorage` 或 `sessionStorage`；遇登录页（`accounts.google.com`）、CAPTCHA 或 `PAYMENT_REQUIRED` 立即暂停交由用户操作。
4. **关闭 Flow Agent（Manual Mode）**：新建项目后第一时间关闭会自动改词的 `Flow Agent` 开关，保证精准导演提示词不被篡改。

---

## 2. 首选模型、时长重置防呆与实时积分

- **首选模型（已适配 2026-12-05 旧模型退场）**：
  - **`Omni 1.2 Flash`（主力）**：单次直出 **`3–15 秒`** 长镜头（`720p · 8s` 约 24 积分、`10s` 约 30 积分、`15s` 约 60 积分；`1080p` 重塑 `<=10s` 免费 `+0`，`11–15s` 仅 `+5` 积分），原生支持参考图与长连贯动作。
  - **`Veo 3.1 - Lite`**：纯基础镜头的低成本备选。
  - *退场提醒*：`Veo 3.1 - Fast`、`Veo 3.1 - Quality`、`Omni 1.1 Flash` 将于 **2026 年 12 月 5 日**停用，新项目不再选用。
- **时长自动重置防呆（必查）**：Flow 每次提交生成后，**时长滑块会自动复位回 `8 秒`**！提交 `15 秒`、`10 秒` 或 `9 秒` 等非 8 秒镜头前，**每镜必须显式核对并重新选中目标时长**。
- **读取页面实时积分 & 自治模式**：
  - 配好参数后优先直接读取页面实时 **`Generating will use <N> credits`**（或中文 `生成将消耗 <N> 个点数`）。
  - **`checkpoint` 模式（默认）**：汇报真实扣分，等用户确认后再提交或做 `4K` 超分。
  - **`auto` 模式**：仅当用户明确要求全自动时连续提交（大项目建议每 5 镜分批抽帧自检）。

---

## 3. 主体一致性：Characters、素材库与背景覆盖法

1. **专用角色建档（Characters）**：在 `/project/<id>/character` 为核心主角建档锁定多角度外观；辅助场景/道具优先在站内用 **`图片`（`Nano Banana 2.1`，`x1`）** 生成入库，或用 `Collection` 分组管理，视频面板选 **`视频 → 素材 (Ingredients)`** 挂载。
2. **剧情长片资产三件套**：多场剧情片优先出 `16:9` 白底角色身份板（正面全身 + 背/侧/坐/蹲 + 3 表情）、场景正打/反打/全景无人物三图，以及标注真实厘米数的白底道具图。
3. **单参考图跨场景「背景与光影强制覆盖法」**：
   - 当整片只挂 1 张锁定角色图（如灰底舞室角色卡）但需要跨场景高反差换灯光时，在提示词开头显式写死：
     > `matching ONLY the character design from the reference image; completely ignore the reference image's grey background and flood the scene with [目标光影/场景/机位，如 blazing warm golden spotlights / straight-down God's-eye overhead circular white spotlight]...`

---

## 4. 镜头连续性与局部精修

- **`Extend` 无缝延长（连续动作/一镜到底）**：在 `Scenes` 或 Clip Editor（`/project/<id>/edit/<clipId>`）选中满意镜头点击 `Extend`，延续同一光影/运镜/动作至 15–30 秒。
- **`Save frame` 尾帧接续**：对上一镜满意尾帧点击 `Save frame` 存进素材库，下一镜切至 **`视频 → 帧 (Frames)`** 设为起始帧，实现零跳切切镜。
- **「先尾后首」关键帧法**：需同时锁死首尾帧时，**先生成信息量最满的尾帧，再局部修改退回首帧**（纯推进直接将首帧裁剪放大作为尾帧），构图与机位 100% 不漂移。
- **在线局部修改（Inline Video Edit）**：镜头整体满意仅局部想改时，在 Clip Editor 用简短指令改单一要素并追加 `"Keep everything else the same."`。

---

## 5. 硬边界红线：禁止上传真人视频走 Flow 网页端 V2V

- **实测硬拦截**：Google Flow 网页端对上传的真人 `.mp4` 强执行 **`p=speech_edit`** 拦截；即便提前用 `ffmpeg -an` 剥离全部音轨，也会因网页端缺少无声开关而报 `音频生成失败`。
- **正确解法**：遇到参考视频/舞蹈 MV 翻拍，直接本地跑 `prep_v2v_segments.py` 提取完整原音轨（`master_audio.m4a`）和全片分镜接触表 → 在 Flow 内**仅挂载角色参考图**用 `Omni 1.2 Flash` 生成高动态分镜 → `build_video.py` 用 `bgm.replace_audio: true` 直贴完整原音轨。

---

## 6. 下载、超分与防错位归档

- **`1080p`（默认推荐）**：下载 **`1080p 已高清重塑`**（`1–10s` 免费 `+0 积分`，`11–15s` 仅 `+5 积分/镜`）；无需额外再跑本地 Real-ESRGAN 超分。
- **`4k`（仅用户明确选择时）**：点击 **`4K` 超分（`+50 积分/镜`）** 下载。
- **逐镜防错位**：多镜下载必须逐个下载并立刻记录 UUID 文件名与分镜号映射，归档为 `<project_dir>/work/generated_videos/scene_01.mp4`（或 `seg_01.mp4`）...，严禁混序。
