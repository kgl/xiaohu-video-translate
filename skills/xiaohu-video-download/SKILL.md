---
name: 下載影片
description: "影片下載工具：下載影片和外掛字幕檔案、僅下載音訊、批次下載播放列表、為本地影片燒錄中文字幕。支援字幕翻譯功能。當用戶說'下載影片''下載這個影片''下載音訊''下載播放列表''yt-dlp''燒錄''燒字幕''重新燒錄''燒錄字幕'時使用。"
---

# 影片下載工具

## 適用/能力
- 下載整段影片（獲取素材）：下載影片檔案和外掛中文字幕，無字幕則僅下載影片。
- 下載播放列表：批次下載多個影片，支援指定範圍或全部。
- 僅下載音訊：提取音訊並嵌入封面和後設資料。
- **為本地影片新增字幕**：從本地影片提取音訊 → Whisper 轉寫 → 翻譯成中文 → **燒錄字幕到影片畫面**。

## 強制規則（先讀配置再執行）
- 執行任何命令/寫入任何檔案前，必須先讀取本技能目錄 `config.json`，取 `output_dir` 作為 `<輸出根>`（支援 `~` 展開）。
- 文件中的所有 `<輸出根>/...` 在執行前必須替換為真實絕對路徑；禁止把 `<輸出根>` 原樣帶到命令裡執行（否則會寫到當前目錄，表現為“亂儲存”）。
- 若 `config.json` 缺失、`output_dir` 為空/相對路徑/不可寫：立即停止並提示使用者在網頁面板填寫，或用指令碼引數 `--outdir <絕對路徑>` 覆蓋。
- 預設只寫 `<輸出根>/tmp/` 與 `<輸出根>/data/`。例外：本地影片加字幕流程的最終輸出會按下文規則詢問儲存位置；使用者回答“預設/隨便”時允許儲存到原影片目錄。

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

**代理設定**（可選）：
- 如需訪問 YouTube 等受限網站，所有 yt-dlp 命令新增：`--proxy http://127.0.0.1:7890`

**路徑說明**：
- **輸出根目錄**：要求顯式配置；臨時目錄 `<輸出根>/tmp/`（下文用 `<輸出根>` 指定的根路徑）
- **配置方式**：在本技能目錄下 `config.json` 設定 `output_dir=<絕對路徑>`，或命令列 `--outdir <絕對路徑>`（命令列優先）。`output_dir` 為空/缺失/相對路徑時，指令碼會強制提示使用者輸入絕對路徑並寫回 `config.json`，不允許預設回落技能目錄。

**轉寫引擎**（預設走指令碼 `scripts/transcribe_srt.py`，自動下模型、零配置）：
- **預設：MLX Whisper / faster-whisper**——首次執行自動下載模型，是燒字幕場景的首選（whisper-cli 沒有詞級時間戳，字幕會不同步，不要用於燒字幕）。
- **可選備份：whisper-cli**（whisper-cpp）——僅純轉文字、或指令碼不可用時才用，需自行 `brew install whisper-cpp` 並把模型下到 `~/.cache/whisper-cpp/`：
  - 精確模式：`~/.cache/whisper-cpp/ggml-large-v3-turbo.bin`（預設模型）
  - 快速模式：`~/.cache/whisper-cpp/ggml-medium.bin`（使用者沒有要求不允許使用此模型）

**轉寫模式選擇邏輯**：
- **精確模式**（預設）：`ggml-large-v3-turbo.bin`，95% 精度
- **快速模式**：`ggml-medium.bin`，90% 精度，觸發條件為使用者指令中包含"快速"、"快"或"快速模式"關鍵詞

## 輸出路徑選擇邏輯

**預設**：儲存到 `<輸出根>/data/`（臨時 `<輸出根>/tmp/`），不再詢問。  
**使用者/工作流指定路徑**：優先使用指定路徑。  
**本地影片加字幕**：預設詢問儲存位置；“隨便/預設”→影片目錄，“同名”→覆蓋需確認。  
- **避免誤寫到當前目錄**：所有 `-o` 示例都包含 `<輸出根>/...`，不要使用裸 `data/…` 相對路徑，否則會寫到當前工作目錄的 `data/`。  
- **首次未配置/配置無效時**：指令碼會引導使用者手動輸入絕對路徑並寫入 `config.json` 的 `output_dir`（需使用者確認，不自動填預設）。若已配置有效值則不再提示，如需重新指定請刪除/清空 `config.json` 的 `output_dir` 後執行。

## 使用指導

### 下載整段影片（獲取素材）

**使用場景**：下載影片檔案和外掛中文字幕，非中文字幕自動翻譯成中文。不燒錄字幕。

**處理流程**：

1) 下載影片：
```bash
yt-dlp -f "bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best" \
  --restrict-filenames \
  -o "<輸出根>/data/%(title).40s.%(ext)s" \
  "${VIDEO_URL}"
```
- **重要**：優先選擇 H.264 (avc1) 編碼。YouTube 的 mp4 容器可能裝 AV1 編碼，而 X/Twitter 等社交平臺不支援 AV1，只認 H.264。`vcodec^=avc1` 確保下載 H.264 格式，相容所有主流平臺上傳。
- **輸出**：`<輸出根>/data/<截斷標題>.mp4`
- **YouTube 失敗自動兜底（推薦）**：如果遇到 `HTTP Error 403` / SABR / PO Token 等問題（近一年 YouTube 風控更嚴格），建議使用本技能指令碼自動重試並從瀏覽器讀取 cookies：
```bash
python3 scripts/youtube_download.py "${VIDEO_URL}"
```
  - 首次嘗試會走無 cookies（更快）；失敗後會自動用 `--cookies-from-browser chrome` 重試。
  - 如你常用瀏覽器不是 Chrome：`python3 scripts/youtube_download.py --browser firefox "${VIDEO_URL}"`

2) 下載字幕檔案（VTT 格式）：
```bash
yt-dlp --skip-download --write-subs --write-auto-subs \
  --sub-lang "zh-Hans,zh-CN,en,ja" \
  -o "<輸出根>/tmp/%(id)s.%(ext)s" \
  "${VIDEO_URL}"
```
- **臨時輸出**：`<輸出根>/tmp/<影片ID>.<語言程式碼>.vtt`
- 支援外掛字幕和內嵌字幕流

3) 按“字幕處理通用規則”整理字幕（見下文），無字幕則僅保留影片。

**注意事項**：
- 登入/地區限制：提示使用者提供 cookies 或切換代理
- 字幕格式：VTT 格式保留時間戳，AI 翻譯時保持結構不變
- 硬字幕（燒錄字幕）：無法提取，按"無字幕"處理

### 僅下載音訊
```bash
yt-dlp -x --audio-format mp3 --embed-thumbnail --add-metadata \
  --restrict-filenames \
  -o "<輸出根>/data/%(title).40s.%(ext)s" \
  "${VIDEO_URL}"
```
- 提取音訊，嵌入封面和後設資料
- 支援多種音訊格式（預設 mp3）
- **最終輸出**：儲存到 `<輸出根>/data/<截斷標題>.mp3`

### 字幕處理通用規則（單影片/批次共用）
- 中文字幕：`<輸出根>/tmp/<影片ID>.zh-Hans.vtt` 或 `.zh-CN.vtt` → 重新命名為最終檔名並放入 `<輸出根>/data/`（單影片檔名字首 `<截斷標題>`，播放列表字首 `<影片標題>-<序號>`）。
- 非中文字幕：AI 翻譯原 VTT（保時間戳）→ `<輸出根>/data/<目標檔名>.zh-Hans.vtt`，刪除原字幕。
- 無字幕：保留影片即可。
- 檔名：單影片用 `<截斷標題>`，播放列表用 `<影片標題>-<序號>` 對應字幕同名。

### 批次下載播放列表

**使用場景**：YouTube/Bilibili 等平臺的播放列表、合集、分P。

**觸發關鍵詞**：URL 包含播放列表特徵（如 `list=`、BV 開頭的合集等）

**互動邏輯**：
1. 檢測到播放連結 → 查詢播放列表資訊（影片數量）
2. **詢問使用者**："這個播放列表有 X 個影片，要下載哪些？"
3. 使用者回答：
   - "全部"、"所有" → 下載所有影片
   - "前5個"、"1-5"、"1:5" → 下載指定範圍
   - "第1、3、5個" → 下載指定影片
   - "只下載第一個" → 下載單個影片（`--no-playlist`）

**處理流程**：

1) 批次下載影片到 `<輸出根>/data/`（檔名含序號）：
```bash
yt-dlp -f "bestvideo[vcodec^=avc1][ext=mp4]+bestaudio[ext=m4a]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best" \
  --restrict-filenames \
  --playlist-items 1:5 \
  -o "<輸出根>/data/%(title).40s-%(playlist_index)s.%(ext)s" \
  "${PLAYLIST_URL}"
```
- 輸出示例：`火星移民計劃-1.mp4`。
- 關鍵：使用 `%(playlist_index)s` 直接寫入序號，避免重新命名。

2) 對每個影片：下載字幕（同單影片命令）→ 按“字幕處理通用規則”處理，字幕檔名用 `<影片標題>-<序號>`。
- 無字幕：保留對應影片即可。
- 不使用 `--embed-subs`，不燒錄字幕。

### 抖音下載
- 命令：`python3 scripts/douyin_download.py <URL> --audio|--video|--list [--resolution 1080p] [--outdir <絕對路徑>]`
- 輸出根來自 `config.json` 的 `output_dir`（或 `--outdir` 覆蓋）；臨時檔案寫入 `<輸出根>/tmp/`，最終檔案寫入 `<輸出根>/data/`。
- 指令碼會標準化連結為 `/video/<ID>`，使用可見瀏覽器抓取 aweme detail，成功後自動關閉。未抓到/提示未登入時，執行 `python3 scripts/douyin_login.py` 再重試（狀態儲存在 `data/browser_state/douyin_profile/`）。
- 若下載失敗：先閱讀 `抖音初始化.md`，按文件檢查登入狀態（用登入指令碼重新整理）、代理/網路、依賴是否缺失，然後重試。

### 為本地影片新增字幕

**使用場景**：使用者已下載影片，需要新增中文字幕並燒錄到影片畫面。

**觸發關鍵詞**：`"新增字幕"`、`"補救"`、`"加上字幕"` + 本地影片路徑

**處理流程**：

**步驟1：檢查是否已有字幕檔案**

檢查影片所在目錄是否存在字幕檔案（按優先順序）：
1. `<影片標題>.vtt`
2. `<影片標題>.zh-Hans.vtt`
3. `<影片標題>.srt`

**步驟2：根據檢查結果選擇分支**

├─ **步驟2A：如果已有字幕檔案**
│  （跳轉到步驟3燒錄）
│
└─ **步驟2B：如果沒有字幕檔案**
   （使用 Whisper 轉寫後跳轉到步驟3燒錄）

**步驟2A（已有字幕）**：中文字幕直接用；外語字幕翻譯為 `<輸出根>/tmp/subtitle_zh.srt|.vtt` 後使用。

**步驟2B（無字幕）**：
1) 提取音訊（WAV 格式，16kHz 單聲道，Whisper 最佳輸入）：`ffmpeg -y -i "/path/to/video.mp4" -vn -acodec pcm_s16le -ar 16000 -ac 1 <輸出根>/tmp/audio.wav`
2) Whisper 轉寫（預設走指令碼，自動下模型；燒字幕必須用指令碼拿詞級時間戳，不能用 whisper-cli）：`python3 scripts/transcribe_srt.py "<輸出根>/tmp/audio.wav" --output "<輸出根>/tmp/audio.srt" --language <語言>`
   - 可選備份引擎 whisper-cli 僅用於純轉文字，命令與模型路徑見上方「轉寫引擎」
3) 若轉寫結果非中文，按 `xiaohu-subtitle-polish` 技能的潤色規則翻譯為 `<輸出根>/tmp/audio_zh.srt`，中文則直接使用。
   - 潤色要求：去標點、英文中文間加空格、專有名詞保留原文、歌詞用 ♪ 包裹、去末尾重複/幻覺

**步驟2C：檢測影片是否已有硬字幕（燒錄前必做）**

燒錄新字幕前，必須檢查影片畫面中是否已有硬編碼（燒錄過的）字幕：

1. **截幀檢查**：在影片有人說話的時間點截一幀（通常 10s 左右）：
```bash
ffmpeg -y -i video.mp4 -ss 00:00:10 -vframes 1 -update 1 /tmp/check_frame.jpg
```
2. **目視確認**：用 Read 工具檢視截幀圖片，看底部是否有已燒錄的文字
3. **如果有已有硬字幕** → 走"避讓燒錄"流程（見下方步驟 3B）
4. **如果沒有已有硬字幕** → 走預設燒錄流程（步驟 3A，MarginV=30）

**步驟3A：燒錄字幕到影片（無已有硬字幕）**

使用實際驗證成功的燒錄命令：
```bash
cd "$(dirname "/path/to/video.mp4")"

cp "<影片標題>.mp4" temp_video.mp4
cp "<選定字幕檔案>" temp_subs.srt

ffmpeg -y -i temp_video.mp4 \
  -vf "subtitles=temp_subs.srt:force_style='FontName=PingFang SC,Bold=1,FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H40000000,Outline=1,Shadow=0,MarginV=30'" \
  -c:a copy \
  "<輸出檔名>.mp4"
```

**步驟3B：避讓燒錄（影片已有硬字幕時）**

當影片畫面底部已有燒錄過的字幕（如英文原字幕），新的中文字幕需要放在已有字幕上方，互不遮擋。

**關鍵：ASS 的 MarginV 不等於畫素值，不能用畫素檢測值直接填。必須截幀校準。**

流程：

1. **確定初始 MarginV**（根據影片解析度和已有字幕行數）：

| 影片解析度 | 已有字幕單行 | 已有字幕可能雙行 |
|-----------|------------|----------------|
| 1080p | MarginV=38 | MarginV=50 |
| 720p | MarginV=28 | MarginV=36 |
| 4K | MarginV=55 | MarginV=70 |

> 經驗值來源：2026-03-10 Copilot Cowork 影片（1080p，英文字幕單行+雙行混合），MarginV=50 驗證通過。

2. **用初始值燒錄** → 截幀驗證（選一幀已有字幕為雙行的時間點）：
```bash
ffmpeg -y -i output.mp4 -ss <雙行字幕時間點> -vframes 1 -update 1 /tmp/verify.jpg
```

3. **用 Read 檢視截幀**：
   - 中文和英文之間有間距、互不遮擋 → 完成
   - 中文還是蓋住了英文 → MarginV 加 5 重試
   - 中文離英文太遠 → MarginV 減 3 重試

4. **字號建議**：已有硬字幕時，新字幕用 FontSize=22（比預設的 24 小一號），視覺上更協調

**避讓燒錄命令模板**：
```bash
cd "$(dirname "/path/to/video.mp4")"

cp "<影片標題>.mp4" temp_video.mp4
cp "<選定字幕檔案>" temp_subs.srt

ffmpeg -y -i temp_video.mp4 \
  -vf "subtitles=temp_subs.srt:force_style='FontName=PingFang SC,Bold=1,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H40000000,Outline=1,Shadow=0,MarginV=50'" \
  -c:a copy \
  "<輸出檔名>.mp4"
```

**說明**：
- 先複製影片/字幕為簡單檔名（temp_video/temp_subs），避免特殊字元；`-c:a copy` 不重編碼。
- 燒錄字幕後無法關閉。
- 預設樣式：蘋方加粗、白字、FontSize=24、輕微半透明黑邊（Outline=1）、無陰影、底部留白 30px。此樣式經使用者確認（2026-02-19，2026-04-24 字號從 20 調到 24）。
- 避讓樣式：同上但 FontSize=22、MarginV=50（1080p 雙行經驗值，2026-03-10 驗證，2026-04-24 字號從 18 調到 22）。

**步驟4：清理臨時檔案**
```bash
# 清理 <輸出根>/tmp/ 和當前目錄臨時檔案
rm -f "<輸出根>/tmp/audio.mp3" "<輸出根>/tmp/audio"*.srt "<輸出根>/tmp/subtitle_zh".* temp_video.mp4 temp_subs.srt
```

**輸出說明**：
- **原影片**：保持不變
- **燒錄字幕影片**：預設檔名 `video_with_subs.mp4`（**字幕已燒錄到畫面**）
- **輸出路徑**：
  - 預設詢問使用者："燒錄字幕的影片需要儲存到哪裡？"
  - 使用者回答"隨便"、"預設" → 儲存到原影片所在目錄
  - 使用者回答"同名" → 覆蓋原影片（需確認）
  - 使用者指定路徑 → 儲存到指定位置

## 依賴

**所需依賴**：
- 工具：`yt-dlp`、`ffmpeg`；`whisper-cpp`（可選備份轉寫引擎，不裝也能用）
- Python 包：`mlx-whisper`（Apple 晶片首選）或 `faster-whisper`（通用首選）
- 模型：指令碼引擎首次執行自動從 HuggingFace 下載；whisper-cpp 備份引擎需自行把 `ggml-large-v3-turbo.bin`、`ggml-medium.bin` 下到 `~/.cache/whisper-cpp/`

**首次使用或依賴缺失時**：
AI 應自動檢測依賴，如發現缺失，**讀取 `初始化.md` 文件並按指引自動安裝**。

安裝完成後返回主流程繼續執行使用者請求，後續執行無需再次讀取初始化文件。

## 臨時檔案處理

**臨時檔案位置**：`<輸出根>/tmp/`

**臨時檔案型別**：
- 字幕檔案（.vtt, .srt）- YouTube 下載的原始字幕
- 音訊檔案（.mp3）- Whisper 轉寫時提取的音訊
- 臨時複製檔案（temp_video.mp4, temp_subs.srt）- 燒錄字幕時的簡單檔名

**清理策略**：
- 下載/翻譯/轉寫完成後，可清理 `tmp/` 中的原始外文字幕或音訊；燒錄後清理 temp_video/temp_subs。
- 使用者可隨時手動清理 `<輸出根>/tmp/`；最終輸出檔案（.mp4/.mp3/.vtt）在 `<輸出根>/data/`，不受影響。

## 錯誤處理

- 字幕下載失敗：影片無字幕/地區限制/需 PO token → 提供 cookies 或切換代理。
- 轉寫失敗：模型缺失或音訊不支援 → 檢查模型、轉換音訊。
- 影片下載失敗：網路/URL/地區限制 → 檢查網路、代理或 cookies。
- 磁碟不足：清理 `<輸出根>/tmp/`。
- ffmpeg 缺失：按 `初始化.md` 安裝依賴後重試。
