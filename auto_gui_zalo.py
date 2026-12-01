# ZALO_CLOUD_V5_VERIFIED
r"""
Kịch bản tự động gửi bài viết + ảnh vào mục 'Cloud của tôi' / 'My Documents' (KEY_NAME_SEND2ME)
trên Zalo Web (chat.zalo.me) sử dụng chung hồ sơ cố định D:\bsvuong-web\chrome_fb_profile.

Nâng cấp V5_VERIFIED (rà soát thực chiến DOM Zalo Web):
1. Dọn khóa Chrome & retry khởi chạy tối đa 3 lần (chống TargetClosedError).
2. Nhận diện cả giao diện tiếng Việt ('Cloud của tôi') và tiếng Anh ('My Documents').
3. CHỐNG GỬI TRÙNG chính xác trong khung chat `#messageView` (không quét nhầm sidebar).
4. Thứ tự gửi an toàn: ẢNH TRƯỚC -> CHỮ SAU. Nếu ảnh lỗi sẽ dừng ngay không gửi chữ,
   tránh bẫy 'đã có chữ nhưng thiếu ảnh' khi chạy bù.
5. XÁC MINH THỰC TẾ gửi ảnh: đếm số lượng ảnh (`div[data-id*='SentMsg_Photo']` & `img[src^='blob:']`)
   trong `#messageView` trước và sau `set_files` (chờ tối đa 25 giây) để khẳng định ảnh đã gửi thật sự.
6. XÁC MINH THỰC TẾ gửi chữ: dán + fallback `insert_text`, kiểm tra `#richInput` đã rỗng sau khi nhấn Enter
   (nếu còn chữ tự bấm nút gửi / Enter lại), và xác minh dấu vân tay xuất hiện trong `#messageView`.
7. Tự retry tối đa 2 lần cho mỗi bước gửi ảnh/chữ nếu mạng chập chờn; chụp ảnh lỗi vào `ban_nhap/noi_nha/logs/`.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"
DEBUG_DIR = r"D:\bsvuong-web\ban_nhap\noi_nha\logs"
ZALO_URL = "https://chat.zalo.me/"
TZ_VN = timezone(timedelta(hours=7))


def normalize_for_match(text: str) -> str:
    s = (text or "").upper()
    s = re.sub(r"[^0-9A-ZÀ-Ỹ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _extract_fingerprint(post_content: str) -> str:
    for ln in post_content.splitlines():
        s = ln.strip()
        if s:
            norm = normalize_for_match(s)
            words = norm.split()
            fp = ""
            for w in words:
                cand = (fp + " " + w).strip()
                if len(cand) > 36 and len(fp) >= 18:
                    break
                fp = cand
            return fp
    return ""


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


def _get_chat_text(page) -> str:
    mv = page.locator("#messageView").first
    if mv.count() > 0:
        return mv.inner_text() or ""
    return page.inner_text("body") or ""


def _count_chat_photos(page) -> tuple[int, int]:
    """Trả về (số khối tin nhắn ảnh SentMsg_Photo, số thẻ img blob trong #messageView)."""
    try:
        res = page.evaluate("""() => {
            const mv = document.querySelector('#messageView') || document.body;
            const photoMsgs = mv.querySelectorAll("div[data-id='div_SentMsg_Photo'], div[data-id='div_LastSentMsg_Photo']").length;
            const blobImgs = mv.querySelectorAll("img[src^='blob:']").length;
            return [photoMsgs, blobImgs];
        }""")
        return int(res[0]), int(res[1])
    except Exception:
        return 0, 0


def _send_image_on_page(page, image_path: str) -> bool:
    if not os.path.exists(image_path):
        print("LOI_ZALO_ANH: Khong ton tai file anh:", image_path)
        return False

    for attempt in range(1, 3):
        try:
            before_msgs, before_blobs = _count_chat_photos(page)
            photo_btn = page.locator(
                "div[data-translate-title='STR_SEND_PHOTO'], div[title='Gửi hình ảnh'], div[title='Send photo']"
            ).first
            photo_btn.wait_for(state="visible", timeout=15000)
            with page.expect_file_chooser(timeout=15000) as fc_info:
                photo_btn.click()
            file_chooser = fc_info.value
            file_chooser.set_files(image_path)
            page.wait_for_timeout(2000)

            # Nếu Zalo bật hộp thoại preview ảnh có nút Gửi thì bấm xác nhận (chỉ trong modal/dialog)
            modal_send = page.locator(
                "div.zl-modal div[data-translate-inner='STR_SEND'], "
                "div[role='dialog'] button:has-text('Gửi'), "
                "div.zl-modal button:has-text('Gửi')"
            ).last
            if modal_send.count() > 0 and modal_send.is_visible():
                try:
                    modal_send.click()
                    page.wait_for_timeout(2000)
                except Exception:
                    pass

            # XÁC MINH THỰC TẾ: đợi tối đa 25s đến khi số lượng ảnh trong #messageView tăng lên
            deadline = time.time() + 25
            verified = False
            while time.time() < deadline:
                cur_msgs, cur_blobs = _count_chat_photos(page)
                if cur_msgs > before_msgs or cur_blobs > before_blobs:
                    verified = True
                    break
                page.wait_for_timeout(1000)

            if verified:
                page.wait_for_timeout(2000)
                print(f"ZALO_ANH: Da gui va xac minh anh minh hoa thanh cong vao Cloud cua toi / My Documents (lan {attempt}).")
                return True
            else:
                print(f"CANH_BAO_ZALO_ANH (lan {attempt}): Khong thay so anh tang trong #messageView ({before_msgs}->{cur_msgs}, {before_blobs}->{cur_blobs}).")
        except Exception as e:
            print(f"LOI_ZALO_ANH (lan {attempt}): {e}")
        page.wait_for_timeout(2500)
    return False


def _send_text_on_page(page, text_file: str) -> bool:
    if not os.path.exists(text_file):
        print("LOI_ZALO_TEXT: Khong ton tai file noi dung:", text_file)
        return False
    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()
    fp = _extract_fingerprint(post_content)

    for attempt in range(1, 3):
        try:
            box = page.locator("#richInput, div[id='richInput'], div[contenteditable='true']").last
            box.wait_for(state="visible", timeout=15000)
            box.click()
            page.wait_for_timeout(400)
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            page.wait_for_timeout(200)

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
            page.wait_for_timeout(2500)

            # Nếu ô nhập vẫn còn chữ (Enter bị nuốt bởi preview link hoặc mất focus) -> bấm nút Gửi hoặc Enter lại
            if len((box.inner_text() or "").strip()) > 10:
                send_btn = page.locator(
                    "div[data-translate-title='STR_SEND'], div[title='Gửi'], div[title='Send'], [data-id='btn_Chat_Send']"
                ).last
                if send_btn.count() > 0 and send_btn.is_visible():
                    send_btn.click()
                else:
                    box.click()
                    page.keyboard.press("Enter")
                page.wait_for_timeout(3000)

            # XÁC MINH THỰC TẾ trong khung chat #messageView
            deadline = time.time() + 15
            verified = False
            while time.time() < deadline:
                chat_norm = normalize_for_match(_get_chat_text(page))
                if not fp or fp in chat_norm:
                    verified = True
                    break
                page.wait_for_timeout(1000)

            if verified:
                print(f"ZALO_TEXT: Da gui va xac minh noi dung bai viet thanh cong vao Cloud cua toi / My Documents (lan {attempt}).")
                return True
            else:
                print(f"CANH_BAO_ZALO_TEXT (lan {attempt}): Khong thay dau van tay '{fp}' trong #messageView sau khi gui.")
        except Exception as e:
            print(f"LOI_ZALO_TEXT (lan {attempt}): {e}")
        page.wait_for_timeout(2500)
    return False


def verify_session_only():
    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ZALO_URL, timeout=60000)
        page.wait_for_timeout(5500)
        ok = is_logged_in(page)
        cloud_ok = _open_cloud_chat(page) if ok else False
        photo_ok = False
        input_ok = False
        if cloud_ok:
            photo_ok = page.locator("div[data-translate-title='STR_SEND_PHOTO'], div[title='Gửi hình ảnh']").first.is_visible()
            input_ok = page.locator("#richInput").first.is_visible()
        ctx.close()
    if ok and cloud_ok and photo_ok and input_ok:
        print("ZALO_SESSION_OK: Phien Zalo Web hop le, mo duoc My Documents/Cloud cua toi, nut gui anh & o nhap chu san sang 100%.")
        sys.exit(0)
    elif not ok:
        print("CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web chua dang nhap (can quet ma QR 1 lan).")
        sys.exit(2)
    else:
        print(f"LOI_ZALO: cloud_ok={cloud_ok}, photo_ok={photo_ok}, input_ok={input_ok}")
        sys.exit(1)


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


def send_to_zalo_cloud(text_file: str | None = None, image_path: str | None = None, force: bool = False):
    os.makedirs(DEBUG_DIR, exist_ok=True)
    fp = ""
    if text_file and os.path.exists(text_file):
        with open(text_file, "r", encoding="utf-8") as f:
            fp = _extract_fingerprint(f.read().strip())

    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ZALO_URL, timeout=60000)
        page.wait_for_timeout(5500)
        if not is_logged_in(page):
            print("CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web chua dang nhap (can quet ma QR 1 lan).")
            ctx.close()
            sys.exit(2)

        if not _open_cloud_chat(page):
            ts = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
            try:
                page.screenshot(path=os.path.join(DEBUG_DIR, f"zalo_fail_{ts}.png"))
            except Exception:
                pass
            print("LOI_ZALO: Khong mo duoc muc 'Cloud cua toi' / 'My Documents'.")
            ctx.close()
            sys.exit(1)

        # Chống gửi trùng chính xác trong khung tin nhắn #messageView
        if not force and fp:
            existing_norm = normalize_for_match(_get_chat_text(page))
            if fp in existing_norm:
                print(f"ZALO_DA_CO_SAN (KHONG GUI TRUNG): '{fp}' da ton tai trong #messageView (My Documents / Cloud cua toi).")
                ctx.close()
                print("THANH_CONG_ZALO_CLOUD")
                return

        # Thứ tự an toàn: GỬI ẢNH TRƯỚC -> GỬI CHỮ SAU (nếu ảnh lỗi sẽ không gửi chữ để lần sau chạy bù sạch sẽ)
        ok_img = _send_image_on_page(page, image_path) if image_path else True
        ok_txt = False
        if ok_img:
            ok_txt = _send_text_on_page(page, text_file) if text_file else True
        else:
            print("DUNG_GUI_CHU_ZALO: Vi buoc gui anh chua thanh cong, giu nguyen de lan chay bu gui tron goi anh + chu.")

        if not (ok_img and ok_txt):
            ts = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
            try:
                page.screenshot(path=os.path.join(DEBUG_DIR, f"zalo_fail_{ts}.png"))
            except Exception:
                pass
        ctx.close()

    if ok_img and ok_txt:
        print("THANH_CONG_ZALO_CLOUD")
    else:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="Mo Zalo Web de quet QR 1 lan va luu phien")
    ap.add_argument("--verify-session", action="store_true", help="Kiem tra phien Zalo Web va DOM nut gui (khong gui tin nhan)")
    ap.add_argument("--qr-out", type=str, help="Duong dan luu anh chup ma QR")
    ap.add_argument("--text-file", type=str, help="File noi dung bai viet")
    ap.add_argument("--image", type=str, help="File anh minh hoa (.jpg)")
    ap.add_argument("--force", action="store_true", help="Gui lai ke ca khi da co trong Cloud cua toi")
    args = ap.parse_args()

    if args.login:
        login_zalo_once(args.text_file, args.image, args.qr_out)
    elif args.verify_session:
        verify_session_only()
    elif args.text_file or args.image:
        send_to_zalo_cloud(args.text_file, args.image, force=args.force)
    else:
        sys.exit(1)
