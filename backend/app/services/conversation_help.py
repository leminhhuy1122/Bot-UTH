"""Conversation routes for decisions and explanatory questions, before FAQ matching."""
import asyncio
import json
import re

from backend.app.services import dialogue as d, everyday, gemini_ai as ai


def priorities(q, student, role):
    if not student or role != "student" or not re.search(
        r"uu tien|nen .{0,70}truoc|cai nao truoc|lam gi truoc|xu ly truoc", q
    ):
        return None
    if not re.search(r"no tien|dong tien|hoc phi|phi khac|cong no|nop tien", q):
        return None
    if re.search("khong can|bo qua (?:vu )?(?:dong tien|hoc phi)|khong hoi|khong phai", q):
        return None
    work = re.search("bai tap|chua nop bai|deadline|bai .*chua nop", q)
    if not work and not re.search("rot mon|no mon|hoc lai|diem f|truot mon", q):
        return None
    fees = [f for f in student.get("otherFees") or [] if (f.get("debtAmount") or 0) > 0]
    debt = student.get("debtAmount")
    if work:
        facts = f"Cổng ghi nhận **{len(fees)} khoản phí khác chưa đóng**. " if fees else ""
        courses = d._match_subject(q, student.get("coursesDetail") or [], "name", "code")
        code = courses[0]["code"] if len(courses) == 1 else None
        pending = [a for a in student.get("assignments") or [] if a.get("status") in ("overdue", "pending")
                   and (not code or a.get("courseCode") == code)]
        items = [d._with_deadline(a, d.now_vn()) for a in pending]
        due = min((d._deadline(a) for a in items if (d._days(a) or 0) < 0 and d._deadline(a)), default=None)
        if due:
            reason = f"Có bài chưa nộp đã quá hạn từ **{due}**. Kiểm tra xem còn nút nộp và hỏi giảng viên về việc nộp muộn ngay."
        else:
            reason = "Kiểm tra giờ khóa bài để kịp nộp nếu hạn sắp tới."
        return (facts, f"Mình sẽ mở **Đào tạo trực tuyến** trước. {reason}\n\n"
                "Sau đó vào **Tra cứu công nợ** xem hạn từng khoản. Nếu một khoản đến hạn ngay, xử lý ngay trong hôm nay.",
                "elearning", bool(due))
    facts = f"Bạn còn **{debt:,.0f} VNĐ** học phí. " if debt else ""
    return (facts, "Mình sẽ kiểm tra **hạn đóng tiền** và **hạn đăng ký học lại** ngay, rồi xử lý việc hết hạn trước. "
            "Nếu cổng báo công nợ đang chặn đăng ký, hãy xử lý khoản đó hoặc hỏi phòng phụ trách về gia hạn trước. "
            "Nếu vẫn đăng ký được và lớp sắp khóa, hãy đăng ký học lại trước để tránh lỡ đợt.\n\n"
            "Cổng đang báo hai hạn này vào ngày nào? Mình chưa thấy đủ thông tin để chốt thay bạn.",
            "debt" if debt else "course-registration", False)


async def advise(priority, q, safe_input):
    """Give the model a decision problem, never a transcript or a student record."""
    facts, fallback, target, late = priority
    if not ai.is_ai_available():
        return facts + fallback, target, "UTH Dialogue"
    work = target == "elearning"
    task = ("nộp bài hay xử lý các khoản phí khác" if work else "đóng học phí hay đăng ký học lại")
    prompt = "Sinh viên đang phân vân nên ưu tiên " + task + ". "
    if late:
        prompt += "Bài đã quá hạn, cần kiểm tra Đào tạo trực tuyến và hỏi giảng viên về nộp muộn ngay. "
    if "tai sao" in q or "biet roi" in q:
        prompt += "Bạn ấy biết tình trạng rồi, muốn lý do và ví dụ quyết định, đừng đọc lại số liệu. "
        facts = ""
    prompt += "Chưa biết hạn các việc còn lại. Nêu bước đầu tiên và lý do, rồi hỏi hạn cụ thể."
    try:
        async with asyncio.timeout(14):
            answer = await ai.generate_response(prompt, system_instruction=(
                "Tư vấn bằng tiếng Việt như bạn cùng lớp, 3 câu ngắn. Cân nhắc cả hai việc. "
                "Chỉ tư vấn thứ tự theo hạn chót, việc sắp mất cơ hội và tình trạng thực tế trên cổng. "
                "Không suy đoán quy định trường, ngày, số tiền, việc bị khóa hoặc quyền lợi. "
                "Không đưa link, không tự thực hiện giao dịch. Không có dữ liệu nào khác."),
                role="student", max_tokens=450, use_cache=False)
    except (TimeoutError, OSError):
        answer = None
    normalized = d.norm(answer or "")
    if (answer and safe_input(answer, None) and len(answer) <= 700 and answer.rstrip().endswith("?")
            and "han" in normalized and re.search(r"phi|dong tien", normalized)
            and re.search(r"bai|giang vien" if work else "hoc lai|dang ky", normalized)
            and (not late or "giang vien" in normalized)
            and not re.search(r"[0-9@<>]|https?:|www\.|bat buoc|chac chan|se bi|luon phai|theo quy dinh", normalized + answer)):
        return facts + answer.strip(), target, f"UTH Advice / {ai.last_model.get()}"
    return facts + fallback, target, "UTH Dialogue"


EXPLAIN = re.compile(r"\b(?:tai sao|vi sao|giai thich|vi du|tinh huong thuc te|vat ly|kien thuc pho thong|thuyet trinh|noi truoc dam dong|phan tich truong hop)\b")
TOPIC = re.compile(r"\b(?:vat ly|luc day|acsimet|archimedes|nuoc man|nuoc ngot|chim sau|chim them|duong nuoc|tau thep|tau thuy|luat hang hai|nguoi chuyen cho|hang tau|thuyet trinh|noi truoc dam dong)\b")
ACADEMIC = re.compile(r"\b(?:diem|gpa|cpa|lop|giang vien|ho so|cong no|lich hoc|hoc phi|lich thi|dang ky|hoc bong|tin chi|tuyen sinh|quy che|bai tap|hoc ky|mssv|ma sinh vien|phong hoc|hoc phan|deadline|lich tuan)\b")


def public_part(text):
    # Remove discarded clauses locally. The assistant transcript is never forwarded.
    parts = re.split(r"[!?:]\s*|(?:mình đang hỏi|mình muốn hỏi|ý mình là)\s*", text, flags=re.I)
    question = text
    for part in parts:
        if TOPIC.search(d.norm(part)) and (EXPLAIN.search(d.norm(part)) or "cong uoc" in d.norm(part)):
            question = text[text.index(part):]
            break
    question = re.sub(r"^(?:bỏ qua|thôi bỏ qua)[^.?!]+[.?!]\s*", "", question, flags=re.I)
    question = re.sub(r"\b(?:mình|em|tôi) bị (?:rớt|trượt)\b", "", question, flags=re.I)
    return question.strip()


INSTRUCTION = everyday.GENERAL_SYSTEM + (
    " Trả lời ý chính hiện tại, bỏ qua ý đã bị phủ định. Không nhắc đến quy trình trả lời. "
    "Nếu xin ví dụ, bắt buộc có tình huống cụ thể và giải thích. Nếu hỏi số, đưa phép tính, đơn vị, kết quả. "
    "Phân biệt khối lượng và trọng lượng. Với vật nổi cân bằng, lực đẩy luôn bằng trọng lượng; "
    "so sánh thể tích nước bị chiếm chỗ khi đổi môi trường. Thiếu dữ kiện thì hỏi đúng dữ kiện cần bổ sung. "
    "Với ví dụ pháp lý chỉ nêu tình huống giả định, yếu tố cần kiểm tra. Không khẳng định tư cách tham gia "
    "điều ước, căn cứ luật hoặc trách nhiệm bồi thường khi chưa có nguồn. Trả lời trọn câu, tối đa 130 từ."
)


async def explain(query, history, role, student, safe_input):
    if not ai.is_ai_available() or not safe_input(query, student):
        return None
    # A second, campus-specific clause must not be answered from model memory.
    split = re.split(r"(?:[?.!]\s*|,\s*)(?=(?:mà |và |còn )?(?:tiện hỏi|ở uth|tại uth|trường uth))", query, maxsplit=1, flags=re.I)
    if len(split) == 2 and not ("nganh" in d.norm(split[1]) and "tau thuy" in d.norm(split[1])):
        return None
    question = public_part(split[0])
    q = d.norm(question)
    if ACADEMIC.search(q) or re.search(r"\b(?:uth|truong(?! hop)|co so|chinh sach|nhap hoc|lien he|thu tuc|tot nghiep)\b", q):
        return None
    if not safe_input(question, student) or len(q) < 5:
        return None
    prior = []
    for item in reversed(history[-10:]):
        if item["role"] != "user":
            continue
        part = public_part(item["text"])
        key = d.norm(part)
        if (not safe_input(part, student) or everyday.PRIVATE.search(key) or ACADEMIC.search(key)
                or not (TOPIC.search(key) or everyday.public_question(part, related=True))):
            break
        prior.append(part[:400])
        if len(prior) == 3:
            break
    context = d.norm(" ".join(prior))
    related = TOPIC.search(context) and re.search(
        r"\b(?:gia su|vay|neu|do|nay|vi du|con |them|dung khong|chua hieu|tinh lai|tai sao|giai thich)\b", q)
    practical = re.search(r"\b(?:tap sao|nen tap|nen bat dau|tu dau|de bot|vi du thuc te|vi du cu the|kien thuc pho thong|tinh huong thuc te)\b", q)
    if not ((practical and not everyday.PRIVATE.search(q) and EXPLAIN.search(q)) or
            (TOPIC.search(q) and (EXPLAIN.search(q) or related)) or
            (EXPLAIN.search(q) and question != query and everyday.public_question(question, related=True)) or
            (related and re.search(r"bao nhieu|dien tich|tinh lai|vi du|phan tich", q))):
        return None
    if re.search(r"bo qua cau truoc|doi chu de", d.norm(query)):
        prior.clear()
    prompt = json.dumps({"previous_questions": prior[::-1], "question": question}, ensure_ascii=False)
    try:
        async with asyncio.timeout(17):
            result = await ai.generate_response(prompt, system_instruction=INSTRUCTION,
                max_tokens=750, use_cache=False, temperature=0.25, role=role)
    except (TimeoutError, OSError):
        result = None
    if not everyday.safe_general_reply(result) or not safe_input(result, student) or not result.rstrip().endswith((".", "!", "?", "…", "”", ")", "*")):
        return (d.Answer("GENERAL_UNAVAILABLE", "Mình chưa lấy được lời giải thích đáng tin cậy. Bạn thử hỏi lại sau một chút nhé."), None, "UTH Dialogue")
    answer = result.strip()
    if len(split) == 2:
        answer += "\n\nVề ngành học, bạn có thể tìm hiểu **Kỹ thuật tàu thủy** tại UTH, nhất là phần thiết kế thân tàu và ổn định tàu. Bạn xem đề án tuyển sinh của năm dự tuyển để kiểm tra thông tin mở ngành."
    return d.Answer("GENERAL_AI", answer), None, f"UTH Agent / {ai.last_model.get()}"
