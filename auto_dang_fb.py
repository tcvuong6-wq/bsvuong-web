# V4_CHUAN
import sys, os, subprocess, argparse

sys.stdout.reconfigure(encoding="utf-8")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "playwright"])
    from playwright.sync_api import sync_playwright

CHANNELS = [
    ("Kenh 1 - Trinh Cong Vuong", "https://www.facebook.com/profile.php?id=61584067525360", "Trịnh Công Vương"),
    ("Kenh 2 - Chia se kien thuc Cuoc song", "https://www.facebook.com/profile.php?id=61594599253941", "Chia sẻ kiến thức Cuộc sống"),
    ("Kenh 3 - Nha si Vuong", "https://www.facebook.com/profile.php?id=61573412887310", "Nha sĩ Vương - Chia sẻ sức khỏe răng miệng"),
]
PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"

def login_mode():
    print("Dang mo Chrome de dang nhap Facebook 1 lan duy nhat...")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(user_data_dir=PROFILE_DIR, channel="chrome", headless=False, args=["--start-maximized", "--profile-directory=Default"])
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

def ensure_switched_profile(page, target_name, url):
    page.goto(url, timeout=60000)
    page.wait_for_timeout(4000)

    # 1. Check if composer is already visible on the profile page
    comp = page.locator("div[role='button']:has-text('Bạn đang nghĩ gì'), div[role='button']:has-text('Tạo bài viết'), div[role='button']:has-text('What\\'s on your mind')").first
    if comp.count() > 0 and comp.is_visible():
        return comp

    # 2. Check if there is a direct "Chuyển" or "Chuyển ngay" button on the page banner
    sw = page.locator("div[role='button'][aria-label='Chuyển'], div[role='button'][aria-label='Chuyển ngay'], div[role='button'][aria-label='Switch'], div[role='button'][aria-label='Switch now'], div[role='button']:has-text('Chuyển ngay')").first
    if sw.count() > 0 and sw.is_visible():
        print(f"  Bam nut Chuyen truc tiep tren trang cho {target_name}...")
        sw.click()
        page.wait_for_timeout(6000)
        # Confirm modal if any
        sw_confirm = page.locator("div[role='dialog'] div[role='button'][aria-label='Chuyển'], div[role='dialog'] div[role='button'][aria-label='Switch']").first
        if sw_confirm.count() > 0 and sw_confirm.is_visible():
            sw_confirm.click()
            page.wait_for_timeout(6000)
        page.goto(url, timeout=60000)
        page.wait_for_timeout(4000)
        if comp.count() > 0 and comp.is_visible():
            return comp

    # 3. Switch via top-right Account Switcher menu
    print(f"  Chuyen ho so qua menu tai khoan goc phai sang: {target_name}...")
    acc_btn = page.locator("div[role='button'][aria-label*='Tài khoản'], div[role='button'][aria-label*='trang cá nhân của bạn'], div[role='button'][aria-label*='Account']").first
    if acc_btn.count() > 0 and acc_btn.is_visible():
        acc_btn.click()
        page.wait_for_timeout(3000)
        direct_sw = page.locator(f"div[role='button'][aria-label='Chuyển sang {target_name}']").first
        if direct_sw.count() > 0 and direct_sw.is_visible():
            direct_sw.click()
            page.wait_for_timeout(6000)
        else:
            see_all = page.locator("div[role='button']:has-text('Xem tất cả trang cá nhân'), div[role='button']:has-text('See all profiles')").first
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

def post_to_channels(text_file, image_path):
    if not os.path.exists(text_file) or not os.path.exists(image_path):
        print("LOI: Thieu file noi dung hoac file anh.")
        sys.exit(1)
    with open(text_file, "r", encoding="utf-8") as f:
        post_content = f.read().strip()
    success_count = 0
    results = []
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            permissions=["clipboard-read", "clipboard-write"],
            args=["--start-maximized", "--disable-notifications", "--profile-directory=Default"]
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.facebook.com", timeout=60000)
        page.wait_for_timeout(4000)
        if "login" in page.url or page.locator("input[name='email']").count() > 0:
            print("CANH_BAO_DANG_NHAP: Facebook yeu cau dang nhap/2FA/CAPTCHA.")
            ctx.close()
            sys.exit(2)
        for name, url, target_name in CHANNELS:
            posted = False
            for attempt in range(1, 3):
                try:
                    print(f"--- Dang xu ly {name} (Lan {attempt}) ---")
                    comp = ensure_switched_profile(page, target_name, url)
                    comp.wait_for(state="visible", timeout=15000)
                    comp.click()
                    page.wait_for_timeout(3000)

                    dialog = page.locator("div[role='dialog']").filter(has=page.locator("div[role='textbox']")).first
                    tb = dialog.locator("div[role='textbox']").first
                    tb.wait_for(state="visible", timeout=15000)
                    tb.click()
                    page.evaluate("text => navigator.clipboard.writeText(text)", post_content)
                    page.keyboard.press("Control+V")
                    page.wait_for_timeout(2500)

                    if dialog.locator("input[type='file']").count() == 0:
                        p_btn = dialog.locator("div[aria-label*='Ảnh'], div[aria-label*='Photo']").first
                        if p_btn.count() > 0:
                            p_btn.click()
                            page.wait_for_timeout(1500)
                    dialog.locator("input[type='file']").first.set_input_files(image_path)
                    page.wait_for_timeout(5000)

                    # Handle multi-step "Tiếp" / "Next" button before final "Đăng" / "Post"
                    for _ in range(3):
                        post_btn = dialog.locator("div[role='button'][aria-label='Đăng'], div[role='button'][aria-label='Post']").last
                        if post_btn.count() > 0 and post_btn.is_visible():
                            break
                        next_btn = dialog.locator("div[role='button'][aria-label='Tiếp'], div[role='button'][aria-label='Next'], div[role='button']:has-text('Tiếp')").last
                        if next_btn.count() > 0 and next_btn.is_visible():
                            print("  Bam nut Tiep...")
                            next_btn.click()
                            page.wait_for_timeout(2500)

                    post_btn = dialog.locator("div[role='button'][aria-label='Đăng'], div[role='button'][aria-label='Post'], div[role='button']:has-text('Đăng')").last
                    post_btn.wait_for(state="visible", timeout=15000)
                    post_btn.click()
                    page.wait_for_timeout(8000)
                    print(f"THANH_CONG: {name}")
                    results.append(f"{name}: Thanh cong")
                    success_count += 1
                    posted = True
                    break
                except Exception as e:
                    print(f"LOI_TAM_THOI tai {name} (Lan {attempt}): {e}")
                    page.wait_for_timeout(3000)
            if not posted:
                results.append(f"{name}: That bai sau 2 lan thu")
        ctx.close()
    print("\n=== TONG KET DANG FACEBOOK ===")
    for r in results:
        print(r)
    print(f"SO_KENH_THANH_CONG: {success_count}/3")
    if success_count < 2:
        sys.exit(1)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", action="store_true")
    ap.add_argument("--text-file", type=str)
    ap.add_argument("--image", type=str)
    args = ap.parse_args()
    if args.login:
        login_mode()
    elif args.text_file and args.image:
        post_to_channels(args.text_file, args.image)
    else:
        sys.exit(1)
