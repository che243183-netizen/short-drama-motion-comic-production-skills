#!/usr/bin/env python3
"""批量精剪：按场次表切分 → 闪黑/炫光转场 → 升规格 → 输出成片。

用法：python batch_finecut.py --input 粗剪后.mp4 --output final.mp4 --scenes scenes.json

scenes.json 格式：
[
  {"start": "0", "end": "80.0", "label": "家中对话"},
  {"start": "79.5", "end": "108.0", "label": "银行办事"},
  {"start": "107.5", "end": "116.5", "label": "办公室交接"}
]
场次重叠 0.5s 用于转场叠加，避免转场点两边画面跳切。

关键设计：
- 所有转场合并到 **一次** join_with_xfade 调用里
- 前 N-2 次 xfade 用 fadeblack 0.1s（中间闪黑）
- 最后 1 次 xfade 用 fadewhite 0.3s（结尾炫光）
- 这样避免了单独 tail fadewhite 步骤的同文件两次 -i 导致时长翻倍的 bug
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, tempfile, shutil

FFMPEG_BIN = os.environ.get("FFMPEG_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe")
FFPROBE_BIN = os.environ.get("FFPROBE_BIN", r"C:\Users\Administrator\ffmpeg\bin\ffprobe.exe")


def to_sec(t: str | float) -> float:
    if isinstance(t, (int, float)):
        return float(t)
    t = str(t).strip()
    if ":" not in t:
        return float(t)
    parts = t.split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"bad time: {t}")


def run(cmd: list[str], dry_run: bool = False, label: str = "") -> int:
    print(f"  [ffmpeg] {' '.join(cmd)}")
    if dry_run:
        return 0
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
    return proc.returncode


def probe_dur(path: str, fallback: float | None = None) -> float:
    if not os.path.isfile(path):
        if fallback is not None:
            return fallback
        raise FileNotFoundError(f"probe_dur: {path} not found")
    cmd = [FFPROBE_BIN, "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", path]
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode != 0:
        if fallback is not None:
            return fallback
        raise RuntimeError(f"probe_dur failed for {path}: {out.stderr}")
    return float(out.stdout.strip())


def cut_lossless(src: str, start: float, end: float, out: str, dry_run: bool = False) -> None:
    cmd = [FFMPEG_BIN, "-hide_banner", "-y",
           "-ss", f"{start:.3f}", "-i", src,
           "-to", f"{end:.3f}",
           "-c", "copy", "-avoid_negative_ts", "make_zero",
           "-movflags", "+faststart",
           out]
    run(cmd, dry_run, "cut_lossless")


def join_with_xfade(clips: list[str], out: str,
                    transitions: list[str],
                    durs: list[float],
                    fps: int = 30, crf: int = 20, preset: str = "fast",
                    expected_durations: list[float] | None = None,
                    dry_run: bool = False) -> None:
    """Join N clips with xfade transitions.

    transitions: 长度 N-1，每对 clip 之间的转场类型
    durs:        长度 N-1，每对转场时长（秒）
    """
    n = len(clips)
    if n == 1:
        shutil.copy(clips[0], out)
        return
    assert len(transitions) == n - 1, f"need {n-1} transitions, got {len(transitions)}"
    assert len(durs) == n - 1, f"need {n-1} durs, got {len(durs)}"

    expected_durations = expected_durations or [0.0] * n
    inputs: list[str] = []
    for c in clips:
        inputs += ["-i", c]

    filters: list[str] = []
    for i in range(n):
        filters.append(f"[{i}:v]fps={fps},format=yuv420p[v{i}]")
        filters.append(f"[{i}:a]aresample=48000[a{i}]")

    # 每次 xfade 用各自的 dur 算 offset
    offsets: list[float] = []
    cumulative = 0.0
    for i in range(n - 1):
        d = probe_dur(clips[i], fallback=expected_durations[i])
        offsets.append(cumulative + d - durs[i])
        cumulative += d - durs[i]

    # pad 链：每次 xfade 用上一次的输出和下一个输入
    prev_v = "v0"
    prev_a = "a0"
    for i in range(n - 1):
        next_v = f"v{i+1}"
        next_a = f"a{i+1}"
        out_v = f"o{prev_v}_{i}"  # 避免和原始 v{i} 冲突
        out_a = f"o{prev_a}_{i}"
        tr = transitions[i]
        dr = durs[i]
        off = offsets[i]
        filters.append(
            f"[{prev_v}][{next_v}]xfade=transition={tr}:duration={dr}:offset={off}[{out_v}]")
        filters.append(
            f"[{prev_a}][{next_a}]acrossfade=d={dr}:c1=tri:c2=tri[{out_a}]")
        prev_v = out_v
        prev_a = out_a

    final_v = prev_v
    final_a = prev_a
    filtergraph = ";".join(filters)
    cmd = [FFMPEG_BIN, "-hide_banner", "-y"] + inputs + [
        "-filter_complex", filtergraph,
        "-map", f"[{final_v}]", "-map", f"[{final_a}]",
        "-c:v", "libx264", "-preset", preset, "-crf", str(crf),
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        out,
    ]
    run(cmd, dry_run, "xfade")


def export_to_reels(src: str, out: str, dry_run: bool = False) -> None:
    """升规格到 1080×1920 / 30fps / H.264 / AAC stereo（参考精剪后.mp4 规格）。"""
    cmd = [FFMPEG_BIN, "-hide_banner", "-y", "-i", src,
           "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p",
           "-c:v", "libx264", "-preset", "fast", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart",
           out]
    run(cmd, dry_run, "export_reels")


def main() -> int:
    ap = argparse.ArgumentParser(description="Batch fine cut")
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--scenes", required=True, help="JSON scenes table")
    ap.add_argument("--transition", default="fadeblack",
                    help="中间转场类型 (fadeblack|fade|fadewhite|dissolve)")
    ap.add_argument("--trans-dur", type=float, default=0.1, help="中间转场时长秒")
    ap.add_argument("--tail", default="fadewhite", help="结尾转场类型")
    ap.add_argument("--tail-dur", type=float, default=0.3, help="结尾转场时长秒")
    ap.add_argument("--skip-export", action="store_true", help="不升规格")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not os.path.isfile(args.input):
        print(f"input not found: {args.input}", file=sys.stderr)
        return 1
    if not os.path.isfile(args.scenes):
        print(f"scenes not found: {args.scenes}", file=sys.stderr)
        return 1

    scenes_raw = json.load(open(args.scenes, encoding="utf-8"))
    scenes = [(to_sec(s["start"]), to_sec(s["end"]), s.get("label", f"scene{i}"))
              for i, s in enumerate(scenes_raw)]
    print(f"Scenes: {len(scenes)}")
    for i, (s, e, l) in enumerate(scenes):
        print(f"  {i+1}. {l}: {s:.1f}s → {e:.1f}s ({e-s:.1f}s)")

    tmp = tempfile.mkdtemp(prefix="finecut_")
    print(f"Temp dir: {tmp}")

    # 1) Cut each scene (lossless)
    clips: list[str] = []
    for i, (s, e, label) in enumerate(scenes):
        out = os.path.join(tmp, f"clip_{i:02d}_{label}.mp4")
        clips.append(out)
        print(f"\n[1] Cut scene {i+1}: {s:.1f} → {e:.1f}")
        cut_lossless(args.input, s, e, out, args.dry_run)

    expected_durations = [e - s for (s, e, _) in scenes]

    # 2) 构建转场表：前 N-2 次用中间转场，最后 1 次用结尾转场
    n = len(clips)
    transitions: list[str] = []
    durs: list[float] = []
    for i in range(n - 2):
        transitions.append(args.transition)
        durs.append(args.trans_dur)
    # 最后一次转场（结尾炫光）
    transitions.append(args.tail)
    durs.append(args.tail_dur)

    # 预期总时长 = sum(clip_durs) - sum(durs)
    expected_total = sum(expected_durations) - sum(durs)
    joined = os.path.join(tmp, "joined.mp4")

    print(f"\n[2] Join {n} clips...")
    for i, (tr, dr) in enumerate(zip(transitions, durs)):
        label = "结尾炫光" if i == n - 2 else f"闪黑 {i+1}"
        print(f"    xfade {i+1}: {tr} {dr}s ({label})")
    print(f"    Expected joined total ≈ {expected_total:.1f}s")

    join_with_xfade(clips, joined, transitions, durs,
                    expected_durations=expected_durations, dry_run=args.dry_run)

    # 3) Export to Reels preset (含升规格 1080×1920)
    if args.skip_export:
        shutil.copy(joined, args.output)
    else:
        print(f"\n[3] Export to Reels preset (1080x1920)...")
        export_to_reels(joined, args.output, args.dry_run)

    print(f"\n✅ Output: {args.output}")
    if not args.dry_run and os.path.isfile(args.output):
        size_mb = os.path.getsize(args.output) / 1024 / 1024
        print(f"   Size: {size_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
