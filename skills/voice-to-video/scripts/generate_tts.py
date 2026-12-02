#!/usr/bin/env python3
"""Generate natural per-scene narration audio and synced SRT subtitles from script.json.

v4.1 Engine Priority:
  1. Free Gemini TTS (default when GEMINI_API_KEY / GOOGLE_API_KEY is available):
     - `gemini-3.8-flash-lite-tts` via v1beta Interactions API (default; brisk, natural human storytelling, $0 Free Tier)
     - `gemini-2.5-flash-preview-tts` via v1beta generateContent API
     Synthesizes consecutive scenes in continuous multi-paragraph batches (`--batch-size`, default 6)
     to lock 100% consistent narrator timbre across the film and stay well inside Free-Tier 10 RPD quota,
     then slices cleanly at silence valleys with gentle breath padding and uniform studio podcast EQ.
  2. `edge-tts` fallback when no Gemini API key is configured (or `--engine edge`).
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
from pathlib import Path

DEFAULT_GEMINI_MODEL = "gemini-3.8-flash-lite-tts"
DEFAULT_GEMINI_VOICE = "Charon"
DEFAULT_GEMINI_STYLE = (
    "warm, grounded, engaging 35-year-old Chinese male baritone podcast storyteller speaking naturally "
    "in crisp standard Mandarin at a brisk, lively conversational pace (around 5.2 Chinese characters per second) "
    "with warm human breath, consistent intimate mic proximity, accurate pronunciation of every character, "
    "zero robotic stiffness, and a clean 0.8-second pause between paragraphs"
)


def load_dotenv(start_dir: Path | None = None) -> None:
    """Load simple KEY=VALUE pairs from nearest .env without printing secrets."""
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


def probe_duration(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return round(float(out), 3)


def format_srt_ts(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(ms_total, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def split_caption_lines(text: str, max_chars: int = 22) -> list[str]:
    """Split Chinese/English narration cleanly at punctuation or soft semantic connectors."""
    text = text.strip()
    if not text:
        return []
    punct = set("。！？!?；;，,：:")
    clauses: list[str] = []
    buf = ""
    for ch in text:
        buf += ch
        if ch in punct:
            clauses.append(buf.strip())
            buf = ""
    if buf.strip():
        clauses.append(buf.strip())

    # Soft split helper preferring natural Chinese phrase boundaries over blind midpoint cuts
    soft_breaks = ("的时候", "的过程", "的时候", "但是", "所以", "而且", "因为", "由于", "因此", "不过", "可以", "已经", "正在", "的", "了", "和", "与", "在", "把", "被")

    def break_long(clause: str) -> list[str]:
        if len(clause) <= max_chars:
            return [clause]
        target = len(clause) // 2
        best_pos = -1
        best_dist = 999
        for tok in soft_breaks:
            start_idx = 0
            while True:
                pos = clause.find(tok, start_idx)
                if pos < 0:
                    break
                cut = pos + len(tok) if tok in ("的时候", "的过程", "的", "了") else pos
                if 4 <= cut <= len(clause) - 4:
                    dist = abs(cut - target)
                    if dist < best_dist:
                        best_dist = dist
                        best_pos = cut
                start_idx = pos + 1
        if best_pos < 0:
            best_pos = target
        left = clause[:best_pos].strip()
        right = clause[best_pos:].strip()
        out_parts: list[str] = []
        if left:
            out_parts.extend(break_long(left) if len(left) > max_chars else [left])
        if right:
            out_parts.extend(break_long(right) if len(right) > max_chars else [right])
        return out_parts

    chunks: list[str] = []
    for clause in clauses:
        for piece in break_long(clause):
            if chunks and len(chunks[-1]) + len(piece) <= max_chars and not chunks[-1][-1] in "。！？!?":
                chunks[-1] += piece
            else:
                chunks.append(piece)

    cleaned: list[str] = []
    for c in chunks:
        c2 = c.strip()
        if c2.endswith(("，", "。", "、", "；", ",")):
            c2 = c2[:-1]
        if c2:
            cleaned.append(c2)
    return cleaned


def generate_silent_audio(output_path: Path, duration: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            f"{duration:.3f}",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(output_path),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _find_audio_blob(obj: object) -> dict | None:
    if isinstance(obj, dict):
        if "data" in obj and isinstance(obj["data"], str) and len(obj["data"]) > 1000:
            return obj
        for v in obj.values():
            r = _find_audio_blob(v)
            if r:
                return r
    elif isinstance(obj, list):
        for x in obj:
            r = _find_audio_blob(x)
            if r:
                return r
    return None


def _http_post_json(url: str, api_key: str, payload: dict, timeout: int = 120) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} from {url}: {err_body[:400]}") from exc


def synth_gemini_tts_wav(
    text: str,
    out_wav: Path,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    voice: str = DEFAULT_GEMINI_VOICE,
    style: str = DEFAULT_GEMINI_STYLE,
) -> Path:
    """Synthesize natural speech via Gemini v1beta TTS (Interactions API for 3.8*, generateContent for 2.5*)."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    if model.startswith("gemini-3.8"):
        url = "https://generativelanguage.googleapis.com/v1beta/interactions"
        payload = {
            "model": model,
            "input": [
                {
                    "type": "user_input",
                    "content": [
                        {
                            "type": "text",
                            "text": text,
                            "annotations": [{"type": "speech_metadata", "style": style}],
                        }
                    ],
                }
            ],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice}]},
        }
        data = _http_post_json(url, api_key, payload)
        if "error" in data:
            raise RuntimeError(f"Gemini TTS error: {data['error']}")
        blob = _find_audio_blob(data)
        if not blob:
            raise RuntimeError("No audio payload found in Gemini Interactions TTS response.")
        raw = base64.b64decode(blob["data"])
    else:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        prompt = f"Read the following transcript aloud verbatim ({style}):\n\n{text}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
            },
        }
        data = _http_post_json(url, api_key, payload)
        if "error" in data:
            raise RuntimeError(f"Gemini TTS error: {data['error']}")
        part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        raw = base64.b64decode(part["data"])

    if raw[:4] == b"RIFF":
        out_wav.write_bytes(raw)
    else:
        with wave.open(str(out_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(raw)
    return out_wav


def detect_paragraph_splits(wav_path: Path, texts: list[str]) -> list[tuple[float, float]]:
    """Find N-1 cleanest paragraph silence midpoints aligned with character-length proportions."""
    dur = probe_duration(wav_path)
    n = len(texts)
    if n <= 1:
        return [(0.0, dur)]

    proc = subprocess.run(
        ["ffmpeg", "-i", str(wav_path), "-af", "silencedetect=noise=-36dB:d=0.22", "-f", "null", "-"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", proc.stderr)]
    if len(ends) < len(starts):
        ends.append(dur)
    gaps = [((s + e) / 2.0, e - s) for s, e in zip(starts, ends) if 0.25 < s and e < dur - 0.15]

    total_chars = sum(max(1, len(t)) for t in texts)
    expected: list[float] = []
    acc = 0
    for t in texts[:-1]:
        acc += max(1, len(t))
        expected.append(dur * (acc / total_chars))

    cuts: list[float] = []
    prev_cut = 0.0
    for exp_t in expected:
        # Score silence gaps near expected character ratio, preferring longer paragraph pauses
        best_mid = exp_t
        best_score = -1e9
        for mid, glen in gaps:
            if mid <= prev_cut + 1.0 or mid >= dur - 0.8:
                continue
            dist = abs(mid - exp_t)
            if dist <= max(3.5, dur * 0.14):
                score = glen * 3.0 - dist * 0.45
                if score > best_score:
                    best_score = score
                    best_mid = mid
        cuts.append(round(best_mid, 3))
        prev_cut = best_mid

    bounds: list[tuple[float, float]] = []
    cur = 0.0
    for c in cuts:
        bounds.append((cur, c))
        cur = c
    bounds.append((cur, dur))
    return bounds


def polish_scene_wav(
    src_wav: Path,
    out_wav: Path,
    start_s: float,
    end_s: float,
    head_pad: float = 0.18,
    tail_pad: float = 0.35,
) -> float:
    """Slice cleanly with gentle -40dB trim (preserving opening syllables), studio podcast EQ, and breath pads."""
    h_ms = int(round(max(0.0, head_pad) * 1000))
    af = (
        f"atrim=start={start_s:.3f}:end={end_s:.3f},asetpts=PTS-STARTPTS,"
        "silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,"
        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:detection=peak,areverse,"
        "highpass=f=70,lowshelf=f=200:g=1.2,highshelf=f=7500:g=-1.0,"
        "dynaudnorm=f=220:g=15:p=0.82:m=5,"
        f"adelay={h_ms}|{h_ms},apad=pad_dur={tail_pad:.2f}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(src_wav), "-af", af, "-ar", "44100", "-ac", "2", str(out_wav)],
        check=True,
    )
    return probe_duration(out_wav)


async def synth_edge_tts(text: str, output_path: Path, voice: str, rate: str, pitch: str) -> None:
    import edge_tts  # type: ignore

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(str(output_path))


def estimate_duration(text: str, fallback: float) -> float:
    if fallback and fallback > 0:
        return float(fallback)
    chars = len(text.strip())
    return round(max(2.5, chars / 5.0 + 0.5), 2)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate natural per-scene narration audio and synced SRT.")
    parser.add_argument("--script", required=True, help="Path to project script.json")
    parser.add_argument(
        "--engine",
        choices=["auto", "gemini", "gemini-3.8-lite", "gemini-2.5", "edge"],
        default="auto",
        help="TTS engine (default: auto -> free Gemini 3.8 Lite TTS if GEMINI_API_KEY present, else edge-tts).",
    )
    parser.add_argument("--batch-size", type=int, default=0, help="Scenes per unified Gemini TTS call (default: 6)")
    parser.add_argument("--only-scenes", default="", help="Comma-separated scene IDs to (re-)synthesize, e.g. 06,12,14")
    parser.add_argument("--force", action="store_true", help="Re-synthesize even if scene audio already exists")
    parser.add_argument("--audition", action="store_true", help="Synthesize ONLY Scene 01 to work/audio/audition.mp3")
    parser.add_argument("--dry-run-audio", action="store_true", help="Generate silent placeholders for offline tests")
    parser.add_argument("--head-pad", type=float, default=0.18, help="Leading breath pause per scene (seconds)")
    parser.add_argument("--padding", type=float, default=0.35, help="Trailing pause per scene (seconds)")
    args = parser.parse_args()

    script_path = Path(args.script).resolve()
    project_dir = script_path.parent
    load_dotenv(project_dir)
    data = json.loads(script_path.read_text(encoding="utf-8"))

    tts_cfg = data.get("tts", {})
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    cfg_engine = str(tts_cfg.get("engine", "")).strip().lower()

    if args.engine == "edge":
        use_gemini = False
        gemini_model = ""
    elif args.engine in ("gemini", "gemini-3.8-lite"):
        use_gemini = True
        gemini_model = DEFAULT_GEMINI_MODEL
    elif args.engine == "gemini-2.5":
        use_gemini = True
        gemini_model = "gemini-2.5-flash-preview-tts"
    else:
        if cfg_engine.startswith("gemini"):
            use_gemini = bool(api_key)
            gemini_model = cfg_engine
        elif cfg_engine == "edge" or not api_key:
            use_gemini = False
            gemini_model = ""
        else:
            use_gemini = True
            gemini_model = DEFAULT_GEMINI_MODEL

    if use_gemini and not api_key and not args.dry_run_audio:
        print("Error: Gemini TTS selected but GEMINI_API_KEY/GOOGLE_API_KEY is not set.", file=sys.stderr)
        return 2

    if not use_gemini and not args.dry_run_audio and importlib.util.find_spec("edge_tts") is None:
        print(
            "Error: No GEMINI_API_KEY found and edge-tts is not installed.\n"
            "Set GEMINI_API_KEY for free natural Gemini 3.8 TTS, or install edge-tts.",
            file=sys.stderr,
        )
        return 2

    audio_dir = project_dir / "work" / "audio"
    acts_dir = project_dir / "work" / "tts_batches"
    audio_dir.mkdir(parents=True, exist_ok=True)
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    g_voice = str(tts_cfg.get("voice", DEFAULT_GEMINI_VOICE))
    if use_gemini and g_voice.endswith("Neural"):
        g_voice = DEFAULT_GEMINI_VOICE
    g_style = str(tts_cfg.get("style", DEFAULT_GEMINI_STYLE))
    batch_size = args.batch_size or int(tts_cfg.get("batch_size", 6))

    edge_voice = str(tts_cfg.get("fallback_edge_voice") or tts_cfg.get("voice") or "zh-CN-YunxiNeural")
    if not edge_voice.endswith("Neural"):
        edge_voice = "zh-CN-YunxiNeural"
    rate = str(tts_cfg.get("rate", "+0%"))
    pitch = str(tts_cfg.get("pitch", "+0Hz"))

    scenes = data.get("scenes", [])
    if args.audition:
        first_txt = next((str(s.get("narration", "")).strip() for s in scenes if str(s.get("narration", "")).strip()), "")
        if not first_txt:
            print("No narration text found in script.json.", file=sys.stderr)
            return 1
        aud_wav = audio_dir / f"audition_{g_voice}.wav"
        aud_mp3 = audio_dir / f"audition_{g_voice}.mp3"
        if use_gemini:
            synth_gemini_tts_wav(first_txt, aud_wav, api_key, model=gemini_model, voice=g_voice, style=g_style)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(aud_wav), "-c:a", "libmp3lame", "-b:a", "128k", str(aud_mp3)],
                check=True,
            )
            print(f"[AUDITION] Gemini ({gemini_model}, voice={g_voice}, {probe_duration(aud_wav):.2f}s) -> {aud_mp3}")
        else:
            asyncio.run(synth_edge_tts(first_txt, aud_mp3, edge_voice, rate, pitch))
            print(f"[AUDITION] edge-tts (voice={edge_voice}, {probe_duration(aud_mp3):.2f}s) -> {aud_mp3}")
        return 0

    only_set = {x.strip() for x in args.only_scenes.split(",") if x.strip()}
    pending_gemini: list[tuple[int, dict, str]] = []

    for i, scene in enumerate(scenes, start=1):
        sid = str(scene.get("id", f"{i:02d}"))
        narration = str(scene.get("narration", "")).strip()
        existing_audio = str(scene.get("audio_path", "")).strip()
        has_existing = bool(existing_audio and (project_dir / existing_audio).exists())
        selected = (not only_set) or (sid in only_set)

        if args.dry_run_audio or not narration:
            dur = estimate_duration(narration, float(scene.get("duration", 0)))
            audio_file = audio_dir / f"scene_{sid}.m4a"
            generate_silent_audio(audio_file, dur)
            scene["audio_path"] = str(audio_file.relative_to(project_dir))
            scene["duration"] = round(dur, 3)
        elif has_existing and not args.force and not (only_set and sid in only_set):
            scene["duration"] = round(probe_duration(project_dir / existing_audio), 3)
        elif selected and use_gemini:
            pending_gemini.append((i, scene, sid))
        elif selected:
            raw_mp3 = audio_dir / f"scene_{sid}_raw.mp3"
            padded_m4a = audio_dir / f"scene_{sid}.m4a"
            asyncio.run(synth_edge_tts(narration, raw_mp3, edge_voice, rate, pitch))
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-v",
                    "error",
                    "-i",
                    str(raw_mp3),
                    "-af",
                    f"apad=pad_dur={args.padding:.3f}",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                    str(padded_m4a),
                ],
                check=True,
            )
            scene["audio_path"] = str(padded_m4a.relative_to(project_dir))
            scene["duration"] = round(probe_duration(padded_m4a), 3)

    if pending_gemini:
        acts_dir.mkdir(parents=True, exist_ok=True)
        for b_idx in range(0, len(pending_gemini), max(1, batch_size)):
            chunk = pending_gemini[b_idx : b_idx + max(1, batch_size)]
            texts = [str(sc.get("narration", "")).strip() for _, sc, _ in chunk]
            sids = [sid for _, _, sid in chunk]
            batch_wav = acts_dir / f"batch_{sids[0]}_{sids[-1]}.wav"
            batch_mp3 = acts_dir / f"batch_{sids[0]}_{sids[-1]}.mp3"
            print(f"[TTS] Gemini ({gemini_model}, voice={g_voice}) synthesizing scenes {sids}...", flush=True)
            synth_gemini_tts_wav("\n\n".join(texts), batch_wav, api_key, model=gemini_model, voice=g_voice, style=g_style)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-i", str(batch_wav), "-c:a", "libmp3lame", "-b:a", "128k", str(batch_mp3)],
                check=True,
            )
            bounds = detect_paragraph_splits(batch_wav, texts)
            for (_, sc, sid), (st, en) in zip(chunk, bounds):
                out_wav = audio_dir / f"scene_{sid}.wav"
                dur = polish_scene_wav(batch_wav, out_wav, st, en, head_pad=args.head_pad, tail_pad=args.padding)
                sc["audio_path"] = str(out_wav.relative_to(project_dir))
                sc["duration"] = round(dur, 3)
                print(f"  S{sid}: {dur:.2f}s ({st:.2f}s->{en:.2f}s)", flush=True)
            if b_idx + batch_size < len(pending_gemini):
                time.sleep(3)

    # Rebuild synced SRT using explicit `subtitle_lines` when provided, else natural semantic splitter
    srt_entries: list[str] = []
    srt_idx = 1
    cursor = 0.0
    for scene in scenes:
        dur = float(scene.get("duration") or 0.0)
        narration = str(scene.get("narration", "")).strip()
        custom_lines = scene.get("subtitle_lines")
        if isinstance(custom_lines, list) and custom_lines:
            chunks = [str(x).strip() for x in custom_lines if str(x).strip()]
        else:
            chunks = split_caption_lines(narration)
        if chunks and dur > 0:
            usable_dur = max(0.5, dur - (args.head_pad + args.padding if not args.dry_run_audio else 0.15))
            total_weight = sum(max(2, len(c)) for c in chunks)
            local_t = cursor + (args.head_pad if not args.dry_run_audio else 0.0)
            for c in chunks:
                c_dur = usable_dur * (max(2, len(c)) / total_weight)
                srt_entries.append(str(srt_idx))
                srt_entries.append(f"{format_srt_ts(local_t)} --> {format_srt_ts(local_t + c_dur)}")
                srt_entries.append(c)
                srt_entries.append("")
                srt_idx += 1
                local_t += c_dur
        cursor += dur

    script_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    srt_path = output_dir / "subtitles.srt"
    srt_path.write_text("\n".join(srt_entries), encoding="utf-8")
    print(f"Updated {script_path} (total duration: {cursor:.2f}s) and generated {srt_path}")
    if use_gemini and pending_gemini:
        print("NEXT STEP (MANDATORY): Audition generated batch MP3s / scene WAVs via read_file to verify pronunciation before assembly!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
