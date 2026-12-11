"""解析 YouTube 滚动式自动字幕,合并为完整句子单元。"""
import re, sys

def ts2sec(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

def sec2ts(sec):
    sec = max(0.0, sec)
    ms = int(round(sec * 1000))          # 先取整再拆,避免 59.9999s 进位成 ":60,000"
    h = ms // 3600000; m = ms % 3600000 // 60000; s = ms % 60000
    return f"{h:02d}:{m:02d}:{s // 1000:02d},{s % 1000:03d}"

src = sys.argv[1] if len(sys.argv) > 1 else None
out = sys.argv[2] if len(sys.argv) > 2 else None
if not src or not out:
    sys.exit("用法: python -I parse_srt.py <en.srt> <workdir>/units.txt")
MAX_WORDS = 42          # 单元词数上限(强制切分)
MIN_SHOW = 1.5          # 最短显示时长(秒)
GAP = 0.06              # 相邻字幕最小间隔(秒)

blocks = []
with open(src, encoding="utf-8-sig") as f:
    content = f.read()

for blk in re.split(r"\n\s*\n", content.strip()):
    lines = [l for l in blk.splitlines() if l.strip()]
    if len(lines) < 2:
        continue
    m = re.match(r"(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})", lines[1])
    if not m:
        continue
    start, end = ts2sec(m.group(1)), ts2sec(m.group(2))
    text = " ".join(lines[2:]).strip()
    if not text:
        continue
    blocks.append((start, end, text))

# 过滤纯标记块([Music] 等)
noise = re.compile(r"^\[.*\]$")
cues = []
for st, en, tx in blocks:
    if noise.match(tx.strip()):
        continue
    # 拆词:保留原始时间归属
    for w in tx.split():
        cues.append((st, en, w))

# 按句子边界合并成单元
units = []   # (start, end, text)
buf = []
buf_start = None
for st, en, w in cues:
    if buf_start is None:
        buf_start = st
    buf.append((st, en, w))
    joined = " ".join(x[2] for x in buf)
    endpunct = w.rstrip().endswith((".", "!", "?", '"'))
    if (endpunct and len(buf) >= 2) or len(buf) >= MAX_WORDS:
        u_start = buf_start
        u_end = max(buf[-1][0] + MIN_SHOW, buf[-1][1])  # 尾词 cue 时间 + 最短显示
        units.append([u_start, u_end, joined])
        buf = []
        buf_start = None
if buf:
    units.append([buf_start, max(buf[-1][0] + MIN_SHOW, buf[-1][1]), " ".join(x[2] for x in buf)])

# 修正结束时间:不超过下一单元开始,保证不重叠
for i in range(len(units) - 1):
    nxt = units[i + 1][0] - GAP
    if units[i][1] > nxt:
        units[i][1] = max(units[i][0] + MIN_SHOW, nxt)
    if units[i + 1][0] < units[i][1] + GAP:
        units[i + 1][0] = units[i][1] + GAP

if not units:
    sys.exit(f"错误: {src} 解析后没有任何有效单元(检查是否为空文件/纯噪声/拿错文件)。")

import os
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
with open(out, "w", encoding="utf-8") as f:
    for i, (st, en, tx) in enumerate(units, 1):
        f.write(f"{i}|{sec2ts(st)}|{sec2ts(en)}|{tx}\n")

total_words = sum(len(u[2].split()) for u in units)
print(f"cue 总数(非噪声): {len(cues)} 词")
print(f"合并后单元数: {len(units)}")
print(f"总词数: {total_words}")
print(f"时长跨度: {sec2ts(units[0][0])} -> {sec2ts(units[-1][1])}")
