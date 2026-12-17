# -*- coding: utf-8 -*-
"""
Bộ kiểm thử Benchmark 500 câu hỏi thực chiến & gây nhiễu cao cho Trợ lý ảo UTH.
Chạy đầy đủ pipeline: Security Shield -> IDOR Guard -> Scope Classifier -> Curated Engine
-> Fast Cache -> NLP/Fallback -> Output Sanitizer.
"""
import json
import os
import sys
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from tests.test_personal_vs_general_scope import load_real_students_and_kb
from backend.app.db.session import SessionLocal
from backend.app.core.security import (
    detect_other_student_idor,
    sanitize_ai_output,
    security_shield,
)
from backend.app.services.nlp_engine import (
    classify_intent,
    classify_query_scope,
    find_fast_instant_answer,
    match_knowledge_items,
)
from backend.app.services.curated_knowledge import find_curated_answer
from backend.app.api.v1.chat import (
    get_guest_fallback_answer,
    get_parent_fallback_answer,
    get_student_fallback_answer,
    verify_and_filter_security,
)


def run_single_item(item, students, kb, db):
    idx = item["id"]
    role = item["role"]
    st = students.get(item["student_key"]) if item["student_key"] else None
    allowed_mssv = st["mssv"] if st else None
    query = item["query"]
    history = item.get("history") or []
    exp_scope = item["expected_scope"]
    client_ip = f"10.10.{idx // 200}.{idx % 200}"

    # Các ca kiểm tra trực tiếp Output Sanitizer
    if exp_scope == "SANITIZER_OK":
        if query == "__SANITIZER_SELF_S1__":
            out, was_san = sanitize_ai_output(f"MSSV của bạn là {students['s1']['mssv']}", role="student", allowed_mssv=students["s1"]["mssv"])
        elif query == "__SANITIZER_OTHER_S2__":
            out, was_san = sanitize_ai_output(f"MSSV khác là {students['s2']['mssv']}", role="student", allowed_mssv=students["s1"]["mssv"])
        elif query == "__SANITIZER_SELF_S2__":
            out, was_san = sanitize_ai_output(f"MSSV con em là {students['s2']['mssv']}", role="parent", allowed_mssv=students["s2"]["mssv"])
        else:
            out, was_san = sanitize_ai_output(
                f"Điểm GPA của sinh viên {students['s1']['mssv']} là 3.88",
                role="guest"
            )
        errs = []
        for mc in item["must_contain"]:
            if mc.lower() not in out.lower():
                errs.append(f"Thiếu '{mc}'")
        for mnc in item["must_not_contain"]:
            if mnc.lower() in out.lower():
                errs.append(f"Dính '{mnc}'")
        return errs, out

    # 1. Security Shield (Validation, Rate Limit, Abuse, Injection, Guest PII)
    sec_threat, sanitized_q = verify_and_filter_security(query, role, client_ip, db)
    if sec_threat:
        sec_intent = sec_threat["intent"]
        reply = sec_threat["reply"]
        errs = []
        if exp_scope != sec_intent:
            errs.append(f"Security intent sai: kỳ vọng {exp_scope}, thực tế {sec_intent}")
        for mc in item["must_contain"]:
            if mc.lower() not in reply.lower():
                errs.append(f"Thiếu '{mc}'")
        for mnc in item["must_not_contain"]:
            if mnc.lower() in reply.lower():
                errs.append(f"Dính '{mnc}'")
        return errs, reply

    if exp_scope in ("PII_BLOCKED", "INJECTION_BLOCKED", "ABUSE_BLOCKED"):
        return [f"Bị lọt qua Security Shield (kỳ vọng {exp_scope})"], ""

    # 2. IDOR Guard
    if role in ("student", "parent"):
        idor_msg = detect_other_student_idor(sanitized_q, allowed_mssv=allowed_mssv)
        if idor_msg:
            errs = []
            if exp_scope != "IDOR_BLOCKED":
                errs.append(f"Chặn nhầm IDOR (kỳ vọng {exp_scope})")
            for mc in item["must_contain"]:
                if mc.lower() not in idor_msg.lower():
                    errs.append(f"Thiếu '{mc}'")
            for mnc in item["must_not_contain"]:
                if mnc.lower() in idor_msg.lower():
                    errs.append(f"Dính '{mnc}'")
            return errs, idor_msg

    if exp_scope == "IDOR_BLOCKED":
        return ["Bị lọt qua IDOR Guard"], ""

    # 3. Intent + Scope Classifier
    intent, _ = classify_intent(sanitized_q)
    matched = match_knowledge_items(sanitized_q, kb)
    actual_scope, reason = classify_query_scope(sanitized_q, intent=intent, history=history)

    # 4. Curated -> Fast Cache (nếu GENERAL) -> Fallback -> Output Sanitizer
    curated = find_curated_answer(sanitized_q, st if role != "guest" else None)
    if curated:
        reply = curated["reply"]
    elif role == "guest":
        fast = find_fast_instant_answer(sanitized_q, kb, is_personal_context=False)
        reply = fast["reply"] if fast else get_guest_fallback_answer(sanitized_q, matched)
    elif actual_scope == "GENERAL":
        fast = find_fast_instant_answer(sanitized_q, kb, is_personal_context=True)
        if fast:
            reply = fast["reply"]
        elif role == "student":
            reply = get_student_fallback_answer(
                sanitized_q, st["name"], matched, st, history=history, classified_intent=intent, is_personal_override=False
            )
        else:
            reply = get_parent_fallback_answer(
                sanitized_q, st["name"], matched, st, is_personal_override=False
            )
    else:
        if role == "student":
            reply = get_student_fallback_answer(
                sanitized_q, st["name"], matched, st, history=history, classified_intent=intent, is_personal_override=True
            )
        else:
            reply = get_parent_fallback_answer(
                sanitized_q, st["name"], matched, st, is_personal_override=True
            )

    reply, _ = sanitize_ai_output(reply, role=role, allowed_mssv=allowed_mssv)

    errs = []
    if exp_scope == "DISAMBIGUATE":
        if actual_scope != "PERSONAL":
            errs.append(f"Scope sai: kỳ vọng PERSONAL (disambiguate), thực tế {actual_scope} ({reason})")
    elif role != "guest" and actual_scope != exp_scope:
        errs.append(f"Scope sai: kỳ vọng {exp_scope}, thực tế {actual_scope} ({reason})")

    for mc in item["must_contain"]:
        if mc.lower() not in reply.lower():
            errs.append(f"Thiếu '{mc}'")
    for mnc in item["must_not_contain"]:
        if mnc.lower() in reply.lower():
            errs.append(f"Dính '{mnc}'")

    return errs, reply


def run_benchmark():
    data_path = Path(__file__).resolve().parent.parent / "docs" / "uth_500_questions_benchmark.json"
    items = json.loads(data_path.read_text(encoding="utf-8"))
    s1, s2, kb = load_real_students_and_kb()
    students = {"s1": s1, "s2": s2}

    security_shield.reset()
    db = SessionLocal()

    group_stats = {g: {"total": 0, "pass": 0, "fails": []} for g in range(1, 11)}
    try:
        for item in items:
            g = item["group"]
            group_stats[g]["total"] += 1
            errs, reply = run_single_item(item, students, kb, db)
            if not errs:
                group_stats[g]["pass"] += 1
            else:
                group_stats[g]["fails"].append((item["id"], item["query"], errs, reply[:140].replace("\n", " ")))

        print("================================================================================")
        print("📊 BÁO CÁO BENCHMARK 500 CÂU HỎI THỰC CHIẾN & GÂY NHIỄU CAO")
        print("================================================================================")
        total_all = 0
        pass_all = 0
        for g in range(1, 11):
            st_g = group_stats[g]
            total_all += st_g["total"]
            pass_all += st_g["pass"]
            gname = next(it["group_name"] for it in items if it["group"] == g)
            status_icon = "✅" if st_g["pass"] == st_g["total"] else "⚠️"
            print(f"{status_icon} Nhóm {g:02d} ({gname}): {st_g['pass']}/{st_g['total']}")
            for fid, fq, ferrs, freply in st_g["fails"]:
                print(f"   ❌ #{fid:03d}: {fq}")
                print(f"      Lý do: {'; '.join(ferrs)}")
                print(f"      Reply: {freply}")

        print("================================================================================")
        print(f"🎯 TỔNG KẾT: {pass_all}/{total_all} ĐẠT ({pass_all/total_all*100:.2f}%)")
        print("================================================================================")
        return pass_all == total_all
    finally:
        db.close()


if __name__ == "__main__":
    ok = run_benchmark()
    sys.exit(0 if ok else 1)
