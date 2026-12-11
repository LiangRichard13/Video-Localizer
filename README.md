# lecture-video-pipeline 🎬→🇨🇳

**英文讲座视频 → 中文字幕 + 中文配音 + 双语硬字幕，全程同步校验的自动化流水线。**
An end-to-end pipeline that turns English lecture videos into fully localized Chinese versions: bilingual subtitles, neural TTS dubbing, hard-burned styling — with audio/video/subtitle sync engineered and verified at every step.

> 本技能已在一场真实课程上完整验证：**Cornell《Foundations of Data Science》（Hopcroft & Kannan，YouTube 播放列表，共 9 讲，总时长约 10.5 小时）**，交付 27 个文件（9×3），5,781 条双语字幕逐条核对，音画字幕三方同步逐帧验证 27/27 通过。

---

## ✨ 亮点

- **一条时间轴贯穿全局**：`units.txt`（句子级时间单元）是唯一时间轴源——字幕分块、配音槽位、同步审计全部同源，杜绝"字幕一套时间、配音另一套时间"的经典错位
- **配音跟随讲者节奏（v4 算法）**：每个 TTS 句子的槽位按"句子所覆盖原始字幕单元的真实时间"线性插值，而不是按字数比例硬算；超槽句子 TTS 加速 ≤45% + ffmpeg atempo ≤1.4x 两级压缩，实测全系列最大漂移 **1.37s、零串扰**
- **同步金标准**：中文配音轨 ↔ 英文原声轨 RMS 包络互相关，峰值必须落在 0s；外加逐句起声验证 + 精确抽帧（select+showinfo 真实 PTS）逐字比对
- **无字幕兜底**：YouTube 字幕被限流或视频本来没有字幕时，用 faster-whisper 本地识别（词级时间戳直接对接流水线，非英语自动拒绝，防幻觉文本流入下游）
- **对抗式质量保证**：翻译 4-8 个并行子代理 + 交叉审校子代理，数学表述对照原教材逐条核验（实测修复 42+ 处 ASR 误听/系数方向/术语颠倒）
- **防半成品工程**：烧录批处理临时名落盘成功后原子改名、失败非零退出码、TTS 断点续跑（clip 文本指纹复用）、重复编号硬报错

## 📦 交付物（每讲 3 个文件）

```
Output/
└── 01 - Lecture 1/
    ├── Foundations of Data Science - Lecture 1.mp4          # 软字幕标准版（4 流：视频+中文配音默认轨+英文原声轨+内嵌双语软字幕）
    ├── Foundations of Data Science - Lecture 1.srt          # 中英双语外挂字幕（UTF-8 BOM，播放器自动加载）
    └── Foundations of Data Science - Lecture 1 (硬字幕).mp4  # 硬字幕烧录版（3 流：白字+半透明黑底盒直接烧进画面）
```

## 🔄 流水线总览

```mermaid
flowchart TD
    A[YouTube 下载<br/>720p + AAC 音轨] --> B{英文字幕?}
    B -- 有 --> C1[parse_srt.py<br/>滚动字幕→句子单元]
    B -- 被429限流 --> C2[分级重试/拆分下载]
    B -- 真没有 --> C3[faster-whisper 本地识别<br/>whisper_to_units.py]
    C2 --> B
    C1 --> D[units.txt · 唯一时间轴源]
    C3 --> D
    D --> E[并行子代理翻译<br/>zh + en_fix + dub 三份产出]
    E --> F[交叉审校子代理<br/>数学对照原教材]
    F --> G[make_bilingual.py<br/>双语 SRT ≤32字/2行]
    F --> H[gen_dub.py v4<br/>真实时间槽插值配音]
    G --> I[mux_dub.py<br/>双音轨+内嵌软字幕封装]
    H --> I
    I --> J[审计: check_sync + RMS互相关 + 抽帧比对]
    J -- PASS --> K[交付拷贝<br/>同名同文件夹]
    J -- FAIL --> F
    K --> L[burn_all_hard.py<br/>整讲一遍过烧录 4路并行]
    L --> M[精确抽帧验证<br/>select+showinfo 逐字比对]
```

## 🚀 快速开始

### 环境要求

| 依赖 | 说明 |
|---|---|
| Windows + Python 3.10+ | 开发与实测环境为 Windows（Git Bash 可用） |
| ffmpeg 6.x 静态版 | [eugeneware/ffmpeg-static](https://github.com/eugeneware/ffmpeg-static) 或 [gyan.dev](https://www.gyan.dev/ffmpeg/builds/)；**不要用 conda 版**（DLL 冲突） |
| `pip install yt-dlp edge-tts faster-whisper numpy` | 核心四个包 |
| 可选：`curl-cffi` | YouTube 429 限流时的伪装增强 |
| TTS 声音 | `zh-CN-YunjianNeural`（微软 Edge 神经语音，可换：改 `gen_dub.py` 顶部 `VOICE` 常量） |

### 目录约定

```text
subtools/                     # 工作区
├── lec01/ ... lec09/         # 每讲独立工作目录（严禁共用，防数据污染）
│   ├── units.txt             # 唯一时间轴源：编号|起|止|英文
│   ├── zh_p1.txt ...         # 子代理产出：编号|中文
│   ├── en_fix_p1.txt ...     # 子代理产出：编号|英文修正
│   ├── dub_p1.txt ...        # 子代理产出：编号|朗读文本
│   ├── dub_full.m4a          # 配音成品轨
│   └── dub_slots.txt         # 逐句槽位表（同步审计的数据源）
└── L01.mp4 / L01.en.srt      # 下载暂存

Output/                       # 交付根目录（每讲一个文件夹）
```

### 处理一讲（核心命令）

```bash
# 1. 下载（字幕+视频分开拿，防 429 全军覆没）
python -m yt_dlp -f "bv*[height<=720]+ba[ext=m4a]/b" --write-auto-subs --sub-lang en -o "L01.%(ext)s" <URL>

# 2. 字幕 → 句子单元（无字幕时改走 whisper_to_units.py，见下方 ASR 兜底）
python -I scripts/parse_srt.py L01.en.srt lec01/units.txt

# 3-4. 翻译与审校：并行子代理（见 references/agents.md 提示词模板）

# 5. 双语字幕
python -I scripts/make_bilingual.py Output/01\ -\ Lecture\ 1/Lecture1.srt lec01

# 6. 中文配音
python -I scripts/gen_dub.py lec01

# 7. 封装（双音轨+内嵌软字幕）
python -I scripts/mux_dub.py L01.mp4 lec01/dub_full.m4a Lecture1.srt Output/.../Lecture1.mp4

# 8. 同步审计（逐句漂移 + RMS 互相关 + 抽帧比对）
python -I scripts/check_sync.py lec01 2965.94

# 9. 硬字幕烧录（整讲一遍过，4 个一批并行）
python -I scripts/burn_all_hard.py <Output根目录>
```

> 完整 10 步流程、每一步的校验标准与失败恢复，见 [SKILL.md](SKILL.md)。

## 🗣️ 无字幕兜底（本地语音识别）

```bash
# 提取英文原声（16kHz mono）
ffmpeg -i video.mp4 -map 0:a:0 -vn -ar 16000 -ac 1 slice.wav
# 识别（tiny 已实测可用；small/medium 更准但首次需下载）
python -I scripts/whisper_to_units.py slice.wav lec01
```
- 词级时间戳直接产出与字幕路径同构的 `units.txt`，下游**零改动**
- 非英语音频自动拒绝（防止幻觉英文文本静默流入翻译）
- ⚠️ 必须喂**英文原声轨**——喂中文配音轨会产出中英混杂的垃圾文本（实测教训）

## 🧰 脚本一览

| 脚本 | 作用 |
|---|---|
| `parse_srt.py` | YouTube 滚动字幕 → 句子单元（≤42 词，[Music] 过滤，防重叠） |
| `whisper_to_units.py` | 无字幕兜底：faster-whisper → 同构 units.txt（语言校验） |
| `make_bilingual.py` | 双语 SRT：中文≤32字/2行、词感知换行、标点悬挂、防重叠 |
| `gen_dub.py` | 配音 v4：句组→句子、真实时间槽插值、两级压缩、断点续跑 |
| `mux_dub.py` | 封装：中文配音默认轨 + English Original + 内嵌双语软字幕 |
| `check_sync.py` | 逐句起声/漂移/串扰/尾部审计 |
| `audio_offset_test.py` | 配音↔原声 RMS 包络互相关（同步金标准） |
| `verify_frames_all.py` | 精确抽帧（select+showinfo 真实 PTS）逐字比对 |
| `burn_all_hard.py` | 硬字幕烧录：整讲一遍过、4 路并行、防半成品 |

## ⚠️ 踩过的坑（节选，完整 20+ 条见 [references/pitfalls.md](references/pitfalls.md)）

| 坑 | 后果 | 对策 |
|---|---|---|
| ASS 时间的厘秒字段拼 3 位数字 | libass 把 `.700` 读成 700 厘秒=**7 秒**，字幕逐条随机偏移 0~9.9s | `毫秒//10` 再拆 h:mm:ss.cc |
| 带 `-ss` 截段烧字幕 | 滤镜时间戳从 0 起，字幕整体平移一个 seek 量 | 烧字幕整讲一遍过，**永远不要 seek** |
| 输入端 `-ss` 抽帧验证 | 落在关键帧网格上，产生"字幕滞后"假象 | `select+showinfo` 按真实 PTS 抽帧 |
| 音轨标题用中文 | movenc 存 trak.udta `name` 原子，Windows 播放器菜单乱码 | 音轨标题纯 ASCII |
| 对中文配音轨做 ASR | 产出中英混杂幻觉文本 | 只识别英文原声轨；语言自动校验 |
| SRT 修正后只改外挂文件 | 内嵌 mov_text 轨仍是旧文本 | 重封装（流拷贝，秒级） |

## 📊 实战成果

| 指标 | 数值 |
|---|---|
| 讲次 / 总时长 | 9 讲 / 10 小时 32 分 |
| 双语字幕事件 | 5,781 条，逐条人工级核对 |
| 翻译修正 | 42+ 处（ASR 误听、系数方向、术语颠倒） |
| 配音逐句漂移 | 最大 1.37s，零串扰 |
| 配音↔原声互相关峰值 | 0.00s |
| 精确抽帧验证 | 27/27 逐字命中 |
| 时长偏差 | 9/9 与源视频 0.00s |

## 📁 仓库结构

```text
lecture-video-pipeline/
├── SKILL.md                    # 技能入口：10 步流程 + 质量红线
├── README.md
├── references/
│   ├── pitfalls.md             # 20+ 条实测坑与验证方法速查
│   ├── agents.md               # 翻译/审校/审计子代理提示词模板
│   └── asr-fallback.md         # 无字幕语音识别完整流程
└── scripts/                    # 10 个流水线脚本（见上表）
```

## ❓ FAQ

**Q: 只想要字幕，不要配音？**
A: 跳过配音与音轨映射步骤即可（SKILL.md "轻量分支"），其余流程不变。

**Q: 换一门课程？**
A: 改 `references/agents.md` 开头的两个占位符（教材 URL、记号约定），其余流程通用。

**Q: 为什么不用 OpenAI Whisper API / 云 TTS？**
A: 全本地 = 免费、无限量、可离线、时间戳可控。edge-tts 的神经语音质量对讲座内容完全够用。

**Q: 为什么硬字幕不用 --subtitles 滤镜边转码边截段？**
A: `-ss` 截段会让字幕滤镜的时间基准漂移，实测累计滞后数秒；整讲一遍过是唯一结构上不会错位的做法（详见 pitfalls.md §19）。

## 🙏 致谢

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) / [openai/whisper](https://github.com/openai/whisper)、[edge-tts](https://github.com/rany2/edge-tts)、[yt-dlp](https://github.com/yt-dlp/yt-dlp)、[ffmpeg](https://ffmpeg.org)

## 📄 License

MIT（可按需调整；课程视频内容的版权归原权利人所有，请仅用于个人学习与无障碍用途）
