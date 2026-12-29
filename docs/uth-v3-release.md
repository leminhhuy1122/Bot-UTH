# Học vụ và trợ lý UTH Demo V3

## Dữ liệu và giới hạn

- API GET /api/v1/student/academic dùng phiên sinh viên. Chat lấy hồ sơ đã xác thực ở backend. Lịch sử chỉ dùng để giải tham chiếu câu trước, không làm nguồn điểm hay công nợ.
- Danh mục uth-v3.1 lưu trong bảng uth_demo_academic_versions với mã băm theo nội dung. Khi khởi động, backend đọc lại phiên bản đã có hoặc thêm phiên bản mới. Không cập nhật bảng điểm hay lịch gốc.
- Cổng và bot dùng chung hàm snapshot. Khung 8 kỳ minh họa gồm 48 vị trí học phần và một lựa chọn thay thế. Tín chỉ đã tích lũy trong hồ sơ có thể lớn hơn tổng các môn có bảng điểm chi tiết. Chênh lệch chưa đối soát không được dùng để suy ra đã qua môn tiên quyết.
- Giờ học từ tuần mẫu 19–25/10/2026 được mở rộng trong kỳ demo. Lịch lớp kỳ tới, tiên quyết, học phí ước tính, số chỗ, thi bù, giờ tư vấn và dịch vụ trường là dữ liệu mô phỏng. Màn hình đăng ký chỉ xếp thử, không giữ chỗ hoặc ghi giao dịch. Chưa có biên bản điểm danh, trạng thái đơn thực tế hay tích hợp ghi vào hệ thống của trường.
- Bộ xếp lớp duyệt tối đa 7 nhóm môn, giới hạn 18 tín chỉ hoặc phần còn thiếu, ưu tiên môn rớt, kiểm tra trùng ca và ngân sách. Môn cải thiện chỉ có trên màn hình xếp thử. Đây là phương án tham khảo trong tập lớp mở mẫu.
- Các câu rõ ý được xử lý bằng quy tắc và phép tính. AI có thể chọn công cụ và điều kiện học tập qua JSON đã kiểm tra kiểu. Câu kiến thức chung đi qua kiểm tra dữ liệu trước khi gọi mô hình. Câu trả lời của mô hình vẫn có thể sai.

## Kiểm tra bản phát hành ngày 29/12/2026

Chạy từ thư mục gốc dự án.

- `py -X utf8 tests/run_isolated.py` chạy 15 bộ trong môi trường SQLite. Bộ V3 kiểm tra tổng tín chỉ của 20 hồ sơ, nạp danh mục hai lần, lịch học, lớp đầy, ngân sách, 28 biến thể câu hỏi và REST/SSE. Bộ chat cũ dùng lịch một tuần để giữ tình huống thiếu dữ liệu.
- `npm run lint` kiểm tra TypeScript. `npm run build` tạo gói Vite.
- Kiểm thử hội thoại qua API cục bộ có kết nối mô hình gồm 30 cuộc, mỗi cuộc 5 lượt, xen kẽ REST và SSE. Lỗi ban đầu gồm nhầm kỳ hiện tại với kỳ trong khung, tính sai ngân sách khi đổi giả định, nhầm từ đồng âm, bỏ sót ý và chuyển nhầm sang tài liệu trường. Chạy lại các nhóm bị ảnh hưởng sau từng đợt sửa. Đã chạy lại nhóm khách bị giới hạn tần suất với nhịp chậm hơn. Kết quả tổng hợp qua nhiều bản sửa, không phải phép đo chất lượng trên mọi câu hỏi hoặc riêng Claude.
- Sau khi triển khai, kiểm tra mã phiên bản backend, /api/health, đăng nhập demo, truy cập khung, gợi ý lớp và kiểm tra phản hồi qua tên miền công khai.

## Khôi phục

Nếu phát sinh lỗi, đưa ứng dụng về bản phát hành ổn định trước bằng quy trình rollback VPS và khôi phục phiên bản giao diện tương ứng. Bản cũ không đọc bảng danh mục V3. Giữ nguyên bảng để không mất phiên bản, không chạy lại seed hồ sơ trên dữ liệu đang sử dụng.
