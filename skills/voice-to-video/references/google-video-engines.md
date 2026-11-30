# 视频生成引擎接入与并发成本指南 (v4.0)

本插件优先使用 **Google 生态** 视频能力，支持以下通道按需切换：

---

## 通道 1：Google Flow + Google AI Ultra（默认 · 零额外 API 费用）

充分利用 Google AI Ultra 月度 **10,000 Flow 积分池**，零额外 API 费用。
- 全部实操规范（首选 `Omni 1.2 Flash` 15 秒长镜头、时长复位防呆、Characters / Extend / Save frame、`p=speech_edit` 边界、实时积分与 `1080p`/`4k` 下载）统一见同插件 **[flow-scene-continuity](../../flow-scene-continuity/SKILL.md)** 技能。

---

## 通道 2：Google Gemini API（Veo 3.1 + Gemini Image，无人值守并发）

适合需要 100% 后台并发自动化、不经过浏览器操作时使用：
1. 在 [Google AI Studio](https://aistudio.google.com/apikey) 获取 `GEMINI_API_KEY`，写入项目 `.env`：
   ```bash
   GEMINI_API_KEY=你的_API_KEY
   GOOGLE_VIDEO_BACKEND=auto
   MAX_CONCURRENCY=4
   VIDEO_ENABLE_AUDIO=false
   ```
2. **主体一致性**：`generate_videos.py` 自动将 `visual.subjects`（最多 3 个）写入 Veo 3.1 `referenceImages`（`referenceType: "asset"`）；竖屏 `9:16` 或未指定主体时自动回退为首帧图生视频。
3. **费用优化**：常规镜设 `"tier": "fast"`，核心大特写设 `"tier": "quality"`；纯解说片设 `VIDEO_ENABLE_AUDIO=false` 可降本 30%–50%。
4. **自动音画审片联动**：配置 `GEMINI_API_KEY` 后，`scripts/review_video.py` 也会自动直连 Gemini 多模态审片（无需手动拖入网页版）。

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

- **即梦 / 火山方舟 Seedance API**：`.env` 填入 `VOLCENGINE_API_KEY`，运行 `--provider volcengine_seedance`。
- **可灵 Kling AI / Runway**：可在插件市场安装官方插件，或在 `generate_videos.py` 扩展对应 REST 适配器。
