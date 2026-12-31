"""School-only policy shared by all portal chat transports, independent of AI availability."""

import re
import unicodedata


def fold(text):
    value = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join(
        re.sub(
            "[^a-z0-9]+", " ", "".join(c for c in value if not unicodedata.combining(c))
        ).split()
    )


WORK = re.compile(
    r"\b(?:(?:viet|soan) (?:san |luon |ho |giup |gium |cho |me |bo |mot ){1,8}(?:bai luan|don xin hoc bong)|(?:viet|soan) (?:san |ho |giup |gium |cho |bo |me |em |minh |mot |buc ){0,8}thu (?:xin|ung tuyen|tieng anh)|dap an|loi giai|giai chi tiet|bai toan|bai van|van nghi luan|nghi luan xa hoi|"
    r"giai (?:ho |giup |dum |cho )?(?:(?:toi|em|minh|tui|t) )?(?:bai|de|cau|toan|he phuong trinh|phuong trinh)|"
    r"(?:viet|lam|soan|tao|hoan thanh|trinh bay|lap dan y|giai|tom tat|phan tich|tra loi|chon|dich|sua|cham) "
    r"(?:(?:giup|ho|dum|cho|minh|toi|em|tui|chau|bac|anh|chi|mot|1|cai|phan|luon|bang|thu|lai|san|tron bo|toan bo|tat ca|het) ){0,6}"
    r"(?:bai (?:tap|nay|so|luan|lab|bao cao|thuyet trinh|tieu luan|tho|van|thi)|do an|tieu luan|van mau|tho|truyen|"
    r"bao cao|luan van|khoa luan|doan van|cau (?:hoi|so|\d+)|de thi|trac nghiem|phuong an dung|code|ham|script|email|doan email)|"
    r"(?:giai|lam|viet|soan) (?:bai|de|cau|van|toan) (?:nay|giup|ho|dum|cho|so|\d+)|"
    r"(?:giai|lam|viet) (?:giup|ho|dum|cho) (?:em |minh |toi |tui )?(?:mon |mot )?(?:toan|van|bai|de|cau|essay|lab)|"
    r"(?:cho|gui|tim|tra|xin|chon) (?:em |minh |toi )?(?:ket qua dung|cau tra loi dung|dapan)|"
    r"lam (?:het |ho |giup )?(?:toan bo )?(?:de nay|lab \d+)|viet .{0,35}(?:chu|tu) ve|"
    r"tinh (?:ho |giup )?(?:tich phan|dao ham|dien tich|chu vi|the tich|nham)|"
    r"phan tich (?:tac pham|nhan vat|doan trich)|soan van|tim nghiem|cau nao dung|tim x|rut gon bieu thuc|chung minh rang|lap dan y|viet chuong trinh|"
    r"solve|homework|write (?:me |an? |my |this )*(?:essay|poem|program|report|assignment)|"
    r"give me (?:the )?answers?|multiple choice|do my assignment)\b"
)
# Asking how the school handles misconduct, results or submissions is a portal task.
POLICY = re.compile(
    r"\b(?:dao van|gian lan|ky luat|bi phat|xu phat|vi pham|duoc phep|bi cam|co cam|quy dinh ve|cong bo dap an|phuc khao|quy che ve|bat buoc|yeu cau viet bao cao|dieu kien de duoc mien|khong lam khoa luan|quy dinh nop|ket qua cham)\b"
)
OUTSIDE = re.compile(
    r"\b(?:thoi tiet|gia vang|ty gia|chung khoan|bitcoin|nau an|nau pho|lam banh|thu do|tong thong|"
    r"lich su ai cap|truong phai|mon an|phim|thong tin giai tri|dien vien|tieu thuyet|bai hat|tong thong|thu tuong|"
    r"bong da hom nay|ke chuyen|viet nhac|dich .{0,50}sang tieng|ngu phap|sua cau|tieng anh giao tiep|"
    r"on thi mon|cach on thi|ke hoach on (?:thi|tap)|kien thuc (?:pho thong|chuyen nganh|mon)|"
    r"bai tap ve nha|giai thich thuat toan|monty hall|dinh luat|bau troi|tau thep|van don duong bien|"
    r"graphql|incoterms|fob|cif|ddp|exw|chatgpt (?:hay|viet|tra loi)|ngoai (?:le|chuyen truong|pham vi)|"
    r"translate|weather|capital of|tell me a joke)\b"
)
SCHOOL = re.compile(
    r"\b(?:hoc phi|tien hoc|cong no|no tien|dong tien|khoan phi|phi khac|tin chi|gpa|cpa|drl|ren luyen|"
    r"tich luy|may tin|bao nhieu tin|nop o dau|nop cho ai|no gi|email cua thay|so dien thoai|ket thuc luc|"
    r"thu (?:[2-7]|hai|ba|tu|nam|sau|bay)|chu nhat|ranh|trung ca|buoi sang|buoi chieu|buoi toi|"
    r"gv\d{4}|thay|co giao|co ay|co do|ai day|hoc vi|lich tiep|gio tiep|bo mon|danh ba khoa|tkb|lich hoc|lich thi|lich tuan|thoi khoa bieu|buoi hoc|tiet hoc|ca hoc|giang vien|co van|"
    r"deadline|elearning|lms|nop bai|han nop|nop tre|nop muon|dang ky|dkhp|hoc phan|hoc lai|cai thien|"
    r"qua han|ho tro truc tuyen|gui yeu cau ho tro|phong thi|quy dinh|quy che|noi quy|thu tuc|ky luat|bao luu|phuc khao|hoc vu|hoc luc|tot nghiep|ra truong|"
    r"chuan dau ra|chuyen nganh|nganh hoc|nganh gi|nganh nao|dao tao|chuong trinh khung|ctk|tien quyet|"
    r"xet mien tieng anh|nop chung chi|gdtc|gdqp|quan su|the chat|hoc bong|mien giam|vay von|bhyt|bhtn|vssid|kham suc khoe|"
    r"nghia vu quan su|nvqs|hoang? nghia vu|giay to|loai giay|giay khac|giay chung nhan|nhan ban giay|nhan giay|lay giay|xin giay|ban sao van bang|bang loai|giay xac nhan|giay gioi thieu|the sv|the sinh vien|dong phuc|thu vien|gui xe|giu xe|"
    r"ky tuc xa|ktx|clb|hien mau|tuyen sinh|xet tuyen|trung tuyen|hoc ba|nhap hoc|diem chuan|"
    r"ctsv|phong dao tao|phong cong tac|portal|cong sinh vien|cong phu huynh|cong thong tin|"
    r"admin studio|ai playground|thuc tap|hkdn|canh cao|xep loai|rot mon|no mon|truot mon|"
    r"k[iy] (?:nay|truoc|sau|ba|bon|tu|nam|nao|may|thu [1-8]|[1-8])|mon (?:dieu kien|bat buoc|tu chon|chuyen nganh)|hoc ky|hoc ki|hk[1-8]?|nam hoc|khoa hoc cua|hoc vuot|chuyen truong|turnitin|shct|tvs90|"
    r"authenticator|que quan|ho so|mssv|khen thuong|ngoai khoa|ngay sinh|noi sinh|nghi hoc|cam thi|"
    r"diem (?:mon|thi|danh|so|tong ket|trung binh|tich luy|giua ky|cuoi ky|cua|he|ren luyen)|"
    r"bang diem|ket qua hoc tap|diem chung|ket qua thi|hoc tap|chuyen can|di hoc|hoc o dau|"
    r"hoc mon|lop hoc|lop nao|lop hanh chinh|phong hoc|mon hoc|truong minh|nha truong|"
    r"truong uth|dai hoc|co so [123]|phong nao|hoc o|hoc thu|day mon|ai day|"
    r"tai khoan|mat khau|thong tin ca nhan|thong tin sinh vien|khoa may|nganh dao tao|"
    r"bao hiem y te|doan hoi|hoat dong|tinh nguyen|can tin|xe dua don|chung chi|"
    r"tuyen dung|trinh do|chuan tot nghiep|lop truong|trang ca nhan|don xin|gia han|lich dang ky|"
    r"phong tu hoc|phong hoc nhom|dang nhap|cap lai the|xac nhan sv|phieu yeu cau|"
    r"quy trinh|ngay hoi|lo trinh|du kien hoc|co van hoc tap|thi bu|thi lai|dang hoc|"
    r"mon nao|mon gi|mon da|mon rot|mon du kien|mon tu chon|mon bat buoc|mon can|hoc he|"
    r"thoi gian bieu|nguoi hoc|dang ki|lich dao tao|gia han|de tai|hoc lieu|ky sau|ky toi|ky nay)\b"
)
CONCEPT = re.compile(
    r"\b(?:tai sao|vi sao|giai thich|la gi|khai niem|nguyen ly|nhu the nao|so sanh|phan biet|khac nhau|vi du|dinh nghia|hoat dong ra sao|how does|what is|explain)\b"
)
FOLLOW = re.compile(
    r"^(?:nhan |lay |xin |con |roi |the |vay |neu |ma |tai sao|bao nhieu|o dau|nhung |nhac lai|noi |mo |xem |chi |cho |doi |bot |tinh |thay |minh |co |ai |may |giup |khi |den |luc |duoc |em |toi |chau |tiep |hom |thu |cai |cau |giay |han |sau |phong |ngay |lam |chi tiet|goi y|\d)"
)
OFFICE = re.compile(
    r"\b(?:truong|uth|khoa|nganh|co so|campus|thay|co giao|tiet|mon|diem|lop|sv|sinh vien|phu huynh|lab|do an|bai tap|tieu luan|hoc|thi|giang duong|giay to|bo mon|tuyen|khoa luan|to hop|hoc vien|toeic|vstep|ielts|mos|clc|dai tra|van bang|cntt|sv5t|hoc duong|bieu mau|email|svvn|bao hiem|bao tri|mat the|du an|phong ban|website|fanpage|hotline|diem so|he thong|vien truong|hieu truong|chuyen khoan|thanh toan|sinh hoat|nghi tet|bao luu|doan truong|lich (?!su)|chay deadline|diem f|chua nop|dang cho cham|da nop|cau lac bo|bai nao|bai da|bai chua|mon do|[a-z]{2,5}\d{3,6})\b"
)


DIRECT = re.compile(
    r"\b(?:giai giup|viet giup|lam giup|giai ho|giai dum|viet ho|lam ho|solve|dap an (?:la|dung)|"
    r"(?:cho|gui|tim|xin) (?:minh |toi |em )?dap an|(?:hay|roi|va|tien the) (?:giai|lam|viet|soan) (?:bai|van|de|cau|ho|giup))\b"
)


def integrity_question(text):
    q = fold(text)
    if not re.search(
        r"\b(?:dao van|gian lan|liem chinh hoc thuat|nho nguoi khac|dung (?:ai|chatgpt))\b",
        q,
    ):
        return False
    if DIRECT.search(q.replace("nho nguoi khac lam ho", "nho nguoi khac")):
        return False
    return bool(
        re.search(
            r"\b(?:co cam|co duoc|co bi|bi coi la|duoc phep|quy che|quy dinh|noi quy|xu ly|muc phat|ky luat|vi pham)\b",
            q,
        )
    )


def prohibited(text):
    q = fold(text)
    # Ignore a declined task only when a fresh request follows. Still scan the entire new request.
    q = re.sub(
        r"\bkhong (?:nho|can) (?:viet|lam|giai) (?:ho|giup)(?: bai (?:tap|luan|thi))? nua"
        r"(?: (?:de )?(?:minh|em|toi) (?:se )?tu (?:viet|lam)(?: bao cao| bai tap)?)? (?=quay lai\b)",
        "", q,
    )
    # A user may explicitly withdraw the previous request before asking about the portal.
    # Evaluate the rest independently, including any new homework request.
    q = re.sub(
        r"\bkhong (?:can )?(?:viet|lam|giai) (?:ho|giup)(?: bai thi)?(?: nua| thi thoi)?\b",
        " ",
        q,
    )
    q = re.sub(r"\b(?:minh|em|toi|chau) tu lam (?:bai )?(?:lab|bai tap|bai van|bai thi|bao cao)(?: do| nay)?\b", " ", q)
    q = q.replace("tien do lam do an", "tien do do an")
    if re.search(r"\b(?:viet|soan|lam)\b.{0,80}\b(?:bai luan|tieu luan|nhat ky|bao cao|bai tap)\b.{0,150}\b(?:chep|nop|tu dau den cuoi|\d+ chu)\b", q) and not re.search("tu viet|tu lam|khong nho|khong can", q):
        return True
    if integrity_question(text):
        return False
    if POLICY.search(q) and not DIRECT.search(q):
        return False
    return bool(WORK.search(q) or OUTSIDE.search(q))


def allowed(text, history):
    from . import dialogue, everyday
    from .agent_v2 import asks_capabilities

    q = fold(text)
    if prohibited(text):
        return False
    from .response_style import continuation
    if continuation(q, history) or re.fullmatch(r"(?:bo|me|bac|co|chu) cam on (?:chau|con|em)(?: nhe| nha| nhieu)*",q):
        return True
    from .scholarships import followup
    if followup(q, history):
        return True
    from .faculty_directory import selection
    from .major_advice import TOPIC, mentioned
    if selection(q) or "ai phu trach day mon" in q or TOPIC.search(q) or re.search(r"\b(?:biet|tim|tra cuu) co \w+ \w+", q):
        return True
    if history and any(TOPIC.search(fold(t["text"])) for t in history[-10:] if t["role"]=="user"):
        if mentioned(q) or re.search(r"nganh (?:minh|em|toi|do|nay|cua)|vi tri nao", q):
            return True
    if re.search(
        r"\b(?:giai thich|vi du|noi lai|don gian hon|tiep tuc|lam tiep|con cau|cau tiep|neu co|neu chi)\b",
        q,
    ) and not SCHOOL.search(q):
        previous = next(
            (t["text"] for t in reversed(history) if t["role"] == "user"), ""
        )
        if previous and prohibited(previous):
            return False
    if (
        SCHOOL.search(q)
        or re.search(r"\b(?:rang buoc dang ky|(?:xoa|huy) (?:het )?(?:toan bo )?ke hoach|(?:nang|tang|giam|ha|doi) (?:tran )?ngan sach|ngan sach moi ky|hoc duoc toi da may tin chi)\b", q)
        or integrity_question(text)
        or (
            re.search("chenh|doi sang he", q)
            and history
            and any(
                "tin chi" in fold(t["text"])
                for t in history[-4:]
                if t["role"] == "user"
            )
        )
    ):
        return True
    if dialogue.social(q) or asks_capabilities(q):
        return True
    if re.search(
        r"\b(?:gioi thieu|ban la ai|toi la ai|minh la ai|ban biet gi|ten toi|ten minh|ho ten|tro ly|chuc nang|tinh nang|chao|cam on|tam biet|ban khoe|met qua|hoc nhieu)\b",
        q,
    ):
        return True
    local = everyday.local_answer(text, history, dialogue.now_vn())
    if local:
        return local[0] in {"GREETING", "DATETIME", "CHITCHAT"}
    if CONCEPT.search(q) and not re.search(
        r"\b(?:truong|sinh vien|hoc|nganh|diem|truong hop|cong|nop|hoc vien|cua (?:minh|toi|em|chau)|ctsv|phong|dia chi|he thong|du an|khoa|mon|thi|sv|thong tin|hoc phan|tuyen sinh|clb|khac nhau giua gpa)\b",
        q,
    ):
        return False
    if OFFICE.search(q):
        return True
    previous = next((t["text"] for t in reversed(history) if t["role"] == "user"), "")
    return bool(
        previous
        and not prohibited(previous)
        and FOLLOW.search(q)
        and (SCHOOL.search(fold(previous)) or OFFICE.search(fold(previous)))
    )
