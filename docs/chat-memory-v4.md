# Bộ nhớ phiên học vụ V4

## Giao thức

Các tuyến REST và SSE của chat đều nhận trường tùy chọn `memory` ở cấp cao nhất của nội dung JSON, bên cạnh `message`, `history`, `role` và `studentContext`. Khi bắt đầu, bỏ trường này. Sau mỗi câu trả lời thành công, lấy giá trị mới từ `data.metadata.memory` của REST hoặc `memory` trong sự kiện SSE có `done: true`. Giữ nguyên giá trị gần nhất khi phản hồi không trả trường này. Không cập nhật từ đoạn văn đang truyền, lỗi mạng hay yêu cầu đã hủy.

Giao diện giữ giá trị trong tin nhắn của phiên React. Mỗi lượt vẫn gửi tối đa 40 tin gần nhất, tối đa 600 ký tự mỗi tin, sau khi loại cặp lỗi hoặc bị chặn. Không chia sẻ bộ nhớ giữa các phiên, tài khoản hoặc vai trò. Tải lại trang hoặc đổi tài khoản sẽ bắt đầu phiên mới. Câu “Xóa kế hoạch đăng ký cũ” tạo trạng thái trống có chữ ký. Thao tác này vẫn giữ các tin nhắn đang hiển thị.

## Dữ liệu và phạm vi

- Bộ nhớ lưu lựa chọn ban đầu và gần nhất về số tín chỉ, ngân sách, ngày hoặc buổi bận, môn ưu tiên và đơn giá giả định. Một câu hỏi giả sử có thể được tính riêng mà không ghi đè lựa chọn đã chốt.
- Máy chủ kiểm tra chữ ký, vai trò, định danh người học nếu có, học kỳ dự kiến và hạn 24 giờ tính từ khi phát hành. Bộ nhớ không thay thế xác thực tài khoản. Dữ liệu được ký, không mã hóa. Không ghi chuỗi này vào log, báo cáo hay URL.
- Khi thiếu trường này, máy chủ có thể dựng lại một phần lựa chọn từ tin người dùng còn trong lịch sử. Khi chữ ký không hợp lệ, bỏ trạng thái cũ. Không dùng lựa chọn trong bộ nhớ để xác nhận đã đăng ký lớp, công nợ hoặc điểm.
- Đối với yêu cầu lập kế hoạch phù hợp, mô hình được ưu tiên theo cấu hình nhà cung cấp, mặc định Claude qua Fable. Mô hình nhận câu hỏi đã kiểm tra, lựa chọn hiện tại và danh sách mã, tên môn dự kiến để chọn thao tác. Công cụ học vụ tính tiền và kiểm tra lớp, giờ, chỗ trống, môn tiên quyết. Nếu mô hình không sẵn sàng hoặc JSON không hợp lệ, dùng bộ xử lý cục bộ.
- Phạm vi ghi nhớ có cấu trúc là kế hoạch học và học phí. Các nội dung khác vẫn dựa trên hồ sơ được phép truy cập, tài liệu và lịch sử gần đây.

## Kiểm thử

Chạy `py -3.14 -X utf8 tests/run_isolated.py` trên Windows tại thư mục gốc. Bộ test tạo bản sao SQLite riêng và tắt khóa AI. Kiểm tra trực tuyến riêng để phân biệt kết quả mô hình với xử lý cục bộ.

1. Đặt 12 tín chỉ, 14 triệu, tránh thứ Sáu. Sau đó đổi sang 15 tín chỉ, 17 triệu, tránh thứ Ba.
2. Chuyển chủ đề trên 20 lượt. Kiểm tra cả bản đầu, bản mới và lịch có thực sự tránh ngày bận.
3. Tách đơn giá giả định khỏi hệ đào tạo trong hồ sơ. Hỏi về học phí đã đóng và thử một phương án khác.
4. Kiểm tra thao tác xóa kế hoạch, thay đổi vai trò và từ chối thông tin tài khoản khác.
