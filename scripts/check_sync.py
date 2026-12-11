"""同步审计 v4:逐句检测配音实际起声 vs 真实时间槽的漂移。
输入: <workdir>/dub_slots.txt(gen_dub.py v4 导出)+ <workdir>/dub_full.m4a
用法: python -I check_sync.py <workdir> <视频秒数>   (两参数必填)
"""
import os, subprocess, sys, wave
import numpy as np

if len(sys.argv) < 3:
    sys.exit("用法: python -I check_sync.py <workdir> <视频秒数>\n"
             "视频秒数必须实测传入(ffmpeg -i),漏传会按错误基准审计。")
BASE = sys.argv[1]
VID_DUR = float(sys.argv[2])
FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
M4A = os.path.join(BASE, "dub_full.m4a")
SLOTS = os.path.join(BASE, "dub_slots.txt")
TMP = os.path.join(BASE, "dub_check.wav")
SR = 16000
HOP = 0.05

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

rows = []
with open(SLOTS, encoding="utf-8") as f:
    next(f)
    for line in f:
        line = line.strip()
        if not line:
            continue
        cs, dur, ss, sl, txt = line.split("|", 4)
        rows.append((float(cs), float(dur), float(ss), float(sl), txt))
if not rows:
    sys.exit(f"错误: {SLOTS} 无有效句子行(检查 gen_dub.py 是否正常完成)。")
print(f"句子数: {len(rows)}")

subprocess.run([FF, "-y", "-loglevel", "error", "-i", M4A, "-ar", str(SR), "-ac", "1", TMP], check=True)
with wave.open(TMP, "rb") as w:
    n = w.getnframes()
    audio = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32)
dur = n / SR
print(f"配音轨时长 {dur:.2f}s | 视频 {VID_DUR:.2f}s | 偏差 {dur - VID_DUR:+.2f}s")

hop_n = int(SR * HOP)
nfr = len(audio) // hop_n
rms = np.sqrt((audio[:nfr * hop_n].reshape(nfr, hop_n) ** 2).mean(axis=1))
TH = max(300.0, 0.03 * float(rms.max()))

def rms_at(t0, t1):
    a, b = max(0, int(t0 / HOP)), min(nfr, int(t1 / HOP))
    return float(rms[a:b].max()) if b > a else 0.0

# 1) 槽位漂移:clip_start - slot_start
drifts = [(cs - ss, i) for i, (cs, dur, ss, sl, t) in enumerate(rows)]
drifts.sort(reverse=True)
on_time = sum(1 for d, _ in drifts if d <= 0.15)
print(f"\n准时起声(≤0.15s): {on_time}/{len(rows)}")
print(f"漂移最大 5 句: {[(round(d, 2), i) for d, i in drifts[:5]]}")
over2 = [(i, round(d, 2)) for d, i in drifts if d > 2.0]
print(f"漂移 >2s 的句子: {len(over2)} {over2[:10]}")

# 2) 起声验证:每句 clip_start 处应有语音
fail_onset = []
for i, (cs, dur, ss, sl, t) in enumerate(rows):
    if rms_at(cs + 0.02, cs + 0.9) < TH:
        fail_onset.append((i, round(cs, 1)))
print(f"起声验证: {len(rows) - len(fail_onset)}/{len(rows)} 通过", end="")
print("" if not fail_onset else f" | 未起声: {fail_onset[:10]}")

# 3) 溢出串扰:clip 结束超出下一句 clip_start(前一句尾部压到后一句头上)
overflow = []
for i in range(len(rows) - 1):
    cs, dur, *_ = rows[i]
    nxt = rows[i + 1][0]
    if cs + dur > nxt + 0.05:
        overflow.append((i, round(cs + dur - nxt, 2)))
print(f"尾部溢出串扰: {len(overflow)} 处", overflow[:10] if overflow else "")

# 4) 尾部:最后一句结束后应静音,且不晚于视频结束
last_end = max(cs + dur for cs, dur, _ss, _sl, _t in rows)
after = rms[int((last_end + 0.1) / HOP):]
tail_ok = (len(after) == 0 or float(after.max()) < TH) and last_end <= VID_DUR
print(f"最后一句结束: {last_end:.2f}s(视频 {VID_DUR:.2f}s)| 其后静音: {'✓' if tail_ok else '✗ 最大RMS ' + (f'{float(after.max()):.0f}' if len(after) else '0')}")

ok = (not fail_onset) and len(over2) == 0 and tail_ok
print("\n==> 配音↔字幕同步审计:", "PASS ✓" if ok else "FAIL ✗(见上)")
