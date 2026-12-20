#!/usr/bin/env python3
"""Join two or more clips with optional transition."""
from __future__ import annotations
import argparse, os, subprocess, sys, tempfile

FFMPEG_BIN = os.environ.get("FFMPEG_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe")

SUPPORTED_TRANSITIONS = {
    "none": "smash cut (no transition)",
    "fade": "cross fade (xfade fade)",
    "fadeblack": "闪黑 / fade to black (xfade fadeblack)",
    "fadewhite": "炫光 / fade to white (xfade fadewhite)",
    "dissolve": "溶解 / dissolve",
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Join clips with optional transition")
    ap.add_argument("inputs", nargs="+", help="2+ input files")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--copy", action="store_true", help="lossless concat, no transition")
    ap.add_argument("--transition", default="none", choices=list(SUPPORTED_TRANSITIONS.keys()),
                    help="transition between clips")
    ap.add_argument("--dur", type=float, default=0.5, help="transition duration in seconds")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--crf", type=int, default=20)
    ap.add_argument("--preset", default="fast")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    for p in args.inputs:
        if not os.path.isfile(p):
            print(f"not found: {p}", file=sys.stderr)
            return 1

    # Smash cut: concat demuxer, lossless
    if args.copy and args.transition == "none":
        tf = tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8")
        for p in args.inputs:
            tf.write(f"file '{os.path.abspath(p).replace(chr(92), '/')}'\n")
        tf.close()
        cmd = [FFMPEG_BIN, "-hide_banner", "-y",
               "-f", "concat", "-safe", "0", "-i", tf.name,
               "-c", "copy", "-movflags", "+faststart", args.output]
        print(" ".join(cmd))
        if args.dry_run:
            return 0
        proc = subprocess.run(cmd, capture_output=True, text=True)
        os.unlink(tf.name)
        if proc.returncode != 0:
            print(proc.stderr, file=sys.stderr)
        return proc.returncode

    # xfade pipeline (2 clips only for simplicity)
    if len(args.inputs) < 2:
        print("need at least 2 inputs for transition", file=sys.stderr)
        return 1
    if len(args.inputs) > 2:
        print("note: xfade supports 2 clips per invocation; chain multiple join.py calls for more", file=sys.stderr)

    t_map = {"fade": "fade", "fadeblack": "fadeblack", "fadewhite": "fadewhite", "dissolve": "fade"}
    t_name = t_map.get(args.transition, "fadeblack")
    dur = args.dur
    cmd = [FFMPEG_BIN, "-hide_banner", "-y",
           "-i", args.inputs[0], "-i", args.inputs[1],
           "-filter_complex",
           f"[0:v]fps={args.fps},format=yuv420p[v0];"
           f"[1:v]fps={args.fps},format=yuv420p[v1];"
           f"[v0][v1]xfade=transition={t_name}:duration={dur}:offset=0[v];"
           f"[0:a][1:a]acrossfade=d={dur}:c1=tri:c2=tri[a]",
           "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", args.preset, "-crf", str(args.crf),
           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
           args.output]
    print(" ".join(cmd))
    if args.dry_run:
        return 0
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
