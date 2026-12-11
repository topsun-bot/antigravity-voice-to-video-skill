#!/usr/bin/env python3
"""Flagship-only Gemini audio-visual reviewer & <=6MB segmented proxy generator (v4.1).

Supports two zero-downgrade QA workflows (NEVER downgrades to flash-lite):
1. Flagship read_file + Independent QA mode (always generated for videos >90s via --chunk-seconds 65):
   exports crisp <=6MB 540p/128k AAC review segments (`review_part*.mp4`) plus a <15MB whole proxy
   and writes the strict 12-dimension review prompt to `<out-dir>/review_prompt_<mode>.txt`, ready
   for direct `read_file` watching & listening by the flagship model and independent `research` QA
   subagent (`Model="inherit"`, zero round cap until unconditional `VERDICT: PASS`).
2. Flagship API mode (automatic when GEMINI_API_KEY/GOOGLE_API_KEY and `google-genai` are available):
   uploads via Files API and runs flagship multimodal review (`gemini-4-neon` / `gemini-4-carbon` /
   `gemini-4-hydrogen` only — never flash-lite), writing `<out-dir>/review_report_<mode>.md`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parent.parent
PROMPT_DOC = SKILL_DIR / "references" / "video-review-prompt.md"
DEFAULT_MODEL = "gemini-4-neon"


def load_dotenv(start_dir: Path | None = None) -> None:
    """Load simple KEY=VALUE pairs from nearest .env without logging secret values."""
    candidates: list[Path] = [Path.cwd() / ".env"]
    if start_dir is not None:
        candidates.append(start_dir / ".env")
    cur = Path(__file__).resolve().parent
    for _ in range(5):
        candidates.append(cur / ".env")
        if cur.parent == cur:
            break
        cur = cur.parent

    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.exists():
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ and val:
                    os.environ[key] = val
            break


def probe_video(video_path: Path) -> dict:
    """Inspect duration, resolution, fps, size, and audio presence via ffprobe."""
    info: dict = {
        "path": str(video_path),
        "size_mb": round(video_path.stat().st_size / (1024 * 1024), 2),
        "duration": 0.0,
        "width": 0,
        "height": 0,
        "has_audio": False,
    }
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return info
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        out = subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)
        data = json.loads(out)
        dur = data.get("format", {}).get("duration")
        if dur is not None:
            info["duration"] = round(float(dur), 2)
        for stream in data.get("streams", []):
            ctype = stream.get("codec_type")
            if ctype == "video" and not info["width"]:
                info["width"] = int(stream.get("width") or 0)
                info["height"] = int(stream.get("height") or 0)
            elif ctype == "audio":
                info["has_audio"] = True
    except Exception:
        pass
    return info


def extract_prompt(mode: str) -> str:
    """Read exact prompt block from references/video-review-prompt.md."""
    if not PROMPT_DOC.exists():
        raise FileNotFoundError(f"Missing prompt reference: {PROMPT_DOC}")
    text = PROMPT_DOC.read_text(encoding="utf-8")
    tag = "PROMPT_QC" if mode == "qc" else "PROMPT_RAW"
    pattern = rf"<!--\s*{tag}_START\s*-->(.*?)<!--\s*{tag}_END\s*-->"
    match = re.search(pattern, text, flags=re.S)
    if not match:
        raise ValueError(f"Prompt markers {tag}_START/END not found in {PROMPT_DOC}")
    return match.group(1).strip()


def format_script_context(script_path: Path | None) -> str:
    """Append compact scene timing context from script.json when provided."""
    if not script_path or not script_path.exists():
        return ""
    try:
        data = json.loads(script_path.read_text(encoding="utf-8"))
    except Exception:
        return ""
    scenes = data.get("scenes") or []
    if not scenes:
        return ""
    lines = ["\n---\n### 附：原分镜脚本时间轴参考（供对照，最终以视频实际音画为准）"]
    title = data.get("title") or data.get("project_name") or ""
    if title:
        lines.append(f"- 片名：{title}")
    cursor = 0.0
    for sc in scenes:
        sid = str(sc.get("id", "?"))
        label = str(sc.get("label", "")).strip()
        dur = float(sc.get("duration") or 0.0)
        start_s = cursor
        end_s = cursor + dur
        cursor = end_s
        narr = str(sc.get("narration") or "").strip()
        extra = f"｜台词/旁白：{narr[:48]}" if narr else ""
        lines.append(f"- Scene {sid} ({start_s:.1f}s–{end_s:.1f}s, {dur:.1f}s)：{label}{extra}")
    return "\n".join(lines) + "\n"


def build_proxy(video_path: Path, proxy_path: Path, max_mb: float, duration: float) -> Path:
    """Encode a clean <=max_mb 720p/15fps proxy with preserved audio for fast multimodal review."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found in PATH; cannot generate review proxy.")

    proxy_path.parent.mkdir(parents=True, exist_ok=True)
    # Try progressive quality presets until file fits comfortably under max_mb
    attempts = [
        (720, 15, 28, "96k"),
        (540, 12, 31, "80k"),
        (480, 10, 34, "64k"),
    ]
    # For very long videos (>150s), start directly at 540p/12fps to hit <15MB on first pass
    if duration > 150:
        attempts = attempts[1:]

    for max_h, fps, crf, ab in attempts:
        vf = f"scale='if(gt(ih,{max_h}),-2,trunc(iw/2)*2)':'if(gt(ih,{max_h}),{max_h},trunc(ih/2)*2)'"
        cmd = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-i",
            str(video_path),
            "-vf",
            vf,
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            ab,
            "-movflags",
            "+faststart",
            str(proxy_path),
        ]
        subprocess.run(cmd, check=True)
        size_mb = proxy_path.stat().st_size / (1024 * 1024)
        if size_mb <= max_mb:
            return proxy_path
    return proxy_path


def build_review_chunks(video_path: Path, out_dir: Path, chunk_seconds: float, duration: float) -> list[dict]:
    """Split long videos (>90s) into <6MB 540p/128k AAC review segments for direct flagship read_file auditing."""
    if chunk_seconds <= 0 or duration <= max(90.0, chunk_seconds * 1.15):
        return []
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return []

    chunks: list[dict] = []
    start = 0.0
    idx = 1
    while start < duration - 0.5:
        end = min(duration, start + chunk_seconds)
        seg_dur = max(0.5, end - start)
        chunk_path = out_dir / f"review_part{idx}_{int(start):03d}s-{int(round(end)):03d}s.mp4"
        cmd = [
            ffmpeg,
            "-y",
            "-v",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{seg_dur:.3f}",
            "-i",
            str(video_path),
            "-vf",
            "scale='if(gt(ih,540),-2,trunc(iw/2)*2)':'if(gt(ih,540),540,trunc(ih/2)*2)'",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "26",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(chunk_path),
        ]
        subprocess.run(cmd, check=True)
        chunks.append(
            {
                "part": idx,
                "start": round(start, 2),
                "end": round(end, 2),
                "path": str(chunk_path),
                "size_mb": round(chunk_path.stat().st_size / (1024 * 1024), 2),
            }
        )
        start = end
        idx += 1
    return chunks


def run_gemini_api_review(video_path: Path, prompt: str, model: str) -> str:
    """Upload video via google-genai Files API and run flagship multimodal audio-visual review."""
    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(http_options=types.HttpOptions(timeout=45_000))
    uploaded = client.files.upload(file=str(video_path))
    try:
        state_name = getattr(getattr(uploaded, "state", None), "name", "")
        deadline = time.time() + 240
        while state_name and state_name != "ACTIVE":
            if state_name == "FAILED":
                raise RuntimeError(f"Gemini file processing failed for {video_path.name}")
            if time.time() > deadline:
                raise TimeoutError("Timed out waiting for Gemini Files API video processing.")
            time.sleep(3)
            uploaded = client.files.get(name=uploaded.name)
            state_name = getattr(getattr(uploaded, "state", None), "name", "")

        # Strictly flagship models only — never silently downgrade QA to lightweight/flash-lite models
        fallback_models = [model] + [
            m for m in ("gemini-4-neon", "gemini-4-carbon", "gemini-4-hydrogen") if m != model
        ]
        last_err: Exception | None = None
        for idx, cand_model in enumerate(fallback_models):
            try:
                if hasattr(client, "interactions"):
                    interaction = client.interactions.create(
                        model=cand_model,
                        input=[
                            {
                                "type": "video",
                                "uri": uploaded.uri,
                                "mime_type": getattr(uploaded, "mime_type", None) or "video/mp4",
                            },
                            {"type": "text", "text": prompt},
                        ],
                        timeout=45.0,
                    )
                    text = getattr(interaction, "output_text", None)
                    if text:
                        return text.strip()
                    return str(interaction)

                response = client.models.generate_content(
                    model=cand_model,
                    contents=[uploaded, prompt],
                )
                return (getattr(response, "text", None) or str(response)).strip()
            except Exception as exc:
                last_err = exc
                msg = (type(exc).__name__ + " " + str(exc)).lower()
                transient = any(k in msg for k in ("503", "unavailable", "high demand", "timeout", "timed out"))
                if transient and idx < len(fallback_models) - 1:
                    time.sleep(2)
                    continue
                raise
        assert last_err is not None
        raise last_err
    finally:
        try:
            client.files.delete(name=uploaded.name)
        except Exception:
            pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gemini audio-visual multimodal video reviewer & <15MB proxy generator."
    )
    parser.add_argument("--video", required=True, help="Path to input MP4 video to review.")
    parser.add_argument(
        "--script",
        default="",
        help="Optional path to project script.json to append scene timing reference.",
    )
    parser.add_argument(
        "--mode",
        choices=["qc", "raw"],
        default="qc",
        help="Review mode: 'qc' (strict 10/12-dimension finished video audit) or 'raw' (2s footage screening).",
    )
    parser.add_argument(
        "--out-dir",
        default="",
        help="Output directory for review proxy, prompt, and report (default: <video_dir>/review).",
    )
    parser.add_argument(
        "--proxy-out",
        default="",
        help="Optional explicit path for the compressed review proxy MP4.",
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=15.0,
        help="Maximum review video size in MB before auto-compressing proxy (default: 15.0).",
    )
    parser.add_argument(
        "--force-proxy",
        action="store_true",
        help="Always generate a 720p/15fps proxy even if input is already <= --max-mb.",
    )
    parser.add_argument(
        "--chunk-seconds",
        type=float,
        default=65.0,
        help="Auto-split videos >90s into <=6MB 540p review chunks of N seconds for flagship read_file QA (default: 65, 0 to disable).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Flagship Gemini model for API mode (default: {DEFAULT_MODEL}; never downgrade to lite).",
    )
    parser.add_argument(
        "--no-api",
        action="store_true",
        help="Skip Gemini API even if GEMINI_API_KEY is set; only build proxy & prompt for Web.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON summary to stdout.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    video_path = Path(args.video).expanduser().resolve()
    if not video_path.exists():
        print(f"ERROR: Video file not found: {video_path}", file=sys.stderr)
        return 1

    script_path = Path(args.script).expanduser().resolve() if args.script else None
    load_dotenv(script_path.parent if script_path else video_path.parent)

    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else video_path.parent / "review"
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    meta = probe_video(video_path)
    need_proxy = args.force_proxy or meta["size_mb"] > args.max_mb
    if need_proxy:
        proxy_path = (
            Path(args.proxy_out).expanduser().resolve()
            if args.proxy_out
            else out_dir / f"{video_path.stem}_review_proxy.mp4"
        )
        review_video = build_proxy(video_path, proxy_path, args.max_mb, meta["duration"])
    else:
        review_video = video_path

    review_size_mb = round(review_video.stat().st_size / (1024 * 1024), 2)
    review_chunks = build_review_chunks(video_path, out_dir, args.chunk_seconds, meta["duration"])
    prompt = extract_prompt(args.mode) + format_script_context(script_path)
    prompt_file = out_dir / f"review_prompt_{args.mode}.txt"
    prompt_file.write_text(prompt, encoding="utf-8")

    has_key = bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))
    report_file = out_dir / f"review_report_{args.mode}.md"
    result: dict = {
        "mode": args.mode,
        "source_video": str(video_path),
        "source_meta": meta,
        "review_video": str(review_video),
        "review_size_mb": review_size_mb,
        "review_chunks": review_chunks,
        "proxy_generated": need_proxy,
        "prompt_file": str(prompt_file),
        "backend": "flagship_read_file_or_web",
        "report_file": "",
        "next_step": "请用当前旗舰模型主控 + 独立只读 research 子代理（Model='inherit'，严禁降级轻量模型，不设轮次上限直至 0 P0 / 0 P1 VERDICT: PASS）直接 read_file 观看 review_video / review_chunks，或拖入 https://gemini.google.com/ 连看带听审片；裁剪前务必先用 ffmpeg 抽帧核实时间戳。",
    }

    if has_key and not args.no_api:
        try:
            import importlib.util

            try:
                has_sdk = importlib.util.find_spec("google.genai") is not None
            except ModuleNotFoundError:
                has_sdk = False

            if not has_sdk:
                result["api_note"] = (
                    "检测到 GEMINI_API_KEY，但当前 Python 环境未安装 google-genai。"
                    "可运行 `pip install -U google-genai` 启用自动 API 审片，或直接使用已生成的代理片拖入 gemini.google.com。"
                )
            else:
                report = run_gemini_api_review(review_video, prompt, args.model)
                report_file.write_text(report + "\n", encoding="utf-8")
                result["backend"] = f"gemini_api:{args.model}"
                result["report_file"] = str(report_file)
                result["next_step"] = (
                    "请先阅读 review_report，并对其中标记的时间戳用 ffmpeg 抽帧复核后再修改 script.json。"
                )
        except Exception as exc:
            result["api_error"] = str(exc)
            result["next_step"] = (
                "Gemini API 调用失败，已自动保留轻量代理片与 Prompt；可直接上传至 https://gemini.google.com/ 完成审片。"
            )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[review_video] 模式: {result['mode']} | 通道: {result['backend']}")
        print(
            f"[review_video] 源片: {video_path.name} ({meta['size_mb']} MB, "
            f"{meta['duration']}s, {meta['width']}x{meta['height']}, "
            f"audio={'yes' if meta['has_audio'] else 'no'})"
        )
        print(f"[review_video] 审片视频: {review_video} ({review_size_mb} MB)")
        if review_chunks:
            print(f"[review_video] 分段审片包 ({len(review_chunks)} 段，供旗舰模型与独立 QA 子代理直接 read_file 连看带听):")
            for ch in review_chunks:
                print(f"  - Part {ch['part']} ({ch['start']:.0f}s–{ch['end']:.0f}s, {ch['size_mb']} MB): {ch['path']}")
        print(f"[review_video] 审片 Prompt: {prompt_file}")
        if result.get("report_file"):
            print(f"[review_video] 审片报告已保存: {report_file}")
            print("\n" + report_file.read_text(encoding="utf-8"))
        else:
            if result.get("api_note"):
                print(f"[review_video] 提示: {result['api_note']}")
            if result.get("api_error"):
                print(f"[review_video] API 回退原因: {result['api_error']}")
            print(f"[review_video] 下一步: {result['next_step']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
