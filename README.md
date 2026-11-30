# Antigravity Voice-to-Video & Google Flow Plugin (v4.0)

[![Antigravity Plugin](https://img.shields.io/badge/Google%20Antigravity-Plugin-4285F4?logo=google&logoColor=white)](https://antigravity.google)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

面向 **Google Antigravity**（并兼容 Codex 本地技能）的极简全自动电影级视频制作插件：采用 **「极简主干 + 按需渐进披露 + 单一真相源」** 架构，打通从语音/文字策划、本地参考视频/MV 拆解、PPT/PDF 读稿、Google Flow Ultra 深度制片（`Omni 1.2 Flash` 15 秒长镜头）到 1080p/4K 本地非线性合片与 **视觉双表 + Gemini 连看带听多模态审片** 的完整闭环。

---

## v4.0 核心升级亮点

- **Gemini 连看带听多模态审片（v4.0 新增）**：
  - 新增 `scripts/review_video.py` 与 `references/video-review-prompt.md`，补齐静态接触表「听不到语速与 BGM 盖人声、看不清动态穿帮」的盲区；
  - 支持 **双模式自动切换**：配置 `GEMINI_API_KEY` + `google-genai` 时自动直连 Gemini 多模态审片并输出 `review_report.md`；无 Key 时自动压出 `<15MB` 带音频代理片 + 严格 10 维审片 Prompt，直接拖入 Google AI Ultra 免费的 `https://gemini.google.com/`（支持 `--mode qc` 成片质检与 `--mode raw` 原始素材 2 秒粗筛）；
  - 内置 **时间戳防幻觉护栏**：AI 审片秒数先抽帧核实再裁剪，严守「能剪头尾先剪 → 调音/转场 → 最后才重抽单镜」。
- **主干极简 + 按需加载 + 单一真相源（v4.0 架构重构）**：
  - `rules/AGENTS.md` 精简至 **19 行**、`skills/voice-to-video/SKILL.md` 精简至 **60 行**，彻底消除规则与技能间的重复拷贝；
  - 所有 Google Flow 实操细则统一收敛到 `skills/flow-scene-continuity/SKILL.md` 作为唯一真相源；
  - 删除 4 个废弃/冗余文件（`stage_flow_uploads.py`、`run_pipeline.py`、`INSTALL_README.md`、`editing-backends.md`）。
- **高杠杆提示词与导演升级**：
  - `references/prompt-craft.md` 新增 **防色彩漂移锚定尾句**，锁死强风格/夜景/暖光镜头全程不漂回平淡白光；
  - `references/director-playbooks.md` 在表演/MV 题材分支新增 **先定曲再卡点（Music-First）**，无论用户提供现成音乐还是用 Ultra 自带 Lyria 先出曲，均按真实乐句与副歌重拍分镜，不再死板按 15 秒一刀切。
- **成熟底座全保留（v3.2–v3.3 实测验证）**：
  - 默认纯净动态成片（字幕/AI 配音/章节角标默认关闭，按需开启）；
  - 提交前独立只读 `research` 子智能体审核 `script.json` + 合片后 `contact_sheet.jpg` & 切点 `±3 帧` `cuts_qc.jpg`；
  - 本地参考视频/MV 拆解（`prep_v2v_segments.py`）+ 原音轨无损直贴（`bgm.replace_audio: true`）+ `1080p`/`4k` 通用非线性剪辑（`build_video.py`）；
  - `/flow-sync` 零积分只读巡检 Flow 改版。

---

## 快速安装

### 方式 A：标准 Antigravity Plugin 一键安装（推荐）

```bash
agy plugin install https://github.com/topsun-bot/antigravity-voice-to-video-skill
```

### 方式 B：手动克隆到全局插件目录

```bash
git clone https://github.com/topsun-bot/antigravity-voice-to-video-skill.git \
  ~/.gemini/config/plugins/antigravity-voice-to-video-skill
```

### 初始化本地依赖（需系统已安装 `ffmpeg`）

```bash
bash ~/.gemini/config/plugins/antigravity-voice-to-video-skill/skills/voice-to-video/scripts/setup.sh
```

---

## 插件结构（v4.0 极简目录）

```text
.
├── plugin.json                            # 标准 Antigravity Plugin 清单 (v4.0.0)
├── rules/
│   └── AGENTS.md                          # 极简全局铁律（<=30 行：纯净默认 / 单一真相源 / 质量闸门 / 安全边界）
├── skills/
│   ├── voice-to-video/                    # 极简 4 阶段主干流水线（<=75 行，按需加载 references/）
│   │   ├── SKILL.md
│   │   ├── examples/sample-script.json
│   │   ├── references/
│   │   │   ├── director-playbooks.md      # 10 秒定调卡、4 类题材语法、MV 先定曲与反塑料味
│   │   │   ├── prompt-craft.md            # 6 要素提示词、防色彩漂移尾句、16 大 AI 穿帮避坑
│   │   │   ├── video-review-prompt.md     # Gemini 连看带听 10 维审片 & 2 秒素材粗筛 Prompt
│   │   │   ├── script-template.md         # script.json 完整字段规范
│   │   │   └── google-video-engines.md    # Gemini API / Vertex AI / Seedance 并发后端
│   │   └── scripts/                       # build_video.py / review_video.py / prep_v2v_segments.py / ...
│   ├── flow-scene-continuity/             # Google Flow 唯一真相源（登录快检 / Omni 1.2 / Characters / Extend / 红线）
│   │   └── SKILL.md
│   └── flow-sync/                         # 手动触发 /flow-sync：零积分只读巡检 Flow 界面改版
│       ├── SKILL.md
│       └── references/audit-checklist.md
├── .env.example
└── LICENSE
```

## License

[MIT](./LICENSE)
