---
name: voice-to-video
description: >-
  Full-auto Google Flow Ultra & Gemini Veo cinematic video production skill for
  Google Antigravity. Minimalist 4-phase pipeline with progressive disclosure:
  converts voice/text ideas, reference videos/MVs, or PPTX/PDF decks into
  audited storyboards, real dynamic AI videos (via flow-scene-continuity or API
  backends), clean 1080p/4K NLE assembly (subtitles/TTS strictly opt-in), and
  visual + Gemini audio-visual multimodal review.
---

# Voice-to-Video Cinema Pipeline (v4.0)

> **两条铁律**：1) 严禁用静态图推拉冒充动态成片；2) 默认输出纯净动态片（字幕/配音/章节角标全关，保留原生 AI 声景或原音轨直贴），仅在用户明确要求解说/字幕时开启。

## 按需加载索引（只在进入对应环节时读取）

| 何时读取 | 文件路径 | 用途 |
| :--- | :--- | :--- |
| 开拍定调 / 选题材 / MV 卡点 | [references/director-playbooks.md](./references/director-playbooks.md) | 10 秒定调卡、4 类题材语法、MV 先定曲、反塑料味与省积分修复 |
| 写分镜 JSON 字段 | [references/script-template.md](./references/script-template.md) | `script.json` 结构与 `visual.type`（极简示例见 [sample-script.json](./examples/sample-script.json)） |
| 写镜头英文提示词 | [references/prompt-craft.md](./references/prompt-craft.md) | 6 要素公式、站位锚点、防色彩漂移尾句、16 大 AI 穿帮避坑表 |
| 用 Google Flow 网页端生片 | 同插件 **`flow-scene-continuity`** 技能 | Flow 全部实操：登录快检、模型/时长防呆、Characters/Extend、`p=speech_edit` 红线 |
| 用 API 并发后端生片 | [references/google-video-engines.md](./references/google-video-engines.md) | Gemini API / Vertex AI / Seedance 并发配置 |
| 合片后连看带听审片 / 粗筛 | [references/video-review-prompt.md](./references/video-review-prompt.md) | Gemini 多模态音画 10 维审片 Prompt、2 秒粗筛与时间戳核验护栏 |

## 0. 环境自检（`<SKILL_DIR>` 为本 `SKILL.md` 所在目录）
```bash
PY="$( [ -x "<SKILL_DIR>/.venv/bin/python" ] && echo "<SKILL_DIR>/.venv/bin/python" || ( [ -x ".venv/bin/python" ] && echo ".venv/bin/python" || echo "python3" ) )"
"$PY" "<SKILL_DIR>/scripts/check_env.py"   # 缺依赖时跑: bash "<SKILL_DIR>/scripts/setup.sh"
```

## Phase 1: 定调与输入预处理
1. 读取 `references/director-playbooks.md`；宽泛主题用一次 `ask_question` 对齐「3 个视觉方向 + `1080p`/`4k` 画质」，已有脚本/PPT/参考视频则跳过方向题。
2. 按输入类型预处理：
   - **PPT / PDF**：`"$PY" "<SKILL_DIR>/scripts/parse_deck.py" --input "<deck>" --out-dir "<project_dir>/work/deck" --render-slides`
   - **本地参考视频 / MV**（严禁上传真人 `.mp4` 进 Flow 网页端）：`"$PY" "<SKILL_DIR>/scripts/prep_v2v_segments.py" --input "<ref.mp4>" --project-dir "<project_dir>" --chunk-seconds 15 --resolution 1080p`，随后用 `read_file` 审阅 `work/storyboard_ref/sheet_*.jpg`。
   - **录音口播**：`"$PY" "<SKILL_DIR>/scripts/transcribe_audio.py" --input "<audio>"`

## Phase 2: 分镜脚本与独立只读审核（防抽卡）
1. 参考 `references/script-template.md` 与 `references/prompt-craft.md` 创建 `<project_dir>/script.md` 与 `script.json`。
2. **`>=4` 镜项目必过独立审核**：拉起全新只读 `research` 子智能体（仅传 `script.json` 路径）核查站位矛盾、敏感版权词、单镜塞多动作与时长匹配；若检出 P0/P1 阻断项，修完必须复审确认「通过」（最多 2 轮封顶）再烧积分。
3. 仅在 `tts.enabled == true` 时运行 `generate_tts.py --script "<project_dir>/script.json"`；可选跑 `generate_videos.py --script "<project_dir>/script.json" --estimate-only` 预估积分。

## Phase 3: 真·动态 AI 视频生成
- **路径 A（默认 · 零额外 API 费）**：严格按同插件 **`flow-scene-continuity`** 技能通过 `browser` 子智能体操作 `https://flow.google.com/`，按选定清晰度（`1080p` / `4k`）逐镜下载归档至 `<project_dir>/work/generated_videos/scene_01.mp4`...
- **路径 B（已配 API Key）**：参考 `references/google-video-engines.md`，并发执行 `prepare_subjects.py` 与 `generate_videos.py --provider auto --concurrency 4`。

## Phase 4: 非线性合片 + 三重质检（双图 + Gemini 连看带听审片）
1. 本地合片（支持多段截取复用、`visual.speed`、逐镜转场、`bgm.replace_audio: true` 原音轨直贴）：
   ```bash
   "$PY" "<SKILL_DIR>/scripts/build_video.py" --script "<project_dir>/script.json" --resolution 1080p  # 或 4k
   ```
2. **静态双表视觉自检**：用 `read_file` 检查 `output/preview_frames/contact_sheet.jpg`（全片中点总览）与 `cuts_qc.jpg`（切点 `±3 帧` 精检）。
3. **Gemini 连看带听音画审片**（补齐静态图听不到语速/BGM 盖人声、看不清动态形变的盲区）：
   ```bash
   "$PY" "<SKILL_DIR>/scripts/review_video.py" --video "<project_dir>/output/final.mp4" --script "<project_dir>/script.json"
   ```
   - 有 `GEMINI_API_KEY` 自动直连 Gemini 多模态审片并输出 `review_report.md`；无 Key 自动压出 `<15MB` 带音频代理片 + `review_prompt.txt`，直接拖进 Ultra 免费的 `https://gemini.google.com/` 完成连看带听审片。
4. **审片修复铁律**：AI 审片给出的时间戳先抽帧核实，再按「能剪 `start`/`duration` 先剪 → 调音量/换转场 → 最后才重抽单镜并保留旧版备份」顺序精修。
