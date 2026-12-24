# -*- coding: utf-8 -*-
"""
Bộ kiểm thử hồi quy cho toàn bộ lỗi thực tế người dùng báo cáo qua ảnh chụp
và đợt rà soát Q&A diện rộng trên hệ thống Sinh viên & Khách UTH.
"""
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


def run_chat(client: TestClient, student: dict | None, message: str, history: list | None = None, role: str = "student") -> dict:
    security_shield.reset()
    _response_cache.clear()

    if role == "guest":
        resp = client.post("/api/v1/chat/guest", json={"message": message, "history": history or []})
    else:
        payload = {
            "message": message,
            "history": history or [],
            "studentContext": {
                "mssv": student["mssv"],
                "name": student["name"],
                "gpa": student["gpa4"],
                "debt": student["debtAmount"],
                "major": student.get("major", "Công nghệ thông tin"),
                "cohort": student.get("cohort", "2023"),
            },
        }
        resp = client.post(f"/api/v1/chat/{role}", json=payload)

    assert resp.status_code == 200, f"HTTP {resp.status_code}: {resp.text}"
    body = resp.json()
    assert body.get("success") is True, f"Failed response: {body}"
    return body["data"]


def main():
    s1, s2, _ = load_real_students_and_kb()
    from tests.chat_sessions import authenticated_client
    client = authenticated_client(app)

    cases = [
        # --- 6 ảnh chụp thực tế của người dùng ---
        {
            "name": "[Ảnh 1] Cần học bao nhiêu tín chỉ để tốt nghiệp (SV1)",
            "role": "student",
            "student": s1,
            "message": "cho tôi biết tôi cần học bao nhiêu tín chỉ để tốt nghiệp",
            "must_contain": ["Nguyễn Văn A", "56/145", "89 tín chỉ"],
            "must_not_contain": ["QUY ĐỊNH XÉT VÀ CẤP VĂN BẰNG", "###"],
        },
        {
            "name": "[Ảnh 2] Hỏi lịch học Thứ 5 teencode (SV1)",
            "role": "student",
            "student": s1,
            "message": "cho e hoi thu 5 e hoc mon j",
            "must_contain": ["Nguyễn Văn A", "Thứ 5", "B1.105", "Hệ quản trị CSDL"],
            "must_not_contain": ["tạm thời gián đoạn", "###"],
        },
        {
            "name": "[Ảnh 3] Điểm số các môn học của tôi (SV1)",
            "role": "student",
            "student": s1,
            "message": "cho tôi biết điểm số các môn học của tôi",
            "must_contain": ["Bảng điểm chi tiết", "Nguyễn Văn A", "IT201", "8.26/10"],
            "must_not_contain": ["###"],
        },
        {
            "name": "[Ảnh 4] Điểm những môn tôi đang học (SV1)",
            "role": "student",
            "student": s1,
            "message": "cho tôi biết điểm những môn tôi đang học",
            "must_contain": ["Nguyễn Văn A", "đang học", "chưa có điểm tổng kết"],
            "must_not_contain": ["học vượt", "###"],
        },
        {
            "name": "[Ảnh 5] Trường UTH gồm có mấy dãy phòng (SV1)",
            "role": "student",
            "student": s1,
            "message": "trường UTH gồm có mấy dãy phòng",
            "must_contain": ["3 cơ sở", "Khu A", "Khu B", "Võ Oanh"],
            "must_not_contain": ["2 cơ sở", "###"],
        },
        {
            "name": "[Ảnh 5b] Giới thiệu cho tôi về trường UTH (SV1)",
            "role": "student",
            "student": s1,
            "message": "giới thiệu cho tôi về trường UTH",
            "must_contain": ["Trường Đại học Giao thông Vận tải TP.HCM", "GTS", "18/5/1988", "3 cơ sở"],
            "must_not_contain": ["Giấy giới thiệu thực tập", "###"],
        },
        {
            "name": "[Ảnh 6] Học phí những năm về trc trong hội thoại nối tiếp sau học phí cá nhân (SV1)",
            "role": "student",
            "student": s1,
            "history": [
                {"role": "user", "text": "học phí kỳ này của tôi bao nhiêu"},
                {"role": "model", "text": "Học phí của Nguyễn Văn A (056205001234): Bạn đã hoàn tất 100% học phí học kỳ này (14,850,000 VNĐ)."},
            ],
            "message": "còn học phí những năm về trc thì sao",
            "must_contain": ["khóa tuyển sinh", "515.000", "không tăng học phí trong 3 năm đầu"],
            "must_not_contain": ["14,850,000", "công nợ hiện tại: 0 VNĐ", "###"],
        },
        # --- Các lỗi phát hiện trong đợt rà soát 30 câu hỏi ---
        {
            "name": "[Rà soát 1] Cho tôi biết tôi đang học những môn nào",
            "role": "student",
            "student": s1,
            "message": "cho tôi biết tôi đang học những môn nào",
            "must_contain": ["Nguyễn Văn A", "đang học"],
            "must_not_contain": ["học vượt", "###"],
        },
        {
            "name": "[Rà soát 2] Các môn tôi đang học kỳ này là gì",
            "role": "student",
            "student": s1,
            "message": "các môn tôi đang học kỳ này là gì",
            "must_contain": ["Nguyễn Văn A", "đang học"],
            "must_not_contain": ["học vượt", "###"],
        },
        {
            "name": "[Rà soát 3] Điểm tất cả các môn tôi đã học",
            "role": "student",
            "student": s1,
            "message": "điểm tất cả các môn tôi đã học",
            "must_contain": ["Bảng điểm chi tiết", "Nguyễn Văn A", "IT3041", "IT2012"],
            "must_not_contain": ["share bài viết", "###"],
        },
        {
            "name": "[Rà soát 4] Tôi cần học thêm bao nhiêu tín chỉ nữa",
            "role": "student",
            "student": s1,
            "message": "tôi cần học thêm bao nhiêu tín chỉ nữa",
            "must_contain": ["Nguyễn Văn A", "89 tín chỉ"],
            "must_not_contain": ["mở thêm lớp học phần", "###"],
        },
        {
            "name": "[Rà soát 5] Phòng công tác sinh viên ở đâu",
            "role": "student",
            "student": s1,
            "message": "phòng công tác sinh viên ở đâu",
            "must_contain": ["Phòng A-104", "028", "3512 0783"],
            "must_not_contain": ["Bảo hiểm y tế", "BHYT", "###"],
        },
        {
            "name": "[Rà soát 6] Phòng đào tạo ở phòng nào và số điện thoại",
            "role": "student",
            "student": s1,
            "message": "phòng đào tạo ở phòng nào và số điện thoại",
            "must_contain": ["Phòng Đào tạo", "3512 7440", "Võ Oanh"],
            "must_not_contain": ["###"],
        },
        {
            "name": "[Rà soát 7] Cách liên hệ nhà trường hoặc hotline UTH",
            "role": "student",
            "student": s1,
            "message": "cách liên hệ nhà trường hoặc hotline UTH",
            "must_contain": ["3899 2862", "support.ut.edu.vn"],
            "must_not_contain": ["đổi ảnh", "###"],
        },
        {
            "name": "[Rà soát 8] Lịch sử đóng học phí các kỳ trước của tôi xem ở đâu",
            "role": "student",
            "student": s1,
            "message": "lịch sử đóng học phí các kỳ trước của tôi xem ở đâu",
            "must_contain": ["Nguyễn Văn A", "Lịch sử giao dịch", "Thanh toán & Công nợ"],
            "must_not_contain": ["###"],
        },
        # --- Kiểm tra chống hồi quy các câu biên ---
        {
            "name": "[Biên 1] Em đang học năm 1, thư viện mở cửa mấy giờ (giữ GENERAL)",
            "role": "student",
            "student": s1,
            "message": "Em đang học năm 1, thư viện mở cửa mấy giờ?",
            "must_contain": ["Thư viện Trung tâm UTH", "07:30"],
            "must_not_contain": ["Nguyễn Văn A", "###"],
        },
        {
            "name": "[Biên 2] Tôi muốn xin giấy giới thiệu thực tập thì làm sao (giữ TC11)",
            "role": "student",
            "student": s1,
            "message": "Tôi muốn xin giấy giới thiệu thực tập thì làm sao?",
            "must_contain": ["Giấy giới thiệu thực tập", "daotao.ut.edu.vn/bieu-mau"],
            "must_not_contain": ["18/5/1988", "###"],
        },
        {
            "name": "[Biên 3] Khách vãng lai hỏi giới thiệu về trường UTH",
            "role": "guest",
            "student": None,
            "message": "giới thiệu cho tôi về trường UTH",
            "must_contain": ["Trường Đại học Giao thông Vận tải TP.HCM", "3 cơ sở"],
            "must_not_contain": ["Giấy giới thiệu thực tập", "###"],
        },
        {
            "name": "[Biên 4] Khách vãng lai hỏi trường UTH gồm có mấy dãy phòng",
            "role": "guest",
            "student": None,
            "message": "trường UTH gồm có mấy dãy phòng",
            "must_contain": ["3 cơ sở", "Khu A", "Khu B"],
            "must_not_contain": ["2 cơ sở", "###"],
        },
    ]

    passed = 0
    failures = []
    for idx, tc in enumerate(cases, 1):
        data = run_chat(
            client,
            tc.get("student"),
            tc["message"],
            history=tc.get("history"),
            role=tc["role"],
        )
        reply = data.get("reply", "")
        low = reply.lower()

        bad = []
        for token in tc.get("must_contain", []):
            if token.lower() not in low:
                bad.append(f"missing '{token}'")
        for forbid in tc.get("must_not_contain", []):
            if forbid.lower() in low:
                bad.append(f"forbidden '{forbid}'")
        if reply.rstrip().endswith("###"):
            bad.append("trailing '###'")

        if bad:
            failures.append((idx, tc["name"], bad, reply))
            print(f"[FAIL {idx:02d}] {tc['name']} -> {', '.join(bad)}")
        else:
            passed += 1
            print(f"[PASS {idx:02d}] {tc['name']}")

    print(f"\nSUMMARY: {passed}/{len(cases)} PASSED, {len(failures)} FAILED")
    if failures:
        for idx, name, bad, rep in failures:
            print(f"--- FAIL {idx:02d}: {name} ({bad}) ---\n{rep}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
