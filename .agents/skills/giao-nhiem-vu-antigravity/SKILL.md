---
name: giao-nhiem-vu-antigravity
description: >
  Điều phối thực thi dứt điểm, đúng thời gian quy định cho Google Antigravity trên
  dự án bsvuong-web (D:\bsvuong-web, Windows 11). Ép tác nhân tự động kiểm tra
  mốc giờ và trạng thái lịch, tự chạy bù khi hệ thống vừa khởi động lại trong/sau
  mốc giờ giao việc, xử lý trọn gói nội dung MID, ảnh trong images,
  trang_thai_dang_bai.json, GitHub Pages (https://tcvuong6-wq.github.io/bsvuong-web/)
  và xuất bản các kênh mà không hỏi xác nhận lại.
---

# SKILL ĐIỀU PHỐI THỰC THI DỨT ĐIỂM — DỰ ÁN BSVUONG-WEB

## 1. Quy tắc bất biến: Thực thi trọn gói — Không hỏi lại
- Khi đã nhận nhiệm vụ (hoặc chạy lịch/chạy bù), phải **tự thực hiện đến bước cuối cùng có thể làm được** trong một lượt chạy; **không dừng lại giữa chừng** chỉ để xin xác nhận như *"Bác đồng ý không?"*, *"Hãy nhắn 'Đăng ngay'..."* hay *"Bác muốn tôi làm tiếp bước nào?"*.
- **Tuyệt đối không đặt câu hỏi xác nhận** cho các hành động thuộc phạm vi nhiệm vụ đã giao. Chỉ dừng và báo cáo rõ lý do khi gặp **1 trong 4 điều kiện chặn thực sự**:
  1. Lỗi xác thực / phiên đăng nhập nền tảng hết hạn hoặc bị chặn bảo mật không thể tự vượt qua an toàn.
  2. Hết hạn ngạch (quota) hoặc lỗi kết nối/mạng/dịch vụ nền không thể khôi phục sau khi đã kiểm tra.
  3. Xung đột mã nguồn/Git phức tạp có nguy cơ làm hỏng dữ liệu hiện có.
  4. Tệp/nội dung mục tiêu đang mang nhãn `APPROVED & LOCKED` (khi đó giữ nguyên trạng thái khóa và báo cáo rõ).

## 2. Quy tắc thời gian, lịch chạy và khởi động lại hệ thống
- Luôn kiểm tra **giờ hệ thống hiện tại** và đối chiếu với khung giờ quy định (ví dụ khung sáng `08:00–09:00` / mốc `08:30`) cùng trạng thái thực tế trong `trang_thai_dang_bai.json` và các tệp liên quan trong `D:\bsvuong-web`.
- **Trường hợp đang trong khung giờ quy định (ví dụ 08:32 trong khung 08:00–09:00):** Nếu bài chưa xuất bản, **phải xuất bản ngay lập tức**, không chờ hết giờ mới chạy.
- **Trường hợp hệ thống/dịch vụ nền (như `http://127.0.0.1:8765`) vừa khởi động lại và bị lỡ mốc giờ do máy tắt/khởi động lại:** Nếu nhiệm vụ chưa hoàn tất, **tự động thực hiện chạy bù ngay** khi kích hoạt tác vụ (trừ khi có quy định rõ ràng là bỏ qua bài quá hạn).
- Nếu bài đã xuất bản đầy đủ và đúng cấu hình rồi thì **không đăng trùng**, chỉ xác nhận trạng thái hiện tại.

## 3. Tiêu chuẩn chuyên môn & kiểm tra trước khi xuất bản
- **Giọng văn & chuyên môn:** Chuẩn mực của **BS Trịnh Công Vương** (40 năm kinh nghiệm, Nha khoa can thiệp tối thiểu - MID, tôn trọng mô răng lành mạnh và sinh học, điềm đạm, dễ hiểu cho cộng đồng tuổi 35–58 và đồng nghiệp trẻ).
- **Liên kết chính thức:** Luôn sử dụng đúng địa chỉ website `https://tcvuong6-wq.github.io/bsvuong-web/`.
- **Kiểm tra tệp & hình ảnh:** Xác minh tệp bài viết, đường dẫn ảnh trong `images` tồn tại hợp lệ và khớp với nội dung trước khi cập nhật `trang_thai_dang_bai.json` và xuất bản.
- **Trung thực tuyệt đối:** Không tự nhận là đã đăng thành công hoặc đã đẩy Git thành công nếu chưa có kết quả thực thi thực tế; cái nào chưa làm được vì lỗi kỹ thuật phải ghi rõ nguyên nhân thật.

## 4. Trình tự làm việc bắt buộc từng bước
1. Đọc giờ hệ thống, kiểm tra dịch vụ/môi trường làm việc trong `D:\bsvuong-web`, mở và đọc `trang_thai_dang_bai.json` cùng bài viết mục tiêu.
2. Kiểm tra nội dung MID và tệp ảnh trong thư mục `images`; sửa lỗi đường dẫn/định dạng nếu cần (tôn trọng `APPROVED & LOCKED`).
3. Cập nhật `trang_thai_dang_bai.json` và đồng bộ thay đổi lên repository `tcvuong6-wq/bsvuong-web` để cập nhật `https://tcvuong6-wq.github.io/bsvuong-web/`.
4. Thực hiện bước xuất bản tới các kênh được cấu hình (Facebook Fanpage, trang cá nhân/profile status, Zalo...) và kiểm tra lại trạng thái sau khi chạy.
5. Xuất **Báo cáo hoàn tất** theo đúng mẫu bên dưới.

## 5. Mẫu báo cáo đầu ra bắt buộc (Ngắn gọn, rõ ràng, không hỏi lại)
- **Thời điểm kiểm tra & khung lịch:** [Giờ thực tế — Khung giờ/mốc lịch — Trạng thái chạy đúng giờ/chạy bù]
- **Đã hoàn tất:** [Liệt kê cụ thể file đã cập nhật, trạng thái trong `trang_thai_dang_bai.json`, trạng thái Git/Website, các kênh đã đăng]
- **Chưa hoàn tất / Vướng mắc kỹ thuật (nếu có):** [Nêu chính xác lỗi thực tế, không suy đoán]
