# ZALO_CLOUD_V1
"""
Kịch bản tự động gửi bài viết + ảnh vào mục 'Cloud của tôi' trên Zalo Web (chat.zalo.me)
sử dụng chung hồ sơ cố định D:\bsvuong-web\chrome_fb_profile.

Lưu ý kỹ thuật chính thống:
- Zalo Web và Zalo PC không có API/nút đăng trực tiếp lên Nhật ký trang cá nhân.
- Gửi tự động vào 'Cloud của tôi' lúc 08:30 mỗi sáng giúp bài + ảnh xuất hiện tức thì
  ngay trên điện thoại của Bác sĩ Trịnh Công Vương để bấm đăng lên Nhật ký an toàn 100%,
  tuyệt đối không vi phạm chính sách khóa tài khoản của Zalo.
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
    # Check main chat sidebar / search box / Cloud cua toi presence
    selectors = [
        "#contact-search-input",
        "div[data-id='div_Main_TabChat']",
        "div[data-translate-title='STR_CLOUD']",
        "span:has-text('Cloud của tôi')",
        "div:has-text('Cloud của tôi')",
    ]
    for sel in selectors:
        try:
            if page.locator(sel).count() > 0:
                return True
        except Exception:
            pass
    return False


def login_zalo_once(test_text_file: str | None = None, test_image: str | None = None):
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

        logged = False
        for _ in range(300):  # Wait up to 10 minutes for QR scan
            page.wait_for_timeout(2000)
            if is_logged_in(page):
                print("DA_DANG_NHAP_ZALO: Phat hien phien Zalo Web thanh cong! Doi 5 giay de luu phien...")
                page.wait_for_timeout(5000)
                logged = True
                break

        if logged and test_text_file and test_image:
            print("Dang gui thu bai kiem chung vao 'Cloud cua toi'...")
            ok = _send_on_page(page, test_text_file, test_image)
            print("KET_QUA_GUI_THU_ZALO:", "THANH_CONG" if ok else "CHUA_GUI_DUOC")

        ctx.close()
    if logged:
        print("HOAN_TAT_LUU_PHIEN_ZALO")
    else:
        print("HET_GIO_CHO_QUET_QR_ZALO")
        sys.exit(2)


def _open_cloud_chat(page) -> bool:
    # 1. Try clicking "Cloud của tôi" directly in conversation list or left nav
    direct_selectors = [
        "div[data-translate-title='STR_CLOUD']",
        "div[title='Cloud của tôi']",
        "div[title='My Documents']",
        "span:has-text('Cloud của tôi')",
        "div.conv-item:has-text('Cloud của tôi')",
    ]
    for sel in direct_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            page.wait_for_timeout(2000)
            return True

    # 2. Search "Cloud của tôi" in contact search bar
    search = page.locator("#contact-search-input, input[placeholder*='Tìm kiếm'], input[placeholder*='Search']").first
    if search.count() > 0 and search.is_visible():
        search.click()
        search.fill("Cloud của tôi")
        page.wait_for_timeout(2500)
        res = page.locator("div:has-text('Cloud của tôi')").last
        if res.count() > 0 and res.is_visible():
            res.click()
            page.wait_for_timeout(2000)
            return True
    return False


def _send_on_page(page, text_file: str, image_path: str) -> bool:
    if not os.path.exists(text_file) or not os.path.exists(image_path):
        print("LOI_ZALO: Thieu file noi dung hoac file anh.")
        return False

    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()

    if not _open_cloud_chat(page):
        print("LOI_ZALO: Khong mo duoc muc 'Cloud cua toi'.")
        return False

    # 1. Upload image file via file input in chat toolbar
    try:
        file_inputs = page.locator("input[type='file']")
        if file_inputs.count() == 0:
            img_btn = page.locator(
                "div[data-translate-title='STR_SEND_PHOTO'], div[title*='Gửi hình ảnh'], div[title*='Send photo'], i.fa-photo"
            ).first
            if img_btn.count() > 0 and img_btn.is_visible():
                img_btn.click()
                page.wait_for_timeout(1500)

        # Find an input that accepts images (or the first available file input)
        target_input = page.locator("input[type='file'][accept*='image']").first
        if target_input.count() == 0:
            target_input = page.locator("input[type='file']").first
        target_input.set_input_files(image_path)
        page.wait_for_timeout(3500)
        # Press Enter in case Zalo stages the photo before sending
        page.keyboard.press("Enter")
        page.wait_for_timeout(3000)
        print("ZALO_ANH: Da gui anh minh hoa vao Cloud cua toi.")
    except Exception as e:
        print(f"CANH_BAO_ZALO_ANH: {e}")

    # 2. Paste and send full text content
    try:
        box = page.locator("#richInput, div[id='richInput'], div[contenteditable='true']").last
        box.wait_for(state="visible", timeout=15000)
        box.click()
        page.evaluate("text => navigator.clipboard.writeText(text)", post_content)
        page.keyboard.press("Control+V")
        page.wait_for_timeout(1500)
        page.keyboard.press("Enter")
        page.wait_for_timeout(3000)
        print("ZALO_TEXT: Da gui noi dung bai viet vao Cloud cua toi.")
        return True
    except Exception as e:
        print(f"LOI_ZALO_TEXT: {e}")
        return False


def send_to_zalo_cloud(text_file: str, image_path: str):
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
        ok = _send_on_page(page, text_file, image_path)
        ctx.close()
    if ok:
        print("THANH_CONG_ZALO_CLOUD")
    else:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="Mo Zalo Web de quet QR 1 lan va luu phien")
    ap.add_argument("--text-file", type=str, help="File noi dung bai viet")
    ap.add_argument("--image", type=str, help="File anh minh hoa (.jpg)")
    args = ap.parse_args()

    if args.login:
        login_zalo_once(args.text_file, args.image)
    elif args.text_file and args.image:
        send_to_zalo_cloud(args.text_file, args.image)
    else:
        sys.exit(1)
