#!/usr/bin/env python3
"""
Công cụ xuất bản 1 chạm chuẩn MID cho dự án D:\bsvuong-web (Chuỗi 30 bài NT-01..NT-30).
Tính năng:
- `--check`: Kiểm tra sẵn sàng toàn bộ chuỗi NT-08..NT-30 (tệp .md, .jpg, bài Facebook/Zalo).
- `--publish [NT-XX]`: Tự động xuất bản bài kế tiếp (hoặc bài chỉ định):
  1. Cập nhật đủ 3 nơi trong assets/js/articles-data.js: ARTICLE_DATA, FEATURED_ARTICLE_IDS, ARTICLE_CARD_META.
  2. Chuẩn hóa ảnh (.jpg) và xuất gói sẵn sàng cho Zalo tại ban_nhap/noi_nha/zalo_hom_nay/ (gồm file ảnh .jpg + file nội dung .txt + trang copy nhanh 1 chạm).
  3. Đăng tự động lên đủ 3 kênh Facebook cố định qua auto_dang_fb.py.
  4. Cập nhật trang_thai_dang_bai.json chuyển sang mã bài kế tiếp và đẩy Git lên origin main.
- `--prepare-zalo [NT-XX]`: Đóng gói riêng bài viết + ảnh vào ban_nhap/noi_nha/zalo_hom_nay/ để gửi Cloud của tôi / đăng Nhật ký Zalo.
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
from datetime import datetime, timezone, timedelta

sys.stdout.reconfigure(encoding="utf-8")

ROOT = r"D:\bsvuong-web"
DRAFT_DIR = os.path.join(ROOT, "ban_nhap", "noi_nha")
ZALO_DIR = os.path.join(DRAFT_DIR, "zalo_hom_nay")
IMG_DIR = os.path.join(ROOT, "images")
STATUS_FILE = os.path.join(DRAFT_DIR, "trang_thai_dang_bai.json")
ARTICLES_JS = os.path.join(ROOT, "assets", "js", "articles-data.js")
FB_TEMP = os.path.join(DRAFT_DIR, "fb_post_temp.txt")
AUTO_FB = os.path.join(ROOT, "auto_dang_fb.py")
AUTO_ZALO = os.path.join(ROOT, "auto_gui_zalo.py")

TZ_VN = timezone(timedelta(hours=7))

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
        clean_parts.append(p.strip())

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

def prepare_zalo_package(data: dict) -> str:
    os.makedirs(ZALO_DIR, exist_ok=True)
    txt_out = os.path.join(ZALO_DIR, f"{data['code']}_noi_dung_zalo.txt")
    img_out = os.path.join(ZALO_DIR, os.path.basename(data["image_abs"]))
    html_out = os.path.join(ZALO_DIR, "dang_zalo_nhanh.html")

    with open(txt_out, "w", encoding="utf-8") as f:
        f.write(data["fb_post"] + "\n")
    if os.path.exists(data["image_abs"]):
        shutil.copy2(data["image_abs"], img_out)

    # Create a 1-click copy helper HTML page for Zalo PC -> Cloud cua toi / Mobile Zalo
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
    <strong>Hướng dẫn 10 giây:</strong> Zalo PC và Zalo Web không có nút đăng Nhật ký trang cá nhân. Bác chỉ cần bấm <strong>Sao chép nội dung</strong> bên dưới, thả ảnh + dán chữ vào mục <strong>Cloud của tôi</strong> trên Zalo PC → mở Zalo trên điện thoại → chọn <strong>Đăng lên Nhật ký</strong>.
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

def update_articles_js(data: dict):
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

    if f'"{slug}"' not in js.split("const FEATURED_ARTICLE_IDS = [")[1].split("];")[0]:
        js = js.replace("const FEATURED_ARTICLE_IDS = [", f'const FEATURED_ARTICLE_IDS = ["{slug}", ', 1)

    if f'"{slug}": {{' not in js.split("const ARTICLE_CARD_META = {")[1]:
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
    print(f"DA CAP NHAT articles-data.js cho {data['code']} ({slug})")

def check_all_drafts():
    print("=== KIEM TRA TOAN BO CHUOI NT-08 DEN NT-30 (23 BAI) ===")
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
    print(f"TONG KET SAN SANG: {ok}/23 bai (NT-08..NT-30)")

def publish_article(code: str | None = None, skip_fb: bool = False):
    with open(STATUS_FILE, "r", encoding="utf-8") as f:
        st = json.load(f)
    target_code = (code or st["thu_tu_tiep_theo"]).upper()
    data = parse_md(find_draft_md(target_code))

    # 1. Website articles-data.js
    update_articles_js(data)

    # 2. Zalo ready package
    prepare_zalo_package(data)

    # 3. Facebook 3 channels
    with open(FB_TEMP, "w", encoding="utf-8") as f:
        f.write(data["fb_post"])

    fb_ok = False
    if not skip_fb:
        res = subprocess.run([sys.executable, "-u", AUTO_FB, "--text-file", FB_TEMP, "--image", data["image_abs"]])
        fb_ok = (res.returncode == 0)

    # 4. Zalo Cloud cua toi (auto-send text + image if QR session is active)
    zalo_ok = False
    if os.path.exists(AUTO_ZALO):
        zres = subprocess.run([sys.executable, "-u", AUTO_ZALO, "--text-file", FB_TEMP, "--image", data["image_abs"]])
        zalo_ok = (zres.returncode == 0)

    now_iso = datetime.now(TZ_VN).isoformat(timespec="seconds")
    channels_done = ["website", "zalo_cloud_cua_toi_sent" if zalo_ok else "zalo_cloud_cua_toi_ready"]
    if fb_ok:
        channels_done.extend(["facebook_61584067525360", "facebook_61594599253941", "facebook_61573412887310"])

    # Update status JSON
    st["da_dang"] = [x for x in st["da_dang"] if x.get("ma_bai") != target_code]
    st["da_dang"].append({
        "ma_bai": target_code,
        "tieu_de": data["title"],
        "ngay_dang": now_iso,
        "kenh": channels_done,
    })
    if fb_ok and data["num"] < 30:
        next_code = f"NT-{data['num'] + 1:02d}"
        st["thu_tu_tiep_theo"] = next_code
        st["hang_cho_da_duyet"] = [c for c in st.get("hang_cho_da_duyet", []) if c != target_code]
    st["cap_nhat_lan_cuoi"] = now_iso

    with open(STATUS_FILE, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
    print(f"HOAN TAT {target_code} | FB_OK={fb_ok} | TIEP THEO={st['thu_tu_tiep_theo']}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="Kiem tra toan bo ban thao NT-08..NT-30")
    ap.add_argument("--prepare-zalo", type=str, help="Dong goi bai + anh Zalo cho ma bai (vd: NT-07)")
    ap.add_argument("--publish", nargs="?", const="NEXT", help="Xuat ban bai tiep theo hoac ma bai chi dinh")
    ap.add_argument("--skip-fb", action="store_true", help="Chi cap nhat web + goi Zalo, bo qua FB")
    args = ap.parse_args()

    if args.prepare_zalo:
        d = parse_md(find_draft_md(args.prepare_zalo.upper()))
        prepare_zalo_package(d)
    elif args.publish:
        publish_article(None if args.publish == "NEXT" else args.publish, skip_fb=args.skip_fb)
    else:
        check_all_drafts()
