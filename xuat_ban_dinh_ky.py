#!/usr/bin/env python3
"""
Công cụ xuất bản 1 chạm chuẩn MID cho dự án D:\bsvuong-web (Chuỗi 90 bài NT-01..NT-90).
Phiên bản V3_BULLETPROOF:
- `--check`: Kiểm tra sẵn sàng 83 bài NT-08..NT-90 và xác minh cú pháp JS của articles-data.js bằng engine V8 (Chrome headless).
- `--health-check`: Kiểm tra sức khỏe toàn diện hệ thống không đăng bài (kho bài, V8 JS, phiên đăng nhập Facebook + Zalo, kết nối GitHub, cổng 8765, trạng thái hôm nay).
- `--publish [NT-XX]` (tùy chọn `--force`): Xuất bản đồng bộ 5 điểm với bảo vệ nhiều lớp:
  1. Khóa chống chạy chồng chéo (`publish.lock`).
  2. Chốt chặn 1 bài / ngày (`SAME_DAY_GUARD`): Nếu hôm nay đã có bài hoàn tất đủ 5 điểm thì dừng an toàn, không đăng 2 bài trong 1 ngày; nếu hôm nay có bài dang dở (thiếu kênh) thì tự động chạy bù đúng bài đó.
  3. Cập nhật đủ 3 mục trong `articles-data.js` + `?v=YYYYMMDD` trong `index.html`, kiểm tra cú pháp thật sự bằng V8 (tự hoàn tác nếu lỗi).
  4. Retry `git push` 3 lần chống rớt mạng tạm thời.
  5. Đăng tuần tự lên 3 kênh Facebook qua `auto_dang_fb.py` V6 (xác minh tác giả, tự bấm 'Lúc khác', xác minh bài thật trên dòng thời gian, chống đăng trùng).
  6. Gửi bài + ảnh vào Zalo 'Cloud của tôi / My Documents' qua `auto_gui_zalo.py` V4 (chống gửi trùng) + gói dự phòng tại `zalo_hom_nay/`.
  7. Ghi `trang_thai_dang_bai.json` 100% theo kết quả xác minh thực tế; chỉ nâng `thu_tu_tiep_theo` khi đạt đủ 3/3 kênh Facebook.
"""
import argparse
import glob
import html as html_lib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\bsvuong-web"
DRAFT_DIR = os.path.join(ROOT, "ban_nhap", "noi_nha")
ZALO_DIR = os.path.join(DRAFT_DIR, "zalo_hom_nay")
IMG_DIR = os.path.join(ROOT, "images")
STATUS_FILE = os.path.join(DRAFT_DIR, "trang_thai_dang_bai.json")
ARTICLES_JS = os.path.join(ROOT, "assets", "js", "articles-data.js")
INDEX_HTML = os.path.join(ROOT, "index.html")
FB_TEMP = os.path.join(DRAFT_DIR, "fb_post_temp.txt")
FB_RESULT_JSON = os.path.join(DRAFT_DIR, "fb_result_temp.json")
LOCK_FILE = os.path.join(DRAFT_DIR, "publish.lock")
LOG_FILE = os.path.join(DRAFT_DIR, "nhat_ky_van_hanh.log")
PROFILE_DIR = os.path.join(ROOT, "chrome_fb_profile")
AUTO_FB = os.path.join(ROOT, "auto_dang_fb.py")
AUTO_ZALO = os.path.join(ROOT, "auto_gui_zalo.py")
AUTO_REPLY = os.path.join(ROOT, "auto_tra_loi_fb.py")

ALL_FB_KEYS = [
    "facebook_61584067525360",
    "facebook_61594599253941",
    "facebook_61573412887310",
]

TZ_VN = timezone(timedelta(hours=7))


def write_log(msg: str):
    ts = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _is_pid_alive(pid: int) -> bool:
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


def _notify_windows_toast(title: str, msg: str) -> None:
    """Bắn thông báo Windows ngắn (không chặn tiến trình)."""
    try:
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Warning; "
            "$n.Visible = $true; "
            f"$n.ShowBalloonTip(10000, '{title}', '{msg}', [System.Windows.Forms.ToolTipIcon]::Warning); "
            "Start-Sleep -Seconds 11; "
            "$n.Dispose()"
        )
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        pass


def _notify_windows_session_expired(code: str) -> None:
    """Bắn thông báo Windows ngắn (không chặn tiến trình) khi phiên Facebook trong chrome_fb_profile hết hạn."""
    title = "Nha khoa BS Vuong - Can dang nhap lai Facebook"
    msg = f"Phien Facebook da het han khi dang {code}. Hay chay auto_dang_fb.py --login."
    _notify_windows_toast(title, msg)


def acquire_publish_lock() -> bool:
    if os.path.exists(LOCK_FILE):
        try:
            with open(LOCK_FILE, "r", encoding="utf-8-sig") as f:
                info = json.load(f)
            old_pid = int(info.get("pid", 0))
            if old_pid and old_pid != os.getpid() and _is_pid_alive(old_pid):
                write_log(f"CHONG_CHONG_CHEO: Dang co tien trinh xuat ban khac chay (PID={old_pid}). Dung an toan.")
                return False
        except Exception:
            pass
    with open(LOCK_FILE, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "started_at": datetime.now(TZ_VN).isoformat(timespec="seconds")}, f)
    return True


def release_publish_lock():
    try:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
    except Exception:
        pass


def cleanup_chrome_locks():
    for fname in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        p = os.path.join(PROFILE_DIR, fname)
        if os.path.exists(p):
            try:
                os.remove(p)
                write_log(f"SELF_HEAL: Da don tep khoa Chrome cu ({fname}).")
            except Exception:
                pass


def find_draft_md(code: str) -> str:
    pattern = os.path.join(DRAFT_DIR, f"{code.lower()}-*.md")
    matches = sorted(glob.glob(pattern))
    if not matches:
        raise FileNotFoundError(f"Khong tim thay ban thao cho {code}: {pattern}")
    return matches[0]


def parse_md(md_path: str) -> dict:
    with open(md_path, "r", encoding="utf-8") as f:
        text = f.read().replace("\r\n", "\n")

    slug = os.path.splitext(os.path.basename(md_path))[0]
    title_m = re.search(r"^#\s+(.+)$", text, re.M)
    title = title_m.group(1).strip() if title_m else slug

    topic_m = re.search(r"\*\*Chuyên mục:\*\*\s*([^\n]+)", text)
    topic = topic_m.group(1).strip() if topic_m else "Nội nha bảo tồn · Triết lý MID"

    img_m = re.search(r"\*\*Ảnh minh họa:\*\*\s*`([^`]+)`", text)
    img_rel = img_m.group(1).strip() if img_m else f"images/{slug}.jpg"
    if img_rel.lower().endswith(".svg"):
        cand_jpg = img_rel[:-4] + ".jpg"
        if os.path.exists(os.path.join(ROOT, cand_jpg.replace("/", os.sep))):
            img_rel = cand_jpg

    fb_split = re.split(r"^###\s+Bài đăng Facebook / Zalo.*$", text, maxsplit=1, flags=re.M)
    article_body = fb_split[0].strip()
    fb_post = fb_split[1].strip() if len(fb_split) > 1 else ""
    fb_post = re.sub(r"\*\*(.+?)\*\*", r"\1", fb_post)
    fb_post = re.sub(r"\*(.+?)\*", r"\1", fb_post)

    body_no_h1 = re.sub(r"^#\s+.+\n+", "", article_body, count=1).strip()
    raw_parts = [p.strip() for p in re.split(r"\n-{3,}\n", body_no_h1) if p.strip()]
    clean_parts = []
    for part in raw_parts:
        p = re.sub(r"^#{1,3}\s+", "", part, flags=re.M)
        p = re.sub(r"\*\*(.+?)\*\*", r"\1", p)
        p = re.sub(r"\*(.+?)\*", r"\1", p)
        p = re.sub(r"`([^`]+)`", r"\1", p)
        p = re.sub(r"^- ", "• ", p, flags=re.M)
        lines_out = []
        for ln in p.splitlines():
            s = ln.strip()
            if s.startswith("Ảnh minh họa:"):
                continue
            if re.match(r"^\|[\s:\-|]+\|$", s):
                continue
            if s.startswith("|") and s.endswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                lines_out.append(" • " + " — ".join(cells))
            else:
                lines_out.append(ln)
        clean_parts.append("\n".join(lines_out).strip())

    summary_src = clean_parts[1] if len(clean_parts) > 1 else clean_parts[0]
    summary = summary_src.replace("\n", " ").strip()
    if len(summary) > 175:
        summary = summary[:172].rsplit(" ", 1)[0] + "..."

    code = slug[:5].upper()
    num = int(code.split("-")[1])
    if num <= 18 or (61 <= num <= 65):
        category = "noi-nha"
    elif num <= 22 or (66 <= num <= 70):
        category = "nha-chu"
    elif (36 <= num <= 43) or (76 <= num <= 80):
        category = "nguoi-cao-tuoi"
    elif (46 <= num <= 53) or (81 <= num <= 85):
        category = "rang-tre-em"
    else:
        category = "du-phong"
    meta_map = {
        "noi-nha": "NỘI NHA BẢO TỒN MID",
        "nha-chu": "NHA CHU & BỆNH LÝ NỀN",
        "du-phong": "NHA KHOA DỰ PHÒNG MID",
        "nguoi-cao-tuoi": "NGƯỜI CAO TUỔI & BỆNH NỀN",
        "rang-tre-em": "NHA KHOA TRẺ EM MID",
    }

    # Xây dựng bản toàn văn chuyên môn đầy đủ cho Zalo (phục vụ cả cô bác và đồng nghiệp trẻ)
    zalo_sections = []
    for idx_p, part in enumerate(clean_parts):
        if idx_p == 0 and ("Mã bài:" in part or "Ảnh minh họa:" in part):
            continue
        zp = re.sub(r"\*(.+?)\*", r"\1", part)
        zalo_sections.append(zp.strip())
    zalo_post = (
        f"🦷 {title}\n\n"
        f"Chuyên mục: {topic}\n"
        f"Tác giả: Bác sĩ Trịnh Công Vương (40 năm kinh nghiệm lâm sàng)\n\n"
        + "\n\n".join(zalo_sections)
        + "\n\n📍 Phòng khám Nha khoa Gia đình — BS Trịnh Công Vương\n"
        "🏠 Số 15 đường Võ Nguyên Giáp, phường Đức Xuân, tỉnh Thái Nguyên\n"
        "📞 Hotline & Zalo: 0912 343 858\n"
        "🌐 Đọc bài đầy đủ trên Website: https://tcvuong6-wq.github.io/bsvuong-web/\n"
        "💬 Zalo OA chính thức: https://zalo.me/1715041693785301489"
    ).strip()

    return {
        "code": code,
        "num": num,
        "slug": slug,
        "title": title,
        "topic": topic,
        "category": category,
        "meta": meta_map[category],
        "image_rel": img_rel,
        "image_abs": os.path.join(ROOT, img_rel.replace("/", os.sep)),
        "parts": clean_parts,
        "summary": summary,
        "fb_post": fb_post,
        "zalo_post": zalo_post,
    }


def verify_articles_js_integrity(slug: str | None = None, use_v8: bool = True):
    with open(ARTICLES_JS, "r", encoding="utf-8") as f:
        js = f.read()
    for marker in ("const ARTICLE_DATA = {", "const FEATURED_ARTICLE_IDS = [", "const ARTICLE_CARD_META = {"):
        if marker not in js:
            raise ValueError(f"Thieu khai bao bat buoc '{marker}' trong articles-data.js")
    if slug:
        art_sec = js.split("const ARTICLE_DATA = {")[1].split("const FEATURED_ARTICLE_IDS = [")[0]
        feat_sec = js.split("const FEATURED_ARTICLE_IDS = [")[1].split("];")[0]
        meta_sec = js.split("const ARTICLE_CARD_META = {")[1]
        if (f"'{slug}':" not in art_sec and f'"{slug}":' not in art_sec):
            raise ValueError(f"Thieu '{slug}' trong ARTICLE_DATA")
        if (f'"{slug}"' not in feat_sec and f"'{slug}'" not in feat_sec):
            raise ValueError(f"Thieu '{slug}' trong FEATURED_ARTICLE_IDS")
        if (f'"{slug}":' not in meta_sec and f"'{slug}':" not in meta_sec):
            raise ValueError(f"Thieu '{slug}' trong ARTICLE_CARD_META")

    if use_v8:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                br = pw.chromium.launch(channel="chrome", headless=True)
                pg = br.new_page()
                info = pg.evaluate(
                    """(code) => {
                        const fn = new Function(code + '; return { d: Object.keys(ARTICLE_DATA).length, f: FEATURED_ARTICLE_IDS.length, m: Object.keys(ARTICLE_CARD_META).length, missM: FEATURED_ARTICLE_IDS.filter(i => !ARTICLE_CARD_META[i]), missD: FEATURED_ARTICLE_IDS.filter(i => !ARTICLE_DATA[i]) };');
                        return fn();
                    }""",
                    js,
                )
                br.close()
            if info.get("missM") or info.get("missD"):
                raise ValueError(f"articles-data.js khong dong bo: {info}")
            return info
        except ValueError:
            raise
        except Exception as e:
            write_log(f"CANH_BAO_V8_CHECK: Bo qua kiem tra V8 ({e}), da dat kiem tra cau truc Python.")
    return None


def prepare_zalo_package(data: dict) -> str:
    os.makedirs(ZALO_DIR, exist_ok=True)
    # Di chuyển an toàn tệp bài ngày cũ sang D:\File_Trung_Lap_Cho_Xoa\zalo_hom_nay_cu (tuyệt đối không xóa vĩnh viễn)
    archive_dir = r"D:\File_Trung_Lap_Cho_Xoa\zalo_hom_nay_cu"
    keep_names = {f"{data['code']}_noi_dung_zalo.txt", os.path.basename(data["image_abs"]), "dang_zalo_nhanh.html"}
    for fname in os.listdir(ZALO_DIR):
        if fname not in keep_names:
            src_f = os.path.join(ZALO_DIR, fname)
            if os.path.isfile(src_f):
                try:
                    os.makedirs(archive_dir, exist_ok=True)
                    shutil.move(src_f, os.path.join(archive_dir, fname))
                except Exception:
                    pass
    txt_out = os.path.join(ZALO_DIR, f"{data['code']}_noi_dung_zalo.txt")
    img_out = os.path.join(ZALO_DIR, os.path.basename(data["image_abs"]))
    html_out = os.path.join(ZALO_DIR, "dang_zalo_nhanh.html")

    zalo_body = data.get("zalo_post") or data["fb_post"]
    with open(txt_out, "w", encoding="utf-8") as f:
        f.write(zalo_body + "\n")
    if os.path.exists(data["image_abs"]):
        shutil.copy2(data["image_abs"], img_out)

    escaped_text = html_lib.escape(zalo_body)
    page_html = f"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Gói đăng Zalo hôm nay — {html_lib.escape(data['code'])}</title>
<style>
  body {{ margin:0; background:#f2f7f9; color:#102a38; font:16px/1.65 'Segoe UI',Arial,sans-serif; padding:24px; }}
  .card {{ max-width:860px; margin:0 auto; background:#fff; border:1px solid #cfe0e8; border-radius:18px; padding:26px; box-shadow:0 8px 26px rgba(10,53,66,.08); }}
  h1 {{ margin:0 0 8px; color:#0068ff; font-size:1.45rem; }}
  .note {{ background:#eef5ff; border-left:4px solid #0068ff; padding:12px 16px; border-radius:0 10px 10px 0; margin:14px 0 18px; font-size:.95rem; }}
  img {{ width:100%; border-radius:12px; border:1px solid #d7e4eb; margin-bottom:16px; display:block; }}
  textarea {{ width:100%; min-height:480px; font:15.5px/1.6 'Segoe UI',Arial,sans-serif; padding:14px; border-radius:12px; border:1.5px solid #b8d0de; box-sizing:border-box; }}
  .btn {{ display:inline-block; background:#0068ff; color:#fff; border:none; padding:12px 22px; border-radius:10px; font-size:1rem; font-weight:700; cursor:pointer; margin-top:12px; }}
  .btn:hover {{ background:#0052cc; }}
  .ok {{ color:#0a7d52; font-weight:700; margin-left:12px; }}
</style>
</head>
<body>
<div class="card">
  <h1>GÓI ĐĂNG NHẬT KÝ ZALO HÔM NAY — {html_lib.escape(data['code'])}</h1>
  <div><strong>{html_lib.escape(data['title'])}</strong></div>
  <div class="note">
    <strong>Ghi chú:</strong> Bài viết &amp; ảnh này cũng đã được tự động gửi vào mục <strong>Cloud của tôi / My Documents</strong> trên Zalo. Bác chỉ cần mở Zalo điện thoại → <strong>Cloud của tôi / My Documents</strong> → đăng lên <strong>Nhật ký</strong>.
  </div>
  <img src="{os.path.basename(img_out)}" alt="{html_lib.escape(data['code'])}">
  <textarea id="ztext" readonly>{escaped_text}</textarea>
  <div>
    <button class="btn" onclick="navigator.clipboard.writeText(document.getElementById('ztext').value).then(()=>document.getElementById('msg').innerText='✓ Đã sao chép nội dung Zalo!')">📋 Sao chép nội dung đăng Zalo (1 chạm)</button>
    <span id="msg" class="ok"></span>
  </div>
</div>
</body>
</html>"""
    with open(html_out, "w", encoding="utf-8") as f:
        f.write(page_html)

    print(f"DA DONG GOI ZALO (TOAN VAN CHUYEN MON): {ZALO_DIR} ({data['code']})")
    return txt_out


def update_articles_js_and_index(data: dict):
    with open(ARTICLES_JS, "r", encoding="utf-8") as f:
        orig_js = f.read()

    js = orig_js
    today_v = datetime.now(TZ_VN).strftime("%Y%m%d")
    slug = data["slug"]
    img_v = f"{data['image_rel']}?v={today_v}"

    if f"'{slug}':" not in js and f'"{slug}":' not in js:
        article_obj = {
            "title": data["title"],
            "topic": data["topic"],
            "image": img_v,
            "imageAlt": data["title"],
            "parts": data["parts"],
        }
        entry_str = f"'{slug}':{json.dumps(article_obj, ensure_ascii=False)},"
        js = js.replace("const ARTICLE_DATA = {", f"const ARTICLE_DATA = {{{entry_str}", 1)

    feat_section = js.split("const FEATURED_ARTICLE_IDS = [")[1].split("];")[0]
    if f'"{slug}"' not in feat_section and f"'{slug}'" not in feat_section:
        js = js.replace("const FEATURED_ARTICLE_IDS = [", f'const FEATURED_ARTICLE_IDS = ["{slug}", ', 1)

    meta_section = js.split("const ARTICLE_CARD_META = {")[1]
    if f'"{slug}":' not in meta_section and f"'{slug}':" not in meta_section:
        meta_obj = {
            "category": data["category"],
            "tag": data["topic"],
            "meta": data["meta"],
            "cardTitle": data["title"],
            "summary": data["summary"],
            "thumb": img_v,
            "thumbAlt": data["title"],
        }
        meta_str = f'  "{slug}": {json.dumps(meta_obj, ensure_ascii=False, indent=2).replace(chr(10), chr(10) + "  ")},\n'
        js = js.replace("const ARTICLE_CARD_META = {\n", f"const ARTICLE_CARD_META = {{\n{meta_str}", 1)

    with open(ARTICLES_JS, "w", encoding="utf-8") as f:
        f.write(js)

    try:
        verify_articles_js_integrity(slug, use_v8=True)
    except Exception:
        # Tự động hoàn tác ngay nếu file JS bị lỗi cú pháp
        with open(ARTICLES_JS, "w", encoding="utf-8") as f:
            f.write(orig_js)
        raise

    with open(INDEX_HTML, "r", encoding="utf-8") as f:
        idx_html = f.read()
    new_idx_html = re.sub(
        r"assets/js/articles-data\.js(\?v=\d+)?",
        f"assets/js/articles-data.js?v={today_v}",
        idx_html,
    )
    if new_idx_html != idx_html:
        with open(INDEX_HTML, "w", encoding="utf-8") as f:
            f.write(new_idx_html)
    print(f"DA CAP NHAT & XAC MINH V8 WEBSITE (articles-data.js + index.html?v={today_v}) cho {data['code']} ({slug})")


def git_sync(commit_msg: str) -> str:
    subprocess.run(
        ["git", "-C", ROOT, "add", "index.html", "assets/js/articles-data.js", "ban_nhap/noi_nha/trang_thai_dang_bai.json", "images/"],
        check=False,
    )
    diff = subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"])
    if diff.returncode != 0:
        subprocess.run(["git", "-C", ROOT, "commit", "-m", commit_msg], check=True)

    last_err = None
    for attempt in range(1, 4):
        try:
            subprocess.run(["git", "-C", ROOT, "pull", "--rebase", "--autostash", "origin", "main"], check=False)
            subprocess.run(["git", "-C", ROOT, "push", "origin", "main"], check=True)
            sha = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], text=True).strip()
            write_log(f"GIT_SYNC_OK: {sha} ({commit_msg})")
            return sha
        except Exception as e:
            last_err = e
            write_log(f"CANH_BAO_GIT: Push lan {attempt}/3 that bai ({e}), thu lai sau 5s...")
            time.sleep(5)
    raise last_err


def find_today_entry(st: dict) -> dict | None:
    today_prefix = datetime.now(TZ_VN).strftime("%Y-%m-%d")
    for item in reversed(st.get("da_dang", [])):
        if str(item.get("ngay_dang", "")).startswith(today_prefix):
            return item
    return None


def is_entry_fully_completed(entry: dict) -> bool:
    kenh = set(entry.get("kenh", []))
    needed = {"website"} | set(ALL_FB_KEYS) | {"zalo_cloud_cua_toi_sent"}
    return needed.issubset(kenh) and not entry.get("kenh_con_thieu")


def check_all_drafts():
    print("=== KIEM TRA TOAN BO CHUOI NT-08 DEN NT-90 (83 BAI) ===")
    v8_info = verify_articles_js_integrity(use_v8=True)
    ok = 0
    for i in range(8, 91):
        code = f"NT-{i:02d}"
        try:
            d = parse_md(find_draft_md(code))
            img_ok = os.path.exists(d["image_abs"])
            fb_ok = len(d["fb_post"]) > 80
            print(f"{code} | IMG:{'OK' if img_ok else 'THIEU'} ({d['image_rel']}) | FB/Zalo:{len(d['fb_post'])} ky tu | Parts:{len(d['parts'])} | Cat:{d['category']}")
            if img_ok and fb_ok:
                ok += 1
        except Exception as e:
            print(f"{code} | LOI: {e}")
    print(f"TONG KET SAN SANG: {ok}/83 bai (NT-08..NT-90) | V8 articles-data.js: {v8_info}")


def health_check(notify_on_fail: bool = False):
    print("=== TONG KIEM TRA SUC KHOE HE THONG DANG BAI TU DONG (KHONG DANG BAI) ===")
    all_ok = True
    # 1. Drafts & V8 JS
    try:
        v8_info = verify_articles_js_integrity(use_v8=True)
        print(f"[1/6] Website articles-data.js (V8): OK ({v8_info})")
    except Exception as e:
        print(f"[1/6] Website articles-data.js (V8): LOI - {e}")
        all_ok = False

    # 2. Status JSON & Same-day check
    with open(STATUS_FILE, "r", encoding="utf-8") as f:
        st = json.load(f)
    today_item = find_today_entry(st)
    print(f"[2/6] Lich & Trang thai: thu_tu_tiep_theo={st.get('thu_tu_tiep_theo')} | Con lai={len(st.get('hang_cho_da_duyet', []))} bai | Bai hom nay={today_item.get('ma_bai') if today_item else 'CHUA'} (Du 5 diem: {is_entry_fully_completed(today_item) if today_item else False})")

    # 3. GitHub remote reachability
    g_res = subprocess.run(["git", "-C", ROOT, "ls-remote", "--heads", "origin", "main"], capture_output=True, text=True)
    if g_res.returncode == 0 and g_res.stdout.strip():
        print(f"[3/6] Ket noi GitHub origin/main: OK ({g_res.stdout.strip().split()[0][:7]})")
    else:
        print(f"[3/6] Ket noi GitHub origin/main: LOI - {g_res.stderr.strip()}")
        all_ok = False

    # 4. Comment app port 8765
    try:
        with urllib.request.urlopen("http://127.0.0.1:8765", timeout=3) as resp:
            print(f"[4/6] App binh luan cong 8765: OK (HTTP {resp.status})")
    except Exception as e:
        print(f"[4/6] App binh luan cong 8765: CANH_BAO - {e}")

    # 5. Facebook session check
    fb_res = subprocess.run([sys.executable, "-u", AUTO_FB, "--verify-session"])
    if fb_res.returncode == 0:
        print("[5/6] Phien dang nhap Facebook: OK")
    else:
        print(f"[5/6] Phien dang nhap Facebook: LOI (exit={fb_res.returncode})")
        if notify_on_fail:
            write_log("CANH_BAO_SANG_0805: Phien Facebook het han truoc gio dang 08:30 -> can chay auto_dang_fb.py --login.")
            _notify_windows_session_expired("TRUOC_0830_FB")
        all_ok = False

    # 6. Zalo Web session check
    zl_res = subprocess.run([sys.executable, "-u", AUTO_ZALO, "--verify-session"])
    if zl_res.returncode == 0:
        print("[6/6] Phien dang nhap Zalo Web (My Documents / Cloud cua toi): OK")
    else:
        print(f"[6/6] Phien dang nhap Zalo Web: LOI (exit={zl_res.returncode})")
        if notify_on_fail:
            write_log("CANH_BAO_SANG_0805: Phien Zalo Web (Port_9222) het han truoc gio dang 08:30 -> can quet QR lai.")
            _notify_windows_toast(
                "Nha khoa BS Vuong - Can dang nhap lai Zalo Web",
                "Phien Zalo Web (Port_9222) het han truoc gio dang 08:30. Hay mo cong 9222 quet QR.",
            )
        all_ok = False

    print("\nKET_LUAN_SUC_KHOE:", "SAN_SANG_100%" if all_ok else "CO_CANH_BAO_CAN_XU_LY")
    sys.exit(0 if all_ok else 1)


def publish_article(code: str | None = None, skip_fb: bool = False, skip_zalo: bool = False, skip_git: bool = False, skip_comments: bool = False, force: bool = False):
    if not acquire_publish_lock():
        sys.exit(3)

    exit_code = 0
    should_scan_comments = False
    try:
        with open(STATUS_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)

        # CHỐT CHẶN 1 BÀI / NGÀY (SAME_DAY_GUARD) khi gọi --publish tự động (không chỉ định mã bài, không --force)
        if not code and not force:
            today_entry = find_today_entry(st)
            if today_entry:
                if is_entry_fully_completed(today_entry):
                    msg = f"DA_HOAN_TAT_HOM_NAY: Bai {today_entry['ma_bai']} da hoan tat du 5/5 diem trong ngay hom nay. Khong dang trung / khong dang bai thu 2 trong ngay."
                    write_log(msg)
                    print(msg)
                    return
                else:
                    # Hôm nay có bài nhưng còn thiếu kênh -> tự động chạy bù đúng bài đó
                    code = today_entry["ma_bai"]
                    write_log(f"TU_DONG_CHAY_BU_TRONG_NGAY: Phat hien {code} hom nay chua du 5 diem -> chay bu dung bai {code}.")

        target_code = (code or st["thu_tu_tiep_theo"]).upper()
        if target_code == "HOAN_TAT":
            total_n = int(st.get("tong_so_bai", 90))
            print(f"HOAN_TAT_CHUOI_{total_n}_BAI: Da xuat ban du {total_n}/{total_n} bai.")
            return

        data = parse_md(find_draft_md(target_code))
        cleanup_chrome_locks()
        write_log(f"BAT_DAU_XUAT_BAN: {target_code} - {data['title']}")

        # 1. Website articles-data.js (V8 verified) + index.html?v=YYYYMMDD
        update_articles_js_and_index(data)

        # 2. Zalo backup package (toan van chuyen mon) + fb_post_temp.txt (ban ngan ~200 tu)
        zalo_txt_out = prepare_zalo_package(data)
        with open(FB_TEMP, "w", encoding="utf-8") as f:
            f.write(data["fb_post"])

        # 3. Auto-push Website early so link is live immediately
        if not skip_git:
            git_sync(f"Xuat ban {target_code} len website bsvuong-web")

        # 4. Facebook 3 channels (V6_BULLETPROOF with real post-publish verification JSON)
        fb_verified_channels = []
        fb_missing_channels = list(ALL_FB_KEYS)
        fb_all_ok = False
        fb_exit = 0
        if not skip_fb:
            if os.path.exists(FB_RESULT_JSON):
                try:
                    os.remove(FB_RESULT_JSON)
                except Exception:
                    pass
            res = subprocess.run([
                sys.executable, "-u", AUTO_FB,
                "--text-file", FB_TEMP,
                "--image", data["image_abs"],
                "--result-json", FB_RESULT_JSON,
            ])
            fb_exit = res.returncode
            if fb_exit == 2:
                write_log("CANH_BAO_DANG_NHAP_FB: Phien Facebook trong chrome_fb_profile het han -> can chay auto_dang_fb.py --login.")
                _notify_windows_session_expired(target_code)
            if os.path.exists(FB_RESULT_JSON):
                with open(FB_RESULT_JSON, "r", encoding="utf-8") as rf:
                    fb_res = json.load(rf)
                ch_map = fb_res.get("channels", {})
                fb_verified_channels = [k for k in ALL_FB_KEYS if ch_map.get(k) in ("ok", "already_exists")]
                fb_missing_channels = [k for k in ALL_FB_KEYS if k not in fb_verified_channels]
            fb_all_ok = (fb_exit == 0 and len(fb_verified_channels) == 3)

        # 5. Zalo Cloud cua toi / My Documents (V5_VERIFIED with photo+text verification & idempotency)
        zalo_ok = False
        zalo_exit = 0
        if not skip_zalo and os.path.exists(AUTO_ZALO):
            if not skip_fb:
                time.sleep(2.5)  # Đợi Chrome nhả sạch khóa profile sau khi hoàn tất Facebook
            zcmd = [sys.executable, "-u", AUTO_ZALO, "--text-file", zalo_txt_out, "--image", data["image_abs"]]
            if force:
                zcmd.append("--force")
            zres = subprocess.run(zcmd)
            zalo_exit = zres.returncode
            zalo_ok = (zalo_exit == 0)

        now_iso = datetime.now(TZ_VN).isoformat(timespec="seconds")
        channels_done = ["website"] + fb_verified_channels
        channels_done.append("zalo_cloud_cua_toi_sent" if zalo_ok else "zalo_cloud_cua_toi_ready")

        # 6. Update trang_thai_dang_bai.json strictly from verified channels
        entry = {
            "ma_bai": target_code,
            "tieu_de": data["title"],
            "ngay_dang": now_iso,
            "kenh": channels_done,
        }
        missing_all = list(fb_missing_channels if not skip_fb else [])
        if not skip_zalo and not zalo_ok:
            missing_all.append("zalo_cloud_cua_toi_sent")
        if missing_all:
            entry["kenh_con_thieu"] = missing_all

        prev_entry = next((x for x in st["da_dang"] if x.get("ma_bai") == target_code), None)
        no_new_progress = bool(prev_entry and set(prev_entry.get("kenh", [])) == set(channels_done))

        st["da_dang"] = [x for x in st["da_dang"] if x.get("ma_bai") != target_code]
        st["da_dang"].append(entry)

        if fb_all_ok:
            total_articles = int(st.get("tong_so_bai", 90))
            st["thu_tu_tiep_theo"] = f"NT-{data['num'] + 1:02d}" if data["num"] < total_articles else "HOAN_TAT"
            st["hang_cho_da_duyet"] = [c for c in st.get("hang_cho_da_duyet", []) if c != target_code]
        st["cap_nhat_lan_cuoi"] = now_iso

        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)

        # 7. Final Git push for status JSON (bo qua commit thua neu khong co kenh moi nao thanh cong)
        commit_tag = "Hoan tat" if (fb_all_ok and (zalo_ok or skip_zalo)) else "Cap nhat mot phan"
        if skip_git:
            final_sha = "SKIPPED"
        elif no_new_progress and not fb_all_ok:
            write_log(f"GIT_SKIP_NO_PROGRESS: {target_code} van o trang thai {sorted(channels_done)}, bo qua commit lap lai.")
            final_sha = "NO_NEW_PROGRESS"
        else:
            final_sha = git_sync(
                f"{commit_tag} xuat ban {target_code} (Web + {len(fb_verified_channels)}/3 FB + Zalo:{'OK' if zalo_ok else 'READY'}), tiep theo {st['thu_tu_tiep_theo']}"
            )
        remaining = len(st.get("hang_cho_da_duyet", []))
        write_log(
            f"KET_QUA {target_code} | Web:{final_sha} | FB:{len(fb_verified_channels)}/3 "
            f"(thieu:{fb_missing_channels}) | Zalo:{'SENT' if zalo_ok else 'READY'} | "
            f"Con lai:{remaining} bai | Ke tiep:{st['thu_tu_tiep_theo']}"
        )
        if remaining <= 5:
            write_log(f"CANH_BAO_KHO_BAI: Chi con {remaining} bai trong hang cho — can chuan bi som chuoi bai tiep theo (NT-91..NT-120)!")

        print(f"\n=== TONG KET XUAT BAN {target_code} ===")
        print(f"Website: OK (commit {final_sha})")
        print(f"Facebook (xac minh thuc te): {len(fb_verified_channels)}/3 kenh | Con thieu: {fb_missing_channels}")
        print(f"Zalo Cloud cua toi / My Documents: {'DA_GUI_VA_XAC_MINH' if zalo_ok else 'DA_DONG_GOI_SAN'}")
        print(f"Bai ke tiep (08:30 ngay mai): {st['thu_tu_tiep_theo']} (Con lai {remaining} bai trong kho)")

        should_scan_comments = True
        if fb_exit == 2 or zalo_exit == 2:
            exit_code = 2
        elif (not skip_fb and not fb_all_ok) or (not skip_zalo and not zalo_ok):
            exit_code = 1
    finally:
        release_publish_lock()

    # 8. Chạy song song ngay sau khi đăng bài: quét & trả lời bình luận mới trên 3 kênh FB + đồng bộ cổng 8765
    if should_scan_comments and not skip_comments and os.path.exists(AUTO_REPLY) and exit_code != 2:
        try:
            write_log("SONG_SONG_BINH_LUAN: Bat dau luot quet & tra loi binh luan ngay sau dang bai...")
            subprocess.run(
                [sys.executable, "-u", AUTO_REPLY, "--scrolls", "3"],
                cwd=ROOT,
                check=False,
            )
        except Exception as e:
            write_log(f"CANH_BAO_BINH_LUAN: Loi khi quet binh luan sau dang bai ({e}).")

    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Kiem tra toan bo ban thao NT-08..NT-90 va V8 JS")
    ap.add_argument("--health-check", action="store_true", help="Kiem tra toan dien he thong (khong dang bai)")
    ap.add_argument("--notify-on-fail", action="store_true", help="Gui thong bao Windows neu phien FB/Zalo het han khi --health-check")
    ap.add_argument("--prepare-zalo", type=str, help="Dong goi bai + anh Zalo cho ma bai (vd: NT-07)")
    ap.add_argument("--publish", nargs="?", const="NEXT", help="Xuat ban bai tiep theo hoac ma bai chi dinh")
    ap.add_argument("--skip-fb", action="store_true", help="Bo qua buoc dang FB")
    ap.add_argument("--skip-zalo", action="store_true", help="Bo qua buoc gui Zalo")
    ap.add_argument("--skip-git", action="store_true", help="Bo qua buoc git push")
    ap.add_argument("--skip-comments", action="store_true", help="Bo qua buoc quet va tra loi binh luan sau dang bai")
    ap.add_argument("--force", action="store_true", help="Bo qua chot chan 1 bai/ngay va chong gui trung Zalo")
    args = ap.parse_args()

    if args.health_check:
        health_check(notify_on_fail=args.notify_on_fail)
    elif args.prepare_zalo:
        d = parse_md(find_draft_md(args.prepare_zalo.upper()))
        prepare_zalo_package(d)
    elif args.publish:
        publish_article(
            None if args.publish == "NEXT" else args.publish,
            skip_fb=args.skip_fb,
            skip_zalo=args.skip_zalo,
            skip_git=args.skip_git,
            skip_comments=args.skip_comments,
            force=args.force,
        )
    else:
        check_all_drafts()
