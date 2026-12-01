# V5_VERIFIED
r"""
Kịch bản tự động đăng bài + ảnh lên 3 kênh Facebook cố định của Nha khoa BS Trịnh Công Vương
qua Chrome cục bộ (D:\bsvuong-web\chrome_fb_profile), có xác minh thực tế sau khi đăng.

Nâng cấp V5_VERIFIED:
- Tự động dọn khóa Chrome và retry khởi chạy tối đa 3 lần (chống lỗi TargetClosedError khi mở lần đầu).
- Chống đăng trùng thông minh: kiểm tra tiêu đề bài trên dòng thời gian của từng kênh trước khi đăng.
- Hỗ trợ chọn kênh cụ thể (`--channels 1,2,3`) để chạy bù chính xác kênh thiếu.
- Dán nội dung kèm xác minh độ dài và tự fallback `insert_text` nếu clipboard bị mất focus.
- Tự động xử lý pop-up cản đường trên Facebook Page sau khi bấm Đăng (ví dụ: hộp thoại
  "Trò chuyện trực tiếp với mọi người / Hãy thêm nút Gọi ngay" -> tự động bấm "Lúc khác" / "Not now").
- Chờ hộp thoại soạn bài đóng hoàn toàn, sau đó TẢI LẠI TRANG và XÁC MINH THỰC TẾ bài viết
  đã xuất hiện trên dòng thời gian của kênh trước khi kết luận THANH_CONG.
- Xuất kết quả chi tiết dạng JSON (`--result-json`) để xuat_ban_dinh_ky.py ghi nhận chính xác 100%.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.stdout.reconfigure(encoding="utf-8")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
    from playwright.sync_api import sync_playwright

CHANNELS = [
    ("1", "facebook_61584067525360", "Kenh 1 - Trinh Cong Vuong", "https://www.facebook.com/profile.php?id=61584067525360", "Trịnh Công Vương"),
    ("2", "facebook_61594599253941", "Kenh 2 - Chia se kien thuc Cuoc song", "https://www.facebook.com/profile.php?id=61594599253941", "Chia sẻ kiến thức Cuộc sống"),
    ("3", "facebook_61573412887310", "Kenh 3 - Nha si Vuong", "https://www.facebook.com/profile.php?id=61573412887310", "Nha sĩ Vương - Chia sẻ sức khỏe răng miệng"),
]

PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"
DEBUG_DIR = r"D:\bsvuong-web\ban_nhap\noi_nha\logs"
TZ_VN = timezone(timedelta(hours=7))


def cleanup_profile_locks():
    """Chỉ dọn các tệp khóa cũ và tiến trình Chrome đang bị treo giữ đúng PROFILE_DIR."""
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


def launch_browser_with_retry(p, permissions=None):
    last_err = None
    for attempt in range(1, 4):
        cleanup_profile_locks()
        try:
            kwargs = {
                "user_data_dir": PROFILE_DIR,
                "channel": "chrome",
                "headless": False,
                "args": ["--start-maximized", "--disable-notifications", "--profile-directory=Default"],
            }
            if permissions:
                kwargs["permissions"] = permissions
            ctx = p.chromium.launch_persistent_context(**kwargs)
            return ctx
        except Exception as e:
            last_err = e
            print(f"  CANH_BAO: Khoi chay Chrome lan {attempt}/3 that bai ({e}). Dang thu lai...")
            time.sleep(2.5)
    raise last_err


def extract_fingerprint(post_content: str) -> str:
    """Trích cụm chữ đặc trưng từ dòng tiêu đề đầu tiên (bỏ emoji) để xác minh bài trên dòng thời gian."""
    first_line = ""
    for ln in post_content.splitlines():
        s = ln.strip()
        if s:
            first_line = s
            break
    # Bỏ ký tự biểu tượng/emoji ở đầu dòng, giữ chữ cái tiếng Việt + số + khoảng trắng
    cleaned = re.sub(r"^[^\wÀ-ỹ]+", "", first_line).strip()
    # Lấy khoảng 36 ký tự đầu để tránh bị rút gọn bởi "... Xem thêm"
    words = cleaned.split()
    fp = ""
    for w in words:
        cand = (fp + " " + w).strip()
        if len(cand) > 38 and len(fp) >= 18:
            break
        fp = cand
    return fp.upper()


def check_post_exists_on_timeline(page, url: str, fingerprint: str, reload_page: bool = True) -> bool:
    if not fingerprint:
        return False
    if reload_page:
        page.goto(url, timeout=60000)
        page.wait_for_timeout(4500)
    page.mouse.wheel(0, 750)
    page.wait_for_timeout(2500)
    body = (page.inner_text("body") or "").upper()
    if fingerprint in body:
        return True
    # Cuộn thêm 1 nhịp đề phòng có bài ghim phía trên
    page.mouse.wheel(0, 900)
    page.wait_for_timeout(2000)
    body = (page.inner_text("body") or "").upper()
    return fingerprint in body


def login_mode():
    print("Dang mo Chrome de dang nhap Facebook 1 lan duy nhat...")
    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com", timeout=60000)
        page.bring_to_front()
        try:
            for _ in range(1800):
                page.wait_for_timeout(2000)
                cookies = ctx.cookies("https://www.facebook.com")
                if any(c.get("name") == "c_user" for c in cookies):
                    print("Phat hien da dang nhap thanh cong (c_user)! Dang doi 5 giay de luu phien...")
                    page.wait_for_timeout(5000)
                    break
        except Exception:
            pass
        ctx.close()
    print("Da luu phien dang nhap thanh cong!")


def ensure_switched_profile(page, target_name: str, url: str):
    page.goto(url, timeout=60000)
    page.wait_for_timeout(4000)

    comp_sel = "div[role='button']:has-text('Bạn đang nghĩ gì'), div[role='button']:has-text('Tạo bài viết'), div[role='button']:has-text(\"What's on your mind\")"
    comp = page.locator(comp_sel).first
    if comp.count() > 0 and comp.is_visible():
        return comp

    # 2. Nút "Chuyển" / "Chuyển ngay" trực tiếp trên banner của Page
    sw = page.locator(
        "div[role='button'][aria-label='Chuyển'], "
        "div[role='button'][aria-label='Chuyển ngay'], "
        "div[role='button'][aria-label='Switch'], "
        "div[role='button'][aria-label='Switch now'], "
        "div[role='button']:has-text('Chuyển ngay')"
    ).first
    if sw.count() > 0 and sw.is_visible():
        print(f"  Bam nut Chuyen truc tiep tren trang cho {target_name}...")
        sw.click()
        page.wait_for_timeout(4500)
        sw_confirm = page.locator(
            "div[role='dialog'] div[role='button'][aria-label='Chuyển'], "
            "div[role='dialog'] div[role='button'][aria-label='Switch']"
        ).last
        if sw_confirm.count() > 0 and sw_confirm.is_visible():
            sw_confirm.click()
            page.wait_for_timeout(6000)
        page.goto(url, timeout=60000)
        page.wait_for_timeout(4000)
        if comp.count() > 0 and comp.is_visible():
            return comp

    # 3. Chuyển hồ sơ qua menu tài khoản góc trên bên phải
    print(f"  Chuyen ho so qua menu tai khoan goc phai sang: {target_name}...")
    acc_btn = page.locator(
        "div[role='button'][aria-label*='Tài khoản'], "
        "div[role='button'][aria-label*='trang cá nhân của bạn'], "
        "div[role='button'][aria-label*='Account']"
    ).first
    if acc_btn.count() > 0 and acc_btn.is_visible():
        acc_btn.click()
        page.wait_for_timeout(3000)
        direct_sw = page.locator(f"div[role='button'][aria-label='Chuyển sang {target_name}']").first
        if direct_sw.count() > 0 and direct_sw.is_visible():
            direct_sw.click()
            page.wait_for_timeout(6000)
        else:
            see_all = page.locator(
                "div[role='button']:has-text('Xem tất cả trang cá nhân'), "
                "div[role='button']:has-text('See all profiles')"
            ).first
            if see_all.count() > 0 and see_all.is_visible():
                see_all.click()
                page.wait_for_timeout(2500)
            prof_item = page.locator(f"div[role='dialog'] div[role='button'][aria-label*='{target_name}']").first
            if prof_item.count() > 0 and prof_item.is_visible():
                prof_item.click()
                page.wait_for_timeout(6000)

    page.goto(url, timeout=60000)
    page.wait_for_timeout(4000)
    return comp


def fill_post_text(page, tb, post_content: str):
    tb.click()
    page.wait_for_timeout(500)
    try:
        page.evaluate("text => navigator.clipboard.writeText(text)", post_content)
        page.keyboard.press("Control+V")
        page.wait_for_timeout(1800)
    except Exception:
        pass

    current_len = len((tb.inner_text() or "").strip())
    if current_len < max(40, int(len(post_content) * 0.5)):
        print(f"  Clipboard dan thieu ({current_len}/{len(post_content)} ky tu) -> dung fallback insert_text...")
        tb.click()
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.wait_for_timeout(300)
        lines = post_content.splitlines()
        for idx, ln in enumerate(lines):
            if ln:
                page.keyboard.insert_text(ln)
            if idx < len(lines) - 1:
                page.keyboard.press("Shift+Enter")
        page.wait_for_timeout(1500)


def dismiss_post_popups_and_wait(page) -> bool:
    """
    Xử lý các hộp thoại phụ của Facebook Page bật ra sau khi bấm 'Đăng'
    (như: 'Trò chuyện trực tiếp với mọi người / Hãy thêm nút Gọi ngay' -> bấm 'Lúc khác',
    'Thêm nút gửi tin nhắn', 'WhatsApp', 'Quảng cáo bài viết'...)
    và chờ cho tới khi toàn bộ hộp thoại soạn bài đóng hoàn toàn.
    """
    dismiss_labels = [
        "Lúc khác",
        "Không phải lúc này",
        "Để sau",
        "Bỏ qua",
        "Not now",
        "Not Now",
        "Skip",
    ]
    dismiss_sel = ", ".join(
        [f"div[role='dialog'] div[role='button'][aria-label='{lbl}']" for lbl in dismiss_labels]
        + [f"div[role='dialog'] div[role='button']:has-text('{lbl}')" for lbl in dismiss_labels]
    )

    deadline = time.time() + 35
    clicked_dismiss = 0
    reclicked_post = 0
    while time.time() < deadline:
        # 1. Nếu xuất hiện pop-up phụ ("Lúc khác" / "Not now" / "Bỏ qua") -> bấm ngay!
        d_btn = page.locator(dismiss_sel).last
        if d_btn.count() > 0 and d_btn.is_visible():
            btn_txt = (d_btn.inner_text() or d_btn.get_attribute("aria-label") or "Luc khac").strip()
            print(f"  Phat hien hop thoai phu Facebook Page -> bam '{btn_txt}'...")
            try:
                d_btn.click()
                clicked_dismiss += 1
                page.wait_for_timeout(3000)
                continue
            except Exception:
                pass

        # 2. Kiểm tra xem hộp thoại tạo bài / nút Đăng còn mở không
        post_btn = page.locator(
            "div[role='dialog'] div[role='button'][aria-label='Đăng'], "
            "div[role='dialog'] div[role='button'][aria-label='Post']"
        ).last
        composer_tb = page.locator("div[role='dialog'] div[role='textbox']").first

        post_visible = post_btn.count() > 0 and post_btn.is_visible()
        tb_visible = composer_tb.count() > 0 and composer_tb.is_visible()

        if not post_visible and not tb_visible:
            print("  Hop thoai dang bai da dong hoan toan.")
            return True

        # Nếu vừa tắt pop-up mà nút Đăng vẫn còn sáng và bấm được -> bấm lại 1 lần nữa
        if clicked_dismiss > 0 and post_visible and reclicked_post < 1:
            disabled = post_btn.get_attribute("aria-disabled")
            if disabled != "true":
                print("  Bam lai nut Dang sau khi dong hop thoai phu...")
                try:
                    post_btn.click()
                    reclicked_post += 1
                    page.wait_for_timeout(3000)
                    continue
                except Exception:
                    pass

        page.wait_for_timeout(1200)

    print("  CANH_BAO: Qua 35 giay nhung hop thoai dang bai van chua dong het.")
    return False


def post_to_channels(text_file: str, image_path: str, selected_ids: list[str] | None = None, result_json: str | None = None):
    if not os.path.exists(text_file) or not os.path.exists(image_path):
        print("LOI: Thieu file noi dung hoac file anh.")
        sys.exit(1)

    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()

    fingerprint = extract_fingerprint(post_content)
    print(f"Dau van tay xac minh bai viet: '{fingerprint}'")

    target_channels = [
        ch for ch in CHANNELS
        if not selected_ids or ch[0] in selected_ids or ch[1] in selected_ids
    ]
    if not target_channels:
        print("LOI: Khong co kenh nao khop voi --channels.")
        sys.exit(1)

    os.makedirs(DEBUG_DIR, exist_ok=True)
    success_count = 0
    results = []
    channel_status = {}

    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com", timeout=60000)
        page.wait_for_timeout(4000)

        if "login" in page.url or page.locator("input[name='email']").count() > 0:
            print("CANH_BAO_DANG_NHAP: Facebook yeu cau dang nhap/2FA/CAPTCHA.")
            ctx.close()
            sys.exit(2)

        for idx_str, ch_key, name, url, target_name in target_channels:
            posted = False
            status_val = "failed"
            for attempt in range(1, 3):
                try:
                    print(f"--- Dang xu ly {name} (Lan {attempt}) ---")
                    comp = ensure_switched_profile(page, target_name, url)

                    # Kiểm tra chống đăng trùng trước khi mở hộp thoại tạo bài
                    if check_post_exists_on_timeline(page, url, fingerprint, reload_page=False):
                        print(f"DA_CO_SAN (KHONG DANG TRUNG): {name}")
                        results.append(f"{name}: Da co san tren trang (xac minh)")
                        status_val = "already_exists"
                        success_count += 1
                        posted = True
                        break

                    # Cuộn về đầu trang để bấm khung soạn bài
                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(1200)
                    comp.wait_for(state="visible", timeout=15000)
                    comp.click()
                    page.wait_for_timeout(3000)

                    dialog = page.locator("div[role='dialog']").filter(has=page.locator("div[role='textbox']")).first
                    tb = dialog.locator("div[role='textbox']").first
                    tb.wait_for(state="visible", timeout=15000)
                    fill_post_text(page, tb, post_content)

                    if dialog.locator("input[type='file']").count() == 0:
                        p_btn = dialog.locator("div[aria-label*='Ảnh'], div[aria-label*='Photo']").first
                        if p_btn.count() > 0:
                            p_btn.click()
                            page.wait_for_timeout(1500)
                    dialog.locator("input[type='file']").first.set_input_files(image_path)
                    page.wait_for_timeout(5000)

                    # Xử lý bước "Tiếp" / "Next" (đặc biệt trên Facebook Page)
                    for _ in range(3):
                        post_btn_exact = page.locator(
                            "div[role='dialog'] div[role='button'][aria-label='Đăng'], "
                            "div[role='dialog'] div[role='button'][aria-label='Post']"
                        ).last
                        if post_btn_exact.count() > 0 and post_btn_exact.is_visible():
                            break
                        next_btn = page.locator(
                            "div[role='dialog'] div[role='button'][aria-label='Tiếp'], "
                            "div[role='dialog'] div[role='button'][aria-label='Next']"
                        ).last
                        if next_btn.count() > 0 and next_btn.is_visible():
                            print("  Bam nut Tiep...")
                            next_btn.click()
                            page.wait_for_timeout(3000)

                    # Bấm chính xác nút aria-label='Đăng' / 'Post' (tránh bấm nhầm dòng 'Lựa chọn lịch đăng · Đăng ngay')
                    post_btn = page.locator(
                        "div[role='dialog'] div[role='button'][aria-label='Đăng'], "
                        "div[role='dialog'] div[role='button'][aria-label='Post']"
                    ).last
                    post_btn.wait_for(state="visible", timeout=15000)
                    # Đợi nút Đăng hết trạng thái disabled (nếu ảnh đang upload nốt)
                    for _ in range(10):
                        if post_btn.get_attribute("aria-disabled") != "true":
                            break
                        page.wait_for_timeout(1000)

                    print("  Bam nut Dang...")
                    post_btn.click()
                    page.wait_for_timeout(3000)

                    # Xử lý pop-up 'Thêm nút Gọi ngay -> Lúc khác' và chờ dialog đóng hẳn
                    closed = dismiss_post_popups_and_wait(page)
                    page.wait_for_timeout(4000)

                    # XÁC MINH THỰC TẾ: tải lại trang và kiểm tra bài đã xuất hiện thật trên dòng thời gian
                    verified = False
                    for v_try in range(1, 3):
                        if check_post_exists_on_timeline(page, url, fingerprint, reload_page=True):
                            verified = True
                            break
                        print(f"  Chua thay bai sau lan kiem chung {v_try}/2 -> doi 5 giay thu lai...")
                        page.wait_for_timeout(5000)

                    if verified:
                        print(f"THANH_CONG (DA XAC MINH TREN TRANG): {name}")
                        results.append(f"{name}: Thanh cong (da xac minh)")
                        status_val = "ok"
                        success_count += 1
                        posted = True
                        break
                    else:
                        ts = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
                        shot = os.path.join(DEBUG_DIR, f"fb_fail_k{idx_str}_{ts}.png")
                        try:
                            page.screenshot(path=shot)
                        except Exception:
                            pass
                        raise RuntimeError(
                            f"Khong xac minh thay bai viet tren dong thoi gian sau khi bam Dang (dialog_closed={closed}, shot={shot})"
                        )
                except Exception as e:
                    print(f"LOI_TAM_THOI tai {name} (Lan {attempt}): {e}")
                    page.wait_for_timeout(3000)

            if not posted:
                results.append(f"{name}: That bai sau 2 lan thu")
            channel_status[ch_key] = status_val

        ctx.close()

    total = len(target_channels)
    print("\n=== TONG KET DANG FACEBOOK (DA XAC MINH THUC TE) ===")
    for r in results:
        print(r)
    print(f"SO_KENH_THANH_CONG: {success_count}/{total}")

    if result_json:
        payload = {
            "timestamp": datetime.now(TZ_VN).isoformat(timespec="seconds"),
            "fingerprint": fingerprint,
            "success_count": success_count,
            "total": total,
            "channels": channel_status,
        }
        with open(result_json, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    if success_count < total:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--text-file", type=str)
    ap.add_argument("--image", type=str)
    ap.add_argument("--channels", type=str, help="Danh sach kenh can dang, vd: 1,2,3 hoac 2,3")
    ap.add_argument("--result-json", type=str, help="Duong dan file JSON ghi ket qua xac minh tung kenh")
    args = ap.parse_args()

    if args.login:
        login_mode()
    elif args.text_file and args.image:
        sel = [x.strip() for x in args.channels.split(",") if x.strip()] if args.channels else None
        post_to_channels(args.text_file, args.image, selected_ids=sel, result_json=args.result_json)
    else:
        sys.exit(1)
