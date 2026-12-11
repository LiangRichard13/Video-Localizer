"""合并译文,拆分长条,生成中文字幕 SRT。"""
import re, sys, glob, os

OUT_SRT = sys.argv[1]
BASE = sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\Administrator\zcode-temp\subtools"
SRC = os.path.join(BASE, "units.txt")

MAX_LINE = 17      # 单行最大宽度(换行不切断英文单词)
MAX_BLOCK = 32     # 单条字幕最大字数,超过则拆条
GAP = 0.06         # 相邻字幕间隔(秒)

def ts2sec(ts):
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

def sec2ts(sec):
    sec = max(0.0, sec)
    h = int(sec // 3600); m = int(sec % 3600 // 60); s = sec % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")

# 1) 读原文时间轴
units = {}
with open(SRC, encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        idx, st, en, _txt = line.split("|", 3)
        units[int(idx)] = (ts2sec(st), ts2sec(en))

# 2) 读译文(4 个分片合并)
zh = {}
for p in sorted(glob.glob(os.path.join(BASE, "zh_p*.txt"))):
    with open(p, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            idx, txt = line.split("|", 1)
            zh[int(idx)] = txt.strip()

missing = sorted(set(units) - set(zh))
extra = sorted(set(zh) - set(units))
if missing or extra:
    print(f"错误!编号不匹配 缺失:{missing[:10]}... 多余:{extra[:10]}...")
    sys.exit(1)

# 3) 把一条长译文拆成多个字幕块
SENT_SPLIT = re.compile(r"(?<=[。!?;])(?=[^。!?;])")   # 句号级切分点
COMMA_SPLIT = re.compile(r"(?<=[,，、])")              # 逗号级切分点
WORD_RE = re.compile(r"[A-Za-z0-9]")

def find_cut(s, n):
    """位置 n 若落在英文单词中间,回退到词首再切。"""
    if n >= len(s):
        return len(s)
    if n > 0 and WORD_RE.match(s[n]) and WORD_RE.match(s[n - 1]):
        starts = [m.start() for m in re.finditer(r"[A-Za-z0-9]+", s[:n])]
        return starts[-1] if starts else 0
    return n

def split_to_blocks(text):
    """返回若干字幕块(每块 <= MAX_BLOCK 字),块顺序与原文一致。"""
    sents = [s.strip() for s in SENT_SPLIT.split(text) if s.strip()]
    # 超长句先按逗号/顿号细分
    refined = []
    for s in sents:
        if len(s) > MAX_BLOCK:
            parts = [p.strip() for p in COMMA_SPLIT.split(s) if p.strip()]
            refined.extend(parts if len(parts) > 1 else [s])
        else:
            refined.append(s)
    blocks, buf = [], ""
    for s in refined:
        while len(s) > MAX_BLOCK:      # 逗号也救不了:词感知硬切
            if buf:                    # 先刷出 pending,保证块序不乱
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

HANG_PUNCT = "。,、;:!?…'\")」』—"   # 可悬挂在行尾的标点(避头点)

def wrap_lines(block):
    """按 MAX_LINE 贪心换行;英文单词不切断,标点不居行首。"""
    if len(block) <= MAX_LINE:
        return block
    lines, cur = [], ""
    for tk in re.findall(r"[A-Za-z0-9]+|.", block):
        if tk == " " and (not cur or len(cur) >= MAX_LINE):
            continue
        if len(cur) + len(tk) <= MAX_LINE:
            cur += tk
        elif tk in HANG_PUNCT and cur:
            cur += tk                   # 标点悬挂,行宽临时 +1
        elif not cur:
            cur = tk                    # 单个超长词整词成行
        else:
            lines.append(cur.rstrip())
            cur = "" if tk == " " else tk
    if cur:
        lines.append(cur.rstrip())
    return "\n".join(lines)

# 4) 生成字幕条:时间按字数比例分配
events = []
for idx in sorted(units):
    st, en = units[idx]
    txt = zh[idx]
    dur = max(en - st, 1.0)
    blocks = split_to_blocks(txt)
    total = sum(len(b) for b in blocks) or 1
    cur = st
    for b in blocks:
        d = dur * len(b) / total
        events.append((cur, max(cur + d, cur + 0.8), wrap_lines(b)))
        cur += d
    # 收尾:最后一条结束时间贴住原单元结束
    if events:
        events[-1] = (events[-1][0], max(en, events[-1][0] + 0.8), events[-1][2])

# 修正重叠:无条件让位下一条(不重叠优先于最短显示)
for i in range(len(events) - 1):
    if events[i][1] > events[i + 1][0] - GAP:
        events[i] = (events[i][0], events[i + 1][0] - GAP, events[i][2])

# 5) 写 SRT(UTF-8 with BOM,兼容 Windows 播放器)
with open(OUT_SRT, "w", encoding="utf-8-sig") as f:
    for i, (st, en, tx) in enumerate(events, 1):
        f.write(f"{i}\n{sec2ts(st)} --> {sec2ts(en)}\n{tx}\n\n")

max_blk = max(len(b) for b in (tx.replace("\n", "") for _s, _e, tx in events))
max_line = max(len(l) for _s, _e, tx in events for l in tx.split("\n"))
print(f"单元数: {len(units)} | 字幕条数: {len(events)} | 最长块: {max_blk} 字 | 最长行: {max_line} 字")
