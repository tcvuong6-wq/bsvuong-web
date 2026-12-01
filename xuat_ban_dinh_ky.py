#!/usr/bin/env python3
"""
Công cụ xuất bản 1 chạm chuẩn MID cho dự án D:\bsvuong-web (Chuỗi 30 bài NT-01..NT-30).
Tính năng (V2_VERIFIED):
- `--check`: Kiểm tra sẵn sàng toàn bộ chuỗi NT-08..NT-30 (tệp .md, .jpg, bài Facebook/Zalo) và kiểm tra cấu trúc articles-data.js.
- `--publish [NT-XX]`: Tự động xuất bản trọn gói bài kế tiếp (hoặc bài chỉ định) với khóa chống chạy chồng chéo:
  1. Cập nhật đủ 3 nơi trong assets/js/articles-data.js: ARTICLE_DATA, FEATURED_ARTICLE_IDS, ARTICLE_CARD_META (chống trùng lặp) + cập nhật `?v=YYYYMMDD` trong index.html + xác minh tính toàn vẹn file JS.
  2. Đóng gói sẵn cho Zalo tại ban_nhap/noi_nha/zalo_hom_nay/ và tự động gửi nội dung + ảnh vào 'Cloud của tôi / My Documents' qua auto_gui_zalo.py.
  3. Tự động đăng bài + ảnh lên đủ 3 kênh Facebook cố định (61584067525360, 61594599253941, 61573412887310) qua auto_dang_fb.py V5 (có xử lý pop-up 'Thêm nút Gọi ngay -> Lúc khác' và xác minh thực tế sau khi tải lại trang).
  4. Cập nhật trang_thai_dang_bai.json dựa trên kết quả XÁC MINH THỰC TẾ từng kênh; chỉ chuyển thu_tu_tiep_theo sang mã bài kế tiếp khi đạt ĐỦ 3/3 kênh Facebook đã xác minh.
  5. Tự động git commit + pull --rebase --autostash + git push origin main lên GitHub Pages.
- `--prepare-zalo [NT-XX]`: Đóng gói riêng bài viết + ảnh vào ban_nhap/noi_nha/zalo_hom_nay/.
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
from datetime import datetime, timedelta, timezone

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


def acquire_publish_lock() -> bool:
    if os.path.exists(LOCK_FILE):
        try:
            with open(LOCK_FILE, "r", encoding="utf-8") as f:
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
        p = re.sub(r"`([^`]+)`", r"\1", p)
        p = re.sub(r"^- ", "• ", p, flags=re.M)
        lines_out = []
        for ln in p.splitlines():
            s = ln.strip()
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
    category = "noi-nha" if num <= 18 else ("nha-chu" if num <= 22 else "du-phong")
    meta_map = {
        "noi-nha": "NỘI NHA BẢO TỒN MID",
        "nha-chu": "NHA CHU & BỆNH LÝ NỀN",
        "du-phong": "NHA KHOA DỰ PHÒNG MID",
    }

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
    }


def verify_articles_js_integrity(slug: str | None = None):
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


def prepare_zalo_package(data: dict) -> str:
    os.makedirs(ZALO_DIR, exist_ok=True)
    txt_out = os.path.join(ZALO_DIR, f"{data['code']}_noi_dung_zalo.txt")
    img_out = os.path.join(ZALO_DIR, os.path.basename(data["image_abs"]))
    html_out = os.path.join(ZALO_DIR, "dang_zalo_nhanh.html")

    with open(txt_out, "w", encoding="utf-8") as f:
        f.write(data["fb_post"] + "\n")
    if os.path.exists(data["image_abs"]):
        shutil.copy2(data["image_abs"], img_out)

    escaped_text = html_lib.escape(data["fb_post"])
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
  textarea {{ width:100%; min-height:260px; font:15.5px/1.6 'Segoe UI',Arial,sans-serif; padding:14px; border-radius:12px; border:1.5px solid #b8d0de; box-sizing:border-box; }}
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

    print(f"DA DONG GOI ZALO: {ZALO_DIR} ({data['code']})")
    return html_out


def update_articles_js_and_index(data: dict):
    with open(ARTICLES_JS, "r", encoding="utf-8") as f:
        js = f.read()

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

    verify_articles_js_integrity(slug)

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
    print(f"DA CAP NHAT & XAC MINH WEBSITE (articles-data.js + index.html?v={today_v}) cho {data['code']} ({slug})")


def git_sync(commit_msg: str) -> str:
    subprocess.run(
        ["git", "-C", ROOT, "add", "index.html", "assets/js/articles-data.js", "ban_nhap/noi_nha/trang_thai_dang_bai.json", "images/"],
        check=False,
    )
    diff = subprocess.run(["git", "-C", ROOT, "diff", "--cached", "--quiet"])
    if diff.returncode != 0:
        subprocess.run(["git", "-C", ROOT, "commit", "-m", commit_msg], check=True)
    subprocess.run(["git", "-C", ROOT, "pull", "--rebase", "--autostash", "origin", "main"], check=False)
    subprocess.run(["git", "-C", ROOT, "push", "origin", "main"], check=True)
    sha = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], text=True).strip()
    write_log(f"GIT_SYNC_OK: {sha} ({commit_msg})")
    return sha


def check_all_drafts():
    print("=== KIEM TRA TOAN BO CHUOI NT-08 DEN NT-30 (23 BAI) ===")
    verify_articles_js_integrity()
    ok = 0
    for i in range(8, 31):
        code = f"NT-{i:02d}"
        try:
            d = parse_md(find_draft_md(code))
            img_ok = os.path.exists(d["image_abs"])
            fb_ok = len(d["fb_post"]) > 80
            print(f"{code} | IMG:{'OK' if img_ok else 'THIEU'} ({d['image_rel']}) | FB/Zalo:{len(d['fb_post'])} ky tu | Parts:{len(d['parts'])}")
            if img_ok and fb_ok:
                ok += 1
        except Exception as e:
            print(f"{code} | LOI: {e}")
    print(f"TONG KET SAN SANG: {ok}/23 bai (NT-08..NT-30) | articles-data.js: OK")


def publish_article(code: str | None = None, skip_fb: bool = False, skip_zalo: bool = False, skip_git: bool = False):
    if not acquire_publish_lock():
        sys.exit(3)

    try:
        with open(STATUS_FILE, "r", encoding="utf-8") as f:
            st = json.load(f)

        target_code = (code or st["thu_tu_tiep_theo"]).upper()
        if target_code == "HOAN_TAT":
            print("HOAN_TAT_CHUOI_30_BAI: Da xuat ban du 30/30 bai.")
            return

        data = parse_md(find_draft_md(target_code))
        cleanup_chrome_locks()
        write_log(f"BAT_DAU_XUAT_BAN: {target_code} - {data['title']}")

        # 1. Website articles-data.js + index.html
        update_articles_js_and_index(data)

        # 2. Zalo backup package + fb_post_temp.txt
        prepare_zalo_package(data)
        with open(FB_TEMP, "w", encoding="utf-8") as f:
            f.write(data["fb_post"])

        # 3. Auto-push Website early so link is live immediately
        if not skip_git:
            git_sync(f"Xuat ban {target_code} len website bsvuong-web")

        # 4. Facebook 3 channels (with real post-publish verification JSON)
        fb_verified_channels = []
        fb_missing_channels = list(ALL_FB_KEYS)
        fb_all_ok = False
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
            if os.path.exists(FB_RESULT_JSON):
                with open(FB_RESULT_JSON, "r", encoding="utf-8") as rf:
                    fb_res = json.load(rf)
                ch_map = fb_res.get("channels", {})
                fb_verified_channels = [k for k in ALL_FB_KEYS if ch_map.get(k) in ("ok", "already_exists")]
                fb_missing_channels = [k for k in ALL_FB_KEYS if k not in fb_verified_channels]
            fb_all_ok = (res.returncode == 0 and len(fb_verified_channels) == 3)

        # 5. Zalo Cloud cua toi / My Documents
        zalo_ok = False
        if not skip_zalo and os.path.exists(AUTO_ZALO):
            zres = subprocess.run([sys.executable, "-u", AUTO_ZALO, "--text-file", FB_TEMP, "--image", data["image_abs"]])
            zalo_ok = (zres.returncode == 0)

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
        if fb_missing_channels and not skip_fb:
            entry["kenh_con_thieu"] = fb_missing_channels

        st["da_dang"] = [x for x in st["da_dang"] if x.get("ma_bai") != target_code]
        st["da_dang"].append(entry)

        if fb_all_ok:
            st["thu_tu_tiep_theo"] = f"NT-{data['num'] + 1:02d}" if data["num"] < 30 else "HOAN_TAT"
            st["hang_cho_da_duyet"] = [c for c in st.get("hang_cho_da_duyet", []) if c != target_code]
        st["cap_nhat_lan_cuoi"] = now_iso

        with open(STATUS_FILE, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)

        # 7. Final Git push for status JSON
        commit_tag = "Hoan tat" if fb_all_ok else "Cap nhat mot phan"
        final_sha = git_sync(
            f"{commit_tag} xuat ban {target_code} (Web + {len(fb_verified_channels)}/3 FB + Zalo), tiep theo {st['thu_tu_tiep_theo']}"
        ) if not skip_git else "SKIPPED"
        remaining = len(st.get("hang_cho_da_duyet", []))
        write_log(
            f"KET_QUA {target_code} | Web:{final_sha} | FB:{len(fb_verified_channels)}/3 "
            f"(thieu:{fb_missing_channels}) | Zalo:{'SENT' if zalo_ok else 'READY'} | "
            f"Con lai:{remaining} bai | Ke tiep:{st['thu_tu_tiep_theo']}"
        )
        if remaining <= 5:
            write_log(f"CANH_BAO_KHO_BAI: Chi con {remaining} bai trong hang cho — can chuan bi som chuoi bai tiep theo (NT-31..NT-45)!")

        print(f"\n=== TONG KET XUAT BAN {target_code} ===")
        print(f"Website: OK (commit {final_sha})")
        print(f"Facebook (xac minh thuc te): {len(fb_verified_channels)}/3 kenh | Con thieu: {fb_missing_channels}")
        print(f"Zalo Cloud cua toi / My Documents: {'DA_GUI_VA_XAC_MINH' if zalo_ok else 'DA_DONG_GOI_SAN'}")
        print(f"Bai ke tiep (08:30 ngay mai): {st['thu_tu_tiep_theo']} (Con lai {remaining} bai trong kho)")

        if not skip_fb and not fb_all_ok:
            sys.exit(1)
    finally:
        release_publish_lock()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Kiem tra toan bo ban thao NT-08..NT-30")
    ap.add_argument("--prepare-zalo", type=str, help="Dong goi bai + anh Zalo cho ma bai (vd: NT-07)")
    ap.add_argument("--publish", nargs="?", const="NEXT", help="Xuat ban bai tiep theo hoac ma bai chi dinh")
    ap.add_argument("--skip-fb", action="store_true", help="Bo qua buoc dang FB")
    ap.add_argument("--skip-zalo", action="store_true", help="Bo qua buoc gui Zalo")
    ap.add_argument("--skip-git", action="store_true", help="Bo qua buoc git push")
    args = ap.parse_args()

    if args.prepare_zalo:
        d = parse_md(find_draft_md(args.prepare_zalo.upper()))
        prepare_zalo_package(d)
    elif args.publish:
        publish_article(
            None if args.publish == "NEXT" else args.publish,
            skip_fb=args.skip_fb,
            skip_zalo=args.skip_zalo,
            skip_git=args.skip_git,
        )
    else:
        check_all_drafts()
