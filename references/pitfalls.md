# 实测坑清单（20 条，每讲开工前重读）

1. **conda ffmpeg 禁用**：DLL 冲突(0xC0000139)，只用 `zcode-temp\ffmpeg-static\ffmpeg.exe`
2. **音频流必须 m4a/AAC**：格式串 `bv*[height<=720]+ba[ext=m4a]/b`；裸 `ba` 拿到 Opus，Windows 播放器无声
3. **Git Bash 向 ffmpeg 传中文参数会静默丢失/乱码**：含中文 `-metadata` 一律 python subprocess；音轨标题纯 ASCII（`Chinese Dub (Yunjian)` / `English Original`），字幕轨标题中文正常
4. **movenc 音轨 title 存 name 原子**：ffmpeg -i 不显示、不写 ©nam——排查音轨标题只能扫 mp4 原子字节；审计代理报"音轨标题缺失"不是缺陷
5. **mov_text 不支持样式**（颜色/字号）；要样式只能 ASS 硬字幕烧录
6. **字幕重叠策略**：不重叠优先于"最短显示 0.8s"（无条件让位下一条）
7. **配音槽位演进**：v1 逐单元(句中停顿)✗ → v2 整组连读(节奏错位)✗ → v3 字数比例槽(漂移 5.3s)✗ → **v4 槽位按"句子所覆盖单元的真实时间"插值 + TTS 加速 ≤45% + atempo ≤1.4x** ✓（L4 实测最大漂移 1.37s）
8. **speakable 归一**：ε→伊普西隆、δ→德尔塔、0-1→0、1；数学式全部转口语
9. **维度记号小写 d**（教材为准）；ASR 大写 D 是伪影
10. **units.txt 是唯一时间轴源**：字幕块、配音槽位、审计全部同源
11. **记号一致性**：ℝ^d、(1-ε)^d、√d/2、1/√d 全篇统一
12. **yt-dlp -U 会 403**：用 `python -m pip install -U yt-dlp`
13. **Bash 陷阱**：`ls | head` 吞退出码；PowerShell `$` 变量在 Bash 里被展开 → 复杂命令落盘成脚本执行
14. **中文字幕文件编码**：UTF-8 带 BOM
15. **YouTube 限流 429**（timedtext 端点按 IP）：①延迟重试+`--extractor-retries 3 --retry-sleep 30`；②`pip install curl-cffi`；③拆分下载——视频 `--no-write-subs` 先拿，字幕稍后 `--skip-download` 补；④节奏拉开 2-3 讲。字幕彻底拿不到时走 **asr-fallback.md**。ConnectionReset 10054 多半是 VPN 断了，提醒用户
16. **SRT 修正后必须重封装**：内嵌 mov_text 轨不会自动跟随外挂 SRT
17. **审计提示词写明"软字幕"规格**，否则画面抽帧项必然误报 FAIL
18. **碎片事件自查**：时长 <1s 且中文行无汉字的事件多为滚动字幕残片，并邻或补译后重编号
19. **烧录/验证三坑**：①ASS 厘秒字段严格两位（`毫秒//10` 再拆），错则字幕逐条随机偏移 0~9.9s；②`-ss <偏移> -i` 后滤镜时间戳从 0 起，ASS 绝对时间须减偏移——**任何带 -ss 的烧录都不可信，烧字幕整讲一遍过**；③输入端 `-ss` 抽帧落在关键帧(≈8.3s 网格)造成滞后假象——精确抽帧用 `select='between(pts,N/TB,...)'`+showinfo。同步金标准：配音↔原声 RMS 包络互相关峰在 0s
20. **硬字幕版样式（用户定稿）**：白字+半透明黑底盒(BorderStyle=3, OutlineColour=&H50000000)，中文 22 号单行（**SRT 生成标准是 ≤32 字/≤2 行、行宽 17；35 字只是硬字幕 22 号的实测容纳上限，别把 35 当 SRT 标准**），英文 15 号，MarginV=12；中英行按"是否含 CJK 字符"分类（希腊字母公式行归英文）

## 21-24（2026-12-11 对抗式评审新增）

21. **磁盘与路径预算**：单讲全流程峰值 ≈3.5GB（下载 0.45G + dub_full.wav ~280M + clips + slice + 成品），烧录批 4 路并行再加 4×成品体积(≈1.7GB)——**开工前确认 ≥10GB 空闲**；路径长度预算 ≤250 字符（L8 真实路径成品名已达 258，再深一层即超 Windows MAX_PATH）
22. **烧录被 kill 后**：ffmpeg 孤儿进程仍存活，重跑删 `_hard_tmp.mp4` 会 PermissionError——先 `taskkill /IM ffmpeg.exe /F` 再重跑；burn_all_hard.py 已内置失败清理与非零退出码
23. **gen_dub 崩溃恢复**：slots.txt 在 m4a 成功后才写（旧版先写 slots 后转 m4a，中途崩溃会留"新槽位+旧配音"错配对，check_sync 验不出）；dub_clips 里的 mp3 按"文本指纹"复用，重跑只合成缺句
24. **字幕"拿不到"≠"没有"**：yt-dlp 日志报 429 是限流（走 §15 分级），报 "no subtitles" 才走 ASR 兜底；误判会把 25-50 分钟 whisper 浪费在其实存在的字幕上。ASR 音轨选择：**新下载视频通常单音轨用 `-map 0:a:0`**；重处理已配音成品才用 `-map 0:a:1`；whisper 检测到非英语自动退出（防幻觉文本静默流入翻译）

## 防线（脚本内置，别删）

- zh_p/en_fix_p/dub_p 的 `编号|文本` 解析：格式错/编号重复一律硬报错（重复=子代理区间重叠，静默覆盖曾产出错文）；多余编号警告、缺失编号硬报错
- check_sync.py 两参数必填（漏传视频秒数=按错误基准审计）；burn_all_hard.py 目标目录无 `NN - ` 文件夹时报错而非空跑；烧录失败累计非零退出码；SRT 比成品新强制重烧

## 验证方法速查

- 时长/流结构：`ffmpeg -i`，成品与源差 <0.5s；硬字幕版 3 流（视频+双音轨），软字幕版 4 流
- SRT 完整性：BOM、编号连续、时间单调、重叠=0、末条 ≤ 视频时长
- 精确抽帧：`-vf "select='between(pts,N/TB,N+0.06/TB)',showinfo" -vsync 0 -frames:v 1 -update 1 out.png`，showinfo 打印真实 pts_time
- 配音↔原声偏移：两条音轨各解 16kHz mono RMS 包络(0.25s hop)，FFT 互相关，峰在 0s=同步
- 抽帧比对：从 SRT 预测该时刻事件文本，与帧内字幕逐字比对
