#!/usr/bin/env python3
"""Programmatic FFmpeg cinema video editor & packager driven by script.json.

Supports:
  - visual.type: "ai_video" | "video" | "image" | "card" | "outro_card"
  - Per-scene top-left translucent chapter badge ("PART 01 · ...")
  - Cinema rounded translucent dark pill subtitles (`subtitles.style = "cinema_pill"`)
    or classic ASS outline subtitles (`subtitles.style = "ass"`)
  - Exact-length EBU R128 static-gain mastering (zero loudnorm+amix truncation), smooth BGM fades, and `visual.hflip`
  - Storyboard contact sheet + cut-point ±3f QC sheet for visual verification
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from render_overlays import render_chapter_badge, render_cinema_outro, render_subtitle_pill
from render_slide_card import hex_to_rgb, render_card

ASPECT_PRESETS = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
}

RESOLUTION_PRESETS = {
    "720p": {"16:9": (1280, 720), "9:16": (720, 1280), "1:1": (720, 720)},
    "1080p": {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)},
    "4k": {"16:9": (3840, 2160), "9:16": (2160, 3840), "1:1": (2160, 2160)},
}


def resolve_dimensions(aspect: str, resolution: str) -> tuple[int, int]:
    res_key = resolution.strip().lower()
    if res_key not in RESOLUTION_PRESETS:
        res_key = "1080p"
    table = RESOLUTION_PRESETS[res_key]
    return table.get(aspect, table["16:9"])


def run_ffmpeg(cmd: list[str], verbose: bool = False) -> None:
    if verbose:
        print("Running:", " ".join(cmd))
    res = subprocess.run(
        cmd,
        stdout=None if verbose else subprocess.DEVNULL,
        stderr=None if verbose else subprocess.PIPE,
        text=True,
    )
    if res.returncode != 0:
        if not verbose and res.stderr:
            print(res.stderr, file=sys.stderr)
        raise RuntimeError(f"FFmpeg failed with exit code {res.returncode}")


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def probe_stream_duration(path: Path, stream_sel: str = "v:0") -> float:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                stream_sel,
                "-show_entries",
                "stream=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            text=True,
        ).strip()
        if out and out.upper() != "N/A":
            return float(out)
    except Exception:
        pass
    return probe_duration(path)


def measure_integrated_lufs(path: Path) -> float | None:
    """Measure integrated loudness (LUFS) via EBU R128 without altering duration."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "info", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        matches = re.findall(r"\bI:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*LUFS", proc.stderr)
        if matches:
            return float(matches[-1])
    except Exception:
        pass
    return None


def build_master_audio_filter(
    vdur: float,
    bgm_idx: int | None,
    bgm_vol: float,
    measured_lufs: float | None = None,
    target_lufs: float = -17.0,
) -> str:
    """Exact-length broadcast mastering graph without single-pass loudnorm truncation or amix -6dB drop."""
    gain_db = 0.0
    if measured_lufs is not None and -50.0 < measured_lufs < -1.0:
        gain_db = max(-6.0, min(9.0, target_lufs - measured_lufs))

    vo_chain = (
        f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,"
        f"volume={gain_db:.2f}dB,apad=whole_dur={vdur:.4f},atrim=0:{vdur:.4f}[vo]"
    )
    if bgm_idx is None:
        return (
            f"{vo_chain};"
            f"[vo]alimiter=limit=0.84:level=false:attack=5:release=60,"
            f"apad=whole_dur={vdur:.4f},atrim=0:{vdur:.4f}[aout]"
        )

    fade_in = min(1.2, max(0.2, vdur * 0.1))
    fade_out = min(2.5, max(0.4, vdur * 0.15))
    fade_out_st = max(0.0, vdur - fade_out)
    return (
        f"{vo_chain};"
        f"[{bgm_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
        f"atrim=0:{vdur:.4f},asetpts=PTS-STARTPTS,"
        f"volume={bgm_vol:.3f},"
        f"afade=t=in:st=0:d={fade_in:.3f},"
        f"afade=t=out:st={fade_out_st:.3f}:d={fade_out:.3f}[bgm];"
        f"[vo][bgm]amix=inputs=2:duration=first:normalize=0,"
        f"alimiter=limit=0.84:level=false:attack=5:release=60,"
        f"apad=whole_dur={vdur:.4f},atrim=0:{vdur:.4f}[aout]"
    )


def remove_silence(
    input_path: Path, output_path: Path, silence_db: float = -32.0, min_silence: float = 0.45, pad: float = 0.08
) -> None:
    """Detect silent spans via FFmpeg silencedetect and keep only active speech segments."""
    total_dur = probe_duration(input_path)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(input_path),
            "-af",
            f"silencedetect=noise={silence_db}dB:d={min_silence}",
            "-f",
            "null",
            "-",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
    )

    starts = [float(m) for m in re.findall(r"silence_start:\s*([0-9.]+)", proc.stderr)]
    ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", proc.stderr)]
    if len(ends) < len(starts):
        ends.append(total_dur)

    keep: list[tuple[float, float]] = []
    cur = 0.0
    for s_start, s_end in zip(starts, ends):
        seg_end = min(total_dur, s_start + pad)
        if seg_end - cur > 0.15:
            keep.append((max(0.0, cur), seg_end))
        cur = max(0.0, s_end - pad)
    if total_dur - cur > 0.15:
        keep.append((cur, total_dur))

    if not keep:
        raise RuntimeError("No active speech segments detected; try adjusting --silence-db.")

    v_filters = []
    a_filters = []
    concat_inputs = []
    for idx, (s, e) in enumerate(keep):
        v_filters.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[v{idx}]")
        a_filters.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[a{idx}]")
        concat_inputs.append(f"[v{idx}][a{idx}]")

    filter_complex = ";".join(
        v_filters + a_filters + [f"{''.join(concat_inputs)}concat=n={len(keep)}:v=1:a=1[vout][aout]"]
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(input_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(output_path),
        ]
    )
    new_dur = probe_duration(output_path)
    print(f"Silence removed: {total_dur:.2f}s -> {new_dur:.2f}s ({len(keep)} kept segments) -> {output_path}")


def parse_srt_cues(srt_path: Path) -> list[dict]:
    def to_sec(ts: str) -> float:
        h, m, rest = ts.strip().split(":")
        s, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    raw = srt_path.read_text(encoding="utf-8").strip()
    blocks = re.split(r"\n\s*\n", raw) if raw else []
    cues: list[dict] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start_s, end_s = [p.strip() for p in lines[1].split("-->")]
        cues.append({"start": to_sec(start_s), "end": to_sec(end_s), "text": " ".join(lines[2:])})
    return cues


def srt_to_ass(srt_path: Path, ass_path: Path, width: int, height: int, sub_cfg: dict) -> None:
    scale = min(width, height) / 1080.0
    font_name = sub_cfg.get("font_name", "Noto Sans CJK SC")
    font_size = max(24, int(round(int(sub_cfg.get("font_size", 50 if width >= height else 54)) * scale)))
    margin_v = max(24, int(round(int(sub_cfg.get("margin_v", 50 if width >= height else 120)) * scale)))
    margin_lr = int(width * 0.06)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},&H00FFFFFF,&H000000FF,&H000A0A0A,&H65000000,-1,0,0,0,100,100,1.2,0,1,2.8,1.8,2,{margin_lr},{margin_lr},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def to_ass_ts(srt_ts: str) -> str:
        h, m, rest = srt_ts.strip().split(":")
        s, ms = rest.split(",")
        cs = int(ms) // 10
        return f"{int(h)}:{m}:{s}.{cs:02d}"

    raw = srt_path.read_text(encoding="utf-8").strip()
    blocks = re.split(r"\n\s*\n", raw) if raw else []
    events: list[str] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start_s, end_s = [p.strip() for p in lines[1].split("-->")]
        text = "\\N".join(lines[2:]).replace("{", "(").replace("}", ")")
        events.append(f"Dialogue: 0,{to_ass_ts(start_s)},{to_ass_ts(end_s)},Default,,0,0,0,,{text}")

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def escape_filter_path(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def burn_cinema_pill_subtitles(
    input_mp4: Path,
    output_mp4: Path,
    srt_path: Path,
    work_dir: Path,
    width: int,
    height: int,
    sub_cfg: dict,
    bgm_file: Path | None,
    bgm_vol: float,
    verbose: bool,
) -> None:
    """Burn rounded translucent dark pill subtitles (reference cinema style) using PNG overlays."""
    cues = parse_srt_cues(srt_path)
    if not cues:
        raise ValueError("Empty SRT cues")

    # Guard against excessively long filter graphs on 20-min videos
    if len(cues) > 160:
        ass_path = work_dir / "subtitles.ass"
        srt_to_ass(srt_path, ass_path, width, height, sub_cfg)
        burn_ass_subtitles(input_mp4, output_mp4, ass_path, bgm_file, bgm_vol, verbose)
        return

    pill_dir = work_dir / "subtitle_pills"
    pill_dir.mkdir(parents=True, exist_ok=True)
    scale = min(width, height) / 1080.0
    base_font_size = int(sub_cfg.get("font_size", 40 if width >= height else 46))
    base_margin_v = int(sub_cfg.get("margin_v", 46 if width >= height else 120))
    font_size = max(24, int(round(base_font_size * scale)))
    margin_v = max(24, int(round(base_margin_v * scale)))

    cmd = ["ffmpeg", "-y", "-i", str(input_mp4)]
    bgm_idx: int | None = None
    if bgm_file and bgm_file.exists():
        cmd.extend(["-stream_loop", "-1", "-i", str(bgm_file)])
        bgm_idx = 1

    pill_inputs_start = 2 if bgm_idx is not None else 1
    filter_steps: list[str] = []
    cur_v = "0:v"

    for i, cue in enumerate(cues):
        png_path = pill_dir / f"cue_{i:04d}.png"
        render_subtitle_pill(png_path, cue["text"], video_width=width, video_height=height, font_size=font_size)
        cmd.extend(["-i", str(png_path)])
        in_idx = pill_inputs_start + i
        next_v = f"vsub{i}"
        s_t = max(0.0, cue["start"])
        e_t = max(s_t + 0.05, cue["end"])
        filter_steps.append(
            f"[{cur_v}][{in_idx}:v]overlay=x=(W-w)/2:y=H-h-{margin_v}:enable='between(t,{s_t:.3f},{e_t:.3f})'[{next_v}]"
        )
        cur_v = next_v

    vdur = probe_stream_duration(input_mp4, "v:0")
    measured_lufs = measure_integrated_lufs(input_mp4)
    filter_steps.append(build_master_audio_filter(vdur, bgm_idx, bgm_vol, measured_lufs=measured_lufs))
    audio_map = "[aout]"

    fc_script = work_dir / "pill_subs_filter.txt"
    fc_script.write_text(";\n".join(filter_steps) + "\n", encoding="utf-8")

    cmd.extend(
        [
            "-filter_complex_script",
            str(fc_script),
            "-map",
            f"[{cur_v}]",
            "-map",
            audio_map,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_mp4),
        ]
    )
    run_ffmpeg(cmd, verbose=verbose)


def burn_ass_subtitles(
    input_mp4: Path,
    output_mp4: Path,
    ass_path: Path | None,
    bgm_file: Path | None,
    bgm_vol: float,
    verbose: bool,
    replace_audio: bool = False,
) -> None:
    cmd = ["ffmpeg", "-y", "-i", str(input_mp4)]
    has_bgm = bool(bgm_file and bgm_file.exists())
    if has_bgm:
        if replace_audio:
            cmd.extend(["-i", str(bgm_file)])
        else:
            cmd.extend(["-stream_loop", "-1", "-i", str(bgm_file)])

    vdur = probe_stream_duration(input_mp4, "v:0")
    v_filter = f"ass='{escape_filter_path(ass_path)}'" if ass_path else None
    if has_bgm and replace_audio:
        if v_filter:
            cmd.extend(["-vf", v_filter])
        cmd.extend(["-map", "0:v:0", "-map", "1:a:0", "-shortest"])
    else:
        measured_lufs = measure_integrated_lufs(input_mp4)
        a_filter = build_master_audio_filter(
            vdur=vdur,
            bgm_idx=1 if has_bgm else None,
            bgm_vol=bgm_vol,
            measured_lufs=measured_lufs,
        )
        if v_filter:
            cmd.extend(["-filter_complex", f"[0:v]{v_filter}[vout];{a_filter}", "-map", "[vout]", "-map", "[aout]"])
        else:
            cmd.extend(["-filter_complex", a_filter, "-map", "0:v:0", "-map", "[aout]"])

    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(output_mp4),
        ]
    )
    run_ffmpeg(cmd, verbose=verbose)


def apply_chapter_badge_if_needed(
    raw_clip: Path,
    final_clip: Path,
    chapter_text: str,
    accent_hex: str,
    work_dir: Path,
    sid: str,
    width: int,
    height: int,
    verbose: bool,
) -> Path:
    if not chapter_text.strip():
        return raw_clip
    badge_png = work_dir / "badges" / f"badge_{sid}.png"
    render_chapter_badge(
        badge_png,
        text=chapter_text.strip(),
        width=width,
        height=height,
        accent_rgb=hex_to_rgb(accent_hex, (56, 189, 248)),
    )
    scale = min(width, height) / 1080.0
    pad_x = int(38 * scale)
    pad_y = int(30 * scale)
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_clip),
            "-i",
            str(badge_png),
            "-filter_complex",
            f"[0:v][1:v]overlay=x={pad_x}:y={pad_y}:format=auto[vout]",
            "-map",
            "[vout]",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            str(final_clip),
        ],
        verbose=verbose,
    )
    return final_clip


def render_scene_clip(
    scene: dict,
    scene_idx: int,
    total_scenes: int,
    project_dir: Path,
    work_dir: Path,
    width: int,
    height: int,
    fps: int,
    default_theme: str,
    verbose: bool,
) -> Path:
    sid = str(scene.get("id", f"{scene_idx:02d}"))
    visual = scene.get("visual", {})
    vtype = visual.get("type", "card")
    if "duration" in scene and scene["duration"] is not None:
        dur = float(scene["duration"])
    elif "end" in visual and visual["end"] is not None:
        dur = max(0.3, float(visual["end"]) - float(visual.get("start", 0.0)))
    else:
        dur = 4.0
    raw_clip = work_dir / "clips" / f"scene_{sid}_raw.mp4"
    out_clip = work_dir / "clips" / f"scene_{sid}.mp4"
    raw_clip.parent.mkdir(parents=True, exist_ok=True)

    audio_rel = str(scene.get("audio_path", "")).strip()
    audio_file = (project_dir / audio_rel) if audio_rel else None
    has_external_vo = bool(audio_file and audio_file.exists())
    if not has_external_vo:
        audio_file = work_dir / "audio" / f"scene_{sid}_silence.m4a"
        audio_file.parent.mkdir(parents=True, exist_ok=True)
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                f"{dur:.3f}",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                str(audio_file),
            ],
            verbose=verbose,
        )

    # Resolve ai_video -> generated_video mp4 (supports multi-segment reuse via start/end/duration)
    if vtype == "ai_video":
        gen_rel = str(visual.get("generated_video") or visual.get("path") or f"work/generated_videos/scene_{sid}.mp4")
        gen_path = project_dir / gen_rel
        if gen_path.exists():
            vtype = "video"
            # Preserve native AI clip audio by default when no external TTS voiceover is supplied
            default_keep = not has_external_vo
            visual = {
                **visual,
                "path": gen_rel,
                "start": float(visual.get("start", 0.0)),
                "auto_fit": bool(visual.get("auto_fit", True)),
                "keep_audio": bool(visual.get("keep_audio", default_keep)),
            }
        elif visual.get("first_frame") and (project_dir / visual["first_frame"]).exists():
            vtype = "image"
            visual = {**visual, "path": visual["first_frame"], "zoom": True}
        else:
            raise FileNotFoundError(
                f"Scene {sid} (ai_video) has neither generated_video '{gen_rel}' nor first_frame."
            )

    if vtype == "outro_card":
        outro_png = work_dir / "cards" / f"scene_{sid}_outro.png"
        render_cinema_outro(
            output_path=outro_png,
            title=str(visual.get("title", "")),
            subtitle=str(visual.get("subtitle", "")),
            width=width,
            height=height,
        )
        fade_out_st = max(0.2, dur - 0.6)
        vf = f"scale={width}:{height},fade=t=in:st=0:d=0.45,fade=t=out:st={fade_out_st:.3f}:d=0.55,format=yuv420p"
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-framerate",
                str(fps),
                "-i",
                str(outro_png),
                "-i",
                str(audio_file),
                "-t",
                f"{dur:.3f}",
                "-vf",
                vf,
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(raw_clip),
            ],
            verbose=verbose,
        )
    elif vtype == "card":
        card_png = work_dir / "cards" / f"scene_{sid}.png"
        render_card(
            output_path=card_png,
            width=width,
            height=height,
            theme=visual.get("theme", default_theme),
            accent=visual.get("accent", "#38BDF8"),
            badge=str(scene.get("label", f"SCENE {sid}")),
            title=str(visual.get("title", scene.get("label", f"分镜 {sid}"))),
            subtitle=str(visual.get("subtitle", "")),
            bullets=list(visual.get("bullets", [])),
            scene_index=scene_idx,
            total_scenes=total_scenes,
        )
        vf = f"scale={width}:{height},fade=t=in:st=0:d=0.25,format=yuv420p"
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-framerate",
                str(fps),
                "-i",
                str(card_png),
                "-i",
                str(audio_file),
                "-t",
                f"{dur:.3f}",
                "-vf",
                vf,
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(raw_clip),
            ],
            verbose=verbose,
        )
    elif vtype == "image":
        img_path = project_dir / str(visual["path"])
        if not img_path.exists():
            raise FileNotFoundError(f"Scene {sid} image not found: {img_path}")
        frames = max(1, int(round(dur * fps)))
        hflip_filter = "hflip," if visual.get("hflip") else ""
        if visual.get("zoom", True):
            vf = (
                f"scale={width*2}:{height*2}:force_original_aspect_ratio=increase,"
                f"crop={width*2}:{height*2},{hflip_filter}"
                f"zoompan=z='min(zoom+0.00055,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                f"d={frames}:s={width}x{height}:fps={fps},"
                f"fade=t=in:st=0:d=0.2,format=yuv420p"
            )
        else:
            vf = (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},{hflip_filter}fade=t=in:st=0:d=0.2,format=yuv420p"
            )
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(img_path),
                "-i",
                str(audio_file),
                "-t",
                f"{dur:.3f}",
                "-vf",
                vf,
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(raw_clip),
            ],
            verbose=verbose,
        )
    elif vtype == "video":
        vid_path = project_dir / str(visual["path"])
        if not vid_path.exists():
            raise FileNotFoundError(f"Scene {sid} video not found: {vid_path}")
        start = float(visual.get("start", 0.0))
        speed = float(visual.get("speed", 1.0))
        keep_audio = bool(visual.get("keep_audio", False))
        src_dur = probe_duration(vid_path)
        avail = max(0.3, (src_dur - start) / max(0.25, speed))

        # Auto-fit clip length smoothly when needed, or apply explicit playback speed
        stream_loop_args: list[str] = []
        pts_filter = ""
        if abs(speed - 1.0) > 0.01:
            pts_filter = f"setpts={1.0 / speed:.4f}*PTS,"
        elif visual.get("auto_fit") and avail < dur - 0.15:
            ratio = dur / avail
            if ratio <= 1.35:
                pts_filter = f"setpts={ratio:.4f}*PTS,"
            else:
                stream_loop_args = ["-stream_loop", "-1"]

        # Optional zero-cost horizontal mirror (e.g. wearable handedness alignment)
        hflip_filter = "hflip," if visual.get("hflip") else ""
        # Only fade in from black on Scene 1 (or when explicitly requested); avoid black blinks on hard cuts
        fade_in = "fade=t=in:st=0:d=0.3," if (scene_idx == 1 or visual.get("fade_in")) else ""
        vf = (
            f"{pts_filter}scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},{hflip_filter}fps={fps},{fade_in}format=yuv420p"
        )
        # Detect whether source video actually contains an audio stream
        has_src_audio = bool(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "a",
                    "-show_entries",
                    "stream=index",
                    "-of",
                    "csv=p=0",
                    str(vid_path),
                ],
                text=True,
            ).strip()
        )
        native_vol = float(visual.get("native_audio_volume", 0.18))
        fade_out_st = max(0.05, dur - 0.04)
        anti_click = f"afade=t=in:st=0:d=0.03,afade=t=out:st={fade_out_st:.3f}:d=0.04"
        cmd = ["ffmpeg", "-y", *stream_loop_args, "-ss", f"{start:.3f}", "-i", str(vid_path), "-i", str(audio_file), "-t", f"{dur:.3f}"]
        if keep_audio and has_src_audio and has_external_vo:
            cmd.extend(
                [
                    "-filter_complex",
                    (
                        f"[0:v]{vf}[vout];"
                        f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,volume=1.0[vo];"
                        f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                        f"volume={native_vol:.3f},alimiter=limit=0.45:attack=3:release=40,apad[bg];"
                        f"[vo][bg]amix=inputs=2:duration=first:normalize=0,"
                        f"alimiter=limit=0.88:level=false,{anti_click}[aout]"
                    ),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                ]
            )
        elif keep_audio and has_src_audio and not has_external_vo:
            cmd.extend(
                [
                    "-filter_complex",
                    f"[0:v]{vf}[vout];[0:a]apad,{anti_click}[aout]",
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                ]
            )
        else:
            cmd.extend(
                [
                    "-filter_complex",
                    f"[0:v]{vf}[vout];[1:a]{anti_click}[aout]",
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                ]
            )
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                "-shortest",
                str(raw_clip),
            ]
        )
        run_ffmpeg(cmd, verbose=verbose)
    else:
        raise ValueError(f"Unsupported visual.type '{vtype}' in scene {sid}")

    chapter = str(scene.get("chapter", "")).strip()
    accent = str(visual.get("accent", "#38BDF8"))
    if chapter and vtype != "outro_card":
        return apply_chapter_badge_if_needed(raw_clip, out_clip, chapter, accent, work_dir, sid, width, height, verbose)
    raw_clip.replace(out_clip)
    return out_clip


def build_contact_sheet(frame_paths: list[Path], output_path: Path) -> None:
    if not frame_paths:
        return
    from PIL import Image

    cols = min(3, len(frame_paths))
    rows = math.ceil(len(frame_paths) / cols)
    tw, th = 640, 360
    sample = Image.open(frame_paths[0])
    if sample.height > sample.width:
        tw, th = 360, 640
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 16, 24))
    for i, fp in enumerate(frame_paths):
        im = Image.open(fp).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        r, c = divmod(i, cols)
        sheet.paste(im, (c * tw, r * th))
    sheet.save(output_path, "JPEG", quality=88)


def build_cuts_qc_sheet(
    final_mp4: Path,
    scenes: list[dict],
    clip_paths: list[Path],
    fps: int,
    output_path: Path,
    verbose: bool = False,
) -> Path | None:
    """Extract ±3f / ±1f frames around every cut boundary to catch jump cuts, flashes, and color shifts."""
    if len(clip_paths) < 2:
        return None
    from PIL import Image, ImageDraw

    durations = [probe_duration(p) for p in clip_paths]
    total_final = probe_duration(final_mp4)
    has_xfade = any(str(s.get("transition", "cut")).lower() in XFADE_MAP for s in scenes[1:])

    cut_entries: list[tuple[str, float]] = []
    timeline_len = durations[0]
    for i in range(1, len(clip_paths)):
        prev_id = str(scenes[i - 1].get("id", f"{i:02d}"))
        curr_id = str(scenes[i].get("id", f"{i + 1:02d}"))
        t_name = str(scenes[i].get("transition", "cut")).lower()
        t_xfade = XFADE_MAP.get(t_name) if has_xfade else None
        if t_xfade:
            max_td = min(timeline_len, durations[i]) * 0.4
            td = min(max_td, max(0.12, float(scenes[i].get("transition_duration", 0.35))))
            offset = max(0.0, timeline_len - td)
            cut_t = offset + td * 0.5
            timeline_len = offset + durations[i]
        else:
            cut_t = timeline_len
            timeline_len += durations[i]
        if 0.1 < cut_t < total_final - 0.1:
            cut_entries.append((f"{prev_id}->{curr_id}", cut_t))

    if not cut_entries:
        return None

    frame_dt = 1.0 / max(1, fps)
    offsets = [(-3, "-3f"), (-1, "-1f"), (1, "+1f"), (3, "+3f")]
    tmp_dir = output_path.parent / "_cuts_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    sample_tmp = tmp_dir / "sample.jpg"
    run_ffmpeg(
        ["ffmpeg", "-y", "-ss", "0.100", "-i", str(final_mp4), "-frames:v", "1", str(sample_tmp)],
        verbose=verbose,
    )
    sample = Image.open(sample_tmp)
    tw, th = (180, 320) if sample.height > sample.width else (320, 180)
    sample_tmp.unlink(missing_ok=True)

    sheet = Image.new("RGB", (tw * 4, th * len(cut_entries)), (12, 16, 24))
    draw = ImageDraw.Draw(sheet)

    for r, (pair_label, cut_t) in enumerate(cut_entries):
        for c, (df, tag) in enumerate(offsets):
            ts = max(0.02, min(total_final - 0.05, cut_t + df * frame_dt))
            tmp_f = tmp_dir / f"c{r}_{c}.jpg"
            run_ffmpeg(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{ts:.3f}",
                    "-i",
                    str(final_mp4),
                    "-frames:v",
                    "1",
                    "-vf",
                    f"scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2",
                    str(tmp_f),
                ],
                verbose=verbose,
            )
            if tmp_f.exists():
                im = Image.open(tmp_f).convert("RGB")
                sheet.paste(im, (c * tw, r * th))
                tmp_f.unlink(missing_ok=True)
            txt = f"CUT {pair_label} {tag}"
            draw.rectangle([c * tw + 4, r * th + 4, c * tw + 132, r * th + 22], fill=(0, 0, 0))
            draw.text((c * tw + 8, r * th + 7), txt, fill=(255, 220, 110) if df < 0 else (120, 255, 170))
        # Crisp center red seam marking the exact cut boundary between -1f and +1f
        draw.line([(tw * 2, r * th), (tw * 2, (r + 1) * th)], fill=(255, 70, 70), width=3)

    try:
        tmp_dir.rmdir()
    except OSError:
        pass
    sheet.save(output_path, "JPEG", quality=88)
    return output_path


XFADE_MAP = {
    "dissolve": "fade",
    "fade": "fade",
    "fadeblack": "fadeblack",
    "smoothleft": "smoothleft",
    "smoothright": "smoothright",
    "wipeleft": "wipeleft",
    "wiperight": "wiperight",
}


def merge_clips_with_transitions(
    clip_paths: list[Path],
    scenes: list[dict],
    merged_mp4: Path,
    work_dir: Path,
    fps: int,
    verbose: bool,
) -> None:
    """Merge scene clips with either fast click-free cuts or smooth xfade + acrossfade transitions."""
    has_xfade = len(clip_paths) > 1 and any(
        str(sc.get("transition", "cut")).lower() in XFADE_MAP for sc in scenes[1:]
    )
    if not has_xfade or len(clip_paths) == 1:
        concat_file = work_dir / "concat.txt"
        concat_file.write_text("\n".join(f"file '{p.resolve()}'" for p in clip_paths) + "\n", encoding="utf-8")
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_file),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "19",
                "-c:a",
                "aac",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-b:a",
                "160k",
                str(merged_mp4),
            ],
            verbose=verbose,
        )
        return

    # Build NLE xfade + acrossfade graph via filter_complex_script
    durations = [probe_duration(p) for p in clip_paths]
    cmd = ["ffmpeg", "-y"]
    for p in clip_paths:
        cmd.extend(["-i", str(p)])

    filters: list[str] = []
    for i in range(len(clip_paths)):
        filters.append(f"[{i}:v]fps={fps},settb=AVTB,format=yuv420p[vn{i}]")
        filters.append(f"[{i}:a]aformat=sample_rates=44100:channel_layouts=stereo[an{i}]")

    cur_v = "vn0"
    cur_a = "an0"
    timeline_len = durations[0]

    for i in range(1, len(clip_paths)):
        sc = scenes[i]
        t_name = str(sc.get("transition", "cut")).lower()
        t_xfade = XFADE_MAP.get(t_name)
        max_td = min(timeline_len, durations[i]) * 0.4
        if t_xfade:
            td = min(max_td, max(0.12, float(sc.get("transition_duration", 0.35))))
            offset = max(0.0, timeline_len - td)
            next_v = f"vx{i}"
            next_a = f"ax{i}"
            filters.append(f"[{cur_v}][vn{i}]xfade=transition={t_xfade}:duration={td:.3f}:offset={offset:.3f}[{next_v}]")
            filters.append(f"[{cur_a}][an{i}]acrossfade=d={td:.3f}:c1=tri:c2=tri[{next_a}]")
            timeline_len = offset + durations[i]
        else:
            # Crisp hard cut inside a mixed transition timeline (tiny 0.04s audio crossfade prevents clicks)
            td_a = min(0.04, max_td)
            next_v = f"vx{i}"
            next_a = f"ax{i}"
            filters.append(f"[{cur_v}][vn{i}]concat=n=2:v=1:a=0[{next_v}]")
            filters.append(f"[{cur_a}][an{i}]acrossfade=d={td_a:.3f}:c1=tri:c2=tri[{next_a}]")
            timeline_len = timeline_len + durations[i]
        cur_v, cur_a = next_v, next_a

    fc_file = work_dir / "merge_transitions_filter.txt"
    fc_file.write_text(";\n".join(filters) + "\n", encoding="utf-8")
    cmd.extend(
        [
            "-filter_complex_script",
            str(fc_file),
            "-map",
            f"[{cur_v}]",
            "-map",
            f"[{cur_a}]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "160k",
            str(merged_mp4),
        ]
    )
    run_ffmpeg(cmd, verbose=verbose)


def build_from_script(script_path: Path, resolution_override: str | None = None, verbose: bool = False) -> None:
    project_dir = script_path.parent
    data = json.loads(script_path.read_text(encoding="utf-8"))
    aspect = data.get("aspect_ratio", "16:9")
    res_label = (
        resolution_override
        or data.get("output_resolution")
        or data.get("production", {}).get("output_resolution")
        or "1080p"
    )
    width, height = resolve_dimensions(aspect, str(res_label))
    fps = int(data.get("fps", 24))
    theme = data.get("theme", "dark")
    scenes = data.get("scenes", [])
    if not scenes:
        raise ValueError("script.json contains no scenes.")

    work_dir = project_dir / "work"
    output_dir = project_dir / "output"
    work_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    clip_paths: list[Path] = []
    for idx, scene in enumerate(scenes, start=1):
        clip = render_scene_clip(
            scene=scene,
            scene_idx=idx,
            total_scenes=len(scenes),
            project_dir=project_dir,
            work_dir=work_dir,
            width=width,
            height=height,
            fps=fps,
            default_theme=theme,
            verbose=verbose,
        )
        clip_paths.append(clip)

    merged_mp4 = work_dir / "merged.mp4"
    merge_clips_with_transitions(
        clip_paths=clip_paths,
        scenes=scenes,
        merged_mp4=merged_mp4,
        work_dir=work_dir,
        fps=fps,
        verbose=verbose,
    )

    bgm_cfg = data.get("bgm", {})
    bgm_rel = str(bgm_cfg.get("path", "")).strip()
    bgm_file = (project_dir / bgm_rel) if bgm_rel else None
    if bgm_file and not bgm_file.exists():
        bgm_file = None
    bgm_vol = float(bgm_cfg.get("volume", 0.14))

    sub_cfg = data.get("subtitles", {})
    srt_path = output_dir / "subtitles.srt"
    burn_subs = bool(sub_cfg.get("enabled", False) and srt_path.exists() and srt_path.stat().st_size > 0)
    sub_style = str(sub_cfg.get("style", "cinema_pill")).lower()
    final_mp4 = output_dir / "final.mp4"

    if burn_subs and sub_style == "cinema_pill":
        burn_cinema_pill_subtitles(
            input_mp4=merged_mp4,
            output_mp4=final_mp4,
            srt_path=srt_path,
            work_dir=work_dir,
            width=width,
            height=height,
            sub_cfg=sub_cfg,
            bgm_file=bgm_file,
            bgm_vol=bgm_vol,
            verbose=verbose,
        )
    else:
        ass_path = work_dir / "subtitles.ass"
        if burn_subs:
            srt_to_ass(srt_path, ass_path, width, height, sub_cfg)
        burn_ass_subtitles(
            input_mp4=merged_mp4,
            output_mp4=final_mp4,
            ass_path=ass_path if burn_subs else None,
            bgm_file=bgm_file,
            bgm_vol=bgm_vol,
            verbose=verbose,
            replace_audio=bool(bgm_cfg.get("replace_audio", False)),
        )

    # Extract midpoint preview frames + unified storyboard contact sheet
    preview_dir = output_dir / "preview_frames"
    preview_dir.mkdir(parents=True, exist_ok=True)
    total_final = probe_duration(final_mp4)
    frame_paths: list[Path] = []
    cursor = 0.0
    for idx, (scene, clip_p) in enumerate(zip(scenes, clip_paths), start=1):
        sid = str(scene.get("id", f"{idx:02d}"))
        dur = probe_duration(clip_p)
        mid = min(cursor + min(dur * 0.5, max(0.3, dur - 0.2)), max(0.1, total_final - 0.15))
        frame_out = preview_dir / f"scene_{sid}.png"
        run_ffmpeg(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{mid:.3f}",
                "-i",
                str(final_mp4),
                "-frames:v",
                "1",
                str(frame_out),
            ],
            verbose=verbose,
        )
        if frame_out.exists():
            frame_paths.append(frame_out)
        cursor += dur

    contact_sheet = preview_dir / "contact_sheet.jpg"
    build_contact_sheet(frame_paths, contact_sheet)

    cuts_qc = build_cuts_qc_sheet(
        final_mp4=final_mp4,
        scenes=scenes,
        clip_paths=clip_paths,
        fps=fps,
        output_path=preview_dir / "cuts_qc.jpg",
        verbose=verbose,
    )

    v_dur = probe_stream_duration(final_mp4, "v:0")
    a_dur = probe_stream_duration(final_mp4, "a:0")
    delta_ms = abs(v_dur - a_dur) * 1000.0
    final_lufs = measure_integrated_lufs(final_mp4)
    lufs_str = f"{final_lufs:.1f} LUFS" if final_lufs is not None else "N/A"
    print(f"Rendered final video: {final_mp4} ({total_final:.2f}s, {width}x{height}@{fps}fps)")
    print(f"Master QC: video={v_dur:.3f}s, audio={a_dur:.3f}s (delta={delta_ms:.1f}ms) | loudness={lufs_str}")
    print(f"Preview frames & contact sheet: {contact_sheet}")
    if cuts_qc:
        print(f"Cut-point ±3f QC sheet: {cuts_qc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build cinema video from script.json or remove silence.")
    parser.add_argument("--script", help="Path to project script.json")
    parser.add_argument(
        "--resolution",
        choices=["720p", "1080p", "4k"],
        default=None,
        help="Override final export resolution (1080p=1920x1080, 4k=3840x2160)",
    )
    parser.add_argument("--remove-silence", help="Path to raw talking-head video for silence removal")
    parser.add_argument("--output", help="Output path when using --remove-silence")
    parser.add_argument("--silence-db", type=float, default=-32.0)
    parser.add_argument("--min-silence", type=float, default=0.45)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if args.remove_silence:
        if not args.output:
            print("Error: --output is required with --remove-silence", file=sys.stderr)
            return 1
        remove_silence(
            Path(args.remove_silence).resolve(),
            Path(args.output).resolve(),
            silence_db=args.silence_db,
            min_silence=args.min_silence,
        )
        return 0

    if not args.script:
        print("Error: provide --script <path/to/script.json> or --remove-silence <video>", file=sys.stderr)
        return 1

    build_from_script(Path(args.script).resolve(), resolution_override=args.resolution, verbose=args.verbose)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
