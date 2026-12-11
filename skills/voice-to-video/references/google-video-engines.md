# 视频生成引擎接入与并发成本指南 (v4.3)

本插件默认使用 **Google Flow Ultra（零额外 API 费用）**，同时保留以下 API 通道供无人值守批量并发按需切换：

---

## 通道 1：Google Flow + Google AI Ultra（默认 · 零额外 API 费用）

充分利用 Google AI Ultra 月度 **10,000 Flow 积分池**，零额外 API 费用。
- 全部实操规范（点数确认门禁、站内 `Nano Banana 3` 角色卡与局部改图/透明底切图、首选 `Omni 1.2 Flash` 3–15 秒长镜头与 3D 灰模 V2V、时长复位防呆、3–4 镜防风控分批、`Inline Video Edit`、`p=speech_edit` 边界与 `1080p`/`4k` 归档）统一见同插件 **[flow-scene-continuity](../../flow-scene-continuity/SKILL.md)** 技能。

---

## 通道 2：Google Gemini API（Omni 1.2 Flash + Nano Banana 3，可选无人值守并发）

适合需要 100% 后台并发自动化、不经过浏览器操作时使用：
1. 在 [Google AI Studio](https://aistudio.google.com/apikey) 获取 `GEMINI_API_KEY`，写入项目 `.env`：
   ```bash
   GEMINI_API_KEY=你的_API_KEY
   GOOGLE_VIDEO_BACKEND=auto
   GEMINI_VIDEO_MODEL=gemini-omni-1.2-flash
   MAX_CONCURRENCY=4
   ```
2. **一 Key 三用**：填入 `GEMINI_API_KEY` 后，不仅可用于路径 B 的 `gemini-omni-1.2-flash`（Interactions API）/ `gemini-nano-banana-3` 并发 API，还会自动解锁：
   - **免费自然人声中文旁白**（`generate_tts.py` 默认使用 `gemini-3.8-flash-lite-tts` Free Tier `$0`）；
   - **旗舰模型自动音画审片**（`review_video.py` 默认 `gemini-4-neon`，严禁降级 `flash-lite`，并同时导出 `<=6MB` 分段代理片供直读复核）。
3. **主体一致性与成本控制**：`generate_videos.py` 自动上传 `visual.subjects`（最多 6 张参考图，及可选 `first_frame` / `last_frame` / `greybox_video`）至 Gemini Files API 并调用 `gemini-omni-1.2-flash`（3–15 秒，360p/720p/1080p/4k）。

---

## 通道 3：Google Cloud Vertex AI（企业对公结算）

```bash
gcloud auth login
export GOOGLE_CLOUD_PROJECT=your-gcp-project-id
export GOOGLE_CLOUD_LOCATION=us-central1
```
`generate_videos.py` 会自动检测 `gcloud` 鉴权并切换至 Vertex AI Veo 3.1 端点。

---

## 备用非 Google 引擎（按需扩展）

- **即梦 / 火山方舟 Seedance API**：`.env` 填入 `VOLCENGINE_API_KEY` 与 `VOLCENGINE_SEEDANCE_MODEL`（如 `doubao-seedance-2-5-pro`），运行 `generate_videos.py --provider volcengine_seedance`。
