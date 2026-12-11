---
name: lecture-video-pipeline
description: 英文讲座/课程系列视频的中文化流水线：下载(YouTube)→获取英文字幕(有则直接用,拿不到时先区分"被限流"与"真的没有",后者用 faster-whisper 本地识别)→并行子代理翻译+交叉审校→中文配音(edge-tts 云健)→双语字幕→双音轨封装→交付拷贝→硬字幕烧录→音画字幕同步验证。适用于需要中文字幕和/或中文配音的整段英文讲座、课程录像、公开课;也支持只要字幕不要配音的轻量分支。不适用于:普通几分钟的短视频加字幕、纯中文视频、音乐 MV。(英文请求同样触发: add Chinese subtitles/dubbing to a lecture video, bilingual subtitles pipeline, lecture video Chinese localization)
---

# 讲座视频中文化流水线

把一个（或一整系列）英文讲座视频处理成：①双语外挂 SRT；②双音轨视频（中文配音默认轨+英文原声轨+内嵌双语软字幕）；③硬字幕烧录版。三者是**标准交付三件套**（每讲文件夹 3 个文件）。全程逐环节校验。**硬性约束：音、画、字幕三方完全同步**，交付前必须通过同步验证。

## 约定（先读，避免照抄命令翻车）

- **所有命令都在 `C:\Users\Administrator\zcode-temp\subtools\` 下执行**；脚本用技能目录绝对路径调用：`python -I "C:\Users\Administrator\.agents\skills\lecture-video-pipeline\scripts\xxx.py" ...`（`-I` 是隔离模式，防当前目录污染，不要去掉）
- **编号规则**：NN = 讲序号两位零填充。下载文件 `L01.mp4`、工作区 `subtools\lec01\`、交付文件夹 `01 - Lecture 1 - [副标题]\`。**交付文件夹必须以两位数字开头**（硬字幕烧录脚本按此扫描）
- 每讲工作目录 `lecNN\` **严禁共用**（units/zh_p/en_fix_p/dub_p 中间产物混用=数据污染）
- 输出根目录：**开工前问用户**；本机上一课程的默认值在 burn_all_hard.py 里，勿直接沿用
- 课程专属约定（教材 URL、记号约定如小写 d）见 `references/agents.md` 开头的占位符——**换课程先改那里**

先读 `references/pitfalls.md`（20 条实测坑）。给子代理派活前读 `references/agents.md` 的提示词模板。**源视频没有英文字幕时读 `references/asr-fallback.md`**。

## 流程（每讲 10 步）

1. **下载**：`python -m yt_dlp --ffmpeg-location <ffmpeg> -f "bv*[height<=720]+ba[ext=m4a]/b" --no-playlist --write-auto-subs --sub-lang en --sub-format srt -o "L01.%(ext)s" <URL>`，加 `--extractor-retries 3 --retry-sleep 30`。音频流必须 m4a/AAC（裸 ba 拿到 Opus，Windows 播放器无声）。可与上一讲的翻译并行错峰。下载暂存目录跨会话别换，否则全量重下。
2. **获取英文时间轴**——先判断字幕是"没有"还是"没拿到"：
   - 查 yt-dlp 日志：报 `HTTP Error 429` 是被限流（按 pitfalls.md §15 分级重试/拆分下载），报 "no subtitles" 才是真的没有
   - **有字幕**：`python -I <scripts>\parse_srt.py L01.en.srt lec01\units.txt`（滚动字幕→≤42 词句子单元）
   - **确认无字幕**：读 `references/asr-fallback.md`，用 faster-whisper 识别**英文原声轨**（`ffmpeg -map 0:a:1` 切音频；默认 tiny 已缓存）→ 同构 units.txt + en.srt。⚠️ 检测到非英语会自动停止；**识别拿错音轨（如中文配音）会产出垃圾文本**
3. **并行翻译**：`ceil(总单元数/45)` 个子代理（通常 4-8 个），每代理一次产出三份：`zh_pN.txt`（中文，口语化、记号约定见 agents.md）、`en_fix_pN.txt`（ASR/字幕误听保守修正）、`dub_pN.txt`（朗读文本：ℝ^d→"R 的 d 次方"、ε→伊普西隆）。提示词模板见 references/agents.md。whisper 路径下 en_fix 环节更重要（误听率高于 YouTube 字幕）。
4. **段内交叉审校**（2 个子代理，前后半各一）：此时**成品 SRT 还没生成**，审校对象是 zh_p/en_fix_p/dub_p 三份与 units.txt；数学表述对照本课程教材。模板见 agents.md（两个模板：段内审校 / 交付后系列核对，别混用）。
5. **双语字幕**：`python -I <scripts>\make_bilingual.py <输出.srt> lec01`。SRT 标准：UTF-8 BOM、**中文块 ≤32 字/≤2 行（行宽 17）**、词感知换行、标点悬挂、防重叠（硬字幕 22 号单行实测容纳上限 35 字是烧录层的余量，不是 SRT 生成标准）
6. **配音**：`python -I <scripts>\gen_dub.py lec01`（v4 真实时间槽插值 + TTS 加速 ≤45% + atempo ≤1.4x；dub_clips 已有 clip 按文本指纹复用，中断重跑只合成缺句；slots 在 m4a 成功后写，不会错配）→ `dub_full.m4a` + `dub_slots.txt`
7. **封装**：`python -I <scripts>\mux_dub.py <原视频> lec01\dub_full.m4a <双语.srt> <成品.mp4>`——含中文元数据必须走 python subprocess（Git Bash 传参丢字）；音轨标题纯 ASCII
8. **审计**（全过才算完成；可派 1 个审计子代理，提示词见 agents.md）：
   - 时长=原视频（差<0.5s）、流结构正确、SRT 编号连续/重叠=0/末条界内
   - `python -I <scripts>\check_sync.py lec01 <视频秒数>`：逐句漂移 ≤2s、零串扰、尾部干净（两参数必填）
   - **配音↔原声 RMS 包络互相关**：`python -I <scripts>\audio_offset_test.py`（按源文件改路径），峰在 0s = 时间轴对（check_sync 只验 TTS 拟合算术，验不出整体时间轴错位，此步不可省）
   - 碎片事件自查：时长 <1s 且中文行无汉字的事件 → 并邻或补译后重编号
   - 精确抽帧比对：`python -I <scripts>\verify_frames_all.py`（每讲 20%/50%/80% 三点，select+showinfo 真实 pts，与 SRT 预测逐字比对）
   - 中间产物清理：审计通过后删 lec01\dub_full.wav、dub_check.wav、dub_clips\（约 300MB/讲）
9. **交付拷贝**：成品 mp4 + 双语 SRT 拷入 `<输出根目录>\NN - Lecture N - [副标题]\`，**同名同文件夹**（播放器自动加载 SRT）
10. **硬字幕烧录**：`python -I <scripts>\burn_all_hard.py <输出根目录>`——白字半透明黑底盒、中文 22 号**单行**、英文 15 号、MarginV=12；**整讲一遍过（无 seek，ASS 绝对时间，带 -ss 截段烧录必错位）**；4 个一批并行（每路 -threads 6）；临时名落盘成功后改名；SRT 比成品新会强制重烧；有失败时退出码非 0。被 kill 后重跑前先 `taskkill /IM ffmpeg.exe /F`

**轻量分支**：用户只要字幕不要配音 → 跳过步骤 6，跳过步骤 7 里的配音轨映射（只留视频+内嵌字幕），步骤 8 跳过 check_sync/互相关两项，其余不变。

## 交付布局

```
<输出根目录>\
  01 - Lecture 1\
    <完整讲次名>.mp4                (软字幕标准版: 4 流)
    <完整讲次名>.srt                (双语外挂)
    <完整讲次名> (硬字幕).mp4       (硬字幕版: 3 流, 名字加后缀)
```
目录与文件名含该讲完整副标题（如 "05 - Lecture 5 - Length Squared Sampling in Matrices"）。**硬字幕版三件套并列是定稿标准，不是可选项**。

**非本系列的视频**：交付命名从视频标题生成（文件夹仍需两位数字开头才能批量烧录），教材/记号占位符换成对应课程。

## 质量红线（全部可测量）

- units.txt 是唯一时间轴源：字幕、配音、审计全部同源；改时间轴只改切块参数
- **任何 pN 文件被改动 → 下游全部重跑**：改 en_fix/zh_p → 重跑步骤 5（+7 重封装内嵌轨）；改 dub_p → 重跑步骤 6+7。只改外挂 SRT 不重封装=内嵌轨仍是旧文本
- ASS 时间的厘秒字段严格两位：`总厘秒=毫秒//10` 再拆 h:mm:ss.cc（错了字幕逐条随机偏移 0~9.9s）
- 精确抽帧用 select+showinfo；输入端 `-ss` 抽帧落在关键帧上会产生"滞后"假象，不作数
- 烧字幕禁止带 `-ss`；整讲一遍过
- 审计未过的成品禁止交付/覆盖；上次中断留下的残文件先删再重跑
- 配音轨 mtime/来源必须与当次 gen_dub 对应（md5 抽查成品 a:0 流 vs lecNN\dub_full.m4a）
