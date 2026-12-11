# Antigravity Voice-to-Video & Google Flow Plugin (v4.4)

[![Antigravity Plugin](https://img.shields.io/badge/Google%20Antigravity-Plugin-4285F4?logo=google&logoColor=white)](https://antigravity.google)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

面向 **Google Antigravity**（并兼容 Codex 本地技能）的全自动电影级视频制作插件：采用 **「极简主干 + 按需渐进披露 + 单一真相源」** 架构，打通从创意/完整文案策划、本地参考视频/MV 拆解、PPT/PDF 读稿、Google Flow Ultra 深度制片（`Nano Banana 3` 锚定定妆照/局部精修/透明底切图 + `Omni 1.2 Flash` 15 秒长镜头与 3D 灰模 V2V + `Inline Video Edit`）到自然人声旁白、广播级本地合片与 **无上限旗舰级独立审片闭环** 的完整链路。

---

## v4.4 新增：防穿模/防变形两档规则 + 2fps 法医审查

- **防穿模/防变形两档规则（`references/prompt-craft.md`）**：硬规则始终执行（首帧即最终形态、标准视角参考锁比例、同场地统一朝向、多主体锁数量）；默认规则可破例并附补救做法（前景刚体避开运动路径、大遮挡物不出画边、单镜单运镜、固定光源、单首帧镜头只取 0–4 秒）。
- **2fps 法医审查（`scripts/forensic_sheets.py` + `references/video-review-prompt.md`）**：Gate-2 单镜 20 格 2fps 图定安全窗与 `KEEP_SFX/MUTE_SFX`；Gate-3 成片每 24 秒一页 2fps 分页 + 全切点帧图 + 5fps 疑点特写，按 7 类穿帮逐格核对。

## v4.3 升级：Nano Banana 3 + Omni 1.2 Flash API + Gemini 4 Neon 审片

- **Flow 站内默认切至 `Nano Banana 3`**（支持局部精准改图/蒙版修图、原生透明底 RGBA PNG 抠图与图层拆解；账号尚未推送时自动回退 `Nano Banana 2.1`），`scripts/prepare_subjects.py` 默认模型升级为 `gemini-nano-banana-3`；
- **API 后端全面对齐最新 GA 模型**：`scripts/generate_videos.py` 路径 B 由已下线的 Veo 3.1 preview 切换至 **`gemini-omni-1.2-flash`**（Interactions API），`scripts/review_video.py` 审片主模型升级为 **`gemini-4-neon`**（回退 `gemini-4-carbon` / `gemini-4-hydrogen`，严禁降级 `flash-lite`），开源 3D 建模推荐升级为 **`Hunyuan3D-2.1`**。

## v4.2 新增：3D 灰模 V2V 工作流与 Colab 4K 60fps 升级

- **3D 灰模 V2V 流水线（`references/v2v-3d-pipeline.md`）**：明确区分「真人实拍 `.mp4`（触发 `p=speech_edit`）」与「无声 3D 灰模 `.mp4`（`-an`）」，补齐「Colab `Hunyuan3D-2.1` 生成 `.glb` → Blender 无头灰模预演 → Flow `Omni 1.2 Flash` V2V 渲染」的标准步骤；
- **流式 Colab 4K 60fps 升级脚本（`scripts/colab_4k60_upscale.py`）**：纯 PyTorch `Real-ESRGAN general-x4v3`（零 `basicsr` 依赖）+ 切点感知 `Practical-RIFE v4.25` 2 帧滑窗流式插帧超分，可选替代 Flow 付费 4K。

## v4.1 核心能力

- **开拍前强制对齐 + 点数闸门（硬规则）**：
  - **哪怕用户已提供完整文案 / PPT / 参考视频**，在写 `script.json` 或生成任何素材前，必须先合并发起 **1 次 `ask_question`** 对齐 4 项核心偏好：**画风方向（文案内容 ≠ 视觉风格，必给 2–3 个反差选项）、输出画质（默认推荐 `1080p` vs `4K`）、字幕开关、配音与音色方案**；
  - 扣减第 1 个 Flow 积分前，默认先展示分镜清单 + 预估/实时积分数 + 0 积分 `cast_sheet` 定妆照获用户确认（仅用户明确要求“全程自动”时可跳过点数确认，但画风偏好仍须对齐）。
- **免费自然人声 TTS + 整批连续合成（`generate_tts.py` v4.1）**：
  - 默认切换至免费自然人声 **`gemini-3.8-flash-lite-tts`**（`v1beta` Interactions API，Free Tier `$0`；可选 `gemini-2.5-flash-preview-tts`，`edge-tts` 仅作离线兜底）；
  - **整批连续合成 + 静音谷自动切分**（默认 `--batch-size 6`）：把多镜旁白用段落停顿一次合成后自动按停顿切分为 `scene_XX.wav`，彻底锁死全片唯一音色语感并省下 80% 免费 RPD 配额；支持 `--audition` 10 秒先试听、`--only-scenes` 单镜重配、以及中文意群自然断行（支持 `subtitle_lines` 手动断行）；合片前必须用 `read_file` 亲自试听原始音频核查发音与音色一致。
- **不设轮次上限 & 严禁降级 `flash-lite` 审片闸门**：
  - **前期分镜独立审稿（`research`）** 与 **后期成片独立审片（`research`）** 均**取消 2 轮上限**，必须严格持续修改并复审直至独立 QA 给出 **0 P0、0 P1 的无条件 `VERDICT: PASS`**；
  - 独立审片子代理强制 `Model: "inherit"`，并从 `review_video.py` 彻底移除 `flash-lite` 降级回退；长片自动导出 `<=6MB` 540p/128k 分段审片视频（`--chunk-seconds 65`），直接供旗舰主控与独立 QA `read_file` 连看带听，重点查杀穿戴物左右手穿帮、多物体重复、中文错读、AI 乱码及音画不同步。
- **广播级等长母带合成 + 零成本镜像修复（`build_video.py` v4.1）**：
  - 彻底修复 `loudnorm + amix` 单遍叠加导致的片尾截断与 `-6 dB` 响度塌陷，改用 `ebur128` 实测静态增益 + `normalize=0` + 平滑 BGM 淡入淡出 + `alimiter` + 精确 `apad/atrim`，锁定 `abs(video_dur - audio_dur) < 5ms`、响度 `-16 ~ -18.5 LUFS`、`True Peak <= -1.0 dBFS`；
  - 新增 `visual.hflip: true`（零积分镜像修复左右手穿帮，同场景成组镜像保轴线）与 `visual.native_audio_volume`（精准控制原声底噪），同步升级清晰无遮挡默认 ASS 字幕样式。
- **Google Flow 实战防呆（`flow-scene-continuity` v4.1）**：
  - 优先在 Flow 内用 `Nano Banana 3` 出 `cast_sheet` 并严格校验穿戴物左右手；严格单步节奏每批 3–4 镜防人机验证；单元素瑕疵优先用 `Inline Video Edit` 或局部干净背景帧合成修复，再考虑整镜重抽。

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

## 插件结构（v4.3 极简目录）

```text
.
├── plugin.json                            # 标准 Antigravity Plugin 清单 (v4.4.0)
├── rules/
│   └── AGENTS.md                          # 极简全局铁律（强制 4 轴对齐 / 点数确认 / 免费自然配音 / 无上限旗舰审片 / 安全边界）
├── skills/
│   ├── voice-to-video/                    # 极简 4 阶段主干流水线（按需加载 references/）
│   │   ├── SKILL.md
│   │   ├── examples/sample-script.json
│   │   ├── references/
│   │   │   ├── director-playbooks.md      # 4 轴定调卡、4 类题材语法、MV 先定曲与零成本/局部修补阶梯
│   │   │   ├── v2v-3d-pipeline.md         # 3D 灰模 V2V（Hunyuan3D-2.1 + Blender + Flow V2V）与 Colab 4K60 操作指南
│   │   │   ├── prompt-craft.md            # 6 要素提示词、防色彩漂移尾句、16 大穿帮避坑、防穿模/防变形两档规则
│   │   │   ├── video-review-prompt.md     # 2fps 法医审查（Gate-2/Gate-3 + 7 类穿帮）& 12 维旗舰级连看带听审片（无上限、禁降级）
│   │   │   ├── script-template.md         # script.json 完整字段规范（含 production_route / Gemini TTS / subtitle_lines / hflip）
│   │   │   └── google-video-engines.md    # Gemini API / Vertex AI / Seedance 并发后端
│   │   └── scripts/                       # generate_tts.py / build_video.py / forensic_sheets.py / review_video.py / prep_v2v_segments.py / colab_4k60_upscale.py / ...
│   ├── flow-scene-continuity/             # Google Flow 唯一真相源（点数确认 / 0 积分定妆照 / Omni 1.2 / 3D 灰模 V2V 边界 / Inline Edit）
│   │   └── SKILL.md
│   └── flow-sync/                         # 手动触发 /flow-sync：零积分只读巡检 Flow 界面改版
│       ├── SKILL.md
│       └── references/audit-checklist.md
├── .env.example
└── LICENSE
```

## License

[MIT](./LICENSE)
