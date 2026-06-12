#!/usr/bin/env python3
"""
抖音資源下載指令碼 - 監聽API獲取JSON，支援下載影片和音訊
使用yt-dlp下載，需要先執行 douyin_login.py 登入
"""

import sys
import json
import time
import subprocess
import argparse
import re
import os
from pathlib import Path

try:
    from patchright.sync_api import sync_playwright
except ImportError:
    print("❌ 錯誤: 未安裝 patchright")
    print("請執行: pip install patchright")
    sys.exit(1)


def generate_clean_filename(title, output_dir=None):
    """
    生成乾淨的檔名：提取前15個字元，去除所有符號，如有重複新增序號

    Args:
        title: 原始影片標題
        output_dir: 輸出目錄（用於檢查重複檔案）

    Returns:
        清理後的檔名（不含副檔名）
    """
    # 去除所有符號，保留中文、英文、數字
    clean = re.sub(r'[^\w\u4e00-\u9fff]', '', title)

    # 提取前15個字元
    base_name = clean[:15]

    # 如果提供了輸出目錄，檢查是否有重複檔案
    if output_dir:
        output_path = Path(output_dir)
        if output_path.exists():
            # 檢查是否已存在同名檔案
            existing_files = list(output_path.glob(f"{base_name}-音訊.m4a"))

            if existing_files:
                # 有重複，新增序號
                counter = 2
                while True:
                    new_name = f"{base_name}_{counter}"
                    test_file = output_path / f"{new_name}-音訊.m4a"
                    if not test_file.exists():
                        base_name = new_name
                        break
                    counter += 1

    return base_name


def get_video_info(json_file):
    """從JSON檔案解析影片資訊"""
    with open(json_file, 'r') as f:
        data = json.load(f)

    aweme_detail = data['aweme_detail']
    video_title = aweme_detail.get('desc', 'douyin_video')[:50]

    # 提取音訊資訊
    audio_url = None
    if 'video' in aweme_detail and 'bit_rate_audio' in aweme_detail['video']:
        audio_list = aweme_detail['video']['bit_rate_audio']
        if audio_list and len(audio_list) > 0:
            audio_meta = audio_list[0].get('audio_meta', {})
            url_list = audio_meta.get('url_list', {})
            audio_url = url_list.get('main_url') or url_list.get('backup_url')

    # 提取所有影片解析度
    video_formats = []
    if 'bit_rate' in aweme_detail['video']:
        seen_resolutions = set()

        for br in aweme_detail['video']['bit_rate']:
            play_addr = br.get('play_addr', {})
            width = play_addr.get('width', 0)
            height = play_addr.get('height', 0)
            gear_name = play_addr.get('gear_name', 'unknown')
            data_size = play_addr.get('data_size', 0)

            if width == 0 or height == 0:
                continue

            resolution_key = f"{width}x{height}"
            if resolution_key in seen_resolutions:
                continue
            seen_resolutions.add(resolution_key)

            # 獲取URL
            url_list = play_addr.get('url_list', [])
            if url_list and len(url_list) > 0:
                first_url = url_list[0]
                if isinstance(first_url, str):
                    video_url = first_url
                elif isinstance(first_url, dict):
                    video_url = first_url.get('main_url', '')
                else:
                    video_url = str(first_url) if first_url else ''

                if video_url:
                    video_formats.append({
                        'width': width,
                        'height': height,
                        'resolution': resolution_key,
                        'gear_name': gear_name,
                        'size_mb': data_size / 1024 / 1024 if data_size else 0,
                        'url': video_url
                    })

    # 按解析度排序（從高到低）
    video_formats.sort(key=lambda x: (x['width'] * x['height']), reverse=True)

    return {
        'title': video_title,
        'audio_url': audio_url,
        'video_formats': video_formats
    }


def list_resources(video_info):
    """列出所有可用資源"""
    title = video_info['title']

    print(f"\n📺 影片: {title}")
    print(f"\n{'='*80}")
    print(f"{'影片選項':}")
    print(f"{'='*80}")

    if video_info['video_formats']:
        for i, fmt in enumerate(video_info['video_formats'], 1):
            resolution_name = get_resolution_name(fmt['width'], fmt['height'])
            print(f"{i}. {fmt['resolution']:12} ({resolution_name:8}) - {fmt['size_mb']:6.1f} MB")

    print(f"\n{'='*80}")
    print(f"{'音訊選項':}")
    print(f"{'='*80}")
    print(f"a. 僅音訊 - AAC格式, 約2.7MB")
    print(f"{'='*80}\n")


def get_resolution_name(width, height):
    """根據解析度返回名稱"""
    if width >= 3840:
        return "4K"
    elif width >= 2560:
        return "2K"
    elif width >= 1920:
        return "1080p"
    elif width >= 1280:
        return "720p"
    elif width >= 1024:
        return "540p"
    else:
        return "標清"


def download_with_ytdlp(url, output_file, referer="https://www.douyin.com/"):
    """使用yt-dlp下載資源"""
    cmd = [
        'yt-dlp',
        '--add-header', f'Referer:{referer}',
        '--no-warnings',
        '-o', str(output_file),
        url
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"❌ 下載失敗: {result.stderr}")
        return False

    return True


def load_outdir(cli_outdir=None):
    """
    解析輸出根目錄，優先順序：
    1) 命令列 --outdir（絕對路徑）
    2) 本技能目錄下 config.json 的 output_dir
    3) 無配置或無效時，互動提示使用者輸入絕對路徑並寫回 config.json
    """

    skill_root = Path(__file__).resolve().parent.parent
    config_path = skill_root / "config.json"
    example_path = skill_root / "config.example.json"

    def ensure_abs_dir(path_str):
        p = Path(os.path.expanduser(str(path_str)))
        if not p.is_absolute():
            return None
        p = p.resolve()
        if p.exists() and p.is_file():
            return None
        return p

    def read_config_output_dir():
        if not config_path.exists():
            return None
        try:
            cfg = json.loads(config_path.read_text("utf-8"))
        except Exception:
            return None
        if not isinstance(cfg, dict):
            return None
        v = cfg.get("output_dir")
        return str(v).strip() if isinstance(v, (str, int, float)) and str(v).strip() else None

    def write_config_output_dir(outdir: Path):
        # 儘量保留已有 config.json 的其他欄位；若沒有 __ui，則從 config.example.json 複製。
        cfg = {}
        if config_path.exists():
            try:
                obj = json.loads(config_path.read_text("utf-8"))
                if isinstance(obj, dict):
                    cfg = obj
            except Exception:
                cfg = {}

        cfg["output_dir"] = str(outdir)
        if not isinstance(cfg.get("settings"), dict):
            cfg["settings"] = {}
        if not isinstance(cfg.get("secrets"), dict):
            cfg["secrets"] = {}

        if not isinstance(cfg.get("__ui"), dict):
            try:
                ex = json.loads(example_path.read_text("utf-8")) if example_path.exists() else None
                if isinstance(ex, dict) and isinstance(ex.get("__ui"), dict):
                    cfg["__ui"] = ex.get("__ui")
            except Exception:
                pass

        text = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
        config_path.write_text(text, encoding="utf-8")

    def prompt_outdir():
        if not sys.stdin.isatty():
            print("❌ 未找到有效的輸出路徑，且當前環境不支援互動。請使用 --outdir 或先在 config.json 中填寫 output_dir（絕對路徑）。")
            sys.exit(1)
        while True:
            user_input = input("請輸入輸出根目錄（絕對路徑，如 /Users/xxx/Downloads）：").strip()
            if not user_input:
                print("❌ 路徑不能為空，請重新輸入。")
                continue
            path = ensure_abs_dir(user_input)
            if not path:
                print("❌ 必須是絕對路徑且不能指向現有檔案，請重新輸入。")
                continue
            path.mkdir(parents=True, exist_ok=True)
            try:
                write_config_output_dir(path)
                print(f"✅ 已儲存輸出根目錄到 {config_path}")
            except Exception as e:
                print(f"⚠️  寫入 {config_path} 失敗：{e}")
            return path

    if cli_outdir:
        path = ensure_abs_dir(cli_outdir)
        if not path:
            print("❌ --outdir 必須是絕對路徑且不能指向檔案。")
            sys.exit(1)
        return path

    outdir_value = read_config_output_dir()
    if outdir_value:
        path = ensure_abs_dir(outdir_value)
        if path:
            return path
        print("⚠️ 檢測到 config.json 中的 output_dir 無效，將引導重新填寫。")
        return prompt_outdir()

    print("⚠️ 未在 config.json 找到 output_dir，將引導設定輸出目錄（絕對路徑）。")
    return prompt_outdir()


def standardize_url(video_url: str) -> str:
    """將各種抖音連結規範為 https://www.douyin.com/video/<id>"""
    if "modal_id=" in video_url:
        import urllib.parse as up
        parsed = up.urlparse(video_url)
        qs = up.parse_qs(parsed.query)
        mid = qs.get("modal_id", [None])[0]
        if mid:
            return f"https://www.douyin.com/video/{mid}"
    # 簡單提取末尾數字ID
    import re
    m = re.search(r'/video/(\\d+)', video_url)
    if m:
        return f"https://www.douyin.com/video/{m.group(1)}"
    return video_url


def download_douyin_resources(video_url, tmp_dir, mode='video', resolution=None, final_dir=None):
    """下載抖音資源的主函式

    Args:
        video_url: 抖音影片 URL
        tmp_dir: 臨時目錄（儲存 aweme_detail.json 等）
        mode: video/audio/both/list
        resolution: 期望解析度
        final_dir: 最終輸出目錄（儲存 mp4/m4a）。不傳則與 tmp_dir 相同（向後相容）
    """

    # 瀏覽器資料目錄
    user_data_dir = Path(__file__).parent.parent / "data" / "browser_state" / "douyin_profile"

    if not user_data_dir.exists():
        print("❌ 錯誤: 未檢測到瀏覽器登入狀態")
        print(f"   請先執行: python {Path(__file__).parent / 'douyin_login.py'}")
        return False

    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    if final_dir is None:
        final_dir = tmp_dir
    final_dir = Path(final_dir)
    final_dir.mkdir(parents=True, exist_ok=True)

    # 反檢測配置
    browser_args = [
        '--disable-blink-features=AutomationControlled',
        '--disable-dev-shm-usage',
        '--no-sandbox',
        '--no-first-run',
        '--no-default-browser-check'
    ]

    user_agent = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    print("🌟 啟動瀏覽器並監聽API響應...")

    api_data = None
    video_title = "douyin_video"

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            headless=False,  # 使用可見視窗以降低風控，抓取 aweme detail
            channel="chrome",
            no_viewport=True,
            ignore_default_args=["--enable-automation"],
            user_agent=user_agent,
            args=browser_args
        )

        page = context.pages[0] if context.pages else context.new_page()

        api_count = 0

        def handle_response(response):
            nonlocal api_data, video_title, api_count

            if 'aweme' in response.url:
                api_count += 1
                print(f"  📍 API #{api_count}: {response.url[:80]}...")

            if 'aweme/v1/web/aweme/detail/' in response.url:
                try:
                    data = response.json()
                    print(f"  ✅ 捕獲目標API響應！")

                    if 'aweme_detail' in data:
                        aweme_detail = data['aweme_detail']
                        if 'desc' in aweme_detail:
                            video_title = aweme_detail['desc'][:50]

                    api_data = data
                except Exception as e:
                    print(f"  ⚠️  解析API響應失敗: {e}")

        page.on("response", handle_response)

        try:
            std_url = standardize_url(video_url)
            print(f"📺 正在開啟: {std_url}")
            page.goto(std_url, wait_until="domcontentloaded", timeout=60000)

            print(f"📄 頁面標題: {page.title()}")
            print(f"📄 頁面 URL: {page.url}")

            def is_aweme_detail(resp):
                return 'aweme/v1/web/aweme/detail' in resp.url

            print("⏳ 等待API響應（最多60秒，必要時重新整理重試）...")
            try:
                resp = page.wait_for_event("response", is_aweme_detail, timeout=60000)
                print(f"  ✅ 捕獲目標API響應！status={resp.status}")
                try:
                    data = resp.json()
                except Exception as e_json:
                    print(f"  ⚠️  解析JSON失敗，嘗試讀取文本: {e_json}")
                    try:
                        txt = resp.text()
                        print(f"  ⚠️  detail 文本長度: {len(txt)}")
                        data = json.loads(txt) if txt else None
                    except Exception as e_txt:
                        print(f"  ⚠️  讀取文本失敗: {e_txt}")
                        data = None
                if data and 'aweme_detail' in data:
                    aweme_detail = data['aweme_detail']
                    if 'desc' in aweme_detail:
                        video_title = aweme_detail['desc'][:50]
                    api_data = data
            except Exception as e:
                print(f"  ⚠️  首次等待 detail 失敗: {e}")

            # 兜底：未抓到則重新整理再等 30 秒
            if not api_data:
                print("🔄 未捕獲到 aweme detail，嘗試重新整理再等待 30 秒...")
                try:
                    page.reload(wait_until="domcontentloaded", timeout=60000)
                    resp = page.wait_for_event("response", is_aweme_detail, timeout=30000)
                    print(f"  ✅ 捕獲目標API響應（重新整理後）！status={resp.status}")
                    try:
                        data = resp.json()
                    except Exception as e_json:
                        print(f"  ⚠️  解析JSON失敗，嘗試讀取文本: {e_json}")
                        try:
                            txt = resp.text()
                            print(f"  ⚠️  detail 文本長度: {len(txt)}")
                            data = json.loads(txt) if txt else None
                        except Exception as e_txt:
                            print(f"  ⚠️  讀取文本失敗: {e_txt}")
                            data = None
                    if data and 'aweme_detail' in data:
                        aweme_detail = data['aweme_detail']
                        if 'desc' in aweme_detail:
                            video_title = aweme_detail['desc'][:50]
                        api_data = data
                except Exception as e:
                    print(f"  ⚠️  重新整理後仍未捕獲 detail: {e}")

            if not api_data:
                print("❌ 未捕獲到API響應資料")
                print("可能的原因：")
                print("  1. 登入狀態已過期，請重新執行登入指令碼")
                print("  2. 影片連結無效或影片不存在")
                print("  3. 網路連線問題")
                return False

            # 儲存 API 響應資料（臨時）
            json_file = tmp_dir / "aweme_detail.json"
            with open(json_file, 'w') as f:
                json.dump(api_data, f, indent=2, ensure_ascii=False)
            print(f"💾 已儲存API資料: {json_file}")

            # 解析影片資訊
            print(f"\n🔍 解析影片資訊...")
            video_info = get_video_info(json_file)

            # 如果只是列出資源
            if mode == 'list':
                list_resources(video_info)
                return True

            # 下載邏輯
            # 🔥 使用新的智慧檔案命名函式
            clean_title = generate_clean_filename(video_info['title'], final_dir)

            # 顯示生成的檔名
            print(f"📝 生成檔名: {clean_title}-音訊.m4a")

            if mode == 'audio':
                # 僅下載音訊
                if not video_info['audio_url']:
                    print("❌ 未找到音訊URL")
                    return False

                audio_file = final_dir / f"{clean_title}-音訊.m4a"
                print(f"\n📥 正在下載音訊...")
                print(f"   儲存到: {audio_file}")
                print(f"   音訊URL: {video_info['audio_url'][:100]}...")

                try:
                    if download_with_ytdlp(video_info['audio_url'], audio_file):
                        size_mb = audio_file.stat().st_size / 1024 / 1024
                        print(f"✅ 音訊已下載: {audio_file}")
                        print(f"📁 檔案大小: {size_mb:.2f} MB")
                        return True
                    else:
                        print("❌ 下載函式返回False")
                        return False
                except Exception as e:
                    print(f"❌ 下載過程出錯: {e}")
                    import traceback
                    traceback.print_exc()
                    return False

            elif mode == 'video' or mode == 'both':
                # 下載影片
                if not video_info['video_formats']:
                    print("❌ 未找到影片URL")
                    return False

                # 選擇解析度
                if resolution:
                    # 使用者指定的解析度
                    selected_fmt = None
                    for fmt in video_info['video_formats']:
                        if resolution.lower() in fmt['resolution'].lower() or \
                           resolution.lower() in get_resolution_name(fmt['width'], fmt['height']).lower():
                            selected_fmt = fmt
                            break

                    if not selected_fmt:
                        print(f"❌ 未找到指定解析度: {resolution}")
                        print(f"   可用解析度: {[f['resolution'] for f in video_info['video_formats']]}")
                        return False
                else:
                    # 預設選擇最高畫質
                    selected_fmt = video_info['video_formats'][0]

                video_file = final_dir / f"{clean_title}-{selected_fmt['resolution']}.mp4"
                print(f"\n📥 正在下載影片...")
                print(f"   解析度: {selected_fmt['resolution']} ({get_resolution_name(selected_fmt['width'], selected_fmt['height'])})")
                print(f"   儲存到: {video_file}")

                if download_with_ytdlp(selected_fmt['url'], video_file):
                    size_mb = video_file.stat().st_size / 1024 / 1024
                    print(f"✅ 影片已下載: {video_file}")
                    print(f"📁 檔案大小: {size_mb:.2f} MB")

                    # 如果同時下載音訊
                    if mode == 'both' and video_info['audio_url']:
                        audio_file = final_dir / f"{clean_title}-音訊.m4a"
                        print(f"\n📥 正在下載音訊...")
                        print(f"   儲存到: {audio_file}")

                        if download_with_ytdlp(video_info['audio_url'], audio_file):
                            size_mb = audio_file.stat().st_size / 1024 / 1024
                            print(f"✅ 音訊已下載: {audio_file}")
                            print(f"📁 檔案大小: {size_mb:.2f} MB")

                    return True
                return False

        except Exception as e:
            print(f"❌ 錯誤: {e}")
            import traceback
            traceback.print_exc()
            return False

        finally:
            context.close()


def main():
    parser = argparse.ArgumentParser(
        description='抖音資源下載指令碼 - 支援下載影片和音訊',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
使用示例:
  # 下載最高畫質影片（預設）
  python douyin_download.py <URL>

  # 下載指定解析度影片
  python douyin_download.py <URL> --resolution 1080p

  # 僅下載音訊
  python douyin_download.py <URL> --audio

  # 同時下載影片和音訊
  python douyin_download.py <URL> --both

  # 僅列出可用資源
  python douyin_download.py <URL> --list

解析度選項:
  4k, 2k, 1080p, 720p, 540p
        '''
    )

    parser.add_argument('url', help='抖音影片URL')
    parser.add_argument('--audio', action='store_true', help='僅下載音訊')
    parser.add_argument('--video', action='store_true', help='僅下載影片（預設行為）')
    parser.add_argument('--both', action='store_true', help='同時下載影片和音訊')
    parser.add_argument('--resolution', help='影片解析度 (4k/2k/1080p/720p/540p)，預設4k')
    parser.add_argument('--list', action='store_true', help='僅列出可用資源，不下載')
    parser.add_argument('--outdir', help='自定義輸出根目錄（絕對路徑；優先於 config.json 的 output_dir）')

    args = parser.parse_args()

    # 確定模式
    if args.list:
        mode = 'list'
    elif args.audio:
        mode = 'audio'
    elif args.both:
        mode = 'both'
    else:
        mode = 'video'  # 預設

    # 輸出目錄
    outdir_root = load_outdir(args.outdir)
    outdir_root.mkdir(parents=True, exist_ok=True)
    tmp_dir = outdir_root / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    final_dir = outdir_root / "data"
    final_dir.mkdir(parents=True, exist_ok=True)
    print(f"📂 輸出根目錄: {outdir_root}")
    print(f"📂 臨時目錄: {tmp_dir}")
    print(f"📂 最終目錄: {final_dir}")

    # 執行下載
    success = download_douyin_resources(
        args.url,
        tmp_dir,
        mode=mode,
        resolution=args.resolution,
        final_dir=final_dir,
    )

    if success:
        print(f"\n✅ 操作成功完成")
        sys.exit(0)
    else:
        print(f"\n❌ 操作失敗")
        sys.exit(1)


if __name__ == "__main__":
    main()
