#!/usr/bin/env python3
"""2fps forensic review sheets for AI video QA (v4.4).

Modes:
  clip  Gate-2 per-clip sheet: 4x5 grid of 2fps frames (480x270 tiles) + <5MB audio proxy.
  film  Gate-3 full-film pages: one 2fps page per --page-seconds (320x180 tiles),
        optional cut-boundary strips (-2/-1/0/+1 frames), plus <5MB audio proxies per page.
  spot  5fps close-up strip (480x270 tiles) for a suspicious 2-3s window.

Examples:
  python forensic_sheets.py clip --input work/generated_videos/scene_03.mp4 --out-dir work/forensic
  python forensic_sheets.py film --input output/final.mp4 --out-dir work/forensic --cut-times 2.92,7.29,10.29
  python forensic_sheets.py spot --input output/final.mp4 --out-dir work/forensic --start 10.6 --end 13.2
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def probe(path: Path) -> tuple[float, float]:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=r_frame_rate:format=duration", "-of", "json", str(path),
    ])
    data = json.loads(out)
    num, den = data["streams"][0]["r_frame_rate"].split("/")
    return float(data["format"]["duration"]), float(num) / float(den)


def grid_sheet(src: Path, out: Path, start: float, dur: float, fps: float,
               tile_w: int, tile_h: int, cols: int) -> None:
    n = max(1, math.ceil(dur * fps))
    rows = max(1, math.ceil(n / cols))
    stamp = f"%{{pts\\:hms\\:{start:.3f}}}"
    vf = (
        f"fps={fps},scale={tile_w}:{tile_h},"
        f"drawtext=text='{stamp}':x=6:y=6:fontsize={max(16, tile_h // 10)}:"
        f"fontcolor=yellow:box=1:boxcolor=black@0.75,tile={cols}x{rows}"
    )
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
         "-i", str(src), "-vf", vf, "-frames:v", "1", "-q:v", "2", str(out)])


def proxy(src: Path, out: Path, start: float, dur: float) -> None:
    run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}",
         "-i", str(src), "-vf", "scale=960:540", "-c:v", "libx264", "-crf", "24",
         "-preset", "fast", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)])


def cut_strips(src: Path, out_dir: Path, cut_times: list[float], fps_src: float,
               total_frames: int, rows_per_sheet: int = 15) -> list[Path]:
    tw, th = 280, 158
    cut_frames = [int(round(t * fps_src)) for t in cut_times]
    wanted = sorted({min(total_frames - 1, max(0, cf + o)) for cf in cut_frames for o in (-2, -1, 0, 1)})
    tmp = Path(tempfile.mkdtemp(prefix="cuts2fps_"))
    expr = "+".join(f"eq(n\\,{f})" for f in wanted)
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf",
         f"select='{expr}',scale={tw}:{th}", "-vsync", "0", str(tmp / "f_%04d.jpg")])
    fmap = {f: tmp / f"f_{i + 1:04d}.jpg" for i, f in enumerate(wanted)}
    sheets = []
    for part, i0 in enumerate(range(0, len(cut_frames), rows_per_sheet), start=1):
        chunk = cut_frames[i0:i0 + rows_per_sheet]
        img = Image.new("RGB", (tw * 4, th * len(chunk)), (10, 12, 16))
        d = ImageDraw.Draw(img)
        for r, cf in enumerate(chunk):
            for c, off in enumerate((-2, -1, 0, 1)):
                f = min(total_frames - 1, max(0, cf + off))
                img.paste(Image.open(fmap[f]), (c * tw, r * th))
                d.rectangle([c * tw, r * th, c * tw + 170, r * th + 18], fill=(0, 0, 0))
                d.text((c * tw + 4, r * th + 3), f"cut{i0 + r + 1:02d} {off:+d}f ({f / fps_src:.2f}s)",
                       fill=(255, 110, 110) if off in (-1, 0) else (240, 220, 110))
        path = out_dir / f"cuts_2fps_part{part}.jpg"
        img.save(path, quality=90)
        sheets.append(path)
    shutil.rmtree(tmp, ignore_errors=True)
    return sheets


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["clip", "film", "spot"])
    ap.add_argument("--input", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--page-seconds", type=float, default=24.0, help="film mode: seconds per 2fps page")
    ap.add_argument("--cut-times", default="", help="film mode: comma-separated cut times in seconds")
    ap.add_argument("--start", type=float, default=0.0, help="spot mode: window start (s)")
    ap.add_argument("--end", type=float, default=0.0, help="spot mode: window end (s)")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    duration, fps_src = probe(args.input)
    stem = args.input.stem
    outputs: list[Path] = []

    if args.mode == "clip":
        dur = min(duration, 10.0)
        sheet = args.out_dir / f"{stem}_2fps.jpg"
        grid_sheet(args.input, sheet, 0.0, dur, 2, 480, 270, 4)
        prx = args.out_dir / f"proxy_{stem}.mp4"
        proxy(args.input, prx, 0.0, duration)
        outputs += [sheet, prx]

    elif args.mode == "film":
        pages = max(1, math.ceil(duration / args.page_seconds))
        for p in range(pages):
            s = p * args.page_seconds
            d = min(args.page_seconds, duration - s)
            tag = f"p{p + 1:02d}_{int(s):03d}-{int(s + d):03d}s"
            sheet = args.out_dir / f"film_2fps_{tag}.jpg"
            grid_sheet(args.input, sheet, s, d, 2, 320, 180, 6)
            prx = args.out_dir / f"film_proxy_{tag}.mp4"
            proxy(args.input, prx, s, d)
            outputs += [sheet, prx]
        if args.cut_times.strip():
            cuts = [float(x) for x in args.cut_times.split(",") if x.strip()]
            outputs += cut_strips(args.input, args.out_dir, cuts, fps_src, int(round(duration * fps_src)))

    else:  # spot
        if args.end <= args.start:
            raise SystemExit("spot mode needs --end > --start")
        sheet = args.out_dir / f"spot_5fps_{args.start:.1f}-{args.end:.1f}s.jpg"
        grid_sheet(args.input, sheet, args.start, args.end - args.start, 5, 480, 270, 4)
        outputs.append(sheet)

    for o in outputs:
        print(f"{o}  ({o.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
