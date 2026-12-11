"""无字幕兜底:用 faster-whisper 对视频/音频做本地语音识别,产出与 parse_srt.py 同构的
units.txt(idx|起|止|英文,≤42词句子单元)+ en.srt(参考字幕,供翻译代理与审计用)。
用法: python -I whisper_to_units.py <媒体文件> <workdir> [模型:tiny(默认,已缓存)|small|medium]
输出: <workdir>/units.txt 与 <workdir>/en.srt
依赖: pip install faster-whisper (tiny 已缓存;small/medium 首次下载 460MB/1.5GB 需稳定网络)
警告: 仅适用于英文讲座。识别音频必须是英文原声——对中文配音轨识别会产出垃圾文本。
"""
import os, sys

MEDIA = sys.argv[1] if len(sys.argv) > 1 else None
WORK = sys.argv[2] if len(sys.argv) > 2 else None
MODEL = sys.argv[3] if len(sys.argv) > 3 else "tiny"
MAX_WORDS = 42
if not MEDIA or not WORK or not os.path.exists(MEDIA):
    sys.exit("用法: python -I whisper_to_units.py <媒体文件> <workdir> [tiny|small|medium]\n"
             "媒体文件必须存在;识别英文讲座请先提取英文原声轨(见 references/asr-fallback.md)")
os.makedirs(WORK, exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from faster_whisper import WhisperModel

print(f"加载模型 {MODEL} (int8, CPU)...", flush=True)
model = WhisperModel(MODEL, device="cpu", compute_type="int8")

segments, info = model.transcribe(MEDIA, vad_filter=True,
                                  word_timestamps=True, condition_on_previous_text=False)
print(f"检测语言: {info.language} (p={info.language_probability:.2f})", flush=True)
if info.language != "en" or info.language_probability < 0.6:
    sys.exit(f"检测到非英语内容({info.language}, p={info.language_probability:.2f})。\n"
             "本技能仅支持英文讲座中文化;对非英语音频强行识别会产出幻觉文本。已停止。")

def fmt(t):
    cs = int(round(t * 100))
    return f"{cs // 360000:02d}:{cs % 360000 // 6000:02d}:{cs % 6000 // 100:02d},{cs % 100:02d}"

# 收集词级时间戳,按句子/42词上限合并成单元
units = []          # (start, end, text)
cur_words = []
for seg in segments:
    for w in seg.words:
        cur_words.append(w)
        text = "".join(x.word for x in cur_words).strip()
        end_sentence = w.word.rstrip().endswith((".", "!", "?"))
        if end_sentence or len(cur_words) >= MAX_WORDS:
            if text:
                units.append((cur_words[0].start, cur_words[-1].end, text))
            cur_words = []
if cur_words:
    text = "".join(x.word for x in cur_words).strip()
    if text:
        units.append((cur_words[0].start, cur_words[-1].end, text))

if not units:
    sys.exit("识别结果为空:音频里没有可识别的英语语音(检查是否拿错音轨/文件为静音)。")

with open(os.path.join(WORK, "units.txt"), "w", encoding="utf-8") as f:
    for i, (a, b, t) in enumerate(units, 1):
        f.write(f"{i}|{fmt(a)}|{fmt(b)}|{t}\n")

with open(os.path.join(WORK, "en.srt"), "w", encoding="utf-8-sig") as f:
    for i, (a, b, t) in enumerate(units, 1):
        f.write(f"{i}\n{fmt(a)} --> {fmt(b)}\n{t}\n\n")

total = units[-1][1] if units else 0
print(f"单元 {len(units)} 个,末尾 {total:.0f}s -> {WORK}\\units.txt + en.srt")
