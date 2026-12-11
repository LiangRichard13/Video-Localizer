"""生成中英双语字幕:软字幕 SRT。中文在上(≤32字/≤2行,行宽17),英文在下。
用法: python -I make_bilingual.py <输出.srt> <workdir>   (两参数必填)
注:硬字幕 ASS 由 burn_all_hard.py 内联生成(白字黑底盒定稿样式),本脚本不再写 ASS。
"""
import re, sys, glob, os

if len(sys.argv) < 3:
    sys.exit("用法: python -I make_bilingual.py <输出.srt> <workdir>")
OUT_SRT = sys.argv[1]
BASE = sys.argv[2]
if not os.path.isfile(os.path.join(BASE, "units.txt")):
    sys.exit(f"错误: {BASE}\\units.txt 不存在(漏传/错传 workdir 会用错讲的数据)。")
OUT_ASS = os.path.join(BASE, "bilingual.ass")

MAX_LINE = 17      # 中文行宽
MAX_BLOCK = 32     # 单条中文最大字数(硬字幕 22 号单行实测上限为 35,以 32 更稳)
GAP = 0.06

def ts2sec(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

def sec2ts_srt(sec):
    sec = max(0.0, sec)
    ms = int(round(sec * 1000))          # 先取整再拆,避免 ":60,000" 进位
    h = ms // 3600000; m = ms % 3600000 // 60000; s = ms % 60000
    return f"{h:02d}:{m:02d}:{s // 1000:02d},{s % 1000:03d}"

def _read_num_file(pattern, base):
    d = {}
    for p in sorted(glob.glob(os.path.join(base, pattern))):
        with open(p, encoding="utf-8-sig") as f:
            for ln, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    idx, txt = line.split("|", 1)
                except ValueError:
                    sys.exit(f"错误: {os.path.basename(p)} 第 {ln} 行格式不对(应为 '编号|文本'): {line[:40]}")
                i = int(idx)
                if i in d:
                    sys.exit(f"错误: {os.path.basename(p)} 编号 {i} 重复(子代理区间重叠)。先修复文件再重跑。")
                d[i] = txt.strip()
    return d

# 1) 读原文时间轴 + 原始英文(兜底用)
units, en_orig = {}, {}
with open(os.path.join(BASE, "units.txt"), encoding="utf-8") as f:
    for ln, line in enumerate(f, 1):
        line = line.strip()
        if not line:
            continue
        try:
            idx, st, en, txt = line.split("|", 3)
        except ValueError:
            sys.exit(f"错误: units.txt 第 {ln} 行格式不对(应为 '编号|起|止|英文'): {line[:40]}")
        units[int(idx)] = (ts2sec(st), ts2sec(en))
        en_orig[int(idx)] = txt.strip()

# 2) 读中文译文(重复编号=子代理区间重叠,硬报错防静默错位)
zh = _read_num_file("zh_p*.txt", BASE)

# 3) 读校对后的英文(缺失则回退 units.txt 原文)
en = _read_num_file("en_fix_p*.txt", BASE)

missing = sorted(set(units) - set(zh))
if missing:
    print(f"错误!中文译文编号缺失:{missing[:10]}")
    sys.exit(1)

extra = sorted(set(zh) - set(units))
if extra:
    print(f"警告:中文译文有 {len(extra)} 个多余编号(不在 units.txt 中,已忽略):{extra[:15]}")

# 英文缺失的单元回退到 units.txt 原始英文,并给出警告
fallback = sorted(set(units) - set(en))
if fallback:
    print(f"警告:{len(fallback)} 个单元无校对英文,使用 ASR 原文:{fallback[:15]}")
for idx in fallback:
    en[idx] = en_orig[idx]

# 4) 中文拆块(与 build_srt.py 相同逻辑)
SENT_SPLIT = re.compile(r"(?<=[。!?;])(?=[^。!?;])")
COMMA_SPLIT = re.compile(r"(?<=[,，、])")
WORD_RE = re.compile(r"[A-Za-z0-9]")
HANG_PUNCT = "。,、;:!?…'\")」』—"

def find_cut(s, n):
    if n >= len(s):
        return len(s)
    if n > 0 and WORD_RE.match(s[n]) and WORD_RE.match(s[n - 1]):
        starts = [m.start() for m in re.finditer(r"[A-Za-z0-9]+", s[:n])]
        return starts[-1] if starts else 0
    return n

def split_to_blocks(text):
    sents = [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]
    refined = []
    for s in sents:
        if len(s) > MAX_BLOCK:
            parts = [p.strip() for p in COMMA_SPLIT.split(s) if p.strip()]
            refined.extend(parts if len(parts) > 1 else [s])
        else:
            refined.append(s)
    blocks, buf = [], ""
    for s in refined:
        while len(s) > MAX_BLOCK:
            if buf:
                blocks.append(buf)
                buf = ""
            cut = find_cut(s, MAX_BLOCK) or MAX_BLOCK
            blocks.append(s[:cut])
            s = s[cut:]
        if buf and len(buf) + len(s) > MAX_BLOCK:
            blocks.append(buf)
            buf = ""
        buf = (buf + s) if buf else s
    if buf:
        blocks.append(buf)
    return blocks

def wrap_lines(block):
    if len(block) <= MAX_LINE:
        return block
    lines, cur = [], ""
    for tk in re.findall(r"[A-Za-z0-9]+|.", block):
        if tk == " " and (not cur or len(cur) >= MAX_LINE):
            continue
        if len(cur) + len(tk) <= MAX_LINE:
            cur += tk
        elif tk in HANG_PUNCT and cur:
            cur += tk
        elif not cur:
            cur = tk
        else:
            lines.append(cur.rstrip())
            cur = "" if tk == " " else tk
    if cur:
        lines.append(cur.rstrip())
    return "\n".join(lines)

# 5) 英文按中文字数比例分配到各块(最大余数法)
def alloc_words(words, weights):
    n, w = len(weights), len(words)
    if n == 0:
        return []
    if w == 0:
        return [0] * n
    raw = [w * wi / sum(weights) for wi in weights]
    counts = [int(x) for x in raw]
    rem = w - sum(counts)
    order = sorted(range(n), key=lambda i: raw[i] - counts[i], reverse=True)
    for k in range(rem):
        counts[order[k % n]] += 1
    return counts

# 6) 生成双语事件
events = []
for idx in sorted(units):
    st, en_t = units[idx]
    dur = max(en_t - st, 1.0)
    blocks = split_to_blocks(zh[idx])
    words = en[idx].split()
    counts = alloc_words(words, [len(b) for b in blocks])
    total = sum(len(b) for b in blocks) or 1
    cur, off = st, 0
    unit_events = []
    for b, cnt in zip(blocks, counts):
        d = dur * len(b) / total
        eg = " ".join(words[off:off + cnt]); off += cnt
        text = b if not eg else b + "\n" + eg
        unit_events.append([cur, max(cur + d, cur + 0.8), text])
        cur += d
    if unit_events:
        unit_events[-1][1] = max(en_t, unit_events[-1][0] + 0.8)
    events.extend(unit_events)

for i in range(len(events) - 1):
    if events[i][1] > events[i + 1][0] - GAP:
        events[i] = (events[i][0], events[i + 1][0] - GAP, events[i][2])

# 7) 写 SRT(软字幕,UTF-8 BOM)
import os as _os
_outdir = _os.path.dirname(_os.path.abspath(OUT_SRT))
_os.makedirs(_outdir, exist_ok=True)
with open(OUT_SRT, "w", encoding="utf-8-sig") as f:
    for i, (st, en_t, tx) in enumerate(events, 1):
        zh_line, _, en_line = tx.partition("\n")
        zh_w = wrap_lines(zh_line)
        out_tx = zh_w + ("\n" + en_line if en_line else "")
        f.write(f"{i}\n{sec2ts_srt(st)} --> {sec2ts_srt(en_t)}\n{out_tx}\n\n")

n_en = sum(1 for _s, _e, tx in events if tx.partition("\n")[2])
max_en = max((len(tx.partition("\n")[2]) for _s, _e, tx in events), default=0)
print(f"事件数: {len(events)} | 带英文的事件: {n_en} | 英文最长行: {max_en} 字符")
print(f"SRT -> {OUT_SRT}")
