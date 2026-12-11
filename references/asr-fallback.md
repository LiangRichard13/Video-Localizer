# 无字幕兜底：本地语音识别（faster-whisper）

**前置判断**：只有确认"视频真的没有英文字幕"（yt-dlp 日志报 "no subtitles"，而不是 429 限流）才走本流程——误判会把 25-50 分钟的识别浪费在其实存在的字幕上。

YouTube 自动字幕拿不到时，用 faster-whisper 对**英文原声**做本地识别。已安装 1.1.1；tiny 模型已下载缓存；small/medium 首次使用会从 HuggingFace 下载（460MB/1.5GB，需稳定网络）。

## 流程

1. **提取英文原声**（16kHz mono 对 whisper 最友好）：
   ```
   ffmpeg -y -loglevel error -i <视频> -map <音轨> -vn -ar 16000 -ac 1 slice.wav
   ```
   **音轨选择**：
   - 新下载的原始视频（流程第 1 步产物）：通常**只有一条音轨**，用 `-map 0:a:0`（有的视频多条语言轨先 `ffmpeg -i` 确认哪条是英文原声）
   - `-map 0:a:1` 只适用于重处理本技能自己的配音成品（a:0 是中文配音、a:1 是英文原声）——对配音轨识别会产出中英混杂垃圾文本（实测教训）
2. **识别**：
   ```
   python -I <scripts>\whisper_to_units.py slice.wav work01
   ```
   默认 tiny（已缓存）。产出与 parse_srt.py 同构的 `work01/units.txt` + `work01/en.srt`（词级时间戳合并成 ≤42 词句子单元）。后续翻译/审校/配音流程完全不变。**检测到非英语(p<0.6)会自动停止**——纯中文视频不适用本技能，直接告知用户。
3. **模型选择**：
   - `tiny`（默认，已缓存）：90s 实测质量可用（句子完整、时间戳准），CPU 极快；配合 agents.md 的"ASR 强化修正"翻译提示词够打底
   - `small` / `medium`：更准，但**首次下载 460MB/1.5GB 需要稳定网络**——本机直连 HuggingFace 曾三次在 122MB 处断连（与 VPN 状态相关）；下载失败时清缓存 `~/.cache/huggingface/hub/models--Systran--faster-whisper-*` 后在 VPN 开启时重试
   - `large-v3`：CPU 太慢，不推荐
4. **验证识别质量**：抽 3-5 段听原声对照 en.srt；whisper 对数字公式串（"sigma i squared"）常写错，重点核对数学密集段。en.srt 的错误由 en_fix 翻译代理按 agents.md 的"ASR 强化修正"提示词兜底。
5. **时间轴**：whisper 词级时间戳直接成为 units.txt 时间轴（唯一时间轴源原则不变）；配音槽位、字幕、审计全部同源。VAD 已开启（vad_filter=True），静音段不会有伪事件。

## 注意

- 识别是纯耗时环节（tiny 约 0.1 倍速、small 约 1 倍速），可与下载下一讲并行。
- `condition_on_previous_text=False` 已设（避免长视频幻觉传染）；若仍出现整段重复幻觉文本，把音频切成 10 分钟段分别识别再拼接。
- 输出 units.txt 的时间格式与 parse_srt.py 一致（HH:MM:SS,mmm），gen_dub.py/make_bilingual.py 无需任何改动。
- 识别会自动校验语言：非英语（p<0.6）直接退出并提示，不会产出幻觉文本流入下游。
