#!/usr/bin/env python3
"""
Trình gác lịch chạy đúng giờ & chạy bù thông minh cho dự án D:\bsvuong-web (Windows Task Scheduler).
- Kích hoạt hằng ngày lúc 08:31:30 (tự đăng ngay nếu Antigravity chưa mở lúc 08:30), 08:45:00, 09:30:00
  (StartWhenAvailable=True) và sau khi đăng nhập Windows 90 giây.
- Chỉ chạy khi:
  1. Giờ Việt Nam nằm trong khung 08:31 - 22:00.
  2. Bài hôm nay chưa tồn tại HOẶC chưa đạt đủ 5/5 điểm xuất bản trong trang_thai_dang_bai.json.
  3. Không có tiến trình publish.lock nào đang chạy song song.
- Nếu hôm nay đã hoàn tất đủ 5/5 điểm (đã chạy lúc 08:30) -> thoát ngay trong 0.05 giây, không bao giờ đăng trùng.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = r"D:\bsvuong-web"
sys.path.insert(0, ROOT)
import xuat_ban_dinh_ky as pub

TZ_VN = timezone(timedelta(hours=7))


def wait_for_internet(timeout_sec: int = 60) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        for url in ("https://github.com", "https://www.facebook.com"):
            try:
                with urllib.request.urlopen(url, timeout=4) as r:
                    if r.status < 500:
                        return True
            except Exception:
                pass
        time.sleep(3)
    return False


def main():
    now = datetime.now(TZ_VN)
    hhmm = now.hour * 60 + now.minute
    # Chỉ chạy từ 08:31 sáng (nhường 60-90 giây cho sidecar 08:30 khởi chạy & đặt publish.lock) đến 22:00 tối
    if hhmm < (8 * 60 + 31) or hhmm > (22 * 60):
        return

    if not os.path.exists(pub.STATUS_FILE):
        return

    with open(pub.STATUS_FILE, "r", encoding="utf-8") as f:
        st = json.load(f)

    if st.get("thu_tu_tiep_theo") == "HOAN_TAT":
        return

    today_item = pub.find_today_entry(st)
    if today_item and pub.is_entry_fully_completed(today_item):
        return

    # Kiểm tra nếu đang có tiến trình xuất bản khác chạy thì dừng an toàn
    if os.path.exists(pub.LOCK_FILE):
        try:
            with open(pub.LOCK_FILE, "r", encoding="utf-8-sig") as lf:
                old_pid = int(json.load(lf).get("pid", 0))
            if old_pid and pub._is_pid_alive(old_pid):
                return
        except Exception:
            pass

    if not wait_for_internet(60):
        pub.write_log("CATCHUP_SKIP: Chua co ket noi mang sau 60 giay cho. Se thu lai o luot sau.")
        return

    reason = (
        f"chua co bai hom nay ({now.strftime('%Y-%m-%d')})"
        if not today_item
        else f"bai {today_item.get('ma_bai')} con thieu kenh {today_item.get('kenh_con_thieu')}"
    )
    pub.write_log(f"CATCHUP_TRIGGER: Phat hien {reason} -> tu dong chay xuat_ban_dinh_ky.py --publish.")

    # Ưu tiên python.exe để ghi đầy đủ log vào nhat_ky_van_hanh.log
    py_exe = sys.executable.replace("pythonw.exe", "python.exe")
    subprocess.run(
        [py_exe, "-u", os.path.join(ROOT, "xuat_ban_dinh_ky.py"), "--publish"],
        cwd=ROOT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )


if __name__ == "__main__":
    main()
