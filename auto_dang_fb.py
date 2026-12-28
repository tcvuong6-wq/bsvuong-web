# V7_SESSION_SAFE
r"""
Kịch bản tự động đăng bài + ảnh lên 3 kênh Facebook cố định của Nha khoa BS Trịnh Công Vương
qua Chrome cục bộ (D:\bsvuong-web\chrome_fb_profile), đạt chuẩn chống lỗi tuyệt đối (V6_BULLETPROOF).

Tính năng bảo vệ nhiều lớp:
1. Dọn khóa Chrome & retry khởi chạy tối đa 3 lần (chống TargetClosedError).
2. Ưu tiên kiểm tra nút 'Chuyển'/'Chuyển ngay' TRƯỚC khi kiểm tra khung soạn bài, đồng thời
   XÁC MINH TÊN TÁC GIẢ (target_name) hiển thị bên trong hộp thoại Tạo bài viết để tuyệt đối không đăng nhầm kênh.
3. Chống đăng trùng bằng dấu vân tay chuẩn hóa (bỏ dấu câu/ngoặc kép/khoảng trắng thừa).
4. Đợi ảnh minh họa tải lên hoàn tất thực sự (tối đa 25s) và fallback insert_text nếu clipboard mất focus.
5. Tự động bấm 'Lúc khác' / 'Not now' / 'Bỏ qua' với mọi pop-up chặn của Facebook Page (vd: 'Thêm nút Gọi ngay').
6. Tải lại trang và XÁC MINH THỰC TẾ bài viết đã xuất hiện trên dòng thời gian; lưu ảnh bằng chứng
   vào ban_nhap/noi_nha/logs/ (tự dọn ảnh cũ >14 ngày).
7. Hỗ trợ `--verify-session` để kiểm tra phiên đăng nhập Facebook mà không đăng bài.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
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
REPLY_LOCK = r"D:\bsvuong-web\ban_nhap\noi_nha\comment_reply.lock"
LOG_FILE = r"D:\bsvuong-web\ban_nhap\noi_nha\nhat_ky_van_hanh.log"
SESSION_ALERT_FILE = r"D:\bsvuong-web\ban_nhap\noi_nha\canh_bao_phien_fb.txt"
TZ_VN = timezone(timedelta(hours=7))


def _write_log(msg: str):
    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        ts = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] [AUTO_FB] {msg}\n")
    except Exception:
        pass


def _is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{ 'ALIVE' }}"],
            capture_output=True,
            text=True,
            check=False,
        )
        return "ALIVE" in (res.stdout or "")
    except Exception:
        return False


def wait_for_reply_lock(max_wait_sec: int = 90) -> None:
    """Chờ tác vụ quét bình luận (auto_tra_loi_fb.py) nhả khóa để không xung đột hồ sơ chrome_fb_profile."""
    deadline = time.time() + max_wait_sec
    while os.path.exists(REPLY_LOCK):
        still_locked = False
        try:
            with open(REPLY_LOCK, "r", encoding="utf-8-sig") as f:
                info = json.load(f)
            old_pid = int(info.get("pid", 0))
            if old_pid and old_pid != os.getpid() and _is_pid_alive(old_pid):
                still_locked = True
        except Exception:
            try:
                if (time.time() - os.path.getmtime(REPLY_LOCK)) < 900:
                    still_locked = True
            except Exception:
                still_locked = False
        if not still_locked:
            break
        if time.time() >= deadline:
            print("  CANH_BAO: comment_reply.lock van dang hoat dong qua 90s -> tiep tuc than trong.")
            _write_log("CANH_BAO: comment_reply.lock van dang hoat dong qua 90s.")
            break
        time.sleep(3)


def cleanup_old_debug_images(days: int = 14):
    if not os.path.isdir(DEBUG_DIR):
        return
    cutoff = time.time() - days * 86400
    for fpath in glob.glob(os.path.join(DEBUG_DIR, "*.png")):
        try:
            if os.path.getmtime(fpath) < cutoff:
                os.remove(fpath)
        except Exception:
            pass


def cleanup_profile_locks():
    """Đóng êm ái tiến trình Chrome đang giữ PROFILE_DIR (flush cookie an toàn) rồi mới dọn khóa tồn dư."""
    try:
        ps_cmd = (
            "$procs = @(Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*chrome_fb_profile*' -and $_.CommandLine -notlike '*--type=*' }); "
            "if ($procs.Count -gt 0) { "
            "  foreach ($pr in $procs) { "
            "    $gp = Get-Process -Id $pr.ProcessId -ErrorAction SilentlyContinue; "
            "    if ($gp -and $gp.MainWindowHandle -ne 0) { $gp.CloseMainWindow() | Out-Null }; "
            "    & taskkill.exe /PID $pr.ProcessId *> $null "
            "  }; "
            "  for ($i = 0; $i -lt 20; $i++) { "
            "    Start-Sleep -Milliseconds 500; "
            "    $alive = @(Get-CimInstance Win32_Process | "
            "      Where-Object { $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*chrome_fb_profile*' }); "
            "    if ($alive.Count -eq 0) { break } "
            "  }; "
            "  $stuck = @(Get-CimInstance Win32_Process | "
            "    Where-Object { $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*chrome_fb_profile*' }); "
            "  if ($stuck.Count -gt 0) { "
            "    foreach ($sp in $stuck) { Stop-Process -Id $sp.ProcessId -Force -ErrorAction SilentlyContinue } "
            "  } "
            "}"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
    except Exception:
        pass
    for fname in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        p = os.path.join(PROFILE_DIR, fname)
        if os.path.exists(p):
            try:
                os.remove(p)
            except Exception:
                pass


_CACHED_CHROME_UA: str | None = None


def get_chrome_user_agent() -> str:
    """Trả về User-Agent Chrome thật khớp phiên bản cài đặt trên máy để đồng bộ giữa chế độ hiển thị và headless."""
    global _CACHED_CHROME_UA
    if _CACHED_CHROME_UA:
        return _CACHED_CHROME_UA
    major = "159"
    try:
        res = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                '(Get-Item "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe").VersionInfo.ProductVersion',
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ver = (res.stdout or "").strip()
        if ver and ver.split(".")[0].isdigit():
            major = ver.split(".")[0]
    except Exception:
        pass
    _CACHED_CHROME_UA = (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36"
    )
    return _CACHED_CHROME_UA


def launch_browser_with_retry(p, permissions=None):
    wait_for_reply_lock(90)
    last_err = None
    for attempt in range(1, 4):
        cleanup_profile_locks()
        try:
            kwargs = {
                "user_data_dir": PROFILE_DIR,
                "channel": "chrome",
                "headless": False,
                "user_agent": get_chrome_user_agent(),
                "ignore_default_args": ["--enable-automation"],
                "args": [
                    "--start-maximized",
                    "--disable-notifications",
                    "--profile-directory=Default",
                    "--disable-blink-features=AutomationControlled",
                ],
            }
            if permissions:
                kwargs["permissions"] = permissions
            return p.chromium.launch_persistent_context(**kwargs)
        except Exception as e:
            last_err = e
            print(f"  CANH_BAO: Khoi chay Chrome lan {attempt}/3 that bai ({e}). Dang thu lai...")
            time.sleep(2.5)
    raise last_err


def normalize_for_match(text: str) -> str:
    """Chuẩn hóa chữ hoa, bỏ toàn bộ dấu câu/ngoặc kép/emoji để so sánh dấu vân tay không bao giờ bị lệch."""
    s = (text or "").upper()
    s = re.sub(r"[^0-9A-ZÀ-Ỹ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_fingerprint(post_content: str) -> str:
    """Trích cụm chữ đặc trưng từ dòng tiêu đề đầu tiên, đã chuẩn hóa bỏ dấu câu."""
    first_line = ""
    for ln in post_content.splitlines():
        s = ln.strip()
        if s:
            first_line = s
            break
    norm = normalize_for_match(first_line)
    words = norm.split()
    fp = ""
    for w in words:
        cand = (fp + " " + w).strip()
        if len(cand) > 36 and len(fp) >= 18:
            break
        fp = cand
    return fp


def check_post_exists_on_timeline(page, url: str, fingerprint: str, reload_page: bool = True) -> bool:
    if not fingerprint:
        return False
    if reload_page:
        page.goto(url, timeout=60000)
        page.wait_for_timeout(5000)
    # Kiem tra ngay dau trang + cuon sau qua 4 nac (toi 3800px) bang window.scrollTo
    # de luon vuot qua khoi 'Ban be' / 'Bai viet da ghim' tren Kenh 1 (Che do chuyen nghiep)
    for y_pos in (0, 900, 1800, 2800, 3800):
        try:
            page.evaluate(f"window.scrollTo(0, {y_pos})")
        except Exception:
            page.mouse.wheel(0, 900)
        page.wait_for_timeout(2000 if y_pos > 0 else 1000)
        if fingerprint in normalize_for_match(page.inner_text("body") or ""):
            return True
    return False


def login_mode():
    print("Dang mo Chrome de dang nhap Facebook 1 lan duy nhat...")
    lock_path = r"D:\bsvuong-web\ban_nhap\noi_nha\publish.lock"
    logged_in = False
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    with open(lock_path, "w", encoding="utf-8") as lf:
        json.dump(
            {
                "pid": os.getpid(),
                "mode": "fb_login",
                "started_at": datetime.now(TZ_VN).isoformat(timespec="seconds"),
            },
            lf,
            ensure_ascii=False,
        )
    try:
        with sync_playwright() as p:
            ctx = launch_browser_with_retry(p)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("https://www.facebook.com", timeout=60000)
            page.bring_to_front()
            try:
                for _ in range(1800):
                    page.wait_for_timeout(2000)
                    cookies = ctx.cookies("https://www.facebook.com")
                    cur_url = (page.url or "").lower()
                    blocked = any(
                        kw in cur_url
                        for kw in ("login", "checkpoint", "two_step_verification", "two_factor")
                    )
                    if any(c.get("name") == "c_user" for c in cookies) and not blocked:
                        print("Phat hien da dang nhap thanh cong (c_user)! Dang doi 5 giay de luu phien...")
                        page.wait_for_timeout(5000)
                        logged_in = True
                        break
            except Exception as e:
                print(f"CANH_BAO: Vong lap cho dang nhap ket thuc som: {e}")
            try:
                ctx.close()
            except Exception:
                pass
    finally:
        if os.path.exists(lock_path):
            try:
                os.remove(lock_path)
            except Exception:
                pass
    if logged_in:
        print("Da luu phien dang nhap thanh cong!")
    else:
        print("CHUA_LUU_DUOC_PHIEN: Cua so da dong truoc khi hoan tat dang nhap Facebook.")
        sys.exit(1)


def is_fb_session_valid(ctx, page) -> tuple[bool, list[dict]]:
    cookies = ctx.cookies("https://www.facebook.com")
    has_c_user = any(c.get("name") == "c_user" for c in cookies)
    cur_url = (page.url or "").lower()
    blocked = any(
        kw in cur_url
        for kw in ("login", "checkpoint", "two_step_verification", "two_factor")
    )
    has_email_input = page.locator("input[name='email']").count() > 0
    return (has_c_user and not blocked and not has_email_input), cookies


def _check_cookie_expiry_and_clear_alert(cookies: list[dict]) -> None:
    try:
        if os.path.exists(SESSION_ALERT_FILE):
            os.remove(SESSION_ALERT_FILE)
    except Exception:
        pass
    now_ts = time.time()
    for c in cookies:
        name = c.get("name")
        exp = float(c.get("expires") or -1)
        if name in ("c_user", "xs") and exp > 0:
            days_left = (exp - now_ts) / 86400.0
            if days_left < 14:
                _write_log(f"CANH_BAO_SAP_HET_HAN_FB: Cookie {name} chi con {days_left:.1f} ngay — nen dang nhap lam moi som.")


def verify_session_only():
    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com", timeout=60000)
        page.wait_for_timeout(4000)
        logged, cookies = is_fb_session_valid(ctx, page)
        if logged:
            _check_cookie_expiry_and_clear_alert(cookies)
        page.wait_for_timeout(1500)
        ctx.close()
    if logged:
        print("FB_SESSION_OK: Phien dang nhap Facebook hop le (c_user active).")
        sys.exit(0)
    else:
        print("CANH_BAO_DANG_NHAP: Phien Facebook het han hoac yeu cau dang nhap/2FA.")
        sys.exit(2)


def _switch_via_top_right_menu(page, target_name: str, url: str):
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


def ensure_switched_profile(page, target_name: str, url: str):
    page.goto(url, timeout=60000)
    page.wait_for_timeout(4000)

    # 1. LUÔN ưu tiên kiểm tra xem trang có nút "Chuyển" / "Chuyển ngay" không (dấu hiệu chưa ở đúng tư cách Page)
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

    comp_sel = (
        "div[role='button']:has-text('Bạn đang nghĩ gì'), "
        "div[role='button']:has-text('Tạo bài viết'), "
        "div[role='button']:has-text(\"What's on your mind\")"
    )
    comp = page.locator(comp_sel).first
    if comp.count() > 0 and comp.is_visible():
        return comp

    # 2. Nếu vẫn chưa thấy khung soạn bài chính chủ -> chuyển qua menu tài khoản góc trên bên phải
    _switch_via_top_right_menu(page, target_name, url)
    return page.locator(comp_sel).first


def verify_composer_author(dialog, target_name: str) -> bool:
    """Xác minh tên hồ sơ (target_name) hiển thị đúng trong hộp thoại Tạo bài viết."""
    try:
        dlg_norm = normalize_for_match(dialog.inner_text() or "")
        target_norm = normalize_for_match(target_name)
        if target_norm in dlg_norm:
            return True
        # Kiểm tra 3 từ đầu tiên của target_name (phòng trường hợp tên dài bị cắt dấu ...)
        short_target = " ".join(target_norm.split()[:3])
        return len(short_target) >= 6 and (short_target in dlg_norm)
    except Exception:
        return False


def wait_image_uploaded(dialog, timeout_sec: int = 25) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            has_remove = dialog.locator(
                "div[aria-label*='Gỡ file đính kèm'], div[aria-label*='Remove'], div[aria-label*='đã thêm']"
            ).count() > 0
            has_preview_img = dialog.locator("img[src^='blob:'], img[src*='scontent']").count() > 0
            if has_remove or has_preview_img:
                time.sleep(1.5)
                return True
        except Exception:
            pass
        time.sleep(1.0)
    return False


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
    Xử lý triệt để mọi hộp thoại phụ Facebook Page bật ra sau khi bấm 'Đăng'
    (như 'Trò chuyện trực tiếp với mọi người / Hãy thêm nút Gọi ngay' -> bấm 'Lúc khác',
    'Thêm nút gửi tin nhắn', 'WhatsApp', 'Quảng cáo bài viết'...)
    và chờ cho đến khi toàn bộ hộp thoại soạn bài đóng hoàn toàn.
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

    deadline = time.time() + 40
    clicked_dismiss = 0
    reclicked_post = 0
    while time.time() < deadline:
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

        if clicked_dismiss > 0 and post_visible and reclicked_post < 1:
            if post_btn.get_attribute("aria-disabled") != "true":
                print("  Bam lai nut Dang sau khi dong hop thoai phu...")
                try:
                    post_btn.click()
                    reclicked_post += 1
                    page.wait_for_timeout(3000)
                    continue
                except Exception:
                    pass

        page.wait_for_timeout(1200)

    print("  CANH_BAO: Qua 40 giay nhung hop thoai dang bai van chua dong het.")
    return False


def post_to_channels(text_file: str, image_path: str, selected_ids: list[str] | None = None, result_json: str | None = None):
    if not os.path.exists(text_file) or not os.path.exists(image_path):
        print("LOI: Thieu file noi dung hoac file anh.")
        sys.exit(1)

    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()

    fingerprint = extract_fingerprint(post_content)
    print(f"Dau van tay chuan hoa xac minh bai viet: '{fingerprint}'")

    target_channels = [
        ch for ch in CHANNELS
        if not selected_ids or ch[0] in selected_ids or ch[1] in selected_ids
    ]
    if not target_channels:
        print("LOI: Khong co kenh nao khop voi --channels.")
        sys.exit(1)

    os.makedirs(DEBUG_DIR, exist_ok=True)
    cleanup_old_debug_images(14)
    success_count = 0
    results = []
    channel_status = {}

    with sync_playwright() as p:
        ctx = launch_browser_with_retry(p, permissions=["clipboard-read", "clipboard-write"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com", timeout=60000)
        page.wait_for_timeout(4000)

        logged, cookies = is_fb_session_valid(ctx, page)
        if not logged:
            print("CANH_BAO_DANG_NHAP: Phien Facebook het han hoac yeu cau dang nhap/2FA/CAPTCHA.")
            _write_log("CANH_BAO_DANG_NHAP: Phien Facebook het han, dung ngay de tranh chay mu 3 kenh.")
            try:
                os.makedirs(os.path.dirname(SESSION_ALERT_FILE), exist_ok=True)
                with open(SESSION_ALERT_FILE, "w", encoding="utf-8") as af:
                    af.write(
                        f"Phat hien luc: {datetime.now(TZ_VN).isoformat(timespec='seconds')}\n"
                        "Trang thai: Phien dang nhap Facebook trong D:\\bsvuong-web\\chrome_fb_profile da het han.\n"
                        "Khac phuc: Chay lenh `python -u D:\\bsvuong-web\\auto_dang_fb.py --login` va dang nhap 1 lan.\n"
                    )
            except Exception:
                pass
            if result_json:
                payload = {
                    "timestamp": datetime.now(TZ_VN).isoformat(timespec="seconds"),
                    "fingerprint": fingerprint,
                    "success_count": 0,
                    "total": len(target_channels),
                    "channels": {ch[1]: "session_expired" for ch in target_channels},
                }
                with open(result_json, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
            page.wait_for_timeout(1000)
            ctx.close()
            sys.exit(2)
        _check_cookie_expiry_and_clear_alert(cookies)

        for idx_str, ch_key, name, url, target_name in target_channels:
            posted = False
            status_val = "failed"
            for attempt in range(1, 3):
                try:
                    print(f"--- Dang xu ly {name} (Lan {attempt}) ---")
                    comp = ensure_switched_profile(page, target_name, url)

                    if check_post_exists_on_timeline(page, url, fingerprint, reload_page=False):
                        print(f"DA_CO_SAN (KHONG DANG TRUNG): {name}")
                        results.append(f"{name}: Da co san tren trang (xac minh)")
                        status_val = "already_exists"
                        success_count += 1
                        posted = True
                        break

                    page.evaluate("window.scrollTo(0, 0)")
                    page.wait_for_timeout(1200)
                    comp.wait_for(state="visible", timeout=15000)
                    comp.click()
                    page.wait_for_timeout(3000)

                    dialog = page.locator("div[role='dialog']").filter(has=page.locator("div[role='textbox']")).first
                    tb = dialog.locator("div[role='textbox']").first
                    tb.wait_for(state="visible", timeout=15000)

                    # XÁC MINH ĐÚNG TÁC GIẢ BÊN TRONG HỘP THOẠI TẠO BÀI VIẾT
                    if not verify_composer_author(dialog, target_name):
                        print(f"  CANH_BAO: Hop thoai khong hien dung ten tac gia '{target_name}' -> dong va chuyen lai ho so!")
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(1500)
                        _switch_via_top_right_menu(page, target_name, url)
                        raise RuntimeError(f"Sai ho so dang dang (khong khop '{target_name}'), thu lai")

                    fill_post_text(page, tb, post_content)

                    if dialog.locator("input[type='file']").count() == 0:
                        p_btn = dialog.locator("div[aria-label*='Ảnh'], div[aria-label*='Photo']").first
                        if p_btn.count() > 0:
                            p_btn.click()
                            page.wait_for_timeout(1500)
                    dialog.locator("input[type='file']").first.set_input_files(image_path)
                    img_ready = wait_image_uploaded(dialog, timeout_sec=25)
                    print(f"  Trang thai tai anh minh hoa: {'OK' if img_ready else 'TIMEOUT_CANH_BAO'}")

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
                            for _ in range(10):
                                if next_btn.get_attribute("aria-disabled") != "true":
                                    break
                                page.wait_for_timeout(1000)
                            print("  Bam nut Tiep...")
                            next_btn.click()
                            page.wait_for_timeout(3000)

                    post_btn = page.locator(
                        "div[role='dialog'] div[role='button'][aria-label='Đăng'], "
                        "div[role='dialog'] div[role='button'][aria-label='Post']"
                    ).last
                    post_btn.wait_for(state="visible", timeout=15000)
                    for _ in range(15):
                        if post_btn.get_attribute("aria-disabled") != "true":
                            break
                        page.wait_for_timeout(1000)

                    print("  Bam nut Dang...")
                    post_btn.click()
                    page.wait_for_timeout(3000)

                    closed = dismiss_post_popups_and_wait(page)
                    page.wait_for_timeout(4000)

                    verified = False
                    for v_try, wait_s in ((1, 6), (2, 8), (3, 10)):
                        if check_post_exists_on_timeline(page, url, fingerprint, reload_page=True):
                            verified = True
                            break
                        print(f"  Chua thay bai sau lan kiem chung {v_try}/3 -> doi {wait_s} giay thu lai...")
                        page.wait_for_timeout(wait_s * 1000)

                    ts_day = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
                    if verified:
                        ok_shot = os.path.join(DEBUG_DIR, f"fb_ok_k{idx_str}_{ts_day}.png")
                        try:
                            page.screenshot(path=ok_shot)
                        except Exception:
                            pass
                        print(f"THANH_CONG (DA XAC MINH TREN TRANG): {name}")
                        results.append(f"{name}: Thanh cong (da xac minh)")
                        status_val = "ok"
                        success_count += 1
                        posted = True
                        break
                    else:
                        fail_shot = os.path.join(DEBUG_DIR, f"fb_fail_k{idx_str}_{ts_day}.png")
                        try:
                            page.screenshot(path=fail_shot)
                        except Exception:
                            pass
                        if closed:
                            # Hop thoai soan bai da dong sau khi bam Dang -> tranh tuyet doi dang trung Lan 2!
                            print(f"  CHONG_DANG_TRUNG: Hop thoai da dong sau khi bam Dang tai {name}. Doi them 15s kiem chung lan cuoi, KHONG dang lan 2...")
                            page.wait_for_timeout(15000)
                            if check_post_exists_on_timeline(page, url, fingerprint, reload_page=True):
                                ok_shot = os.path.join(DEBUG_DIR, f"fb_ok_k{idx_str}_{ts_day}_late.png")
                                try:
                                    page.screenshot(path=ok_shot)
                                except Exception:
                                    pass
                                print(f"THANH_CONG (XAC MINH MUON TREN TRANG): {name}")
                                results.append(f"{name}: Thanh cong (da xac minh)")
                                status_val = "ok"
                                success_count += 1
                                posted = True
                                break
                            print(f"  DUNG_AN_TOAN_CHONG_TRUNG tai {name}: Khong tu dong dang lan 2 de tranh trung bai (shot={fail_shot}).")
                            break
                        raise RuntimeError(
                            f"Khong xac minh thay bai viet tren dong thoi gian sau khi bam Dang (dialog_closed={closed}, shot={fail_shot})"
                        )
                except Exception as e:
                    print(f"LOI_TAM_THOI tai {name} (Lan {attempt}): {e}")
                    page.wait_for_timeout(3000)

            if not posted:
                results.append(f"{name}: That bai sau 2 lan thu")
            channel_status[ch_key] = status_val

        page.wait_for_timeout(1500)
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
    ap.add_argument("--verify-session", action="store_true", help="Kiem tra phien dang nhap FB (khong dang bai)")
    ap.add_argument("--text-file", type=str)
    ap.add_argument("--image", type=str)
    ap.add_argument("--channels", type=str, help="Danh sach kenh can dang, vd: 1,2,3 hoac 2,3")
    ap.add_argument("--result-json", type=str, help="Duong dan file JSON ghi ket qua xac minh tung kenh")
    args = ap.parse_args()

    if args.login:
        login_mode()
    elif args.verify_session:
        verify_session_only()
    elif args.text_file and args.image:
        sel = [x.strip() for x in args.channels.split(",") if x.strip()] if args.channels else None
        post_to_channels(args.text_file, args.image, selected_ids=sel, result_json=args.result_json)
    else:
        sys.exit(1)
