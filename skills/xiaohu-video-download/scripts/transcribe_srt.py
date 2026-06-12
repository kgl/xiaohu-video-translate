#!/usr/bin/env python3
"""
生成精確時間戳的 SRT 字幕檔案。
預設使用 MLX Whisper（Metal GPU 加速），兜底 faster-whisper（CPU）。

用法：
    python3 transcribe_srt.py <音訊檔案> [--output <輸出SRT路徑>] [--engine <mlx|faster>] [--language <語言>]

引數：
    音訊檔案        mp3/wav/m4a 等音訊檔案路徑
    --output       輸出 SRT 檔案路徑（預設：與音訊同名 .srt）
    --engine       轉寫引擎（預設 mlx，可選 faster）
    --language     語言程式碼（預設自動檢測，可指定 en/zh/ja 等）
    --max-line-ms  單條字幕最大時長毫秒數（預設 6000，超過則按詞拆分）
"""

import argparse
import sys
from pathlib import Path


def format_timestamp(seconds: float) -> str:
    """秒數轉 SRT 時間戳格式 HH:MM:SS,mmm"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds - int(seconds)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


# 句末標點（強邊界：一句話結束）
SENTENCE_END = ".?!。？！…"
# 次級標點（長句兜底時的軟切點）
SOFT_BREAK = ",;:，；：、"


class _PseudoWord:
    """沒有詞級時間戳的 segment 退化成單個偽 word"""
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.word = text


def _flush(words):
    """把一串 word 收成一個字幕段；空文本返回 None"""
    text = "".join(w.word for w in words).strip()
    if not text:
        return None
    return {"start": words[0].start, "end": words[-1].end, "text": text}


def _find_soft_cut(words):
    """從後往前找最靠後的次級標點位置（返回該詞索引），找不到返回 None"""
    for j in range(len(words) - 1, -1, -1):
        t = words[j].word.strip()
        if t and t[-1] in SOFT_BREAK:
            return j
    return None


def _find_pause_cut(words, min_gap=0.2):
    """長句無標點時的兜底：在句子後 2/3 段內找最大詞間停頓處切（返回停頓前的詞索引）。
    避免切出過短的頭，也保證切點落在換氣停頓而非詞中間。找不到返回 None。"""
    best_gap, best_j = min_gap, None
    start = max(1, len(words) // 3)
    for j in range(start, len(words) - 1):
        gap = words[j + 1].start - words[j].end
        if gap > best_gap:
            best_gap, best_j = gap, j
    return best_j


def _postprocess(result):
    """清洗：丟棄無效/重複段、合併碎片、消除時間重疊"""
    cleaned = []
    for item in result:
        if item["end"] <= item["start"]:
            continue  # 丟棄無效時間戳（end <= start）
        if cleaned and item["text"] == cleaned[-1]["text"]:
            # 與前一段文本完全重複 → 延長前段，丟棄重複（Whisper 復讀 artifact）
            cleaned[-1]["end"] = max(cleaned[-1]["end"], item["end"])
            continue
        cleaned.append(item)

    # 合併過短碎片（< 400ms 且少於 3 詞）到前一段
    merged = []
    for item in cleaned:
        duration = item["end"] - item["start"]
        word_count = len(item["text"].split())
        if merged and duration < 0.4 and word_count < 3:
            merged[-1]["end"] = item["end"]
            merged[-1]["text"] += " " + item["text"]
        else:
            merged.append(item)

    # 消除相鄰時間重疊（下一段 start 不早於上一段 end）
    for k in range(1, len(merged)):
        if merged[k]["start"] < merged[k - 1]["end"]:
            merged[k]["start"] = merged[k - 1]["end"]
        if merged[k]["end"] <= merged[k]["start"]:
            merged[k]["end"] = merged[k]["start"] + 0.3

    return merged


def merge_words_to_segments(segments, max_line_ms=6000, pause_ms=500, max_chars=80):
    """
    按「句子 + 停頓」切分字幕，讓每條字幕儘量對應一個完整句子，
    起止時間 = 該句首詞開口到末詞收尾（精確對齊語音，說完正好換條）。

    切分訊號（優先順序從高到低）：
    1. 句末標點（. ? ! 。？！）→ 一句結束，立即切
    2. 詞間停頓 >= pause_ms → 說話人換氣/停頓，切
    3. 兜底：累計時長 >= max_line_ms 或字元數 >= max_chars
       → 在最近的次級標點處軟切，沒有則強制切（避免一條過長一行放不下）

    舊邏輯（照搬 Whisper segment）會把好幾句擠一條、半句甩到下一條、
    超長時按時間在詞中間硬剁；新邏輯以人話的句子為單位。
    """
    # 1) 把所有 segment 的 word 拉平成一個連續列表
    flat = []
    for seg in segments:
        words = seg.words if seg.words else []
        if not words:
            flat.append(_PseudoWord(seg.start, seg.end, seg.text))
        else:
            flat.extend(words)

    if not flat:
        return []

    # 2) 遍歷 word，按句子邊界 / 停頓 / 長度兜底切分
    result = []
    cur = []
    n = len(flat)
    for i, w in enumerate(flat):
        cur.append(w)
        wtext = w.word.strip()
        cur_text = "".join(x.word for x in cur).strip()
        cur_dur_ms = (w.end - cur[0].start) * 1000

        gap_ms = ((flat[i + 1].start - w.end) * 1000) if i + 1 < n else 0

        end_sentence = bool(wtext) and wtext[-1] in SENTENCE_END
        big_pause = gap_ms >= pause_ms
        too_long = cur_dur_ms >= max_line_ms or len(cur_text) >= max_chars

        if end_sentence or big_pause:
            seg_obj = _flush(cur)
            if seg_obj:
                result.append(seg_obj)
            cur = []
        elif too_long:
            cut = _find_soft_cut(cur)
            if cut is None or cut >= len(cur) - 1:
                cut = _find_pause_cut(cur)  # 無次級標點 → 退而求其次，在內部最大停頓處切
            if cut is not None and cut < len(cur) - 1:
                head, cur = cur[:cut + 1], cur[cut + 1:]
                seg_obj = _flush(head)
                if seg_obj:
                    result.append(seg_obj)
            else:
                seg_obj = _flush(cur)
                if seg_obj:
                    result.append(seg_obj)
                cur = []

    if cur:
        seg_obj = _flush(cur)
        if seg_obj:
            result.append(seg_obj)

    # 3) 清洗後處理
    return _postprocess(result)


def _transcribe_mlx(audio_path: str, language: str = None):
    """MLX Whisper 轉寫（Metal GPU 加速，預設引擎）"""
    try:
        import mlx_whisper
    except ImportError:
        print("錯誤：mlx-whisper 未安裝，請執行：pip3 install --break-system-packages mlx-whisper",
              file=sys.stderr)
        return None

    print("轉寫引擎：MLX Whisper (Metal GPU)", file=sys.stderr)
    print(f"轉寫中：{audio_path}", file=sys.stderr)

    kwargs = {
        "path_or_hf_repo": "mlx-community/whisper-large-v3-turbo",
        "word_timestamps": True,
    }
    if language:
        kwargs["language"] = language

    result = mlx_whisper.transcribe(audio_path, **kwargs)

    lang = result.get("language", "unknown")
    print(f"檢測語言：{lang}", file=sys.stderr)

    # 轉換為與 faster-whisper 相容的 segment 物件
    class Seg:
        def __init__(self, d):
            self.start = d["start"]
            self.end = d["end"]
            self.text = d.get("text", "")
            self.words = [Word(w) for w in d.get("words", [])]

    class Word:
        def __init__(self, d):
            self.start = d["start"]
            self.end = d["end"]
            self.word = d.get("word", "")

    return [Seg(s) for s in result.get("segments", [])]


def _transcribe_faster(audio_path: str, model_name: str, language: str = None):
    """faster-whisper 轉寫（CPU，兜底引擎）"""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("錯誤：faster-whisper 未安裝，請執行：pip3 install --break-system-packages faster-whisper",
              file=sys.stderr)
        return None

    print(f"轉寫引擎：faster-whisper (CPU), 模型：{model_name}", file=sys.stderr)
    model = WhisperModel(model_name, device="cpu", compute_type="int8")

    print(f"轉寫中：{audio_path}", file=sys.stderr)
    transcribe_kwargs = {"word_timestamps": True}
    if language:
        transcribe_kwargs["language"] = language

    segments_iter, info = model.transcribe(audio_path, **transcribe_kwargs)
    print(f"檢測語言：{info.language}（置信度 {info.language_probability:.0%}）", file=sys.stderr)

    return list(segments_iter)


def transcribe_to_srt(audio_path: str, output_path: str, engine: str = "mlx",
                       model_name: str = "large-v3-turbo",
                       language: str = None, max_line_ms: int = 6000,
                       pause_ms: int = 500):
    """主函式：轉寫音訊並輸出 SRT。預設 MLX Whisper，失敗自動降級 faster-whisper。"""

    segments = None

    if engine == "mlx":
        segments = _transcribe_mlx(audio_path, language)
        if segments is None:
            print("MLX Whisper 不可用，降級到 faster-whisper...", file=sys.stderr)
            segments = _transcribe_faster(audio_path, model_name, language)
    else:
        segments = _transcribe_faster(audio_path, model_name, language)
        if segments is None:
            print("faster-whisper 不可用，降級到 MLX Whisper...", file=sys.stderr)
            segments = _transcribe_mlx(audio_path, language)

    if segments is None:
        print("錯誤：沒有可用的轉寫引擎", file=sys.stderr)
        sys.exit(1)

    # 合併為合理的字幕段
    srt_segments = merge_words_to_segments(segments, max_line_ms=max_line_ms, pause_ms=pause_ms)

    # 寫入 SRT 檔案
    with open(output_path, "w", encoding="utf-8") as f:
        for i, seg in enumerate(srt_segments, 1):
            f.write(f"{i}\n")
            f.write(f"{format_timestamp(seg['start'])} --> {format_timestamp(seg['end'])}\n")
            f.write(f"{seg['text']}\n\n")

    print(f"完成！共 {len(srt_segments)} 條字幕 → {output_path}", file=sys.stderr)
    return output_path


def main():
    parser = argparse.ArgumentParser(description="生成精確時間戳 SRT（預設 MLX Whisper）")
    parser.add_argument("audio", help="音訊檔案路徑")
    parser.add_argument("--output", "-o", help="輸出 SRT 路徑（預設與音訊同名）")
    parser.add_argument("--engine", "-e", default="mlx", choices=["mlx", "faster"],
                       help="轉寫引擎（預設 mlx，可選 faster）")
    parser.add_argument("--model", "-m", default="large-v3-turbo",
                       help="faster-whisper 模型（預設 large-v3-turbo）")
    parser.add_argument("--language", "-l", default=None,
                       help="語言程式碼（預設自動檢測）")
    parser.add_argument("--max-line-ms", type=int, default=6000,
                       help="單條字幕最大時長毫秒數（預設 6000）")
    parser.add_argument("--pause-ms", type=int, default=500,
                       help="詞間停頓超過此毫秒數則斷句（預設 500）")

    args = parser.parse_args()

    audio_path = Path(args.audio)
    if not audio_path.exists():
        print(f"錯誤：檔案不存在 {audio_path}", file=sys.stderr)
        sys.exit(1)

    output_path = args.output or str(audio_path.with_suffix(".srt"))

    transcribe_to_srt(
        str(audio_path),
        output_path,
        engine=args.engine,
        model_name=args.model,
        language=args.language,
        max_line_ms=args.max_line_ms,
        pause_ms=args.pause_ms,
    )


if __name__ == "__main__":
    main()
