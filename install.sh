#!/usr/bin/env bash
#
# xiaohu-video-translate 一鍵安裝指令碼
# 把三個技能複製到 ~/.claude/skills/，並從模板生成 config.json
#
# 用法：
#   bash install.sh
#
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_SRC="$REPO_DIR/skills"
SKILLS_DST="$HOME/.claude/skills"

SKILLS=(xiaohu-video-download xiaohu-video-md xiaohu-subtitle-polish)

echo "==> 安裝目標：$SKILLS_DST"
mkdir -p "$SKILLS_DST"

for s in "${SKILLS[@]}"; do
  echo "==> 複製技能：$s"
  rm -rf "$SKILLS_DST/$s"
  cp -R "$SKILLS_SRC/$s" "$SKILLS_DST/$s"

  # 從模板生成 config.json（已存在則不覆蓋，保護使用者已有配置）
  example="$SKILLS_DST/$s/config.example.json"
  config="$SKILLS_DST/$s/config.json"
  if [ -f "$example" ] && [ ! -f "$config" ]; then
    cp "$example" "$config"
    echo "    已生成 config.json（請按需修改 output_dir）"
  fi
done

echo ""
echo "==> 檢查命令列依賴"
missing=()
for bin in yt-dlp ffmpeg; do
  if command -v "$bin" >/dev/null 2>&1; then
    echo "    [OK] $bin"
  else
    echo "    [缺] $bin"
    missing+=("$bin")
  fi
done

# whisper-cli 是可選備份轉寫引擎，缺了不影響預設流程（預設走 mlx/faster，模型自動下載）
if command -v whisper-cli >/dev/null 2>&1; then
  echo "    [OK] whisper-cli（可選備份引擎）"
else
  echo "    [--] whisper-cli 未裝（可選備份引擎，預設走 mlx/faster，不需要它）"
fi

if [ "${#missing[@]}" -gt 0 ]; then
  echo ""
  case "$(uname -s)" in
    Darwin) echo "缺少依賴，用 Homebrew 安裝：    brew install ${missing[*]}" ;;
    Linux)  echo "缺少依賴（示例）：              sudo apt install ffmpeg && pip3 install yt-dlp" ;;
    *)      echo "缺少依賴：${missing[*]}（Windows 建議用 WSL，或用 winget / pip 安裝）" ;;
  esac
fi

echo ""
echo "==> 檢查 Python 轉寫引擎（任選其一即可）"
if python3 -c "import mlx_whisper" 2>/dev/null; then
  echo "    [OK] mlx-whisper（Apple Silicon Metal GPU 加速，首選）"
elif python3 -c "import faster_whisper" 2>/dev/null; then
  echo "    [OK] faster-whisper（CPU 兜底）"
else
  echo "    [缺] 兩個都沒有，建議安裝其一："
  echo "         pip3 install --break-system-packages mlx-whisper      # Apple Silicon"
  echo "         pip3 install --break-system-packages faster-whisper   # 通用"
fi

echo ""
echo "==> 完成。重啟 Claude Code 後，對它說「把這個 YouTube 連結翻譯成中文字幕影片」即可。"
echo "    每個技能的輸出目錄在 ~/.claude/skills/<技能名>/config.json 裡改。"
