#!/usr/bin/env python3
"""Resize / reshape / remux export for platforms."""
from __future__ import annotations
import argparse, os, subprocess, sys

FFMPEG_BIN = os.environ.get("FFMPEG_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe")


PLATFORM_PRESETS = {
    "reels":   {"aspect": "9:16",  "width": 1080, "fps": 30, "crf": 20},
    "tiktok":  {"aspect": "9:16",  "width": 1080, "fps": 30, "crf": 20},
    "shorts":  {"aspect": "9:16",  "width": 1080, "fps": 30, "crf": 21},
    "youtube": {"aspect": "16:9",  "width": 1920, "fps": 30, "crf": 18},
    "hd":      {"aspect": "16:9",  "width": 1280, "fps": 30, "crf": 21},
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Export / reshape a video")
    ap.add_argument("input")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--preset", choices=list(PLATFORM_PRESETS.keys()),
                    help="apply platform preset (resets aspect, width, fps, crf)")
    ap.add_argument("--aspect", choices=["9:16", "16:9", "1:1", "4:3", "3:4", "21:9"])
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--fps", type=int)
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--preset-speed", default="fast",
                    choices=["ultrafast", "veryfast", "faster", "fast", "medium", "slow"])
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--copy-video", action="store_true", help="don't re-encode video")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.preset:
        for k, v in PLATFORM_PRESETS[args.preset].items():
            if getattr(args, k) is None:
                setattr(args, k, v)

    if not os.path.isfile(args.input):
        print(f"not found: {args.input}", file=sys.stderr)
        return 1

    vf_parts: list[str] = []
    if args.aspect:
        # crop to aspect, then scale; avoid ffmpeg internal comma by using simple math
        aw, ah = args.aspect.split(":")
        # new_height = width * aspect_ratio, e.g. 9:16 -> h = w * 16/9
        # crop formula keeps same width, cuts height to aw/ah ratio
        vf_parts.append(f"crop=iw:floor(iw*{ah}/{aw}):0:(ih-floor(iw*{ah}/{aw}))/2")
    if args.width:
        vf_parts.append(f"scale={args.width}:-2")  # -2 keeps divisible-by-2
    if args.fps:
        vf_parts.append(f"fps={args.fps}")
    vf_parts.append("format=yuv420p")
    vf = ",".join(vf_parts)

    cmd = [FFMPEG_BIN, "-hide_banner", "-y", "-i", args.input]
    if not args.copy_video:
        cmd += ["-vf", vf, "-c:v", "libx264", "-preset", args.preset_speed,
                "-crf", str(args.crf)]
    else:
        cmd += ["-c:v", "copy"]

    if args.no_audio:
        cmd += ["-an"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "160k"]

    cmd += ["-movflags", "+faststart", args.output]

    print(" ".join(cmd))
    if args.dry_run:
        return 0
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
