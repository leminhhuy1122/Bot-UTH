import json
import sys
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from backend.app.core.security import hash_password
from backend.app.db.session import engine, Base, SessionLocal
from backend.app.models.user import User, StudentProfile
from backend.app.models.chat import Conversation
from backend.app.db.seed_student_assignments import generate_assignments_for_student
from backend.app.db.seed_student_other_fees import generate_other_fees_for_student


def score_to_letter(score10: float):
    if score10 >= 9.0:
        return "A+", 4.0
    elif score10 >= 8.5:
        return "A", 4.0
    elif score10 >= 8.0:
        return "B+", 3.5
    elif score10 >= 7.0:
        return "B", 3.0
    elif score10 >= 6.5:
        return "C+", 2.5
    elif score10 >= 5.5:
        return "C", 2.0
    elif score10 >= 5.0:
        return "D+", 1.5
    elif score10 >= 4.0:
        return "D", 1.0
    else:
        return "F", 0.0


def build_course_grade(code: str, name: str, credits: int, att: float, mid: float, fin: float) -> dict:
    score10 = round(att * 0.1 + mid * 0.3 + fin * 0.6, 2)
    letter, score4 = score_to_letter(score10)
    return {
        "code": code,
        "name": name,
        "credits": credits,
        "attendance": att,
        "midterm": mid,
        "finalExam": fin,
        "score10": score10,
        "scoreLetter": letter,
        "score4": score4,
        "status": "Đạt" if score10 >= 4.0 else "Chưa đạt",
    }


def compute_semester_summary(courses: list) -> tuple[float, float, int, int]:
    reg_credits = sum(c["credits"] for c in courses)
    passed_credits = sum(c["credits"] for c in courses if c["status"] == "Đạt")
    if reg_credits == 0:
        return 0.0, 0.0, 0, 0
    gpa10 = round(sum(c["score10"] * c["credits"] for c in courses) / reg_credits, 2)
    gpa4 = round(sum(c["score4"] * c.get("credits", 3) for c in courses) / reg_credits, 2)
    return gpa10, gpa4, reg_credits, passed_credits


# 20 hồ sơ sinh viên UTH hoàn toàn khác biệt về chuyên ngành, bảng điểm (môn đạt / chưa đạt),
# học phí, miễn giảm, công nợ, lịch học 3 cơ sở, quê quán và bài tập Elearning.
RAW_STUDENTS = [
    {
        "mssv": "056205001234",
        "name": "Nguyễn Văn A",
        "gender": "Nam",
        "birthDate": "15/08/2005",
        "birthPlace": "TP. Hồ Chí Minh",
        "educationLevel": "Đại học - chính quy",
        "phone": "0912 345 678",
        "cohort": "2023",
        "faculty": "Công nghệ thông tin",
        "major": "Công nghệ thông tin",
        "specialization": "Kỹ thuật Web & Hệ thống phân tán",
        "classId": "CN23CLC01",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 56,
        "requiredCredits": 145,
        "trainingPoint": 90,
        "cpa4": 3.58,
        "ranking": "Giỏi",
        "totalTuition": 14850000,
        "discountAmount": 0,
        "amountToPay": 14850000,
        "paidAmount": 14850000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "12/09/2026",
        "paymentMethod": "Cổng VNPay - Vietcombank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["A2.302", "Lab IT-204", "B1.105", "A3.401"],
        "days": ["T2", "T3", "T5", "T6"],
        "lecturers": ["TS. Trần Đình Hoàng", "ThS. Nguyễn Văn Toàn", "TS. Lê Minh Tuấn", "ThS. Phạm Ngọc Ánh"],
        "awards": "Sinh viên 5 tốt cấp Khoa CNTT 2025-2026",
        "extracurricular": "Thành viên CLB Lập trình Web & AI UTH",
        "currentSubjects": [
            "Lập trình Web nâng cao & Đồ án",
            "Trí tuệ nhân tạo & Khai phá dữ liệu",
            "Hệ quản trị CSDL chuyên sâu (PostgreSQL)",
            "Mạng máy tính & An toàn bảo mật",
        ],
        "upcomingSubjects": [
            "Phát triển ứng dụng Di động đa nền tảng",
            "Kiến trúc Microservices",
            "Điện toán đám mây AWS",
        ],
        "registeredSubjects": [
            "Lập trình Web nâng cao & Đồ án (3 TC)",
            "Trí tuệ nhân tạo & Khai phá dữ liệu (4 TC)",
            "Hệ quản trị CSDL chuyên sâu (3 TC)",
            "Mạng máy tính & An toàn bảo mật (3 TC)",
            "Kỹ năng nghề nghiệp & Khởi nghiệp (2 TC)",
        ],
        "prevCourses": [
            ("IT2011", "Cấu trúc dữ liệu & Giải thuật", 4, 10.0, 8.5, 9.0),
            ("IT2012", "Lập trình hướng đối tượng Java", 3, 10.0, 8.0, 8.5),
            ("MA2011", "Toán rời rạc & Lý thuyết đồ thị", 3, 9.0, 7.5, 8.0),
            ("EN2011", "Tiếng Anh chuyên ngành CNTT 1", 3, 10.0, 8.5, 9.0),
        ],
        "currCourses": [
            ("IT3041", "Lập trình Web nâng cao & Đồ án", 3, 10.0, 8.8, 9.2),
            ("IT3042", "Hệ quản trị CSDL chuyên sâu (PostgreSQL)", 3, 10.0, 8.5, 8.8),
            ("IT3043", "Trí tuệ nhân tạo & Khai phá dữ liệu", 4, 9.5, 8.2, 8.6),
            ("IT3044", "Mạng máy tính & An toàn bảo mật", 3, 10.0, 7.8, 8.2),
        ],
    },
    {
        "mssv": "056205008345",
        "name": "Trần Thị Bích Ngọc",
        "gender": "Nữ",
        "birthDate": "22/11/2005",
        "birthPlace": "Đà Nẵng",
        "educationLevel": "Đại học - chính quy",
        "phone": "0987 654 321",
        "cohort": "2023",
        "faculty": "Công nghệ thông tin",
        "major": "Kỹ thuật phần mềm",
        "specialization": "Đảm bảo chất lượng & Kiểm thử phần mềm",
        "classId": "SE23CLC01",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 60,
        "requiredCredits": 145,
        "trainingPoint": 95,
        "cpa4": 3.84,
        "ranking": "Xuất sắc",
        "totalTuition": 15120000,
        "discountAmount": 1500000,
        "amountToPay": 13620000,
        "paidAmount": 13620000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "scholarshipNote": "Học bổng Khuyến khích học tập loại Giỏi (1.500.000đ)",
        "paymentDate": "08/09/2026",
        "paymentMethod": "Ví MoMo - Liên kết Vietcombank",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["E2.104", "Lab SE-301", "E1.208", "E3.102"],
        "days": ["T2", "T4", "T5", "T7"],
        "lecturers": ["PGS.TS. Lê Hoàng Mai", "TS. Nguyễn Hữu Phước", "ThS. Đỗ Thị Mai Trâm", "TS. Võ Quốc Tuấn"],
        "awards": "Giải Nhì Olympic Tin học Sinh viên UTH 2026",
        "extracurricular": "Ban chủ nhiệm CLB Kiểm thử phần mềm & UI/UX",
        "currentSubjects": [
            "Kiểm thử phần mềm tự động",
            "Phân tích thiết kế hệ thống hướng đối tượng",
            "Lập trình React & Node.js nâng cao",
            "Xác suất thống kê ứng dụng",
        ],
        "upcomingSubjects": [
            "DevOps & CI/CD Pipeline",
            "Bảo mật ứng dụng Web",
            "Đồ án chuyên ngành KTPM",
        ],
        "registeredSubjects": [
            "Kiểm thử phần mềm tự động (3 TC)",
            "Phân tích thiết kế hệ thống (4 TC)",
            "Lập trình React & Node.js nâng cao (4 TC)",
            "Xác suất thống kê ứng dụng (3 TC)",
            "Tiếng Anh chuyên ngành KTPM (3 TC)",
        ],
        "prevCourses": [
            ("SE2011", "Nhập môn Công nghệ phần mềm", 3, 10.0, 9.0, 9.5),
            ("SE2012", "Thiết kế giao diện người dùng UI/UX", 3, 10.0, 9.2, 9.0),
            ("SE2013", "Quản lý cấu hình phần mềm Git", 2, 10.0, 8.8, 9.2),
            ("MA2021", "Đại số tuyến tính ứng dụng", 3, 10.0, 8.5, 8.8),
        ],
        "currCourses": [
            ("SE3011", "Kiểm thử phần mềm tự động", 3, 10.0, 9.4, 9.6),
            ("SE3012", "Phân tích thiết kế hệ thống hướng đối tượng", 4, 10.0, 9.0, 9.2),
            ("SE3013", "Lập trình React & Node.js nâng cao", 4, 10.0, 9.2, 9.4),
            ("SE3014", "Xác suất thống kê ứng dụng", 3, 9.5, 8.5, 8.8),
        ],
    },
    {
        "mssv": "056204001234",
        "name": "Lê Hoàng Minh",
        "gender": "Nam",
        "birthDate": "04/03/2004",
        "birthPlace": "Bình Dương",
        "educationLevel": "Đại học - chính quy",
        "phone": "0903 112 233",
        "cohort": "2022",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Logistics và Quản lý chuỗi cung ứng",
        "specialization": "Quản trị Kho vận & Chuỗi lạnh",
        "classId": "LG22A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 82,
        "requiredCredits": 145,
        "trainingPoint": 82,
        "cpa4": 3.02,
        "ranking": "Khá",
        "totalTuition": 12500000,
        "discountAmount": 0,
        "amountToPay": 12500000,
        "paidAmount": 7850000,
        "debtAmount": 4650000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "20/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản BIDV (Thanh toán một phần)",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["C1.203", "C2.105", "C1.304", "C3.201"],
        "days": ["T2", "T3", "T4", "T6"],
        "lecturers": ["TS. Nguyễn Thanh Hải", "ThS. Trần Bích Thủy", "TS. Phạm Văn Long", "ThS. Lê Quốc Việt"],
        "awards": "Tình nguyện viên xuất sắc Chiến dịch Mùa hè xanh 2025",
        "extracurricular": "CLB Logistics Trẻ UTH - Đội Điều phối sự kiện",
        "currentSubjects": [
            "Quản trị Kho bãi & Trung tâm phân phối",
            "Vận tải Đa phương thức Quốc tế",
            "Luật Hàng hải và Ngoại thương",
            "Quản trị chuỗi cung ứng xanh",
        ],
        "upcomingSubjects": [
            "Mô phỏng chuỗi cung ứng Arena",
            "Thực tập tốt nghiệp Logistics",
            "Khóa luận tốt nghiệp",
        ],
        "registeredSubjects": [
            "Quản trị Kho bãi & Trung tâm phân phối (3 TC)",
            "Vận tải Đa phương thức Quốc tế (3 TC)",
            "Luật Hàng hải và Ngoại thương (3 TC)",
            "Quản trị chuỗi cung ứng xanh (3 TC)",
        ],
        "prevCourses": [
            ("LG3011", "Quản trị Mua hàng & Nguồn cung ứng", 3, 9.0, 7.5, 8.0),
            ("LG3012", "Vận hành Cảng nội địa ICD", 3, 9.5, 8.0, 8.2),
            ("LG3013", "Kinh tế vi mô trong Vận tải", 3, 8.5, 7.0, 7.5),
            ("LG3014", "Thống kê kinh doanh Logistics", 3, 9.0, 7.2, 7.6),
        ],
        "currCourses": [
            ("LG4011", "Quản trị Kho bãi & Trung tâm phân phối", 3, 9.5, 7.8, 8.2),
            ("LG4012", "Vận tải Đa phương thức Quốc tế", 3, 9.0, 7.5, 7.8),
            ("LG4013", "Luật Hàng hải và Ngoại thương", 3, 5.0, 3.0, 3.5),  # Chưa đạt (F)
            ("LG4014", "Quản trị chuỗi cung ứng xanh", 3, 9.5, 8.0, 8.4),
        ],
    },
    {
        "mssv": "056204005678",
        "name": "Phạm Quỳnh Anh",
        "gender": "Nữ",
        "birthDate": "19/09/2004",
        "birthPlace": "Khánh Hòa",
        "educationLevel": "Đại học - chính quy",
        "phone": "0938 776 554",
        "cohort": "2022",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Quản trị kinh doanh vận tải",
        "specialization": "Marketing & Tài chính doanh nghiệp vận tải",
        "classId": "QT22CLC",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 88,
        "requiredCredits": 145,
        "trainingPoint": 88,
        "cpa4": 3.66,
        "ranking": "Giỏi",
        "totalTuition": 15480000,
        "discountAmount": 0,
        "amountToPay": 15480000,
        "paidAmount": 15480000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "09/09/2026",
        "paymentMethod": "Internet Banking Techcombank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["B2.201", "A1.305", "B3.104", "A2.206"],
        "days": ["T3", "T4", "T5", "T6"],
        "lecturers": ["PGS.TS. Đặng Minh Hiền", "ThS. Võ Thị Kim Chi", "TS. Nguyễn Hoàng Sơn", "ThS. Huỳnh Tấn Lực"],
        "awards": "Giải Ba Cuộc thi Tài năng Logistics Việt Nam vòng Trường",
        "extracurricular": "Phó Ban Truyền thông Liên chi hội Kinh tế vận tải",
        "currentSubjects": [
            "Quản trị Marketing dịch vụ vận tải",
            "Tài chính doanh nghiệp giao thông",
            "Nghiên cứu thị trường Logistics",
            "Kế toán vận tải chuyên sâu",
        ],
        "upcomingSubjects": [
            "Quản trị chiến lược vận tải",
            "Khởi sự doanh nghiệp giao thông",
        ],
        "registeredSubjects": [
            "Quản trị Marketing dịch vụ vận tải (3 TC)",
            "Tài chính doanh nghiệp giao thông (3 TC)",
            "Nghiên cứu thị trường Logistics (3 TC)",
            "Kế toán vận tải chuyên sâu (3 TC)",
        ],
        "prevCourses": [
            ("QT3011", "Quản trị học đại cương", 3, 10.0, 8.5, 9.0),
            ("QT3012", "Hành vi tổ chức trong doanh nghiệp", 3, 10.0, 8.8, 8.6),
            ("QT3013", "Kinh doanh vận tải hành khách công cộng", 3, 9.5, 8.2, 8.5),
            ("QT3014", "Phân tích báo cáo tài chính", 3, 10.0, 8.0, 8.5),
        ],
        "currCourses": [
            ("QT4021", "Quản trị Marketing dịch vụ vận tải", 3, 10.0, 9.0, 9.2),
            ("QT4022", "Tài chính doanh nghiệp giao thông", 3, 10.0, 8.5, 8.8),
            ("QT4023", "Nghiên cứu thị trường Logistics", 3, 9.5, 8.4, 8.7),
            ("QT4024", "Kế toán vận tải chuyên sâu", 3, 10.0, 8.0, 8.4),
        ],
    },
    {
        "mssv": "056203009988",
        "name": "Đỗ Tuấn Kiệt",
        "gender": "Nam",
        "birthDate": "10/05/2003",
        "birthPlace": "Đồng Nai",
        "educationLevel": "Đại học - chính quy",
        "phone": "0971 223 344",
        "cohort": "2021",
        "faculty": "Cơ khí",
        "major": "Kỹ thuật Ô tô",
        "specialization": "Chẩn đoán & Hệ thống điều khiển điện tử Ô tô",
        "classId": "OT21B",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 115,
        "requiredCredits": 150,
        "trainingPoint": 78,
        "cpa4": 2.86,
        "ranking": "Khá",
        "totalTuition": 13200000,
        "discountAmount": 0,
        "amountToPay": 13200000,
        "paidAmount": 10350000,
        "debtAmount": 2850000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "22/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản MB Bank (Thanh toán một phần)",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["Xưởng OT-101", "E4.202", "Xưởng ĐC-02", "E2.303"],
        "days": ["T2", "T4", "T5", "T6"],
        "lecturers": ["TS. Nguyễn Văn Dũng", "ThS. Trần Quốc Bảo", "TS. Lê Quang Huy", "ThS. Võ Minh Hải"],
        "awards": "Đạt chứng nhận Kỹ thuật viên chẩn đoán OBD-II cấp Khoa",
        "extracurricular": "Thành viên Đội Xe tiết kiệm nhiên liệu UTH Eco-Car",
        "currentSubjects": [
            "Hệ thống Điều khiển Điện tử trên Ô tô (ECU)",
            "Chẩn đoán kỹ thuật ô tô hiện đại",
            "Xưởng thực hành Động cơ đốt trong",
            "An toàn giao thông đường bộ & Kiểm định",
        ],
        "upcomingSubjects": [
            "Xe điện và Công nghệ Pin Hybrid",
            "Đồ án tốt nghiệp Kỹ thuật Ô tô",
        ],
        "registeredSubjects": [
            "Hệ thống ECU (3 TC)",
            "Chẩn đoán kỹ thuật ô tô (3 TC)",
            "Xưởng thực hành động cơ (3 TC)",
            "An toàn giao thông đường bộ (2 TC)",
        ],
        "prevCourses": [
            ("OT3101", "Sức bền vật liệu ô tô", 3, 6.0, 3.5, 3.0),  # Chưa đạt (F)
            ("OT3102", "Kết cấu và tính toán khung gầm", 3, 9.0, 7.5, 8.0),
            ("OT3103", "Truyền động thủy lực & Khí nén", 3, 8.5, 7.0, 7.5),
            ("OT3104", "Vẽ kỹ thuật CAD chuyên ngành ô tô", 2, 9.5, 8.0, 8.4),
        ],
        "currCourses": [
            ("OT4101", "Hệ thống Điều khiển Điện tử trên Ô tô (ECU)", 3, 9.0, 7.5, 8.0),
            ("OT4102", "Chẩn đoán kỹ thuật ô tô hiện đại", 3, 9.0, 7.8, 8.2),
            ("OT4103", "Xưởng thực hành Động cơ đốt trong", 3, 9.5, 8.2, 8.5),
            ("OT4104", "An toàn giao thông đường bộ & Kiểm định", 2, 9.0, 7.4, 7.6),
        ],
    },
    {
        "mssv": "056203007711",
        "name": "Vũ Minh Đạt",
        "gender": "Nam",
        "birthDate": "28/02/2003",
        "birthPlace": "Bà Rịa - Vũng Tàu",
        "educationLevel": "Đại học - chính quy",
        "phone": "0945 667 788",
        "cohort": "2021",
        "faculty": "Điện - Điện tử viễn thông",
        "major": "Kỹ thuật Điều khiển & Tự động hóa",
        "specialization": "Điều khiển PLC, SCADA & Robot công nghiệp",
        "classId": "TD21A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 118,
        "requiredCredits": 150,
        "trainingPoint": 86,
        "cpa4": 3.52,
        "ranking": "Giỏi",
        "totalTuition": 13450000,
        "discountAmount": 0,
        "amountToPay": 13450000,
        "paidAmount": 13450000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "11/09/2026",
        "paymentMethod": "Cổng VNPay - VietinBank",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["Lab PLC-201", "Lab Rob-103", "E1.305", "Lab CV-202"],
        "days": ["T2", "T3", "T5", "T7"],
        "lecturers": ["PGS.TS. Phạm Công Minh", "TS. Nguyễn Tấn Hưng", "ThS. Bùi Anh Khoa", "TS. Trần Ngọc Lâm"],
        "awards": "Giải Khuyến khích Robocon khu vực phía Nam 2026",
        "extracurricular": "Đội trưởng CLB Tự động hóa & Robot UTH",
        "currentSubjects": [
            "Lập trình PLC nâng cao & SCADA",
            "Hệ thống Robot công nghiệp",
            "Xử lý ảnh công nghiệp",
            "Đo lường & Cảm biến thông minh",
        ],
        "upcomingSubjects": [
            "Hệ thống nhúng IoT thông minh",
            "Đồ án tốt nghiệp Tự động hóa",
        ],
        "registeredSubjects": [
            "Lập trình PLC nâng cao & SCADA (3 TC)",
            "Hệ thống Robot công nghiệp (3 TC)",
            "Xử lý ảnh công nghiệp (3 TC)",
            "Đo lường & Cảm biến thông minh (3 TC)",
        ],
        "prevCourses": [
            ("TD3101", "Lý thuyết điều khiển tự động", 4, 9.5, 8.2, 8.6),
            ("TD3102", "Truyền động điện thông minh", 3, 9.0, 8.0, 8.4),
            ("TD3103", "Kỹ thuật điều khiển PID số", 3, 9.5, 8.5, 8.7),
            ("TD3104", "Mạng truyền thông công nghiệp Modbus/Profibus", 3, 10.0, 8.4, 8.8),
        ],
        "currCourses": [
            ("TD4101", "Lập trình PLC nâng cao & SCADA", 3, 10.0, 8.8, 9.2),
            ("TD4102", "Hệ thống Robot công nghiệp", 3, 9.5, 8.4, 8.6),
            ("TD4103", "Xử lý ảnh công nghiệp", 3, 10.0, 8.6, 9.0),
            ("TD4104", "Đo lường & Cảm biến thông minh", 3, 9.5, 8.0, 8.4),
        ],
    },
    {
        "mssv": "056205012301",
        "name": "Bùi Thảo Linh",
        "gender": "Nữ",
        "birthDate": "14/07/2005",
        "birthPlace": "Hải Phòng",
        "educationLevel": "Đại học - chính quy",
        "phone": "0966 334 455",
        "cohort": "2023",
        "faculty": "Hàng hải",
        "major": "Khoa học Hàng hải",
        "specialization": "Điều khiển tàu biển & An toàn hàng hải ECDIS",
        "classId": "HH23A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 52,
        "requiredCredits": 145,
        "trainingPoint": 91,
        "cpa4": 3.59,
        "ranking": "Giỏi",
        "totalTuition": 12180000,
        "discountAmount": 0,
        "amountToPay": 12180000,
        "paidAmount": 12180000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "14/09/2026",
        "paymentMethod": "Chuyển khoản Agribank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["Sim ECDIS-01", "A4.201", "B1.304", "Lab VHF-02"],
        "days": ["T2", "T3", "T4", "T6"],
        "lecturers": ["Thuyền trưởng. ThS. Trần Văn Bình", "TS. Nguyễn Hải Đăng", "TS. Hoàng Văn Thắng", "ThS. Lê Thu Hà"],
        "awards": "Sinh viên tiêu biểu khối Hàng hải học kỳ 2 năm học 2025-2026",
        "extracurricular": "Ban Chấp hành Đoàn Khoa Hàng hải",
        "currentSubjects": [
            "Hàng hải thiên văn & Định vị GPS",
            "Quy tắc phòng ngừa va chạm trên biển (COLREGs)",
            "Khí tượng thủy văn biển",
            "Tiếng Anh Hàng hải IMO SMCP",
        ],
        "upcomingSubjects": [
            "Vận hành radar và hải đồ điện tử ECDIS",
            "Thực tập đi biển tàu huấn luyện UTH",
        ],
        "registeredSubjects": [
            "Hàng hải thiên văn & Định vị GPS (3 TC)",
            "COLREGs (3 TC)",
            "Khí tượng thủy văn biển (2 TC)",
            "Tiếng Anh Hàng hải IMO SMCP (3 TC)",
        ],
        "prevCourses": [
            ("HH2011", "Địa văn hàng hải & Hải đồ giấy", 3, 10.0, 8.5, 8.8),
            ("HH2012", "Cấu tạo tàu & Thuyết tàu căn bản", 3, 9.5, 8.0, 8.4),
            ("HH2013", "Kỹ năng sinh tồn trên biển STCW", 2, 10.0, 8.8, 9.0),
            ("HH2014", "Công ước quốc tế SOLAS & MARPOL", 3, 9.5, 8.2, 8.6),
        ],
        "currCourses": [
            ("HH3011", "Hàng hải thiên văn & Định vị GPS", 3, 10.0, 8.6, 8.8),
            ("HH3012", "Quy tắc phòng ngừa va chạm trên biển (COLREGs)", 3, 10.0, 8.8, 9.0),
            ("HH3013", "Khí tượng thủy văn biển", 2, 9.5, 8.5, 9.0),
            ("HH3014", "Tiếng Anh Hàng hải IMO SMCP", 3, 10.0, 8.4, 8.8),
        ],
    },
    {
        "mssv": "056202003322",
        "name": "Hoàng Gia Bảo",
        "gender": "Nam",
        "birthDate": "09/10/2002",
        "birthPlace": "Cần Thơ",
        "educationLevel": "Đại học - chính quy",
        "phone": "0918 889 900",
        "cohort": "2020",
        "faculty": "Xây dựng giao thông",
        "major": "Kỹ thuật Xây dựng Cầu đường",
        "specialization": "Thiết kế Cầu dây văng & Kết cấu bê tông dự ứng lực",
        "classId": "CD20CLC",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 138,
        "requiredCredits": 145,
        "trainingPoint": 80,
        "cpa4": 3.24,
        "ranking": "Khá",
        "totalTuition": 7850000,
        "discountAmount": 0,
        "amountToPay": 7850000,
        "paidAmount": 7850000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "07/09/2026",
        "paymentMethod": "Cổng VNPay - Sacombank",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["C2.401", "Lab Midas-03", "C1.108", "C3.302"],
        "days": ["T3", "T5", "T6", "T7"],
        "lecturers": ["PGS.TS. Nguyễn Trọng Nghĩa", "TS. Phạm Đức Mạnh", "ThS. Võ Thành Long", "TS. Đặng Ngọc Sơn"],
        "awards": "Hoàn thành thực tập xuất sắc tại Ban QLDA Cầu Mỹ Thuận 2",
        "extracurricular": "Thành viên Hội Sinh viên Kỹ sư Cầu đường UTH",
        "currentSubjects": [
            "Thực tập tốt nghiệp hiện trường Cầu Mỹ Thuận 2",
            "Chuyên đề Kết cấu Cầu dây văng",
            "Đồ án Thiết kế Cầu Bê tông Cốt thép",
            "Tổ chức thi công công trình cầu",
        ],
        "upcomingSubjects": ["Bảo vệ Đồ án Tốt nghiệp Kỹ sư Cầu đường"],
        "registeredSubjects": [
            "Thực tập tốt nghiệp Cầu Mỹ Thuận 2 (4 TC)",
            "Chuyên đề Kết cấu Cầu dây văng (3 TC)",
            "Đồ án Thiết kế Cầu BTCT (2 TC)",
        ],
        "prevCourses": [
            ("CD3201", "Cơ học kết cấu nâng cao", 3, 9.0, 7.6, 8.0),
            ("CD3202", "Nền móng công trình cầu", 3, 9.5, 8.0, 8.2),
            ("CD3203", "Thiết kế đường ô tô & Nút giao", 3, 9.0, 7.4, 7.8),
            ("CD3204", "Vật liệu xây dựng cầu đường hiện đại", 2, 9.5, 7.8, 8.0),
        ],
        "currCourses": [
            ("CD4201", "Thực tập tốt nghiệp hiện trường Cầu Mỹ Thuận 2", 4, 10.0, 8.2, 8.6),
            ("CD4202", "Chuyên đề Kết cấu Cầu dây văng", 3, 9.5, 7.8, 8.0),
            ("CD4203", "Đồ án Thiết kế Cầu Bê tông Cốt thép", 2, 9.0, 8.0, 8.4),
            ("CD4204", "Tổ chức thi công công trình cầu", 2, 9.5, 7.5, 8.0),
        ],
    },
    {
        "mssv": "056205009912",
        "name": "Ngô Diệu Hương",
        "gender": "Nữ",
        "birthDate": "01/12/2005",
        "birthPlace": "Thừa Thiên Huế",
        "educationLevel": "Đại học - chính quy",
        "phone": "0934 556 677",
        "cohort": "2023",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Quản lý và Khai thác Cảng biển",
        "specialization": "Khai thác bến bãi container & Hệ thống Cảng thông minh TOS",
        "classId": "CB23A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 54,
        "requiredCredits": 145,
        "trainingPoint": 96,
        "cpa4": 3.88,
        "ranking": "Xuất sắc",
        "totalTuition": 12750000,
        "discountAmount": 2000000,
        "amountToPay": 10750000,
        "paidAmount": 10750000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "scholarshipNote": "Học bổng Khuyến khích học tập loại Xuất sắc (2.000.000đ)",
        "paymentDate": "05/09/2026",
        "paymentMethod": "Internet Banking Vietcombank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["A2.405", "B2.301", "Lab TOS-01", "A1.202"],
        "days": ["T2", "T3", "T5", "T6"],
        "lecturers": ["PGS.TS. Trần Thị Lan", "TS. Nguyễn Quốc Trung", "ThS. Phạm Minh Châu", "TS. Lê Văn Tùng"],
        "awards": "Top 1 GPA Khóa 2023 Khoa Kinh tế vận tải & Học bổng Tân Cảng",
        "extracurricular": "Chủ nhiệm CLB Nghiên cứu Cảng biển & Hàng hải trẻ",
        "currentSubjects": [
            "Khai thác bến bãi container cảng Cát Lái",
            "Quy hoạch và thiết kế hệ thống cảng biển",
            "Nghiệp vụ đại lý tàu biển",
            "Logistics cảng biển thông minh",
        ],
        "upcomingSubjects": [
            "Hệ thống phần mềm Cảng thông minh TOS",
            "Tiếng Anh chuyên ngành Cảng & Vận tải biển",
        ],
        "registeredSubjects": [
            "Khai thác bến bãi container (3 TC)",
            "Quy hoạch & thiết kế cảng biển (3 TC)",
            "Nghiệp vụ đại lý tàu biển (3 TC)",
            "Logistics cảng biển thông minh (3 TC)",
        ],
        "prevCourses": [
            ("CB2011", "Kinh tế biển & Chuỗi giá trị cảng", 3, 10.0, 9.2, 9.4),
            ("CB2012", "Công nghệ xếp dỡ & Thiết bị cảng", 3, 10.0, 9.0, 9.2),
            ("CB2013", "Thương mại hàng hải quốc tế", 3, 10.0, 8.8, 9.2),
            ("CB2014", "Tin học ứng dụng quản lý khai thác cảng", 3, 10.0, 9.4, 9.6),
        ],
        "currCourses": [
            ("CB3011", "Khai thác bến bãi container cảng Cát Lái", 3, 10.0, 9.2, 9.5),
            ("CB3012", "Quy hoạch và thiết kế hệ thống cảng biển", 3, 10.0, 9.0, 9.4),
            ("CB3013", "Nghiệp vụ đại lý tàu biển", 3, 10.0, 9.4, 9.5),
            ("CB3014", "Logistics cảng biển thông minh", 3, 10.0, 8.8, 9.0),
        ],
    },
    {
        "mssv": "056204008823",
        "name": "Phan Đình Trọng",
        "gender": "Nam",
        "birthDate": "17/04/2004",
        "birthPlace": "Nghệ An",
        "educationLevel": "Đại học - chính quy",
        "phone": "0977 114 455",
        "cohort": "2022",
        "faculty": "Công nghệ thông tin",
        "major": "An toàn thông tin",
        "specialization": "Pháp chứng số & Phân tích mã độc",
        "classId": "AT22A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 80,
        "requiredCredits": 145,
        "trainingPoint": 75,
        "cpa4": 2.94,
        "ranking": "Khá",
        "totalTuition": 12960000,
        "discountAmount": 0,
        "amountToPay": 12960000,
        "paidAmount": 6160000,
        "debtAmount": 6800000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "24/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản VPBank (Thanh toán một phần)",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["Lab Sec-401", "E3.204", "Lab Net-102", "E1.401"],
        "days": ["T2", "T4", "T6", "T7"],
        "lecturers": ["TS. Nguyễn Bảo Long", "ThS. Trần Mạnh Cường", "TS. Vũ Hoàng An", "ThS. Đinh Quang Trung"],
        "awards": "Top 10 CTF An toàn thông tin sinh viên khu vực phía Nam",
        "extracurricular": "Thành viên Đội tuyển ATTT UTH-Sec",
        "currentSubjects": [
            "Điều tra số học & Pháp chứng số (Digital Forensics)",
            "Bảo mật hệ thống mạng doanh nghiệp",
            "Mã độc & Kỹ thuật dịch ngược",
            "Mật mã học ứng dụng",
        ],
        "upcomingSubjects": [
            "Kiểm thử xâm nhập (Penetration Testing)",
            "An toàn điện toán đám mây Cloud Security",
        ],
        "registeredSubjects": [
            "Điều tra số học & Pháp chứng số (3 TC)",
            "Bảo mật hệ thống mạng doanh nghiệp (3 TC)",
            "Mã độc & Kỹ thuật dịch ngược (3 TC)",
            "Mật mã học ứng dụng (3 TC)",
        ],
        "prevCourses": [
            ("AT3011", "Hệ điều hành Linux & Bảo mật nhân", 3, 9.5, 8.0, 8.2),
            ("AT3012", "An toàn ứng dụng Web OWASP", 3, 9.0, 8.2, 8.5),
            ("AT3013", "Quản trị tường lửa & VPN", 3, 9.0, 7.6, 8.0),
            ("AT3014", "Lập trình hợp ngữ Assembly", 3, 8.5, 7.0, 7.4),
        ],
        "currCourses": [
            ("AT4011", "Điều tra số học & Pháp chứng số (Digital Forensics)", 3, 9.5, 8.0, 8.4),
            ("AT4012", "Bảo mật hệ thống mạng doanh nghiệp", 3, 9.0, 7.6, 8.0),
            ("AT4013", "Mã độc & Kỹ thuật dịch ngược", 3, 9.0, 7.4, 7.8),
            ("AT4014", "Mật mã học ứng dụng", 3, 4.5, 3.2, 3.0),  # Chưa đạt (F)
        ],
    },
    {
        "mssv": "056203001155",
        "name": "Trịnh Mỹ Duyên",
        "gender": "Nữ",
        "birthDate": "30/08/2003",
        "birthPlace": "Lâm Đồng",
        "educationLevel": "Đại học - chính quy",
        "phone": "0982 990 011",
        "cohort": "2021",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Kinh tế Vận tải biển quốc tế",
        "specialization": "Thuê tàu, Bảo hiểm P&I & Thanh toán quốc tế",
        "classId": "KT21CLC",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 122,
        "requiredCredits": 145,
        "trainingPoint": 98,
        "cpa4": 3.92,
        "ranking": "Xuất sắc",
        "totalTuition": 15900000,
        "discountAmount": 3200000,
        "amountToPay": 12700000,
        "paidAmount": 12700000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "scholarshipNote": "Học bổng Toàn phần Khuyến khích Tài năng (3.200.000đ)",
        "paymentDate": "04/09/2026",
        "paymentMethod": "Cổng VNPay - Vietcombank Priority",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["A1.402", "B2.106", "A3.205", "B1.202"],
        "days": ["T2", "T3", "T5", "T6"],
        "lecturers": ["GS.TS. Lê Văn Hùng", "PGS.TS. Ngô Thị Thu", "TS. Trần Minh Hiếu", "ThS. Đặng Kiều Oanh"],
        "awards": "Sinh viên 5 tốt cấp Thành phố 2026 & Thủ khoa tạm thời K21",
        "extracurricular": "Cố vấn học thuật CLB Tiếng Anh Thương mại Hàng hải",
        "currentSubjects": [
            "Thị trường thuê tàu & Mua bán tàu biển quốc tế",
            "Bảo hiểm Hàng hải P&I",
            "Tài trợ thương mại quốc tế Incoterms 2020",
            "Kinh tế vận tải biển quốc tế",
        ],
        "upcomingSubjects": [
            "Khóa luận tốt nghiệp Kinh tế biển",
            "Thực tập tại Tổng công ty Tân Cảng Sài Gòn",
        ],
        "registeredSubjects": [
            "Thị trường thuê tàu & Mua bán tàu biển (3 TC)",
            "Bảo hiểm Hàng hải P&I (3 TC)",
            "Tài trợ thương mại Incoterms 2020 (3 TC)",
            "Kinh tế vận tải biển quốc tế (3 TC)",
        ],
        "prevCourses": [
            ("KT3101", "Luật thương mại quốc tế WTO", 3, 10.0, 9.4, 9.6),
            ("KT3102", "Tỷ giá hối đoái & Thanh toán L/C", 3, 10.0, 9.2, 9.4),
            ("KT3103", "Địa lý kinh tế tuyến hàng hải thế giới", 3, 10.0, 9.0, 9.2),
            ("KT3104", "Quản trị rủi ro chuỗi cung ứng biển", 3, 10.0, 9.5, 9.5),
        ],
        "currCourses": [
            ("KT4101", "Thị trường thuê tàu & Mua bán tàu biển quốc tế", 3, 10.0, 9.4, 9.6),
            ("KT4102", "Bảo hiểm Hàng hải P&I", 3, 10.0, 9.5, 9.7),
            ("KT4103", "Tài trợ thương mại quốc tế Incoterms 2020", 3, 10.0, 9.2, 9.5),
            ("KT4104", "Kinh tế vận tải biển quốc tế", 3, 10.0, 9.0, 9.4),
        ],
    },
    {
        "mssv": "056205006677",
        "name": "Dương Quốc Huy",
        "gender": "Nam",
        "birthDate": "06/01/2005",
        "birthPlace": "Long An",
        "educationLevel": "Đại học - chính quy",
        "phone": "0915 224 466",
        "cohort": "2023",
        "faculty": "Cơ khí",
        "major": "Kỹ thuật Cơ điện tử",
        "specialization": "Hệ thống nhúng STM32 & Điều khiển truyền động",
        "classId": "CĐT23A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 48,
        "requiredCredits": 145,
        "trainingPoint": 72,
        "cpa4": 2.68,
        "ranking": "Trung bình khá",
        "totalTuition": 12350000,
        "discountAmount": 0,
        "amountToPay": 12350000,
        "paidAmount": 9000000,
        "debtAmount": 3350000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "21/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản ACB (Thanh toán một phần)",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["Lab MCU-102", "E2.205", "Xưởng CK-03", "E4.104"],
        "days": ["T2", "T3", "T5", "T7"],
        "lecturers": ["TS. Lê Thanh Tùng", "ThS. Nguyễn Đức Thắng", "TS. Phạm Minh Quang", "ThS. Đỗ Văn Hùng"],
        "awards": "Tham gia Workshop Thiết kế mạch ARM STM32",
        "extracurricular": "Thành viên CLB Cơ điện tử sáng tạo",
        "currentSubjects": [
            "Kỹ thuật vi xử lý ARM STM32",
            "Nguyên lý máy & Chi tiết máy",
            "Điện tử công suất trong điều khiển động cơ",
            "Vật liệu cơ khí & Xử lý nhiệt",
        ],
        "upcomingSubjects": [
            "Thiết kế hệ thống Cơ điện tử CAD/CAM",
            "Thực hành gia công CNC",
        ],
        "registeredSubjects": [
            "Kỹ thuật vi xử lý ARM STM32 (3 TC)",
            "Nguyên lý máy & Chi tiết máy (3 TC)",
            "Điện tử công suất (3 TC)",
            "Vật liệu cơ khí (2 TC)",
        ],
        "prevCourses": [
            ("CDT2011", "Vẽ kỹ thuật & AutoCAD 2D", 3, 9.0, 7.2, 7.5),
            ("CDT2012", "Cơ lý thuyết tĩnh học & động học", 3, 8.5, 6.5, 7.0),
            ("CDT2013", "Mạch điện & Linh kiện bán dẫn", 3, 8.5, 6.8, 7.2),
            ("CDT2014", "Lập trình C cho kỹ sư cơ khí", 3, 9.0, 7.5, 7.8),
        ],
        "currCourses": [
            ("CDT3011", "Kỹ thuật vi xử lý ARM STM32", 3, 9.0, 7.4, 7.8),
            ("CDT3012", "Nguyên lý máy & Chi tiết máy", 3, 8.5, 6.8, 7.2),
            ("CDT3013", "Điện tử công suất trong điều khiển động cơ", 3, 5.0, 3.0, 3.2),  # Chưa đạt (F)
            ("CDT3014", "Vật liệu cơ khí & Xử lý nhiệt", 2, 9.0, 7.2, 7.4),
        ],
    },
    {
        "mssv": "056204004488",
        "name": "Nguyễn Thùy Trang",
        "gender": "Nữ",
        "birthDate": "12/06/2004",
        "birthPlace": "Tiền Giang",
        "educationLevel": "Đại học - chính quy",
        "phone": "0936 889 911",
        "cohort": "2022",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Vận tải Đa phương thức",
        "specialization": "Khai báo Hải quan điện tử & Giao nhận Quốc tế",
        "classId": "VT22B",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 85,
        "requiredCredits": 145,
        "trainingPoint": 89,
        "cpa4": 3.63,
        "ranking": "Giỏi",
        "totalTuition": 12640000,
        "discountAmount": 0,
        "amountToPay": 12640000,
        "paidAmount": 12640000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "10/09/2026",
        "paymentMethod": "Ví MoMo - Ngân hàng BIDV",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["C1.402", "Lab VNACCS-01", "C2.301", "C3.105"],
        "days": ["T2", "T4", "T5", "T6"],
        "lecturers": ["TS. Võ Thị Thanh Thảo", "ThS. Nguyễn Minh Trí", "TS. Hoàng Gia Khánh", "ThS. Lê Hải Yến"],
        "awards": "Chứng chỉ nghiệp vụ Khai báo Hải quan xuất sắc",
        "extracurricular": "Phó CLB Vận tải & Giao nhận Quốc tế UTH",
        "currentSubjects": [
            "Hải quan điện tử VNACCS",
            "Giao nhận hàng hóa quốc tế FIATA",
            "Quản trị vận tải đường bộ & đường sắt",
            "Quản trị đội xe & An toàn vận hành",
        ],
        "upcomingSubjects": [
            "Tối ưu hóa mạng lưới vận tải",
            "Khóa luận tốt nghiệp Vận tải",
        ],
        "registeredSubjects": [
            "Hải quan điện tử VNACCS (3 TC)",
            "Giao nhận hàng hóa quốc tế FIATA (3 TC)",
            "Vận tải đường bộ & đường sắt (3 TC)",
            "Quản trị đội xe (3 TC)",
        ],
        "prevCourses": [
            ("VT3011", "Vận tải đường sắt & Metro đô thị", 3, 10.0, 8.5, 8.8),
            ("VT3012", "Nghiệp vụ xuất nhập khẩu nâng cao", 3, 10.0, 8.8, 9.0),
            ("VT3013", "Bảo hiểm hàng hóa xuất nhập khẩu", 3, 9.5, 8.2, 8.5),
            ("VT3014", "Đàm phán hợp đồng vận tải quốc tế", 3, 10.0, 8.6, 8.9),
        ],
        "currCourses": [
            ("VT4011", "Hải quan điện tử VNACCS", 3, 10.0, 8.8, 9.1),
            ("VT4012", "Giao nhận hàng hóa quốc tế FIATA", 3, 10.0, 8.6, 9.0),
            ("VT4013", "Quản trị vận tải đường bộ & đường sắt", 3, 9.5, 8.4, 8.6),
            ("VT4014", "Quản trị đội xe & An toàn vận hành", 3, 10.0, 8.2, 8.5),
        ],
    },
    {
        "mssv": "056205002233",
        "name": "Đặng Hữu Tài",
        "gender": "Nam",
        "birthDate": "25/10/2005",
        "birthPlace": "Quảng Nam",
        "educationLevel": "Đại học - chính quy",
        "phone": "0908 445 566",
        "cohort": "2023",
        "faculty": "Công nghệ thông tin",
        "major": "Khoa học Dữ liệu & Trí tuệ Nhân tạo",
        "specialization": "Học sâu (Deep Learning), NLP & Giao thông thông minh",
        "classId": "DS23CLC",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 53,
        "requiredCredits": 145,
        "trainingPoint": 93,
        "cpa4": 3.74,
        "ranking": "Giỏi",
        "totalTuition": 16200000,
        "discountAmount": 2750000,
        "amountToPay": 13450000,
        "paidAmount": 13450000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "scholarshipNote": "Học bổng Tài năng AI & Khoa học Dữ liệu (2.750.000đ)",
        "paymentDate": "06/09/2026",
        "paymentMethod": "Cổng VNPay - TPBank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["Lab AI-501", "A3.304", "Lab BigData-02", "B2.208"],
        "days": ["T2", "T3", "T4", "T6"],
        "lecturers": ["PGS.TS. Huỳnh Tấn Dũng", "TS. Nguyễn Hoàng Bảo", "TS. Lê Anh Kiệt", "ThS. Võ Thị Thanh Tâm"],
        "awards": "Giải Nhất Hackathon Giao thông thông minh UTH 2026",
        "extracurricular": "Trưởng nhóm Nghiên cứu NLP & Thị giác máy tính",
        "currentSubjects": [
            "Học sâu (Deep Learning) & Xử lý ngôn ngữ tự nhiên",
            "Kỹ thuật dữ liệu lớn (Big Data Spark)",
            "Học máy ứng dụng trong Giao thông thông minh",
            "Thống kê Bayes nâng cao",
        ],
        "upcomingSubjects": [
            "Hệ thống thị giác máy tính Computer Vision",
            "Đồ án Trí tuệ nhân tạo chuyên sâu",
        ],
        "registeredSubjects": [
            "Deep Learning & NLP (4 TC)",
            "Big Data Spark (3 TC)",
            "Học máy giao thông thông minh (3 TC)",
            "Thống kê Bayes nâng cao (3 TC)",
        ],
        "prevCourses": [
            ("DS2011", "Toán tối ưu cho Khoa học Dữ liệu", 3, 10.0, 8.8, 9.0),
            ("DS2012", "Lập trình Python & Thư viện NumPy/Pandas", 3, 10.0, 9.2, 9.4),
            ("DS2013", "Khai phá dữ liệu & Trực quan hóa", 3, 10.0, 8.5, 8.8),
            ("DS2014", "Kho dữ liệu & OLAP", 3, 9.5, 8.4, 8.7),
        ],
        "currCourses": [
            ("DS3011", "Học sâu (Deep Learning) & Xử lý ngôn ngữ tự nhiên", 4, 10.0, 9.0, 9.4),
            ("DS3012", "Kỹ thuật dữ liệu lớn (Big Data Spark)", 3, 10.0, 8.8, 9.0),
            ("DS3013", "Học máy ứng dụng trong Giao thông thông minh", 3, 10.0, 9.2, 9.2),
            ("DS3014", "Thống kê Bayes nâng cao", 3, 9.5, 8.2, 8.5),
        ],
    },
    {
        "mssv": "056203008899",
        "name": "Lý Thanh Vân",
        "gender": "Nữ",
        "birthDate": "18/03/2003",
        "birthPlace": "Kiên Giang",
        "educationLevel": "Đại học - chính quy",
        "phone": "0944 112 288",
        "cohort": "2021",
        "faculty": "Hàng hải",
        "major": "Kỹ thuật Tàu thủy",
        "specialization": "Thiết kế vỏ tàu Maxsurf & Kết cấu tàu biển",
        "classId": "TT21A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 116,
        "requiredCredits": 150,
        "trainingPoint": 87,
        "cpa4": 3.50,
        "ranking": "Giỏi",
        "totalTuition": 13680000,
        "discountAmount": 0,
        "amountToPay": 13680000,
        "paidAmount": 13680000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "13/09/2026",
        "paymentMethod": "Internet Banking Vietcombank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["Lab CAD-Tàu01", "A2.104", "B3.202", "A4.303"],
        "days": ["T3", "T4", "T5", "T7"],
        "lecturers": ["PGS.TS. Đỗ Văn Long", "TS. Nguyễn Hoàng Sơn", "ThS. Trần Minh Đức", "TS. Lê Quang Huy"],
        "awards": "Giải Nhì Nghiên cứu khoa học sinh viên Khoa Hàng hải",
        "extracurricular": "Thành viên Nhóm mô hình tàu thủy UTH-Ship",
        "currentSubjects": [
            "Thiết kế thân tàu thủy bằng phần mềm Maxsurf",
            "Sức bền kết cấu tàu thủy",
            "Hệ thống động lực và chân vịt tàu",
            "An toàn hàng hải SOLAS & Chống chìm",
        ],
        "upcomingSubjects": [
            "Công nghệ đóng và sửa chữa tàu thủy tại Nhà máy Ba Son",
            "Đồ án tốt nghiệp Kỹ thuật Tàu thủy",
        ],
        "registeredSubjects": [
            "Thiết kế thân tàu Maxsurf (3 TC)",
            "Sức bền kết cấu tàu thủy (3 TC)",
            "Hệ thống động lực & chân vịt (3 TC)",
            "An toàn hàng hải SOLAS (2 TC)",
        ],
        "prevCourses": [
            ("TT3101", "Thủy tĩnh & Ổn định tàu thủy", 3, 10.0, 8.4, 8.6),
            ("TT3102", "Sức cản & Đẩy tàu thủy", 3, 9.5, 8.2, 8.5),
            ("TT3103", "Công nghệ hàn vỏ tàu thép", 3, 9.5, 8.0, 8.4),
            ("TT3104", "Trang thiết bị boong tàu biển", 2, 10.0, 8.5, 8.8),
        ],
        "currCourses": [
            ("TT4101", "Thiết kế thân tàu thủy bằng phần mềm Maxsurf", 3, 10.0, 8.6, 8.9),
            ("TT4102", "Sức bền kết cấu tàu thủy", 3, 9.5, 8.2, 8.5),
            ("TT4103", "Hệ thống động lực và chân vịt tàu", 3, 9.5, 8.4, 8.6),
            ("TT4104", "An toàn hàng hải SOLAS & Chống chìm", 2, 10.0, 8.8, 9.0),
        ],
    },
    {
        "mssv": "056202007744",
        "name": "Huỳnh Tấn Phát",
        "gender": "Nam",
        "birthDate": "02/09/2002",
        "birthPlace": "Bến Tre",
        "educationLevel": "Đại học - chính quy",
        "phone": "0972 554 433",
        "cohort": "2020",
        "faculty": "Xây dựng giao thông",
        "major": "Kỹ thuật Công trình Thủy",
        "specialization": "Đê chắn sóng, Kè bảo vệ bờ & Cảng nước sâu",
        "classId": "CT20A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 134,
        "requiredCredits": 145,
        "trainingPoint": 81,
        "cpa4": 2.95,
        "ranking": "Khá",
        "totalTuition": 8120000,
        "discountAmount": 0,
        "amountToPay": 8120000,
        "paidAmount": 6670000,
        "debtAmount": 1450000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "25/09/2026 (Đợt 1)",
        "paymentMethod": "Ví MoMo (Thanh toán một phần)",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["C1.201", "Lab Plaxis-02", "C2.204", "C3.101"],
        "days": ["T2", "T3", "T5", "T6"],
        "lecturers": ["TS. Nguyễn Thanh Bình", "ThS. Lê Công Minh", "PGS.TS. Võ Trọng Hiếu", "TS. Trần Văn Thành"],
        "awards": "Hoàn thành thực tập hiện trường Cảng Cái Mép - Thị Vải",
        "extracurricular": "Thành viên CLB Thủy công & Cảng biển UTH",
        "currentSubjects": [
            "Chuyên đề Thiết kế đê chắn sóng & kè sông",
            "Thực tập tốt nghiệp Cảng Cái Mép - Thị Vải",
            "Thủy lực công trình biển & Sông ngòi",
            "Công trình bến cảng tường cừ",
        ],
        "upcomingSubjects": ["Bảo vệ đồ án tốt nghiệp Kỹ sư Công trình Thủy"],
        "registeredSubjects": [
            "Thiết kế đê chắn sóng & kè sông (3 TC)",
            "Thực tập tốt nghiệp Cái Mép (4 TC)",
            "Thủy lực công trình biển (3 TC)",
            "Công trình bến cảng tường cừ (2 TC)",
        ],
        "prevCourses": [
            ("CT3201", "Địa chất công trình biển", 3, 9.0, 7.5, 8.0),
            ("CT3202", "Kỹ thuật nạo vét luồng tàu", 3, 9.0, 7.8, 8.1),
            ("CT3203", "Kết cấu bê tông cốt thép thủy công", 3, 8.5, 7.4, 7.6),
            ("CT3204", "Động lực học sóng và thủy triều", 3, 9.0, 7.6, 8.0),
        ],
        "currCourses": [
            ("CT4201", "Chuyên đề Thiết kế đê chắn sóng & kè sông", 3, 9.5, 8.0, 8.2),
            ("CT4202", "Thực tập tốt nghiệp Cảng Cái Mép - Thị Vải", 4, 10.0, 8.2, 8.4),
            ("CT4203", "Thủy lực công trình biển & Sông ngòi", 3, 5.5, 3.0, 3.4),  # Chưa đạt (F)
            ("CT4204", "Công trình bến cảng tường cừ", 2, 9.0, 7.6, 8.0),
        ],
    },
    {
        "mssv": "056205001122",
        "name": "Tạ Khánh Ly",
        "gender": "Nữ",
        "birthDate": "16/08/2005",
        "birthPlace": "Hà Nội",
        "educationLevel": "Đại học - chính quy",
        "phone": "0969 778 899",
        "cohort": "2023",
        "faculty": "Kinh tế vận tải & Logistics",
        "major": "Thương mại điện tử Logistics",
        "specialization": "Chuỗi cung ứng O2O, Fintech & Fulfillment",
        "classId": "TM23CLC",
        "trainingType": "Chất lượng cao",
        "accumulatedCredits": 52,
        "requiredCredits": 145,
        "trainingPoint": 94,
        "cpa4": 3.79,
        "ranking": "Xuất sắc",
        "totalTuition": 15300000,
        "discountAmount": 4500000,
        "amountToPay": 10800000,
        "paidAmount": 10800000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "scholarshipNote": "Học bổng Doanh nghiệp Logistics & TMĐT (4.500.000đ)",
        "paymentDate": "03/09/2026",
        "paymentMethod": "Cổng VNPay - Techcombank",
        "campus": "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)",
        "rooms": ["A2.501", "Lab Ecom-02", "B1.404", "A3.106"],
        "days": ["T2", "T4", "T5", "T6"],
        "lecturers": ["TS. Nguyễn Phương Thảo", "ThS. Trần Gia Bảo", "TS. Lê Minh Ngọc", "ThS. Phạm Quốc Huy"],
        "awards": "Quán quân Cuộc thi Ý tưởng Thương mại điện tử Xuyên biên giới 2026",
        "extracurricular": "Founder CLB E-Commerce & Digital Logistics UTH",
        "currentSubjects": [
            "Quản trị kênh phân phối Omni-channel",
            "Hệ thống thanh toán số Fintech & Blockchain",
            "Phân tích hành vi khách hàng trực tuyến",
            "Digital Marketing & Tăng trưởng sàn",
        ],
        "upcomingSubjects": [
            "Quản trị Fulfillment cho sàn TMĐT Shopee/Lazada",
            "Kinh doanh quốc tế xuyên biên giới Cross-border",
        ],
        "registeredSubjects": [
            "Quản trị kênh phân phối Omni-channel (3 TC)",
            "Thanh toán số Fintech & Blockchain (3 TC)",
            "Phân tích hành vi khách hàng (3 TC)",
            "Digital Marketing & Tăng trưởng sàn (3 TC)",
        ],
        "prevCourses": [
            ("TM2011", "Nhập môn Thương mại điện tử", 3, 10.0, 9.0, 9.4),
            ("TM2012", "Quản trị tồn kho đa kho vùng", 3, 10.0, 8.8, 9.0),
            ("TM2013", "Thiết kế Website bán hàng & SEO", 3, 10.0, 9.2, 9.2),
            ("TM2014", "Pháp luật giao dịch điện tử", 2, 10.0, 8.6, 8.8),
        ],
        "currCourses": [
            ("TM3011", "Quản trị kênh phân phối Omni-channel", 3, 10.0, 9.0, 9.4),
            ("TM3012", "Hệ thống thanh toán số Fintech & Blockchain", 3, 10.0, 9.2, 9.4),
            ("TM3013", "Phân tích hành vi khách hàng trực tuyến", 3, 10.0, 8.8, 9.2),
            ("TM3014", "Digital Marketing & Tăng trưởng sàn", 3, 9.5, 8.8, 9.0),
        ],
    },
    {
        "mssv": "056204009944",
        "name": "Mai Xuân Trường",
        "gender": "Nam",
        "birthDate": "23/07/2004",
        "birthPlace": "Thanh Hóa",
        "educationLevel": "Đại học - chính quy",
        "phone": "0917 665 544",
        "cohort": "2022",
        "faculty": "Điện - Điện tử viễn thông",
        "major": "Kỹ thuật Điện tử - Viễn thông",
        "specialization": "Truyền thông vô tuyến 5G & Thiết kế mạch RF",
        "classId": "VT22A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 81,
        "requiredCredits": 145,
        "trainingPoint": 84,
        "cpa4": 3.04,
        "ranking": "Khá",
        "totalTuition": 12840000,
        "discountAmount": 0,
        "amountToPay": 12840000,
        "paidAmount": 7090000,
        "debtAmount": 5750000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "23/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản Sacombank (Thanh toán một phần)",
        "campus": "Cơ sở 2 (Số 10 Trương Văn Hải, TP. Thủ Đức)",
        "rooms": ["Lab RF-203", "E2.401", "Lab DSP-105", "E3.302"],
        "days": ["T2", "T3", "T5", "T7"],
        "lecturers": ["TS. Ngô Minh Tân", "ThS. Bùi Xuân Hùng", "TS. Đặng Quốc Việt", "ThS. Nguyễn Thị Thu Hiền"],
        "awards": "Giải Ba Cuộc thi Thiết kế Anten và Mạch cao tần UTH",
        "extracurricular": "Thành viên Nhóm nghiên cứu Truyền thông không dây 5G",
        "currentSubjects": [
            "Thông tin vô tuyến 5G/6G",
            "Xử lý tín hiệu số DSP",
            "Thiết kế mạch vi dải cao tần RF",
            "Truyền dẫn số & Mã hóa kênh",
        ],
        "upcomingSubjects": [
            "Hệ thống mạng quang WDM",
            "Đồ án Viễn thông ứng dụng giao thông",
        ],
        "registeredSubjects": [
            "Thông tin vô tuyến 5G/6G (3 TC)",
            "Xử lý tín hiệu số DSP (3 TC)",
            "Thiết kế mạch vi dải cao tần RF (3 TC)",
            "Truyền dẫn số & Mã hóa kênh (3 TC)",
        ],
        "prevCourses": [
            ("VT3201", "Trường điện từ & Siêu cao tần", 3, 5.5, 3.0, 3.5),  # Chưa đạt (F)
            ("VT3202", "Kỹ thuật xung số & FPGA", 3, 9.5, 8.0, 8.4),
            ("VT3203", "Mạng viễn thông thế hệ mới NGN", 3, 9.0, 7.8, 8.2),
            ("VT3204", "Điện tử tương tự nâng cao", 3, 9.0, 7.6, 8.0),
        ],
        "currCourses": [
            ("VT4201", "Thông tin vô tuyến 5G/6G", 3, 9.5, 8.0, 8.4),
            ("VT4202", "Xử lý tín hiệu số DSP", 3, 9.5, 7.8, 8.2),
            ("VT4203", "Thiết kế mạch vi dải cao tần RF", 3, 9.0, 8.2, 8.4),
            ("VT4204", "Truyền dẫn số & Mã hóa kênh", 3, 9.5, 8.4, 8.6),
        ],
    },
    {
        "mssv": "056205004455",
        "name": "Cao Thị Mai",
        "gender": "Nữ",
        "birthDate": "08/04/2005",
        "birthPlace": "Bình Định",
        "educationLevel": "Đại học - chính quy",
        "phone": "0984 332 211",
        "cohort": "2023",
        "faculty": "Xây dựng giao thông",
        "major": "Kinh tế Xây dựng & Quản lý dự án",
        "specialization": "Dự toán công trình, Hợp đồng FIDIC & Đấu thầu",
        "classId": "KX23B",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 51,
        "requiredCredits": 145,
        "trainingPoint": 90,
        "cpa4": 3.60,
        "ranking": "Giỏi",
        "totalTuition": 12420000,
        "discountAmount": 0,
        "amountToPay": 12420000,
        "paidAmount": 12420000,
        "debtAmount": 0,
        "tuitionStatus": "Đã hoàn thành",
        "paymentDate": "10/09/2026",
        "paymentMethod": "Internet Banking BIDV",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["C2.104", "Lab Dự toán-01", "C1.305", "C3.208"],
        "days": ["T2", "T4", "T5", "T6"],
        "lecturers": ["TS. Trương Công Vinh", "ThS. Nguyễn Thị Kim Oanh", "TS. Lê Văn Hưng", "ThS. Phạm Hồng Phúc"],
        "awards": "Giải Nhì Hội thi Lập dự toán & Đấu thầu xây dựng qua mạng",
        "extracurricular": "Ủy viên Ban Chấp hành Hội Sinh viên Cơ sở 3",
        "currentSubjects": [
            "Định giá xây dựng và lập dự toán công trình Giao thông",
            "Quản lý hợp đồng xây dựng FIDIC",
            "Kinh tế đầu tư dự án hạ tầng PPP",
            "Luật đấu thầu xây dựng qua mạng",
        ],
        "upcomingSubjects": [
            "Phần mềm quản lý tiến độ Primavera P6/MS Project",
            "Thực tập định giá dự án",
        ],
        "registeredSubjects": [
            "Định giá & lập dự toán công trình (3 TC)",
            "Quản lý hợp đồng FIDIC (3 TC)",
            "Kinh tế đầu tư dự án hạ tầng PPP (3 TC)",
            "Luật đấu thầu xây dựng (2 TC)",
        ],
        "prevCourses": [
            ("KX2011", "Kinh tế xây dựng cơ bản", 3, 10.0, 8.4, 8.6),
            ("KX2012", "Đọc bản vẽ & Đo bóc khối lượng BIM", 3, 10.0, 8.6, 8.9),
            ("KX2013", "Kế toán doanh nghiệp xây lắp", 3, 9.5, 8.0, 8.4),
            ("KX2014", "Pháp luật đầu tư công", 2, 10.0, 8.5, 8.8),
        ],
        "currCourses": [
            ("KX3011", "Định giá xây dựng và lập dự toán công trình Giao thông", 3, 10.0, 8.6, 9.0),
            ("KX3012", "Quản lý hợp đồng xây dựng FIDIC", 3, 10.0, 8.8, 9.0),
            ("KX3013", "Kinh tế đầu tư dự án hạ tầng PPP", 3, 9.5, 8.2, 8.6),
            ("KX3014", "Luật đấu thầu xây dựng qua mạng", 2, 10.0, 8.5, 8.8),
        ],
    },
    {
        "mssv": "056204003311",
        "name": "Lương Gia Khiêm",
        "gender": "Nam",
        "birthDate": "29/12/2004",
        "birthPlace": "Tây Ninh",
        "educationLevel": "Đại học - chính quy",
        "phone": "0909 887 766",
        "cohort": "2022",
        "faculty": "Xây dựng giao thông",
        "major": "Kỹ thuật Môi trường Đô thị & Giao thông",
        "specialization": "Đánh giá tác động môi trường ĐTM & Xử lý nước thải",
        "classId": "MT22A",
        "trainingType": "Chính quy chuẩn",
        "accumulatedCredits": 79,
        "requiredCredits": 145,
        "trainingPoint": 79,
        "cpa4": 2.78,
        "ranking": "Khá",
        "totalTuition": 13050000,
        "discountAmount": 0,
        "amountToPay": 13050000,
        "paidAmount": 4950000,
        "debtAmount": 8100000,
        "tuitionStatus": "Còn nợ",
        "paymentDate": "26/09/2026 (Đợt 1)",
        "paymentMethod": "Chuyển khoản Vietcombank (Thanh toán một phần)",
        "campus": "Cơ sở 3 (Số 70 Tô Ký, Quận 12)",
        "rooms": ["Lab Env-102", "C1.209", "C2.304", "Lab Chem-01"],
        "days": ["T2", "T3", "T4", "T6"],
        "lecturers": ["TS. Nguyễn Thị Lan Anh", "ThS. Võ Hoàng Nam", "TS. Lê Đức Thịnh", "ThS. Trần Minh Khoa"],
        "awards": "Tình nguyện viên Chiến dịch Ngày Chủ nhật Xanh UTH",
        "extracurricular": "Thành viên CLB Môi trường & Giao thông Xanh",
        "currentSubjects": [
            "Đánh giá tác động môi trường các dự án Giao thông (ĐTM)",
            "Kiểm soát ô nhiễm không khí và tiếng ồn đô thị",
            "Xử lý nước thải giao thông và trạm dừng nghỉ",
            "Quan trắc chất lượng nước mặt",
        ],
        "upcomingSubjects": [
            "Mô hình hóa chất lượng không khí AERMOD",
            "Đồ án Kỹ thuật môi trường giao thông",
        ],
        "registeredSubjects": [
            "ĐTM dự án giao thông (3 TC)",
            "Kiểm soát ô nhiễm không khí & tiếng ồn (3 TC)",
            "Xử lý nước thải giao thông (3 TC)",
            "Quan trắc chất lượng nước mặt (2 TC)",
        ],
        "prevCourses": [
            ("MT3011", "Hóa học môi trường & Độc học", 3, 5.0, 3.0, 3.2),  # Chưa đạt (F)
            ("MT3012", "Vi sinh vật môi trường ứng dụng", 3, 9.0, 7.4, 7.8),
            ("MT3013", "Quản lý chất thải rắn đô thị", 3, 9.0, 7.6, 8.0),
            ("MT3014", "Hệ thống thoát nước đô thị bền vững", 3, 8.5, 7.2, 7.6),
        ],
        "currCourses": [
            ("MT4011", "Đánh giá tác động môi trường các dự án Giao thông (ĐTM)", 3, 9.0, 7.6, 8.0),
            ("MT4012", "Kiểm soát ô nhiễm không khí và tiếng ồn đô thị", 3, 9.0, 7.5, 7.8),
            ("MT4013", "Xử lý nước thải giao thông và trạm dừng nghỉ", 3, 8.5, 7.2, 7.6),
            ("MT4014", "Quan trắc chất lượng nước mặt", 2, 9.5, 7.8, 8.1),
        ],
    },
]


def generate_courses_grades(base_gpa4: float, faculty: str, student_cfg: dict = None):
    """Tạo bảng điểm chi tiết 2 học kỳ. Nếu có student_cfg thì dùng bộ môn & điểm riêng biệt từng SV."""
    if student_cfg and student_cfg.get("prevCourses") and student_cfg.get("currCourses"):
        prev_courses = [build_course_grade(*c) for c in student_cfg["prevCourses"]]
        curr_courses = [build_course_grade(*c) for c in student_cfg["currCourses"]]

        p_gpa10, p_gpa4, p_reg, p_pass = compute_semester_summary(prev_courses)
        c_gpa10, c_gpa4, c_reg, c_pass = compute_semester_summary(curr_courses)
        acc_credits = int(student_cfg.get("accumulatedCredits", 52))
        cpa4 = float(student_cfg.get("cpa4", c_gpa4))

        return [
            {
                "id": "sem-2026-1",
                "name": "Học kỳ 1 - Năm học 2026-2027",
                "gpa10": c_gpa10,
                "gpa4": c_gpa4,
                "cumulativeGpa4": cpa4,
                "registeredCredits": c_reg,
                "passedCredits": c_pass,
                "cumulativeCredits": acc_credits,
                "courses": curr_courses,
            },
            {
                "id": "sem-2025-2",
                "name": "Học kỳ 2 - Năm học 2025-2026",
                "gpa10": p_gpa10,
                "gpa4": p_gpa4,
                "cumulativeGpa4": round(max(2.0, cpa4 - 0.04), 2),
                "registeredCredits": p_reg,
                "passedCredits": p_pass,
                "cumulativeCredits": max(0, acc_credits - c_pass),
                "courses": prev_courses,
            },
        ]

    # Fallback cho trường hợp Admin tạo sinh viên mới từ UI
    courses_sample = [
        {"code": "IT1010", "name": "Tin học đại cương", "credits": 3, "mid": 8.5, "fin": 9.0},
        {"code": "MATH101", "name": "Giải tích 1", "credits": 3, "mid": 7.5, "fin": 8.0},
        {"code": "PHYS101", "name": "Vật lý đại cương", "credits": 3, "mid": 8.0, "fin": 8.5},
        {"code": "ENG101", "name": "Tiếng Anh học thuật 1", "credits": 3, "mid": 9.0, "fin": 9.0},
        {"code": "POL101", "name": "Triết học Mác - Lênin", "credits": 3, "mid": 8.0, "fin": 8.0},
        {"code": "MAJOR201", "name": f"Nhập môn ngành {faculty}", "credits": 3, "mid": 8.5, "fin": 9.0},
    ]

    courses_output = []
    for c in courses_sample:
        modifier = (base_gpa4 - 3.2) * 1.0
        mid = max(5.0, min(10.0, round(c["mid"] + modifier, 1)))
        fin = max(5.0, min(10.0, round(c["fin"] + modifier, 1)))
        courses_output.append(build_course_grade(c["code"], c["name"], c["credits"], 10.0, mid, fin))

    gpa10, gpa4, reg_c, pass_c = compute_semester_summary(courses_output)
    return [
        {
            "id": "sem-2026-1",
            "name": "Học kỳ 1 - Năm học 2026-2027",
            "gpa10": gpa10,
            "gpa4": gpa4,
            "cumulativeGpa4": round(max(0.0, gpa4 - 0.05), 2),
            "registeredCredits": reg_c,
            "passedCredits": pass_c,
            "cumulativeCredits": 52,
            "courses": courses_output,
        }
    ]


def generate_weekly_schedule(subjects: list, student_cfg: dict = None):
    """Tạo lịch học trong tuần riêng cho từng sinh viên theo cơ sở, phòng, thứ và giảng viên."""
    days = (student_cfg or {}).get("days") or ["T2", "T3", "T4", "T5", "T6"]
    rooms = (student_cfg or {}).get("rooms") or ["A2.302", "B1.205", "Lab C1.104", "A1.101"]
    lecturers = (student_cfg or {}).get("lecturers") or [
        "TS. Trần Đình Hoàng",
        "ThS. Nguyễn Văn Toàn",
        "PGS.TS. Lê Hoàng Mai",
        "ThS. Đỗ Thị Mai Trâm",
    ]
    campus = (student_cfg or {}).get("campus") or "Cơ sở 1 (Số 2 Võ Oanh, P.25, Bình Thạnh)"
    curr_courses = (student_cfg or {}).get("currCourses") or []
    times = [
        ("07:30 - 11:00", "Tiết 1 - 4"),
        ("13:00 - 16:30", "Tiết 7 - 10"),
        ("09:15 - 11:45", "Tiết 3 - 5"),
        ("17:45 - 20:30", "Tiết 11 - 13"),
    ]
    day_to_date = {"T2": 19, "T3": 20, "T4": 21, "T5": 22, "T6": 23, "T7": 24}

    codes_by_name = {c[1].strip().casefold(): c[0] for c in curr_courses}
    schedule = []
    for i, sub in enumerate(subjects[:4]):
        day_code = days[i % len(days)]
        day_num = day_to_date.get(day_code, 19 + i)
        time_slot = times[i % len(times)]
        course_code = codes_by_name.get(sub.strip().casefold(), curr_courses[i][0] if i < len(curr_courses) else f"UTH{1000 + i * 15}")
        schedule.append({
            "id": f"ev-{i + 1}",
            "courseName": sub,
            "courseCode": course_code,
            "room": rooms[i % len(rooms)],
            "campus": campus,
            "time": time_slot[0],
            "period": time_slot[1],
            "lecturer": lecturers[i % len(lecturers)],
            "date": f"2026-10-{day_num:02d}",
            "dayNumber": day_num,
            "dayOfWeek": day_code,
        })
    return schedule


def seed_database():
    """Cắt gọn và đồng bộ đúng 20 sinh viên khác biệt hoàn toàn + 1 tài khoản Admin vào CSDL và JSON."""
    from backend.app.db.init_db import ensure_student_profile_columns
    Base.metadata.create_all(bind=engine)
    ensure_student_profile_columns()
    db = SessionLocal()

    try:
        # 1. Tạo hoặc đảm bảo tài khoản Admin
        admin = db.query(User).filter_by(username="admin").first()
        if not admin:
            admin = User(
                username="admin",
                email="admin@ut.edu.vn",
                password_hash=hash_password("Admin@123"),
                role="admin",
                is_active=True,
            )
            db.add(admin)
            db.flush()
            print("-> Đã tạo tài khoản Admin: admin / Admin@123")

        # 2. Cắt gọn toàn bộ sinh viên dư thừa ngoài 20 MSSV chuẩn (dọn FK conversations trước nếu có)
        keep_mssvs = {st["mssv"] for st in RAW_STUDENTS}

        excess_users = db.query(User).filter(
            User.role == "student",
            ~User.username.in_(keep_mssvs),
        ).all()
        if excess_users:
            excess_user_ids = [u.id for u in excess_users]
            db.query(Conversation).filter(Conversation.user_id.in_(excess_user_ids)).update(
                {Conversation.user_id: None}, synchronize_session=False
            )

        deleted_profiles = db.query(StudentProfile).filter(
            ~StudentProfile.mssv.in_(keep_mssvs)
        ).delete(synchronize_session=False)

        deleted_users = db.query(User).filter(
            User.role == "student",
            ~User.username.in_(keep_mssvs),
        ).delete(synchronize_session=False)

        if deleted_profiles or deleted_users:
            print(f"-> Đã cắt gọn dữ liệu dư: xóa {deleted_profiles} StudentProfile và {deleted_users} User ngoài 20 tài khoản demo.")

        student_export_list = []

        for st in RAW_STUDENTS:
            user = db.query(User).filter_by(username=st["mssv"]).first()
            if not user:
                user = User(
                    username=st["mssv"],
                    email=f"{st['mssv']}@ut.edu.vn",
                    password_hash=hash_password("123456"),
                    role="student",
                    is_active=True,
                )
                db.add(user)
                db.flush()

            avatar_url = "/student_avatar_female.svg" if st["gender"] == "Nữ" else "/student_avatar_ai.svg"
            sem_grades = generate_courses_grades(st.get("cpa4", 3.2), st["faculty"], st)
            latest_sem = sem_grades[0]
            gpa10 = latest_sem["gpa10"]
            gpa4 = latest_sem["gpa4"]
            schedule = generate_weekly_schedule(st["currentSubjects"], st)

            profile = db.query(StudentProfile).filter_by(mssv=st["mssv"]).first()
            if not profile:
                profile = StudentProfile(
                    user_id=user.id,
                    mssv=st["mssv"],
                    full_name=st["name"],
                    gender=st["gender"],
                    birth_date=st["birthDate"],
                    birth_place=st["birthPlace"],
                    education_level=st["educationLevel"],
                    phone=st["phone"],
                    email=f"{st['mssv']}@ut.edu.vn",
                    cohort=st["cohort"],
                    faculty=st["faculty"],
                    major=st["major"],
                    specialization=st["specialization"],
                    class_id=st["classId"],
                    training_type=st["trainingType"],
                    avatar_url=avatar_url,
                    status="Đang học",
                    accumulated_credits=float(st["accumulatedCredits"]),
                    required_credits=float(st["requiredCredits"]),
                    training_point=st["trainingPoint"],
                    gpa10=gpa10,
                    gpa4=gpa4,
                    cpa4=st["cpa4"],
                    ranking=st["ranking"],
                    total_tuition=float(st["totalTuition"]),
                    discount_amount=float(st["discountAmount"]),
                    amount_to_pay=float(st["amountToPay"]),
                    paid_amount=float(st["paidAmount"]),
                    debt_amount=float(st["debtAmount"]),
                    tuition_status=st["tuitionStatus"],
                    schedule=schedule,
                    registered_courses=st["registeredSubjects"],
                    upcoming_courses=st["upcomingSubjects"],
                    semesters_grades=sem_grades,
                )
                db.add(profile)
            else:
                profile.user_id = user.id
                profile.full_name = st["name"]
                profile.gender = st["gender"]
                profile.birth_date = st["birthDate"]
                profile.birth_place = st["birthPlace"]
                profile.education_level = st["educationLevel"]
                profile.phone = st["phone"]
                profile.email = f"{st['mssv']}@ut.edu.vn"
                profile.cohort = st["cohort"]
                profile.faculty = st["faculty"]
                profile.major = st["major"]
                profile.specialization = st["specialization"]
                profile.class_id = st["classId"]
                profile.training_type = st["trainingType"]
                profile.avatar_url = avatar_url
                profile.status = "Đang học"
                profile.accumulated_credits = float(st["accumulatedCredits"])
                profile.required_credits = float(st["requiredCredits"])
                profile.training_point = st["trainingPoint"]
                profile.gpa10 = gpa10
                profile.gpa4 = gpa4
                profile.cpa4 = st["cpa4"]
                profile.ranking = st["ranking"]
                profile.total_tuition = float(st["totalTuition"])
                profile.discount_amount = float(st["discountAmount"])
                profile.amount_to_pay = float(st["amountToPay"])
                profile.paid_amount = float(st["paidAmount"])
                profile.debt_amount = float(st["debtAmount"])
                profile.tuition_status = st["tuitionStatus"]
                profile.schedule = schedule
                profile.registered_courses = st["registeredSubjects"]
                profile.upcoming_courses = st["upcomingSubjects"]
                profile.semesters_grades = sem_grades

            student_asms = generate_assignments_for_student(profile)
            other_fees = generate_other_fees_for_student(profile)
            profile.assignments = student_asms
            profile.extra_data = {
                "extracurricular": st["extracurricular"],
                "awards": st["awards"],
                "notes": st.get("scholarshipNote") or "Hồ sơ đào tạo hợp lệ",
                "paymentDate": st["paymentDate"],
                "paymentMethod": st["paymentMethod"],
                "scholarshipNote": st.get("scholarshipNote", ""),
                "otherFees": other_fees,
            }

            student_export_list.append({
                "mssv": st["mssv"],
                "name": st["name"],
                "gender": st["gender"],
                "birthDate": st["birthDate"],
                "birthPlace": st["birthPlace"],
                "educationLevel": st["educationLevel"],
                "phone": st["phone"],
                "email": f"{st['mssv']}@ut.edu.vn",
                "cohort": st["cohort"],
                "faculty": st["faculty"],
                "major": st["major"],
                "specialization": st["specialization"],
                "classId": st["classId"],
                "trainingType": st["trainingType"],
                "avatarUrl": avatar_url,
                "status": "Đang học",
                "accumulatedCredits": st["accumulatedCredits"],
                "requiredCredits": st["requiredCredits"],
                "trainingPoint": st["trainingPoint"],
                "gpa10": gpa10,
                "gpa4": gpa4,
                "cpa4": st["cpa4"],
                "ranking": st["ranking"],
                "totalTuition": st["totalTuition"],
                "discountAmount": st["discountAmount"],
                "amountToPay": st["amountToPay"],
                "paidAmount": st["paidAmount"],
                "debtAmount": st["debtAmount"],
                "tuitionStatus": st["tuitionStatus"],
                "paymentDate": st["paymentDate"],
                "paymentMethod": st["paymentMethod"],
                "schedule": schedule,
                "registeredCourses": st["registeredSubjects"],
                "upcomingCourses": st["upcomingSubjects"],
                "semestersGrades": sem_grades,
                "assignments": student_asms,
                "otherFees": other_fees,
            })

        db.commit()
        print(f"-> Đã nạp & đồng bộ thành công đúng {len(RAW_STUDENTS)} sinh viên và 1 Admin vào Database!")

        # Xuất dữ liệu JSON 20 sinh viên (gọn nhẹ) ra frontend và backend
        json_content = json.dumps(student_export_list, ensure_ascii=False, indent=2)

        frontend_seed_path = Path("frontend/src/data/students_seed.json")
        frontend_seed_path.parent.mkdir(parents=True, exist_ok=True)
        with open(frontend_seed_path, "w", encoding="utf-8") as f:
            f.write(json_content)

        backend_seed_path = Path("backend/data/students_seed.json")
        backend_seed_path.parent.mkdir(parents=True, exist_ok=True)
        with open(backend_seed_path, "w", encoding="utf-8") as f:
            f.write(json_content)

        print(f"-> Đã xuất {len(student_export_list)} hồ sơ ra students_seed.json (frontend & backend)!")

    except Exception as e:
        db.rollback()
        print(f"Lỗi khi nạp dữ liệu: {e}")
        raise e
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
