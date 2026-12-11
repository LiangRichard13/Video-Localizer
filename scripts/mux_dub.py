"""封装成品视频:双音轨(中文配音默认 + 英文原声)+ 内嵌双语软字幕。
用法: mux_dub.py <原视频> <dub.m4a> <双语.srt> <成品.mp4>
音轨标题纯 ASCII(中文标题在播放器音轨菜单乱码);字幕轨标题中文安全(脚本内中文经 python 传参)。
"""
import os, subprocess, sys

if len(sys.argv) < 5:
    sys.exit("用法: python -I mux_dub.py <原视频> <dub.m4a> <双语.srt> <成品.mp4>")
FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
VIDEO, M4A, SRT, OUT = sys.argv[1:5]
for p, tag in ((VIDEO, "原视频"), (M4A, "配音 m4a"), (SRT, "字幕 SRT")):
    if not os.path.exists(p):
        sys.exit(f"错误: {tag}不存在: {p}")

cmd = [
    FF, "-y", "-loglevel", "error",
    "-i", VIDEO, "-i", M4A, "-i", SRT,
    "-map", "0:v:0", "-map", "1:a:0", "-map", "0:a:0", "-map", "2:0",
    "-c:v", "copy", "-c:a:0", "copy", "-c:a:1", "copy", "-c:s", "mov_text",
    "-metadata:s:a:0", "language=chi",
    "-metadata:s:a:0", "title=Chinese Dub (Yunjian)",
    "-disposition:a:0", "default",
    "-metadata:s:a:1", "language=eng",
    "-metadata:s:a:1", "title=English Original",
    "-disposition:a:1", "0",
    "-metadata:s:s:0", "language=chi",
    "-metadata:s:s:0", "title=中英双语",
    "-disposition:s:0", "default",
    "-movflags", "+faststart",
    OUT,
]
subprocess.run(cmd, check=True)
print("muxed:", OUT)
