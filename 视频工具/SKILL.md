---
name: 视频工具
description: 视频工具。Cut, probe, join, export videos with local FFmpeg. Lossless first, accurate when needed. Use whenever the user asks to cut, trim, join, probe, remux, remux-to-HLS, or export for platforms (Reels, TikTok, Shorts, YouTube, mp4/HLS) — any mp4/mov/wav/m4a footage. Needs FFmpeg 6.1+ and Python 3.10+.
---

# ffmpeg 轻量工具包

本机已装 ffmpeg 6.1.1 和 Python 3.10，路径固定为：

- FFmpeg：`C:\Users\Administrator\ffmpeg\bin\ffmpeg.exe` 和 `ffprobe.exe`
- Python：`C:\Users\Administrator\python310\python.exe`

当前 shell 的 PATH 未刷新时用完整路径调用即可。所有命令都通过本目录下的脚本执行，不直接敲裸 ffmpeg。

## 脚本路由

| 用户说 | 运行 |
|--------|------|
| "cut 1:20 to 2:05"、"trim first 10s" | `scripts/cut.py input.mp4 --start 1:20 --end 2:05` |
| "keep only these spans"、"drop the middle" | `scripts/cut.py in.mp4 --segments 0-1:00,1:30-2:00` (`--remove 1:00-1:30`) |
| "join them"、"smash cut" | `scripts/join.py a.mp4 b.mp4 --copy` |
| "add fade"、"transition black" | `scripts/join.py a.mp4 b.mp4 --transition fadeblack --dur 0.1` |
| "what's in the file"、"duration/codecs" | `scripts/probe.py input.mp4` |
| "export 9:16 vertical"、"Reel/TikTok/Short" | `scripts/export.py in.mp4 --aspect 9:16 --width 1080 --preset reels` |
| "export for YouTube" | `scripts/export.py in.mp4 --preset youtube` |
| "change fps"、"to 30fps" | `scripts/export.py in.mp4 --fps 30` |
| "to 1080p" | `scripts/export.py in.mp4 --width 1920 --height 1080` |
| "mute it"、"drop audio" | `scripts/export.py in.mp4 --no-audio` |
| "extrack audio to wav" | `scripts/cut.py input.mp4 --start 0 --end 99999 -o out.wav` |

## 设计原则

**无损优先**。能 `-c copy` 就不重编码。切点按 keyframe 对齐，精确到帧时用 `--accurate` 走重编码。

时长格式：秒 `23.5`，mm:ss `1:20`，hh:mm:ss `1:02:30` 都认。

## 报告格式

```
Done: final.mp4 — 59.98s, 1080x1920, 30 fps, H.264, AAC stereo
Steps: cut 0:12-1:12 (lossless) -> join 3 clips (fadeblack 0.1s) -> export reels
Notes: source was 720x1280 / 24fps, upscaled; output -14 LUFS
```

## 已知坑（精简版）

- `-c copy` 的切起点会吸附到 keyframe，差 0.3–1s 正常；精确帧用 `--accurate`
- VFR 视频重编码后会变 CFR，时长漂移
- AAC 原始时长比看到的短 ~21ms（priming），精确输出加 `--accurate`
- TikTok/Reels 底部安全区约 150px，加字幕别放那
- 闪黑转场建议 0.08–0.12s（2–4 帧），不要超过 0.15s

完整 ffmpeg-skill 原仓库（含 caption、overlay、color、loudness、scenes、sync 等 68 个脚本）：
https://github.com/kajisho5/ffmpeg-skill  —— 网络好时再装完整版。
