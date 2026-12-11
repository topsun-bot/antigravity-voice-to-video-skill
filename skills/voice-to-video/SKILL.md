---
name: voice-to-video
description: >-
  Full-auto Google Flow Ultra & Gemini Veo cinematic video production skill for
  Google Antigravity. Progressive-disclosure 4-phase pipeline with mandatory
  pre-flight 4-axis alignment & credit checkpoint, free unified Gemini 3.8 TTS
  natural narration, real dynamic AI videos via flow-scene-continuity, exact-length
  1080p/4K NLE assembly, and zero-round-cap non-downgraded audio-visual QA.
---

# Voice-to-Video Cinema Pipeline (v4.4)

> **三条铁律**：1) 严禁用静态图推拉冒充动态成片；2) **哪怕用户已给完整文案，开拍前也必须先用 1 次 `ask_question` 对齐「画风 + 画质 + 字幕 + 配音」并在扣分前确认点数**；3) 前期分镜审核与成片独立终审均**不设轮次上限、严禁降级 `flash-lite`**，修到无条件 `PASS`（0 P0 / 0 P1）才交付。

## 按需加载索引（只在进入对应环节时读取）

| 何时读取 | 文件路径 | 用途 |
| :--- | :--- | :--- |
| 开拍定调 / 选题材 / MV 卡点 | [references/director-playbooks.md](./references/director-playbooks.md) | 4 维强制对齐卡、4 类题材语法、MV 先定曲、反塑料味与省积分修复 |
| 3D 灰模 V2V / Colab 4K60 升级 | [references/v2v-3d-pipeline.md](./references/v2v-3d-pipeline.md) | Hunyuan3D-2.1 建 `.glb`、Blender 无声灰模预演、Flow V2V 渲染与 Colab 4K60 升级步骤 |
| 写分镜 JSON 字段 | [references/script-template.md](./references/script-template.md) | `script.json` 结构、`visual.hflip`、Gemini TTS 与零拆词字幕配置 |
| 写镜头英文提示词 | [references/prompt-craft.md](./references/prompt-craft.md) | 6 要素公式、站位锚点、防色彩漂移尾句、16 大 AI 穿帮避坑表、防穿模/防变形两档规则 |
| 用 Google Flow 网页端生片 | 同插件 **`flow-scene-continuity`** 技能 | Flow 全部实操：登录快检、站内 0 积分角色卡、防风控分批、Inline Edit、点数确认 |
| 用 API 并发后端生片 | [references/google-video-engines.md](./references/google-video-engines.md) | Gemini API / Vertex AI / Seedance 并发配置 |
| 单镜入剪前 / 合片后审片 | [references/video-review-prompt.md](./references/video-review-prompt.md) | 2fps 法医审查（Gate-2 安全窗 / Gate-3 分页 + 7 类穿帮）、零降级多模态审片 Prompt、独立终审导演清单 |

## 0. 环境自检（`<SKILL_DIR>` 为本 `SKILL.md` 所在目录）
```bash
PY="$( [ -x "<SKILL_DIR>/.venv/bin/python" ] && echo "<SKILL_DIR>/.venv/bin/python" || ( [ -x ".venv/bin/python" ] && echo "<SKILL_DIR>/.venv/bin/python" || echo "python3" ) )"
"$PY" "<SKILL_DIR>/scripts/check_env.py"   # 缺依赖时跑: bash "<SKILL_DIR>/scripts/setup.sh"
```

## Phase 1: 强制 4 维对齐与输入预处理
1. 读取 `references/director-playbooks.md`；**无论是否已有完整脚本/逐字稿/PPT**，只要用户未在当前消息中全部明确指定，必须先发起 **1 次合并 `ask_question`** 对齐：
   - **视觉画风**（给出 2–3 个反差明显的视觉方向，避免文案确定但画风跑偏）；
   - **导出清晰度**（`1080p` 推荐默认 / `4K` 超分）；
   - **字幕开关**（默认纯净无字幕 / 清晰中文字幕）；
   - **配音与声线**（默认保留原生 AI 声景 / 自然男声 / 自然女声 / 指定风格）。
2. 按输入类型预处理：
   - **PPT / PDF**：`"$PY" "<SKILL_DIR>/scripts/parse_deck.py" --input "<deck>" --out-dir "<project_dir>/work/deck" --render-slides`
   - **本地参考视频 / MV**（严禁上传真人 `.mp4` 进 Flow 网页端）：`"$PY" "<SKILL_DIR>/scripts/prep_v2v_segments.py" --input "<ref.mp4>" --project-dir "<project_dir>" --chunk-seconds 15 --resolution 1080p`，并用 `read_file` 审阅 `work/storyboard_ref/sheet_*.jpg`。
   - **录音口播**：`"$PY" "<SKILL_DIR>/scripts/transcribe_audio.py" --input "<audio>"`

## Phase 2: 自然配音定长 + 分镜脚本 + 无上限独立只读审核
1. **若开启解说配音（Audio-First）**：
   - 有 `GEMINI_API_KEY` 时默认用 `generate_tts.py --engine gemini`（免费 `gemini-3.8-flash-lite-tts` `v1beta` Interactions API，按 3–4 幕连续合成同一声线再按静音谷精准切分，彻底消除音色跳变与机械腔，并省每日免费额度；无 Key 时自动回退 `edge-tts`）。
   - **必听审**：用 `read_file` 直接试听全部配音片段，核对多音字、专业词与起止无吞字，并按实测配音时长反推每镜 Flow 时长（确保 `audio_dur + 0.35s <= flow_duration_sec <= 15s`）。
2. 参考 `references/script-template.md` 与 `references/prompt-craft.md` 创建 `<project_dir>/script.md` 与 `script.json`。
3. **`>=4` 镜项目必过无上限独立审核**：拉起全新只读 `research` 子智能体（`Model: "inherit"`，仅传 `script.json` 与 `prompt-craft.md`）核查空间轴线、版权词、单镜动作过载、负面词反触发、连续 `>=3` 镜同运镜与转场余量；**凡检出 P0/P1 阻断项必须修复并持续复审（不设 2 轮上限），直到获得无条件 `VERDICT: PASS` 再进入生片！**

## Phase 3: 站内 0 积分角色卡 + 点数确认 + 分批真·动态生片
- **路径 A（默认 · 零额外 API 费）**：严格按 **`flow-scene-continuity`** 技能由 `browser` 子智能体（`Model: "flash"`）操作 `https://flow.google.com/`：
  1. 先在 Flow 站内用 **`Nano Banana 3`**（若当前账号尚未推送则回退 `Nano Banana 2.1`）生成多造型 `cast_sheet` 人物参考卡入库并用 `read_file` 验图（彻底规避浏览器在 Google 登录页的上传拦截；局部细节可直接用 Nano Banana 3 精准局部改图，无需整张重抽）；
  2. **可选 3D 灰模 V2V 路径**（需要精确控制运镜、场景布局或多镜硬切时）：按 [references/v2v-3d-pipeline.md](./references/v2v-3d-pipeline.md) 走「Colab `Hunyuan3D-2.1` 建 `.glb` → Blender 导出无声 24fps 灰模 `.mp4`（`-an`）→ 灰模预审 → 用户在 Flow 点一次上传后用 `Omni 1.2 Flash` V2V 渲染」；
  3. **开拍前点数确认（`checkpoint` 强门禁）**：向用户展示分镜摘要、人物卡预览及预计/实时消耗点数，获用户确认后再提交扣分视频生成（仅当用户明确要求全自动时跳过）；
  4. **稳步分批 + Gate-2 2fps 审查**：大项目按 **3–4 镜/批**、提交间隔 8–10 秒稳步推进防风控；每批下载 `1080p 已高清重塑` 后立刻对每条新片跑 `"$PY" "<SKILL_DIR>/scripts/forensic_sheets.py" clip ...`，由独立只读子代理给出安全窗、`NO-GO` 点与 `KEEP_SFX/MUTE_SFX`（见 `references/video-review-prompt.md`），剪辑只用安全窗；安全窗不足 2.5 秒的镜头保留旧版备份后重拍或 `Inline Video Edit`。
- **路径 B（已配 API Key）**：参考 `references/google-video-engines.md`，并发执行 `prepare_subjects.py` 与 `generate_videos.py --provider auto --concurrency 4`。

## Phase 4: 精准等长合片 + 无上限零降级三重质检
1. 本地合片（内置等长音频母带、零 `loudnorm+amix` 截尾、`visual.hflip` 镜像支持、零拆词中文字幕）：
   ```bash
   "$PY" "<SKILL_DIR>/scripts/build_video.py" --script "<project_dir>/script.json" --resolution 1080p  # 或 4k
   ```
2. **Gate-3 2fps 分页 + 旗舰分段直读自检**：运行 `"$PY" "<SKILL_DIR>/scripts/forensic_sheets.py" film --input "<project_dir>/output/final.mp4" --out-dir "<project_dir>/work/forensic" --cut-times "<切点秒数>"`（疑似区间再跑 `spot` 补 5fps），用 `read_file` 检查全部 `film_2fps_*.jpg` 与 `cuts_2fps_part*.jpg`，按 7 类必查穿帮逐格核对，并运行：
   ```bash
   "$PY" "<SKILL_DIR>/scripts/review_video.py" --video "<project_dir>/output/final.mp4" --script "<project_dir>/script.json" --chunk-seconds 65
   ```
   - 有 API Key 时仅用旗舰模型审片（**严禁降级 `flash-lite`**）；无论 API 是否可用，均会导出 `<6MB` 分段代理片供当前旗舰模型及独立终审子代理直接 `read_file` 连看带听！
3. **无上限独立终审导演**：拉起全新只读 `research` 子智能体（`Model: "inherit"`，严禁降级）按 `references/video-review-prompt.md` 全片连看带听审阅所有 2fps 分页、切点帧图、分段代理片、原始配音 WAV 与母带指标（音画差 `<5ms`、`-16~-18.5 LUFS`、`True Peak <= -1.0 dBFS`、物体/左右手佩戴守恒）。**检出任何 P0/P1 持续修复复审不设轮次上限，拿到无条件 `VERDICT: PASS` 后再交付用户。**
4. **可选 Colab 4K 60fps 升级**：`1080p` 母版验收通过后，可按 `references/v2v-3d-pipeline.md` 在免费 Colab GPU 运行 `scripts/colab_4k60_upscale.py` 升级至 `4K 60fps`（完成后立即销毁 Colab 会话）。
