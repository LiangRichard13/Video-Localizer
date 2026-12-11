"""测量字幕/配音时间轴 vs 视频原声的真实偏移:
提取交付 mp4 的两条音轨(RMS 包络 0.25s hop),互相关找峰。
若峰在 +N(dub 滞后),说明 SRT 时间轴比真实语音晚 N 秒。
"""
import subprocess, sys, wave
import numpy as np

FF = r"C:\Users\Administrator\zcode-temp\ffmpeg-static\ffmpeg.exe"
SRC = r"C:\Users\Administrator\Desktop\材料\2026_12\Foundations of Data Science视频处理结果\01 - Lecture 1\Foundations of Data Science - Lecture 1.mp4"
TMP = r"C:\Users\Administrator\zcode-temp\subtools"
SR = 16000
HOP = 0.25

def track(map_ref, out):
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", SRC,
                    "-map", map_ref, "-ar", str(SR), "-ac", "1", out], check=True)

track("0:a:0", TMP + "\\a_dub.wav")     # 中文配音(按 SRT 轴合成)
track("0:a:1", TMP + "\\a_eng.wav")     # 英文原声(真实时间轴)

def env(path):
    with wave.open(path, "rb") as w:
        n = w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32)
    hop = int(SR * HOP)
    m = len(a) // hop
    return np.sqrt((a[:m * hop].reshape(m, hop) ** 2).mean(axis=1))

d = env(TMP + "\\a_dub.wav")
e = env(TMP + "\\a_eng.wav")
m = min(len(d), len(e))
d, e = d[:m], e[:m]

d = d - d.mean(); e = e - e.mean()
n = 2 ** int(np.ceil(np.log2(2 * m)))
D = np.fft.rfft(d, n); E = np.fft.rfft(e, n)
xc = np.fft.irfft(D * np.conj(E), n)          # dub 相对 eng 的互相关
lags = np.concatenate([np.arange(0, m // 2), np.arange(-m // 2, 0)])
order = np.argsort(lags)
xc = xc[order]; lags = lags[order]
seg = (np.abs(lags) <= 20 * int(1 / HOP))     # ±20s
li, xi = lags[seg], xc[seg]
best = li[np.argmax(xi)]
print(f"互相关峰值滞后: {best * HOP:+.2f}s (正值=中文配音比英文原声晚)")
top = np.argsort(xi)[::-1][:5]
print("前5峰:", [(round(li[i] * HOP, 2), round(float(xi[i] / xi.max()), 3)) for i in top])
