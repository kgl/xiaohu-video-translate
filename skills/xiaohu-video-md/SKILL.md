---
name: 影片轉寫
description: "影片轉寫與翻譯工具：抓取字幕/音訊轉寫 → 輸出 Markdown 文件；翻譯影片 → 轉寫+翻譯+燒錄中文字幕。支援精確/快速兩種轉寫模式。當用戶說'影片轉寫''轉寫影片''翻譯影片''影片轉文字''配字幕''加字幕''影片轉markdown'時必須執行完整翻譯管線（提取音訊→Whisper轉寫SRT→呼叫subtitle-polish翻譯→燒錄字幕到影片），不能只輸出文檔。"
---

# 影片轉寫工具

## 適用/能力
- **轉寫出文件**：抓取字幕或音訊轉寫 → 輸出 Markdown 文件（有字幕優先）。
- **翻譯影片**：轉寫 → 翻譯 → 燒錄中文字幕 → 輸出帶字幕的影片檔案。
- 支援精確模式（預設，large-v3-turbo，95% 精度）和快速模式（medium，90% 精度，快 81%）。
- **雙版本輸出**：中文內容生成中文版，非中文內容生成原文版 + 中文翻譯版。

### 意圖識別（必須嚴格遵守）
- 使用者說"轉寫""轉文字""出文檔" → 只生成 Markdown 文件
- 使用者說"翻譯""翻譯影片""配字幕""加字幕" → **必須執行完整的翻譯影片管線**（提取音訊 → Whisper 生成 SRT → 呼叫 subtitle-polish 翻譯 → 燒錄字幕到影片 → 同時生成 Markdown 文件），**不能只輸出文檔就結束**
- 輸入是 URL → 先下載再處理
- 輸入是本地檔案路徑 → 直接處理

### 字幕型別（翻譯管線必須先確認）
- **中文字幕**：只顯示中文翻譯
- **中英雙語字幕**：中文在上，英文在下

**翻譯影片時，除非使用者在對話中明確指定了字幕型別（說了"中文""雙語""中英"等），否則必須用 AskUserQuestion 彈選項讓使用者選擇。** ARGUMENTS 裡的字幕型別不算使用者指定。示例：
```
AskUserQuestion(
  question="選擇字幕型別",
  options=["中文字幕（只顯示中文）", "中英雙語字幕（中文在上，英文在下）"]
)
```

雙語字幕 SRT 格式（每條兩行）：
```
1
00:00:03,660 --> 00:00:06,360
中文翻譯在上面
English original below
```

**雙語燒錄走 ASS，不走 `subtitles` + force_style**（中文大 / 英文小，形成反差）：
- subtitle-polish 翻譯產出「雙語 SRT」（中文在上、英文在下，時間戳一句對一句）後，調指令碼轉雙語 ASS：
  ```bash
  python3 ~/.claude/skills/xiaohu-subtitle-polish/scripts/bilingual_ass.py \
    <雙語SRT> --output <雙語ASS> [--cn-size N] [--height 影片高度]
  ```
- 再用 `ass=<雙語ASS>` 濾鏡燒錄（不是 `subtitles=`）。完整規則見 `xiaohu-subtitle-polish` SKILL.md「雙語字幕模式」段。
- 字號：使用者給了中文字號就傳 `--cn-size`，英文自動按 中文 / 1.7 算；沒給則指令碼按解析度選預設。中文︰英文 ≈ 1.7 是實測乾淨反差。

⛔ **為什麼不用 subtitles force_style 做雙語**：force_style 的 FontSize 對整條統一，做不到一條內中文大英文小；SRT 裡的 inline `{\fsN}` 會被 ffmpeg 剝離（2026-05-31 實測三檔字號 md5 全同）。只有 ASS 喂 libass 才能一條內分字號。
⛔ **ASS FontSize 是相對值不是畫素**：libass 已按影片解析度自動縮放，不要按解析度線性放大（1080p 的 17 乘 2 變 34 會讓 4K 字幕佔滿下半屏）。2026-05-26 Jony Ive 法拉利影片踩坑根治。

## 強制規則（先讀配置再執行）
- 執行任何命令/寫入任何檔案前，必須先讀取本技能目錄 `config.json`，取 `output_dir` 作為 `<輸出根>`（支援 `~` 展開）。
- 文件中的所有 `<輸出根>/...` 在執行前必須替換為真實絕對路徑；禁止把 `<輸出根>` 原樣帶到命令裡執行（否則會寫到當前目錄，表現為“亂儲存”）。
- 若 `config.json` 缺失、`output_dir` 為空/相對路徑/不可寫：立即停止並提示使用者在網頁面板填寫，或用 `--outdir <絕對路徑>` 覆蓋。
- 只有當用戶明確給出“絕對路徑輸出位置”並確認時，才允許寫入使用者指定路徑；否則預設只寫 `<輸出根>/tmp/` 與 `<輸出根>/data/`。

**建議的“輸出根解析”固定前置步驟（避免手打長路徑導致誤寫目錄）**：
```bash
# 在本技能目錄執行
OUTPUT_ROOT="$(python3 - <<'PY'
import json, os
from pathlib import Path

cfg = json.load(open("config.json", "r", encoding="utf-8"))
out = Path(os.path.expanduser(str(cfg.get("output_dir", ""))).strip())
if not out.is_absolute():
    raise SystemExit("config.json: output_dir 必須是絕對路徑或以 ~ 開頭")
print(str(out))
PY
)"
mkdir -p "$OUTPUT_ROOT/tmp" "$OUTPUT_ROOT/data"
echo "OUTPUT_ROOT=$OUTPUT_ROOT"
```
後續所有命令都必須使用 `$OUTPUT_ROOT/...`，不要在命令裡手寫/貼上完整長路徑。

## 通用配置

**路徑說明**：
- **指令碼目錄**：`scripts/`
- **輸出根需顯式配置**：在本技能目錄下 `config.json` 設定 `output_dir=<絕對路徑>`，或呼叫時用 `--outdir <絕對路徑>`（命令列優先）。必須是絕對路徑；`output_dir` 為空/缺失/相對路徑時，指令碼會強制提示使用者輸入絕對路徑並寫回 `config.json`，不會預設回落技能目錄。根目錄下自動建立/使用 `tmp/`（中間產物）和 `data/`（最終產物）。

**轉寫引擎**（預設走指令碼，零配置開箱即用）：
- **預設：MLX Whisper / faster-whisper**（`scripts/transcribe_srt.py`）——首次執行自動從 HuggingFace 下載模型，無需手動準備。所有場景一律首選指令碼。
- **可選備份：whisper-cli**（whisper-cpp）——僅當用戶明確指定、或上面兩個都裝不了時才用。需自行 `brew install whisper-cpp` 並把 ggml 模型下到 `~/.cache/whisper-cpp/`（見 `初始化.md`）：
  - 精確模式：`~/.cache/whisper-cpp/ggml-large-v3-turbo.bin`（預設模型）
  - 快速模式：`~/.cache/whisper-cpp/ggml-medium.bin`（使用者沒有要求不允許使用此模型）

## 輸出路徑選擇邏輯
- 步驟0：先解析輸出根（命令列 `--outdir` → `config.json`），`output_dir` 缺失/無效時立即提示使用者輸入絕對路徑並寫回 `config.json`，未配置不可繼續。
- 預設將結果寫入 `<輸出根>/data/`，不再詢問；使用者指令/工作流若明確指定路徑，優先使用指定路徑（必須是絕對路徑）。

## 轉寫方案選擇邏輯（按場景和時長）

### 燒字幕場景（需要精確時間戳）

根據音訊時長選擇方案：

| 音訊時長 | 方案 | 原因 |
|----------|------|------|
| <2 分鐘 | **faster-whisper** | word-level 精度最高，CPU 幾秒完成 |
| ≥2 分鐘 | **MLX Whisper** | word-level + Metal GPU，速度和精度兼得 |

**faster-whisper 命令**（<2分鐘短影片）：
```bash
python3 scripts/transcribe_srt.py "<輸入檔案>" --output "<輸出檔案>.srt"
```

**MLX Whisper 命令**（≥2分鐘，翻譯管線預設）— 一律走指令碼，不在對話裡現寫 Python：
```bash
python3 scripts/transcribe_srt.py "<輸入檔案>" --output "<輸出檔案>.srt"
# 語種誤判時加 --language en
```
指令碼預設按 Whisper segment 邊界切（不是按字元 greedy 切），下游字幕不會出現夾生幀。

**禁止在燒字幕場景使用 whisper-cli**：沒有 word-level timestamps，字幕會明顯不同步。

### 只出文檔場景（不需要精確時間戳）

默認同樣走指令碼（自動下模型、零配置），轉寫後從 SRT 取純文本（去掉序號和時間戳行）即可：
```bash
python3 scripts/transcribe_srt.py "<輸入檔案>" --output "<輸出檔案>.srt"
```
> 可選備份：若已裝 whisper-cpp 且想要最快的純文本輸出，可用 whisper-cli（需自備 ggml 模型，見上方「轉寫引擎」）：
> ```bash
> whisper-cli -m ~/.cache/whisper-cpp/ggml-large-v3-turbo.bin -t 8 <輸入檔案> -otxt
> # 快速模式（使用者說"快速"/"快"）：把模型換成 ggml-medium.bin
> ```

### 長影片特殊處理（>10分鐘）

- 字幕翻譯必須**分段並行**：每段約 500 條，用並行 Agent 翻譯，翻譯完合併重新編號
- YouTube 影片下載**不要用 `--download-sections`**（會先下完整影片再裁剪，極慢），直接下完整影片後用 ffmpeg `-ss` 裁剪
- 下載解析度一步到位選 1080p，優先 AV1 格式（體積最小）

## 通用 Markdown 生成規則（適用於所有場景）
- 讀取指定文本（清洗後的字幕 `cleaned.txt` 或 Whisper 輸出 txt），嚴禁增刪改原文，只做標點、合句、分段。
- 判定語言：
  - **中文**：合併短句、規範標點、按語義分段，輸出 1 個檔案：`<輸出根>/data/<影片標題>-中文.md`。
  - **非中文**：先按原文語言生成 `<輸出根>/data/<影片標題>-原文.md`（同樣不得增刪改），再按 `非中文翻譯規則.md` 翻譯該原文生成 `<輸出根>/data/<影片標題>-中文.md`。
- 元資訊 front matter：`title`、`source_url`。
- 必須覆蓋全部文本內容，不得遺漏。

## 使用指導

### 抓取字幕（僅限出文檔場景）

**使用場景**：**只出文檔**時，影片有字幕則優先抓取字幕（比 Whisper 快）。
**⛔ 燒字幕場景禁止使用本流程**：YouTube 自動字幕是滾動疊加格式，無法提取乾淨的逐句文本+精確時間戳。燒字幕必須走"翻譯影片管線"用 Whisper 轉寫。

**處理流程**：

1) 先確保輸出根有效（步驟0 已完成）。

2) 僅抓字幕（不下載影片）：
```bash
# 下載 .vtt 字幕（最快）
yt-dlp --skip-download --write-subs --write-auto-subs \
  --sub-lang "zh-Hans,zh-CN,en" \
  -o "<輸出根>/tmp/%(id)s.%(ext)s" \
  "<影片URL>"
```
- 優先下載 .vtt 格式（最快，無需轉換）。
- **兜底機制**：如果字幕下載失敗，自動切換到"無字幕兜底（音訊轉寫）"流程
- YouTube 若缺字幕/需 PO token：**推薦直接用指令碼自動重試並從瀏覽器讀取 cookies**：
```bash
python3 scripts/youtube_subs_download.py "<影片URL>"
```
  - 首次嘗試無 cookies（更快）；失敗後自動 `--cookies-from-browser chrome` 重試。
  - 常用瀏覽器非 Chrome：`python3 scripts/youtube_subs_download.py --browser firefox "<影片URL>"`
  - 仍失敗（PO token / 更強風控）：再提示使用者提供 `--extractor-args "youtube:po_token=..."` 或切換代理後重試。

2) 使用指令碼清洗字幕（**減少 50% tokens 消耗**）：
```bash
# 清洗 vtt/srt → 純文本（每行一句）
# <id>.zh-Hans.vtt 為 yt-dlp 實際輸出的字幕檔名（語言程式碼可能是 zh-Hans、zh-CN 等）
scripts/vtt_to_text.sh "<輸出根>/tmp/<id>.<語言程式碼>.vtt" > "<輸出根>/tmp/cleaned.txt"
```

3) AI 讀取清洗後的文本並生成 Markdown：
- 讀取 `<輸出根>/tmp/cleaned.txt` 全部內容，按“通用 Markdown 生成規則”產出。

### 無字幕兜底（音訊轉寫）

**使用場景**：當影片沒有字幕時，自動提取音訊並用 Whisper 轉寫。

**處理流程**：

1) 提取音訊（截斷標題並去符號，檔名更短）：
```bash
yt-dlp -x --audio-format mp3 --embed-thumbnail --add-metadata \
  --restrict-filenames \
  -o "<輸出根>/tmp/%(title).40s.%(ext)s" \
  "<影片URL>"
```
 - YouTube 若遇 403/SABR：**推薦用指令碼失敗自動讀取瀏覽器 cookies 重試**：
```bash
python3 scripts/youtube_audio_download.py "<影片URL>"
```

2) Whisper 轉寫（預設走指令碼，自動下模型；不指定語言讓其自動檢測中/英/日等）：
```bash
python3 scripts/transcribe_srt.py "<輸出根>/tmp/<audio>.mp3" --output "<輸出根>/tmp/<audio>.srt"
```
> 可選備份：已裝 whisper-cpp 時可用 whisper-cli 直接出 txt（需自備 ggml 模型，見上方「轉寫引擎」）：
> ```bash
> whisper-cli -m ~/.cache/whisper-cpp/ggml-large-v3-turbo.bin -t 8 "<輸出根>/tmp/<audio>.mp3" -otxt
> ```

3) AI 讀取轉寫文本並生成 Markdown：
- 讀取 `<輸出根>/tmp/<audio>.srt`（預設指令碼路線）或 `<audio>.mp3.txt`（whisper-cli 路線），去掉序號和時間戳行得到純文本，按“通用 Markdown 生成規則”產出（`<audio>` 即影片ID）。

### 抖音影片處理

**重要原則**：
- **不要預先檢查**依賴和登入狀態，直接執行主流程
- **遇到錯誤時再檢查**，這樣可以節省時間並提高效率
- 信任環境配置，假設依賴和登入狀態正常
- **輸出根目錄為必填**：需在本技能目錄 `config.json` 設定 `output_dir`（絕對路徑），或呼叫時使用 `--outdir <絕對路徑>`（命令列優先）。缺失/無效時指令碼會提示使用者輸入絕對路徑並寫回 `config.json`。根目錄下使用 `tmp/`、`data/`。
- 抓取使用可見瀏覽器（非 headless）以獲取 aweme detail，指令碼會將連結標準化為 `https://www.douyin.com/video/<ID>`。

**連結格式轉換**（指令碼自動處理）：短鏈需先跳轉取完整 URL；`modal_id` 取 ID 後拼 `/video/ID`；標準 `/video/<ID>` 可直接使用。

**處理流程**：
1) 下載音訊：
```bash
python3 scripts/douyin_download.py <抖音影片URL> --audio
```
輸出：`<輸出根>/tmp/<影片標題>-音訊.m4a`

2) 轉換音訊格式：
```bash
ffmpeg -i "<輸出根>/tmp/<影片標題>-音訊.m4a" -acodec libmp3lame -q:a 2 "<輸出根>/tmp/<影片標題>-音訊.mp3"
```

3) Whisper 轉寫（預設走指令碼，自動下模型）：
```bash
python3 scripts/transcribe_srt.py "<輸出根>/tmp/<影片標題>-音訊.mp3" --output "<輸出根>/tmp/<影片標題>-音訊.srt" --language zh
```
（其他語言可改 `--language en/ja/...`；可選備份引擎 whisper-cli 見上方「轉寫引擎」）

4) 生成 Markdown：
   - 讀取 `<輸出根>/tmp/<影片標題>-音訊.srt`，去掉序號和時間戳行得到純文本，按“通用 Markdown 生成規則”產出（預設中文）。

**錯誤處理**：
- **步驟1失敗（下載音訊）**：
  - 如果報錯 `ModuleNotFoundError: No module named 'patchright'`，讀取 `抖音初始化.md` 安裝依賴
  - 如果報錯 `未檢測到瀏覽器登入狀態`，執行 `python3 scripts/douyin_login.py` 進行登入
  - 其他錯誤 → 讀取 `抖音初始化.md` 檢視技術細節和解決方案
- **其他步驟失敗** → 讀取 `抖音初始化.md` 檢視技術細節和解決方案

### 翻譯影片管線（完整流程）

**觸發條件**：使用者說"翻譯影片""翻譯該影片""配字幕""加字幕"等——最終目標 = 輸出一個帶中文字幕的影片檔案（同時生成 Markdown 文件）。

**⛔ 鐵律：翻譯管線的英文 SRT 只能由 Whisper 轉寫生成，禁止使用 YouTube 自動字幕（yt-dlp --write-auto-subs）。**
原因：YouTube 自動字幕是滾動疊加格式（每條包含前一條文本），無法提取乾淨逐句文本+精確時間戳，導致燒錄後字幕不同步。Whisper word-level timestamps 是唯一可靠的時間源。

**輸入判斷**：
- URL → 先用 yt-dlp / douyin_download 下載**影片檔案**到 `<輸出根>/tmp/`（只下影片，不抓字幕）
- 本地檔案路徑 → 直接使用

**管線步驟**：

#### 步驟 0：確認字幕型別（⛔ 門控，必須在任何其他步驟之前執行）

使用者在對話中明確指定了字幕型別（說了"中文""雙語""中英""bilingual"等）→ 按使用者指定的型別執行。
**其他所有情況 → 必須用 AskUserQuestion 彈選項**：
```
AskUserQuestion(
  question="選擇字幕型別",
  options=["中文字幕（只顯示中文）", "中英雙語字幕（中文在上，英文在下）"]
)
```
**⛔ 禁止繞過**：ARGUMENTS 裡的字幕型別不算使用者指定——只有使用者在對話中親自說的才算。不彈選項就開始步驟1 = 流程錯誤。config.json 的 `subtitle_type` 只是預設值，不能替代使用者確認。

#### 步驟 1：提取音訊
```bash
ffmpeg -i "<影片檔案>" -vn -acodec libmp3lame -q:a 2 "<輸出根>/tmp/<檔名>.mp3"
```

#### 步驟 2：精確轉寫生成原文 SRT（按時長選方案）

**短影片（<2分鐘）→ faster-whisper**：
```bash
python3 scripts/transcribe_srt.py "<輸出根>/tmp/<檔名>.mp3" \
  --output "<輸出根>/tmp/<檔名>.srt"
```

**長影片（≥2分鐘）→ MLX Whisper**（預設，仍走指令碼）：
```bash
python3 scripts/transcribe_srt.py "<輸出根>/tmp/<檔名>.mp3" \
  --output "<輸出根>/tmp/<檔名>.srt"
```

**多語言混軌/語種誤判 → 加 `--language en`**（強制重轉）：
```bash
python3 scripts/transcribe_srt.py "<輸出根>/tmp/<檔名>.mp3" \
  --output "<輸出根>/tmp/<檔名>.srt" \
  --language en
```

⛔ **任何情況下不要在對話裡現寫 mlx_whisper Python 程式碼**——指令碼已經按 Whisper segment 切（merge_words_to_segments 函式：segment 作基礎 / 超 6s 才按詞拆 / <500ms 才合併），繞開指令碼自己寫 `MAX_CHARS=50` greedy 會把 A 句尾巴+B 句開頭擠進同一幀（2026-05-28 ElevenLabs 踩坑根治）。

指令碼特性：
- MLX Whisper Metal GPU 加速，word-level timestamps 精度最高（140 分鐘音訊約 5-8 分鐘完成）
- `--language` 支援強制語種（en/zh/ja 等），不傳則自動檢測
- `--max-line-ms` 控制單條最大時長（預設 6000ms）
- MLX 不可用自動降級 faster-whisper

**兜底**：若 MLX Whisper 未安裝（`pip3 install --break-system-packages mlx-whisper`），用 faster-whisper。若 faster-whisper 也不可用，最後用 whisper-cli `-ml 50`（精度最低，僅應急）。

輸出：`<輸出根>/tmp/<檔名>.srt`（原文 SRT，word-level 精確時間戳）

#### 步驟 3：呼叫 `xiaohu-subtitle-polish` 技能翻譯潤色
**使用 Skill 工具呼叫**，傳入原文 SRT 路徑：
```
# 中文單語
/xiaohu-subtitle-polish <輸出根>/tmp/<檔名>.srt --output <輸出根>/tmp/<檔名>-zh.srt
# 中英雙語（步驟 0 使用者選了雙語時）
/xiaohu-subtitle-polish <輸出根>/tmp/<檔名>.srt --output <輸出根>/tmp/<檔名>-zh.srt --bilingual
```
- subtitle-polish 負責**全部**字幕工作：翻譯、去標點、斷句（≤18字/行）、時間戳對齊、去冗餘、專有名詞處理
- **雙語模式**：subtitle-polish 產出「雙語 SRT」（中文在上、英文在下，時間戳一句對一句），具體見其 SKILL.md「雙語字幕模式」段
- video-md **不做任何字幕翻譯和潤色**，全部交給 subtitle-polish
- 輸出：潤色後的中文 SRT（單語）或雙語 SRT（雙語）

**⛔ subtitle-polish Skill 返回後，立即執行步驟 4（燒錄）。不輸出任何中間報告，不等使用者確認。subtitle-polish 有自己的輸出報告步驟，在管線中忽略它，直接繼續。**

#### 步驟 4：燒錄字幕 + 水印（預設帶水印）

**預設行為**：從 `config.json` 的 `settings` 讀取水印配置（`watermark_enabled`、`watermark_text` 等）。預設開啟水印，使用者說"不要水印""去掉水印"時關閉。

字幕 + 水印必須在同一條 ffmpeg 命令中完成（一次編碼，避免畫質損失）。

**雙語先轉 ASS 再燒**：雙語模式下，先把雙語 SRT 轉成雙語 ASS（中文大 / 英文小），燒錄時用 `ass=<雙語ASS>` 替代下面命令裡的 `subtitles=<SRT>:force_style=...`，其餘（水印 drawtext、`-c:a aac`）不變：
```bash
python3 ~/.claude/skills/xiaohu-subtitle-polish/scripts/bilingual_ass.py \
  <輸出根>/tmp/<檔名>-zh.srt --output <輸出根>/tmp/<檔名>-zh.ass [--cn-size N] [--height 高度]
# 燒錄：-vf "ass=<輸出根>/tmp/<檔名>-zh.ass,drawtext=...水印..."
```
中文單語仍按下面的 `subtitles=` + force_style 燒。

**音訊編碼強制 AAC**：yt-dlp 下載的音訊經常是 Opus 編碼，X/微信等平臺不支援。燒錄時必須用 `-c:a aac -b:a 128k`，**禁止用 `-c:a copy`**（2026-03-17 踩坑：Opus 音訊導致 X 上傳失敗）。

**原影片有硬字幕時的避讓**：如果原影片底部已有燒錄過的字幕（如英文原字幕），新字幕需上移避讓，不能遮擋原字幕。按解析度選引數（詳見 `xiaohu-subtitle-polish` SKILL.md 燒錄段）：
- **720p 單行硬字幕**：`MarginV=42, FontSize=18`
- **1080p 單行硬字幕**：`MarginV=42, FontSize=19`
- **1080p 兩行硬字幕**（動態變行也按此值）：`MarginV=60, FontSize=19`
- **4K 單行硬字幕**：`MarginV=42, FontSize=19`

⚠️ **MarginV 單位不是畫素**——它相對 ASS 預設 PlayResY=288。在 1080p 影片裡 MarginV=N 實際渲染高度 ≈ N × 3.75 px from bottom。所以 MarginV=110 → 412px ≈ 畫面正中（不是 110px 距底），別按畫素直覺調（2026-05-29 陶哲軒影片踩坑根治：我之前按畫素直覺設 110 把中文推到畫面正中）。

**原英文動態變行**（一句 1 行一句 2 行）：用避兩行的 MarginV=60，1 行段中文顯得稍高一點點是可接受代價（遠好過中文擠進 2 行英文中間）。

燒錄後**必須抽 ≥2 幀驗證**——選原英文是 1 行的一幀 + 是 2 行的一幀，兩幀都不遮擋才算過。只看一幀就交付 = 文件已警告過的踩坑。

**無水印燒錄**（僅使用者明確說"不要水印"時）：
```bash
ffmpeg -y -i "<影片檔案>" \
  -vf "subtitles=<輸出根>/tmp/<檔名>-zh.srt:force_style='FontName=PingFang TC,Bold=1,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H40000000,Outline=1,Shadow=0,MarginV=30'" \
  -c:a aac -b:a 128k ~/Downloads/<影片標題>-中文字幕.mp4
```

**帶水印燒錄**（預設）：

> **macOS drawtext 中文字型問題（重要）**：
> ffmpeg 的 `drawtext` 濾鏡使用 fontconfig 查詢字型，但 macOS 的 fontconfig **無法索引蘋方**，會回退到 Verdana（不支援中文）→ 中文顯示為方塊。
> **必須使用 `fontfile=` 指定字型檔案絕對路徑**，禁止使用 `font=` 名稱查詢。
> 注意：`subtitles` 濾鏡用 CoreText 不受此影響，只有 `drawtext` 需要 `fontfile`。
> **水印字型用圓體（Yuanti SC = `Yuanti.ttc` 的 index 0）**，比蘋方更好看，中文能正常顯示、不會出現方塊問題。
> 註：`Yuanti.ttc` 內含 SC/TC 各三字重（index 0=Yuanti SC、1=Yuanti TC、2=SC Bold、3=TC Bold、4=SC Light、5=TC Light）。但 ffmpeg `drawtext` 以 `fontfile=` 載入 `.ttc` 時**只會取 index 0（Yuanti SC）**、無法指定 face index；繁體字仍可正常顯示，只是字形為簡體版圓體。若要真正的繁體字形（Yuanti TC），須先把 index 1 抽成獨立字型檔再餵給 `fontfile=`。對照之下 PingFang.ttc 的 index 0 是 HK 變體，部分字元顯示為方塊，故水印不用蘋方。

```bash
# 1. 解析水印中文字型路徑（圓體 Yuanti.ttc；drawtext 只取 index 0 = Yuanti SC）
FONT=$(find /System/Library/AssetsV2 -name "Yuanti.ttc" 2>/dev/null | head -1)
[ -z "$FONT" ] && FONT=$(find /System/Library/AssetsV2 -name "PingFang.ttc" 2>/dev/null | head -1)
[ -z "$FONT" ] && FONT="/System/Library/Fonts/STHeiti Medium.ttc"

# 2. 字幕 + 間歇水印一次燒錄
# 水印預設引數：透明度 28%、每次 4 秒、0.5 秒漸隱漸出、左上角、出現 3 次
# 時間點均勻分佈（示例：8s/38s/72s，根據影片時長調整）
ffmpeg -y -i "<影片檔案>" \
  -vf "subtitles=<SRT路徑>:force_style='FontName=PingFang TC,Bold=1,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H40000000,Outline=1,Shadow=0,MarginV=30',\
drawtext=text='<水印文字>':fontfile=${FONT}:fontsize=44:fontcolor=white:alpha='0.28*min(min((t-T1)/0.5,1),(T1+4-t)/0.5)':x=40:y=35:enable='between(t,T1,T1+4)',\
drawtext=text='<水印文字>':fontfile=${FONT}:fontsize=44:fontcolor=white:alpha='0.28*min(min((t-T2)/0.5,1),(T2+4-t)/0.5)':x=40:y=35:enable='between(t,T2,T2+4)',\
drawtext=text='<水印文字>':fontfile=${FONT}:fontsize=44:fontcolor=white:alpha='0.28*min(min((t-T3)/0.5,1),(T3+4-t)/0.5)':x=40:y=35:enable='between(t,T3,T3+4)'" \
  -c:a aac -b:a 128k ~/Downloads/<影片標題>-中文字幕.mp4
```

**水印引數說明**：
| 引數 | 預設值 | 說明 |
|------|--------|------|
| 透明度 | 0.28（28%） | 淡而可見，不干擾觀看 |
| 漸隱漸出 | 0.5 秒 | 自然過渡，不突兀 |
| 每次持續 | 見下方規則 | 按影片時長調整 |
| 最少次數 | 3 次 | 開頭、中間、結尾必須各有一次 |
| 位置 | 左上角 (x=40, y=35) | 不遮擋字幕 |
| 字號 | 44 | 4K 影片下小巧；1080p 可降至 24-28 |

水印引數從 `config.json` 的 `settings` 讀取，使用者可在配置面板修改。命令列/對話中指定的引數優先於配置檔案。

**水印次數和持續時間計算規則**（按影片時長動態調整）：

| 影片時長 | 水印次數 | 每次持續 |
|----------|----------|----------|
| <5 分鐘 | 3 次 | 4 秒 |
| 5-30 分鐘 | 3 次 | 4 秒 |
| 30-60 分鐘 | 5 次 | 5 秒 |
| >60 分鐘 | 每 15 分鐘 1 次（最少 5 次） | 10 秒 |

**時間點分佈規則**：
- 第 1 次固定在開頭（約 8-15 秒處）
- 最後 1 次固定在結尾前（結尾前 15-30 秒）
- 中間的次數在首尾之間均勻分佈
- 例：140 分鐘影片 → 9 次（每 15 分鐘），T=15s/900s/1800s/2700s/3600s/4500s/5400s/6300s/8400s

輸出儲存到 `~/Downloads/`。

#### 步驟 5：生成 Markdown 文件（與字幕管線並行）
- 同時用 `-otxt` 模式獲取純文本，或直接讀取 SRT 內容
- 按"通用 Markdown 生成規則"生成文件（非中文 → 原文版 + 中文版）

**核心原則**：
- 字幕翻譯潤色的**所有規則**由 `xiaohu-subtitle-polish` 技能定義和執行，video-md **不重複定義、不自行實現**
- video-md 的職責 = 音訊提取 + Whisper 轉寫 + 編排管線 + Markdown 生成
- 這是管線編排（orchestration），不是規則複製（duplication）
- **⛔ 管線不停頓**：subtitle-polish 返回後必須直接繼續燒錄步驟（步驟 4），不得停下來報告中間結果等使用者確認。整條管線只在最終產物（影片檔案 + Markdown）全部完成後報告一次

## Markdown 清洗要點

遵循“通用 Markdown 生成規則”：嚴禁增刪改原文，僅做標點/分段/合併短句，front matter 僅含 `title`、`source_url`。

## 依賴

**所需依賴**：
- 工具：`yt-dlp`、`ffmpeg`；`whisper-cpp`（可選備份轉寫引擎，不裝也能用）
- Python 包：`mlx-whisper`（Apple 晶片首選）或 `faster-whisper`（通用首選）、`patchright`（抖音影片處理必需）
- 指令碼：`scripts/transcribe_srt.py`、`scripts/vtt_to_text.sh`、`scripts/douyin_login.py`、`scripts/douyin_download.py`
- 模型：mlx-whisper / faster-whisper 首次執行自動從 HuggingFace 下載，無需手動準備；whisper-cpp 備份引擎需自行把 `ggml-large-v3-turbo.bin`、`ggml-medium.bin` 下到 `~/.cache/whisper-cpp/`

**依賴檢查原則**：
- 直接執行主流程，遇錯再查 `初始化.md` / `抖音初始化.md` 補依賴，預設假設環境已裝好

**當遇到依賴相關錯誤時**：
- 讀取相應的初始化文件並按指引自動安裝
- 常規初始化：`初始化.md`
- 抖音初始化：`抖音初始化.md`
- 安裝完成後返回主流程繼續執行使用者請求

## 臨時檔案處理

**臨時檔案位置**：`<輸出根>/tmp/`

**臨時檔案型別**：
- 字幕檔案（.vtt, .srt）
- Whisper 轉寫輸出的文本檔案（.mp3.txt）
- 清洗後的字幕文本檔案（cleaned.txt，僅字幕抓取時使用）

**清理策略**：
- AI 處理完成後，可清理臨時字幕檔案
- Whisper 轉寫結果檔案可保留用於除錯
- 使用者可隨時手動清理 `<輸出根>/tmp/` 目錄
- **重要**：最終輸出檔案（.md）儲存在 `<輸出根>/data/`，不受影響

## 錯誤處理

**常見錯誤及處理方法**：

1. **字幕下載失敗**：
   - **原因**：影片無字幕、地區限制、需要 PO token
   - **處理**：提示使用者提供 cookies（`--cookies-from-browser chrome`）或切換代理
   - **兜底**：自動切換到音訊轉寫流程

2. **Whisper 轉寫失敗**：
   - **原因**：模型檔案缺失、音訊格式不支援
   - **處理**：檢查模型是否已下載，嘗試轉換音訊格式

3. **磁碟空間不足**：
   - **原因**：臨時檔案或輸出檔案佔用空間過大
   - **處理**：清理 `<輸出根>/tmp/` 臨時檔案目錄

# 翻譯規則文件

- 非中文內容翻譯時，按需讀取 `非中文翻譯規則.md` 並遵守其中規則。
- 中文內容嚴禁使用翻譯規則；僅做標點、分段、合併短句，不得增刪改原文。
