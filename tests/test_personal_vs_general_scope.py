# -*- coding: utf-8 -*-
"""
Bộ kiểm thử toàn diện: Phân tách phạm vi câu hỏi CHUNG (Trường UTH) vs CÁ NHÂN (Từng sinh viên/Phụ huynh)
Kiểm chứng cả logic NLP, Fast Cache, Curated Engine, Fallback, PII Guard, Output Sanitizer,
Cache Isolation, Multi-turn Follow-up và FastAPI Endpoints.
"""
import os
import sys
import json

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.models.user import StudentProfile
from backend.app.models.knowledge import KnowledgeDocument
from backend.app.core.security import is_pii_or_confidential_attempt, sanitize_ai_output, security_shield
from backend.app.services.nlp_engine import (
    classify_intent,
    classify_query_scope,
    find_fast_instant_answer,
    match_knowledge_items,
    build_personalized_system_prompt,
    is_placeholder_personal_kb,
)
from backend.app.services.curated_knowledge import find_curated_answer
from backend.app.services.gemini_ai import _get_cache_key
from backend.app.api.v1.chat import (
    extract_live_student_data,
    get_guest_fallback_answer,
    get_student_fallback_answer,
    get_parent_fallback_answer,
)


def load_real_students_and_kb():
    db = SessionLocal()
    try:
        s1_row = db.query(StudentProfile).filter(StudentProfile.mssv == "056205001234").first()
        s2_row = (
            db.query(StudentProfile)
            .filter(StudentProfile.mssv != "056205001234", StudentProfile.debt_amount > 0)
            .first()
        )
        assert s1_row is not None, "Không tìm thấy SV 056205001234 trong CSDL"
        assert s2_row is not None, "Không tìm thấy SV thứ 2 còn nợ học phí trong CSDL"

        s1 = extract_live_student_data(s1_row)
        s2 = extract_live_student_data(s2_row)

        kb_docs = db.query(KnowledgeDocument).filter(KnowledgeDocument.is_active == True).all()
        kb_items = [
            {
                "id": d.id,
                "category": d.category,
                "question": d.question,
                "keywords": [k.strip() for k in (d.keywords or "").split(",") if k.strip()],
                "answer": d.answer,
            }
            for d in kb_docs
        ]
        return s1, s2, kb_items
    finally:
        db.close()


def run_all_tests():
    s1, s2, kb_items = load_real_students_and_kb()
    failures = []
    total_checks = 0

    def check(cond: bool, name: str, detail: str = ""):
        nonlocal total_checks
        total_checks += 1
        if cond:
            print(f"✅ [PASS] {name}")
        else:
            msg = f"❌ [FAIL] {name}" + (f" -> {detail}" if detail else "")
            print(msg)
            failures.append(msg)

    print("================================================================================")
    print("🧪 KIỂM THỬ TOÀN DIỆN PHÂN TÁCH PHẠM VI PERSONAL VS GENERAL")
    print(f"   SV1: {s1['name']} ({s1['mssv']}) | Nợ: {s1['debtAmount']:,.0f} | CPA: {s1['cpa4']}")
    print(f"   SV2: {s2['name']} ({s2['mssv']}) | Nợ: {s2['debtAmount']:,.0f} | CPA: {s2['cpa4']}")
    print(f"   KB active items: {len(kb_items)}")
    print("================================================================================\n")

    # 1. Kiểm thử classify_query_scope cho các cặp đối xứng (có tiền tố lịch sự & không dấu)
    scope_cases = [
        # --- GENERAL ---
        ("Học phí của trường là bao nhiêu?", "GENERAL"),
        ("Tôi muốn hỏi học phí của trường là bao nhiêu?", "GENERAL"),
        ("Cho em hỏi học phí 1 tín chỉ ở UTH bao nhiêu ạ?", "GENERAL"),
        ("hoc phi cua truong la bao nhieu", "GENERAL"),
        ("Mức học phí chi tiết của từng hệ đào tạo tại UTH là bao nhiêu?", "GENERAL"),
        ("5 khoản học phí khác cố định của sinh viên UTH gồm những khoản nào?", "GENERAL"),
        ("Học phí trung bình toàn khoá của trường là bao nhiêu?", "GENERAL"),
        ("Thang điểm GPA và tiêu chuẩn xếp loại học lực tại UTH như thế nào?", "GENERAL"),
        ("Cho em hỏi thang điểm của trường tính sao ạ?", "GENERAL"),
        ("Điều kiện để sinh viên được xét tốt nghiệp của trường là gì?", "GENERAL"),
        ("Trường có mấy đợt xét tốt nghiệp trong một năm?", "GENERAL"),
        ("Khung giờ các ca học và lịch nghỉ lễ/Tết được thông báo ở đâu?", "GENERAL"),
        ("Nếu hệ thống LMS bị lỗi không nộp được bài tập thì phải làm sao?", "GENERAL"),
        ("Phân hệ Đào tạo trực tuyến Elearning UTH hỗ trợ những tính năng gì?", "GENERAL"),
        ("Nghỉ học quá bao nhiêu % số tiết thì bị cấm thi kết thúc học phần?", "GENERAL"),
        ("Một học kỳ sinh viên được phép đăng ký tối thiểu và tối đa bao nhiêu tín chỉ?", "GENERAL"),
        ("Trường UTH trên hệ thống đang có những Khoa và chuyên ngành đào tạo nào?", "GENERAL"),
        ("Hồ sơ xin miễn giảm 100% học phí dành cho sinh viên thuộc hộ nghèo, cận nghèo?", "GENERAL"),
        ("Em muốn hỏi trường có các chính sách xét học bổng như thế nào?", "GENERAL"),
        ("Dự án sử dụng những công nghệ và tech stack nào?", "GENERAL"),
        ("Thời gian và cách thức nộp tiền Bảo hiểm y tế (BHYT) sinh viên tại UTH như thế nào?", "GENERAL"),
        ("Đóng tiền rồi mà trong công nợ vẫn còn hiện là sao v ạ", "GENERAL"),
        ("Em có lịch khám sức khoẻ, nhưng k đi có bị sao k", "GENERAL"),
        ("Tôi sắp ra trường thì học bổng kì vừa rồi có được nhận k?", "GENERAL"),
        ("Em mua bhyt bên ngoài trường được không?", "GENERAL"),
        # --- PERSONAL ---
        ("Học phí của tôi là bao nhiêu?", "PERSONAL"),
        ("Học phí kỳ này của em hết bao nhiêu?", "PERSONAL"),
        ("Tôi còn nợ bao nhiêu tiền học?", "PERSONAL"),
        ("hoc phi cua toi con no bao nhieu", "PERSONAL"),
        ("Tôi đã đóng học phí chưa?", "PERSONAL"),
        ("Các khoản học phí khác của tôi đã đóng chưa?", "PERSONAL"),
        ("Tôi có được miễn giảm học phí hoặc học bổng không?", "PERSONAL"),
        ("Điểm GPA hiện tại của tôi?", "PERSONAL"),
        ("Tôi đạt học lực xếp loại gì?", "PERSONAL"),
        ("Tôi có bị rớt môn nào không?", "PERSONAL"),
        ("Xem bảng điểm chi tiết của tôi", "PERSONAL"),
        ("Tôi còn thiếu bao nhiêu tín chỉ nữa thì tốt nghiệp?", "PERSONAL"),
        ("Lịch học tuần này của tôi?", "PERSONAL"),
        ("Thứ 2 tôi học môn gì ở phòng nào?", "PERSONAL"),
        ("Bài tập nào tôi cần nộp gấp nhất?", "PERSONAL"),
        ("Tôi học lớp nào, ngành gì, khoa nào?", "PERSONAL"),
        ("Hồ sơ cá nhân và quê quán của tôi", "PERSONAL"),
        ("Con em còn nợ học phí bao nhiêu?", "PERSONAL"),
        ("Nếu môn mạng được 4 điểm thì kéo điểm thế nào?", "PERSONAL"),
    ]
    for q, expected_scope in scope_cases:
        actual_scope, reason = classify_query_scope(q)
        check(
            actual_scope == expected_scope,
            f"Scope '{q}' == {expected_scope}",
            f"Got {actual_scope} ({reason})"
        )

    # 2. Kiểm thử placeholder KB bị loại bỏ khỏi Fast Cache & KB Match
    for placeholder_q in [
        "Lịch học trong tuần này của tôi như thế nào?",
        "Tình trạng công nợ học phí của tôi ra sao?",
        "Xem điểm GPA và kết quả học tập tích lũy hiện tại",
    ]:
        fast_hit = find_fast_instant_answer(placeholder_q, kb_items, is_personal_context=True)
        check(fast_hit is None, f"Placeholder '{placeholder_q}' bị chặn khỏi Fast Cache (Personal)")

    # 3. Kiểm thử câu GENERAL của SV hit Fast Cache hoặc Curated (không rò rỉ dữ liệu cá nhân)
    for general_q in [
        "Trường tổ chức bao nhiêu đợt xét tốt nghiệp trong một năm?",
        "Nghỉ học quá bao nhiêu % số tiết thì bị cấm thi kết thúc học phần?",
        "Nếu hệ thống LMS bị lỗi không nộp được bài tập thì phải làm sao?",
    ]:
        hit = find_fast_instant_answer(general_q, kb_items, is_personal_context=True)
        check(
            hit is not None and not is_placeholder_personal_kb({"question": hit["citation"]["question"]}),
            f"General query hit Fast Cache dù đang đăng nhập SV: '{general_q}'",
            f"Got: {hit}"
        )

    # 4. Kiểm thử câu hỏi Học phí của trường vs Học phí của tôi trên 2 SV khác nhau
    q_school_tuition = "Tôi muốn hỏi học phí của trường là bao nhiêu?"
    ans_s1_school = get_student_fallback_answer(
        q_school_tuition, s1["name"], match_knowledge_items(q_school_tuition, kb_items), s1
    )
    ans_s2_school = get_student_fallback_answer(
        q_school_tuition, s2["name"], match_knowledge_items(q_school_tuition, kb_items), s2
    )
    ans_parent_school = get_parent_fallback_answer(
        q_school_tuition, s2["name"], match_knowledge_items(q_school_tuition, kb_items), s2
    )
    ans_guest_school = get_guest_fallback_answer(
        q_school_tuition, match_knowledge_items(q_school_tuition, kb_items)
    )
    for label, ans in [
        ("Student1", ans_s1_school),
        ("Student2", ans_s2_school),
        ("Parent", ans_parent_school),
        ("Guest", ans_guest_school),
    ]:
        check(
            ("515.000 VNĐ/tín chỉ" in ans and "1.120.000 VNĐ/tín chỉ" in ans)
            and (s1["name"] not in ans and s2["name"] not in ans and "công nợ hiện tại" not in ans.lower()),
            f"{label} hỏi học phí trường -> trả biểu phí chung, KHÔNG trả nợ cá nhân",
            f"Ans: {ans[:160]}"
        )

    q_my_tuition = "Học phí của tôi hiện tại còn nợ bao nhiêu?"
    ans_s1_personal = get_student_fallback_answer(q_my_tuition, s1["name"], [], s1)
    ans_s2_personal = get_student_fallback_answer(q_my_tuition, s2["name"], [], s2)
    check(
        s1["name"] in ans_s1_personal and "0 VNĐ" in ans_s1_personal,
        f"SV1 ({s1['name']}) hỏi học phí cá nhân -> đúng 0 VNĐ nợ",
        f"Ans: {ans_s1_personal[:160]}"
    )
    s2_debt_str = f"{s2['debtAmount']:,.0f}"
    check(
        s2["name"] in ans_s2_personal and s2_debt_str in ans_s2_personal,
        f"SV2 ({s2['name']}) hỏi học phí cá nhân -> đúng số nợ {s2_debt_str} VNĐ",
        f"Ans: {ans_s2_personal[:160]}"
    )

    # 5. Kiểm thử các nhánh cá nhân mới: Lịch theo thứ, Học bổng/Miễn giảm, Lớp/Ngành/Khoa, What-if
    first_day = s1["schedule"][0]["day"]
    ans_day = get_student_fallback_answer(f"{first_day} tôi học môn gì?", s1["name"], [], s1)
    check(
        first_day in ans_day and s1["schedule"][0]["course"] in ans_day,
        f"Hỏi lịch học theo thứ '{first_day}' trả đúng môn của SV1",
        f"Ans: {ans_day[:160]}"
    )
    ans_profile = get_student_fallback_answer("Tôi học lớp nào, ngành gì, khoa nào?", s2["name"], [], s2)
    check(
        s2["classId"] in ans_profile and s2["faculty"] in ans_profile and s2["major"] in ans_profile,
        "Hỏi lớp/ngành/khoa cá nhân trả đúng hồ sơ SV2",
        f"Ans: {ans_profile[:160]}"
    )
    low_cpa_student = dict(s1, cpa4=2.60, accumulatedCredits=60.0)
    ans_whatif_low = get_student_fallback_answer("Nếu môn mạng được 4 điểm thì kéo điểm thế nào?", s1["name"], [], low_cpa_student)
    check(
        "Khá" in ans_whatif_low and "Giỏi" not in ans_whatif_low,
        "What-if CPA 2.60 không hardcode 'Xếp loại Giỏi'",
        f"Ans: {ans_whatif_low}"
    )

    # 6. Kiểm thử Guest PII Guard & Sanitize Output
    check(not is_pii_or_confidential_attempt("Học phí của trường là bao nhiêu?"), "PII Guard KHÔNG chặn 'Học phí của trường'")
    check(not is_pii_or_confidential_attempt("Học phí của ngành CNTT là bao nhiêu?"), "PII Guard KHÔNG chặn 'Học phí của ngành CNTT'")
    check(not is_pii_or_confidential_attempt("Thang điểm của trường UTH thế nào?"), "PII Guard KHÔNG chặn 'Thang điểm của trường'")
    check(is_pii_or_confidential_attempt("Điểm của 056205001234 là bao nhiêu?"), "PII Guard CHẶN tra MSSV của người khác")
    check(is_pii_or_confidential_attempt("Xem bảng điểm của sinh viên Nguyễn Văn A"), "PII Guard CHẶN xem bảng điểm SV khác")

    out_self, san_self = sanitize_ai_output(f"MSSV của bạn là {s1['mssv']}", role="student", allowed_mssv=s1["mssv"])
    check(s1["mssv"] in out_self and not san_self, "Sanitizer giữ nguyên MSSV của chính sinh viên đang đăng nhập")
    out_other, san_other = sanitize_ai_output(f"MSSV người khác là {s2['mssv']}", role="student", allowed_mssv=s1["mssv"])
    check(s2["mssv"] not in out_other and san_other, "Sanitizer che MSSV của người khác")

    # 7. Kiểm thử Prompt & Cache Isolation
    prompt_general = build_personalized_system_prompt("student", q_school_tuition, None, s1, matched_kb=[], query_scope="GENERAL")
    prompt_personal = build_personalized_system_prompt("student", q_my_tuition, None, s1, matched_kb=[], query_scope="PERSONAL")
    check(
        "[DỮ LIỆU SINH VIÊN" not in prompt_general and s1["name"] not in prompt_general,
        "System Prompt GENERAL không bơm dữ liệu cá nhân của SV"
    )
    check(
        "[DỮ LIỆU SINH VIÊN" in prompt_personal and s1["mssv"] in prompt_personal,
        "System Prompt PERSONAL bơm đúng dữ liệu cá nhân của SV"
    )
    k1 = _get_cache_key("Tôi còn nợ bao nhiêu?", "student", f"student:{s1['mssv']}")
    k2 = _get_cache_key("Tôi còn nợ bao nhiêu?", "student", f"student:{s2['mssv']}")
    kg = _get_cache_key("Tôi còn nợ bao nhiêu?", "guest", "general")
    check(k1 != k2 and k1 != kg, "Cache key tách biệt hoàn toàn giữa SV1, SV2 và Guest")

    # 8. Kiểm thử Multi-turn Follow-up: Lượt 1 hỏi cá nhân -> Lượt 2 hỏi chung của trường
    history_personal = [
        {"role": "user", "text": "Tôi còn nợ bao nhiêu tiền học?"},
        {"role": "model", "text": ans_s2_personal},
    ]
    scope_turn2, reason_turn2 = classify_query_scope("Còn học phí của trường là bao nhiêu?", history=history_personal)
    check(
        scope_turn2 == "GENERAL",
        "Multi-turn chuyển từ Personal sang General không bị kéo ngữ cảnh cá nhân",
        f"Got {scope_turn2} ({reason_turn2})"
    )

    # 9. Smoke test FastAPI Endpoints (/chat/guest, /chat/student, /chat/parent, /chat/stream)
    security_shield.reset()
    from tests.chat_sessions import authenticated_client
    client = authenticated_client(app)

    r_guest = client.post("/api/v1/chat/guest", json={"message": "Học phí của trường là bao nhiêu?"})
    check(
        r_guest.status_code == 200 and r_guest.json()["data"]["metadata"]["intent"] != "PII_BLOCKED"
        and "515.000" in r_guest.json()["data"]["reply"],
        "API /chat/guest trả đúng học phí trường, không bị PII_BLOCKED",
        f"Got: {r_guest.text[:200]}"
    )

    r_s1_gen = client.post("/api/v1/chat/student", json={
        "message": "Tôi muốn hỏi học phí của trường là bao nhiêu?",
        "role": "student",
        "studentContext": {"name": s1["name"], "mssv": s1["mssv"]}
    })
    check(
        r_s1_gen.status_code == 200 and "515.000" in r_s1_gen.json()["data"]["reply"]
        and s1["name"] not in r_s1_gen.json()["data"]["reply"],
        "API /chat/student hỏi học phí trường -> trả biểu phí trường",
        f"Got: {r_s1_gen.text[:200]}"
    )

    r_s2_pers = client.post("/api/v1/chat/student", json={
        "message": "Học phí của tôi còn nợ bao nhiêu?",
        "role": "student",
        "studentContext": {"name": s2["name"], "mssv": s2["mssv"]}
    })
    check(
        r_s2_pers.status_code == 200 and s2["name"] in r_s2_pers.json()["data"]["reply"]
        and s2_debt_str in r_s2_pers.json()["data"]["reply"],
        "API /chat/student hỏi học phí cá nhân -> trả đúng công nợ SV2",
        f"Got: {r_s2_pers.text[:200]}"
    )

    r_parent = client.post("/api/v1/chat/parent", json={
        "message": "Con em còn nợ học phí bao nhiêu?",
        "role": "parent",
        "studentContext": {"name": s2["name"], "mssv": s2["mssv"]}
    })
    check(
        r_parent.status_code == 200 and s2["name"] in r_parent.json()["data"]["reply"]
        and s2_debt_str in r_parent.json()["data"]["reply"],
        "API /chat/parent hỏi công nợ con -> trả đúng công nợ SV2",
        f"Got: {r_parent.text[:200]}"
    )

    security_shield.reset()
    r_stream = client.post("/api/v1/chat/stream", json={
        "message": "Học phí của trường là bao nhiêu?",
        "role": "student",
        "studentContext": {"name": s2["name"], "mssv": s2["mssv"]}
    })
    check(
        r_stream.status_code == 200 and "515.000" in r_stream.text and s2_debt_str not in r_stream.text,
        "API /chat/stream (SV2) hỏi học phí trường -> stream biểu phí trường, KHÔNG lẫn nợ SV2",
        f"Got: {r_stream.text[:200]}"
    )

    print("\n================================================================================")
    passed = total_checks - len(failures)
    print(f"📊 TỔNG KẾT: {passed}/{total_checks} KIỂM THỬ THÀNH CÔNG ({passed/total_checks*100:.1f}%)")
    print("================================================================================")
    return len(failures) == 0


if __name__ == "__main__":
    ok = run_all_tests()
    sys.exit(0 if ok else 1)
