import sys
import os
import json

# UTF-8 encoding configuration
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.abspath('.'))

from backend.app.db.session import SessionLocal
from backend.app.models.user import StudentProfile

# Bộ bài tập Elearning cá nhân hóa hoàn toàn cho 20 tài khoản sinh viên demo
# - 12 tài khoản có bài tập cận hạn (status='pending', daysLeft trong 0..3) -> Kích hoạt Máy bay nhắc deadline
# - 8 tài khoản không có bài tập cận hạn (hạn > 3 ngày hoặc đã nộp/chấm điểm hết) -> Ẩn Máy bay
CUSTOM_STUDENT_ASSIGNMENTS = {
    "056205001234": [
        {
            "id": "asm-056205001234-01",
            "courseCode": "IT3041",
            "courseName": "Lập trình Web nâng cao & Đồ án",
            "semester": "HK1-2627",
            "title": "Đồ án giữa kỳ: Xây dựng RESTful API & Cổng thông tin FastAPI + React",
            "description": "Nộp link GitHub repository, tài liệu OpenAPI Swagger và video demo 3 phút.",
            "deadline": "2026-11-04 23:59",
            "daysLeft": 2,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205001234-02",
            "courseCode": "IT3042",
            "courseName": "Hệ quản trị CSDL chuyên sâu (PostgreSQL)",
            "semester": "HK1-2627",
            "title": "Lab 04: Tối ưu B-Tree Index và phân tích EXPLAIN ANALYZE trên Neon Postgres",
            "description": "Nộp file SQL script tối ưu truy vấn và báo cáo so sánh độ trễ trước/sau đánh index.",
            "deadline": "2026-11-12 23:59",
            "daysLeft": 10,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056205001234-03",
            "courseCode": "IT3043",
            "courseName": "Trí tuệ nhân tạo & Khai phá dữ liệu",
            "semester": "HK1-2627",
            "title": "Bài tập nhóm: Mô hình phân loại ý định câu hỏi tiếng Việt với TF-IDF",
            "description": "Nộp Jupyter Notebook (.ipynb) kèm tập dữ liệu kiểm thử độ chính xác F1-Score.",
            "deadline": "2026-10-31 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-30 21:15",
            "score": None,
            "feedback": "Hệ thống đã tiếp nhận mã nguồn. Giảng viên đang chấm điểm.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205001234-04",
            "courseCode": "IT3044",
            "courseName": "Mạng máy tính & An toàn bảo mật",
            "semester": "HK1-2627",
            "title": "Thực hành Lab 02: Cấu hình Firewall UFW, TLS 1.3 và phân tích gói tin Wireshark",
            "description": "Nộp file bắt gói tin .pcapng và báo cáo giải thích bắt tay TLS.",
            "deadline": "2026-10-22 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-21 18:40",
            "score": 9.3,
            "feedback": "Phân tích gói tin chi tiết, cấu hình bảo mật chuẩn xác.",
            "colorTheme": "teal"
        }
    ],
    "056205008345": [
        {
            "id": "asm-056205008345-01",
            "courseCode": "SE3011",
            "courseName": "Kiểm thử phần mềm tự động",
            "semester": "HK1-2627",
            "title": "Lab 06: Viết bộ kiểm thử End-to-End bằng Playwright cho luồng đăng nhập UTH",
            "description": "Nộp test suite TypeScript, báo cáo HTML Coverage và ảnh chụp pass 100%.",
            "deadline": "2026-11-02 23:59",
            "daysLeft": 0,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056205008345-02",
            "courseCode": "SE3012",
            "courseName": "Phân tích thiết kế hệ thống hướng đối tượng",
            "semester": "HK1-2627",
            "title": "Sơ đồ kiến trúc: Thiết kế Use-Case, Sequence và Class Diagram hệ thống E-Learning",
            "description": "Nộp file Draw.io / PlantUML kèm thuyết minh đặc tả yêu cầu phần mềm SRS.",
            "deadline": "2026-11-11 23:59",
            "daysLeft": 9,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205008345-03",
            "courseCode": "SE3013",
            "courseName": "Lập trình React & Node.js nâng cao",
            "semester": "HK1-2627",
            "title": "Mini-Project: Tối ưu Code-Splitting và Lazy Loading đạt Lighthouse 95+",
            "description": "Nộp ảnh chụp điểm Lighthouse trước/sau tối ưu cùng pull request trên GitHub.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 20:05",
            "score": 9.8,
            "feedback": "Code sạch, tách chunk hiệu quả, điểm hiệu năng đạt 98/100.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205008345-04",
            "courseCode": "SE3014",
            "courseName": "Tiếng Anh chuyên ngành Kỹ thuật phần mềm",
            "semester": "HK1-2627",
            "title": "Presentation: Agile Scrum & Automated Code Review in Enterprise Teams",
            "description": "Nộp slide PowerPoint tiếng Anh và bản ghi âm thuyết trình.",
            "deadline": "2026-10-20 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-19 14:22",
            "score": 9.4,
            "feedback": "Phát âm tự nhiên, thuật ngữ chuyên ngành chính xác.",
            "colorTheme": "teal"
        }
    ],
    "056204001234": [
        {
            "id": "asm-056204001234-01",
            "courseCode": "LG4011",
            "courseName": "Quản trị Kho bãi & Trung tâm phân phối",
            "semester": "HK1-2627",
            "title": "Bài tập lớn: Mô phỏng quy hoạch luồng nhập - xuất kho lạnh ICD Long Bình",
            "description": "Nộp bảng tính Excel tối ưu mật độ lưu trữ và sơ đồ layout AutoCAD.",
            "deadline": "2026-11-03 23:59",
            "daysLeft": 1,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204001234-02",
            "courseCode": "LG4012",
            "courseName": "Vận tải Đa phương thức Quốc tế",
            "semester": "HK1-2627",
            "title": "Tình huống thực tế: Lập phương án vận chuyển Sea-Air tuyến TP.HCM - Frankfurt",
            "description": "So sánh chi phí, thời gian quá cảnh và bộ chứng từ FIATA Multimodal Bill.",
            "deadline": "2026-11-14 23:59",
            "daysLeft": 12,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056204001234-03",
            "courseCode": "LG4013",
            "courseName": "Luật Hàng hải và Ngoại thương",
            "semester": "HK1-2627",
            "title": "Tiểu luận ôn tập: Trách nhiệm bồi thường của người chuyên chở theo Quy tắc Rotterdam",
            "description": "Phân tích 2 án lệ tranh chấp vận đơn đường biển và nộp bài qua Elearning.",
            "deadline": "2026-11-05 23:59",
            "daysLeft": 3,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056204001234-04",
            "courseCode": "LG4014",
            "courseName": "Quản trị chuỗi cung ứng xanh",
            "semester": "HK1-2627",
            "title": "Báo cáo tuần 5: Đánh giá phát thải Carbon đội xe container khu vực Đông Nam Bộ",
            "description": "Nộp file báo cáo PDF kèm số liệu tính toán chuẩn GHG Protocol.",
            "deadline": "2026-10-25 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-25 19:55",
            "score": None,
            "feedback": "Đã ghi nhận bài nộp đúng hạn.",
            "colorTheme": "blue"
        }
    ],
    "056204005678": [
        {
            "id": "asm-056204005678-01",
            "courseCode": "QT4021",
            "courseName": "Quản trị Marketing dịch vụ vận tải",
            "semester": "HK1-2627",
            "title": "Tiểu luận: Chiến lược định vị thương hiệu cho doanh nghiệp vận tải hành khách xanh",
            "description": "Nộp báo cáo PDF phân tích mô hình 7P dịch vụ và khảo sát 100 hành khách.",
            "deadline": "2026-10-30 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-29 18:20",
            "score": None,
            "feedback": "Đã tiếp nhận bài nộp đúng quy định.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204005678-02",
            "courseCode": "QT4022",
            "courseName": "Tài chính doanh nghiệp giao thông",
            "semester": "HK1-2627",
            "title": "Bài tập lớn: Thẩm định hiệu quả đầu tư đội xe buýt điện tuyến nội đô",
            "description": "Tính toán NPV, IRR và thời gian hoàn vốn dự án theo lãi suất thị trường.",
            "deadline": "2026-11-20 23:59",
            "daysLeft": 18,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056204005678-03",
            "courseCode": "QT4023",
            "courseName": "Nghiên cứu thị trường Logistics",
            "semester": "HK1-2627",
            "title": "Báo cáo thực tập tuần 7 tại Tổng công ty Tân Cảng Sài Gòn",
            "description": "Nộp file báo cáo tiến độ và bảng chấm công có xác nhận của mentor.",
            "deadline": "2026-10-25 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-24 16:45",
            "score": 9.2,
            "feedback": "Thực tập xuất sắc, số liệu dẫn chứng thực tế rõ ràng.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056204005678-04",
            "courseCode": "QT4024",
            "courseName": "Kế toán vận tải chuyên sâu",
            "semester": "HK1-2627",
            "title": "Bài tập hạch toán chi phí nhiên liệu, khấu hao và giá thành tấn-km",
            "description": "Nộp bảng cân đối chi phí định dạng Excel (.xlsx).",
            "deadline": "2026-10-18 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-17 14:10",
            "score": 8.9,
            "feedback": "Hạch toán chuẩn xác theo thông tư hiện hành.",
            "colorTheme": "teal"
        }
    ],
    "056203009988": [
        {
            "id": "asm-056203009988-01",
            "courseCode": "OT4101",
            "courseName": "Hệ thống Điều khiển Điện tử trên Ô tô (ECU)",
            "semester": "HK1-2627",
            "title": "Thực hành xưởng: Đọc xung cảm biến trục khuỷu CKP & hiệu chỉnh góc đánh lửa sớm",
            "description": "Nộp ảnh chụp dạng sóng máy hiện sóng Oscilloscope và bảng thông số đo kiểm.",
            "deadline": "2026-11-04 23:59",
            "daysLeft": 2,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056203009988-02",
            "courseCode": "OT4102",
            "courseName": "Chẩn đoán kỹ thuật ô tô hiện đại",
            "semester": "HK1-2627",
            "title": "Lab 03: Giải mã lỗi mạng CAN-Bus trên dòng xe Hybrid bằng máy chẩn đoán G-Scan",
            "description": "Mô tả quy trình khoanh vùng pan bệnh và đề xuất phương án sửa chữa.",
            "deadline": "2026-11-10 23:59",
            "daysLeft": 8,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056203009988-03",
            "courseCode": "OT4103",
            "courseName": "Xưởng thực hành Động cơ đốt trong",
            "semester": "HK1-2627",
            "title": "Nhật ký tháo lắp, đo kiểm khe hở xéc-măng và độ đảo trục khuỷu động cơ 4 xi-lanh",
            "description": "Nộp phiếu đo kiểm kỹ thuật có chữ ký giảng viên hướng dẫn xưởng.",
            "deadline": "2026-10-28 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-27 17:10",
            "score": 8.4,
            "feedback": "Thao tác dụng cụ panme, đồng hồ so chuẩn xác.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056203009988-04",
            "courseCode": "OT4104",
            "courseName": "An toàn giao thông đường bộ & Kiểm định",
            "semester": "HK1-2627",
            "title": "Bài tập: Quy trình kiểm tra khí thải và hiệu quả phanh trên băng thử đăng kiểm",
            "description": "Nộp báo cáo đánh giá tiêu chuẩn khí thải Euro 5.",
            "deadline": "2026-10-21 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-21 10:05",
            "score": None,
            "feedback": "Đã nhận bài nộp.",
            "colorTheme": "teal"
        }
    ],
    "056203007711": [
        {
            "id": "asm-056203007711-01",
            "courseCode": "TD4101",
            "courseName": "Lập trình PLC nâng cao & SCADA",
            "semester": "HK1-2627",
            "title": "Đồ án mô phỏng: Điều khiển băng tải phân loại kiện hàng kho vận dùng Siemens S7-1200",
            "description": "Nộp project TIA Portal V18 kèm giao diện giám sát WinCC SCADA.",
            "deadline": "2026-11-05 23:59",
            "daysLeft": 3,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056203007711-02",
            "courseCode": "TD4102",
            "courseName": "Hệ thống Robot công nghiệp",
            "semester": "HK1-2627",
            "title": "Bài tập tính toán: Động học thuận và ngược cho cánh tay Robot 6 bậc tự do",
            "description": "Nộp file MATLAB Simulink mô phỏng quỹ đạo khớp nối.",
            "deadline": "2026-11-15 23:59",
            "daysLeft": 13,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056203007711-03",
            "courseCode": "TD4103",
            "courseName": "Xử lý ảnh công nghiệp",
            "semester": "HK1-2627",
            "title": "Lab 04: Nhận diện lỗi bề mặt sản phẩm bằng OpenCV và thuật toán Canny Edge",
            "description": "Nộp mã nguồn Python và tập ảnh kết quả kiểm tra.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 21:00",
            "score": 9.1,
            "feedback": "Xử lý lọc nhiễu tốt, tốc độ khung hình đạt 30 FPS.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056203007711-04",
            "courseCode": "TD4104",
            "courseName": "Đo lường & Cảm biến thông minh",
            "semester": "HK1-2627",
            "title": "Báo cáo thí nghiệm: Hiệu chuẩn cảm biến lực Loadcell qua mạch khuếch đại HX711",
            "description": "Nộp bảng số liệu sai số tuyến tính và đồ thị hiệu chuẩn.",
            "deadline": "2026-10-22 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-21 15:30",
            "score": 8.7,
            "feedback": "Số liệu thực nghiệm rõ ràng, sai số trong ngưỡng cho phép.",
            "colorTheme": "purple"
        }
    ],
    "056205012301": [
        {
            "id": "asm-056205012301-01",
            "courseCode": "HH3011",
            "courseName": "Hàng hải thiên văn & Định vị GPS",
            "semester": "HK1-2627",
            "title": "Bài tập tính toán: Xác định vị trí tàu bằng phương pháp đo độ cao Mặt Trời lúc quá trưa",
            "description": "Nộp bảng tính Lịch Hàng hải (Nautical Almanac) và sơ đồ đường vị trí LOP.",
            "deadline": "2026-11-12 23:59",
            "daysLeft": 10,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205012301-02",
            "courseCode": "HH3012",
            "courseName": "Quy tắc phòng ngừa va chạm trên biển (COLREGs)",
            "semester": "HK1-2627",
            "title": "Tình huống buồng lái: Phân tích đèn hiệu và tín hiệu âm thanh trong sương mù dày đặc",
            "description": "Nộp bài phân tích áp dụng Quy tắc 19 và Quy tắc 35 COLREGs 1972.",
            "deadline": "2026-10-30 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-29 20:15",
            "score": None,
            "feedback": "Bài nộp hợp lệ, đang chờ giảng viên chấm điểm.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205012301-03",
            "courseCode": "HH3013",
            "courseName": "Khí tượng thủy văn biển",
            "semester": "HK1-2627",
            "title": "Phân tích bản đồ synop vùng biển Biển Đông và dự báo gió mùa Đông Bắc",
            "description": "Nộp bản đồ khoanh vùng áp thấp và bản tin dự báo thời tiết hàng hải.",
            "deadline": "2026-10-24 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-23 19:00",
            "score": 9.3,
            "feedback": "Nhận định hoàn lưu gió mùa chính xác.",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056205012301-04",
            "courseCode": "HH3014",
            "courseName": "Tiếng Anh Hàng hải IMO SMCP",
            "semester": "HK1-2627",
            "title": "Audio Lab: Thực hành hội thoại VHF kênh 16 khi tàu ra vào luồng cảng Vũng Tàu",
            "description": "Nộp file ghi âm MP3 chuẩn cụm từ giao tiếp hàng hải tiêu chuẩn IMO.",
            "deadline": "2026-10-19 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-18 16:40",
            "score": 9.0,
            "feedback": "Phát âm chuẩn xác, phản xạ điều phối VHF tốt.",
            "colorTheme": "purple"
        }
    ],
    "056202003322": [
        {
            "id": "asm-056202003322-01",
            "courseCode": "CD4201",
            "courseName": "Thực tập tốt nghiệp hiện trường Cầu Mỹ Thuận 2",
            "semester": "HK1-2627",
            "title": "Nhật ký công trường tuần 10: Quy trình căng kéo cáp dự ứng lực dầm hẫng cân bằng",
            "description": "Nộp báo cáo nhật ký thi công kèm chữ ký chỉ huy trưởng công trình.",
            "deadline": "2026-11-16 23:59",
            "daysLeft": 14,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056202003322-02",
            "courseCode": "CD4202",
            "courseName": "Chuyên đề Kết cấu Cầu dây văng",
            "semester": "HK1-2627",
            "title": "Mô hình hóa phần tử hữu hạn nhịp chính cầu dây văng trên phần mềm Midas Civil",
            "description": "Nộp file model .mcb và biểu đồ mô-men uốn dưới tải trọng HL-93.",
            "deadline": "2026-10-30 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-29 22:10",
            "score": None,
            "feedback": "Đã nhận file mô hình Midas Civil.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056202003322-03",
            "courseCode": "CD4203",
            "courseName": "Đồ án Thiết kế Cầu Bê tông Cốt thép",
            "semester": "HK1-2627",
            "title": "Bản vẽ bố trí cốt thép chủ và dự ứng lực dầm Super-T 38m",
            "description": "Nộp bộ bản vẽ AutoCAD định dạng PDF/DWG.",
            "deadline": "2026-10-22 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-21 17:45",
            "score": 8.6,
            "feedback": "Bản vẽ sạch đẹp, đúng tiêu chuẩn TCVN 11823:2017.",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056202003322-04",
            "courseCode": "CD4204",
            "courseName": "Tổ chức thi công công trình cầu",
            "semester": "HK1-2627",
            "title": "Lập tổng tiến độ thi công cọc khoan nhồi trụ T12 bằng MS Project",
            "description": "Nộp file biểu đồ Gantt và thuyết minh biện pháp an toàn lao động.",
            "deadline": "2026-10-15 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-14 21:00",
            "score": 8.8,
            "feedback": "Sắp xếp đường găng (Critical Path) hợp lý.",
            "colorTheme": "amber"
        }
    ],
    "056205009912": [
        {
            "id": "asm-056205009912-01",
            "courseCode": "CB3011",
            "courseName": "Khai thác bến bãi container cảng Cát Lái",
            "semester": "HK1-2627",
            "title": "Bài tập nhóm: Tối ưu hóa lộ trình cẩu giàn RTG giảm thời gian chờ xe đầu kéo",
            "description": "Nộp báo cáo phân tích số liệu khai thác bãi container và đề xuất KPI.",
            "deadline": "2026-11-18 23:59",
            "daysLeft": 16,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056205009912-02",
            "courseCode": "CB3012",
            "courseName": "Quy hoạch và thiết kế hệ thống cảng biển",
            "semester": "HK1-2627",
            "title": "Tính toán chiều dài tuyến bến và diện tích bãi CY cho cảng đón tàu 50.000 DWT",
            "description": "Nộp thuyết minh tính toán công suất thông qua cảng.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 19:30",
            "score": 9.6,
            "feedback": "Tính toán công suất bến rất sát thực tiễn khai thác cảng nước sâu.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205009912-03",
            "courseCode": "CB3013",
            "courseName": "Nghiệp vụ đại lý tàu biển",
            "semester": "HK1-2627",
            "title": "Lập bộ hồ sơ cảng vụ & bảng tính cảng phí (Port Disbursement Account - PDA)",
            "description": "Nộp file Excel tính phí hoa tiêu, lai dắt, cầu bến cho tàu hàng rời.",
            "deadline": "2026-10-24 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-23 15:20",
            "score": 9.5,
            "feedback": "Áp dụng biểu giá dịch vụ hàng hải chuẩn xác 100%.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205009912-04",
            "courseCode": "CB3014",
            "courseName": "Logistics cảng biển thông minh",
            "semester": "HK1-2627",
            "title": "Seminar: Ứng dụng phần mềm ePort & lệnh giao hàng điện tử eDO tại Tân Cảng",
            "description": "Nộp slide trình bày và tóm tắt quy trình số hóa chứng từ.",
            "deadline": "2026-10-17 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-16 20:50",
            "score": None,
            "feedback": "Đã nhận bài thuyết trình nhóm.",
            "colorTheme": "teal"
        }
    ],
    "056204008823": [
        {
            "id": "asm-056204008823-01",
            "courseCode": "AT4011",
            "courseName": "Điều tra số học & Pháp chứng số (Digital Forensics)",
            "semester": "HK1-2627",
            "title": "Lab 05: Phân tích Memory Dump bằng Volatility3 để truy vết tiến trình mã độc",
            "description": "Nộp báo cáo pháp chứng số kèm log trích xuất PID và kết nối mạng ẩn.",
            "deadline": "2026-11-03 23:59",
            "daysLeft": 1,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056204008823-02",
            "courseCode": "AT4012",
            "courseName": "Bảo mật hệ thống mạng doanh nghiệp",
            "semester": "HK1-2627",
            "title": "Cấu hình hệ thống phát hiện xâm nhập Suricata IDS/IPS và cảnh báo SIEM",
            "description": "Nộp bộ rule Suricata tự viết và ảnh chụp cảnh báo tấn công SQL Injection.",
            "deadline": "2026-11-11 23:59",
            "daysLeft": 9,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204008823-03",
            "courseCode": "AT4013",
            "courseName": "Mã độc & Kỹ thuật dịch ngược",
            "semester": "HK1-2627",
            "title": "Bài tập phân tích tĩnh file thực thi PE trên Ghidra và tìm chuỗi C2 bị mã hóa",
            "description": "Nộp file báo cáo phân tích IOCs và mã giả giải mã chuỗi.",
            "deadline": "2026-10-30 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-30 18:10",
            "score": None,
            "feedback": "Đã nhận báo cáo phân tích mã độc.",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056204008823-04",
            "courseCode": "AT4014",
            "courseName": "Mật mã học ứng dụng",
            "semester": "HK1-2627",
            "title": "Bài tập bổ sung: Chứng minh an toàn thuật toán trao đổi khóa Diffie-Hellman & RSA",
            "description": "Nộp bài giải chi tiết các câu hỏi lý thuyết toán học mật mã.",
            "deadline": "2026-11-05 23:59",
            "daysLeft": 3,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "blue"
        }
    ],
    "056203001155": [
        {
            "id": "asm-056203001155-01",
            "courseCode": "KT4101",
            "courseName": "Thị trường thuê tàu & Mua bán tàu biển quốc tế",
            "semester": "HK1-2627",
            "title": "Phân tích hợp đồng thuê tàu định hạn NYPE 2015 và tính cước Hire Rate",
            "description": "Nộp báo cáo phân tích các điều khoản Off-hire và bồi thường.",
            "deadline": "2026-11-19 23:59",
            "daysLeft": 17,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056203001155-02",
            "courseCode": "KT4102",
            "courseName": "Bảo hiểm Hàng hải P&I",
            "semester": "HK1-2627",
            "title": "Nghiên cứu tình huống phân bổ tổn thất chung (General Average) theo Quy tắc York-Antwerp",
            "description": "Nộp bảng tính phân bổ tổn thất chung giữa chủ tàu và chủ hàng.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 17:30",
            "score": 9.7,
            "feedback": "Lập luận pháp lý sắc bén, tính toán phân bổ tổn thất chính xác tuyệt đối.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056203001155-03",
            "courseCode": "KT4103",
            "courseName": "Tài trợ thương mại quốc tế Incoterms 2020",
            "semester": "HK1-2627",
            "title": "Kiểm tra bộ chứng từ thanh toán tín dụng chứng từ L/C xuất khẩu cà phê CIF Hamburg",
            "description": "Chỉ ra 5 điểm bất hợp lệ (Discrepancies) trên vận đơn và hóa đơn thương mại.",
            "deadline": "2026-10-23 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-22 19:45",
            "score": 9.5,
            "feedback": "Phát hiện đầy đủ các lỗi chứng từ theo UCP 600.",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056203001155-04",
            "courseCode": "KT4104",
            "courseName": "Kinh tế vận tải biển quốc tế",
            "semester": "HK1-2627",
            "title": "Báo cáo phân tích biến động chỉ số giá cước container thế giới SCFI quý III/2026",
            "description": "Nộp báo cáo PDF kèm biểu đồ xu hướng tuyến Á - Âu.",
            "deadline": "2026-10-16 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-15 14:20",
            "score": 9.6,
            "feedback": "Dữ liệu cập nhật, nhận định thị trường sâu sắc.",
            "colorTheme": "purple"
        }
    ],
    "056205006677": [
        {
            "id": "asm-056205006677-01",
            "courseCode": "CDT3011",
            "courseName": "Kỹ thuật vi xử lý ARM STM32",
            "semester": "HK1-2627",
            "title": "Lab 04: Giao tiếp ngoại vi UART/SPI và điều khiển động cơ bước bằng ngắt Timer",
            "description": "Nộp mã nguồn STM32CubeIDE và video chạy thực tế trên kit phát triển.",
            "deadline": "2026-11-04 23:59",
            "daysLeft": 2,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205006677-02",
            "courseCode": "CDT3012",
            "courseName": "Nguyên lý máy & Chi tiết máy",
            "semester": "HK1-2627",
            "title": "Đồ án thiết kế hộp giảm tốc bánh răng trụ răng nghiêng 2 cấp",
            "description": "Nộp bản vẽ lắp A1 và thuyết minh tính toán độ bền tiếp xúc.",
            "deadline": "2026-11-12 23:59",
            "daysLeft": 10,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056205006677-03",
            "courseCode": "CDT3013",
            "courseName": "Điện tử công suất trong điều khiển động cơ",
            "semester": "HK1-2627",
            "title": "Bài tập ôn tập: Mô phỏng mạch nghịch lưu PWM cầu H ba pha trên PSIM",
            "description": "Nộp file mô phỏng .psimsch và phân tích méo hài THD.",
            "deadline": "2026-11-03 23:59",
            "daysLeft": 1,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056205006677-04",
            "courseCode": "CDT3014",
            "courseName": "Vật liệu cơ khí & Xử lý nhiệt",
            "semester": "HK1-2627",
            "title": "Báo cáo thí nghiệm đo độ cứng Rockwell HRC thép C45 sau tôi cao tần",
            "description": "Nộp phiếu kết quả thí nghiệm vật liệu.",
            "deadline": "2026-10-20 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-19 16:00",
            "score": None,
            "feedback": "Đã nhận báo cáo thí nghiệm.",
            "colorTheme": "blue"
        }
    ],
    "056204004488": [
        {
            "id": "asm-056204004488-01",
            "courseCode": "VT4011",
            "courseName": "Hải quan điện tử VNACCS",
            "semester": "HK1-2627",
            "title": "Thực hành khai báo tờ khai nhập khẩu loại hình E31 (Nhập nguyên liệu SXXK)",
            "description": "Nộp bản chụp tờ khai phân luồng Vàng giả lập và bảng kê mã HS Code.",
            "deadline": "2026-11-05 23:59",
            "daysLeft": 3,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056204004488-02",
            "courseCode": "VT4012",
            "courseName": "Giao nhận hàng hóa quốc tế FIATA",
            "semester": "HK1-2627",
            "title": "Bài tập lớn: Lập bộ chứng từ xuất khẩu hàng thủy sản đông lạnh đi Nhật Bản",
            "description": "Hoàn thiện Invoice, Packing List, C/O form AJ và Air Waybill.",
            "deadline": "2026-11-13 23:59",
            "daysLeft": 11,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204004488-03",
            "courseCode": "VT4013",
            "courseName": "Quản trị vận tải đường bộ & đường sắt",
            "semester": "HK1-2627",
            "title": "Tối ưu bài toán định tuyến giao hàng (VRP) cho 15 điểm bán lẻ tại TP.HCM",
            "description": "Nộp file Excel Solver tối ưu quãng đường chạy rỗng.",
            "deadline": "2026-10-28 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-27 20:40",
            "score": 9.0,
            "feedback": "Mô hình tối ưu giảm được 18% chi phí nhiên liệu.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056204004488-04",
            "courseCode": "VT4014",
            "courseName": "Quản trị đội xe & An toàn vận hành",
            "semester": "HK1-2627",
            "title": "Phân tích dữ liệu giám sát hành trình GPS phát hiện vi phạm thời gian lái xe",
            "description": "Nộp báo cáo tổng hợp KPI vận hành đội xe tháng 10.",
            "deadline": "2026-10-21 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-20 18:15",
            "score": 8.9,
            "feedback": "Phân tích KPI rõ ràng, đề xuất lịch bảo dưỡng tốt.",
            "colorTheme": "amber"
        }
    ],
    "056205002233": [
        {
            "id": "asm-056205002233-01",
            "courseCode": "DS3011",
            "courseName": "Học sâu (Deep Learning) & Xử lý ngôn ngữ tự nhiên",
            "semester": "HK1-2627",
            "title": "Đồ án AI: Fine-tune mô hình PhoBERT cho bài toán hỏi đáp quy chế đào tạo UTH",
            "description": "Nộp Notebook huấn luyện, biểu đồ Loss/Accuracy và benchmark độ trễ suy luận.",
            "deadline": "2026-11-03 23:59",
            "daysLeft": 1,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056205002233-02",
            "courseCode": "DS3012",
            "courseName": "Kỹ thuật dữ liệu lớn (Big Data Spark)",
            "semester": "HK1-2627",
            "title": "Lab 05: Xây dựng pipeline PySpark Streaming xử lý dữ liệu lưu lượng xe buýt thời gian thực",
            "description": "Nộp script PySpark và Docker Compose Kafka-Spark.",
            "deadline": "2026-11-15 23:59",
            "daysLeft": 13,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205002233-03",
            "courseCode": "DS3013",
            "courseName": "Học máy ứng dụng trong Giao thông thông minh",
            "semester": "HK1-2627",
            "title": "Bài tập: Dự báo ùn tắc giao thông nút giao Hàng Xanh bằng XGBoost & LightGBM",
            "description": "Nộp báo cáo đánh giá RMSE và feature importance.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 23:10",
            "score": 9.5,
            "feedback": "Feature engineering rất sáng tạo, RMSE giảm rõ rệt.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205002233-04",
            "courseCode": "DS3014",
            "courseName": "Thống kê Bayes nâng cao",
            "semester": "HK1-2627",
            "title": "Mô phỏng MCMC bằng PyMC ước lượng phân phối thời gian chờ tại trạm thu phí",
            "description": "Nộp file Python Notebook kèm đồ thị hội tụ.",
            "deadline": "2026-10-22 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-22 17:40",
            "score": None,
            "feedback": "Đã ghi nhận bài làm trên hệ thống.",
            "colorTheme": "teal"
        }
    ],
    "056203008899": [
        {
            "id": "asm-056203008899-01",
            "courseCode": "TT4101",
            "courseName": "Thiết kế thân tàu thủy bằng phần mềm Maxsurf",
            "semester": "HK1-2627",
            "title": "Bài tập lớn: Xây dựng đường hình học vỏ tàu chở hàng tổng hợp 5.000 DWT",
            "description": "Nộp file thiết kế Maxsurf Modeler (.msd) và bảng thủy tĩnh.",
            "deadline": "2026-11-17 23:59",
            "daysLeft": 15,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056203008899-02",
            "courseCode": "TT4102",
            "courseName": "Sức bền kết cấu tàu thủy",
            "semester": "HK1-2627",
            "title": "Kiểm toán mô-men uốn dọc thân tàu trên đỉnh sóng và đáy sóng theo quy phạm VR",
            "description": "Nộp thuyết minh tính toán và biểu đồ phân bố lực cắt.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 19:20",
            "score": 8.9,
            "feedback": "Tính toán lực nổi và tải trọng phân bố chuẩn xác.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056203008899-03",
            "courseCode": "TT4103",
            "courseName": "Hệ thống động lực và chân vịt tàu",
            "semester": "HK1-2627",
            "title": "Tính chọn chân vịt dòng B-Wageningen phù hợp với đường đặc tính máy chính",
            "description": "Nộp bảng tính hiệu suất đẩy và kiểm tra xâm thực cánh chân vịt.",
            "deadline": "2026-10-23 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-22 21:05",
            "score": None,
            "feedback": "Đã nhận bài tập lớn.",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056203008899-04",
            "courseCode": "TT4104",
            "courseName": "An toàn hàng hải SOLAS & Chống chìm",
            "semester": "HK1-2627",
            "title": "Tính toán ổn định tai nạn (Damage Stability) khi ngập 1 khoang hàng giữa tàu",
            "description": "Nộp báo cáo đường cong cánh tay đòn ổn định GZ.",
            "deadline": "2026-10-18 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-17 15:35",
            "score": 9.1,
            "feedback": "Đạt đầy đủ tiêu chuẩn ổn định nguyên vẹn và tai nạn.",
            "colorTheme": "purple"
        }
    ],
    "056202007744": [
        {
            "id": "asm-056202007744-01",
            "courseCode": "CT4201",
            "courseName": "Chuyên đề Thiết kế đê chắn sóng & kè sông",
            "semester": "HK1-2627",
            "title": "Tính toán chiều cao sóng thiết kế và ổn định khối phủ Tetrapod kè chắn sóng",
            "description": "Nộp thuyết minh tính toán theo công thức Hudson và bản vẽ mặt cắt đê.",
            "deadline": "2026-11-04 23:59",
            "daysLeft": 2,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056202007744-02",
            "courseCode": "CT4202",
            "courseName": "Thực tập tốt nghiệp Cảng Cái Mép - Thị Vải",
            "semester": "HK1-2627",
            "title": "Báo cáo khảo sát địa chất công trình và đóng cọc ống thép bến cảng nước sâu",
            "description": "Nộp nhật ký hiện trường có xác nhận của đơn vị tư vấn giám sát.",
            "deadline": "2026-11-12 23:59",
            "daysLeft": 10,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056202007744-03",
            "courseCode": "CT4203",
            "courseName": "Thủy lực công trình biển & Sông ngòi",
            "semester": "HK1-2627",
            "title": "Bài tập bổ sung: Mô phỏng xói cục bộ trụ cầu trên dòng chảy biến đổi theo HEC-RAS",
            "description": "Nộp project HEC-RAS và báo cáo phân tích vận tốc dòng chảy.",
            "deadline": "2026-11-02 23:59",
            "daysLeft": 0,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056202007744-04",
            "courseCode": "CT4204",
            "courseName": "Công trình bến cảng tường cừ",
            "semester": "HK1-2627",
            "title": "Kiểm toán ổn định neo giằng cừ Larsen IV dưới tải trọng cần trục cổng",
            "description": "Nộp file tính Plaxis 2D.",
            "deadline": "2026-10-20 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-19 20:00",
            "score": None,
            "feedback": "Đã nhận bài nộp.",
            "colorTheme": "blue"
        }
    ],
    "056205001122": [
        {
            "id": "asm-056205001122-01",
            "courseCode": "TM3011",
            "courseName": "Quản trị kênh phân phối Omni-channel",
            "semester": "HK1-2627",
            "title": "Case Study: Tích hợp kho hàng O2O (Online-to-Offline) cho chuỗi bán lẻ TP.HCM",
            "description": "Nộp slide thuyết trình và mô hình luồng xử lý đơn hàng đồng bộ.",
            "deadline": "2026-11-18 23:59",
            "daysLeft": 16,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056205001122-02",
            "courseCode": "TM3012",
            "courseName": "Hệ thống thanh toán số Fintech & Blockchain",
            "semester": "HK1-2627",
            "title": "Thiết kế luồng thanh toán QR VietQR & đối soát tự động Webhook cho sàn TMĐT",
            "description": "Nộp sơ đồ tuần tự thanh toán và demo Smart Contract đơn giản.",
            "deadline": "2026-10-30 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-29 19:15",
            "score": 9.4,
            "feedback": "Kiến trúc thanh toán rõ ràng, xử lý idempotency tốt.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205001122-03",
            "courseCode": "TM3013",
            "courseName": "Phân tích hành vi khách hàng trực tuyến",
            "semester": "HK1-2627",
            "title": "Phân khúc khách hàng RFM trên tập 50.000 đơn hàng thương mại điện tử",
            "description": "Nộp dashboard Power BI (.pbix) hoặc báo cáo phân tích cohort.",
            "deadline": "2026-10-23 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-22 20:50",
            "score": 9.2,
            "feedback": "Dashboard trực quan, đề xuất chiến dịch giữ chân khách hàng hợp lý.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205001122-04",
            "courseCode": "TM3014",
            "courseName": "Digital Marketing & Tăng trưởng sàn",
            "semester": "HK1-2627",
            "title": "Lập kế hoạch chạy chiến dịch Flash Sale 11.11 tối ưu chi phí Last-Mile Delivery",
            "description": "Nộp file Excel dự trù ngân sách ROAS và kịch bản livestream.",
            "deadline": "2026-10-17 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-16 17:30",
            "score": None,
            "feedback": "Đã ghi nhận bài làm.",
            "colorTheme": "amber"
        }
    ],
    "056204009944": [
        {
            "id": "asm-056204009944-01",
            "courseCode": "VT4201",
            "courseName": "Thông tin vô tuyến 5G/6G",
            "semester": "HK1-2627",
            "title": "Mô phỏng thuật toán tạo búp sóng Massive MIMO trên băng tần mmWave 28 GHz",
            "description": "Nộp script MATLAB và biểu đồ suy hao kênh truyền theo khoảng cách.",
            "deadline": "2026-11-05 23:59",
            "daysLeft": 3,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "purple"
        },
        {
            "id": "asm-056204009944-02",
            "courseCode": "VT4202",
            "courseName": "Xử lý tín hiệu số DSP",
            "semester": "HK1-2627",
            "title": "Lab 05: Thực hiện biến đổi FFT nhanh và lọc nhiễu tín hiệu radar giao thông",
            "description": "Nộp mã nguồn C/MATLAB và đồ thị phổ tần số trước/sau lọc.",
            "deadline": "2026-11-11 23:59",
            "daysLeft": 9,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204009944-03",
            "courseCode": "VT4203",
            "courseName": "Thiết kế mạch vi dải cao tần RF",
            "semester": "HK1-2627",
            "title": "Thiết kế bộ chia công suất Wilkinson 2.4 GHz trên phần mềm ADS/CST",
            "description": "Nộp file mô phỏng S-Parameters S11, S21, S23.",
            "deadline": "2026-10-28 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-27 21:40",
            "score": None,
            "feedback": "Đã nhận file mô phỏng mạch RF.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056204009944-04",
            "courseCode": "VT4204",
            "courseName": "Truyền dẫn số & Mã hóa kênh",
            "semester": "HK1-2627",
            "title": "So sánh tỷ lệ lỗi bit BER giữa điều chế QPSK và 16-QAM trên kênh AWGN",
            "description": "Nộp báo cáo kèm đồ thị Monte Carlo.",
            "deadline": "2026-10-21 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-20 19:05",
            "score": 8.7,
            "feedback": "Mô phỏng đúng lý thuyết thông tin.",
            "colorTheme": "teal"
        }
    ],
    "056205004455": [
        {
            "id": "asm-056205004455-01",
            "courseCode": "KX3011",
            "courseName": "Định giá xây dựng và lập dự toán công trình Giao thông",
            "semester": "HK1-2627",
            "title": "Lập bảng bóc tách khối lượng và dự toán gói thầu đường dẫn cầu vượt nút giao",
            "description": "Nộp file phần mềm dự toán Eta/G8 xuất Excel theo định mức Thông tư 12.",
            "deadline": "2026-11-16 23:59",
            "daysLeft": 14,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056205004455-02",
            "courseCode": "KX3012",
            "courseName": "Quản lý hợp đồng xây dựng FIDIC",
            "semester": "HK1-2627",
            "title": "Phân tích điều khoản điều chỉnh giá và gia hạn thời gian EOT theo sách Đỏ FIDIC",
            "description": "Nộp bài tiểu luận tình huống tranh chấp hợp đồng EPC.",
            "deadline": "2026-10-29 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-28 16:50",
            "score": 9.1,
            "feedback": "Trích dẫn điều khoản FIDIC chính xác, lập luận chặt chẽ.",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056205004455-03",
            "courseCode": "KX3013",
            "courseName": "Kinh tế đầu tư dự án hạ tầng PPP",
            "semester": "HK1-2627",
            "title": "Đánh giá phương án tài chính dự án cao tốc theo hình thức BOT/PPP",
            "description": "Nộp file phân tích độ nhạy dòng tiền dự án.",
            "deadline": "2026-10-24 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-23 20:10",
            "score": None,
            "feedback": "Đã nhận báo cáo phân tích tài chính.",
            "colorTheme": "blue"
        },
        {
            "id": "asm-056205004455-04",
            "courseCode": "KX3014",
            "courseName": "Luật đấu thầu xây dựng qua mạng",
            "semester": "HK1-2627",
            "title": "Chuẩn bị hồ sơ dự thầu E-HSDT gói thầu xây lắp giao thông nông thôn",
            "description": "Nộp bộ biểu mẫu dự thầu hoàn chỉnh.",
            "deadline": "2026-10-18 23:59",
            "daysLeft": 0,
            "status": "graded",
            "submissionDate": "2026-10-17 15:00",
            "score": 9.0,
            "feedback": "Hồ sơ đúng quy định Luật Đấu thầu mới.",
            "colorTheme": "teal"
        }
    ],
    "056204003311": [
        {
            "id": "asm-056204003311-01",
            "courseCode": "MT4011",
            "courseName": "Đánh giá tác động môi trường các dự án Giao thông (ĐTM)",
            "semester": "HK1-2627",
            "title": "Lập chương trình quan trắc và giảm thiểu bụi PM2.5 giai đoạn thi công tuyến Metro",
            "description": "Nộp báo cáo ĐTM tóm tắt theo mẫu Nghị định 08/2022/NĐ-CP.",
            "deadline": "2026-11-03 23:59",
            "daysLeft": 1,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "teal"
        },
        {
            "id": "asm-056204003311-02",
            "courseCode": "MT4012",
            "courseName": "Kiểm soát ô nhiễm không khí và tiếng ồn đô thị",
            "semester": "HK1-2627",
            "title": "Đo đạc bản đồ tiếng ồn giao thông tại ngã tư Thủ Đức vào giờ cao điểm",
            "description": "Nộp bảng số liệu dBA và đề xuất thiết kế tường cách âm.",
            "deadline": "2026-11-12 23:59",
            "daysLeft": 10,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "cyan"
        },
        {
            "id": "asm-056204003311-03",
            "courseCode": "MT4013",
            "courseName": "Xử lý nước thải giao thông và trạm dừng nghỉ",
            "semester": "HK1-2627",
            "title": "Tính toán bể tách dầu mỡ và công trình xử lý sinh học AAO công suất 150 m3/ngày",
            "description": "Nộp thuyết minh tính toán thể tích bể và sơ đồ công nghệ.",
            "deadline": "2026-11-04 23:59",
            "daysLeft": 2,
            "status": "pending",
            "submissionDate": None,
            "score": None,
            "feedback": "",
            "colorTheme": "amber"
        },
        {
            "id": "asm-056204003311-04",
            "courseCode": "MT4014",
            "courseName": "Quan trắc chất lượng nước mặt",
            "semester": "HK1-2627",
            "title": "Phân tích chỉ số BOD5, COD và DO mẫu nước kênh Nhiêu Lộc - Thị Nghè",
            "description": "Nộp phiếu kết quả phân tích phòng thí nghiệm môi trường.",
            "deadline": "2026-10-21 23:59",
            "daysLeft": 0,
            "status": "submitted",
            "submissionDate": "2026-10-20 17:45",
            "score": None,
            "feedback": "Đã nhận báo cáo thí nghiệm.",
            "colorTheme": "blue"
        }
    ],
}


def generate_assignments_for_student(student: StudentProfile) -> list:
    mssv = getattr(student, "mssv", "") or ""
    if mssv in CUSTOM_STUDENT_ASSIGNMENTS:
        return CUSTOM_STUDENT_ASSIGNMENTS[mssv]

    faculty = (getattr(student, "faculty", "") or "").lower()
    major = (getattr(student, "major", "") or "").lower()

    if any(k in faculty or k in major for k in ['công nghệ thông tin', 'cntt', 'phần mềm', 'mạng', 'khoa học máy tính', 'an toàn']):
        return [
            {
                "id": f"asm-{mssv}-01",
                "courseCode": "012012300503",
                "courseName": "Quản trị mạng - CNS_CS1",
                "semester": "HKI2627",
                "title": "Bài tập lớn: Thiết kế và cấu hình hệ thống mạng doanh nghiệp phân nhánh",
                "description": "Nộp file báo cáo PDF và file mô phỏng Cisco Packet Tracer (.pkt) có cấu hình VLAN, OSPF và NAT.",
                "deadline": "2026-11-05 23:59",
                "daysLeft": 3,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "cyan"
            },
            {
                "id": f"asm-{mssv}-02",
                "courseCode": "010412303904",
                "courseName": "Điện toán đám mây - CLC CNTT",
                "semester": "HKI2627",
                "title": "Lab 04: Triển khai Docker Container và thiết lập CI/CD Pipeline tự động",
                "description": "Nộp link repository GitHub kèm Dockerfile và cấu hình GitHub Actions.",
                "deadline": "2026-11-10 23:59",
                "daysLeft": 8,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "purple"
            },
            {
                "id": f"asm-{mssv}-03",
                "courseCode": "012012103307",
                "courseName": "Trí tuệ nhân tạo - 7480201931306",
                "semester": "HKI2627",
                "title": "Đồ án nhóm: Huấn luyện mô hình nhận diện biển báo giao thông UTH với YOLOv8",
                "description": "Nộp mã nguồn Python và video demo nhận diện thời gian thực.",
                "deadline": "2026-10-31 23:59",
                "daysLeft": 0,
                "status": "submitted",
                "submissionDate": "2026-10-30 21:45",
                "score": None,
                "feedback": "Đã nhận bài thành công. Giảng viên đang chấm điểm.",
                "colorTheme": "blue"
            },
            {
                "id": f"asm-{mssv}-04",
                "courseCode": "TEMP01",
                "courseName": "Sinh hoạt Học kỳ doanh nghiệp - CNS_SH",
                "semester": "HKI2627",
                "title": "Báo cáo tiến độ tuần 8: Nhật ký thực tập từ mentor doanh nghiệp",
                "description": "Bản scan phiếu đánh giá có chữ ký của doanh nghiệp tiếp nhận.",
                "deadline": "2026-10-25 23:59",
                "daysLeft": 0,
                "status": "graded",
                "submissionDate": "2026-10-24 16:30",
                "score": 9.5,
                "feedback": "Báo cáo chi tiết, phong thái làm việc chuyên nghiệp.",
                "colorTheme": "teal"
            }
        ]
    elif any(k in faculty or k in major for k in ['kinh tế', 'logistics', 'vận tải', 'cảng', 'kinh doanh', 'thương mại']):
        return [
            {
                "id": f"asm-{mssv}-01",
                "courseCode": "012022300101",
                "courseName": "Quản trị chuỗi cung ứng toàn cầu - LOG_CS1",
                "semester": "HKI2627",
                "title": "Tiểu luận chuyên ngành: Tối ưu hóa chi phí logistics cảng biển Cái Mép - Thị Vải",
                "description": "Nộp file báo cáo PDF kèm bảng phân tích dữ liệu Excel.",
                "deadline": "2026-11-05 23:59",
                "daysLeft": 3,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "cyan"
            },
            {
                "id": f"asm-{mssv}-02",
                "courseCode": "012022300102",
                "courseName": "Vận tải đa phương thức - LOG_CS2",
                "semester": "HKI2627",
                "title": "Bài tập tình huống: Lập phương án vận chuyển hàng siêu trường siêu trọng",
                "description": "Xác định lộ trình và dự toán chi phí trọn gói.",
                "deadline": "2026-11-12 23:59",
                "daysLeft": 10,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "amber"
            },
            {
                "id": f"asm-{mssv}-03",
                "courseCode": "010412620229",
                "courseName": "Học kỳ doanh nghiệp - Trung tâm TTTV UTH 1",
                "semester": "HKI2627",
                "title": "Báo cáo thực tập tuần 6: Quy trình khai báo hải quan điện tử VNACCS/VCIS",
                "description": "Nộp file báo cáo thực tập định dạng PDF.",
                "deadline": "2026-10-31 23:59",
                "daysLeft": 0,
                "status": "submitted",
                "submissionDate": "2026-10-30 20:15",
                "score": None,
                "feedback": "Hệ thống đã ghi nhận bài nộp đúng hạn.",
                "colorTheme": "blue"
            },
            {
                "id": f"asm-{mssv}-04",
                "courseCode": "012022300104",
                "courseName": "Quản trị kho hàng & Phân phối - LOG_CS3",
                "semester": "HKI2627",
                "title": "Bài tập lớn: Thiết kế layout kho hàng thông minh tự động hóa WMS",
                "description": "Sơ đồ mặt bằng kho và phương án bố trí giá kệ.",
                "deadline": "2026-10-22 23:59",
                "daysLeft": 0,
                "status": "graded",
                "submissionDate": "2026-10-21 15:40",
                "score": 9.0,
                "feedback": "Phương án bố trí mặt bằng hợp lý, khoa học.",
                "colorTheme": "teal"
            }
        ]
    else:
        return [
            {
                "id": f"asm-{mssv}-01",
                "courseCode": "012062300501",
                "courseName": f"Chuyên ngành {getattr(student, 'major', None) or 'Kỹ thuật UTH'}",
                "semester": "HKI2627",
                "title": "Bài tập lớn: Phân tích chuyên đề kỹ thuật & Ứng dụng thực tế",
                "description": "Nộp báo cáo PDF qua cổng Elearning UTH.",
                "deadline": "2026-11-05 23:59",
                "daysLeft": 3,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "cyan"
            },
            {
                "id": f"asm-{mssv}-02",
                "courseCode": "012062300502",
                "courseName": "Thực hành chuyên môn & Mô phỏng",
                "semester": "HKI2627",
                "title": "Lab 05: Mô phỏng thiết kế hệ thống trên phần mềm chuyên dụng",
                "description": "Nộp file mô phỏng và báo cáo đánh giá kết quả.",
                "deadline": "2026-11-13 23:59",
                "daysLeft": 11,
                "status": "pending",
                "submissionDate": None,
                "score": None,
                "feedback": "",
                "colorTheme": "purple"
            }
        ]


def parse_or_generate_assignments(student: StudentProfile) -> list:
    """Phân tích danh sách bài tập an toàn (hỗ trợ JSON string/list) và tự sinh nếu rỗng."""
    if not student:
        return []
    raw_asms = getattr(student, "assignments", None)
    parsed_asms = []
    if isinstance(raw_asms, str):
        try:
            loaded = json.loads(raw_asms)
            if isinstance(loaded, list):
                parsed_asms = loaded
        except Exception:
            parsed_asms = []
    elif isinstance(raw_asms, list):
        parsed_asms = raw_asms

    if not parsed_asms:
        try:
            parsed_asms = generate_assignments_for_student(student)
        except Exception:
            parsed_asms = []
    return parsed_asms


def main():
    print("[MIGRATION] Bắt đầu cập nhật bài tập Elearning cá nhân hóa cho 20 sinh viên UTH...")
    db = SessionLocal()
    try:
        students = db.query(StudentProfile).all()
        total = len(students)
        print(f"[DATABASE] Tìm thấy {total} hồ sơ sinh viên trong CSDL.")

        for student in students:
            student.assignments = generate_assignments_for_student(student)

        db.commit()
        print(f"[SUCCESS] Đã cập nhật bài tập Elearning cho {total} sinh viên!")
    except Exception as e:
        db.rollback()
        print(f"[ERROR] Thất bại: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    main()
