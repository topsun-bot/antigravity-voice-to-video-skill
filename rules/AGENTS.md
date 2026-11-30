# Antigravity Voice-to-Video & Google Flow Operating Rules (v4.0)

本规则在启用 `antigravity-voice-to-video-skill` 插件（或进入工作区）时始终生效。

## 1. 纯净成片默认原则
- **默认输出纯净动态电影画面**：中文字幕（`subtitles.enabled`）、AI 中文配音（`tts.enabled`）、章节角标（`chapter`）与文字片尾卡默认关闭，保留 AI 原生声景（`keep_audio: true`）或原音轨无损直贴（`bgm.replace_audio: true`）；仅在用户明确需要解说/字幕（如 PPT 演讲汇报）时开启。
- **开拍前「10 秒定调卡」+ 画质二选一**：宽泛主题（无具体脚本/参考视频/PPT）必须用一次 `ask_question` 同时确认「3 个反差视觉方向」与导出清晰度（`1080p` 推荐默认 / `4k` 超分 +50 积分/镜）；已提供脚本、参考视频或 PPT 时跳过方向题，仅在未指定画质时确认 `1080p` / `4k`。

## 2. 单一真相源与按需加载
- **渐进式披露**：导演语法、提示词配方、防穿帮清单、API 引擎与审片标准统一按需读取 `skills/voice-to-video/references/`，不要在主干文档重复复制细则。
- **Google Flow 唯一真相源**：全部 Flow 实操细则（首选模型、时长复位防呆、Characters / Extend / Save frame、背景覆盖法、`p=speech_edit` 边界、实时积分与下载归档）统一以 `skills/flow-scene-continuity/SKILL.md` 为准。

## 3. 质量闸门与自治模式
- **防抽卡与三重验收**：多镜头项目（`>=4` 镜）生视频前优先拉起独立只读 `research` 子智能体审核 `script.json`；合片后必查 `contact_sheet.jpg`、`cuts_qc.jpg`（切点 `±3 帧`），并运行 `review_video.py` 做 **Gemini 连看带听音画审片**。修瑕严格遵守「先核对真实帧 → 能剪头尾先剪 → 调音/转场 → 最后才重抽单镜并保留旧版」。
- **Checkpoint（默认）vs. Full-Auto**：默认在 Flow 读取页面实时扣分后暂停请用户确认再提交生成或 `4K` 超分；仅当用户明确要求“全自动 / full-auto / 一气呵成”时开启 `auto` 模式连续跑完。

## 4. 不可逾越的安全边界（两种模式均生效）
- 严禁通过 `page.evaluate` 读取 `document.cookie`、`localStorage` 或 `sessionStorage`。
- 遇 **Google 登录认证页**（`accounts.google.com`）、**人机验证码（CAPTCHA）** 或 **积分耗尽/付费页（`PAYMENT_REQUIRED`）**，必须立即暂停交由用户在浏览器面板亲自完成，严禁绕过。
