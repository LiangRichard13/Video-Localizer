"""全 9 讲硬字幕版系统抽帧验证:每讲 20%/50%/80% 三点,select+showinfo 精确抽帧,
并打印每点的 SRT 预测字幕供人工比对。"""
import os, re, subprocess, sys

FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
OUT = r"C:\Users\Administrator\Desktop\材料\2026_12\Foundations of Data Science视频处理结果"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
CJK = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")

def dur(p):
    r = subprocess.run([FF, "-i", p], capture_output=True, text=True, errors="replace")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))

for i, d in enumerate(sorted(x for x in os.listdir(OUT) if re.match(r"^\d\d - ", x)), 1):
    dd = os.path.join(OUT, d)
    srt = [f for f in os.listdir(dd) if f.endswith(".srt")][0]
    hard = os.path.join(dd, srt[:-4] + " (硬字幕).mp4")
    D = dur(hard)
    txt = open(os.path.join(dd, srt), encoding="utf-8-sig").read()
    evs = []
    for blk in txt.strip().split("\n\n"):
        lines = blk.strip().split("\n")
        m = re.match(r"(\S+) --> (\S+)", lines[1])
        zh = "".join(l.strip() for l in lines[2:] if CJK.search(l))
        en = " ".join(l.strip() for l in lines[2:] if not CJK.search(l))
        h, mi, s = m.group(1).split(":")
        a = int(h) * 3600 + int(mi) * 60 + float(s.replace(",", "."))
        h, mi, s = m.group(2).split(":")
        b = int(h) * 3600 + int(mi) * 60 + float(s.replace(",", "."))
        evs.append((a, b, zh, en))
    for tag, frac in (("a", 0.20), ("b", 0.50), ("c", 0.80)):
        t = int(D * frac)
        ev = [e for e in evs if e[0] <= t < e[1]]
        if ev:
            pred = f"[{ev[0][0]:.1f}-{ev[0][1]:.1f}] {ev[0][2][:30]} ⧸ {ev[0][3][:45]}"
        else:
            pred = "(事件间隙,应无字幕)"
        png = os.path.join(OUT, f"v{i:02d}_{tag}.png")
        vf = f"select='between(pts,{t}/TB,{t + 0.06}/TB)',showinfo"
        r = subprocess.run([FF, "-y", "-loglevel", "info", "-i", hard, "-vf", vf,
                            "-vsync", "0", "-frames:v", "1", "-update", "1", png],
                           capture_output=True, text=True, errors="replace")
        pts = re.findall(r"pts_time:([0-9.]+)", r.stderr)
        print(f"L{i} {tag} t={t}s pts={pts[-1] if pts else '?'} | 预测: {pred}", flush=True)
print("FRAMES DONE")
