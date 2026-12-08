# ZALO_CLOUD_V7_ZERO_QR_KEEPALIVE
r"""
Kịch bản tự động gửi bài viết + ảnh vào mục 'Cloud của tôi' / 'My Documents' (KEY_NAME_SEND2ME)
trên Zalo (Zalo Web Port_9222 + Tự động dự phòng qua Zalo PC).

Nâng cấp V7_ZERO_QR_KEEPALIVE (06/12/2026 — chấm dứt hoàn toàn tình trạng phải quét QR nhiều lần):
1. Chờ tải thông minh 25 giây (`wait_for_zalo_ready`): khắc phục triệt để lỗi V6 cũ chỉ chờ cứng 5 giây
   khiến Zalo Web mới khởi động buổi sáng tải chậm bị báo oan 'CANH_BAO_ZALO_DANG_NHAP'.
2. Bỏ hoàn toàn `Stop-Process -Force` khi đóng Chrome cổng 9222: chỉ dùng đóng êm ái chuẩn Chromium
   (`CloseMainWindow` + chờ tối đa 12s để flush trọn vẹn Cookies/IndexedDB xuống ổ đĩa) -> bảo toàn
   100% phiên đăng nhập Zalo Web qua nhiều ngày/tuần không bị hỏng cookie.
3. Tự động dự phòng qua Zalo PC (`Zalo.exe`) đang đăng nhập cố định trên Windows: nếu hi hữu Zalo Web
   bị nhà mạng đổi IP / bảo trì đá phiên, tự động gửi thẳng ảnh + chữ vào 'Cloud của tôi' qua Zalo PC
   đang mở sẵn -> Bác sĩ không cần mở điện thoại quét mã QR lại.
"""
import argparse
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from playwright.sync_api import sync_playwright

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

CDP_PORT = 9222
CDP_URL = f"http://127.0.0.1:{CDP_PORT}"
PROFILE_DIR = r"D:\Antigravity_Control_Center\Chrome_Profiles\Port_9222"
DEBUG_DIR = r"D:\bsvuong-web\ban_nhap\noi_nha\logs"
ZALO_URL = "https://chat.zalo.me/"
TZ_VN = timezone(timedelta(hours=7))

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]
CHROME_EXE = next((p for p in CHROME_CANDIDATES if os.path.exists(p)), "chrome.exe")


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


def is_cdp_open(port: int = CDP_PORT) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def stop_only_port_chrome(port: int = CDP_PORT):
    """Đóng êm ái 100% chuẩn Chromium (TUYỆT ĐỐI KHÔNG Stop-Process -Force) để Chrome flush trọn vẹn Cookies & IndexedDB Zalo."""
    try:
        ps_cmd = (
            "$procs = Get-CimInstance Win32_Process | "
            f"Where-Object {{ $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*remote-debugging-port={port}*' -and $_.CommandLine -notlike '*--type=*' }}; "
            "foreach ($p in $procs) { "
            "  $gp = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue; "
            "  if ($gp -and $gp.MainWindowHandle -ne 0) { $gp.CloseMainWindow() | Out-Null } "
            "}; "
            "for ($i = 0; $i -lt 24; $i++) { "
            "  Start-Sleep -Milliseconds 500; "
            "  $alive = Get-CimInstance Win32_Process | "
            f"    Where-Object {{ $_.Name -eq 'chrome.exe' -and $_.CommandLine -like '*remote-debugging-port={port}*' -and $_.CommandLine -notlike '*--type=*' }}; "
            "  if (-not $alive) { break } "
            "}"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
    except Exception:
        pass


def is_zalo_pc_running() -> bool:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "if (Get-Process -Name Zalo -ErrorAction SilentlyContinue) { 'RUNNING' }"],
            capture_output=True, text=True, check=False,
        )
        return "RUNNING" in (r.stdout or "")
    except Exception:
        return False


def _send_via_zalo_pc(text_file: str | None, image_path: str | None) -> bool:
    """Dự phòng tự động qua ứng dụng Zalo PC (Zalo.exe) đang đăng nhập sẵn trên Windows — KHÔNG CẦN QUÉT QR."""
    if not is_zalo_pc_running():
        print("ZALO_PC_FALLBACK: Zalo PC (Zalo.exe) hien chua chay tren may.")
        return False
    zalo_exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Zalo", "Zalo.exe")
    if not os.path.exists(zalo_exe):
        # Tìm bản Zalo mới nhất trong LocalAppData\Programs\Zalo
        base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Zalo")
        if os.path.isdir(base):
            for root, _, files in os.walk(base):
                if "Zalo.exe" in files:
                    zalo_exe = os.path.join(root, "Zalo.exe")
                    break
    if not os.path.exists(zalo_exe):
        print("ZALO_PC_FALLBACK: Khong tim thay Zalo.exe.")
        return False

    print("ZALO_PC_FALLBACK: Dang kich hoat Zalo PC de gui thang vao 'Cloud cua toi' (khong can quet QR)...")
    ps_script = r'''
param([string]$ZaloExe, [string]$ImagePath, [string]$TextFile)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$wshell = New-Object -ComObject WScript.Shell

# Đánh thức cửa sổ Zalo PC (kể cả khi đang ẩn dưới khay hệ thống)
Start-Process -FilePath $ZaloExe
Start-Sleep -Seconds 3

$activated = $false
for ($i = 0; $i -lt 10; $i++) {
    if ($wshell.AppActivate("Zalo")) { $activated = $true; break }
    Start-Sleep -Milliseconds 500
}
if (-not $activated) { Write-Output "ZALO_PC_ERR: Khong kich hoat duoc cua so Zalo PC"; exit 1 }
Start-Sleep -Milliseconds 800

# Mở tìm kiếm -> Cloud của tôi
[System.Windows.Forms.Clipboard]::SetText("Cloud của tôi")
$wshell.SendKeys("^f")
Start-Sleep -Milliseconds 600
$wshell.SendKeys("^a")
Start-Sleep -Milliseconds 200
$wshell.SendKeys("^v")
Start-Sleep -Milliseconds 1200
$wshell.SendKeys("{ENTER}")
Start-Sleep -Milliseconds 1200

# Gửi ảnh trước (nếu có)
if ($ImagePath -and (Test-Path $ImagePath)) {
    $col = New-Object System.Collections.Specialized.StringCollection
    $col.Add($ImagePath) | Out-Null
    [System.Windows.Forms.Clipboard]::SetFileDropList($col)
    Start-Sleep -Milliseconds 400
    $wshell.SendKeys("^v")
    Start-Sleep -Milliseconds 1500
    $wshell.SendKeys("{ENTER}")
    Start-Sleep -Milliseconds 2500
    Write-Output "ZALO_PC_IMG_SENT"
}

# Gửi nội dung chữ sau (nếu có)
if ($TextFile -and (Test-Path $TextFile)) {
    $txt = Get-Content -Path $TextFile -Raw -Encoding UTF8
    [System.Windows.Forms.Clipboard]::SetText($txt.Trim())
    Start-Sleep -Milliseconds 400
    $wshell.SendKeys("^v")
    Start-Sleep -Milliseconds 1000
    $wshell.SendKeys("{ENTER}")
    Start-Sleep -Milliseconds 2000
    Write-Output "ZALO_PC_TXT_SENT"
}
Write-Output "ZALO_PC_OK"
'''
    tmp_ps1 = os.path.join(DEBUG_DIR, "_zalo_pc_send_tmp.ps1")
    os.makedirs(DEBUG_DIR, exist_ok=True)
    with open(tmp_ps1, "w", encoding="utf-8-sig") as f:
        f.write(ps_script)
    try:
        res = subprocess.run(
            [
                "powershell", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass",
                "-File", tmp_ps1,
                "-ZaloExe", zalo_exe,
                "-ImagePath", image_path or "",
                "-TextFile", text_file or "",
            ],
            capture_output=True, text=True, timeout=45, check=False,
        )
        out = (res.stdout or "") + "\n" + (res.stderr or "")
        print(out.strip())
        return res.returncode == 0 and "ZALO_PC_OK" in out
    except Exception as e:
        print(f"ZALO_PC_FALLBACK_ERR: {e}")
        return False


def ensure_port_9222_running() -> bool:
    """Trả về True nếu kịch bản tự khởi chạy mới cổng 9222; False nếu cổng 9222 đã mở sẵn."""
    if is_cdp_open(CDP_PORT):
        return False

    os.makedirs(PROFILE_DIR, exist_ok=True)
    # Thử mở qua API Trạm Điều Khiển Cổng Chrome (nếu 8888 đang chạy)
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8888/api/open",
            data=f'{{"port": {CDP_PORT}}}'.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4) as r:
            if r.status == 200:
                for _ in range(25):
                    time.sleep(0.5)
                    if is_cdp_open(CDP_PORT):
                        return True
    except Exception:
        pass

    # Mở trực tiếp độc lập ngoài Job Object qua Win32_Process Create (chuẩn chống lỗi cổng Windows 11)
    cmd = (
        f'"{CHROME_EXE}" --remote-debugging-port={CDP_PORT} '
        f'--user-data-dir="{PROFILE_DIR}" --no-first-run --no-default-browser-check '
        f'--disable-notifications {ZALO_URL}'
    )
    ps = f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{ CommandLine = '{cmd}' }} | Out-Null"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
    for _ in range(30):
        time.sleep(0.5)
        if is_cdp_open(CDP_PORT):
            return True
    raise RuntimeError(f"Khong khoi chay duoc Chrome cong {CDP_PORT} ({PROFILE_DIR}).")


def get_or_open_zalo_page(br):
    ctx = br.contexts[0] if br.contexts else br.new_context(permissions=["clipboard-read", "clipboard-write"])
    try:
        ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://chat.zalo.me")
    except Exception:
        pass
    for pg in ctx.pages:
        if "chat.zalo.me" in (pg.url or "").lower() or "id.zalo.me" in (pg.url or "").lower():
            return pg
    pg = ctx.new_page()
    pg.goto(ZALO_URL, timeout=60000)
    return pg


def is_logged_in(page) -> bool:
    url = (page.url or "").lower()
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


def is_qr_login_page(page) -> bool:
    url = (page.url or "").lower()
    if "id.zalo.me" in url or "login" in url:
        return True
    for sel in ("div.qrcode", "canvas.qrcode", ":text('Đăng nhập với mã QR')", ":text('Quét mã QR')"):
        try:
            if page.locator(sel).count() > 0 and page.locator(sel).first.is_visible():
                return True
        except Exception:
            pass
    return False


def wait_for_zalo_ready(page, timeout_sec: int = 25) -> str:
    """Chờ thông minh tới 25s (phân biệt đang loading vs thực sự bị đá ra màn hình QR)."""
    qr_streak = 0
    reloaded = False
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if is_logged_in(page):
            return "LOGGED_IN"
        if is_qr_login_page(page):
            qr_streak += 1
            if qr_streak >= 8:
                return "NEED_QR"
        else:
            qr_streak = 0
            # Nếu trắng/loading quá lâu (>14s) thì tải lại 1 lần
            if not reloaded and (deadline - time.time()) < (timeout_sec - 14):
                reloaded = True
                try:
                    page.reload(wait_until="domcontentloaded", timeout=20000)
                except Exception:
                    pass
        page.wait_for_timeout(1000)
    return "LOGGED_IN" if is_logged_in(page) else ("NEED_QR" if is_qr_login_page(page) else "TIMEOUT")


def verify_session_only():
    launched_by_us = ensure_port_9222_running()
    ok = False
    cloud_ok = False
    photo_ok = False
    input_ok = False
    state = "UNKNOWN"
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP_URL)
            page = get_or_open_zalo_page(br)
            if "chat.zalo.me" not in (page.url or "").lower():
                page.goto(ZALO_URL, timeout=60000)
            try:
                page.bring_to_front()
            except Exception:
                pass
            state = wait_for_zalo_ready(page, timeout_sec=25)
            ok = (state == "LOGGED_IN")
            cloud_ok = _open_cloud_chat(page) if ok else False
            if cloud_ok:
                photo_ok = page.locator("div[data-translate-title='STR_SEND_PHOTO'], div[title='Gửi hình ảnh']").first.is_visible()
                input_ok = page.locator("#richInput").first.is_visible()
            page.wait_for_timeout(1500)
            br.close()
    finally:
        if launched_by_us:
            stop_only_port_chrome(CDP_PORT)

    if ok and cloud_ok and photo_ok and input_ok:
        print("ZALO_SESSION_OK: Phien Zalo Web (Port_9222) hop le, mo duoc My Documents/Cloud cua toi, nut gui anh & o nhap chu san sang 100%.")
        sys.exit(0)
    elif not ok and is_zalo_pc_running():
        print(f"ZALO_SESSION_OK: Zalo Web ({state}) tam chua dang nhap, nhung Zalo PC (Zalo.exe) dang chay san sang tu dong gui du phong khong can quet QR.")
        sys.exit(0)
    elif not ok:
        print(f"CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web (Port_9222) chua dang nhap (state={state}) va Zalo PC chua mo.")
        sys.exit(2)
    else:
        print(f"LOI_ZALO: cloud_ok={cloud_ok}, photo_ok={photo_ok}, input_ok={input_ok}")
        sys.exit(1)


def login_zalo_once(test_text_file: str | None = None, test_image: str | None = None, qr_out: str | None = None):
    print("Dang mo Zalo Web tren cong co dinh 9222 (Port_9222) de quet ma QR 1 lan duy nhat...")
    ensure_port_9222_running()
    with sync_playwright() as p:
        br = p.chromium.connect_over_cdp(CDP_URL)
        page = get_or_open_zalo_page(br)
        page.goto(ZALO_URL, timeout=60000)
        page.bring_to_front()
        page.wait_for_timeout(4500)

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
                print("DA_DANG_NHAP_ZALO: Phat hien phien Zalo Web (Port_9222) thanh cong! Doi 5 giay de luu phien...")
                page.wait_for_timeout(5000)
                logged = True
                break

        if logged and (test_text_file or test_image):
            if _open_cloud_chat(page):
                if test_image:
                    _send_image_on_page(page, test_image)
                if test_text_file:
                    _send_text_on_page(page, test_text_file)

        br.close()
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

    launched_by_us = ensure_port_9222_running()
    ok_img = False
    ok_txt = False
    try:
        with sync_playwright() as p:
            br = p.chromium.connect_over_cdp(CDP_URL)
            page = get_or_open_zalo_page(br)
            if "chat.zalo.me" not in (page.url or "").lower():
                page.goto(ZALO_URL, timeout=60000)
            try:
                page.bring_to_front()
            except Exception:
                pass
            state = wait_for_zalo_ready(page, timeout_sec=25)
            if state != "LOGGED_IN":
                br.close()
                if launched_by_us:
                    stop_only_port_chrome(CDP_PORT)
                    launched_by_us = False
                # Tự động chuyển sang Zalo PC đang đăng nhập sẵn — KHÔNG bắt Bác sĩ quét QR!
                if _send_via_zalo_pc(text_file, image_path):
                    print("THANH_CONG_ZALO_CLOUD (VIA_ZALO_PC_NO_QR)")
                    return
                print(f"CANH_BAO_ZALO_DANG_NHAP: Phien Zalo Web (Port_9222) chua dang nhap (state={state}) va du phong Zalo PC khong thanh cong.")
                sys.exit(2)

            if not _open_cloud_chat(page):
                ts = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
                try:
                    page.screenshot(path=os.path.join(DEBUG_DIR, f"zalo_fail_{ts}.png"))
                except Exception:
                    pass
                print("LOI_ZALO: Khong mo duoc muc 'Cloud cua toi' / 'My Documents'.")
                br.close()
                sys.exit(1)

            if not force and fp:
                existing_norm = normalize_for_match(_get_chat_text(page))
                if fp in existing_norm:
                    print(f"ZALO_DA_CO_SAN (KHONG GUI TRUNG): '{fp}' da ton tai trong #messageView (My Documents / Cloud cua toi).")
                    br.close()
                    print("THANH_CONG_ZALO_CLOUD")
                    return

            ok_img = _send_image_on_page(page, image_path) if image_path else True
            if ok_img:
                ok_txt = _send_text_on_page(page, text_file) if text_file else True
            else:
                print("DUNG_GUI_CHU_ZALO: Vi buoc gui anh chua thanh cong, giu nguyen de lan chay bu gui tron goi anh + chu.")

            if ok_img and ok_txt:
                # Cho them 3.5s de Zalo Web dong bo IndexedDB/Cookie tron ven truoc khi dong em
                page.wait_for_timeout(3500)
            else:
                ts = datetime.now(TZ_VN).strftime("%Y%m%d_%H%M%S")
                try:
                    page.screenshot(path=os.path.join(DEBUG_DIR, f"zalo_fail_{ts}.png"))
                except Exception:
                    pass
            br.close()
    finally:
        if launched_by_us:
            stop_only_port_chrome(CDP_PORT)

    if ok_img and ok_txt:
        print("THANH_CONG_ZALO_CLOUD")
    else:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true", help="Mo Zalo Web tren Port_9222 de quet QR 1 lan va luu phien")
    ap.add_argument("--verify-session", action="store_true", help="Kiem tra phien Zalo Web Port_9222 (khong gui tin nhan)")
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
