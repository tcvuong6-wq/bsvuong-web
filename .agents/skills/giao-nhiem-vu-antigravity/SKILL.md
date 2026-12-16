---
name: giao-nhiem-vu-antigravity
description: Điều phối thực thi dứt điểm và đúng thời gian cho Google Antigravity trên dự án bsvuong-web (D:\bsvuong-web, Windows 11), bao gồm kiểm tra lịch, chạy bù sau khi khởi động lại, kiểm tra nội dung MID và ảnh trong images, cập nhật trang_thai_dang_bai.json, đồng bộ GitHub Pages (https://tcvuong6-wq.github.io/bsvuong-web/) và xuất bản đủ 3 kênh Facebook cố định.
---

# SKILL GIAO NHIEM VU ANTIGRAVITY - DỰ ÁN BSVUONG-WEB

## 1. Quy tắc thực thi trọn gói và không hỏi lại
- Thực hiện liên tục đến bước xa nhất có thể trong một lượt chạy; không dừng giữa chừng để hỏi xin phép hay hỏi xác nhận.
- Tuyệt đối không kết thúc câu trả lời bằng câu hỏi gợi mở hoặc câu hỏi xác nhận.
- Chỉ dừng và báo cáo rõ nguyên nhân khi gặp một trong các rào cản thực sự sau:
  1. Hộp thoại bảo mật cấp quyền tải tệp hoặc thao tác trình duyệt từ hệ thống/trình duyệt (ví dụ: Allow upload ... to https://www.facebook.com?).
  2. Phiên đăng nhập hết hạn hoặc bị chặn bảo mật không thể tự vượt qua an toàn.
  3. Hết hạn ngạch (quota), lỗi mạng, hoặc dịch vụ nền không thể khôi phục sau khi kiểm tra.
  4. Tệp/nội dung có nhãn APPROVED & LOCKED hoặc xung đột Git có nguy cơ làm hỏng dữ liệu.

## 2. Danh sách đích xuất bản cố định
Mỗi bài viết hợp lệ phải được xử lý và đối chiếu đủ 5 điểm sau (từ chuỗi 30 bài `NT-01` đến `NT-30` đã `APPROVED & LOCKED`):
1. Website chính thức: https://tcvuong6-wq.github.io/bsvuong-web/ (kho `tcvuong6-wq/bsvuong-web`).
2. Facebook Kênh 1 (Trịnh Công Vương): https://www.facebook.com/profile.php?id=61584067525360
3. Facebook Kênh 2 (Chia sẻ kiến thức Cuộc sống): https://www.facebook.com/profile.php?id=61594599253941
4. Facebook Kênh 3 (Nha sĩ Vương - Chia sẻ sức khỏe răng miệng): https://www.facebook.com/profile.php?id=61573412887310
5. Zalo (Nhật ký cá nhân — Phương án 1): Zalo PC và Zalo Web không cung cấp API/nút đăng trực tiếp lên Nhật ký cá nhân; mỗi kỳ chạy `08:30` phải tự động chạy `auto_gui_zalo.py` gửi trọn bộ nội dung + ảnh `.jpg` vào mục **Cloud của tôi** trên Zalo (và lưu dự phòng tại `D:\bsvuong-web\ban_nhap\noi_nha\zalo_hom_nay\`) để Bác sĩ mở điện thoại bấm đăng lên Nhật ký trong 10 giây, an toàn tuyệt đối cho tài khoản Zalo chính (`0912 343 858`).
6. Zalo Official Account (OA) chính thức (đã duyệt 03/12/2026): **Bác Sỹ Vương - Nha Khoa Và Cuộc Sống** (`OA ID: 1715041693785301489`, đường dẫn `https://zalo.me/1715041693785301489`, mã QR tại `D:\bsvuong-web\images\qr-zalo-oa-bsvuong.jpg`). Sẵn sàng tích hợp đăng bài tự động qua OA Manager (`oa.zalo.me`) hoặc Zalo OA API khi Bác sĩ kích hoạt.
- Cấm tuyệt đối sử dụng đường dẫn cũ https://www.facebook.com/profile_status.

## 3. Quy tắc mốc giờ và chạy bù khi khởi động lại
- Đối chiếu giờ hệ thống hiện tại với lịch chạy tự động (08:30 sáng / khung 08:00-09:00 trong sidecar.json) và tệp trang_thai_dang_bai.json.
- Nếu đang trong khung giờ chạy hoặc máy/dịch vụ nền vừa khởi động lại bị trễ mốc giờ và bài tiếp theo (thu_tu_tiep_theo) chưa hoàn tất đủ 4 điểm ở Mục 2, tự động chạy bù ngay lập tức.
- Nếu bài đã xuất bản đủ cả 4 điểm rồi thì không đăng trùng, chỉ xác nhận trạng thái.

## 4. Tiêu chuẩn chuyên môn, kỹ thuật xuất bản và đối chiếu dữ liệu
- Giữ chuẩn chuyên môn và văn phong của BS Trịnh Công Vương (40 năm kinh nghiệm, Nha khoa can thiệp tối thiểu - MID, bảo tồn răng thật, tôn trọng sinh học, điềm đạm, dễ hiểu cho người 35-58 tuổi và đồng nghiệp trẻ).
- Kiểm tra tệp bài viết và ảnh `.jpg` trong thư mục `images/` khớp đường dẫn (ưu tiên định dạng `.jpg` thay cho `.svg` khi đăng Facebook để tránh lỗi tải tệp) trước khi cập nhật `assets/js/articles-data.js` (đủ 3 mục: `ARTICLE_DATA`, `FEATURED_ARTICLE_IDS`, `ARTICLE_CARD_META`), `trang_thai_dang_bai.json` và đẩy Git.
- **Quy tắc bắt buộc vĩnh viễn về hình ảnh minh họa (Giải phẫu Răng Hàm Mặt & Triết lý MID — chỉ đạo 02/12/2026):**
  1. **Đúng tuyệt đối giải phẫu răng – hàm – mặt:** Đúng số lượng và hướng chân răng (răng hàm trên 3 chân hướng lên, răng hàm dưới 2 chân hướng xuống); đúng vị trí miệng ống tủy theo bản đồ Krasner & Rankow (`MB1`, `MB2`, `DB` dịch về phía khẩu cái và trung tâm hơn `MB1`, `P`); cung răng đối xứng đủ thứ tự răng chuẩn (không thừa/thiếu răng); đúng giải phẫu tuyến nước bọt, nướu, dây chằng nha chu và xương ổ răng.
  2. **Tuân thủ nghiêm ngặt triết lý Nha khoa can thiệp tối thiểu (MID):** Xoang mở tủy bảo tồn ngà quanh cổ răng (`PCD`); phục hồi dán dính Onlay/Overlay khít sát không hở khe/overhang; răng sau nội nha phải thể hiện đã trám bít kín 3 chiều (không vẽ tủy sống hồng); nứt thân răng bảo tồn không xuyên vào buồng tủy sống; tuyệt đối không dùng hiệu ứng sci-fi/laser giả hay cổ súy mài nhỏ răng quá mức.
  3. **Ngôn ngữ & thẩm mỹ:** Mọi chữ trên ảnh phải là **tiếng Việt có dấu chuẩn**, tương phản cao, không lỗi chính tả, không cắt chữ hay đè chữ.
  4. **Kiểm định trực quan bắt buộc:** Phải mở xem trực tiếp 100% ảnh bằng `read_file` trước khi đưa vào `images/` hoặc xuất bản; phát hiện bất kỳ sai sót giải phẫu/chữ nào phải dựng lại ngay và cách ly bản cũ sang `D:\File_Trung_Lap_Cho_Xoa` (không xóa vĩnh viễn).
- Sử dụng công cụ kiểm tra sức khỏe `python -u D:\bsvuong-web\xuat_ban_dinh_ky.py --health-check` và lệnh xuất bản trọn gói `python -u D:\bsvuong-web\xuat_ban_dinh_ky.py --publish` (gọi `auto_dang_fb.py` V6_BULLETPROOF qua `D:\bsvuong-web\chrome_fb_profile` và `auto_gui_zalo.py` V6_PORT9222_CDP dùng chung duy nhất cổng `9222` tại `D:\Antigravity_Control_Center\Chrome_Profiles\Port_9222` để chấm dứt xung đột phiên Zalo Web). Đã cài đặt Windows Scheduled Task `BSVuong_Daily_Publish_Catchup` (`chay_bu_neu_thieu.py`) tự động chạy bù nếu máy bật trễ sau `08:30` hoặc còn thiếu kênh. Tuyệt đối không dùng trình duyệt `webview_browser` cho lịch chạy nền `08:30` để tránh lỗi `conversation is not open in any Hub window`. Mọi kênh Facebook chỉ được tính hoàn tất khi đã xác minh đúng tên tác giả, tự xử lý pop-up (`Lúc khác`) và xác minh thấy bài xuất hiện thực tế sau khi tải lại trang (đủ 3/3 kênh mới chuyển mã bài kế tiếp).
- **Chạy song song Trả lời bình luận bạn đọc (Ưu tiên Giờ Vàng 1 tiếng đầu — chỉ đạo 16/12/2026):**
  - Công cụ `D:\bsvuong-web\auto_tra_loi_fb.py` (`V1_GOLDEN_HOUR_AUTO_REPLY`) chạy ẩn (`headless=True`) trên `D:\bsvuong-web\chrome_fb_profile`, tự nhường khóa `publish.lock`, áp dụng đúng văn phong `D:\bsvuong-comment-app\style_mau_bsvuong.md` & `server.py` (`Cỏ May` → `"Cảm ơn em nhiều."`; giữ an toàn y khoa, không kê đơn qua mạng, cảnh báo đỏ cấp cứu) và đồng bộ thời gian thực với ứng dụng cổng `8765` (`D:\bsvuong-comment-app\data\comments.json`).
  - Được tích hợp chạy tự động ngay sau mỗi lượt `xuat_ban_dinh_ky.py --publish` và chạy theo lịch Windows Scheduled Task `BSVuong_Auto_Reply_Comments`: **Giờ Vàng 10 phút/lần trong 1 giờ đầu sau đăng bài** (`08:40`, `08:50`, `09:00`, `09:10`, `09:20`, `09:30`) + **6 lượt duy trì cả ngày** (`10:30`, `12:00`, `14:00`, `16:00`, `18:30`, `20:30`).
- Mọi chuỗi bài mới (như chuỗi `NT-16` đến `NT-30`) phải qua bước kiểm định độc lập 6 tiêu chí (an toàn y khoa & dấu hiệu đỏ cấp cứu, nhất quán MID, giọng văn BS Vương, định danh, chuẩn Unicode NFC/định dạng, khớp ảnh) và chỉ xuất bản sau khi Bác sĩ phê duyệt.
- **Kỷ luật tự nâng cấp hằng ngày:** Sau mỗi lượt chạy `08:30`, tự động kiểm tra nhật ký `ban_nhap/noi_nha/nhat_ky_van_hanh.log`; nếu phát hiện bất kỳ cảnh báo nhỏ nào (lỗi selector, chậm tải, lỗi định dạng hoặc kho bài còn ≤ 5 bài), chủ động khắc phục ngay và ghi nhận nâng cấp để lần chạy hôm sau trơn tru tuyệt đối.
- Tôn trọng tuyệt đối nội dung APPROVED & LOCKED; chỉ báo cáo những gì đã kiểm tra và thực thi thực tế.

## 5. Mẫu báo cáo đầu ra bắt buộc
- Thời điểm và trạng thái lịch: [Giờ thực tế - Đúng lịch/Chạy bù - Mã bài]
- Kết quả 4 điểm xuất bản:
  - Website (bsvuong-web): [Đã cập nhật/Chưa/Lỗi]
  - Kênh 1 (61584067525360): [Đã đăng/Chờ quyền tải tệp/Lỗi]
  - Kênh 2 (61594599253941): [Đã đăng/Chờ quyền tải tệp/Lỗi]
  - Kênh 3 (61573412887310): [Đã đăng/Chờ quyền tải tệp/Lỗi]
- File đã cập nhật và Git: [Liệt kê file đã sửa, trạng thái trang_thai_dang_bai.json, mã commit nếu có]
