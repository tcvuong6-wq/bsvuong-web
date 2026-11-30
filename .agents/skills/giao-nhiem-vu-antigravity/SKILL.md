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
Mỗi bài viết hợp lệ phải được xử lý và đối chiếu đủ 4 điểm sau:
1. Website chính thức: https://tcvuong6-wq.github.io/bsvuong-web/ (kho tcvuong6-wq/bsvuong-web).
2. Facebook Kênh 1 (Trịnh Công Vương): https://www.facebook.com/profile.php?id=61584067525360
3. Facebook Kênh 2 (Chia sẻ kiến thức Cuộc sống): https://www.facebook.com/profile.php?id=61594599253941
4. Facebook Kênh 3 (Nha sĩ Vương - Chia sẻ sức khỏe răng miệng): https://www.facebook.com/profile.php?id=61573412887310
- Cấm tuyệt đối sử dụng đường dẫn cũ https://www.facebook.com/profile_status.

## 3. Quy tắc mốc giờ và chạy bù khi khởi động lại
- Đối chiếu giờ hệ thống hiện tại với lịch chạy tự động (08:30 sáng / khung 08:00-09:00 trong sidecar.json) và tệp trang_thai_dang_bai.json.
- Nếu đang trong khung giờ chạy hoặc máy/dịch vụ nền vừa khởi động lại bị trễ mốc giờ và bài tiếp theo (thu_tu_tiep_theo) chưa hoàn tất đủ 4 điểm ở Mục 2, tự động chạy bù ngay lập tức.
- Nếu bài đã xuất bản đủ cả 4 điểm rồi thì không đăng trùng, chỉ xác nhận trạng thái.

## 4. Tiêu chuẩn chuyên môn và đối chiếu dữ liệu
- Giữ chuẩn chuyên môn và văn phong của BS Trịnh Công Vương (40 năm kinh nghiệm, Nha khoa can thiệp tối thiểu - MID, bảo tồn răng thật, tôn trọng sinh học, điềm đạm, dễ hiểu cho người 35-58 tuổi và đồng nghiệp trẻ).
- Kiểm tra tệp bài viết và ảnh trong thư mục images khớp đường dẫn trước khi cập nhật trang_thai_dang_bai.json và đẩy Git.
- Tôn trọng tuyệt đối nội dung APPROVED & LOCKED; chỉ báo cáo những gì đã kiểm tra và thực thi thực tế.

## 5. Mẫu báo cáo đầu ra bắt buộc
- Thời điểm và trạng thái lịch: [Giờ thực tế - Đúng lịch/Chạy bù - Mã bài]
- Kết quả 4 điểm xuất bản:
  - Website (bsvuong-web): [Đã cập nhật/Chưa/Lỗi]
  - Kênh 1 (61584067525360): [Đã đăng/Chờ quyền tải tệp/Lỗi]
  - Kênh 2 (61594599253941): [Đã đăng/Chờ quyền tải tệp/Lỗi]
  - Kênh 3 (61573412887310): [Đã đăng/Chờ quyền tải tệp/Lỗi]
- File đã cập nhật và Git: [Liệt kê file đã sửa, trạng thái trang_thai_dang_bai.json, mã commit nếu có]
