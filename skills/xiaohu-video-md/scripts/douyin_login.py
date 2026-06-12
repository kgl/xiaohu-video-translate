#!/usr/bin/env python3
"""
抖音登入指令碼 - 使用持久化瀏覽器上下文
首次使用需要手動登入，之後會自動儲存登入狀態
"""

import sys
import json
from pathlib import Path

try:
    from patchright.sync_api import sync_playwright
except ImportError:
    print("❌ 錯誤: 未安裝 patchright")
    print("請執行: pip install patchright")
    sys.exit(1)


def douyin_login():
    """啟動瀏覽器並等待使用者手動登入抖音"""

    # 瀏覽器資料目錄
    user_data_dir = Path(__file__).parent.parent / "data" / "browser_state" / "douyin_profile"

    print("🌟 啟動Chrome瀏覽器，開啟抖音登入頁面...")

    # 使用真實Chrome和反檢測配置
    browser_args = [
        '--disable-blink-features=AutomationControlled',  # 隱藏自動化特徵
        '--disable-dev-shm-usage',
        '--no-sandbox',
        '--no-first-run',
        '--no-default-browser-check'
    ]

    user_agent = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

    with sync_playwright() as p:
        # 使用持久化上下文（儲存瀏覽器狀態和指紋）
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            headless=False,
            channel="chrome",  # 使用真實Chrome
            no_viewport=True,  # 不設定固定視口
            ignore_default_args=["--enable-automation"],  # 移除自動化標識
            user_agent=user_agent,
            args=browser_args
        )

        # 使用預設頁面
        page = context.pages[0] if context.pages else context.new_page()

        try:
            # 開啟抖音首頁
            douyin_url = "https://www.douyin.com/"
            print(f"📺 正在開啟: {douyin_url}")
            page.goto(douyin_url, wait_until="domcontentloaded", timeout=60000)

            print("\n" + "="*60)
            print("✅ 瀏覽器已開啟抖音頁面！")
            print("="*60)
            print("\n👉 請在瀏覽器中手動登入抖音賬號")
            print("   登入方式：")
            print("   - 手機號驗證碼登入")
            print("   - 掃碼登入")
            print("   - 抖音賬號密碼登入")
            print("\n   💡 登入成功後，指令碼會自動檢測並儲存狀態")
            print("   ⏰ 指令碼最多等待 2 分鐘")
            print("="*60 + "\n")

            # 輪詢檢查登入狀態
            import time
            max_wait_time = 120  # 最多等待 2 分鐘
            start_time = time.time()

            print("🔍 檢測登入狀態中...")

            def is_logged_in(cookie_list):
                # 只看真正的會話 cookie，避免將訪客態 ttwid 誤判為已登入
                valid_names = {'sessionid', 'sessionid_ss', 'sid_guard'}
                for c in cookie_list:
                    name = c.get('name', '')
                    value = c.get('value', '')
                    domain = c.get('domain', '')
                    if name in valid_names and value and len(value) > 10 and 'douyin.com' in domain:
                        return True
                return False

            while True:
                # 檢查登入狀態
                cookies = context.cookies()
                session_cookies = [c for c in cookies if c.get('name') in ['sessionid', 'sessionid_ss', 'sid_guard']]

                if is_logged_in(session_cookies):
                    print(f"\n✅ 檢測到登入成功！")
                    break

                # 檢查超時
                elapsed = time.time() - start_time
                if elapsed >= max_wait_time:
                    print(f"\n⏰ 等待超時（{max_wait_time}秒），指令碼退出")
                    print("   請重新執行指令碼")
                    break

                # 等待 3 秒後再次檢查
                time.sleep(3)
                print(f"   檢測中... ({int(elapsed)}秒)", end='\r')

            # 提取cookies
            cookies = context.cookies()
            print(f"\n✅ 成功提取 {len(cookies)} 個cookies")

            # 儲存cookies到檔案（用於除錯）
            cookies_file = Path(__file__).parent.parent / "data" / "tmp" / "douyin_cookies.json"
            cookies_file.parent.mkdir(parents=True, exist_ok=True)

            with open(cookies_file, 'w') as f:
                json.dump(cookies, f, indent=2)

            print(f"📁 Cookies已儲存到: {cookies_file}")
            print(f"📁 瀏覽器狀態已儲存在: {user_data_dir}")

            # 檢查關鍵cookies
            session_cookies = [c for c in cookies if c.get('name') in ['sessionid', 'sessionid_ss', 'sid_guard']]

            if session_cookies:
                print(f"\n✅ 登入成功！檢測到 {len(session_cookies)} 個關鍵cookies")
                print("\n🔑 關鍵Cookies:")
                for cookie in session_cookies:
                    print(f"   - {cookie['name']}: {cookie['value'][:30]}...")
            else:
                print("\n⚠️  未檢測到登入cookies，可能登入未成功")
                print("   請重新執行此指令碼")

            print("\n" + "="*60)
            print("✅ 完成！瀏覽器已關閉")
            print("💡 下次使用時會自動使用本次的登入狀態，無需重複登入")
            print("="*60)

        except Exception as e:
            print(f"❌ 錯誤: {e}")
            import traceback
            traceback.print_exc()

        finally:
            context.close()


if __name__ == "__main__":
    douyin_login()
