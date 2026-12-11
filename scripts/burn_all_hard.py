"""全系列硬字幕烧录 v2:4 个一批并行(每路 -threads 6),临时名落盘后改名,防半成品。
样式(v2,2026-12-11 用户确认改小):白字、半透明黑底盒、中文22一行(全系列实测中文块≤35字)/英文15、MarginV=12;含CJK行为中文,否则英文。
"""
import glob, os, re, subprocess, sys

SUB = r"C:\Users\Administrator\zcode-temp\subtools"
OUT = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\Administrator\Desktop\材料\2026_12\Foundations of Data Science视频处理结果"
FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
ASSDIR = os.path.join(SUB, "burnass")
os.makedirs(ASSDIR, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HDR = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Bi,Microsoft YaHei,22,&H00FFFFFF,&H00FFFFFF,&H50000000,&H50000000,0,0,0,0,100,100,0,0,3,5,0,2,40,40,12,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

def ts2ms(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600000 + int(m) * 60000 + int(s.replace(",", ""))

def ms2ass(ms):
    cs = ms // 10
    return f"{cs // 360000}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d}.{cs % 100:02d}"

def srt_to_ass(srt_path, ass_path):
    txt = open(srt_path, encoding="utf-8-sig").read()
    body = []
    for blk in txt.strip().split("\n\n"):
        lines = blk.strip().split("\n")
        m = re.match(r"(\S+) --> (\S+)", lines[1])
        zh, en = [], []
        for l in lines[2:]:
            # 含 CJK 字符即中文行;否则(含希腊字母公式行)归英文
            if re.search(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]", l):
                zh.append(l.strip())
            else:
                en.append(l.strip())
        st, en_ = ts2ms(m.group(1)), ts2ms(m.group(2))
        zhs, eng = "".join(zh), " ".join(en).strip()
        if en_ <= 0 or (not zhs and not eng):
            continue
        t = zhs if eng == "" else zhs + r"{\fs15}" + ("\\N" if zhs else "") + eng
        body.append(f"Dialogue: 0,{ms2ass(st)},{ms2ass(en_)},Bi,,0,0,0,,{t}")
    open(ass_path, "w", encoding="utf-8-sig").write(HDR + "\n".join(body) + "\n")
    return len(body)

folders = sorted(f for f in os.listdir(OUT) if re.match(r"^\d\d - ", f))
if not folders:
    sys.exit(f"错误: {OUT} 下没有 'NN - ' 开头的讲次文件夹(每讲须含同名 mp4+srt)。\n"
             "若是新课程,请先按流程完成步骤 1-9 交付;非本技能产出的目录不适用本脚本。")
todo = []
for folder in folders:
    d = os.path.join(OUT, folder)
    srts = glob.glob(os.path.join(d, "*.srt"))
    if not srts:
        print(f"[{folder[:2]}] 跳过: 无 SRT", flush=True)
        continue
    srt = srts[0]
    base = os.path.basename(srt)[:-4]
    final = os.path.join(d, base + " (硬字幕).mp4")
    tmp = os.path.join(d, "_hard_tmp.mp4")
    if os.path.exists(final):
        # SRT 比成品新(审校改过字幕)则强制重烧,否则跳过
        if os.path.getmtime(srt) <= os.path.getmtime(final):
            print(f"skip (已是最新): {final}", flush=True)
            continue
        print(f"[{folder[:2]}] SRT 比成品新,强制重烧", flush=True)
    if os.path.exists(tmp):
        try:
            os.remove(tmp)
        except PermissionError:
            sys.exit(f"错误: {tmp} 被占用(可能上次烧录被 kill 后 ffmpeg 孤儿进程仍存活)。\n"
                     "先执行 taskkill /IM ffmpeg.exe /F 再重跑。")
    ass_path = os.path.join(ASSDIR, re.sub(r"[^A-Za-z0-9]", "_", folder) + ".ass")
    n = srt_to_ass(srt, ass_path)
    todo.append((folder, base, final, tmp, ass_path, n))

BATCH = 4
failures = 0
for i in range(0, len(todo), BATCH):
    batch = todo[i:i + BATCH]
    print(f"=== 批次 {i // BATCH + 1}: {[b[0][:2] for b in batch]} ===", flush=True)
    procs = []
    for folder, base, final, tmp, ass_path, n in batch:
        print(f"[{folder[:2]}] {n} events 开始", flush=True)
        p = subprocess.Popen([FF, "-y", "-loglevel", "error", "-i", os.path.join(OUT, folder, base + ".mp4"),
                              "-map", "0:v:0", "-map", "0:a:0", "-map", "0:a:1",
                              "-vf", "ass=" + os.path.basename(ass_path),
                              "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                              "-threads", "6",
                              "-c:a", "copy",
                              "-metadata:s:a:0", "language=chi",
                              "-metadata:s:a:0", "title=Chinese Dub (Yunjian)",
                              "-disposition:a:0", "default",
                              "-metadata:s:a:1", "language=eng",
                              "-metadata:s:a:1", "title=English Original",
                              "-disposition:a:1", "0",
                              tmp], cwd=ASSDIR)
        procs.append((folder, p, final, tmp))
    for folder, p, final, tmp in procs:
        p.wait()
        if p.returncode == 0:
            os.replace(tmp, final)
            print(f"[{folder[:2]}] 完成: {final}", flush=True)
        else:
            failures += 1
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            print(f"[{folder[:2]}] 失败 rc={p.returncode}", flush=True)
if failures:
    sys.exit(f"{failures} 讲烧录失败,请排查后重跑(已完成的讲会自动跳过)。")
print("ALL BURNED")
