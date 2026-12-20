#!/usr/bin/env python3
"""Probe one or more media files via ffprobe and print a compact summary."""
from __future__ import annotations
import argparse, json, os, subprocess, sys

FFMPEG_BIN = os.environ.get("FFMPEG_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe")
FFPROBE_BIN = os.environ.get("FFPROBE_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffprobe.exe")


def run_probe(path: str) -> dict:
    cmd = [
        FFPROBE_BIN, "-v", "error",
        "-show_entries", "format=duration,size,bit_rate,format_name:stream=index,codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,sample_rate,channels,channel_layout,bit_rate",
        "-of", "json", path,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def humanize(p: dict, path: str) -> dict:
    fmt = p.get("format", {})
    out = {"file": os.path.basename(path)}
    out["duration_s"] = round(float(fmt.get("duration", 0)), 3)
    br = fmt.get("bit_rate")
    if br:
        out["bit_rate_kbps"] = round(int(br) / 1000)
    streams = p.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"), None)
    if video:
        out["video"] = {
            "codec": video.get("codec_name"),
            "resolution": f"{video.get('width')}x{video.get('height')}",
            "r_frame_rate": video.get("r_frame_rate"),
        }
    if audio:
        out["audio"] = {
            "codec": audio.get("codec_name"),
            "sample_rate": audio.get("sample_rate"),
            "channels": audio.get("channels"),
            "layout": audio.get("channel_layout"),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Probe media files")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--json", action="store_true", help="print raw ffprobe JSON")
    args = ap.parse_args()

    for path in args.files:
        if not os.path.isfile(path):
            print(f"[probe] not found: {path}", file=sys.stderr)
            return 1
        try:
            p = run_probe(path)
        except RuntimeError as e:
            print(f"[probe] {e}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(p, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(humanize(p, path), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
