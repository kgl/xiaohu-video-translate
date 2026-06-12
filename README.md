# xiaohu-video-translate

> 一句話把外語影片變成**帶中文字幕的影片 + 中文文稿**。下載、轉寫、翻譯、潤色、燒錄，一條龍跑完，全程本地，轉寫不花一分錢 API 費。
> One sentence turns a foreign-language video into a **Chinese-subtitled video + a clean transcript**. Download → transcribe → translate → polish → burn-in, end to end, all local, zero transcription API cost.

**語言 / Language:** [中文](#中文) ｜ [English](#english)

這是一套 AI 程式設計命令列工具用的**技能（Skills）**。它本質是「指令碼 + 一份說明書」，**不綁死任何一家**：[Claude Code](https://claude.com/claude-code)、OpenClaw（小龍蝦）、Gemini CLI、Codex 都能用。裝好後你不用記任何命令，直接說一句「把這個連結翻譯成中文字幕影片」，剩下的它全自動做完。

---

## 中文

### 一條龍工作流

它把原本要開四五個軟體、來回折騰一兩個小時的活，串成一條全自動流水線：

```
影片連結/本地檔案
      │
      ▼
  ① 下載  ──►  ② 提取音訊 + Whisper 轉寫  ──►  ③ 翻譯  ──►  ④ 潤色  ──►  ⑤ 燒錄字幕
      │                  （詞級時間戳）          （任意外語→中文）  （斷句/去標點/對軸）      │
      │                                                                                ▼
      └──────────────────────────────────────────────►  帶中文字幕的影片 + Markdown 文稿
```

你只管說一句話，五步它自己走完。中間任何一步要調整（雙語、不要水印、快速模式），對它說就行。

### 支援多語種

不挑語言。**英語、日語、韓語、法語、西班牙語……只要 Whisper 聽得懂的，都能轉成中文字幕。** Whisper 自動識別原語種，翻譯環節把任意外語翻成中文。中文影片則只做轉寫和文稿，不走翻譯。

### 字幕兩種選

- **純中文**：畫面乾淨
- **中英雙語**：中文大、英文小，主次分明（用真正的 ASS 字幕做字號反差，SRT 做不到這個），適合順便練聽力

### 為什麼用它

- **本地、免費、能離線**：轉寫用 [Whisper](https://github.com/openai/whisper)（蘋果晶片走 MLX + Metal GPU 加速），在你電腦裡完成，不上傳、不收費。翻譯複用你已經在用的 AI，不用再單獨買翻譯 API。
- **時間戳是真的準**：拿詞級時間戳按「句子 + 停頓」切分，字幕不會跑在說話人前面，也不會半句甩到下一條。
- **字幕是給人看的**，不是機翻直出：自動糾正轉寫聽錯的專有名詞（Claude 常被聽成 cloud、MCP 被聽成 NCP），按語義斷句，術語保留英文。
- **燒字幕 + 水印一次編碼完成**，不掉畫質。

### 它其實是三個技能

| 技能 | 職責 |
|------|------|
| **xiaohu-video-md** | 總指揮。下載 / 提音訊 / Whisper 轉寫 / 呼叫潤色 / 燒字幕 / 出 Markdown |
| **xiaohu-subtitle-polish** | 字幕翻譯與潤色。糾錯、翻譯、斷句、去標點、時間戳對齊、雙語 ASS |
| **xiaohu-video-download** | 純下載工具。下影片 / 下音訊 / 下播放列表 / 給本地影片燒字幕 |

翻譯管線由 `xiaohu-video-md` 總排程，翻譯那一步它自己會去叫 `xiaohu-subtitle-polish`。三個技能各自獨立，也可單獨用。

### 演示案例

同一段 a16z 英文訪談，翻成中 / 日 / 韓 / 阿 / 法 5 種語言的雙語字幕——各語種譯文在上、英文原文在下，從右往左書寫的阿拉伯語也排得整整齊齊：

![多語言雙語字幕對比](assets/demo-multilang.jpg)

燒進畫面後的中英雙語字幕（中文大、英文小，貼底不擋人）：

![中英雙語字幕實拍](assets/demo-bilingual.jpg)

### 支援哪些 AI 程式設計工具

核心是指令碼 + 說明書（每個技能的 `SKILL.md`），**任何能讀技能/指令檔案、又能跑命令的 AI 程式設計工具都能驅動它**。各家載入方式不同：

- **Claude Code**：原生技能。`install.sh` 直接把三個技能裝進 `~/.claude/skills/`
- **OpenClaw（小龍蝦）**：同樣是技能制，按它的 `openclaw skills` 方式裝入即可
- **Gemini CLI**：倉庫自帶 `gemini-extension.json`，作為 extension 載入
- **Codex 等其他**：把對應技能的 `SKILL.md` 餵給它當規則，讓它照著呼叫 `scripts/` 裡的指令碼；或者直接手動跑指令碼

下面的安裝步驟以 Claude Code 為例，其他工具把"複製到 `~/.claude/skills/`"換成各自的技能目錄即可。

### 安裝

#### 一、macOS（最順，尤其是 Apple Silicon）

```bash
# 1. 基礎工具（沒裝 Homebrew 先去 brew.sh 裝）
brew install yt-dlp ffmpeg

# 2. 轉寫引擎（Apple Silicon 選 mlx-whisper，走 GPU 加速最快）
pip3 install --break-system-packages mlx-whisper
# 非 Apple Silicon 的 Mac 用兜底引擎：
# pip3 install --break-system-packages faster-whisper

# 3. 裝技能
git clone https://github.com/xiaohuailabs/xiaohu-video-translate.git
cd xiaohu-video-translate
bash install.sh
```

然後在 `~/.claude/skills/xiaohu-video-md/config.json` 把 `output_dir` 改成你的絕對路徑。MLX 模型首次執行會自動從 HuggingFace 下載（約 1.5GB），**不用手動下載**。

> `whisper-cpp` 是個**可選的備份轉寫引擎**，預設走 mlx-whisper / faster-whisper 就不用裝它。只有想用 whisper-cli（純轉文字最快）時才 `brew install whisper-cpp`，並把 ggml 模型下到 `~/.cache/whisper-cpp/`（命令見各技能的 `初始化.md`）。

#### 二、Windows

這套工具是按 Mac 調的，Windows 上能跑，但有**三處真實區別**，別照搬 Mac 步驟。

**最省事：用 WSL（Windows 裡的 Linux 子系統）。** 裝好 WSL2 + Ubuntu 後，基本等同 Linux：

```bash
sudo apt update && sudo apt install -y ffmpeg
pip3 install yt-dlp faster-whisper        # Windows 沒有 Apple GPU，用 faster-whisper
git clone https://github.com/xiaohuailabs/xiaohu-video-translate.git
cd xiaohu-video-translate && bash install.sh
```

**原生 Windows（不用 WSL）要注意三點：**

1. **轉寫引擎用 faster-whisper**，不要裝 mlx-whisper（MLX 只支援蘋果晶片）。指令碼檢測到沒有 MLX 會自動降級到 faster-whisper：
   ```powershell
   pip install yt-dlp faster-whisper
   winget install Gyan.FFmpeg        # 或用 scoop / choco 裝 ffmpeg
   ```
2. **`install.sh` 是 bash 指令碼**，原生 Windows 用 Git Bash 跑，或者手動把 `skills/` 下三個資料夾複製到你的工具技能目錄，再把每個 `config.example.json` 複製成 `config.json`。
3. **燒字幕的中文字型要換**：腳本里預設用 Mac 的蘋方（PingFang TC）。Windows 上沒有這個字型，中文會顯示成方塊。把燒錄命令裡的 `FontName=PingFang TC` 換成 `FontName=Microsoft YaHei`（微軟雅黑，Windows 自帶），水印字型路徑換成 Windows 字型（如 `C:/Windows/Fonts/msyh.ttc`）。

> 字型這一條對 Linux 也一樣：Linux 沒有蘋方，需要裝並改用 Noto Sans CJK 之類的中文字型。

#### 三、Linux

跟 Windows 的 WSL 步驟一致：`apt install ffmpeg` + `pip install yt-dlp faster-whisper`，燒字幕時把字型換成系統自帶的中文字型（如 Noto Sans CJK）。

> 想讓燒字幕在 Windows / Linux 上**自動選對字型、開箱即用**？歡迎提 issue，這塊正在做跨平臺適配。

### 怎麼用

裝好後**重啟你的 AI 程式設計工具**，然後用大白話說：

| 你說的話 | 它做的事 |
|---------|---------|
| `把這個連結翻譯成中文字幕影片 https://youtu.be/xxxx` | 全流程：下載→轉寫→翻譯→燒字幕→出文稿 |
| `翻譯這個日語影片，要中英雙語字幕 https://...` | 同上，多語種源，雙語字幕 |
| `把這個影片轉成文字 https://...` | 只出 Markdown 文稿，不燒字幕 |
| `給我本地這個影片加中文字幕 ~/Movies/talk.mp4` | 本地檔案直接處理 |
| `下載這個影片 https://...` | 只下載影片 + 外掛字幕 |
| `用快速模式轉寫 https://...` | 換更快但略低精度的模型 |
| `翻譯時不要水印` | 關掉水印 |

抖音影片第一次用要先登入一次：執行一次 `python3 ~/.claude/skills/xiaohu-video-md/scripts/douyin_login.py`，彈出的瀏覽器裡掃碼登入，登入態只存在你本機。

### 常見問題

- **YouTube 下載報 403 / SABR / PO Token？** 指令碼會自動從瀏覽器讀 cookies 重試（預設 Chrome）。還不行就掛代理：給指令碼加 `--proxy http://127.0.0.1:7890`。
- **燒出來的中文字幕是方塊？** 多半是字型問題：macOS 用蘋方，Windows 改微軟雅黑，Linux 改 Noto Sans CJK（見上方安裝說明）。
- **字幕跑在說話人前面 / 半句擠一起？** 本工具用詞級時間戳按句子和停頓切，正常不會；個別片段不對多半是 BGM 太響導致 Whisper 誤判，可要求重轉。
- **抖音報未登入？** 重跑一次 `douyin_login.py`。

### License

[MIT](./LICENSE)。字幕樣式、水印預設值隨意改。注意：**不要把你自己的 `config.json` 或抖音登入態提交到任何公開倉庫**（`.gitignore` 已預設排除）。

---

## English

A set of **Skills** for AI coding CLIs that turn any foreign-language video into a Chinese-subtitled video plus a clean transcript — download, transcribe, translate, polish, and burn-in, end to end. It's just scripts + a skill instruction file, **not locked to any single tool**: [Claude Code](https://claude.com/claude-code), OpenClaw, Gemini CLI, Codex all work.

### End-to-end pipeline

```
video URL / local file
        │
        ▼
  ① download → ② audio + Whisper transcribe → ③ translate → ④ polish → ⑤ burn-in subtitles
                   (word-level timestamps)    (any language→中文)  (line-break/align)      │
        │                                                                                  ▼
        └────────────────────────────────────────►  Chinese-subtitled video + Markdown transcript
```

### Multi-language

Not English-only. **English, Japanese, Korean, French, Spanish… anything Whisper can hear gets translated into Chinese.** Whisper auto-detects the source language; the polishing step translates any of them into Chinese.

### Why

- **Local, free, offline-capable.** Transcription runs on [Whisper](https://github.com/openai/whisper) (MLX + Metal GPU on Apple Silicon); translation reuses the AI you already have. No paid transcription/translation API.
- **Accurate timestamps** — word-level, cut by sentence + pause, so subtitles don't run ahead of the speaker.
- **Human-grade subtitles** — fixes ASR mishears, breaks lines by meaning, keeps technical terms in English. Bilingual mode uses real ASS for a true size contrast (Chinese large, English small).
- **Burn-in + watermark in one encode.**

### The three skills

| Skill | Role |
|-------|------|
| **xiaohu-video-md** | Orchestrator: download / audio / Whisper / call the polisher / burn-in / Markdown |
| **xiaohu-subtitle-polish** | Subtitle translation & polishing: fixes, translation, line-breaking, timestamp alignment, bilingual ASS |
| **xiaohu-video-download** | Pure downloader: video / audio / playlists / burn subs onto a local file |

### Demo

One a16z English talk, subtitled into 5 languages — Chinese / Japanese / Korean / Arabic / French — each translation on top, the English original below. Even right-to-left Arabic lines up cleanly:

![Multi-language bilingual subtitles](assets/demo-multilang.jpg)

Burned into the frame (Chinese large, English small, pinned to the bottom):

![Bilingual subtitles in a real video](assets/demo-bilingual.jpg)

### Which AI coding tools

The core is scripts + a `SKILL.md` per skill — **any agent that can read a skill/instruction file and run shell commands can drive it.** Loading differs per tool:

- **Claude Code** — native skills; `install.sh` drops them into `~/.claude/skills/`
- **OpenClaw** — also skill-based; install via its `openclaw skills`
- **Gemini CLI** — a `gemini-extension.json` is included
- **Codex & others** — feed the `SKILL.md` as instructions and let it call the `scripts/`, or run the scripts directly

### Install

**macOS (best, especially Apple Silicon):**

```bash
brew install yt-dlp ffmpeg
pip3 install --break-system-packages mlx-whisper   # or faster-whisper on non-Apple-Silicon
git clone https://github.com/xiaohuailabs/xiaohu-video-translate.git
cd xiaohu-video-translate && bash install.sh
```

**Windows** — this project is tuned for Mac. Easiest path is **WSL2 + Ubuntu**, then it behaves like Linux. For native Windows, three differences:

1. Use **faster-whisper**, not mlx-whisper (MLX is Apple-Silicon-only; the script auto-falls-back): `pip install yt-dlp faster-whisper` + `winget install Gyan.FFmpeg`
2. `install.sh` is bash — run it under Git Bash, or manually copy the three `skills/` folders into your tool's skill directory and copy each `config.example.json` to `config.json`
3. Swap the burn-in font: change `FontName=PingFang TC` to `FontName=Microsoft YaHei`, and the watermark font path to a Windows font (e.g. `C:/Windows/Fonts/msyh.ttc`)

**Linux** — same as WSL: `apt install ffmpeg` + `pip install yt-dlp faster-whisper`, and use a CJK font (e.g. Noto Sans CJK) for burn-in.

Then set `output_dir` (absolute path) in `~/.claude/skills/xiaohu-video-md/config.json`. The MLX model auto-downloads on first run — no manual download needed.

> `whisper-cpp` is an **optional fallback engine**; the default mlx-whisper / faster-whisper path doesn't need it. Only `brew install whisper-cpp` (and download the ggml models to `~/.cache/whisper-cpp/`) if you specifically want whisper-cli for fastest text-only transcription.

### Usage

Restart your AI tool, then just say:

- *"Translate this link into a Chinese-subtitled video: https://youtu.be/xxxx"*
- *"Translate this Japanese video with bilingual subtitles: https://..."*
- *"Just transcribe this to text: https://..."*
- *"Add Chinese subtitles to my local file ~/Movies/talk.mp4"*

### License

[MIT](./LICENSE). Don't commit your own `config.json` or any Douyin login state to a public repo (already excluded by `.gitignore`).
