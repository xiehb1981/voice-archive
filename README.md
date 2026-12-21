# 通话档案 voice-archive

本地化的通话录音归档与检索系统：**录音 → 转写 → 声纹标注 → 规则抽取 →（可选）LLM 精炼 → 可检索 PWA**。

- 转写与声纹全部在本机完成（[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)）
- 只有可选的 LLM 精炼步骤会出站，可完全关闭
- 数据是明文 JSON / JSONL，方便二次开发与备份

> 仓库内**不包含任何真实录音、联系人、电话号码、客户名单或 API 密钥**；`scripts/seed_demo.py` 生成的全部是虚构示例数据。

---

## 为什么做 / 与现有开源项目的关系

截至 2026-12，开源社区已有不少成熟的"音频转写 / 会议纪要"项目，但**面向"个人通话录音档案"的窄场景工具较少**：

| 项目 | 定位 | 与本项目的区别 |
|---|---|---|
| [k2-fsa/sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) | 本地 ASR / TTS / VAD / 说话人嵌入工具链 | 底层引擎，**本项目直接依赖它**（SenseVoice + CAM++ + Silero VAD） |
| [m-bain/whisperX](https://github.com/m-bain/whisperX) | Whisper + 词级时间戳 + 说话人分离 | 通用转写流水线，需要 GPU/较大模型；本项目轻量、面向手机/边缘设备 |
| [MahmoudAshraf97/whisper-diarization](https://github.com/MahmoudAshraf97/whisper-diarization) | Whisper + 说话人分离脚本 | 偏研究脚本；本项目带完整的档案管理与 PWA |
| [rishikanthc/Scriberr](https://github.com/rishikanthc/Scriberr) | 自托管 AI 音频转写与摘要（Go + Web UI、队列） | 通用会议/音频工作台；本项目针对"按联系人归档 + 我/对方声纹标注 + 待办" |
| [murtaza-nasir/speakr](https://github.com/murtaza-nasir/speakr) | 个人自托管音频转写与 AI 笔记 Web 应用 | 功能相近但更重；本项目无数据库、单机 JSON 存储、可跑在 Android |
| [attevon-llc/OpenTranscribe](https://github.com/attevon-llc/OpenTranscribe) | 自托管转写与媒体分析平台（Docker、GPU、声纹、语义搜索） | 平台级方案；本项目是一个 `python bin/serve.py` 即可运行的轻量方案 |
| [thewh1teagle/vibe](https://github.com/thewh1teagle/vibe) | 桌面端离线转写 | 桌面 GUI；本项目是浏览器 PWA + 自动化流水线 |
| [uzzal-mondal/Calllog-Management](https://github.com/uzzal-mondal/Calllog-Management) | Android 通话记录（call log）管理应用 | 管理通话记录条目；本项目管理的是**通话录音**及其转写、摘要、待办 |

**结论**：通用转写/会议纪要赛道已有成熟项目，直接重造轮子意义有限；本项目的差异点是 **本地通话录音 + 按联系人归档 + 声纹区分"我/对方" + 在会话中改错字自动学习术语 + 规则/LLM 待办抽取 + 离线 PWA** 的组合，适合"手机本地、隐私优先、轻声量运维"的个人/小团队场景。

---

## 核心特性

- **本地转写**：SenseVoice（ONNX），支持中文，带 VAD 分段与时间戳
- **声纹标注**：CAM++ 嵌入 + 多锚点阈值（`me` / `other` / `unknown`），
   telephone 与 VoIP 录音**分库匹配**（实测跨信道声纹不可靠）
- **三层信息抽取**：
  1. 规则层（零成本）：金额、日期、待办句、联系人提及、关键词
  2. 术语纠错：网页上直接改错字 → 自动学习成替换规则（全局/按说话人分组，拉丁字母边界安全）
  3. LLM 精炼（可选）：同音纠错 + 摘要 + 待办（`LLM_KEY` 未配置时自动跳过）
- **PWA 界面**：时间线 / 人物 / 待办三个页签，支持搜索、按人筛选、音频分段播放
- **待办管理**：从转写抽取待办，可在网页上编辑/完成/删除，支持按人批量操作
- **重新抽取待办**：已有转写或人工改错（含网页分段修改）后，可不重新转写、一键重新抽取待办；可指定全部/单个文件/联系人/日期，保留待办完成与删除状态
- **轻量部署**：纯 Python + 标准库 HTTP 服务，无数据库；可跑在 Android 手机（Termux/容器）或任意 Linux 小主机

---

## 架构与流水线

```
录音目录（Call/ 与 VoIP Recorder/）
   │  probe.py（inotify 监听）或 bulk.py（批量扫描）
   ▼
out/transcripts/*.json + out/index.jsonl
   │  rules.py（金额/日期/待办/关键词）
   ▼
out/enriched.jsonl
   │  apply_fixes.py（术语替换，长词优先）
   ▼
out/fixed.jsonl
   ├─ calibrate.py → build_anchor.py → speaker_label.py → out/labels.jsonl
   ├─ llm_build2.py（可选，需 LLM_KEY）      → out/llm_v2.jsonl
   ├─ speaker_customers.py（客户统计）        → out/speaker_customers.json
   ├─ reextract_todos.py（按需重新抽取待办）
   └─ todos_build.py（待办汇总）              → out/todos.json
                         │
                         ▼
              serve.py + pwa/  →  http://127.0.0.1:8090
```

目录结构：

```
voice-archive/
├── bin/
│   ├── config.py            统一配置（环境变量优先）
│   ├── common.py            解码 / VAD / 声纹 / ASR 封装
│   ├── bulk.py              批量转写（断点续跑）
│   ├── process_one.py       单文件即时处理（probe 触发）
│   ├── probe.py             录音目录 inotify 监听
│   ├── rules.py             L1 规则层
│   ├── apply_fixes.py       术语替换（字母边界安全）
│   ├── fix_engine.py        错字学习（网页修改 → 规则）
│   ├── calibrate.py         声纹聚类标定（找"我"）
│   ├── build_anchor.py      从标定结果生成声纹锚点
│   ├── speaker_label.py     全量声纹标注
│   ├── speaker_customers.py 按说话人统计客户
│   ├── llm_build.py / llm_build2.py / llm_todo.py   LLM 精炼
│   ├── todo_extract.py      单条录音待办重抽取逻辑
│   ├── reextract_todos.py   重新抽取待办（CLI）
│   ├── todos_build.py       待办重建
│   ├── rebuild_blocks.py    按说话人重建转写块
│   ├── voice_learn.py       改名队列 → 声纹库
│   ├── wx_vp_build.py       网络通话声纹库重建
│   ├── clip.py              按文本定位导出音频片段
│   ├── daily.py             每日维护
│   ├── daily_daemon.sh      定时守护（每小时增量 / 每日全量）
│   ├── catchup.sh           补跑积压录音
│   └── serve.py             PWA 服务 + 数据 API
├── pwa/                     网页前端（PWA，可添加到主屏）
├── scripts/
│   ├── seed_demo.py         生成虚构示例数据
│   └── smoke_test.py        冒烟测试
├── requirements.txt
└── LICENSE
```

---

## 快速开始（示例数据，无需模型与录音）

```bash
git clone https://github.com/xiehb1981/voice-archive.git
cd voice-archive
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python scripts/seed_demo.py        # 生成 3 条虚构示例数据到 out/
python bin/serve.py 8090           # 打开 http://127.0.0.1:8090
python scripts/smoke_test.py       # 自动化冒烟测试
```

> 示例数据全部虚构，**不含音频文件**，点击播放不会出声；页面上的数据均标注为演示用途。

---

## 完整安装

### 1. 依赖

- Python 3.10+
- `pip install -r requirements.txt`
- 模型文件放进 `models/`（或用 `VA_MODEL_DIR` 指定目录）：

| 文件名 | 用途 | 来源建议 |
|---|---|---|
| `model_sv.onnx` | SenseVoice 语音识别 | [sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases) 的 SenseVoice 模型（下载后重命名/复制为 `model_sv.onnx`） |
| `tokens.txt` | SenseVoice 词表 | 同上 |
| `campplus.onnx` | CAM++ 声纹嵌入 | sherpa-onnx 的 3D-Speaker CAM++ 模型（重命名为 `campplus.onnx`） |
| `silero_vad.onnx` | Silero VAD | sherpa-onnx / [silero-vad](https://github.com/snakers4/silero-vad) |

模型具体下载地址以 sherpa-onnx 官方发布页为准；本项目按上述文件名加载。

### 2. 录音目录与命名

默认读取 `~/Recordings`，可通过 `VA_REC_DIR` 指定。目录与命名约定：

| 类型 | 子目录 | 文件名示例 |
|---|---|---|
| 电话录音 | `Call/` | `通话 张三_260101_100000.m4a` |
| 网络通话 | `VoIP Recorder/` | `微信_260101_110000.m4a` |

格式：AAC，48kHz，单声道（`common.py` 会重采样到 16kHz）。
命名解析在 `bin/common.py::parse_name`，如你的录音命名不同可自行调整正则。

### 3. 配置（环境变量）

| 变量 | 默认值 | 说明 |
|---|---|---|
| `VA_ROOT` | 仓库根目录 | 输出目录 `out/`、日志 `logs/`、前端 `pwa/` 的根 |
| `VA_REC_DIR` | `~/Recordings` | 原始录音根目录（其下为 `Call/`、`VoIP Recorder/`） |
| `VA_MODEL_DIR` | `<VA_ROOT>/models` | ONNX 模型目录 |
| `VA_PYTHON` | 当前解释器 | 守护脚本中调用 Python 的路径 |
| `VA_PORT` | `8090` | 网页服务端口（也可用命令行参数覆盖） |
| `LLM_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容接口地址 |
| `LLM_MODEL` | `deepseek-chat` | 模型名 |
| `LLM_KEY` | 空 | 未设置时跳过所有 LLM 步骤 |
| `VA_LLM_ENV` | `<VA_ROOT>/.env` | 从文件读取 `LLM_KEY=`（该文件已被 .gitignore） |
| `VA_UI_DUMP_URL` / `VA_UI_TOKEN(_FILE)` | 空 | 可选的界面文字抓取（默认关闭） |
| `VA_CALIB_FILES` | 空 | `calib_audio.py` 的候选样本路径（冒号分隔） |

示例 `.env`（不要提交到版本库）：

```dotenv
LLM_KEY=<你的密钥>
LLM_BASE=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
```

### 4. 运行处理流水线

```bash
# 1) 批量转写新增录音
python bin/bulk.py --threads 2

# 2) 规则层：金额/日期/待办/关键词
python bin/rules.py

# 3) 术语替换（可选，需 out/term_fixes.json）
python bin/apply_fixes.py

# 4) 声纹：首次需要标定「我」
python bin/calibrate.py          # 输出 calib_segments.jsonl / calib_emb.npy
python bin/build_anchor.py       # 生成 voiceprint.npy / anchor_multi.npy
python bin/speaker_label.py      # 全量标注 → labels.jsonl
python bin/rebuild_blocks.py     # （可选）按说话人重建转写块

# 5) 客户统计（可选，需 out/customer_mentions.json）
python bin/speaker_customers.py

# 6) LLM 精炼（可选；没有 LLM_KEY 会自动跳过）
LLM_KEY=<你的密钥> python bin/llm_build2.py

# 7) 待办汇总
python bin/todos_build.py

# 7.1) 只重新抽取待办（不重新转写；见下方「重新抽取待办」）
python bin/reextract_todos.py --all --mode rule

# 8) 启动网页服务
python bin/serve.py 8090
# 或后台重启
bash bin/restart.sh
```

### 4.1 重新抽取待办事项（不重新转写）

当已有转写、或你在网页上改过识别文本/术语之后，可以只重新抽取待办，不必重新跑 ASR：

```bash
# 全部录音：有 LLM_KEY 时自动走 LLM，否则回退规则层
python bin/reextract_todos.py --all

# 只处理某个录音 / 某个联系人 / 某个日期之后
python bin/reextract_todos.py --file "通话 张三_260101_100000.m4a"
python bin/reextract_todos.py --who 张三 --since 2026-01-01

# 指定抽取方式
python bin/reextract_todos.py --all --mode rule    # 仅规则层，零成本
python bin/reextract_todos.py --all --mode llm     # 强制 LLM（需要 LLM_KEY，有调用成本）
python bin/reextract_todos.py --all --dry-run      # 只预览不写入
```

- 文本来源：优先使用网页修改后的分段文本（`out/overrides.json` 的 `seg_text`），其次 `text_fixed` / `text`
- 写回位置：`out/fixed.jsonl` 的 `l1.todos`，以及已存在的 `out/llm_v2.jsonl` / `out/llm_all.jsonl` 记录（保留摘要与纠错）
- 最后自动重建 `out/todos.json`；`out/todo_state.json` 中已有的完成/删除状态按待办 id 保留
- 网页详情页「待办」区域也提供 **↻ 重新抽取** 按钮（调用同一逻辑）
- HTTP API：`POST /api/todos/reextract`，请求体 `{"file": "<录音完整路径>", "mode": "auto|rule|llm"}`

### 5. 自动化

- **监听新录音**：`python bin/probe.py`（inotify 监听 `Call/` 与 `VoIP Recorder/`，新录音写完 8 秒后自动处理）
- **定时维护**：`bash bin/daily_daemon.sh`（每小时增量转写/规则/待办；每天 `FULL_HOUR`，默认 03 点跑全量含声纹与 LLM）
- **补跑积压**：`bash bin/catchup.sh`
- 这些脚本是**常驻/定时进程**，是否启用、如何交给 systemd/cron 由使用者自行决定；本项目不自动安装任何常驻服务。

---

## 数据文件说明（`out/`）

| 文件 | 内容 |
|---|---|
| `index.jsonl` | 转写索引：`file`, `meta{kind,who,date,time,file}`, `dur`, `text`, `sha1`, `size` |
| `transcripts/{kind}_{basename}.json` | 分段时间戳文本 `segments[{start,end,text}]` |
| `enriched.jsonl` / `fixed.jsonl` | 叠加规则抽取 `l1` 与术语替换 `text_fixed` |
| `labels.jsonl` | 声纹标注 `segments[{start,dur,score,label}]`，`label ∈ me/other/unknown` |
| `todos.json` | 待办清单（`id,file,who,date,time,text,quote,status`） |
| `todo_state.json` | 待办状态：`pending / done / deleted` |
| `terms_v2.json` | 术语表：`{"global": {错:正}, "by_speaker": {联系人: {错:正}}}` |
| `customers.json` | 客户主数据：`[{"code","name","aliases"}]`（可选） |
| `customer_mentions.json` | 每条录音提及的客户：`[{"file","customers":[],"matches":["客户名|..." ]}]`（可选） |
| `voip_names.json` | 网络通话文件名 → 联系人映射（可选） |
| `contacts_map.json` | 号码/联系人名映射（网页改名时写入） |
| `overrides.json` | 网页上对文本/待办/关键词的人工修改 |
| `llm_v2.jsonl` | LLM 精炼结果（`fixes/todos/summary`，可选） |
| `wx_labeled.json` | 人工确认的网络通话声纹样本清单（`[{"name","wav"}]`） |

所有 `out/`、`logs/`、`models/`、`.env` 均在 `.gitignore` 中，不会被提交。

---

## 使用说明

### 网页版（PWA）

浏览器打开 `http://127.0.0.1:8090`，点击"添加到主屏幕"可当 App 用。三个页签：

- **时间线**：按日期查看通话，点 ▶ 播放，点卡片看详情
- **人物**：按联系人查看通话记录、待办、常聊关键词
- **待办**：完成 / 删除 / 按人物筛选 / 批量操作

详情页支持：
- 点击分段文字从对应时间点播放
- 直接修改识别错的文字 → 自动学习为术语规则（按该联系人分组）
- 编辑待办、关键词、联系人名称

### 已知限制

- 重新抽取的前提是 `out/fixed.jsonl` 存在；如果是全新仓库，请先运行 `bulk.py` / `rules.py` / `apply_fixes.py`
- LLM 抽取待办仍有召回/精度限制（原项目实测约 50%），建议页面人工筛；`--mode rule` 为零成本回退

- **跨信道声纹匹配不可靠**：同一人在电话网络与网络通话下的声纹差异可能大于不同人，因此本项目电话与网络通话分别使用独立声纹库
- 多人（三方）通话无法自动分离说话人
- 网络通话录音文件名若不含对方姓名，需要人工确认种子样本后建立声纹库（`wx_labeled.json` → `wx_vp_build.py`）
- 录音命名需符合默认规则或自行调整 `parse_name`

---

## 隐私与合规

- 本项目只处理**你有权处理**的通话录音；录音与转写涉及他人隐私，请遵守所在地法律法规，必要时告知通话对方
- 服务默认只监听 `127.0.0.1`，不会主动暴露到公网；如需远程访问请自行加反向代理与鉴权
- 只有启用 LLM 步骤时，转写文本才会发送到你配置的 LLM 服务商；不配置 `LLM_KEY` 即可完全离线
- 请勿把 `out/`、`logs/`、`.env`、真实录音提交到版本库（已由 `.gitignore` 排除）

## 本仓库的脱敏说明

本仓库由自用版本整理而来：路径改为环境变量配置、移除了真实联系人与客户信息、移除了个人密钥与本机专用路径、补充了虚构示例数据和冒烟测试。示例数据仅为演示用途。

## 致谢

- [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)：本地 ASR / VAD / 声纹引擎
- SenseVoice、3D-Speaker CAM++、Silero VAD、jieba、PyAV

## License

[MIT](LICENSE)
