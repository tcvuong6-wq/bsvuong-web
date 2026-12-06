import sys
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")

PROFILE_DIR = r"D:\bsvuong-web\chrome_fb_profile"
COVER_IMG = r"D:\bsvuong-web\images\oa-cover-bsvuong-2026.jpg"
AVATAR_IMG = r"D:\bsvuong-web\images\oa-avatar-logo-bsvuong-2026.jpg"
INTRO_TEXT = (
    "Phòng khám Nha khoa Gia đình BS CKI Trịnh Công Vương (40 năm kinh nghiệm lâm sàng). "
    "Chuyên sâu Nha khoa can thiệp tối thiểu (MID), bảo tồn răng thật và chia sẻ kiến thức răng miệng chính thống. "
    "ĐC: Số 15 Võ Nguyên Giáp, Tổ 7, P. Đức Xuân, Thái Nguyên. Giờ mở cửa: 07:00 - 21:00."
)


def dismiss_popups(page):
    for text in ["Bỏ qua", "Đóng", "Để sau"]:
        loc = page.locator(f":text-is('{text}')")
        for i in range(loc.count()):
            try:
                if loc.nth(i).is_visible():
                    loc.nth(i).click(force=True, timeout=1500)
                    page.wait_for_timeout(300)
            except Exception:
                pass


def upload_and_confirm(page, input_sel, img_path, label):
    page.locator(input_sel).set_input_files(img_path)
    ok_btn = page.locator("a:text-is('Đồng ý'), button:text-is('Đồng ý')").last
    ok_btn.wait_for(state="visible", timeout=10000)
    page.wait_for_timeout(600)
    ok_btn.click()
    page.wait_for_timeout(2200)
    print(f"DA_TAI_VA_XAC_NHAN: {label}")


def main():
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            channel="chrome",
            headless=False,
            args=["--start-maximized", "--disable-notifications", "--profile-directory=Default"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://oa.zalo.me/manage/oa", timeout=60000)
        page.wait_for_timeout(3000)
        page.locator("text=Bác Sỹ Vương - Nha Khoa Và Cuộc Sống").first.click()
        page.wait_for_timeout(3500)
        dismiss_popups(page)

        page.goto("https://oa.zalo.me/manage/profile", timeout=60000)
        page.wait_for_timeout(3500)
        dismiss_popups(page)

        edit_btn = page.locator(":text-is('Chỉnh sửa')").first
        if edit_btn.count() == 0 or not edit_btn.is_visible():
            print("DANG_CHO_ZALO_DUYET: Chua co nut Chinh sua. Vui long thu lai sau it phut khi Zalo duyet xong dot truoc.")
            ctx.close()
            sys.exit(2)

        edit_btn.click(force=True)
        page.wait_for_timeout(1500)

        upload_and_confirm(page, "#cover-file", COVER_IMG, "Anh bia (1600x900)")
        upload_and_confirm(page, "#avatar-file", AVATAR_IMG, "Anh dai dien (800x800)")

        desc = page.locator("#edit-info-desc")
        desc.scroll_into_view_if_needed()
        desc.fill(INTRO_TEXT)
        page.wait_for_timeout(600)

        with page.expect_response(lambda r: "profile/action" in r.url, timeout=60000) as resp_info:
            page.locator("a:text-is('Cập nhật thông tin'), button:text-is('Cập nhật thông tin')").first.click()
        print("PHAN_HOI_ZALO:", resp_info.value.status)
        page.wait_for_timeout(3000)
        print("HOAN_TAT_GUI_DUYET_ANH_OA_CHUAN!")
        ctx.close()


if __name__ == "__main__":
    main()
