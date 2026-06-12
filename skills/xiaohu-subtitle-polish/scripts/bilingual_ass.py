#!/usr/bin/env python3
"""
雙語 SRT → 雙語 ASS 轉換器。

輸入：一個「雙語 SRT」——每條字幕含兩行內容，中文在上、英文（或其他原文）在下，
時間戳與原文一句對一句對齊。例如：
    1
    00:00:19,239 --> 00:00:21,239
    大家好嗎
    Hello everyone, how are you?

輸出：雙語 ASS——同一條字幕內中文走預設大字號、英文用 inline 降字號，
形成「中文主導 / 英文輔助」的反差對比。燒錄時用 `ass=檔案.ass` 濾鏡。

為什麼不用 SRT + subtitles 濾鏡：force_style 的 FontSize 對整條字幕統一，
沒法讓一條裡中英不同字號；而 SRT 文本里的 inline `{\\fsN}` 會被 ffmpeg 的
srt 解碼器剝離（2026-05-31 實測三檔字號 md5 全同）。只有真正的 ASS 檔案
餵給 libass 才能在一條內 `\\N` 換行 + inline 切字號。

字號預設按解析度給（中文︰英文 ≈ 1.7，實測乾淨的反差比例）：
    360p  : 中文 22 / 英文 13
    720p  : 中文 22 / 英文 13
    1080p : 中文 20 / 英文 12
    （ASS FontSize 是相對 PlayResY=288 的相對值，libass 會再按影片解析度縮放，
      所以不同解析度的"相對字號"差別不大；真正決定觀感的是影片本身解析度）
使用者在對話裡明確給了字號（如"字號 24"）則覆蓋預設，按使用者中文字號 + 比例算英文。
"""

import argparse
import re
import sys
from pathlib import Path


def parse_srt(text):
    """解析 SRT，返回 [(start, end, [行1, 行2, ...]), ...]"""
    blocks = re.split(r"\n\s*\n", text.strip())
    items = []
    for b in blocks:
        lines = [l for l in b.split("\n") if l.strip() != ""]
        if len(lines) < 3:
            continue
        # lines[0]=序號, lines[1]=時間, lines[2:]=內容
        m = re.search(r"(\d{2}:\d{2}:\d{2}[,\.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,\.]\d{3})", lines[1])
        if not m:
            continue
        items.append((m.group(1), m.group(2), lines[2:]))
    return items


def srt_time_to_ass(t):
    """00:00:19,239 -> 0:00:19.24"""
    t = t.replace(".", ",")
    hms, ms = t.split(",")
    h, m, s = hms.split(":")
    cs = int(round(int(ms) / 10.0))
    if cs >= 100:
        cs = 99
    return f"{int(h)}:{m}:{s}.{cs:02d}"


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{cn_size},&H00FFFFFF,&H000000FF,&H64000000,&H00000000,1,0,0,0,100,100,0,0,1,1.2,0,2,20,20,{marginv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def build_ass(items, cn_size, en_size, font="PingFang TC", marginv=16):
    out = [ASS_HEADER.format(font=font, cn_size=cn_size, marginv=marginv)]
    for start, end, lines in items:
        if len(lines) >= 2:
            cn = lines[0].strip()
            en = " ".join(x.strip() for x in lines[1:])
            text = f"{cn}\\N{{\\fs{en_size}}}{en}"
        else:
            # 只有一行（純中文條）：直接用預設字號
            text = lines[0].strip()
        out.append(
            f"Dialogue: 0,{srt_time_to_ass(start)},{srt_time_to_ass(end)},Default,,0,0,0,,{text}"
        )
    return "\n".join(out) + "\n"


# 解析度預設字號表（中文, 英文）
SIZE_TABLE = {360: (22, 13), 720: (22, 13), 1080: (20, 12), 2160: (20, 12)}


def pick_sizes(height, cn_override=None, ratio=1.7):
    if cn_override:
        cn = cn_override
        en = max(8, round(cn / ratio))
        return cn, en
    # 選最接近的檔
    key = min(SIZE_TABLE, key=lambda k: abs(k - (height or 720)))
    return SIZE_TABLE[key]


# 按文字指令碼自動選字型（macOS）：預設蘋方只覆蓋中文 + 拉丁，
# 韓語 / 阿拉伯語 / 日語假名各需對應系統字型，否則燒出來是方塊。
def _detect_script(text):
    """返回 hangul / arabic / kana / cjk / latin 之一（按優先順序）"""
    has = {"hangul": False, "arabic": False, "kana": False, "cjk": False}
    for ch in text:
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7A3:
            has["hangul"] = True
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F:
            has["arabic"] = True
        elif 0x3040 <= o <= 0x30FF:
            has["kana"] = True
        elif 0x4E00 <= o <= 0x9FFF:
            has["cjk"] = True
    for k in ("hangul", "arabic", "kana", "cjk"):
        if has[k]:
            return k
    return "latin"


# 指令碼 → macOS 字型（這些字型都自帶拉丁字形，英文行同字型即可）
SCRIPT_FONT = {
    "hangul": "Apple SD Gothic Neo",
    "arabic": "Geeza Pro",
    "kana": "Hiragino Sans",
}


def pick_font_for_items(items, default="PingFang TC"):
    """掃描全部字幕文本，按主導文字指令碼自動選字型；中文 / 拉丁回落預設蘋方。"""
    text = "".join("".join(lines) for _, _, lines in items)
    return SCRIPT_FONT.get(_detect_script(text), default)


def main():
    ap = argparse.ArgumentParser(description="雙語 SRT → 雙語 ASS（中文大 / 英文小）")
    ap.add_argument("srt", help="雙語 SRT 路徑（中文在上、英文在下）")
    ap.add_argument("--output", "-o", help="輸出 ASS 路徑（默認同名 .ass）")
    ap.add_argument("--cn-size", type=int, default=None, help="中文字號（使用者指定則覆蓋預設表）")
    ap.add_argument("--en-size", type=int, default=None, help="英文字號（預設按中文 / 1.7 算）")
    ap.add_argument("--height", type=int, default=None, help="影片高度畫素，用於選預設字號檔")
    ap.add_argument("--font", default=None, help="字型名（預設按文字指令碼自動選：中文蘋方 / 韓文 Apple SD Gothic / 阿拉伯 Geeza Pro / 日文 Hiragino）")
    ap.add_argument("--marginv", type=int, default=16, help="底部邊距（預設 16）")
    args = ap.parse_args()

    srt_path = Path(args.srt)
    if not srt_path.exists():
        print(f"錯誤：檔案不存在 {srt_path}", file=sys.stderr)
        sys.exit(1)

    items = parse_srt(srt_path.read_text(encoding="utf-8"))
    if not items:
        print("錯誤：未解析到任何字幕條", file=sys.stderr)
        sys.exit(1)

    cn_size, en_size = pick_sizes(args.height, args.cn_size)
    if args.en_size:
        en_size = args.en_size

    font = args.font or pick_font_for_items(items)

    ass = build_ass(items, cn_size, en_size, font=font, marginv=args.marginv)
    out_path = args.output or str(srt_path.with_suffix(".ass"))
    Path(out_path).write_text(ass, encoding="utf-8")
    print(f"完成！{len(items)} 條 → {out_path}（中文 {cn_size} / 英文 {en_size} / 字型 {font}）", file=sys.stderr)


if __name__ == "__main__":
    main()
