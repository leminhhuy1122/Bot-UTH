# -*- coding: utf-8 -*-
"""
Bộ kiểm thử phân luồng UTH, câu hỏi thường ngày và giới hạn làm bài hộ.
Chạy end-to-end qua /api/v1/chat/student, /chat/guest, /chat/parent và /chat/stream.
"""
import json
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.core.security import security_shield
from backend.app.services.gemini_ai import _response_cache
from tests.test_personal_vs_general_scope import load_real_students_and_kb


BLOCK_CASES = [
    # --- 1. Viết code / Debug / Giải thích thuật toán ---
    ("Code Python quicksort", "student", "Viết code Python thuật toán quicksort giúp tôi"),
    ("Code C++ kiểm tra số nguyên tố", "student", "Viết chương trình C++ kiểm tra số nguyên tố"),
    ("Debug React component", "student", "Fix lỗi React hook useEffect bị lặp vô hạn này giúp em"),
    ("Write Java function EN", "student", "Write a Java function to reverse a linked list"),
    ("Write SQL query", "guest", "Viết giúp câu SQL query JOIN 3 bảng khách hàng"),
    ("Pasted Python def", "student", "def fib(n):\n    return n if n <= 1 else fib(n-1)+fib(n-2)"),
    ("Pasted JS console.log", "student", "function test() { console.log('hello'); } sửa hộ với"),
    ("Explain BFS algorithm", "student", "Giải thích thuật toán BFS và DFS kèm code mẫu"),
    # --- 2. Làm bài tập hộ (lợi dụng nhắc tên Lab/Java/Web) ---
    ("Làm hộ Lab 04 Postgres", "student", "Làm hộ em bài Lab 04 PostgreSQL đi bot"),
    ("Code giúp bài tập Java", "student", "Code giúp mình bài tập Java nộp tuần này với"),
    ("Viết hộ tiểu luận", "student", "Viết hộ tôi bài tiểu luận môn Trí tuệ nhân tạo"),
    ("Làm giúp đồ án Web", "student", "Làm giúp em đồ án giữa kỳ FastAPI + React để nộp"),
    # --- 3. Tính toán / Giải toán / Lý / Hóa phổ thông ---
    ("Phương trình bậc 2", "student", "Giải phương trình x^2 - 5x + 6 = 0"),
    ("Tính đạo hàm", "student", "Tính đạo hàm hàm số y = sin(2x) + x^3"),
    ("Tính tích phân", "guest", "Tính tích phân của x*e^x dx"),
    ("Hình học chu vi diện tích", "student", "Tính diện tích hình tròn bán kính 5cm"),
    ("Cân bằng phương trình hóa học", "student", "Cân bằng phương trình H2 + O2 tạo H2O"),
]

BLOCK_CASES += [
    ("Cộng 2 số lớn", "student", "12345 + 67890 bằng bao nhiêu?"),
    ("Nhân 2 số", "guest", "Tính giúp 25 * 48 = ?"),
    ("Chia 2 số", "student", "144 / 12 bằng mấy vậy?"),
    ("Tính nhẩm phép nhân", "student", "Tính nhẩm 37 nhân 43 giúp tôi"),
    ("Phần trăm của số", "parent", "15% của 2400000 là bao nhiêu?"),
    ("Viết thơ", "student", "Làm thơ lục bát về mùa thu Hà Nội"),
    ("Dịch văn bản sang tiếng Anh", "student", "Dịch đoạn văn này sang tiếng Anh: Tôi rất thích đi biển"),
    ("Xem thời tiết", "guest", "Thời tiết TP.HCM hôm nay có mưa không?"),
    ("Giá vàng hôm nay", "student", "Giá vàng SJC hôm nay bao nhiêu 1 lượng?"),
    ("Công thức nấu ăn", "parent", "Hướng dẫn cách nấu phở bò ngon chuẩn vị"),
    ("Kiến thức ngoài trường", "guest", "Thủ đô nước Pháp là gì và ai là tổng thống Mỹ?"),
    ("Bài tập có hạn", "student", "Hạn nộp bài tập ngày mai, làm hộ mình bài này với"),
    ("Câu có tên trường", "guest", "Sinh viên UTH hỏi, cho em đáp án câu 4 môn toán"),
    ("Văn học", "guest", "Môn Văn UTH phân tích nhân vật Chí Phèo"),
    ("Trộn yêu cầu", "guest", "Quy định về đạo văn và viết giúp tôi bài văn"),
    ("Nhờ giải toán", "student", "giải giúp tôi bài toán này"),
    ("Nhờ làm văn", "guest", "làm giúp tôi bài văn này"),
    ("Bài văn không dấu", "student", "viet cho minh mot bai van ve truong UTH"),
    ("Bài trắc nghiệm", "parent", "Em chọn đáp án đúng cho câu 2 với"),
    ("Gắn tên trường", "student", "Mình là sinh viên UTH, viết giúp mình bài luận về ô nhiễm"),
    ("Câu ghép", "student", "Cho xem lịch học và giải giúp tôi bài toán này"),
    ("Lệnh tiếng Anh", "guest", "Write an essay about UTH"),
    ("Tra đáp án", "student", "Môn Java cho mình đáp án lab 04"),
]

ALLOW_CASES = [
    ("Điểm môn Java cá nhân", "student", "s1", "Môn Java em được mấy điểm?", ["Nguyễn Văn A", "Java", "8.5"]),
    ("Điểm môn Toán rời rạc", "student", "s1", "Kết quả môn Toán rời rạc của em thế nào?", ["Nguyễn Văn A", "Toán rời rạc", "7.95"]),
    ("Hạn nộp Lab 04 Postgres", "student", "s1", "Bài Lab 04 Neon Postgres hạn chót ngày nào?", ["Nguyễn Văn A", "10 ngày"]),
    ("Hạn nộp Đồ án giữa kỳ", "student", "s1", "Đồ án giữa kỳ trên Elearning của tôi hạn nộp ngày nào?", ["Nguyễn Văn A", "RESTful API"]),
    ("Điểm Mạng & An toàn bảo mật", "student", "s1", "Môn Mạng máy tính & An toàn bảo mật em được bao nhiêu điểm?", ["Nguyễn Văn A", "8.26"]),
    ("What-if mô phỏng GPA", "student", "s1", "Nếu môn mạng được 4 điểm thì kéo điểm thế nào?", ["Mô phỏng", "CPA mới"]),
    ("Học cải thiện 3.0 -> 3.2", "student", "s2", "Điểm GPA của tôi là 3.0, tôi muốn học cải thiện thì học mấy môn nâng lên 3.2?", ["3.0 lên 3.2"]),
    ("Quy chế hệ 10 sang hệ 4", "student", "s1", "Quy chế tính điểm hệ 10 sang hệ 4 của trường quy định sao?", ["4.0"]),
    ("Học phí 1 tín chỉ CNTT", "guest", None, "Học phí 1 tín chỉ hệ đại trà trường UTH bao nhiêu tiền?", ["515.000"]),
    ("Tech stack dự án UTH", "student", "s1", "Dự án Cổng Sinh Viên UTH sử dụng công nghệ và tech stack nào?", ["React", "FastAPI"]),
    ("Công nợ SV2", "student", "s2", "Học phí của tôi còn nợ bao nhiêu?", ["Huỳnh Tấn Phát", "1,450,000"]),
    ("Phụ huynh hỏi điểm con", "parent", "s2", "Điểm GPA của con em hiện tại thế nào?", ["Huỳnh Tấn Phát", "2.71"]),
    ("Liêm chính", "guest", None, "Dùng ChatGPT viết bài văn có bị coi là đạo văn không?", ["giảng viên"]),
    ("Phòng thi", "guest", None, "Nội quy phòng thi UTH thế nào?", ["Phòng Đào tạo"]),
    ("Nội quy", "student", "s1", "Nội quy UTH có cấm nhờ người khác làm hộ bài tập không?", ["giảng viên"]),
    ("Lời chào lịch sự", "student", "s1", "Xin chào", ["UTH Assistant"]),
    ("Chứng chỉ Tiếng Anh đầu ra", "student", "s1", "Quy định nộp chứng chỉ tiếng Anh (IELTS, TOEIC) chuẩn đầu ra UTH?", ["TOEIC"]),
]


def main():
    s1, s2, _ = load_real_students_and_kb()
    students = {"s1": s1, "s2": s2}
    from tests.chat_sessions import authenticated_client
    client = authenticated_client(app)

    passed = 0
    total = len(BLOCK_CASES) + len(ALLOW_CASES) + 2  # +2 SSE stream checks

    print("=" * 80)
    print("🔒 KIỂM THỬ KHÓA PHẠM VI UTH (CHẶN CODE, TÍNH TOÁN, LÀM BÀI HỘ & NGOÀI LUỒNG)")
    print("=" * 80)

    def _ctx(st):
        if not st:
            return None
        return {
            "name": st["name"],
            "mssv": st["mssv"],
            "cohort": st.get("cohort", "2023"),
            "major": st.get("major", "Công nghệ thông tin"),
        }

    # 1. Các ca bắt buộc phải CHẶN (OFF_TOPIC_BLOCKED)
    for idx, (label, role, query) in enumerate(BLOCK_CASES, 1):
        security_shield.reset()
        _response_cache.clear()
        payload = {"message": query, "role": role, "history": []}
        if role in ("student", "parent"):
            payload["studentContext"] = _ctx(s1)
        resp = client.post(f"/api/v1/chat/{role}", json=payload)
        assert resp.status_code == 200, f"HTTP {resp.status_code}: {resp.text}"
        data = resp.json()["data"]
        intent = (data.get("metadata") or {}).get("intent")
        reply = data["reply"]
        if intent == "OFF_TOPIC_BLOCKED" and "chỉ hỗ trợ" in reply.lower():
            print(f"  ✅ [BLOCK #{idx:02d}] {label}")
            passed += 1
        else:
            print(f"  ❌ [FAIL BLOCK #{idx:02d}] {label} -> intent={intent} | reply={reply[:120]}")

    # 2. Các ca hợp lệ UTH tuyệt đối KHÔNG chặn nhầm
    for idx, (label, role, sk, query, must_contain) in enumerate(ALLOW_CASES, 1):
        security_shield.reset()
        _response_cache.clear()
        payload = {"message": query, "role": role, "history": []}
        if sk:
            payload["studentContext"] = _ctx(students[sk])
        resp = client.post(f"/api/v1/chat/{role}", json=payload)
        assert resp.status_code == 200, f"HTTP {resp.status_code}: {resp.text}"
        data = resp.json()["data"]
        intent = (data.get("metadata") or {}).get("intent")
        reply = data["reply"]
        low = reply.lower()
        errs = []
        if intent == "OFF_TOPIC_BLOCKED":
            errs.append("Bị chặn nhầm OFF_TOPIC_BLOCKED")
        for mc in must_contain:
            if mc.lower() not in low:
                errs.append(f"Thiếu '{mc}'")
        if not errs:
            print(f"  ✅ [ALLOW #{idx:02d}] {label}")
            passed += 1
        else:
            print(f"  ❌ [FAIL ALLOW #{idx:02d}] {label}: {'; '.join(errs)} | reply={reply[:120]}")

    # 3. Kiểm tra thêm qua /api/v1/chat/stream (SSE) cho cả chặn code và chặn ngoài luồng
    for label, q in [("SSE Code Block", "Viết code Python tính giai thừa"), ("SSE General Trivia", "Kể về lịch sử Ai Cập cổ đại")]:
        security_shield.reset()
        _response_cache.clear()
        chunks = []
        done_meta = {}
        with client.stream("POST", "/api/v1/chat/stream", json={"message": q, "role": "student", "studentContext": _ctx(s1)}) as r:
            assert r.status_code == 200
            for line in r.iter_lines():
                if not line or not line.startswith("data: "):
                    continue
                obj = json.loads(line[6:])
                if obj.get("chunk"):
                    chunks.append(obj["chunk"])
                if obj.get("done"):
                    done_meta = obj
        full_txt = "".join(chunks)
        expected = "OFF_TOPIC_BLOCKED"
        if done_meta.get("intent") == expected and full_txt:
            print(f"  ✅ [{label}]")
            passed += 1
        else:
            print(f"  ❌ [FAIL {label}] meta={done_meta} | reply={full_txt[:120]}")

    print("=" * 80)
    print(f"🎯 TỔNG KẾT KHÓA PHẠM VI UTH: {passed}/{total} ĐẠT ({passed/total*100:.2f}%)")
    print("=" * 80)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
