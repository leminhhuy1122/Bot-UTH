import os
import sys
from datetime import datetime, timezone

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

sys.path.insert(0, os.path.abspath("."))

from backend.app.db.session import SessionLocal
from backend.app.models.knowledge import KnowledgeDocument
from backend.app.db.seed_full_knowledge import seed_full_knowledge

# 25 mục tri thức mở rộng trích xuất từ dữ liệu gốc của dự án & Trường ĐH Giao thông Vận tải TP.HCM (UTH)
PROJECT_AND_SCHOOL_KNOWLEDGE = [
    # --- NHÓM 1: THÔNG TIN DỰ ÁN & KỸ THUẬT (11 MỤC) ---
    {
        "id": "proj-kb-01",
        "category": "Dự án & Hệ thống",
        "question": "Dự án Cổng Sinh Viên & Trợ Lý Ảo AI Agent UTH là gì và mục tiêu của dự án là gì?",
        "keywords": [
            "dự án", "dự án này là gì", "đề tài", "mục tiêu dự án", "học kỳ doanh nghiệp", "hkdn",
            "botuth", "uth assistant", "cổng sinh viên", "giới thiệu dự án", "trang web này"
        ],
        "answer": (
            "**Dự án Cổng Sinh Viên & Trợ Lý Ảo AI Agent UTH** (đề tài Học kỳ Doanh nghiệp HK1 2026-2027) là hệ sinh thái học vụ số kết hợp Trợ lý AI thông minh phục vụ Trường ĐH Giao thông Vận tải TP.HCM (UTH):\n"
            "- **Mục tiêu**: Giảm tải cho Phòng Đào tạo & CTSV, giúp sinh viên/phụ huynh tra cứu tức thì lịch học, điểm GPA/CPA, công nợ, bài tập Elearning và quy chế UTH 24/7.\n"
            "- **Địa chỉ trực tuyến**: Website [https://botuth.xyz](https://botuth.xyz) (Vercel) | API Backend: [https://bot-uth.onrender.com](https://bot-uth.onrender.com) | Swagger Docs: `/docs`."
        ),
    },
    {
        "id": "proj-kb-02",
        "category": "Dự án & Hệ thống",
        "question": "Dự án sử dụng những công nghệ và tech stack nào?",
        "keywords": [
            "công nghệ", "tech stack", "ngôn ngữ lập trình", "framework", "react", "fastapi",
            "typescript", "tailwind", "vite", "sqlalchemy", "neon", "gemini", "sử dụng công nghệ"
        ],
        "answer": (
            "Tech Stack chính thức của dự án **Cổng Sinh Viên & Trợ Lý Ảo UTH**:\n"
            "- **Frontend**: React 19, TypeScript, Tailwind CSS v4, Vite 8, Lucide React Icons (deploy trên Vercel).\n"
            "- **Backend**: Python FastAPI, Uvicorn ASGI Server, Pydantic v2, SQLAlchemy 2.0 (deploy trên Render).\n"
            "- **Cơ sở dữ liệu**: Neon.tech Serverless PostgreSQL (hỗ trợ `pgvector`) + tự động fallback SQLite cục bộ (`uth_portal.db`).\n"
            "- **Trí tuệ nhân tạo & Bảo mật**: Google Gemini Streaming + Python NLP/RAG Engine, Bcrypt + PyJWT (HS256)."
        ),
    },
    {
        "id": "proj-kb-03",
        "category": "Dự án & Hệ thống",
        "question": "Kiến trúc hệ thống và luồng xử lý của Chatbot AI Agent UTH hoạt động như thế nào?",
        "keywords": [
            "kiến trúc", "luồng xử lý", "ai agent", "rag", "pipeline", "chatbot hoạt động",
            "cơ chế xử lý", "hybrid ai", "sse streaming", "nlp engine"
        ],
        "answer": (
            "**UTH AI Copilot** vận hành theo kiến trúc **Hybrid AI 5 tầng**:\n"
            "1. **Tầng 1 — Lá chắn An ninh**: Chuẩn hóa Unicode, chống DDoS/spam, lọc ngôn từ thô tục, chặn Prompt Injection & bảo vệ PII.\n"
            "2. **Tầng 2 — Personal Context Injection**: Nạp hồ sơ thực tế của MSSV đang đăng nhập (GPA, CPA, môn đạt/rớt, tín chỉ, công nợ, lịch học, bài tập).\n"
            "3. **Tầng 3 — Curated Engine & Fast Cache**: Khớp trực tiếp các tình huống quy chế chuẩn và câu hỏi FAQ trong RAM (< 10ms, 0 token).\n"
            "4. **Tầng 4 — Python NLP & RAG**: Phân loại ý định (Intent), trích xuất tri thức UTH từ CSDL & `UTH_TRAINING_CORPUS`.\n"
            "5. **Tầng 5 — AI Synthesis & Action Cards**: Trả lời ngắn gọn qua SSE Streaming (hoặc Gemini Failover) kèm nút thao tác 1-chạm."
        ),
    },
    {
        "id": "proj-kb-04",
        "category": "Dự án & Hệ thống",
        "question": "Hệ thống phân quyền mấy vai trò và có những cơ chế bảo mật chống tấn công nào?",
        "keywords": [
            "phân quyền", "vai trò", "bảo mật", "security", "rbac", "chống tấn công", "ddos",
            "prompt injection", "jailbreak", "idor", "pii", "rate limit", "jwt", "bcrypt"
        ],
        "answer": (
            "Hệ thống phân quyền **4 vai trò (RBAC)** với phòng thủ đa tầng:\n"
            "- **4 Vai trò**: `Khách (Guest)` (chỉ xem tin chung, bị chặn PII), `Sinh viên (Student)` (chỉ xem dữ liệu của chính mình qua JWT), `Phụ huynh (Parent)` (chỉ đọc qua xác thực MSSV + Ngày sinh), `Quản trị viên (Admin)` (quản lý SV, KB, Audit Logs).\n"
            "- **Bảo mật**: Zero-Trust chống IDOR (lấy MSSV từ JWT Token), mã hóa mật khẩu Bcrypt, Anti-DDoS (`IPSecurityShield`: tối đa 4 req/2s, 15–35 req/phút, khóa tạm 5 phút nếu vi phạm 3 lần), chặn Prompt Injection/Jailbreak, lọc ngôn từ xấu và gắn HTTP Security Headers."
        ),
    },
    {
        "id": "proj-kb-05",
        "category": "Dự án & Hệ thống",
        "question": "Cơ sở dữ liệu của dự án gồm những bảng nào và lưu trữ những thông tin gì?",
        "keywords": [
            "cơ sở dữ liệu", "database", "schema", "bảng dữ liệu", "table", "erd",
            "student_profiles", "knowledge_documents", "audit_logs", "conversations", "b-tree index"
        ],
        "answer": (
            "CSDL dự án trên **Neon PostgreSQL / SQLite** gồm **6 bảng chính** và **11 B-Tree Indexes**:\n"
            "1. `users`: Tài khoản đăng nhập (`id`, `username`, `email`, `password_hash` Bcrypt, `role`).\n"
            "2. `student_profiles`: Hồ sơ chi tiết 20 SV (lý lịch, CPA/GPA, tín chỉ, học phí/công nợ, và cột JSON `schedule`, `semesters_grades`, `assignments`, `registered_courses`, `upcoming_courses`, `extra_data`).\n"
            "3. `knowledge_documents`: Kho tri thức Hỏi-Đáp & từ khóa RAG của trường.\n"
            "4. `audit_logs`: Nhật ký kiểm toán truy vấn, cờ PII/Abuse và độ trễ.\n"
            "5. `conversations` & `messages`: Lịch sử hội thoại giữa người dùng và Chatbot AI."
        ),
    },
    {
        "id": "proj-kb-06",
        "category": "Dự án & Hệ thống",
        "question": "Các phân hệ chức năng chính của dự án Cổng Sinh Viên UTH gồm những gì?",
        "keywords": [
            "phân hệ", "chức năng chính", "tính năng của hệ thống", "hệ thống có gì",
            "student portal", "parent portal", "admin studio", "public portal"
        ],
        "answer": (
            "Hệ thống gồm **4 phân hệ lớn** phục vụ đầy đủ đối tượng tại UTH:\n"
            "1. **Student Portal**: Dashboard học vụ, Thẻ SV điện tử (QR/Barcode), Thời khóa biểu tuần/tháng, Bảng điểm 2 kỳ, Elearning & Máy bay nhắc deadline, Đăng ký học phần, Chương trình khung, Tra cứu công nợ & Cổng thanh toán.\n"
            "2. **Public Portal**: Cổng thông tin công khai cho thí sinh & khách tìm hiểu tuyển sinh, học phí, 3 cơ sở.\n"
            "3. **Parent Portal**: Cổng Phụ huynh tra cứu tiến độ học tập, điểm số và công nợ của con em.\n"
            "4. **Admin Studio**: Quản lý sinh viên, Kho tri thức RAG, AI Playground thử nghiệm câu hỏi, Nhật ký Audit Logs và Sao lưu `.json.gz`."
        ),
    },
    {
        "id": "proj-kb-07",
        "category": "Dự án & Hệ thống",
        "question": "Dự án đã áp dụng những giải pháp nào để tối ưu tốc độ tải và hiệu năng?",
        "keywords": [
            "tối ưu tốc độ", "hiệu năng", "tốc độ load", "giảm dung lượng", "bundle",
            "gzip", "lazy load", "code splitting", "cache", "egress"
        ],
        "answer": (
            "Hệ thống tối ưu tốc độ tải toàn diện từ Frontend đến Neon PostgreSQL:\n"
            "- **Gộp API & Hydrate 0ms**: Endpoint gộp `GET /api/v1/student/dashboard` thay cho 3 API rời; hiển thị ngay dữ liệu từ phiên đăng nhập (0ms delay).\n"
            "- **Nén & Giảm dữ liệu**: Bật `GZipMiddleware` (giảm 70–85% payload), cắt gọn từ 920 xuống **20 tài khoản demo chuẩn** (`students_seed.json` giảm từ 7,65 MB xuống 219,8 KB), bỏ overfetching JSONB ở danh sách Admin, gộp thống kê Admin thành 1 câu SQL + cache 30s.\n"
            "- **Code-Splitting Frontend**: Lazy-load `DashboardView`, các view con, `AirplaneNotification` và nạp động `students_seed.json` khi offline giúp entry chunk `index` chỉ còn ~50 KB."
        ),
    },
    {
        "id": "proj-kb-08",
        "category": "Dự án & Hệ thống",
        "question": "Tính năng Máy bay nhắc Deadline trên Dashboard hoạt động như thế nào?",
        "keywords": [
            "máy bay", "airplane", "nhắc deadline", "máy bay nhắc", "cận hạn",
            "hiệu ứng máy bay", "3 ngày", "ẩn máy bay"
        ],
        "answer": (
            "Tính năng **Máy bay UTH nhắc Deadline** hoạt động thông minh theo dữ liệu bài tập thực tế:\n"
            "- **Điều kiện xuất hiện**: Chỉ bay khi sinh viên có ít nhất 1 bài tập Elearning trạng thái `pending` và hạn nộp `0 <= daysLeft <= 3` (nếu `daysLeft == 0` sẽ hiển thị *\"Hạn chót hôm nay\"*).\n"
            "- **Điều kiện ẩn**: Nếu sinh viên đã nộp hết hoặc mọi bài tập đều còn hạn > 3 ngày (ví dụ MSSV `056204005678`, `056202003322`...) thì máy bay **không xuất hiện**.\n"
            "- **Tương tác**: Bấm vào máy bay để mở thẳng cổng Elearning làm và nộp bài; nộp xong máy bay tự động biến mất."
        ),
    },
    {
        "id": "proj-kb-09",
        "category": "Dự án & Hệ thống",
        "question": "Tính năng mô phỏng điểm What-if GPA/CPA và Thẻ hành động Action Cards là gì?",
        "keywords": [
            "what-if", "mô phỏng điểm", "giả định điểm", "kéo điểm", "action card",
            "thẻ hành động", "nút mở nhanh", "1 chạm"
        ],
        "answer": (
            "Đây là 2 tính năng nổi bật của **UTH AI Copilot**:\n"
            "- **What-if GPA/CPA Calculator**: Khi sinh viên hỏi giả định (vd: *\"Nếu môn Quản trị mạng được 4 điểm thì kéo CPA xuống bao nhiêu?\"*), hệ thống tự quy đổi điểm 10 sang hệ 4, nhân trọng số tín chỉ, tính CPA mới và đánh giá xếp loại.\n"
            "- **Action Cards (Thẻ hành động 1-chạm)**: Chatbot tự gắn nút tương tác ngay dưới câu trả lời để mở thẳng **Thời khóa biểu**, **Elearning**, **Cổng thanh toán**, **Đăng ký học phần**, **Chương trình khung**, **Thẻ sinh viên QR** hoặc **Dịch vụ một cửa** mà không mất đoạn chat."
        ),
    },
    {
        "id": "proj-kb-10",
        "category": "Dự án & Hệ thống",
        "question": "Phân hệ Quản trị Admin Studio, AI Playground và Sao lưu dữ liệu có chức năng gì?",
        "keywords": [
            "admin studio", "quản trị viên", "ai playground", "sao lưu", "backup",
            "khôi phục", "restore", "audit log", "quản lý tri thức"
        ],
        "answer": (
            "**UTH Admin Studio** (đăng nhập `admin` / `Admin@123`) cung cấp đầy đủ công cụ vận hành:\n"
            "- **Quản lý Sinh viên**: Tìm kiếm, lọc theo khoa/khóa/xếp loại/công nợ, xem chi tiết, thêm/sửa/xóa và import hàng loạt.\n"
            "- **Quản lý Tri thức RAG**: Thêm/sửa/xóa câu hỏi FAQ, kiểm tra trùng lặp tri thức (`knowledge_dedup`) và nạp lại RAM cache.\n"
            "- **AI Playground & System Metrics**: Thử nghiệm truy vấn theo từng vai trò (Guest/Student/Parent), xem intent, độ tin cậy, độ trễ (ms) và `AuditLog`.\n"
            "- **Backup & Restore**: Xuất và khôi phục toàn bộ CSDL dưới dạng tệp nén `.json.gz`."
        ),
    },
    {
        "id": "proj-kb-11",
        "category": "Dự án & Hệ thống",
        "question": "Danh sách tài khoản mẫu demo và cách đăng nhập hệ thống như thế nào?",
        "keywords": [
            "tài khoản demo", "tài khoản mẫu", "đăng nhập như thế nào", "mật khẩu mặc định",
            "test account", "mssv mẫu", "admin đăng nhập"
        ],
        "answer": (
            "Hệ thống có sẵn **20 tài khoản sinh viên khác biệt hoàn toàn** và **1 tài khoản Admin** để demo:\n"
            "- **Admin**: Tài khoản `admin` | Mật khẩu `Admin@123`.\n"
            "- **Sinh viên (mật khẩu mặc định `123456` hoặc ngày sinh `DDMMYYYY`)**:\n"
            "  • `056205001234` (Nguyễn Văn A — CNTT, đạt 100%, đóng đủ, hiện máy bay còn 2 ngày)\n"
            "  • `056205008345` (Trần Thị Bích Ngọc — KTPM, học bổng 1,5tr, hạn chót hôm nay)\n"
            "  • `056204001234` (Lê Hoàng Minh — Logistics, nợ 4,65tr, có môn chưa đạt)\n"
            "  • `056204005678` (Phạm Quỳnh Anh — QTKD vận tải, không cận hạn, ẩn máy bay)\n"
            "- **Phụ huynh**: Nhập **MSSV + Ngày sinh** (VD: `056205001234` + `15/08/2005`)."
        ),
    },

    # --- NHÓM 2: DỮ LIỆU GỐC TRƯỜNG HỌC & CỔNG SINH VIÊN UTH (14 MỤC) ---
    {
        "id": "proj-kb-12",
        "category": "Cổng Sinh viên UTH",
        "question": "Cổng sinh viên UTH có những dịch vụ trực tuyến nào?",
        "keywords": [
            "10 dịch vụ", "dịch vụ sinh viên", "dịch vụ trực tuyến", "tiện ích cổng",
            "cổng sinh viên có gì", "cổng thông tin có những chức năng"
        ],
        "answer": (
            "Cổng Sinh viên UTH tích hợp **10 dịch vụ trực tuyến** trên màn hình chính:\n"
            "1. **Đào tạo trực tuyến**: Truy cập Elearning, nộp bài tập & xem điểm giảng viên.\n"
            "2. **Hỗ trợ trực tuyến**: Gửi yêu cầu học vụ, xin bảng điểm, giấy xác nhận SV.\n"
            "3. **Cập nhật thông tin**: Bổ sung SĐT, CCCD, địa chỉ liên lạc.\n"
            "4. **Cổng thanh toán trực tuyến**: Đóng học phí, lệ phí qua VNPay, MoMo, Vietcombank.\n"
            "5. **Dịch vụ sinh viên**: Đăng ký KTX, BHYT, vay vốn, học bổng khuyến khích.\n"
            "6. **Chương trình khung**: Xem cây học phần, môn tiên quyết và tiến độ.\n"
            "7. **Đăng ký học phần**: Đăng ký học mới, học lại, cải thiện, rút môn.\n"
            "8. **Đăng ký môn học điều kiện**: GDTC, GDQP và chuẩn đầu ra Ngoại ngữ/Tin học.\n"
            "9. **Tra cứu công nợ**: Xem hóa đơn học phí ngành, 5 khoản thu khác & biên lai.\n"
            "10. **Đăng ký xét tốt nghiệp**: Kiểm tra tín chỉ, nộp chứng chỉ & đăng ký tốt nghiệp."
        ),
    },
    {
        "id": "proj-kb-13",
        "category": "Thông báo Đào tạo",
        "question": "Các thông báo và sự kiện học vụ mới nhất của trường UTH học kỳ 1 năm 2026-2027 là gì?",
        "keywords": [
            "thông báo mới nhất", "sự kiện mới", "thông báo học vụ", "lịch thi giữa kỳ",
            "khảo sát giảng dạy", "ngày hội việc làm", "học bổng uth talent", "hạn đóng học phí"
        ],
        "answer": (
            "4 **Thông báo & Sự kiện học vụ nổi bật** HK1 2026-2027 trên Cổng UTH:\n"
            "1. **Nộp học phí HK1 2026-2027**: Hạn chót hoàn tất đến hết ngày **15/11/2026** qua Cổng thanh toán trực tuyến.\n"
            "2. **Lịch thi giữa kỳ đợt 1 (CNTT)**: Thi các môn *Lập trình Web nâng cao*, *Hệ quản trị CSDL*, *Trí tuệ nhân tạo*; kiểm tra SBD & phòng thi trước **05/11/2026**.\n"
            "3. **Khảo sát đánh giá giảng dạy HK1**: Sinh viên hoàn thành khảo sát trước **05/11/2026**.\n"
            "4. **Ngày hội Việc làm & Học bổng UTH Talent 2026**: Trao **50 suất học bổng** doanh nghiệp tại Hội trường A Cơ sở 1."
        ),
    },
    {
        "id": "proj-kb-14",
        "category": "Chương trình đào tạo",
        "question": "Chương trình khung đào tạo chuẩn ngành Công nghệ thông tin tại UTH gồm bao nhiêu học kỳ và tín chỉ?",
        "keywords": [
            "chương trình khung", "khung đào tạo", "bao nhiêu học kỳ", "tín chỉ bắt buộc",
            "tín chỉ tự chọn", "học kỳ doanh nghiệp", "ctk cntt"
        ],
        "answer": (
            "Theo **Chương trình khung đào tạo** hiển thị trên Cổng Sinh viên UTH (9 học kỳ):\n"
            "- **Tổng khối lượng chuẩn khung**: **120 tín chỉ** (gồm **69 TC bắt buộc** và **51 TC tự chọn**; hệ kỹ sư/đặc thù toàn khóa tích lũy **145–150 TC** tùy khóa).\n"
            "- **Cơ cấu giai đoạn**: HK1–HK2 học đại cương & nền tảng (*Triết học, Đại số, Giải tích 1–2, Nhập môn & Kỹ thuật lập trình, Cấu trúc rời rạc, Bơi 1*); HK3–HK8 học chuyên ngành CNTT (*Lập trình Web, CSDL, AI, Big Data, Học sâu, An toàn phần mềm...*); **HK9 là Học kỳ doanh nghiệp (12 tín chỉ)**."
        ),
    },
    {
        "id": "proj-kb-15",
        "category": "Chương trình đào tạo",
        "question": "Các môn học tiên quyết quan trọng trong chương trình khung UTH là gì?",
        "keywords": [
            "môn tiên quyết", "tiên quyết", "học trước", "điều kiện học môn",
            "giải tích 2", "lập trình web", "cấu trúc rời rạc", "kinh tế chính trị"
        ],
        "answer": (
            "Một số chuỗi **học phần tiên quyết** tiêu biểu trong Chương trình khung UTH:\n"
            "- **Triết học Mác - Lênin (`0120001001`)** → tiên quyết của *Kinh tế chính trị Mác - Lênin*.\n"
            "- **Giải tích 1 (`0104001211`)** → tiên quyết của *Giải tích 2*.\n"
            "- **Đại số (`0104001213`)** → tiên quyết của *Cấu trúc rời rạc*.\n"
            "- **Nhập môn lập trình (`0104121000`)** → tiên quyết của *Kỹ thuật lập trình*, *Lập trình Web*.\n"
            "- **Học kỳ doanh nghiệp (`0104126202` — 12 TC)** → yêu cầu tích lũy đủ điều kiện tín chỉ tiên quyết trước khi đi thực tập."
        ),
    },
    {
        "id": "proj-kb-16",
        "category": "Đăng ký học phần",
        "question": "Quy trình đăng ký học phần và các loại hình đăng ký trên cổng UTH như thế nào?",
        "keywords": [
            "đăng ký học phần", "dkhp", "học mới", "học cải thiện", "lớp học phần",
            "tối đa bao nhiêu tín chỉ", "đăng ký môn học"
        ],
        "answer": (
            "Phân hệ **Đăng ký học phần (DKHP)** trên Cổng UTH hỗ trợ 3 hình thức:\n"
            "- **Học mới**: Đăng ký các môn theo kế hoạch học kỳ mới (tối đa **24 tín chỉ/học kỳ**).\n"
            "- **Học lại**: Đăng ký học phần bị điểm **F (dưới 4.0)** để thay thế điểm cũ khi tính CPA.\n"
            "- **Học cải thiện**: Đăng ký học lại môn đã đạt điểm thấp (D/D+/C) để nâng GPA/CPA.\n"
            "- Sinh viên chọn lớp học phần (xem sĩ số còn trống, Thứ/Tiết, Phòng học, Cơ sở, Giảng viên) trực tiếp tại mục **Đăng ký học phần**."
        ),
    },
    {
        "id": "proj-kb-17",
        "category": "Học phí & Tài chính",
        "question": "5 khoản học phí khác cố định của sinh viên UTH gồm những khoản nào?",
        "keywords": [
            "5 khoản", "học phí khác", "khoản thu khác", "tvs90", "turnitin", "bhyt23",
            "bhtn", "shct", "thư viện số", "quét trùng lặp", "bảo hiểm tai nạn", "sinh hoạt chính trị"
        ],
        "answer": (
            "Bên cạnh học phí tín chỉ chuyên ngành, mỗi sinh viên UTH có **5 khoản thu cố định (Học phí khác)**:\n"
            "1. **TVS90** — Sử dụng tài liệu thư viện số/khóa học: **90.000 VNĐ**.\n"
            "2. **Turnitin** — Quét trùng lặp đạo văn: **150.000 VNĐ**.\n"
            "3. **BHYT23** — Bảo hiểm y tế / 15 tháng: **850.500 VNĐ**.\n"
            "4. **BHTN** — Bảo hiểm tai nạn / 4 năm: **200.000 VNĐ**.\n"
            "5. **SHCT** — Sinh hoạt chính trị \"Công dân - sinh viên\" đầu khóa: **150.000 VNĐ**."
        ),
    },
    {
        "id": "proj-kb-18",
        "category": "Khoa & Ngành đào tạo",
        "question": "Trường UTH trên hệ thống đang có những Khoa và chuyên ngành đào tạo nào?",
        "keywords": [
            "các khoa", "những khoa nào", "6 khoa", "danh sách khoa", "chuyên ngành",
            "khoa đào tạo", "ngành đào tạo uth"
        ],
        "answer": (
            "Hệ thống đào tạo UTH hiện tổ chức theo **6 Khoa trọng điểm** với đa dạng chuyên ngành:\n"
            "1. **Công nghệ thông tin**: CNTT, Kỹ thuật phần mềm, An toàn thông tin, Khoa học dữ liệu & AI.\n"
            "2. **Kinh tế vận tải & Logistics**: Logistics & QL chuỗi cung ứng, QTKD vận tải, Quản lý & Khai thác cảng biển, Kinh tế vận tải biển quốc tế, Vận tải đa phương thức, TMĐT Logistics.\n"
            "3. **Cơ khí**: Kỹ thuật Ô tô, Kỹ thuật Cơ điện tử.\n"
            "4. **Điện - Điện tử viễn thông**: Kỹ thuật Điều khiển & Tự động hóa, Kỹ thuật Điện tử - Viễn thông.\n"
            "5. **Hàng hải**: Khoa học Hàng hải, Kỹ thuật Tàu thủy.\n"
            "6. **Xây dựng giao thông**: Kỹ thuật Xây dựng Cầu đường, Kỹ thuật Công trình Thủy, Kinh tế Xây dựng & QLDA, Kỹ thuật Môi trường Đô thị & Giao thông."
        ),
    },
    {
        "id": "proj-kb-19",
        "category": "Cổng Phụ huynh",
        "question": "Cổng Phụ huynh (Parent Portal) tra cứu thông tin con em như thế nào?",
        "keywords": [
            "cổng phụ huynh", "parent portal", "phụ huynh tra cứu", "xem điểm con",
            "bảo mật phụ huynh", "xác thực phụ huynh"
        ],
        "answer": (
            "**Cổng Phụ huynh UTH** cho phép gia đình theo dõi tình hình học tập của sinh viên theo chế độ **Chỉ đọc (Read-only)**:\n"
            "- **Cách xác thực**: Nhập đúng **MSSV** và **Ngày sinh (`dd/mm/yyyy`)** của sinh viên để hệ thống cấp token truy cập riêng.\n"
            "- **Thông tin tra cứu**: Điểm GPA/CPA, xếp loại, điểm rèn luyện, tín chỉ tích lũy/còn thiếu, môn chưa đạt, lịch học tuần và công nợ học phí + STK chuyển khoản chính thức của trường."
        ),
    },
    {
        "id": "proj-kb-20",
        "category": "Tiện ích sinh viên",
        "question": "Hướng dẫn sử dụng Thẻ sinh viên điện tử, đổi mật khẩu và thanh toán học phí trực tuyến?",
        "keywords": [
            "thẻ sinh viên điện tử", "mã qr thẻ", "đổi mật khẩu", "thanh toán trực tuyến",
            "vnpay", "momo", "vietcombank", "stk trường", "0071000078912"
        ],
        "answer": (
            "Các tiện ích tài khoản & thanh toán trên Cổng UTH:\n"
            "- **Thẻ sinh viên điện tử**: Tích hợp mã **QR & Barcode**, ảnh đại diện SV, lớp/khóa/ngành dùng cho điểm danh và thư viện.\n"
            "- **Đổi mật khẩu**: Hỗ trợ đổi mật khẩu có kiểm tra độ mạnh và băm an toàn bằng Bcrypt.\n"
            "- **Thanh toán học phí**: Qua cổng **VNPay, MoMo, Internet Banking** hoặc chuyển khoản **Vietcombank STK `0071000078912`** với cú pháp `HOCPHI <MSSV> <Họ_và_Tên>`."
        ),
    },
    {
        "id": "proj-kb-21",
        "category": "Cơ sở & Địa chỉ",
        "question": "Chi tiết địa chỉ, số điện thoại và cơ sở vật chất của 3 cơ sở trường UTH?",
        "keywords": [
            "3 cơ sở", "cơ sở 1", "cơ sở 2", "cơ sở 3", "số điện thoại cơ sở",
            "võ oanh", "trương văn hải", "tô ký", "cơ sở vật chất"
        ],
        "answer": (
            "Thông tin chi tiết **3 cơ sở đào tạo UTH** (từ API `/campus/locations`):\n"
            "1. **Cơ sở 1 (Trụ sở chính)**: Số 2, Đường Võ Oanh, P.25, Q. Bình Thạnh, TP.HCM — ĐT: **(028) 3899 2862**. Gồm Giảng đường A, B, C, D, Thư viện Trung tâm, Văn phòng Khoa & Phòng Đào tạo.\n"
            "2. **Cơ sở 2 (Khu Công nghệ cao)**: Số 10, Đường Trương Văn Hải, P. Tăng Nhơn Phú B, TP. Thủ Đức — ĐT: **(028) 3736 0564**. Gồm Giảng đường công nghệ, Trung tâm Logistics thực hành, KTX.\n"
            "3. **Cơ sở 3 (Khu Đào tạo chuyên sâu)**: Số 70, Đường Tô Ký, P. Tân Chánh Hiệp, Quận 12 — ĐT: **(028) 3891 1640**. Gồm Xưởng thực hành Cơ khí, bãi tập lái xe, KTX Tô Ký."
        ),
    },
    {
        "id": "proj-kb-22",
        "category": "Thư viện & Dịch vụ",
        "question": "Giờ mở cửa Thư viện Trung tâm UTH và biểu phí giữ xe tại các cơ sở là bao nhiêu?",
        "keywords": [
            "giờ mở cửa thư viện", "thư viện trung tâm", "giá vé gửi xe", "phí giữ xe",
            "nhà c", "gửi xe qua đêm"
        ],
        "answer": (
            "Thông tin tiện ích **Thư viện & Bãi giữ xe UTH** (từ API `/campus/services`):\n"
            "- **Thư viện Trung tâm UTH** (Tầng 2-3 Nhà C, Cơ sở 1): Mở cửa **Thứ 2 – Thứ 6 (07:30 – 20:30)**, **Thứ 7 (07:30 – 16:30)**, trang bị wifi và hơn 80.000 đầu sách.\n"
            "- **Biểu phí giữ xe**: Xe đạp/xe đạp điện **2.000 VNĐ/lượt**; Xe máy ban ngày **4.000 VNĐ/lượt**; Xe máy gửi qua đêm sau 22:00 **10.000 VNĐ/đêm**."
        ),
    },
    {
        "id": "proj-kb-23",
        "category": "Học vụ & Thực tập",
        "question": "Học kỳ doanh nghiệp (HKDN) tại UTH có bao nhiêu tín chỉ và thực tập ở đâu?",
        "keywords": [
            "học kỳ doanh nghiệp", "thực tập tốt nghiệp", "thực tập chuyên ngành",
            "doanh nghiệp đối tác", "tân cảng", "cái mép", "mỹ thuận 2"
        ],
        "answer": (
            "**Học kỳ doanh nghiệp (HKDN)** là học phần bắt buộc giai đoạn cuối khóa (12 tín chỉ trong chương trình khung):\n"
            "- Sinh viên đi thực tập thực tế tại các doanh nghiệp/công trình đầu ngành đối tác của UTH như **Tổng công ty Tân Cảng Sài Gòn (Cát Lái)**, **Cảng Cái Mép - Thị Vải**, **Ban QLDA Cầu Mỹ Thuận 2**, **Nhà máy Ba Son** và các doanh nghiệp **CNTT/Logistics/Ô tô**.\n"
            "- Sinh viên nộp báo cáo tiến độ tuần và phiếu đánh giá có xác nhận của mentor doanh nghiệp trên cổng Elearning."
        ),
    },
    {
        "id": "proj-kb-24",
        "category": "Học vụ & Đào tạo",
        "question": "Quy định về khảo sát giảng dạy, thi giữa kỳ và điều kiện dự thi cuối kỳ tại UTH?",
        "keywords": [
            "điều kiện dự thi", "thi giữa kỳ", "cấm thi", "khảo sát môn học",
            "chuyên cần", "công thức tính điểm"
        ],
        "answer": (
            "Quy định đánh giá & dự thi học phần tại UTH:\n"
            "- **Cơ cấu điểm**: Chuyên cần **10%** + Giữa kỳ / Đồ án **20–30%** + Cuối kỳ **60–70%**.\n"
            "- **Điều kiện dự thi**: Tham gia tối thiểu 80% số tiết lên lớp, hoàn thành bài giữa kỳ/đồ án, hoàn tất nghĩa vụ học phí và tham gia khảo sát đánh giá giảng dạy đúng hạn trên Cổng sinh viên.\n"
            "- Điểm tổng kết **< 4.0 (điểm chữ F)** là **Chưa đạt**, phải đăng ký học lại."
        ),
    },
    {
        "id": "proj-kb-25",
        "category": "Hệ thống & E-learning",
        "question": "Phân hệ Đào tạo trực tuyến Elearning UTH hỗ trợ những tính năng gì?",
        "keywords": [
            "elearning là gì", "đào tạo trực tuyến", "nộp bài trực tuyến",
            "tính năng elearning", "xem điểm bài tập", "bài tập trực tuyến"
        ],
        "answer": (
            "Phân hệ **Đào tạo trực tuyến (Elearning UTH)** trên Cổng sinh viên cung cấp:\n"
            "- Danh sách các môn học kèm bộ lọc **Tất cả / Chưa nộp / Đã nộp** và tìm kiếm theo tên/mã môn.\n"
            "- Theo dõi hạn nộp (`daysLeft`), cảnh báo bài tập cận hạn <= 3 ngày qua **Máy bay nhắc deadline**.\n"
            "- Form nộp bài trực tuyến (ghi chú + link bài làm/GitHub/Drive/PDF) cập nhật trực tiếp lên CSDL và xem điểm chấm + nhận xét của giảng viên."
        ),
    },
]


def seed_project_knowledge():
    """Nạp đầy đủ 62 câu Cẩm nang UTH + 25 mục tri thức Dự án & Dữ liệu gốc vào CSDL."""
    # 1. Đảm bảo bộ 62 câu cẩm nang UTH gốc đã có trong DB
    seed_full_knowledge()

    db = SessionLocal()
    inserted = 0
    updated = 0
    try:
        for item in PROJECT_AND_SCHOOL_KNOWLEDGE:
            doc_id = item["id"]
            category = item["category"]
            question = item["question"].strip()
            keywords = ", ".join(item["keywords"])
            answer = item["answer"].strip()

            existing = db.query(KnowledgeDocument).filter_by(id=doc_id).first()
            if not existing:
                existing = db.query(KnowledgeDocument).filter_by(question=question).first()

            if existing:
                existing.category = category
                existing.question = question
                existing.keywords = keywords
                existing.answer = answer
                existing.is_active = True
                existing.updated_at = datetime.now(timezone.utc)
                updated += 1
            else:
                db.add(
                    KnowledgeDocument(
                        id=doc_id,
                        category=category,
                        question=question,
                        keywords=keywords,
                        answer=answer,
                        is_active=True,
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc),
                    )
                )
                inserted += 1

        db.commit()
        total = db.query(KnowledgeDocument).count()
        print(f"✅ Đã mở rộng tri thức Dự án & Trường học: Thêm mới {inserted}, Cập nhật {updated}. Tổng KB: {total}")
        return True
    except Exception as e:
        db.rollback()
        print(f"❌ Lỗi nạp tri thức mở rộng: {e}")
        return False
    finally:
        db.close()


if __name__ == "__main__":
    seed_project_knowledge()

