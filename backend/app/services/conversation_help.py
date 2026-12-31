"""Conversation routes for decisions and explanatory questions, before FAQ matching."""
import asyncio
import json
import math
import re

from backend.app.services import dialogue as d, everyday, gemini_ai as ai


def study_strategy(query, student):
    """Project only new graded credits. Earned credits may differ from GPA weights."""
    if not student:
        return None
    q = d.norm(query)
    if "cpa" not in q or not re.search(r"\b(?:ky toi|ky sau|mon moi|tin chi moi|tc moi)\b", q):
        return None
    if not re.search(r"cai thien|chien luoc|keo cpa|dat gpa|gpa (?:ky|du kien)", q):
        return None
    old, credits = student.get("cpa4"), student.get("accumulatedCredits")
    if not isinstance(old, (float, int)) or not isinstance(credits, (float, int)) or not (0 <= old <= 4 and credits > 0):
        return None
    numbers = d.remove_accents(query.lower()).replace(",", ".")
    new = re.search(r"\b(\d{1,2})\s*(?:tin chi|tc)\s*moi\b|\b(?:ky toi|ky sau) (?:minh |em |chau )?(?:hoc |dang ky )?(\d{1,2})\s*(?:tin chi|tc)\b", numbers)
    gpa = re.search(r"\bgpa(?: (?:ky|la|du kien|dat|toi|sau|khoang|duoc|bang))*\s*[:=]?\s*(\d+(?:\.\d+)?)\b", numbers)
    goal = re.search(r"\b(?:moc|muc|len|dat|muc tieu|vuot|keo len)(?: cpa)?\s*(\d\.\d+)\b", numbers)
    target = float(goal[1]) if goal else (3.6 if "xuat sac" in q else 3.2 if "gioi" in q and "nguong" in q else None)
    if not target and not (new and gpa):
        return None
    lines = [f"Tạm tính theo CPA **{old:.2f}/4** và giả định cả **{credits:g} tín chỉ** tích lũy đều tính vào CPA."]
    if "xep loai" in q:
        rank = next(label for threshold, label in [(3.6,"Xuất sắc"), (3.2,"Giỏi"), (2.5,"Khá"), (2,"Trung bình"), (0,"Yếu")] if old >= threshold)
        lines.append(f"CPA hiện tại thuộc mức {rank}.")
    if "thieu" in q and "tot nghiep" in q:
        from .academic import snapshot
        data = snapshot(student)
        if data:
            gap = max(0, data["summary"]["totalRequiredCredits"] - credits)
            lines.append(f"Còn thiếu {gap:g} tín chỉ so với tổng yêu cầu.")
    if new and gpa:
        n, grade = int(new[1] or new[2]), float(gpa[1])
        if not (n > 0 and 0 <= grade <= 4):
            return d.Answer("GPA", "Bạn kiểm tra lại số tín chỉ mới và GPA dự kiến trên thang 4 nhé.")
        value = (old * credits + n * grade) / (credits + n)
        lines.insert(0, f"CPA dự kiến **{value:.2f}/4** = ({old:.2f} × {credits:g} + {grade:g} × {n}) / {credits+n} (làm tròn).")
        if target and 0 < target <= 4:
            if value >= target:
                lines.append(f"Như vậy đủ mốc {target:.2f} mà chưa cần học cải thiện theo giả định này.")
            else:
                lines.append(f"Vẫn dưới mốc {target:.2f} trước khi làm tròn.")
        alternatives = re.findall(r"\bgpa(?: ky)?(?: la| dat| xuong)? (\d(?:\.\d+)?)", numbers)
        for alt in dict.fromkeys(map(float, alternatives)):
            if alt == grade or not 0 <= alt <= 4:
                continue
            other = (old * credits + alt * n) / (credits + n)
            comparison = ("đạt" if other >= target else "dưới") + f" mốc {target:.2f}" if target else ""
            lines.append(f"Với cùng {n} tín chỉ và GPA {alt:.2f}, CPA dự kiến **{other:.2f}/4**" + (f", {comparison}." if comparison else "."))
    elif target and old < target < 4:
        n = math.ceil((target - old) * credits / (4 - target) - 1e-9)
        value = (old * credits + 4 * n) / (credits+n)
        lines.insert(0, f"Mình ưu tiên các môn mới trước. Nếu các tín chỉ mới đều đạt A (4/4), cần ít nhất **{n} tín chỉ** để chạm mốc {target:.2f} (ước tính {value:.3f}).")
        lines.append("Hãy cân nhắc học cải thiện nếu khó duy trì mức này, sau khi kiểm tra điều kiện đăng ký và cách thay điểm cũ.")
        if "bai tap" in q and not re.search("bo qua|khong .*bai tap", q):
            pending = sum(x.get("status") == "pending" for x in student.get("assignments") or [])
            if pending:
                lines.append(f"Trước mắt có {pending} bài chưa nộp. Kiểm tra hạn và hỏi giảng viên ngay nếu đã quá hạn.")
    else:
        return None
    if "cai thien" in q and not new:
        matches = d._match_subject(q, student.get("coursesDetail") or [], "name", "code")
        if len(matches) == 1:
            course = matches[0]
            weight, grade = course.get("credits"), course.get("score4")
            if isinstance(weight, (int, float)) and isinstance(grade, (int, float)) and 0 < weight <= credits and 0 <= grade < 4:
                replacement = old + weight * (4 - grade) / credits
                lines.append(f"Nếu **{course['name']}** ({weight:g} tín chỉ) được thay điểm {grade:g} bằng 4.0, CPA ước tính {replacement:.2f}. Đây là giả định thay điểm, chưa xác nhận quy chế.")
    if "hoc bong" in q:
        lines.append("Đạt mốc CPA chưa bảo đảm có học bổng. Cần đối chiếu tiêu chí xét của kỳ đó.")
    return d.Answer("GPA", "\n\n".join(lines))


def weekend_summary(query, student, role):
    """Resolve a weekend request independently of numbered clauses or a quoted end time."""
    from backend.app.services.week_plan import LABEL, week_rows, weekdays
    q = d.norm(query)
    if not student or role not in ("parent", "student") or re.search("lich thi|quy che|dieu kien|so sanh|trung lich", q):
        return None
    days = weekdays(q)
    money = re.search("hoc phi|cong no|phi lat vat|phi khac", q)
    if not {"T7", "CN"} <= set(days) or not (money or "hoc bong" in q or "co so" in q):
        return None
    if set(days) - {"T7", "CN"} and not re.search(r"y thu|thu nhat|khong phai hoi", q):
        return None
    rows, notice = week_rows(student.get("schedule") or [], d.now_vn().date(), "thu 7 chu nhat " + re.sub(r"\bthu (?:hai|ba|[2-6])\b", "", q))
    parts = []
    if "hoc bong" in q:
        parts.append(d._scholarship(student).text)
    lines = [notice.strip()] if notice else []
    if rows:
        for day in ("T7", "CN"):
            lessons = [" · ".join(str(r[k]) for k in ("time","course","campus","room") if r.get(k))
                       for r in rows if r.get("day") == day]
            lines.append(f"- **{LABEL[day]}**: " + ("; ".join(lessons) or "không thấy lớp trong lịch này."))
    else:
        lines.append("Chưa đủ lịch để xác nhận hai ngày cuối tuần.")
    parts.append("\n".join(lines))
    if money:
        debt = student.get("debtAmount")
        if "hoc phi" in q or "cong no" in q:
            parts.append(f"Công nợ học phí: **{debt:,.0f} VNĐ**." if debt is not None else "Chưa có số liệu công nợ học phí.")
        if re.search("phi lat vat|phi khac|khoan khac|bhyt", q):
            parts.append(d._other_fees(student, role == "parent").text)
    return d.Answer("SCHEDULE", "\n\n".join(parts))


def funding_options(query, q, student):
    """Use a stated budget only, never assume every amount mentioned is cash."""
    debt = student.get("debtAmount")
    query = d.normalize_budget(query)
    amounts = list(re.finditer(r"\b(\d{1,3}(?:[.,]\d{1,3})?)\s*(triệu|trieu|tr)\b", query.lower()))
    if not debt or not amounts:
        return ""
    budgets = [m for m in amounts if re.search(
        r"(?:co|voi|duoc|gom|thanh|gui len|xoay|du|con lai|ngan sach)(?: khoang| du| tam| dung| moi)*$",
        d.norm(query[:m.start()]).strip())]
    if not budgets:
        return ""
    available = round(float(budgets[-1][1].replace(",", ".")) * 1000000)
    delta = available - debt
    balance = f"thiếu **{-delta:,.0f} VNĐ**" if delta < 0 else f"dư **{delta:,.0f} VNĐ**" if delta else "vừa đủ"
    reply = f"Với {available:,.0f} VNĐ, nếu chỉ tính học phí {debt:,.0f} VNĐ thì bạn {balance}."
    fees = student.get("otherFees") or []
    if fees and re.search("phi khac|bhyt|bao hiem", q) and all(f.get("debtAmount") is not None for f in fees):
        extra = sum(f["debtAmount"] for f in fees)
        if "phi khac" in q and extra <= delta:
            reply = f"Tính cả phí khác, tổng cần đóng là **{debt + extra:,.0f} VNĐ**, còn dư **{delta-extra:,.0f} VNĐ**."
        if "phi khac" in q and extra > delta:
            reply += f" Tính cả phí khác, tổng cần đóng là **{debt + extra:,.0f} VNĐ**, còn thiếu **{extra - delta:,.0f} VNĐ**."
        health = sum(f["debtAmount"] for f in fees if (f.get("code") or "").upper().startswith("BHYT"))
        if health and re.search("bhyt|bao hiem y te", q) and available >= health:
            if 0 <= delta < health and re.search("du dong|co du|du tra",q) and not re.search("uu tien|truoc hay|phuong an|so sanh|nen dong|neu dong|chi tiet",q):
                result = f"Chưa đủ để đóng cả học phí và BHYT. Sau khi trả {debt:,.0f} VNĐ học phí, phần còn lại là **{delta:,.0f} VNĐ**. BHYT cần {health:,.0f} VNĐ nên còn thiếu **{health-delta:,.0f} VNĐ**."
                if "phi khac" in q and extra > health:
                    result += f" Nếu tính tất cả các khoản, tổng cần đóng là {debt+extra:,.0f} VNĐ, còn thiếu {extra-delta:,.0f} VNĐ."
                return result + "\n\n"
            if 0 <= delta < health:
                reply += f" Sau khi đóng học phí, bạn còn thiếu **{health - delta:,.0f} VNĐ** để đóng BHYT ({health:,.0f} VNĐ)."
            reply += f" Nếu đóng BHYT {health:,.0f} VNĐ trước thì còn {available - health:,.0f} VNĐ"
            reply += f", thiếu {health - delta:,.0f} VNĐ cho học phí." if delta < health else ", vẫn đủ học phí."
            if 0 <= delta < health:
                reply += " Nếu học phí đến hạn trước và chưa được duyệt gia hạn, mình nghiêng về đóng đủ học phí trước. Hãy đối chiếu hạn BHYT trước khi quyết định."
    return reply + "\n\n"


def deadline_help(query, q, student, role, previous, kb):
    """Separate a request for an extension from a query about overdue work."""
    if not re.search("gia han|dong mot phan|tra tung phan|chia dot|xin khat", q):
        return None
    if not (re.search(r"hoc phi|cong no|dong tien|no tien", q) or (
        "gia han" in q and re.search("hoc phi|cong no", previous) and "gia han bai" not in q
    )):
        return None
    if re.search("bao tri|loi he thong|khong can|khong hoi|gia han (?:sach|bai|the)", q):
        return None
    doc = next((row for row in kb if "xin gia han thoi gian nop hoc phi" in d.norm(row.get("answer") or "")), None)
    sources = (doc["question"],) if doc else ()
    reply = ("Khi gặp khó khăn tài chính đột xuất, bạn có thể gửi **đơn xin gia hạn nộp học phí** đến "
             "**Phòng Công tác sinh viên** hoặc **Phòng Đào tạo** để được xem xét. "
             "Nên gửi trước hạn, nêu lý do, số tiền có thể đóng và ngày dự kiến thanh toán phần còn lại. "
             "Hãy xin xác nhận về thời hạn mới và quyền truy cập cổng. Nộp đơn chưa có nghĩa là đã được duyệt.")
    if re.search("khoa cong|khoa portal|huy lop|hau qua|xu ly",q):
        late = d._focused_facts("hoc phi qua han hau qua",student,kb,role=="parent")
        if late:
            reply=late.text+"\n"+reply
            sources=tuple(dict.fromkeys(sources+late.sources))
    if student and role == "student":
        if not re.search(r"chua (?:xoay|gom|kiem) du", q):
            reply = funding_options(query, q, student) + reply
        if re.search("bai tap|bai nao|chua nop bai|deadline", q):
            tasks = d.coursework("bai tap chua nop co han som nhat", "", "", student, False)
            if tasks:
                reply += "\n\n**Bài tập**\n" + tasks.text
                if "quá hạn" in tasks.text.lower():
                    reply += " Hỏi giảng viên ngay xem còn được nộp muộn không."
    if re.search("thanh toan (?:truc tuyen|online)|dong (?:hoc phi )?online", q):
        reply += "\nKhi có thể thanh toán, mở **Cổng thanh toán trực tuyến** tại https://payment.ut.edu.vn và đối chiếu số tiền trước khi xác nhận."
    return d.Answer("TUITION_EXTENSION", reply, sources)


def priorities(q, student, role):
    if not student or role != "student" or not re.search(
        r"uu tien|nen xu ly (?:the nao|sao)|(?:ket|xoay|thieu) tien|nen .{0,70}truoc|cai nao truoc|lam gi truoc|xu ly truoc", q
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
    if "phi khac" in q and fees:
        extra = sum(f["debtAmount"] for f in fees)
        facts += f"Ngoài ra còn **{len(fees)} khoản phí khác** tổng cộng **{extra:,.0f} VNĐ**. "
    if re.search("mot phan|khong du|ket tien|xoay|chua du", q):
        facts += ("Nếu chỉ đóng được một phần, hãy hỏi Phòng Kế hoạch Tài vụ ngay khoản nào ảnh hưởng tới đăng ký "
                  "và có thể chia đợt không. Đừng mặc định đóng một phần là đủ để đăng ký.\n\n")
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


LANGUAGE_EDIT = re.compile(
    r"\b(?:ngu phap|sua (?:doan |buc )?(?:email|thu tieng anh)|tieng anh cong so|tin nhan linkedin|sua cau|sua loi chinh ta|luyen tieng anh|sua cach dien dat|"
    r"viet lai .{0,45}(?:lich su|than mat|tu nhien)|dich sang tieng anh)\b"
)


def writing_prompt(text):
    """An email draft is not an address. Keep addresses and account lookups blocked."""
    if not LANGUAGE_EDIT.search(d.norm(text)) or "@" in text:
        return text
    return re.sub(r"\bemail\b(?=\s+(?:xin|gửi|này|sau|bằng|tiếng)\b|\s*:)", "thư", text, flags=re.I)


SCIENCE = re.compile(r"\b(?:phan mem|khai thac cang|dinh luat|luc nang|may bay|san bay|duong bang|bernoulli|newton|xac suat|canh cua|monty hall|dien toan dam may|full table scan|b tree|co so du lieu sql|thuat toan|van don|bill of lading|lai suat thuc|lam phat)\b")

def reasoning_task(q):
    """Classify self-contained exercises by the constraints supplied, not portal data."""
    if re.search(r"\b(?:tra cuu|tkb|thoi khoa bieu|mo cua(?! (?:so |\d))|dong cua|muon sach|tra sach|gia han)\b", q):
        return False
    if SCIENCE.search(q) and (concept(q) or re.search(r"nhu the nao|dung de lam gi|bao nhieu|hay |doi |the nao|chuc nang|cao hon|dai hon|ngan hon|co phai|neu ",q)):
        return True
    if LANGUAGE_EDIT.search(q):
        return True
    duration = re.findall(r"\b\d+\s*(?:phut|gio|tieng|giay)\b", q)
    if len(duration) >= 2 and re.search(r"\b(?:moi|chia|kip|phan bo|sap xep|tong cong|du bao nhieu)\b", q):
        return True
    if (len(re.findall(r"\b(?:ranh|ban moi|khong ban|ban thu)\b", q)) >= 2
            and re.search(r"\b(?:hop|gap nhau|chia nhom|lam nhom|ban giao)\b", q)):
        return True
    if re.search(r"\b(?:giai thich|tai sao|vi sao|hien tuong|co che)\b", q) and re.search(
        r"\b(?:khoa hoc|doi song|vat ly|hoa hoc|sinh hoc|nhiet|nhiet do|nang luong|anh sang|am thanh|trong luc|ap suat)\b", q
    ):
        return True
    return bool(re.search(r"\b(?:xac suat|bayes|bien co doc lap|ky vong toan hoc)\b", q))


TASK_CHANGE = re.compile(
    r"\b(?:neu|doi gia dinh|con neu|lam lai|thay vi|tinh lai|tinh giup|con du|thieu may|"
    r"co kip|co dung|con dung|gap ai|hop luc|hop ngay|ban giao|cung tuan|chot trong|doi thanh|tang len|giam xuong|bay gio|luc nay|vay thi|the con)\b"
)


def public_part(text):
    # Remove discarded clauses locally. The assistant transcript is never forwarded.
    text = writing_prompt(text)
    if LANGUAGE_EDIT.search(d.norm(text)):
        text = re.sub(r"^[^.!?]*không hỏi[^.!?]*[.!?]\s*", "", text, flags=re.I)
    parts = re.split(r"[!?:]\s*|(?:mình đang hỏi|mình muốn hỏi|ý mình là)\s*", text, flags=re.I)
    question = text
    if ":" in text:
        preface, subject = text.split(":", 1)
        if re.search("kien thuc|hoi .*chut|ngoai (?:chuyen|van de)|truoc het|dang hoi|hoi .*ngan gon|hoi lai|thuong mai quoc te", d.norm(preface)) and len(subject.strip()) >= 12:
            question = subject
    for part in parts:
        if TOPIC.search(d.norm(part)) and (EXPLAIN.search(d.norm(part)) or "cong uoc" in d.norm(part)):
            question = text[text.index(part):]
            break
    question = re.sub(r"^(?:bỏ qua|thôi bỏ qua)[^.?!]+[.?!]\s*", "", question, flags=re.I)
    question = re.sub(r"\b(?:mình|em|tôi) bị (?:rớt|trượt)\b", "", question, flags=re.I)
    if reasoning_task(d.norm(question)):
        question = re.sub(r"\b(?:ở|tại|trong) (?:thư viện|ký túc xá|ktx)\b", "", question, flags=re.I)
    # A place can describe a constraint on practice rather than a campus inquiry.
    if re.search(r"cach nao khac|noi nho|tap thu|cau mo dau|de bot run", d.norm(question)):
        question = re.sub(r"\b(?:ký túc xá|ktx|thư viện)\b", "chỗ mình", question, flags=re.I)
    return question.strip()


INSTRUCTION = everyday.GENERAL_SYSTEM + (
    " Trả lời ý chính hiện tại, bỏ qua ý đã bị phủ định. Không nhắc đến quy trình trả lời. "
    "Dùng previous_questions theo thứ tự cũ đến mới, chỉ thay dữ kiện được sửa. "
    "Nếu đổi giả định, kiểm tra điều kiện áp dụng công thức trước khi tính. "
    "Không tự giả định độc lập hay suy ra con số khi thiếu dữ kiện. "
    "Bảo toàn số lượng và đơn vị suốt câu trả lời. Không đổi số câu thành số phút. Thứ 4 nghĩa là thứ Tư, không cộng thêm 1 vào thứ. "
    "Nếu tìm lịch chung, đối chiếu tất cả ràng buộc. Chỉ dùng dữ kiện trong đề. "
    "Khi sửa hoặc rút gọn, giữ đúng chủ đề trong previous_questions, tuân thủ số câu và giới hạn từ. "
    "Nếu chỉ xin một câu thì chỉ xuất câu đó, không thêm lời dẫn, không đếm từ. "
    "Khi sửa câu ngoại ngữ, giữ tên người nhận, ý nghĩa và ngôn ngữ bản gốc, giải thích lỗi bằng tiếng Việt. "
    "Không đặt thêm tên hay họ. Nếu chưa biết là tên hay họ thì nêu điều kiện, có thể bỏ danh xưng. "
    "Nếu xin ví dụ, bắt buộc có tình huống cụ thể và giải thích. Nếu hỏi số, đưa phép tính, đơn vị, kết quả. "
    "Phân biệt khối lượng và trọng lượng. Với vật nổi cân bằng, lực đẩy luôn bằng trọng lượng; "
    "so sánh thể tích nước bị chiếm chỗ khi đổi môi trường. Thiếu dữ kiện thì hỏi đúng dữ kiện cần bổ sung. "
    "Không tự đổi tên hay ý nghĩa các khoản chi phí. Nếu có nhiều cách hiểu, nêu giả định trước khi tính. "
    "Phân biệt người chịu rủi ro với việc được bảo hiểm chi trả. "
    "Với ví dụ pháp lý chỉ nêu tình huống giả định, yếu tố cần kiểm tra. Không khẳng định tư cách tham gia "
    "điều ước, căn cứ luật hoặc trách nhiệm bồi thường khi chưa có nguồn. Trả lời trọn câu, tối đa 130 từ."
)


# ICC Academy, Incoterms 2020, reviewed for the public explanation route:
# https://academy.iccwbo.org/incoterms/article/incoterms-2020-c-or-d-rules/
# https://academy.iccwbo.org/incoterms/article/incoterms-2020-fas-or-fob/
# https://academy.iccwbo.org/incoterms/article/incoterms-2020-exw-or-ddp/
TRADE = re.compile(r"\b(?:incoterms?|fob|cif|exw|ddp)\b")
# https://academy.iccwbo.org/incoterms/article/incoterms-and-contract-of-sale/
CLAIM = re.compile(r"\b(?:boi thuong|doi nguoi ban|den bu)\b")
TRADE_FACTS = (
    "Tách chuyển rủi ro khỏi trách nhiệm do vi phạm hợp đồng. Incoterms không quyết định quyền bồi thường. "
    "Khi bảo hiểm từ chối, không kết luận tuyệt đối. Nêu giả định bên bán đã thực hiện đủ nghĩa vụ, "
    "kiểm tra thỏa thuận bảo hiểm bổ sung, đóng gói, lý do từ chối và luật áp dụng. "
    " Với câu hỏi thương mại, dùng Incoterms 2020 trừ khi người hỏi chỉ định phiên bản khác. "
    "Theo ICC, cả FOB và CIF đều chuyển rủi ro sang người mua khi hàng đã lên tàu tại cảng xếp. "
    "FOB bên mua lo cước chính. CIF bên bán trả cước và mua bảo hiểm đến cảng đích, "
    "điều đó không làm thay đổi mốc chuyển rủi ro. EXW bên mua lo thông quan xuất và nhập, "
    "DDP bên bán lo cả hai và chịu thuế nhập khẩu nếu có. Chỉ CIF và CIP buộc bên bán mua bảo hiểm. "
    "EXW, FOB, DDP không bắt buộc mua bảo hiểm. Không tự thêm nghĩa vụ vào ví dụ. "
    "Khi minh họa thủ tục xuất nhập khẩu, dùng hai nước khác nhau (ví dụ Việt Nam sang Đức), "
    "không gán thủ tục hải quan cho vận tải nội địa thông thường. Nếu được hỏi lại, đính chính rõ ràng."
)


def topic_text(text):
    # Keep the verb "thấy" distinct from the teacher title "thầy" before accent folding.
    text = re.sub(r"\b(?:thấy|thay vì|thay đổi|thay bằng)\b", " ", text, flags=re.I)
    # "điểm khác biệt" is not an academic grade, and "trường hợp" is not a campus.
    return re.sub(r"\b(?:diem (?:khac biet|cot loi|chung|giong nhau|manh|yeu)|truong hop|uu diem|nhuoc diem|thoi diem|dac diem|quan diem)\b", " ", d.norm(text))


def concept(text):
    return bool(re.search(r"\b(?:khac (?:nhau|gi|.* o)|so sanh|phan biet|khai niem|nguyen ly|vi du|tai sao|vi sao|giai thich|dieu kien .* va |rui ro|tinh huong|kien thuc pho thong)\b", text))


REFINE = re.compile(
    r"\b(?:cach nao khac|cach khac|cho minh thu|cau mo dau|noi ngan hon|lam mau|thu lai|"
    r"vi du khac|doi vi du|giai thich lai|cho minh mot vi du|nhung neu|du kien|con neu|"
    r"viet lai|viet dung|bo so lieu|so do|rut gon|mo bang|doi thanh|duoi \d+ tu)\b"
)


def group_fallback(question):
    """Intersect explicit weekday lists only; never infer availability from a portal."""
    if not re.search(r"\b(?:hop|gap nhau)\b", d.norm(question)):
        return None
    if re.search(r"\b(?:gio|sang|chieu|tuan sau|chieu toi|truoc thu|khong ranh)\b", d.norm(question)):
        return None
    owner = re.search(r"\b(?:mình|tôi|tớ)\s+(?:thì\s+)?bận (?:mỗi|chỉ) thứ ([2-7])\b", question, re.I)
    free = re.findall(r"\b([^\W\d_]+)\s+(?:chỉ\s+)?rảnh thứ ([2-7](?:\s+(?:và|hoặc)\s+(?:thứ )?[2-7])*)\s*(?=[,.;?!]|$)", question, re.I)
    if not owner or len(free) < 2 or len(free) != question.lower().count("rảnh"):
        return None
    slots = {name: set(map(int, re.findall("[2-7]", days))) for name, days in free}
    if len(slots) != len(free) or any(not name.istitle() for name in slots):
        return None
    for days in slots.values():
        days.discard(int(owner[1]))
    common = set.intersection(*slots.values())
    if common:
        return "Ngày trùng lịch rảnh là " + ", ".join(f"Thứ {day}" for day in sorted(common)) + ". Hãy chốt thêm giờ cụ thể với cả nhóm nhé."
    if not all(slots.values()):
        return None
    visits = sorted((min(days), name) for name, days in slots.items())
    deadline = re.search(r"\b(?:truoc|den) toi thu ([2-7])\b", d.norm(question))
    if deadline and visits[-1][0] >= int(deadline[1]):
        return None
    plan = ", rồi ".join(f"gặp {name} vào Thứ {day}" for day, name in visits)
    return f"Không có ngày cả nhóm cùng rảnh. Bạn có thể {plan}. Hỏi thêm giờ cụ thể và gửi bản chung cho cả nhóm duyệt qua tin nhắn."


def inconsistent_plan(question, answer):
    """Detect invented days and swapped minute/count units for a fixed workload."""
    if not answer:
        return False
    q, a = d.norm(question), d.norm(answer)
    if "ranh ca ngay" in a and "ranh ca ngay" not in q:
        return True
    if "ranh" in q and re.search("hop|gap nhau", q) and not re.search("tuan sau|hom sau|ngay sau", q):
        days = d.weekdays(q)
        for extra in re.findall(r"(?:va|hoac)\s+([2-7])\b", q):
            days.add("T" + extra)
        if days and d.weekdays(a) - days:
            return True
        for earlier, later in re.findall(r"thu ([2-7]) .{0,90}?(?:sau do|roi|tiep theo) .{0,50}?thu ([2-7])", a):
            if int(earlier) > int(later) and "tuan sau" not in a:
                return True
    for count, unit in re.findall(r"\b(\d+) (cau|trang)\b", q):
        if "moi " + unit in q and any(int(n) > int(count) for n in re.findall(r"\b(\d+) " + unit + r"\b", a)):
            return True
    return False


def usable_explanation(result, question, student, safe_input):
    if not everyday.safe_general_reply(result):
        return False
    checked = result
    if LANGUAGE_EDIT.search(d.norm(question)):
        # A salutation may lose its title but should never introduce a different person.
        greeting = r"\b(?:dear|hi|hello)\s+(?:(?:mr|ms|mrs|dr)\.?\s+)?([^\W\d_]+)"
        original = re.search(greeting, question, re.I)
        if original and any(name.casefold() != original[1].casefold()
                            for name in re.findall(greeting, result, re.I)):
            return False
        checked = re.sub(r"\bemail\b", "thư", result, flags=re.I)
    return (safe_input(checked, student, limit=2400)
            and result.rstrip().endswith((".", "!", "?", "…", "”", ")", "*", '"', "’", "'")))


async def explain(query, history, role, student, safe_input):
    if not ai.is_ai_available() or not safe_input(writing_prompt(query), student):
        return None
    # A second, campus-specific clause must not be answered from model memory.
    split = re.split(r"(?:[?.!]\s*|,\s*)(?=(?:mà |và |còn )?(?:tiện hỏi|ở uth|tại uth|trường uth))", query, maxsplit=1, flags=re.I)
    if len(split) == 2 and not ("nganh" in d.norm(split[1]) and "tau thuy" in d.norm(split[1])):
        return None
    question = public_part(split[0])
    q = topic_text(question)
    trade = TRADE.search(q)
    scope = re.sub(r"\bthu tuc (?=(?:hai quan|thong quan|xuat|nhap)\b)", "", q) if trade else q
    scope = re.sub(r"\b(?:co so du lieu|moi truong|tren thi truong)\b", "", scope)
    q = re.sub(r"\b(?:moi truong|tren thi truong)\b", "", q)
    if LANGUAGE_EDIT.search(q):
        q = re.sub(r"\bdiem nao\b","",q)
    if ACADEMIC.search(q) or re.search(r"\b(?:uth|truong(?! hop)|co so|chinh sach|nhap hoc|lien he|thu tuc|tot nghiep)\b", scope):
        return None
    if not safe_input(question, student) or len(q) < 5:
        return None
    prior = []
    prior_task = False
    for item in reversed(history[-10:]):
        if item["role"] != "user":
            continue
        part = public_part(item["text"])
        key = topic_text(part)
        task = reasoning_task(key)
        if (not safe_input(part, student) or everyday.PRIVATE.search(key) or ACADEMIC.search(key)
                or not (task or TASK_CHANGE.search(key) or TOPIC.search(key) or TRADE.search(key) or CLAIM.search(key) or REFINE.search(key) or concept(key) or everyday.public_question(part, related=True))):
            break
        prior_task = prior_task or task
        prior.append(part if task else part[:400])
        if len(prior) == 3:
            break
    context = d.norm(" ".join(prior))
    refine = REFINE.search(q)
    refining_public = prior and refine and not everyday.PRIVATE.search(q) and (
        TOPIC.search(context) or EXPLAIN.search(context) or concept(context)
    )
    new_concept = (question != query.strip() and concept(q) and not everyday.PRIVATE.search(q))
    continuing = (prior and concept(context) and not everyday.PRIVATE.search(q)
                  and re.search(r"\b(?:con neu|vi du|gia su|vay|the neu|luc nay|nhung|truong hop|tinh lai|thu hoi|tinh huong|rui ro|tai sao|the thi|neu|the con)\b", q))
    related = TOPIC.search(context) and re.search(
        r"\b(?:gia su|vay|neu|do|nay|vi du|con |them|dung khong|chua hieu|tinh lai|tai sao|giai thich)\b", q)
    practical = re.search(r"\b(?:tap sao|nen tap|nen bat dau|tu dau|de bot|vi du thuc te|vi du cu the|kien thuc pho thong|tinh huong thuc te)\b", q)
    claim_followup = TRADE.search(context) and CLAIM.search(q) and not everyday.PRIVATE.search(q)
    exercise = not everyday.PRIVATE.search(q) and (
        reasoning_task(q) or (prior_task and (TASK_CHANGE.search(q) or refine)
                              and not re.search(r"\b(?:tkb|thoi khoa bieu|tra cuu|thu vien|gio dong cua)\b", q))
    )
    if not (exercise or trade or claim_followup or new_concept or continuing or refining_public or (practical and not everyday.PRIVATE.search(q) and EXPLAIN.search(q)) or
            (TOPIC.search(q) and (EXPLAIN.search(q) or related)) or
            (EXPLAIN.search(q) and question != query and everyday.public_question(question, related=True)) or
            (related and re.search(r"bao nhieu|dien tich|tinh lai|vi du|phan tich", q))):
        return None
    if re.search(r"bo qua cau truoc|doi chu de", d.norm(query)):
        prior.clear()
    instruction = INSTRUCTION + " Kiểm tra lại phép tính, mẫu số và các bước trung gian. Khi sửa tiếng Anh, soát kỹ số ít, số nhiều và danh từ không đếm được. Giữ vai trò trợ lý UTH."
    probability = "xac suat" in q or "xac suat" in context
    if probability:
        instruction += (
            " Đây là bài toán xác suất, chỉ phân tích mô hình toán học. Có thể dùng tỉ số odds hoặc "
            "giả lập một nhóm, làm tròn số thập phân để dễ đọc. Nếu bỏ giả định độc lập có điều kiện "
            "thì cần phân phối đồng thời hoặc xác suất có điều kiện bổ sung. Không suy đoán cận "
            "khi chưa có căn cứ. Không chẩn đoán hay nêu phương pháp xét nghiệm cụ thể."
        )
    if exercise:
        instruction += (
            "Chỉ biết ngày rảnh không có nghĩa là rảnh cả ngày. Không tự gán giờ rảnh. "
            "Nếu người hỏi chất vấn, trả lời thẳng nội dung, không trách họ nhầm. "
            " Trả lời gọn trong 2–4 câu. Chỉ đưa một phương án phù hợp, không thêm mẹo hay giả định "
            "ngoài đề. Nếu bàn giao, xếp lần lượt các cuộc gặp theo thời gian tăng dần trong cùng "
            "tuần, mỗi cuộc chỉ gồm người rảnh ngày đó. Nếu không có ngày chung, chia việc theo cặp "
            "hoặc gửi tài liệu trước qua tin nhắn. Nếu tính thời gian, chỉ nêu một lần số phút dư hoặc thiếu."
        )
    if trade or TRADE.search(context):
        instruction += TRADE_FACTS
    prompt = json.dumps({"previous_questions": prior[::-1], "question": question}, ensure_ascii=False)
    try:
        async with asyncio.timeout(17):
            # Retry from the vetted question only. Never forward a rejected answer.
            for attempt in range(2):
                if attempt:
                    instruction += (
                        " Trả lời lại ngắn gọn, trọn câu, chỉ dùng tên và dữ kiện đã có trong đề. "
                        "Không đưa ví dụ chứa liên kết, mã xác thực, tài khoản hoặc khối mã. Kiểm tra lại đơn vị nếu có."
                    )
                result = await ai.generate_response(prompt, system_instruction=instruction,
                    max_tokens=750, use_cache=False, temperature=0 if attempt else 0.25, role=role)
                if (usable_explanation(result, question, student, safe_input)
                        and not (exercise and inconsistent_plan(question, result))):
                    break
                result = None
    except (TimeoutError, OSError):
        result = None
    if (probability and re.search(r"\b(?:khong doc lap|phu thuoc|phan ung cheo)\b", q)
            and re.search(r"\b(?:duong tinh|xet nghiem|kit test)\b", q + " " + context)
            and (not result or re.search(r"\b(?:pcr|xet nghiem mau|sieu am|chup ct)\b", d.norm(result)))):
        return (d.Answer("GENERAL_AI",
            "Không thể dùng lại kết quả tính theo giả định độc lập. Nếu hai lần cùng chịu một nguồn sai số, "
            "lần thứ hai có thể cung cấp rất ít thông tin mới. Để tính lại cần biết xác suất lần hai "
            "dương tính khi lần đầu đã dương tính, riêng cho từng nhóm có và không có bệnh. "
            "Nếu đây là tình huống thực tế, hãy hỏi cơ sở y tế về cách xác nhận phù hợp thay vì tự suy ra từ số lần thử."),
            None, "UTH Dialogue")
    if not result and exercise:
        schedule = group_fallback(question)
        if schedule:
            return d.Answer("GENERAL_AI", schedule), None, "UTH Dialogue"
    if not result:
        return (d.Answer("GENERAL_UNAVAILABLE", "Mình chưa lấy được lời giải thích đáng tin cậy. Bạn thử hỏi lại sau một chút nhé."), None, "UTH Dialogue")
    answer = result.strip()
    # Don't let a categorical denial override an unresolved contractual question.
    if (re.search(r"\bcif\b", q if trade else context)
            and "bao hiem" in q and re.search(r"tu choi|khong (?:den|chi tra|boi thuong)", q)
            and CLAIM.search(q)
            and re.search(r"\bkhong (?:the|co quyen|duoc) (?:yeu cau |doi |bat )(?:ben |nguoi )?ban\b", d.norm(answer))):
        answer = (
            "Với CIF, người mua thường chịu rủi ro do sóng gió sau khi hàng đã lên tàu tại cảng xếp. "
            "Nếu người bán đã làm đúng mọi nghĩa vụ, việc bảo hiểm từ chối chi trả tự nó chưa đủ "
            "để buộc người bán bồi thường.\n\n"
            "Nếu người bán mua bảo hiểm thấp hơn mức đã cam kết hoặc đóng gói sai gây thiệt hại, "
            "người mua có thể có căn cứ yêu cầu bồi thường. Cần xem hợp đồng, đơn bảo hiểm, "
            "lý do từ chối và luật áp dụng để kết luận."
        )
        return d.Answer("GENERAL_AI", answer), None, "UTH Dialogue"
    if len(split) == 2:
        answer += "\n\nVề ngành học, bạn có thể tìm hiểu **Kỹ thuật tàu thủy** tại UTH, nhất là phần thiết kế thân tàu và ổn định tàu. Bạn xem đề án tuyển sinh của năm dự tuyển để kiểm tra thông tin mở ngành."
    return d.Answer("GENERAL_AI", answer), None, f"UTH Agent / {ai.last_model.get()}"
