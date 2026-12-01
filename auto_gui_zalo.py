# ZALO_CLOUD_V3_VERIFIED
r"""
Kịch bản tự động gửi bài viết + ảnh vào mục 'Cloud của tôi' / 'My Documents' (KEY_NAME_SEND2ME)
trên Zalo Web (chat.zalo.me) sử dụng chung hồ sơ cố định D:\bsvuong-web\chrome_fb_profile.

Nâng cấp V3_VERIFIED:
- Tự động dọn khóa Chrome và retry khởi chạy tối đa 3 lần (chống TargetClosedError).
- Hỗ trợ nhận diện cả giao diện tiếng Việt ('Cloud của tôi') và tiếng Anh ('My Documents').
- Dán nội dung kèm kiểm tra độ dài và fallback insert_text nếu clipboard không ăn.
- Xác minh thực tế tiêu đề bài viết đã xuất hiện trong lịch sử chat sau khi gửi.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"
ZALO_URL = "https://chat.zalo.me/"


def cleanup_profile_locks():
    try:
        ps_cmd = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*chrome_fb_profile*' } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    except Exception:
        pass
    for fname in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        p = os.path.join(PROFILE_DIR, fname)
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass


def launch_browser_with_retry(p):
    last_err = None
    for attempt in range(1, 4):
        cleanup_profile_locks()
        try:
            return p.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=False,
                permissions=["clipboard-read", "clipboard-write"],
                args=["--start-maximized", "--disable-notifications", "--profile-directory=Default"],
            )
        except Exception as e:
            last_err = e
            print(f"  CANH_BAO_ZALO: Khoi chay Chrome lan {attempt}/3 that bai ({e}). Dang thu lai...")
            time.sleep(2.5)
    raise last_err


def is_logged_in(page) -> bool:
    url = page.url.lower()
    if "id.zalo.me" in url or "login" in url:
        return False
    selectors = [
        "div[data-translate-title='KEY_NAME_SEND2ME']",
        "#contact-search-input",
        "div[data-id='div_Main_TabChat']",
        "span:has-text('Cloud của tôi')",
        "span:has-text('My Documents')",
    ]
    for sel in selectors:
        try:
            if page.locator(sel).count() > 0:
                return True
        except Exception:
            pass
    return False


def _open_cloud_chat(page) -> bool:
    direct_selectors = [
        "div[data-translate-title='KEY_NAME_SEND2ME']",
        "div[title='My Documents']",
        "div[data-translate-title='STR_CLOUD']",
        "div[title='Cloud của tôi']",
        "span:has-text('Cloud của tôi')",
        "span:has-text('My Documents')",
    ]
    for sel in direct_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            page.wait_for_timeout(2500)
            return True

    search = page.locator("#contact-search-input, input[placeholder*='Tìm kiếm'], input[placeholder*='Search']").first
    if search.count() > 0 and search.is_visible():
        for query in ("Cloud của tôi", "My Documents"):
            search.click()
            search.fill(query)
            page.wait_for_timeout(2500)
            res = page.locator(f"div:has-text('{query}')").last
            if res.count() > 0 and res.is_visible():
                res.click()
                page.wait_for_timeout(2500)
                return True
    return False


def _extract_fingerprint(post_content: str) -> str:
    for ln in post_content.splitlines():
        s = ln.strip()
        if s:
            cleaned = re.sub(r"^[^\wÀ-ỹ]+", "", s).strip()
            return cleaned[:32].upper()
    return ""


def _send_image_on_page(page, image_path: str) -> bool:
    if not os.path.exists(image_path):
        print("LOI_ZALO_ANH: Khong ton tai file anh:", image_path)
        return False
    try:
        photo_btn = page.locator(
            "div[data-translate-title='STR_SEND_PHOTO'], div[title='Gửi hình ảnh'], div[title='Send photo']"
        ).first
        photo_btn.wait_for(state="visible", timeout=15000)
        with page.expect_file_chooser(timeout=15000) as fc_info:
            photo_btn.click()
        file_chooser = fc_info.value
        file_chooser.set_files(image_path)
        page.wait_for_timeout(4500)
        print("ZALO_ANH: Da gui anh minh hoa thanh cong vao Cloud cua toi / My Documents.")
        return True
    except Exception as e:
        print(f"LOI_ZALO_ANH: {e}")
        return False


def _send_text_on_page(page, text_file: str) -> bool:
    if not os.path.exists(text_file):
        print("LOI_ZALO_TEXT: Khong ton tai file noi dung:", text_file)
        return False
    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()
    fp = _extract_fingerprint(post_content)
    try:
        box = page.locator("#richInput, div[id='richInput'], div[contenteditable='true']").last
        box.wait_for(state="visible", timeout=15000)
        box.click()
        page.wait_for_timeout(400)
        try:
            page.evaluate("text => navigator.clipboard.writeText(text)", post_content)
            page.keyboard.press("Control+V")
            page.wait_for_timeout(1800)
        except Exception:
            pass

        cur_len = len((box.inner_text() or "").strip())
        if cur_len < max(40, int(len(post_content) * 0.5)):
            print(f"  Zalo clipboard dan thieu ({cur_len}/{len(post_content)}) -> dung fallback insert_text...")
            box.click()
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            lines = post_content.splitlines()
            for idx, ln in enumerate(lines):
                if ln:
                    page.keyboard.insert_text(ln)
                if idx < len(lines) - 1:
                    page.keyboard.press("Shift+Enter")
            page.wait_for_timeout(1200)

        page.keyboard.press("Enter")
        page.wait_for_timeout(4000)

        # Xác minh dấu vân tay đã xuất hiện trong cửa sổ chat
        body = (page.inner_text("body") or "").upper()
        if fp and fp not in body:
            print(f"CANH_BAO_ZALO_TEXT: Khong tim thay dau van tay '{fp}' trong cua so chat sau khi gui.")
            return False
        print("ZALO_TEXT: Da gui va xac minh noi dung bai viet thanh cong vao Cloud cua toi / My Documents.")
        return True
    except Exception as e:
        print(f"LOI_ZALO_TEXT: {e}")
        return False


def login_zalo_once(test_text_file: str | None = None, test_image: str | None = None, qr_out: str | None = None):
    print("Dang mo Zalo Web (chat.zalo.me) de quet ma QR 1 lan duy nhat...")
    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ZALO_URL, timeout=60000)
        page.bring_to_front()
        page.wait_for_timeout(4000)

        if qr_out and not is_logged_in(page):
            try:
                qr_el = page.locator("div.qrcode, .qr-container, img[alt*='QR'], canvas").first
                if qr_el.count() > 0 and qr_el.is_visible():
                    qr_el.screenshot(path=qr_out)
                else:
                    page.screenshot(path=qr_out)
                print(f"QR_SAVED: {qr_out}")
            except Exception as e:
                page.screenshot(path=qr_out)
                print(f"QR_SAVED_FULL: {qr_out} ({e})")

        logged = False
        for _ in range(300):
            page.wait_for_timeout(2000)
            if is_logged_in(page):
                print("DA_DANG_NHAP_ZALO: Phat hien phien Zalo Web thanh cong! Doi 5 giay de luu phien...")
                page.wait_for_timeout(5000)
                logged = True
                break

        if logged and (test_text_file or test_image):
            if _open_cloud_chat(page):
                if test_text_file:
                    _send_text_on_page(page, test_text_file)
                if test_image:
                    _send_image_on_page(page, test_image)

        ctx.close()
    if logged:
        print("HOAN_TAT_LUU_PHIEN_ZALO")
    else:
        print("HET_GIO_CHO_QUET_QR_ZALO")
        sys.exit(2)


def send_to_zalo_cloud(text_file: str | None = None, image_path: str | None = None):
    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ZALO_URL, timeout=60000)
        page.wait_for_timeout(5000)
        if not is_logged_in(page):
            print("CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web chua dang nhap (can quet ma QR 1 lan).")
            ctx.close()
            sys.exit(2)

        if not _open_cloud_chat(page):
            print("LOI_ZALO: Khong mo duoc muc 'Cloud cua toi' / 'My Documents'.")
            ctx.close()
            sys.exit(1)

        ok_txt = _send_text_on_page(page, text_file) if text_file else True
        ok_img = _send_image_on_page(page, image_path) if image_path else True
        ctx.close()

    if ok_img and ok_txt:
        print("THANH_CONG_ZALO_CLOUD")
    else:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="Mo Zalo Web de quet QR 1 lan va luu phien")
    ap.add_argument("--qr-out", type=str, help="Duong dan luu anh chup ma QR")
    ap.add_argument("--text-file", type=str, help="File noi dung bai viet")
    ap.add_argument("--image", type=str, help="File anh minh hoa (.jpg)")
    args = ap.parse_args()

    if args.login:
        login_zalo_once(args.text_file, args.image, args.qr_out)
    elif args.text_file or args.image:
        send_to_zalo_cloud(args.text_file, args.image)
    else:
        sys.exit(1)
