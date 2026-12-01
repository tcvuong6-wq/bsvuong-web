# ZALO_CLOUD_V2
r"""
Kịch bản tự động gửi bài viết + ảnh vào mục 'Cloud của tôi' (KEY_NAME_SEND2ME) trên Zalo Web (chat.zalo.me)
sử dụng chung hồ sơ cố định D:\bsvuong-web\chrome_fb_profile.

Tính năng:
- `--login [--qr-out PATH]`: Mở Zalo Web quét mã QR 1 lần duy nhất và lưu phiên cố định.
- `--text-file PATH --image PATH`: Tự động gửi cả ảnh minh họa (qua file chooser chuẩn) + toàn bộ nội dung bài viết vào 'Cloud của tôi'.
- `--image-only PATH`: Chỉ gửi ảnh minh họa vào 'Cloud của tôi'.
"""
import argparse
import os
import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"
ZALO_URL = "https://chat.zalo.me/"


def is_logged_in(page) -> bool:
    url = page.url.lower()
    if "id.zalo.me" in url or "login" in url:
        return False
    selectors = [
        "div[data-translate-title='KEY_NAME_SEND2ME']",
        "#contact-search-input",
        "div[data-id='div_Main_TabChat']",
        "span:has-text('Cloud của tôi')",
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
    ]
    for sel in direct_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            page.wait_for_timeout(2500)
            return True

    search = page.locator("#contact-search-input, input[placeholder*='Tìm kiếm'], input[placeholder*='Search']").first
    if search.count() > 0 and search.is_visible():
        search.click()
        search.fill("Cloud của tôi")
        page.wait_for_timeout(2500)
        res = page.locator("div:has-text('Cloud của tôi')").last
        if res.count() > 0 and res.is_visible():
            res.click()
            page.wait_for_timeout(2500)
            return True
    return False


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
        print("ZALO_ANH: Da gui anh minh hoa thanh cong vao Cloud cua toi.")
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
    try:
        box = page.locator("#richInput, div[id='richInput'], div[contenteditable='true']").last
        box.wait_for(state="visible", timeout=15000)
        box.click()
        page.evaluate("text => navigator.clipboard.writeText(text)", post_content)
        page.keyboard.press("Control+V")
        page.wait_for_timeout(1800)
        page.keyboard.press("Enter")
        page.wait_for_timeout(3500)
        print("ZALO_TEXT: Da gui noi dung bai viet thanh cong vao Cloud cua toi.")
        return True
    except Exception as e:
        print(f"LOI_ZALO_TEXT: {e}")
        return False


def login_zalo_once(test_text_file: str | None = None, test_image: str | None = None, qr_out: str | None = None):
    print("Dang mo Zalo Web (chat.zalo.me) de quet ma QR 1 lan duy nhat...")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            permissions=["clipboard-read", "clipboard-write"],
            args=["--start-maximized", "--disable-notifications", "--profile-directory=Default"],
        )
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
                if test_image:
                    _send_image_on_page(page, test_image)
                if test_text_file:
                    _send_text_on_page(page, test_text_file)

        ctx.close()
    if logged:
        print("HOAN_TAT_LUU_PHIEN_ZALO")
    else:
        print("HET_GIO_CHO_QUET_QR_ZALO")
        sys.exit(2)


def send_to_zalo_cloud(text_file: str | None = None, image_path: str | None = None):
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            permissions=["clipboard-read", "clipboard-write"],
            args=["--start-maximized", "--disable-notifications", "--profile-directory=Default"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ZALO_URL, timeout=60000)
        page.wait_for_timeout(5000)
        if not is_logged_in(page):
            print("CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web chua dang nhap (can quet ma QR 1 lan).")
            ctx.close()
            sys.exit(2)

        if not _open_cloud_chat(page):
            print("LOI_ZALO: Khong mo duoc muc 'Cloud cua toi'.")
            ctx.close()
            sys.exit(1)

        ok_img = _send_image_on_page(page, image_path) if image_path else True
        ok_txt = _send_text_on_page(page, text_file) if text_file else True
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
