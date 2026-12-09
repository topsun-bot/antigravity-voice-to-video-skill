# 分镜脚本模板与 `script.json` v2.1 电影级规范

每个项目目录 `projects/<slug>/` 同时维护：
- `script.md`：给用户快速审阅与开拍前确认的分镜表。
- `script.json`：驱动 `prepare_subjects.py`、`generate_tts.py`、`generate_videos.py`、`build_video.py` 的唯一数据源（Single Source of Truth）。

---

## `script.json` v2.1 完整结构

```json
{
  "project_name": "cinema-2028-demo",
  "title": "未来呼啸而来 · 2028",
  "aspect_ratio": "16:9",
  "output_resolution": "1080p",
  "fps": 24,
  "theme": "dark",
  "production": {
    "mode": "cinematic_ai",
    "video_provider": "google_flow",
    "flow_model": "Omni 1.2 Flash",
    "resolution": "1080p",
    "generate_audio": true
  },
  "style_bible": "Photorealistic 35mm cinema film look, warm morning sunlight, soft architectural shadows, natural color grading, shallow depth of field, clean modern minimalist future aesthetic, 24fps filmic motion.",
  "subjects": [
    {
      "id": "cast_sheet",
      "name": "统一多造型人物参考卡（站内 Nano Banana 2.1 0 积分生成）",
      "role": "character_sheet",
      "description": "Three full-body studio looks on neutral light-grey background...",
      "reference_image": "work/cast_sheet.jpg"
    }
  ],
  "tts": {
    "enabled": false,
    "engine": "gemini-3.8-flash-lite-tts",
    "voice": "Charon",
    "style": "warm, grounded, engaging 35-year-old Chinese male baritone podcast storyteller speaking naturally in crisp standard Mandarin at a brisk conversational pace, zero robotic stiffness",
    "batch_size": 6,
    "fallback_edge_voice": "zh-CN-YunxiNeural",
    "rate": "+0%",
    "pitch": "+0Hz"
  },
  "bgm": {
    "path": "",
    "volume": 0.11,
    "replace_audio": false
  },
  "subtitles": {
    "enabled": false,
    "style": "ass",
    "font_name": "Noto Sans CJK SC",
    "font_size": 50,
    "margin_v": 50
  },
  "scenes": [
    {
      "id": "01",
      "label": "清晨启程",
      "chapter": "",
      "narration": "今天是2028年1月28号，周五。",
      "subtitle_lines": [
        "今天是2028年1月28号，周五"
      ],
      "duration": 6.0,
      "audio_path": "",
      "transition": "dissolve",
      "transition_duration": 0.30,
      "visual": {
        "type": "ai_video",
        "flow_duration_sec": 8,
        "subjects": ["cast_sheet"],
        "video_prompt": "Wide 24mm cinematic morning shot...",
        "camera": "24mm slow aerial glide",
        "generated_video": "work/generated_videos/scene_01.mp4",
        "start": 0.0,
        "hflip": false,
        "keep_audio": true,
        "native_audio_volume": 0.18
      }
    }
  ]
}
```

---

## 核心新增字段说明（v4.1）

| 字段 | 用途 | 最佳实践 |
| :--- | :--- | :--- |
| `tts.engine` | 配音引擎选择 | 有 `GEMINI_API_KEY` 时默认 `gemini-3.8-flash-lite-tts`（免费 `v1beta` Interactions API，可选 `Charon` 温暖男声 / `Aoede` 知性女声 / `Puck` 轻快男声）；支持 `gemini-2.5-flash-preview-tts`；无 Key 自动回退 `edge-tts`。 |
| `tts.batch_size` | 连续多镜合并配音批大小 | 默认 `6`（将长片按 3–4 幕连续合成再按静音谷切分），一次锁死全片统一音色且仅占 3–4 次免费日额度（远低于 10 RPD 上限）。 |
| `scenes[].subtitle_lines` | 手工自然意群字幕断行 | 可选字符串数组；配置后严格按数组逐行显示，彻底杜绝自动折行把“传感器”“最大限度”等词从中间拆断。 |
| `visual.hflip` | 水平镜像开关（0 积分修左右手） | 默认 `false`；无文字/无方向盘镜头若佩戴戒指或朝向反了，设为 `true` 零损修复（同房间连续多镜成组镜像保持轴线）。 |
| `visual.native_audio_volume` | 旁白模式下原生环境音效音量 | 默认 `0.18`（搭配 `amix normalize=0` 精准混音，保留真实脚步/瓷杯/微风声景又不压低旁白响度）。 |
| `visual.production_route` | 单镜生片路线（v4.2） | 可选 `flow_ingredients`（默认素材生片）/ `flow_v2v_3d`（3D 灰模 V2V，配套填写 `visual.greybox_video` 指向无声 24fps 灰模 `.mp4`）。 |

## 支持的 `visual.type` 类型

| 类型 | 用途 | 关键字段 |
| :--- | :--- | :--- |
| `ai_video` | **电影级动态镜头（主力）** | `subjects`、`flow_duration_sec`、`video_prompt`、`camera`、`generated_video`、`start`、`hflip`、`keep_audio`、`native_audio_volume` |
| `outro_card` | **极简深色电影片尾卡** | `title`、`subtitle`（自动淡入淡出） |
| `video` | 本地实拍/录屏素材 | `path`、`start`、`hflip`、`keep_audio` |
| `image` | 静态图片（支持 Ken Burns 运镜） | `path`、`zoom` |
| `card` | 科技感信息卡片（适合数据/干货） | `title`、`subtitle`、`bullets`、`accent` |

## 支持的字幕样式 (`subtitles.style`)

- `ass`（推荐长片）：`50px` 粗体纯白 + `2.8px` 深灰描边 + 轻柔投影，亮色阳光画面下也清晰易读且不遮挡主体。
- `cinema_pill`：圆角半透明深灰底 + 清晰白字，适合短片概念片与 PPT 汇报。
