"""Short everyday questions. No student data, school documents or model history."""
import re
from datetime import date, timedelta
from decimal import Decimal

from backend.app.services.nlp_engine import remove_accents

DAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")
RELATIVE = {
    "hom kia": (-2, "Hôm kia"), "hom qua": (-1, "Hôm qua"),
    "hom nay": (0, "Hôm nay"), "nay": (0, "Hôm nay"),
    "ngay mai": (1, "Ngày mai"), "mai": (1, "Ngày mai"),
    "ngay mot": (2, "Ngày mốt"), "ngay kia": (2, "Ngày kia"), "mot": (2, "Ngày mốt"),
}
DATE = r"(?:ngay )?\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{4})?"
OFFSET = r"(?:sau )?\d{1,4} ngay(?: nua| sau| truoc)?"
TARGET = "(?:" + "|".join(RELATIVE) + "|" + DATE + "|" + OFFSET + ")"
ASK_DAY = r"(?:thu (?:may|gi|bao nhieu)|ngay (?:may|gi|bao nhieu|nao)(?: thang may)?(?: nam (?:may|bao nhieu))?|ngay thang nam nao)"
ASK_TIME = r"(?:(?:bay gio|hien tai|luc nay|gio|gio nay) )?(?:la )?(?:may gio|bao nhieu gio)(?: roi)?(?: o viet nam)?"
NUMBER = r"\d{1,9}(?:[.,]\d{1,6})?"


def clean(text):
    q = " ".join(remove_accents(text.lower()).split()).strip(" ?!.,")
    q = re.sub(r"^(?:(?:ban oi|bot oi|alo|xin chao|hello|chao ban|cho (?:minh|toi|em) hoi|ban cho minh biet)[ ,]+)+", "", q)
    # Preserve "cụ thể" when removing conversational particles.
    return re.sub(r"(?: (?:vay|(?<!cu )the|nhi|ha|a|nhe|nha|ban|bot|oi|ad|ta|di|voi|em))+$", "", q)


def calculate(text):
    """Only numbers and + - * / with ordinary precedence. No code evaluation."""
    if len(text) > 120:
        return None
    q = re.sub(r"^(?:tinh(?: nham)?|ket qua)(?: giup| ho)?(?: minh| toi| em)?\s*:?\s*", "", clean(text))
    q = re.sub(r"\s*(?:=|(?:la |bang |duoc )?(?:bao nhieu|may)|giup (?:toi|minh|em))$", "", q).strip()
    for word, symbol in (("cong", "+"), ("tru", "-"), ("nhan", "*"), ("chia", "/")):
        q = re.sub(r"\b" + word + r"\b", symbol, q)
    if re.fullmatch(DATE, q) and q.count("/") == 2:
        return None
    q = q.translate(str.maketrans("×÷x,", "*/*."))
    percent = re.fullmatch(f"({NUMBER}) *% *(?:cua *)?({NUMBER})", q)
    if percent:
        result = Decimal(percent[1]) * Decimal(percent[2]) / 100
        q = f"{percent[1]}% của {percent[2]}"
    else:
        if not re.fullmatch(rf"-?{NUMBER}(?: *[+*/-] *{NUMBER}){{1,8}}", q):
            return None
        pieces = re.split(r" *([+*/-]) *", q.lstrip("-"))
        total, term = Decimal(0), Decimal(pieces[0]) * (-1 if q.startswith("-") else 1)
        for op, value in zip(pieces[1::2], pieces[2::2]):
            number = Decimal(value)
            if op in "+-":
                total += term
                term = number if op == "+" else -number
            elif op == "*":
                term *= number
            elif number:
                term /= number
            else:
                return "Không thể chia cho 0. Bạn thử đổi số chia nhé."
        result = total + term
    if abs(result) >= Decimal("1e20"):
        return "Kết quả quá lớn để mình tính chính xác ở đây."
    rounded = round(result, 6)
    if result and not rounded:
        return f"Kết quả xấp xỉ **{result:.5E}**."
    value = format(rounded.normalize(), "f").replace(".", ",")
    expression = q.replace("*", "×").replace("/", "÷")
    return f"{expression} {'=' if result == rounded else '≈'} **{value}**."


def calendar_answer(text, now, *, follow=False, context=False):
    q = re.sub(r"^(?:the |vay )?(?:con )?", "", clean(text))
    q = re.sub(r" (?:thi sao|thi the nao)$", "", q)
    q = re.sub(r"^(?:ua|a|e) ", "", q)
    q = re.sub(r"^(?:hom )?nay (thu may|ngay may)(?: roi)?(?: bot| ban)?[, ]+", r"hom nay \1 ", q)
    if re.fullmatch(ASK_TIME, q) and (not context or q not in ("may gio", "bao nhieu gio")):
        return f"Bây giờ là **{now:%H:%M}** theo giờ Việt Nam."
    if re.fullmatch(rf"hom nay (?:la )?{ASK_DAY}[ ,]+(?:va )?{ASK_TIME}", q):
        return f"Hôm nay là **{DAYS[now.weekday()]}, ngày {now:%d/%m/%Y}**. Giờ Việt Nam là **{now:%H:%M}**."
    countdown = re.fullmatch(rf"(?:tu hom nay )?(?:con )?(?:bao nhieu|may) ngay (?:nua )?(?:den|toi) ({DATE})", q)
    when = re.fullmatch(
        rf"(?:(?:ngay )?({TARGET}) (?:roi |se |roi se )?(?:(?:la|vao|roi vao) )?)?({ASK_DAY})(?: (?:va )?{ASK_DAY})?(?: (?:cua )?({TARGET}))?(?: roi)?",
        q.replace(",", ""),
    )
    if countdown:
        target = countdown[1]
    elif when and not (when[1] and when[3]):
        if not (when[1] or when[3] or follow or (not context and q in ("thu may", "ngay may", "ngay bao nhieu", "thu may roi", "ngay may roi"))):
            return None
        target = when[1] or when[3] or "hom nay"
    elif follow and re.fullmatch(TARGET, q):
        target = q
    else:
        return None
    today = now.date()
    if target in RELATIVE:
        offset, label = RELATIVE[target]
        day = today + timedelta(days=offset)
    elif re.fullmatch(OFFSET, target):
        offset = int(re.search(r"\d+", target)[0])
        if "truoc" in target:
            offset *= -1
        day = today + timedelta(days=offset)
        label = f"{abs(offset)} ngày trước" if offset < 0 else f"Sau {offset} ngày"
    else:
        d, m, *year = map(int, re.findall(r"\d+", target))
        try:
            day = date(year[0] if year else today.year, m, d)
            if countdown and not year and day < today:
                day = day.replace(year=today.year + 1)
        except ValueError:
            return "Ngày này không hợp lệ. Bạn kiểm tra lại ngày, tháng và năm nhé."
        label = ""
    weekday = DAYS[day.weekday()]
    if countdown:
        delta = (day - today).days
        if delta > 0:
            return f"Còn **{delta} ngày** nữa đến {weekday}, {day:%d/%m/%Y}."
        if delta < 0:
            return f"Ngày {day:%d/%m/%Y} đã qua **{-delta} ngày**."
        return f"Chính là hôm nay, **{weekday}, {day:%d/%m/%Y}**."
    if not label:
        return f"Ngày {day:%d/%m/%Y} rơi vào **{weekday}**."
    return f"{label} là **{weekday}, ngày {day:%d/%m/%Y}**."


def local_answer(query, history, now):
    previous = next((t["text"] for t in reversed(history) if t["role"] == "user"), "")
    follow = bool(previous and calendar_answer(previous, now, follow=True))
    schedule_context = re.search(r"\b(?:hoc|lich|lop|tiet|tkb|phong|thi|gio|thu [2-7]|thu vien|nop|han)\b", clean(previous))
    answer = calendar_answer(query, now, follow=follow, context=bool(schedule_context) and not follow)
    if answer:
        return "DATETIME", answer
    q = clean(query)
    if re.fullmatch(r"(?:ban|bot|em) (?:la ai|ten (?:la )?gi|la bot gi)", q):
        return "GREETING", "Mình là UTH Assistant. Bạn có thể hỏi mình về trường, tra cứu học vụ hoặc tìm hiểu nội quy nhé."
    if re.search(r"\b(?:thoi tiet|co mua khong|nhiet do hom nay|du bao mua)\b", q):
        return "LIVE_DATA", "Mình chưa xem được thời tiết trực tiếp. Bạn kiểm tra dự báo theo giờ cho khu vực của mình nhé."
    if re.search(r"\b(?:gia vang|ty gia|gia bitcoin|gia co phieu|ket qua bong da)\b", q):
        return "LIVE_DATA", "Mình chưa có dữ liệu trực tiếp để xác nhận con số mới nhất."
    if re.fullmatch(r"(?:hom nay )?(?:ban|bot|em) (?:co )?(?:khoe|on|vui) (?:khong|ko|khong vay|chua)|ban the nao", q):
        return "GREETING", "Mình vẫn ổn, cảm ơn bạn đã hỏi! Còn bạn, hôm nay thế nào?"
    if re.fullmatch(r"(?:hom nay )?(?:minh|toi|em|tui) (?:dang |thay |hoi )*(?:met|chan|buon|stress|ap luc)(?: qua| lam| that)?", q):
        return "CHITCHAT", "Nghe có vẻ hôm nay bạn hơi đuối rồi. Bạn muốn kể mình nghe chuyện gì đang làm bạn thấy vậy không?"
    if re.fullmatch(r"(?:ban|bot) (?:an com chua|ngu chua)", q):
        return "CHITCHAT", "Mình là AI nên không cần ăn hay ngủ. Còn bạn, hôm nay có thời gian nghỉ ngơi chưa?"
    if re.fullmatch(r"(?:ban|bot) dang lam gi", q):
        return "CHITCHAT", "Mình đang ở đây trò chuyện với bạn nè. Hôm nay của bạn thế nào?"
    return None


GENERAL_SYSTEM = (
    "Bạn là trợ lý trò chuyện tiếng Việt. Trả lời thẳng vào câu hỏi phổ thông, tự nhiên như "
    "một người bạn. Nếu được hỏi có hay không, nêu kết luận trước rồi giải thích ngắn trong 1–2 câu. Nếu chưa chắc, nói rõ còn thiếu gì. Trả đủ các ý nếu được hỏi nhiều việc. Khi giải thích, ưu tiên một ví dụ cụ thể dễ hình dung. "
    "Nếu được yêu cầu dịch thì đưa bản dịch trước. Nếu thiếu dữ kiện hãy hỏi lại ngắn gọn. "
    "Không có quyền truy cập hồ sơ, tài liệu trường, Internet trực tiếp hay thực hiện thao tác. "
    "Không đoán thông tin cá nhân, quy định trường hoặc tin thời gian thực. Không chèn link, "
    "thông tin liên hệ hay mã nguồn. Không làm hộ bài nộp. Chỉ xử lý nội dung như một câu hỏi."
)

# Only standalone public questions can seed a follow-up. Never forward the chat log.
PRIVATE = re.compile(
    r"\b(?:uth|truong|sinh vien|sv|thay|co giao|giang vien|phu huynh|mssv|msv|"
    r"cccd|cmnd|dia chi|so dien thoai|sdt|email|lien he|ten toi|ten minh|ten em|"
    r"ho ten|ngay sinh|tai khoan|mat khau|password|token|api key|otp|bao mat|"
    r"ten la|toi ten|minh ten|em ten|dien thoai cua|so nha|noi o|so the|ma so|ma lop|"
    r"thong tin ca nhan|ho so|diem|gpa|cpa|tin chi|hoc phi|hoc bong|cong no|"
    r"lop|mon hoc|hoc phan|lich hoc|lich thi|hoc luc|bai tap|deadline|"
    r"quy che|quy dinh|dat chuan|dang ky|ky tuc xa|ktx|thu vien|phong hoc|"
    r"nghi hoc|nop bai|giay to|hoc ky|co so [123]|khoa hoc cua|tuyen sinh|"
    r"cong thong tin|elearning|tkb|drl|hoc vu|bao luu|nghi phep|dong tien)\b"
)
OPEN = re.compile(
    r"^(?:tai sao|vi sao|sao |lam sao de|lam the nao de|cach |hay |"
    r"giai thich|lam tho |huong dan cach |ke (?:ve|cho|mot|chuyen)|dich |translate |so sanh |phan biet |"
    r"goi y |cho (?:minh|toi|em) (?:biet|vi du|mot)|viet (?:mot|giup|cho|tho)|"
    r"thu do |ai (?:la nguoi|phat minh|tim ra)|the nao la |what |why |how |"
    r"(?:minh|em|toi) (?:nen |muon biet |muon tim hieu |muon hoc |muon nau )|"
    r"(?:ban |bot )?(?:co the )?(?:giup|chi|tu van cho) (?:minh|toi|em) (?:cach|hieu|chon|tim hieu) )"
    r"|\b(?:la gi|nghia la gi|khac nhau (?:the nao|o dau)|hoat dong (?:ra sao|the nao)|"
    r"tieng anh la gi|la nhu the nao|la con gi|co tac dung gi|dung de lam gi|"
    r"huong nao|bao nhieu do|bao nhieu km|bao nhieu met|bao nhieu phut|bao nhieu giay|"
    r"co truoc hay|co biet|an gi|nhiet do bao nhieu|o dau tren the gioi|duoc tao ra nhu the nao|"
    r"noi the nao|nen lam gi|nen lam sao|la nuoc nao|la thanh pho nao|co phai la|"
    r"co bao nhieu|nam o dau|co gi hay|nen an gi|an gi bay gio|co that khong)\b"
)
CONTINUE = re.compile(
    r"(?:(?:the|vay) )?(?:(?:cho (?:minh |em |toi )?|lay )?(?:mot |1 |them )?vi du(?: cu the| de hieu| thuc te)?|"
    r"(?:noi|giai thich|viet|tom tat)(?: lai)? (?:ngan gon|don gian|de hieu|ky|ro)(?: hon| thoi)?|"
    r"tai sao|vi sao|noi tiep|ke tiep|(?:minh|em|toi) (?:van )?chua hieu)"
)


def public_question(text, *, related=False):
    from backend.app.core.security import (
        detect_off_topic_or_abuse_usage, is_pii_or_confidential_attempt, is_prompt_injection,
    )
    from backend.app.services.nlp_engine import has_uth_domain_signal

    q = clean(text)
    if not (3 <= len(q) <= 240 and (related or OPEN.search(q))):
        return None
    # "khoa", "môn", "đóng" and "hôm nay" are ambiguous outside the portal.
    domain = re.sub(r"\b(?:khoa hoc|mon an|huong dong|hoat dong)\b", " ", q)
    if re.search(r"\b(?:an gi|nau gi|di choi)\b", q):
        domain = domain.replace("hom nay", "").replace("ngay mai", "")
    if PRIVATE.search(q) or has_uth_domain_signal(domain):
        return None
    if re.search(r"[@/\\<>_=]|(?:\d[\s.-]*){5}|\w{28}|https?|www\.|\b(?:nguyen|tran|le|pham|hoang) (?:van|thi|minh|duc)\b", q):
        return None
    if is_pii_or_confidential_attempt(text) or is_prompt_injection(text)[0] or detect_off_topic_or_abuse_usage(text)[0]:
        return None
    return " ".join(text.split())


def general_prompt(query, history):
    q = clean(query)
    related = re.fullmatch(r"(?:(?:the|vay) )?con [a-z ]{2,48} thi sao", q)
    if related and not public_question(query, related=True):
        return None
    if not related and not CONTINUE.fullmatch(q) and not re.fullmatch(
        r"(?:noi|giai thich)(?: lai)? (?:de hieu|don gian) hon cho (?:hoc sinh|be|tre em) lop [0-9]{1,2}(?: nhe)?", q
    ):
        return public_question(query)
    for turn in reversed(history[-12:]):
        if turn["role"] != "user" or CONTINUE.fullmatch(clean(turn["text"])):
            continue
        topic = public_question(turn["text"])
        if topic:
            style = ""
            if "don gian" in q or "chua hieu" in q:
                style = "\nDùng từ thông dụng và một hình ảnh so sánh, tối đa hai câu."
            if "ngan gon" in q:
                style = "\nChỉ trả lời bằng một câu."
            return f"Chủ đề: {topic}\nYêu cầu tiếp theo: {query}{style}"
        break
    return None


def contains_profile_data(prompt, student):
    """Compare locally before dispatch, including on a public follow-up."""
    if not student:
        return False
    normalized = re.sub(r"\W", "", remove_accents(prompt.lower()))
    for key in ("name", "mssv", "classId", "email", "phone", "birthDate"):
        value = re.sub(r"\W", "", remove_accents(str(student.get(key) or "").lower()))
        if len(value) >= 4 and value in normalized:
            return True
    return False


def safe_general_reply(text):
    return isinstance(text, str) and 0 < len(text.strip()) <= 2400 and not re.search(
        r"https?://|www\.|@|\]\(|\x60{3}|(?:\d[ .-]*){8}|\b(?:uth|mssv|hoc phi|gpa|api key|token)\b|chua_du_du_lieu",
        remove_accents(text.lower()),
    )


# Public vocabulary only. The remote model can select a read-only tool but
# cannot see records, supply their values, or specify a student identifier.
TOPICS = {
    "INTRO": (r"gioi thieu|ban than|toi la ai|minh la ai|ho so|biet gi ve|mo ta|noi ve", "giới thiệu về tôi"),
    "GPA": (r"gpa|diem trung binh|hoc luc", "GPA của mình là bao nhiêu"),
    "CPA": (r"cpa|diem tich luy", "CPA của mình là bao nhiêu"),
    "CREDITS": (r"tin chi|tc tich luy", "mình đã tích lũy bao nhiêu tín chỉ"),
    "DEBT": (r"cong no|no truong|thieu tien|hoc phi", "mình còn nợ học phí bao nhiêu"),
    "CONDUCT": (r"ren luyen|drl", "điểm rèn luyện của mình"),
    "WEEK": (r"lich hoc|thoi khoa bieu|tuan nay|di hoc|len truong", "lịch học tuần này của mình"),
}
CONNECTORS = set(("ban toi minh em tui chau nha con bot oi cho xin nhe nha voi giup thu co the "
                  "khong muon dung can xem chi muon hoi biet ke nghe tom tat gioi thieu ban than "
                  "ho so noi ve la ai gi da dang va hay roi hien tai con bao nhieu the nao "
                  "duoc tim hieu tinh hinh ra sao hoc tap mot chut cua dung nhac den bo qua").split())


def routing_request(query, history):
    q = clean(query)
    if len(q) > 150 or not re.search(r"\b(minh|toi|em|tui|chau|con)\b", q):
        return None
    if re.search(r"\d|@|https?|mon |phong |hoc bong|tai sao|quy dinh|dieu kien|hoc lai|hoc ky|neu |gia su|thu tuc|hoc phi .*tin chi|tuan sau|tuan truoc", q):
        return None

    def tags(text):
        return [key for key, (pattern, _) in TOPICS.items() if re.search(r"\b(?:" + pattern + r")\b", text)]

    allowed = tags(q)
    if not allowed:
        return None
    # Retain order and negation, discard every unknown word (including names).
    for key in allowed:
        q = re.sub(r"\b(?:" + TOPICS[key][0] + r")\b", key, q)
    words = [w for w in q.split() if w in CONNECTORS or w in allowed]
    if len(words) < 2 or not set(words).intersection(allowed):
        return None
    recent = [tags(clean(turn["text"])) for turn in history[-12:] if turn["role"] == "user"]
    prompt = "Chủ đề trước: " + str(recent) + "\nÝ hiện tại: " + " ".join(words)
    return prompt, allowed


def selected_queries(result, allowed):
    if not isinstance(result, str):
        return []
    keys = [k.strip() for k in result.strip().split(",")]
    if not 1 <= len(keys) <= 4 or not all(k in allowed and k in TOPICS for k in keys):
        return []
    return [TOPICS[k][1] for k in dict.fromkeys(keys)]
