#!/usr/bin/env python3
"""Cut one or more spans from a media file. Lossless (-c copy) by default; use --accurate for frame-exact re-encode."""
from __future__ import annotations
import argparse, os, subprocess, sys

FFMPEG_BIN = os.environ.get("FFMPEG_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe")
FFPROBE_BIN = os.environ.get("FFPROBE_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffprobe.exe")


def to_seconds(t: str) -> float:
    """Accept '23.5', '1:23', '1:02:33'."""
    t = t.strip()
    if ":" not in t:
        return float(t)
    parts = t.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"bad time: {t}")


def run_ffmpeg(cmd: list[str], dry_run: bool) -> int:
    print(" ".join(cmd))
    if dry_run:
        return 0
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
    return proc.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Cut a clip or spans out of a file")
    ap.add_argument("input")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--start", help="cut from start (e.g. 1:20)")
    ap.add_argument("--end", help="cut to end")
    ap.add_argument("--duration", help="alternative to --end: cut for N seconds from --start")
    ap.add_argument("--segments", help="keep multiple spans, e.g. 0-1:00,1:30-2:00")
    ap.add_argument("--remove", help="drop one span, e.g. 1:00-1:30")
    ap.add_argument("--accurate", action="store_true", help="re-encode for frame-exact cut")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.input):
        print(f"not found: {args.input}", file=sys.stderr)
        return 1

    cmd = [FFMPEG_BIN, "-hide_banner", "-y", "-i", args.input]

    # Simple single-span
    if args.start or args.end or args.duration:
        cmd = [FFMPEG_BIN, "-hide_banner", "-y"]
        if args.start:
            cmd += ["-ss", args.start]
        cmd += ["-i", args.input]
        if args.end:
            cmd += ["-to", args.end]
        elif args.duration:
            cmd += ["-t", args.duration]
        if args.accurate:
            cmd += ["-c:v", "libx264", "-preset", "fast", "-crf", "20",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]
        else:
            cmd += ["-c", "copy", "-avoid_negative_ts", "make_zero"]
        cmd += [args.output]
        return run_ffmpeg(cmd, args.dry_run)

    print("cut.py supports --start/--end/--duration for single-span lossless or accurate cuts.")
    print("For multi-span or remove, plan a Python one-liner or call cut.py repeatedly.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
