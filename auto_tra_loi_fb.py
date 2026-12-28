#!/usr/bin/env python3
# V1_GOLDEN_HOUR_AUTO_REPLY
r"""
Tự động quét và trả lời bình luận bạn đọc trên cả 3 kênh Facebook cố định của Nha khoa BS Trịnh Công Vương,
đồng bộ thời gian thực với ứng dụng quản lý bình luận cổng 8765 (D:\bsvuong-comment-app\data\comments.json).

Đặc điểm vận hành an toàn:
1. Dùng chung phiên đăng nhập chuẩn tại D:\bsvuong-web\chrome_fb_profile (chạy ẩn headless=True để không làm phiền màn hình).
2. Tự nhường khóa publish.lock nếu hệ thống đang đăng bài 08:30 (tuyệt đối không xung đột Chrome profile).
3. Dùng chung 1 nguồn văn phong duy nhất từ D:\bsvuong-comment-app\server.py (suggest_reply) và style_mau_bsvuong.md:
   - Cỏ May (vợ BS Vương): chỉ trả lời ngắn gọn "Cảm ơn em nhiều."
   - Khen ngợi / thả tim / cảm ơn: ấm áp, mộc mạc chuẩn văn phong BS Vương.
   - Hỏi kiến thức nha khoa: chuẩn triết lý MID, kèm lưu ý tham khảo và số 0912 343 858.
   - Hỏi thuốc / kê đơn: tuyệt đối không kê đơn qua mạng.
   - Cảnh báo đỏ (cấp cứu): phản hồi khẩn cấp ngay khuyên đi khám/cấp cứu trực tiếp + đánh dấu ưu tiên cao trong 8765.
4. Chống trả lời trùng 2 lớp (kiểm tra phản hồi thực tế ngay trên Facebook DOM + đối chiếu comments.json).
5. Hỗ trợ lịch Giờ Vàng (10 phút/lần trong 1 giờ đầu sau đăng bài 08:30 -> 09:30) và định kỳ cả ngày.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\bsvuong-web")
COMMENT_APP_DIR = Path(r"D:\bsvuong-comment-app")
DRAFT_DIR = ROOT / "ban_nhap" / "noi_nha"
PUBLISH_LOCK = DRAFT_DIR / "publish.lock"
REPLY_LOCK = DRAFT_DIR / "comment_reply.lock"
LOG_FILE = DRAFT_DIR / "nhat_ky_van_hanh.log"
PROFILE_DIR = str(ROOT / "chrome_fb_profile")

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(COMMENT_APP_DIR))

from playwright.sync_api import sync_playwright  # noqa: E402
import auto_dang_fb as fb_pub  # noqa: E402
import server as comment_srv  # noqa: E402

TZ_VN = timezone(timedelta(hours=7))

CHANNELS = [
    ("61584067525360", "Trịnh Công Vương", "https://www.facebook.com/profile.php?id=61584067525360"),
    ("61594599253941", "Chia sẻ kiến thức Cuộc sống", "https://www.facebook.com/profile.php?id=61594599253941"),
    ("61573412887310", "Nha sĩ Vương - Chia sẻ sức khỏe răng miệng", "https://www.facebook.com/profile.php?id=61573412887310"),
]

OWN_NAMES_NORM = {
    "trinh cong vuong",
    "chia se kien thuc cuoc song",
    "nha si vuong chia se suc khoe rang mieng",
    "nha si vuong",
}


def write_log(msg: str) -> None:
    ts = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [AUTO_REPLY] {msg}"
    print(line, flush=True)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def norm_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    s = "".join(c for c in nfkd if not unicodedata.combining(c))
    s = s.replace("đ", "d").replace("Đ", "D").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def is_own_author(name: str) -> bool:
    n = norm_text(name)
    if not n:
        return True
    return any(own == n or own in n or n in own for own in OWN_NAMES_NORM)


def is_pid_alive(pid: int) -> bool:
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


def wait_for_publish_lock(max_wait_sec: int = 90) -> bool:
    deadline = time.time() + max_wait_sec
    while PUBLISH_LOCK.exists():
        still_locked = False
        try:
            info = json.loads(PUBLISH_LOCK.read_text(encoding="utf-8-sig"))
            pid = int(info.get("pid", 0))
            if pid and is_pid_alive(pid):
                still_locked = True
        except Exception:
            try:
                if (time.time() - PUBLISH_LOCK.stat().st_mtime) < 900:
                    still_locked = True
            except Exception:
                still_locked = False
        if not still_locked:
            break
        if time.time() >= deadline:
            write_log("BO_QUA: Tien trinh dang bai (publish.lock) van dang chay qua 90s. Se quet lai luot sau.")
            return False
        time.sleep(5)
    return True


def acquire_reply_lock() -> bool:
    if REPLY_LOCK.exists():
        try:
            info = json.loads(REPLY_LOCK.read_text(encoding="utf-8-sig"))
            old_pid = int(info.get("pid", 0))
            if old_pid and old_pid != os.getpid() and is_pid_alive(old_pid):
                write_log(f"CHONG_CHONG_CHEO: Dang co tien trinh tra loi binh luan khac chay (PID={old_pid}). Dung an toan.")
                return False
        except Exception:
            pass
    REPLY_LOCK.parent.mkdir(parents=True, exist_ok=True)
    REPLY_LOCK.write_text(
        json.dumps({"pid": os.getpid(), "started_at": datetime.now(TZ_VN).isoformat(timespec="seconds")}),
        encoding="utf-8",
    )
    return True


def release_reply_lock() -> None:
    try:
        if REPLY_LOCK.exists():
            REPLY_LOCK.unlink()
    except Exception:
        pass


def canonical_post_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url)
        if "permalink.php" in parsed.path:
            qs = parse_qs(parsed.query)
            sfbid = (qs.get("story_fbid") or [""])[0]
            pid = (qs.get("id") or [""])[0]
            if sfbid and pid:
                return f"https://www.facebook.com/permalink.php?story_fbid={sfbid}&id={pid}"
        if "/photo/" in parsed.path:
            qs = parse_qs(parsed.query)
            fbid = (qs.get("fbid") or [""])[0]
            if fbid:
                return f"https://www.facebook.com/photo/?fbid={fbid}"
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
    except Exception:
        return url.split("?")[0]


def make_comment_key(page_id: str, post_url: str, author: str, text: str) -> str:
    raw = f"{page_id}|{canonical_post_url(post_url)}|{norm_text(author)}|{(text or '').strip()[:80]}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def is_already_recorded(data: dict, page_id: str, post_url: str, post_title: str, author: str, text: str) -> bool:
    c_url = canonical_post_url(post_url)
    n_author = norm_text(author)
    n_title = norm_text(post_title)[:45]
    raw_text = (text or "").strip()
    n_text = norm_text(text)

    for item in data.get("comments", []):
        if item.get("status") not in ("sent", "ignored"):
            continue
        if item.get("page_id") != page_id:
            continue
        if norm_text(item.get("author", "")) != n_author:
            continue

        item_url = canonical_post_url(item.get("post_url", ""))
        item_title = norm_text(item.get("post_title", ""))[:45]
        same_post = (c_url and item_url and c_url == item_url) or (n_title and item_title and (n_title in item_title or item_title in n_title))
        if not same_post:
            continue

        item_raw = (item.get("text") or "").strip()
        item_norm = norm_text(item_raw)
        if (n_text and n_text == item_norm) or (raw_text == item_raw):
            return True
    return False


def launch_chrome_context(playwright, headless: bool = True):
    last_err = None
    for attempt in range(1, 4):
        fb_pub.cleanup_profile_locks()
        try:
            args = [
                "--disable-notifications",
                "--profile-directory=Default",
                "--window-size=1280,1000",
                "--disable-blink-features=AutomationControlled",
            ]
            if not headless:
                args.append("--start-maximized")
            return playwright.chromium.launch_persistent_context(
                user_data_dir=PROFILE_DIR,
                channel="chrome",
                headless=headless,
                user_agent=fb_pub.get_chrome_user_agent(),
                ignore_default_args=["--enable-automation"],
                args=args,
            )
        except Exception as e:
            last_err = e
            write_log(f"CANH_BAO: Khoi chay Chrome lan {attempt}/3 that bai ({e}). Dang thu lai...")
            time.sleep(2.5)
    raise last_err


def collect_candidate_posts(page, max_scrolls: int = 4, always_check_top: int = 2) -> list[dict]:
    """Quét dòng thời gian kênh để lấy danh sách các bài mới nhất & bài có bình luận."""
    for step in range(max_scrolls):
        try:
            page.evaluate(f"window.scrollTo(0, {step * 1400})")
        except Exception:
            pass
        page.wait_for_timeout(1500 if step > 0 else 1000)

    posts = page.evaluate(
        r"""() => {
            const seen = new Set();
            const out = [];
            const cards = document.querySelectorAll('[aria-posinset], div[role="article"]');
            cards.forEach((art) => {
                const label = art.getAttribute('aria-label') || '';
                if (/^(Bình luận|Phản hồi|Comment|Reply)/i.test(label)) return;
                const txt = (art.innerText || '').trim();
                if (txt.length < 25) return;

                // Thu thập liên kết bài viết (ưu tiên permalink/posts/pfbid, fallback photo/?fbid=)
                const allLinks = Array.from(art.querySelectorAll('a[href]')).map(a => a.href);
                const permLinks = allLinks.filter(h => /permalink\.php\?story_fbid=|\/posts\/|pfbid/i.test(h) && !/comment_id=/i.test(h));
                const photoLinks = allLinks.filter(h => /\/photo\/\?fbid=/i.test(h) && !/comment_id=/i.test(h));
                const url = permLinks[0] || photoLinks[0] || '';
                if (!url) return;

                const key = url.split('&__cft__')[0].split('&__tn__')[0];
                if (seen.has(key)) return;
                seen.add(key);

                const m = txt.match(/(\d+)\s+(bình luận|comments?)/i);
                const commentCount = m ? parseInt(m[1], 10) : 0;
                const hasInlineComment = !!art.querySelector('div[role="article"][aria-label^="Bình luận"], div[role="article"][aria-label^="Comment"]');
                const hasCommentHint = commentCount > 0 || hasInlineComment || /Xem thêm bình luận|View more comments/i.test(txt);

                const lines = txt.split('\n').map(s => s.trim()).filter(s => s.length > 8);
                let title = lines.find(l => l.length >= 16 && !/^(Nha sĩ Vương|Trịnh Công Vương|Chia sẻ kiến thức|Nội dung AI|Quảng bá|Thích|Bình luận|Chia sẻ|Xem thông tin|Tất cả cảm xúc)/i.test(l)) || lines[0] || 'Bài viết Facebook';
                title = title.slice(0, 140);

                out.push({
                    url: key,
                    title: title,
                    commentCount: commentCount,
                    hasCommentHint: hasCommentHint,
                    order: out.length
                });
            });
            return out;
        }"""
    )

    selected = []
    for p in posts:
        if p.get("hasCommentHint") or p.get("order", 99) < always_check_top:
            selected.append(p)
    return selected[:8]


def switch_comment_filter_to_all(page) -> None:
    try:
        filt = page.locator(
            "div[role='button']:has-text('Phù hợp nhất'), "
            "div[role='button']:has-text('Most relevant')"
        ).first
        if filt.count() > 0 and filt.is_visible():
            filt.click()
            page.wait_for_timeout(1200)
            all_opt = page.locator(
                "div[role='menuitem']:has-text('Tất cả bình luận'), "
                "div[role='menuitem']:has-text('All comments')"
            ).first
            if all_opt.count() > 0 and all_opt.is_visible():
                all_opt.click()
                page.wait_for_timeout(2200)
    except Exception:
        pass


def expand_replies_and_comments(page) -> None:
    for _ in range(3):
        clicked = False
        for sel in (
            "div[role='button']:has-text('Xem thêm bình luận')",
            "div[role='button']:has-text('View more comments')",
            "div[role='button']:has-text('phản hồi')",
            "div[role='button']:has-text('repl')",
        ):
            try:
                btns = page.locator(sel)
                cnt = min(btns.count(), 4)
                for i in range(cnt):
                    b = btns.nth(i)
                    if b.is_visible():
                        b.click()
                        page.wait_for_timeout(900)
                        clicked = True
            except Exception:
                pass
        if not clicked:
            break


def parse_comments_on_post(page) -> dict:
    """Đọc toàn bộ bình luận gốc và các phản hồi hiện có trên trang bài viết."""
    return page.evaluate(
        r"""() => {
            function extractTextWithEmoji(el) {
                if (!el) return '';
                const parts = [];
                const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
                let node;
                while ((node = walker.nextNode())) {
                    if (node.nodeType === Node.TEXT_NODE) {
                        const t = node.textContent || '';
                        if (t.trim()) parts.push(t);
                    } else if (node.tagName === 'IMG') {
                        const alt = (node.getAttribute('alt') || '').trim();
                        if (alt && !/^Ảnh đại diện|profile photo/i.test(alt)) {
                            parts.push(alt);
                        }
                    }
                }
                return parts.join(' ').replace(/\s+/g, ' ').trim();
            }

            const topComments = [];
            const replies = [];
            const seenKeys = new Set();

            const articles = Array.from(document.querySelectorAll('div[role="article"]'));
            articles.forEach((art, domIdx) => {
                const rect = art.getBoundingClientRect();
                if (rect.width === 0 || rect.height === 0) return;

                const label = (art.getAttribute('aria-label') || '').trim();
                if (!label) return;

                // Phản hồi (Reply)
                let mReply = label.match(/^Phản hồi bình luận của (.+?) dưới tên (.+?) vào (.+)$/i);
                if (!mReply) {
                    const enReply = label.match(/^Reply by (.+?) to (.+?)'s comment (.+)$/i);
                    if (enReply) mReply = [enReply[0], enReply[2], enReply[1], enReply[3]];
                }
                if (mReply) {
                    replies.push({
                        targetAuthor: mReply[1].trim(),
                        replier: mReply[2].trim(),
                        timeText: mReply[3].trim(),
                        domIdx: domIdx
                    });
                    return;
                }

                // Bình luận gốc (Top-level comment)
                let mCom = label.match(/^Bình luận dưới tên (.+?) vào (.+)$/i);
                if (!mCom) mCom = label.match(/^Comment by (.+?) (.+)$/i);
                if (!mCom) return;

                const author = mCom[1].trim();
                const timeText = mCom[2].trim();

                // Lấy nội dung từ các khối dir="auto" bên trong comment, bỏ qua dòng tên tác giả
                const dirAutos = Array.from(art.querySelectorAll('div[dir="auto"]'));
                const bodyChunks = [];
                for (const d of dirAutos) {
                    const t = extractTextWithEmoji(d);
                    if (!t) continue;
                    if (t.toLowerCase() === author.toLowerCase()) continue;
                    if (/^(Tác giả|Author|Người hâm mộ cứng|Top fan)$/i.test(t)) continue;
                    bodyChunks.push(t);
                }

                let text = bodyChunks.join(' ').trim();
                if (!text) {
                    // Fallback sticker hoặc ảnh đính kèm trong bình luận
                    const imgs = Array.from(art.querySelectorAll('img[alt]'))
                        .map(i => (i.getAttribute('alt') || '').trim())
                        .filter(a => a && a.toLowerCase() !== author.toLowerCase() && !/^Ảnh đại diện/i.test(a));
                    if (imgs.length) {
                        text = imgs.join('');
                    } else {
                        const sticker = art.querySelector('[aria-label*="Nhãn dán"], [aria-label*="sticker" i]');
                        if (sticker) text = `[Sticker: ${sticker.getAttribute('aria-label')}]`;
                    }
                }
                if (!text) text = '[Tương tác / Sticker]';

                const dedupKey = `${author.toLowerCase()}|${text}|${timeText}`;
                if (seenKeys.has(dedupKey)) return;
                seenKeys.add(dedupKey);

                topComments.push({
                    author: author,
                    timeText: timeText,
                    text: text,
                    label: label,
                    domIdx: domIdx
                });
            });

            return { topComments, replies };
        }"""
    )


def format_reply_for_fb_box(suggested: str, author: str, has_auto_mention: bool) -> str:
    """Nếu Facebook đã tự gắn thẻ @Tên ở đầu ô phản hồi thì bỏ tiền tố '<Tên>: ' trùng lặp."""
    s = (suggested or "").strip()
    if not has_auto_mention:
        return s
    prefix = f"{author}:"
    if s.lower().startswith(prefix.lower()):
        s = s[len(prefix):].strip()
    return s


def send_reply_to_comment(page, comment: dict, reply_text: str, page_name: str) -> tuple[bool, str]:
    """Bấm nút Trả lời trên đúng bình luận của bạn đọc, nhập nội dung, gửi và xác minh."""
    label = comment["label"]
    author = comment["author"]

    articles = page.locator(f"div[role='article'][aria-label=\"{label}\"]")
    target_art = None
    for i in range(articles.count()):
        cand = articles.nth(i)
        try:
            if cand.is_visible():
                target_art = cand
                break
        except Exception:
            pass

    if target_art is None:
        return False, "Khong tim thay phan tu binh luan hien thi"

    try:
        target_art.scroll_into_view_if_needed(timeout=8000)
        page.wait_for_timeout(800)
    except Exception:
        pass

    reply_btn = target_art.locator(
        "div[role='button']:has-text('Trả lời'), "
        "div[role='button']:has-text('Phản hồi'), "
        "div[role='button']:has-text('Reply')"
    ).last
    if reply_btn.count() == 0 or not reply_btn.is_visible():
        return False, "Khong tim thay nut Tra loi"

    reply_btn.click()
    page.wait_for_timeout(1500)

    # Tìm ô nhập liệu đang được focus hoặc ô phản hồi hiển thị gần nhất
    box = page.locator("div[role='textbox'][contenteditable='true']:focus").first
    if box.count() == 0:
        box = page.locator(
            f"div[role='textbox'][contenteditable='true'][aria-label*='Trả lời'], "
            f"div[role='textbox'][contenteditable='true'][aria-label*='Phản hồi'], "
            f"div[role='textbox'][contenteditable='true'][aria-label*='Reply']"
        ).last

    if box.count() == 0 or not box.is_visible():
        return False, "Khong mo duoc o nhap phan hoi"

    existing = (box.inner_text() or "").strip()
    has_mention = bool(existing and norm_text(author) in norm_text(existing))
    final_text = format_reply_for_fb_box(reply_text, author, has_mention)

    box.click()
    page.wait_for_timeout(400)
    # Đưa con trỏ về cuối ô để không ghi đè thẻ tag tên
    try:
        page.keyboard.press("End")
        if existing and not existing.endswith(" "):
            page.keyboard.type(" ", delay=25)
    except Exception:
        pass

    page.keyboard.insert_text(final_text)
    page.wait_for_timeout(800)
    page.keyboard.press("Enter")
    page.wait_for_timeout(3500)

    # Xác minh thực tế trên DOM có phản hồi mới từ chính Page dành cho tác giả này
    parsed_after = parse_comments_on_post(page)
    n_author = norm_text(author)
    for r in parsed_after.get("replies", []):
        if norm_text(r.get("targetAuthor", "")) == n_author and is_own_author(r.get("replier", "")):
            return True, final_text

    # Tải lại trang 1 lần để xác minh chắc chắn đã lưu trên máy chủ Facebook
    page.reload(timeout=60000)
    page.wait_for_timeout(4000)
    switch_comment_filter_to_all(page)
    expand_replies_and_comments(page)
    parsed_reload = parse_comments_on_post(page)
    for r in parsed_reload.get("replies", []):
        if norm_text(r.get("targetAuthor", "")) == n_author and is_own_author(r.get("replier", "")):
            return True, final_text

    return False, "Da bam gui nhung chua xac minh thay phan hoi sau khi tai lai"


def run_auto_reply(scan_only: bool = False, visible: bool = False, max_scrolls: int = 4) -> int:
    if not wait_for_publish_lock(90):
        return 0
    if not acquire_reply_lock():
        return 0

    total_posts_checked = 0
    total_new_found = 0
    total_replied = 0
    total_pending = 0
    total_urgent = 0

    try:
        data = comment_srv.load_data()
        now_str = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M")

        with sync_playwright() as p:
            ctx = launch_chrome_context(p, headless=(not visible))
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto("https://www.facebook.com", timeout=60000)
                page.wait_for_timeout(3500)
                cookies = ctx.cookies("https://www.facebook.com")
                has_c_user = any(c.get("name") == "c_user" for c in cookies)
                if not has_c_user or ("login" in page.url) or page.locator("input[name='email']").count() > 0:
                    write_log("CANH_BAO_DANG_NHAP: Phien Facebook het han, khong the quet/tra loi binh luan.")
                    return 2

                for page_id, page_name, page_url in CHANNELS:
                    write_log(f"QUET_KENH: {page_name} ({page_id})...")
                    try:
                        fb_pub.ensure_switched_profile(page, page_name, page_url)
                        candidates = collect_candidate_posts(page, max_scrolls=max_scrolls, always_check_top=2)
                        write_log(f"  Tim thay {len(candidates)} bai can kiem tra binh luan tren {page_name}.")
                    except Exception as e:
                        write_log(f"  LOI_QUET_KENH ({page_name}): {e}")
                        continue

                    for post in candidates:
                        post_url = post["url"]
                        post_title = post["title"]
                        total_posts_checked += 1

                        post_page = ctx.new_page()
                        try:
                            post_page.goto(post_url, timeout=60000)
                            post_page.wait_for_timeout(3500)
                            switch_comment_filter_to_all(post_page)
                            expand_replies_and_comments(post_page)

                            parsed = parse_comments_on_post(post_page)
                            top_comments = parsed.get("topComments", [])
                            replies = parsed.get("replies", [])

                            replied_authors = {
                                norm_text(r.get("targetAuthor", ""))
                                for r in replies
                                if is_own_author(r.get("replier", ""))
                            }

                            for com in top_comments:
                                author = com["author"]
                                text = com["text"]
                                if is_own_author(author):
                                    continue
                                if norm_text(author) in replied_authors:
                                    continue
                                if is_already_recorded(data, page_id, post_url, post_title, author, text):
                                    continue

                                total_new_found += 1
                                sug = comment_srv.suggest_reply(text, author)
                                reply_text = sug["reply"]
                                if sug["priority"] == "urgent":
                                    total_urgent += 1

                                cid = "fb-" + make_comment_key(page_id, post_url, author, text)
                                sent_ok = False
                                sent_note = ""

                                if not scan_only:
                                    sent_ok, sent_note = send_reply_to_comment(post_page, com, reply_text, page_name)

                                item = {
                                    "id": cid,
                                    "page_id": page_id,
                                    "page_name": page_name,
                                    "post_title": post_title,
                                    "post_url": canonical_post_url(post_url),
                                    "author": author,
                                    "text": text,
                                    "created_at": com.get("timeText") or now_str,
                                    "status": "sent" if sent_ok else "pending",
                                    "priority": sug["priority"],
                                    "risk_label": sug["risk_label"],
                                    "suggested_reply": reply_text,
                                    "approved_reply": reply_text if sent_ok else "",
                                }
                                if sent_ok:
                                    item["sent_at"] = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M")
                                    total_replied += 1
                                    write_log(
                                        f"  DA_TRA_LOI [{page_name}] {author}: '{text[:50]}' -> '{reply_text[:70]}'"
                                    )
                                else:
                                    total_pending += 1
                                    write_log(
                                        f"  CHO_DUYET_8765 [{page_name}] {author}: '{text[:50]}' ({sent_note or 'scan-only'})"
                                    )

                                data["comments"] = [c for c in data.get("comments", []) if c.get("id") != cid]
                                data["comments"].insert(0, item)
                                data["last_scan"] = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M")
                                comment_srv.save_data(data)
                        except Exception as e:
                            write_log(f"  LOI_BAI ({post_url[:65]}): {e}")
                        finally:
                            try:
                                post_page.close()
                            except Exception:
                                pass
            finally:
                try:
                    time.sleep(1.5)
                    ctx.close()
                    time.sleep(1.5)
                except Exception:
                    pass

        data["last_scan"] = datetime.now(TZ_VN).strftime("%Y-%m-%d %H:%M")
        comment_srv.save_data(data)
        write_log(
            f"HOAN_TAT_QUET | Bai da kiem tra: {total_posts_checked} | Binh luan moi: {total_new_found} | "
            f"Da tra loi: {total_replied} | Cho duyet 8765: {total_pending} | Khan cap: {total_urgent}"
        )
        return 0
    finally:
        release_reply_lock()


def main() -> None:
    ap = argparse.ArgumentParser(description="Tu dong quet va tra loi binh luan 3 kenh Facebook BS Vuong")
    ap.add_argument("--scan-only", action="store_true", help="Chi quet va dua vao cong 8765, chua gui phan hoi")
    ap.add_argument("--visible", action="store_true", help="Mo cua so Chrome hien thi de quan sat")
    ap.add_argument("--scrolls", type=int, default=4, help="So lan cuon moi kenh (mac dinh 4)")
    args = ap.parse_args()
    sys.exit(run_auto_reply(scan_only=args.scan_only, visible=args.visible, max_scrolls=args.scrolls))


if __name__ == "__main__":
    main()
