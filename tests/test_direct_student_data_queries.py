# -*- coding: utf-8 -*-
"""
Bộ kiểm thử toàn diện các câu hỏi tra cứu trực tiếp dữ liệu cá nhân của từng sinh viên
qua REST (/chat/student, /chat/parent) và SSE (/chat/stream) trên nhiều hồ sơ sinh viên thực tế.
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
from backend.app.db.session import SessionLocal
from backend.app.models.user import StudentProfile


def load_students_by_mssv(*mssv_list: str) -> dict[str, dict]:
    db = SessionLocal()
    out = {}
    try:
        for mssv in mssv_list:
            row = db.query(StudentProfile).filter(StudentProfile.mssv == mssv).first()
            assert row is not None, f"Không tìm thấy sinh viên {mssv}"
            out[mssv] = {
                "mssv": row.mssv,
                "name": row.full_name,
                "cohort": row.cohort,
                "major": row.major,
                "faculty": row.faculty,
            }
    finally:
        db.close()
    return out


def call_rest(client: TestClient, student: dict, message: str, role: str = "student") -> dict:
    security_shield.reset()
    _response_cache.clear()
    payload = {
        "message": message,
        "history": [],
        "studentContext": {
            "mssv": student["mssv"],
            "name": student["name"],
            "cohort": student["cohort"],
            "major": student["major"],
            "faculty": student["faculty"],
        },
    }
    resp = client.post(f"/api/v1/chat/{role}", json=payload)
    assert resp.status_code == 200, f"HTTP {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("success") is True, f"Failed: {body}"
    return body["data"]


def call_stream(client: TestClient, student: dict, message: str, role: str = "student") -> str:
    security_shield.reset()
    _response_cache.clear()
    payload = {
        "message": message,
        "role": role,
        "history": [],
        "studentContext": {
            "mssv": student["mssv"],
            "name": student["name"],
            "cohort": student["cohort"],
            "major": student["major"],
            "faculty": student["faculty"],
        },
    }
    chunks = []
    with client.stream("POST", "/api/v1/chat/stream", json=payload) as resp:
        assert resp.status_code == 200
        for line in resp.iter_lines():
            if line and line.startswith("data: "):
                data = json.loads(line[6:])
                if data.get("chunk"):
                    chunks.append(data["chunk"])
    return "".join(chunks)


def main():
    students = load_students_by_mssv(
        "056205001234",  # SV1: Nguyễn Văn A
        "056205008345",  # SV2: Trần Thị Bích Ngọc
        "056204001234",  # SV3: Lê Hoàng Minh
        "056203009988",  # SV4: Đỗ Tuấn Kiệt
    )
    sv1 = students["056205001234"]
    sv2 = students["056205008345"]
    sv3 = students["056204001234"]
    sv4 = students["056203009988"]

    from tests.chat_sessions import authenticated_client
    client = authenticated_client(app)

    cases = [
        # --- Tín chỉ nói tắt ("tín" không có "chỉ") trên nhiều SV ---
        ("SV1 hỏi trực tiếp (ảnh chụp): hiện tại tôi đã học được bao nhiêu tín", "student", sv1,
         "hiện tại tôi đã học được bao nhiêu tín", ["Nguyễn Văn A", "56/145", "89 tín chỉ"], ["20 TÍN CHỈ", "Đăng ký học phần"]),
        ("SV1 đã tích lũy được bao nhiêu tín rồi", "student", sv1,
         "tôi đã tích lũy được bao nhiêu tín rồi", ["Nguyễn Văn A", "56/145", "89 tín chỉ"], ["5 tiêu chí"]),
        ("SV1 còn thiếu mấy tín nữa", "student", sv1,
         "tôi còn thiếu mấy tín nữa", ["Nguyễn Văn A", "89 tín chỉ"], ["Học kỳ chính"]),
        ("SV4 (khung 150 TC) đã học được bao nhiêu tín", "student", sv4,
         "hiện tại tôi đã học được bao nhiêu tín", ["Đỗ Tuấn Kiệt", "115/150", "35 tín chỉ"], ["56/145"]),

        # --- Hồ sơ đầy đủ từng cá nhân khác nhau ---
        ("SV1 tên và MSSV", "student", sv1,
         "tôi tên là gì, mã số sinh viên bao nhiêu", ["Nguyễn Văn A", "056205001234"], ["Thư viện"]),
        ("SV2 giới tính, ngày sinh, quê quán", "student", sv2,
         "giới tính và ngày sinh của tôi là gì", ["Trần Thị Bích Ngọc", "Nữ", "22/11/2005", "Đà Nẵng"], ["Nguyễn Văn A"]),
        ("SV3 tình trạng học tập hiện tại", "student", sv3,
         "tình trạng học tập hiện tại của tôi thế nào", ["Lê Hoàng Minh", "Đang học", "056204001234"], ["OPAC"]),
        ("SV2 bậc đào tạo và hệ đào tạo", "student", sv2,
         "bậc đào tạo và hệ đào tạo của tôi là gì", ["Trần Thị Bích Ngọc", "Đại học - chính quy", "Chất lượng cao"], ["515.000"]),
        ("SV3 khóa, lớp, chuyên ngành", "student", sv3,
         "tôi thuộc khóa nào, lớp nào, chuyên ngành nào", ["Lê Hoàng Minh", "LG22A", "2022", "Kho vận"], []),
        ("SV2 ngoại khóa CLB", "student", sv2,
         "tôi có tham gia hoạt động ngoại khóa hay CLB nào không", ["Trần Thị Bích Ngọc", "CLB Kiểm thử phần mềm"], ["hiến máu"]),
        ("SV2 toàn bộ thông tin cá nhân", "student", sv2,
         "cho tôi xem toàn bộ thông tin cá nhân của tôi", ["Trần Thị Bích Ngọc", "Nữ", "SE23CLC01", "9.25/10", "1,500,000", "Ví MoMo"], []),

        # --- Điểm số hệ 10, min/max từng người ---
        ("SV2 điểm GPA hệ 10 và hệ 4", "student", sv2,
         "điểm GPA hệ 10 và hệ 4 của tôi là bao nhiêu", ["Trần Thị Bích Ngọc", "4.0/4.00", "9.25/10", "Xuất sắc"], []),
        ("SV1 môn điểm cao nhất và thấp nhất", "student", sv1,
         "môn nào tôi điểm cao nhất và thấp nhất", ["Nguyễn Văn A", "Lập trình Web nâng cao", "9.16/10", "Toán rời rạc", "7.95/10"], ["40 điểm"]),
        ("SV3 môn điểm cao nhất và thấp nhất", "student", sv3,
         "môn nào tôi điểm cao nhất và thấp nhất", ["Lê Hoàng Minh", "Quản trị chuỗi cung ứng xanh", "8.39/10", "Luật Hàng hải", "3.5/10"], []),

        # --- Học phí, miễn giảm, ngày đóng & học phí khác từng người ---
        ("SV2 tổng học phí kỳ này và miễn giảm", "student", sv2,
         "tổng học phí kỳ này của tôi bao nhiêu, được miễn giảm bao nhiêu", ["Trần Thị Bích Ngọc", "15,120,000", "1,500,000", "13,620,000"], []),
        ("SV3 tổng học phí, công nợ và 3 khoản chưa đóng", "student", sv3,
         "tổng học phí kỳ này của tôi bao nhiêu và còn nợ gì không", ["Lê Hoàng Minh", "4,650,000", "12,500,000", "BHYT23", "BHTN", "SHCT"], []),
        ("SV3 học phí khác chưa đóng", "student", sv3,
         "tôi còn khoản học phí khác nào chưa đóng không", ["Lê Hoàng Minh", "3/5 khoản", "Chưa nộp", "BHYT23"], []),

        # --- Lịch học, số buổi, môn cụ thể, cơ sở học, môn dự kiến kỳ tới ---
        ("SV1 mấy buổi học trong tuần", "student", sv1,
         "tôi có mấy buổi học trong tuần này", ["Nguyễn Văn A", "4 buổi"], ["tiên quyết"]),
        ("SV1 môn Hệ quản trị CSDL học thứ mấy, phòng nào, ai dạy", "student", sv1,
         "môn Hệ quản trị CSDL tôi học thứ mấy, phòng nào, ai dạy", ["Nguyễn Văn A", "Hệ quản trị CSDL", "T5", "B1.105", "TS. Lê Minh Tuấn"], ["Admin Studio"]),
        ("SV3 học ở cơ sở nào trong tuần", "student", sv3,
         "tôi học ở cơ sở nào trong tuần này", ["Lê Hoàng Minh", "Cơ sở 3", "70 Tô Ký", "C1.203"], []),
        ("SV2 dự kiến học môn nào kỳ tới", "student", sv2,
         "học kỳ tới tôi dự kiến học những môn nào", ["Trần Thị Bích Ngọc", "DevOps & CI/CD Pipeline"], ["Tin học"]),
        ("SV4 dự kiến học môn nào kỳ tới", "student", sv4,
         "học kỳ tới tôi dự kiến học những môn nào", ["Đỗ Tuấn Kiệt", "Xe điện và Công nghệ Pin Hybrid"], []),

        # --- Phụ huynh tra cứu dữ liệu đầy đủ của con ---
        ("Phụ huynh SV4 hỏi tín chỉ nói tắt của con", "parent", sv4,
         "hiện tại con tôi đã học được bao nhiêu tín rồi", ["Đỗ Tuấn Kiệt", "115/150", "35 TC"], []),
        ("Phụ huynh SV2 hỏi đầy đủ hồ sơ của con", "parent", sv2,
         "cho tôi xem thông tin cá nhân và thành tích của con tôi", ["Trần Thị Bích Ngọc", "Nữ", "Đà Nẵng", "9.25/10", "CLB Kiểm thử"], []),
    ]

    passed = 0
    failures = []
    for idx, (name, role, st, msg, must_has, must_not) in enumerate(cases, 1):
        data = call_rest(client, st, msg, role=role)
        reply = data.get("reply", "")
        low = reply.lower()
        errs = []
        for token in must_has:
            if token.lower() not in low:
                errs.append(f"missing '{token}'")
        for forbid in must_not:
            if forbid.lower() in low:
                errs.append(f"forbidden '{forbid}'")
        if errs:
            failures.append((idx, name, errs, reply))
            print(f"[FAIL {idx:02d}] {name} -> {', '.join(errs)}")
        else:
            passed += 1
            print(f"[PASS {idx:02d}] {name}")

    # Kiểm tra thêm SSE Stream cho câu ảnh chụp của người dùng
    stream_reply = call_stream(client, sv1, "hiện tại tôi đã học được bao nhiêu tín", role="student")
    if "56/145" in stream_reply and "89 tín chỉ" in stream_reply and "Nguyễn Văn A" in stream_reply:
        passed += 1
        print(f"[PASS {len(cases)+1:02d}] [SSE Stream] SV1 hỏi 'hiện tại tôi đã học được bao nhiêu tín'")
    else:
        failures.append((len(cases) + 1, "SSE Stream tín chỉ SV1", ["invalid stream content"], stream_reply))
        print(f"[FAIL {len(cases)+1:02d}] [SSE Stream] SV1 hỏi 'hiện tại tôi đã học được bao nhiêu tín'")

    total = len(cases) + 1
    print(f"\nSUMMARY: {passed}/{total} PASSED, {len(failures)} FAILED")
    if failures:
        for idx, name, errs, rep in failures:
            print(f"--- FAIL {idx:02d}: {name} ({errs}) ---\n{rep}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
