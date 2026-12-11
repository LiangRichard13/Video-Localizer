"""中文配音 v4:句组→句子;槽位按“句子所覆盖单元的真实时间”插值(跟随讲者原声节奏,
与字幕块同源同构);超槽句子 TTS 加速(≤45%)+ atempo 压缩(≤1.4x),落位锚定槽起点(级联有界)。
产出: <BASE>/dub_clips/、dub_full.m4a、dub_slots.txt(slots 在 m4a 成功后写,不会错配)
用法: python -I gen_dub.py <workdir>   (workdir 必填;漏传会拿到错讲的数据)
恢复: dub_clips/ 里已有的 mp3 会按文本指纹复用,TTS 中断重跑只合成缺的句子。
"""
import asyncio, glob, hashlib, os, re, subprocess, sys, wave

if len(sys.argv) < 2:
    sys.exit("用法: python -I gen_dub.py <workdir>\n漏传 workdir 会静默用到别的讲的数据,必须显式指定。")
BASE = sys.argv[1]
if not os.path.isfile(os.path.join(BASE, "units.txt")):
    sys.exit(f"错误: {BASE}\\units.txt 不存在。")
FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
CLIPS = os.path.join(BASE, "dub_clips")
OUT_M4A = os.path.join(BASE, "dub_full.m4a")
SLOTS = os.path.join(BASE, "dub_slots.txt")

VOICE = "zh-CN-YunjianNeural"   # 用户选定:云健
SR = 48000
MAX_WORKERS = 6
FAST_CAP = 45                   # TTS 加速上限(%)
ATEMPO_CAP = 1.4                # atempo 压缩上限(倍速)
MAX_UNITS, MAX_CHARS = 6, 170   # 语音组大小上限

def ts2sec(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

# 1) 时间轴 + 朗读文本
units = {}
with open(os.path.join(BASE, "units.txt"), encoding="utf-8") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if line:
            try:
                idx, st, en, _t = line.split("|", 3)
            except ValueError:
                sys.exit(f"错误: units.txt 第 {ln} 行格式不对(应为 '编号|起|止|英文'): {line[:40]}")
            i = int(idx)
            if i in units:
                sys.exit(f"错误: units.txt 编号 {i} 重复(时间轴损坏),先修复再跑。")
            units[i] = (ts2sec(st), ts2sec(en))

dub = {}
for p in sorted(glob.glob(os.path.join(BASE, "dub_p*.txt"))):
    with open(p, encoding="utf-8-sig") as f:
        for ln, line in enumerate(f, 1):
            line = line.strip()
            if line:
                try:
                    idx, txt = line.split("|", 1)
                except ValueError:
                    sys.exit(f"错误: {os.path.basename(p)} 第 {ln} 行格式不对(应为 '编号|文本'): {line[:40]}")
                i = int(idx)
                if i in dub:
                    sys.exit(f"错误: {os.path.basename(p)} 编号 {i} 重复(子代理区间重叠)。先修复再跑。")
                dub[i] = txt.strip()

missing = sorted(set(units) - set(dub))
if missing:
    print(f"错误!朗读文本缺失单元:{missing[:15]}")
    sys.exit(1)

def speakable(t):
    return t.replace("ε", "伊普西隆").replace("δ", "德尔塔").replace("0-1", "0、1")

texts = {i: speakable(dub[i]) for i in units}

# 2) 分组(按中文句号闭合),记录每个单元在合并文本中的字符区间
groups = []   # (first, last, merged, spans=[(u, o0, o1, t0, t1)])
buf_ids, buf_parts = [], []
for i in sorted(units):
    t = texts[i].strip()
    buf_ids.append(i)
    buf_parts.append((i, t))
    merged = "".join(p for _u, p in buf_parts)
    if merged.endswith(("。", "!", "?")) or len(buf_ids) >= MAX_UNITS or len(merged) >= MAX_CHARS:
        spans, off = [], 0
        for u, p in buf_parts:
            spans.append((u, off, off + len(p), units[u][0], units[u][1]))
            off += len(p)
        groups.append((buf_ids[0], buf_ids[-1], merged, spans))
        buf_ids, buf_parts = [], []
if buf_parts:
    spans, off = [], 0
    for u, p in buf_parts:
        spans.append((u, off, off + len(p), units[u][0], units[u][1]))
        off += len(p)
    groups.append((buf_ids[0], buf_ids[-1], "".join(p for _u, p in buf_parts), spans))
print(f"单元 {len(units)} -> 语音组 {len(groups)}")

# 3) 句子切分 + 真实时间槽(句子字符区间 → 单元时间线性插值)
SENT_RE = re.compile(r"[^。!?]*[。!?]|[^。!?]+$")
sentences = []   # [slot_start, slot_len, text]
for _first, _last, merged, spans in groups:
    for m in SENT_RE.finditer(merged):
        sj, ej = m.start(), m.end()
        txt = merged[sj:ej].strip()
        if not txt:
            continue

        def time_at(pos):
            for u, o0, o1, t0, t1 in spans:
                if pos < o1:
                    frac = (pos - o0) / (o1 - o0) if o1 > o0 else 0.0
                    return t0 + frac * (t1 - t0)
            return spans[-1][4]

        ss = time_at(sj)
        ee = time_at(ej)
        sentences.append([ss, max(ee - ss, 0.3), txt])
print(f"句子 {len(sentences)}")

os.makedirs(CLIPS, exist_ok=True)

# 4) 逐句 TTS
import edge_tts

async def synth(sid, text, rate, fp):
    mp3 = os.path.join(CLIPS, f"s{sid:04d}_{rate.replace('+', 'p').replace('-', 'm')}_{fp}.mp3")
    for attempt in range(3):
        try:
            c = edge_tts.Communicate(text, VOICE, rate=rate)
            await c.save(mp3)
            if os.path.getsize(mp3) > 300:
                return mp3
        except Exception:
            if attempt == 2:
                raise
            await asyncio.sleep(1.5)
    raise RuntimeError(f"sentence {sid} TTS 失败")

async def synth_all(jobs):
    sem = asyncio.Semaphore(MAX_WORKERS)
    async def one(j):
        sid, text, rate, fp = j
        async with sem:
            return await synth(sid, text, rate, fp)
    return await asyncio.gather(*[one(j) for j in jobs])

def to_wav(mp3):
    wav = mp3[:-4] + ".wav"
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", mp3,
                    "-ar", str(SR), "-ac", "1", wav], check=True)
    with wave.open(wav, "rb") as w:
        return wav, w.getnframes() / w.getframerate()

def fp_of(text, rate):
    # 文本指纹:断点重跑时,文本未变的旧 clip 直接复用(按内容不按位置)
    return hashlib.md5((rate + "|" + text).encode("utf-8")).hexdigest()[:8]

def reusable(sid, text, rate):
    fp = fp_of(text, rate)
    mp3 = os.path.join(CLIPS, f"s{sid:04d}_{rate.replace('+', 'p').replace('-', 'm')}_{fp}.mp3")
    if os.path.exists(mp3) and os.path.getsize(mp3) > 300:
        return mp3, fp
    return None, fp

# 两轮:默认语速 -> 超出时间槽的句子加速
chosen = {}
jobs1 = []
fp1 = {}
for i, s in enumerate(sentences):
    if not s[2]:
        continue
    mp3, fp = reusable(i, s[2], "+0%")
    fp1[i] = fp
    if mp3:
        chosen[i] = ["+0%", mp3, None]      # dur 在 to_wav 时补
    else:
        jobs1.append((i, s[2], "+0%", fp))
if jobs1:
    print(f"第一轮合成:{len(jobs1)} 句(另复用 {len(chosen)} 句旧 clip)", flush=True)
    files = asyncio.run(synth_all(jobs1))
    for (sid, _t, _r, _fp), mp3 in zip(jobs1, files):
        chosen[sid] = ["+0%", mp3, None]
else:
    print("第一轮:全部命中已有 clip,零合成", flush=True)
tot = 0.0
for sid in list(chosen):
    rate, wav, dur = chosen[sid]
    if dur is None:
        wav, dur = to_wav(wav)
        chosen[sid] = [rate, wav, dur]
    tot += chosen[sid][2]
print(f"第一轮合成:{len(chosen)} 句,总语音 {tot:.0f}s")

jobs2 = []
for sid, (st, sl, _t) in enumerate(sentences):
    if sid in chosen and chosen[sid][2] > sl:
        pct = min(FAST_CAP, int((chosen[sid][2] / sl - 1) * 100) + 3)
        mp3, fp = reusable(sid, sentences[sid][2], f"+{pct}%")
        if mp3:
            chosen[sid] = [f"+{pct}%", mp3, None]
        else:
            jobs2.append((sid, sentences[sid][2], f"+{pct}%", fp))
if jobs2:
    print(f"第二轮拟合 {len(jobs2)} 句(超出时间槽,加速)", flush=True)
    files2 = asyncio.run(synth_all(jobs2))
    for (sid, _t, rate, _fp), mp3 in zip(jobs2, files2):
        chosen[sid] = [rate, mp3, None]
    for sid in list(chosen):
        rate, wav, dur = chosen[sid]
        if dur is None:
            wav, dur = to_wav(wav)
            chosen[sid] = [rate, wav, dur]

# 5) 落位:锚定槽起点;仍超槽的用 atempo 压缩(≤1.4x);残余级联有界
placement = []   # (clip_start, dur, slot_start, slot_len, wav, text)
prev_end = 0.0
n_atempo, n_push = 0, 0
for sid, (st, sl, txt) in enumerate(sentences):
    if sid not in chosen:
        continue
    rate, wav, dur = chosen[sid]
    if dur > sl:                                   # atempo 最后压缩
        tempo = min(ATEMPO_CAP, dur / sl)
        if tempo > 1.02:
            fitted = os.path.join(CLIPS, f"s{sid:04d}_fit.wav")
            subprocess.run([FF, "-y", "-loglevel", "error", "-i", wav,
                            "-filter:a", f"atempo={tempo:.4f}", "-ar", str(SR), "-ac", "1", fitted], check=True)
            wav = fitted
            dur = dur / tempo
            n_atempo += 1
    start = max(st, prev_end + 0.08)
    if start > st + 0.15:
        n_push += 1
    placement.append((start, dur, st, sl, wav, txt))
    prev_end = start + dur
print(f"落位:atempo 压缩 {n_atempo} 句 | 被挤后 {n_push} 句")

# 6) 拼装 + AAC + 槽位导出(slots 最后写:m4a 成功后才有 slots,杜绝"新槽位+旧配音"错配)
import numpy as np
total_sec = max(e for _s, e in units.values()) + 2.0
buf = np.zeros(int(total_sec * SR), dtype=np.int32)   # int32 累加防叠削波

for start, dur, _st, _sl, wav, _txt in placement:
    with wave.open(wav, "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    pos = int(start * SR)
    if pos + len(data) > len(buf):
        data = data[:len(buf) - pos]
    buf[pos:pos + len(data)] += data.astype(np.int32)

buf = np.clip(buf, -32768, 32767).astype(np.int16)

with wave.open(os.path.join(BASE, "dub_full.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes(buf.tobytes())

subprocess.run([FF, "-y", "-loglevel", "error", "-i", os.path.join(BASE, "dub_full.wav"),
                "-c:a", "aac", "-b:a", "160k", OUT_M4A], check=True)

with open(SLOTS, "w", encoding="utf-8") as f:
    f.write("clip_start|dur|slot_start|slot_len|text\n")
    for start, dur, st, sl, _wav, txt in placement:
        f.write(f"{start:.3f}|{dur:.3f}|{st:.3f}|{sl:.3f}|{txt}\n")

speech = sum(d for _r, _w, d in chosen.values())
print(f"配音总时长(有声,压缩前): {speech:.1f}s / 时间轴 {total_sec:.1f}s")
print(f"输出: {OUT_M4A} | 槽位表: {SLOTS}")
