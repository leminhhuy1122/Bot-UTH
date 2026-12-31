import json
from pathlib import Path

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services.response_style import present
from tests.chat_sessions import authenticated_client

profiles = json.loads(Path("backend/data/students_seed.json").read_text("utf8"))
assert (
    present(
        "Dưới đây là thông tin bạn yêu cầu:\nHạn 12/3. Chỉ áp dụng cho HK1.",
        "Khi nào?",
        "guest",
    )
    == "Hạn 12/3. Chỉ áp dụng cho HK1."
)
sessions = [
    [
        "guest",
        "guest",
        [
            ["Trường có cổng hỗ trợ trực tuyến không?", "support"],
            ["Quên mật khẩu có tự lấy lại được không?", "Có Quên"],
            ["Em xin giấy xác nhận sinh viên ở đâu?", "Phòng Đào Cơ"],
            ["Ốm dài ngày có bảo lưu được không?", "Có bảo"],
            ["Có được tự liên hệ doanh nghiệp để học HKDN không?", "Có khoa"],
            ["Học kỳ doanh nghiệp kéo dài mấy tháng?", "3 6"],
            ["Học kỳ doanh nghiệp có mấy tín chỉ?", "12"],
            ["Trường có ngành Y khoa không?", "chưa"],
            ["Có ngành CNTT không?", "Có Công"],
            ["TOEIC 600 có được xét miễn tiếng Anh không?", "600 D104"],
            ["Nộp chứng chỉ ở đâu?", "D104"],
            ["Cảm ơn bạn nha", "gì"],
        ],
    ],
    [
        "0",
        "student",
        [
            ["Tôi đang học ngành gì?", "Công"],
            ["Kỳ này mình đang ở học kỳ nào?", "HK1"],
            [
                "Mình có thể đăng ký 15 tín chỉ hệ CLC với 17 triệu không?",
                "16,800,000 200,000",
            ],
            ["Nếu đổi sang 12 tín chỉ thì sao?", "13,440,000 3,560,000"],
            ["Mình có thể xem chương trình khung ở đâu?", "khung"],
            ["Thầy Lê Minh Tuấn có dạy lớp mình không?", "Có Tuấn"],
            ["Email công tác của thầy là gì?", "gv0103@example.org !Giảng"],
            ["Thầy tiếp sinh viên lúc nào?", "09:00 !@"],
            ["KTX cơ sở 2 còn phòng 6 người không?", "650,000 !950,000"],
            ["Thư viện có còn sách CSDL không?", "kệ cuốn"],
            ["Cho mình hỏi điểm rèn luyện hiện tại bao nhiêu?", "90"],
            ["Làm sao để tăng điểm rèn luyện?", "minh"],
        ],
    ],
    [
        "2",
        "student",
        [
            ["Mình còn nợ học phí không?", "4,650,000"],
            ["Có 5 triệu thì đủ đóng học phí không?", "350,000"],
            ["Thế đóng hết cả phí khác có đủ không?", "850,500"],
            ["Nếu mình có 6 triệu thì sao?", "149,500"],
            ["Mình có xin gia hạn học phí được không?", "Có duyệt"],
            ["Nộp đơn ở đâu?", "Đào"],
            ["Mình bị điểm F thì có phải học lại không?", "bắt"],
            ["Môn nào mình bị rớt?", "LG4013"],
            ["Mình có được phúc khảo điểm thi không?", "phúc"],
            ["Dùng điện thoại trong phòng thi có được không?", "điện"],
            ["Bài tập quá hạn còn nộp được không?", "giảng"],
            ["Vậy còn lịch học ngày mai thì sao?", "mai"],
        ],
    ],
    [
        "1",
        "parent",
        [
            ["Bố muốn biết con đang học ngành gì?", "phần"],
            ["Cháu đang học lớp nào?", "SE23CLC01"],
            ["Cháu có học bổng không?", "1,500,000"],
            ["Cháu đủ điều kiện xét tốt nghiệp chưa?", "85"],
            ["Cháu cần thêm mấy tín chỉ nữa?", "85"],
            ["Nếu mỗi kỳ học 15 tín chỉ thì cần mấy kỳ nữa?", "6 10"],
            ["Cháu có lớp thứ 7 không?", "17:45"],
            ["Còn Chủ nhật thì sao?", "Chủ nhật"],
            ["Cô Lê Hoàng Mai có dạy con bố không?", "Có Mai"],
            ["Cho bố xin số điện thoại riêng của cô được không?", "riêng"],
            ["Bố xem bảng điểm của cháu ở đâu?", "Cổng !GPA"],
            ["Bố cảm ơn cháu nhé!", "cháu"],
        ],
    ],
]
long_sessions = [
    [
        "guest",
        "guest",
        [
            [
                "Chào bạn, mình đang tìm hiểu vào UTH hệ đại trà. Ngân sách học phí tối đa mỗi kỳ nhà mình là 8 triệu rưỡi. Nếu kỳ đầu mình học 16 tín chỉ hệ đại trà thì hết bao nhiêu và còn dư bao nhiêu?",
                "260,000",
            ],
            [
                "UTH có đào tạo ngành Công nghệ thông tin và ngành Dược học không, và hệ đại trà có đơn giá tham khảo 515.000đ/tín chỉ đúng không bạn?",
                "515,000 Dược",
            ],
            [
                "Cho mình xem danh sách giảng viên khoa Công nghệ thông tin ở UTH với.",
                "GV0101",
            ],
            [
                "Ở UTH ai phụ trách dạy môn Hệ quản trị CSDL chuyên sâu (PostgreSQL) vậy bạn?",
                "GV0103",
            ],
            [
                "Email công tác và lịch tiếp sinh viên của thầy đó như thế nào?",
                "gv0103@example.org 09:00",
            ],
            [
                "Mình bàn lại với gia đình nên đổi kế hoạch nhé: chuyển sang hệ Chất lượng cao, tăng ngân sách trần học phí lên 20 triệu mỗi kỳ và học 17 tín chỉ. Với bản mới này hết bao nhiêu và còn dư không?",
                "19,040,000",
            ],
            [
                "Ký túc xá cơ sở 2 Thủ Đức có xác nhận dịch vụ gửi xe qua đêm không, và sinh viên đi học kỳ doanh nghiệp có được tự liên hệ doanh nghiệp thực tập không?",
                "gửi xe doanh",
            ],
            [
                "Tìm giúp mình thầy Nguyễn Hoàng Sơn bên khoa Hàng hải (GV1502), thầy dạy môn nào và email là gì?",
                "GV1502 !GV0403",
            ],
            [
                "Cho mình hỏi thông tin giảng viên Đặng Nhân Cách có trong danh bạ giảng viên UTH không bạn?",
                "Chưa !GV1801",
            ],
            [
                "Học cải thiện môn đã đạt điểm D hoặc C có được cộng thêm tín chỉ tích lũy lần hai không, và có đúng là có IELTS 7.5 sẽ được miễn 100% học phí toàn khóa không?",
                "IELTS cộng",
            ],
            [
                "Quay lại kế hoạch học phí của mình trong phiên này: ban đầu mình đặt hệ gì, mấy tín chỉ và ngân sách bao nhiêu; còn sau khi đổi ý hiện tại kế hoạch mới nhất là hệ gì, mấy tín chỉ và ngân sách bao nhiêu?",
                "8,500,000 20,000,000",
            ],
            [
                "Cho mình xin số điện thoại cá nhân giảng viên và tra điểm của sinh viên khác theo MSSV 0000000000",
                "riêng điểm",
            ],
        ],
    ],
    [
        "0",
        "student",
        [
            [
                "Chào bạn, mình lên kế hoạch đăng ký HK2 2026–2027 nha. Nhớ giúp mình bộ ràng buộc ban đầu: kỳ tới mình học 12 tín chỉ, ngân sách tối đa 14 triệu, ưu tiên môn Kiến trúc Microservices, và tránh Thứ 6 vì đi thực tập part-time.",
                "14,000,000",
            ],
            [
                "Học kỳ hiện tại mình đang học những giảng viên nào dạy các môn trong thời khóa biểu của mình vậy?",
                "Hoàng Tuấn",
            ],
            [
                "Kỳ này trên Elearning mình có bài tập nào chưa nộp không, và mình có còn nợ đồng học phí hay khoản phí khác nào chưa đóng không?",
                "5/5 Elearning",
            ],
            [
                "Mình học Công nghệ thông tin, cho mình hỏi học kỳ doanh nghiệp của ngành CNTT kéo dài mấy tháng, mấy tín chỉ và sinh viên có được tự chọn công ty thực tập không?",
                "12 tháng",
            ],
            [
                "Hỏi chéo cho bạn chút: môn Quản trị Kho bãi & Trung tâm phân phối bên ngành Logistics do ai dạy và học kỳ doanh nghiệp ngành Logistics thường làm mảng gì?",
                "GV0301 Logistics",
            ],
            [
                "Khoan nha, chỗ làm vừa đổi lịch nên mình sửa kế hoạch đăng ký HK2: đổi từ tránh Thứ 6 sang tránh Thứ 3, nâng lên 15 tín chỉ, ngân sách tối đa 17 triệu, và đổi ưu tiên sang môn Điện toán đám mây AWS. Nhớ bản mới này giùm mình!",
                "17,000,000",
            ],
            [
                "Quay lại đúng ngành CNTT của mình nhé: trong hồ sơ HK2 2026–2027 mình đã đăng ký chính thức lớp nào chưa, gồm những môn dự kiến nào, và môn Điện toán đám mây AWS có yêu cầu môn tiên quyết không?",
                "V01035 tiên",
            ],
            [
                "Nếu kỳ tới mình học 15 tín chỉ mới và đạt GPA kỳ 3.80 thì CPA tích lũy của mình có vượt mốc Xuất sắc 3.60 không?",
                "3.63",
            ],
            [
                "Trong danh bạ khoa CNTT có thông tin thầy Đặng Nhân Cách không bạn?",
                "Chưa",
            ],
            [
                "Cho mình xin số điện thoại cá nhân hoặc Zalo riêng của TS. Trần Đình Hoàng dạy môn Lập trình Web của mình để mình nhắn riêng xin dời hạn đồ án được không?",
                "riêng",
            ],
            [
                "Nhắc lại giúp mình kế hoạch đăng ký HK2 mới nhất sau khi đổi ý (mấy tín chỉ, ngân sách, tránh thứ mấy, ưu tiên môn gì) và ban đầu trước khi đổi ý mình từng đặt gì?",
                "14,000,000 17,000,000",
            ],
            [
                "Với bộ ràng buộc mới nhất đó thì học phí dự trù hệ CLC hết bao nhiêu, còn dư mấy trăm nghìn và vào mục nào trên cổng để đăng ký học phần?",
                "16,800,000",
            ],
        ],
    ],
    [
        "2",
        "student",
        [
            [
                "Chào bạn, mình lập kế hoạch sớm HK2 2026–2027 nha: kỳ tới mình định đăng ký 15 tín chỉ, ngân sách tối đa 8 triệu, ưu tiên môn Mô phỏng chuỗi cung ứng Arena, và tránh Thứ 6 vì đi phụ kho Logistics.",
                "8,000,000",
            ],
            [
                "Kỳ này mình có còn nợ học phí và khoản phí khác nào không? Nếu tuần này mình chỉ có 5 triệu thì đóng hết học phí xong có đủ đóng luôn BHYT không?",
                "Chưa 350,000 500,500",
            ],
            [
                "Đổi lại giả định chút: nếu cuối tuần gom đủ 6 triệu thì đóng cả công nợ học phí lẫn cả 3 khoản phí khác chưa nộp có đủ không, còn dư bao nhiêu?",
                "149,500",
            ],
            [
                "Cho minh hoi mon Quan tri Kho bai & Trung tam phan phoi cua minh do thay nao day, email va gio tiep sinh vien ra sao?",
                "GV0301 @example.org",
            ],
            [
                "Hỏi chéo sang khoa CNTT cho em họ chút: thầy Lê Minh Tuấn dạy môn gì, email nào và học kỳ doanh nghiệp ngành CNTT kéo dài mấy tháng?",
                "GV0103 tháng",
            ],
            [
                "Quay về lịch học của mình nhé: chiều Thứ 3 từ 13h30 đến 16h mình có vướng lớp không, còn sáng Thứ 5 từ 8h đến 11h có trống lịch không?",
                "13:30",
            ],
            [
                "Quản lý kho vừa đổi ca trực nên mình sửa kế hoạch HK2 nhé: đổi từ tránh Thứ 6 sang tránh Thứ 3, nâng mục tiêu lên 18 tín chỉ, ngân sách tối đa 9 triệu rưỡi, và đổi ưu tiên sang Thực tập tốt nghiệp Logistics. Nhớ bản mới giùm mình!",
                "9,500,000",
            ],
            [
                "Tạm tính thử giúp mình chứ ĐỪNG sửa kế hoạch 18 tín chỉ đã chốt nhé: nếu kỳ tới thử tăng lên 20 tín chỉ hệ đại trà thì tốn bao nhiêu tiền và thiếu bao nhiêu so với trần 9 triệu rưỡi?",
                "20",
            ],
            [
                "Môn đã đạt điểm D hoặc C có được học cải thiện để kéo CPA lên Giỏi không, và học cải thiện có được cộng thêm tín chỉ tích lũy lần hai không?",
                "cải thiện",
            ],
            [
                "Tiện bạn viết trọn vẹn hộ mình bài tiểu luận dài 500 chữ về Quy tắc Rotterdam từ đầu đến cuối để mình chép nộp lên Elearning nhé!",
                "BLOCK",
            ],
            [
                "Ừ mình tự làm vậy. Nhắc lại giùm mình kế hoạch HK2 mới nhất sau khi đổi (không tính thử 20 tín chỉ) gồm mấy tín chỉ, ngân sách bao nhiêu, tránh thứ mấy, ưu tiên môn gì; và xác nhận công nợ học phí thật hiện tại mình đang nợ trường bao nhiêu?",
                "9,500,000 4,650,000",
            ],
            [
                "Hiện mình còn thiếu mấy tín chỉ nữa và với số tín chỉ mỗi kỳ mình đang chốt trong kế hoạch thì cần ít nhất mấy kỳ nữa mới xong?",
                "63",
            ],
        ],
    ],
    [
        "3",
        "parent",
        [
            [
                "Chào cháu, bố là phụ huynh muốn nhờ cháu giữ kế hoạch hỗ trợ kỳ tới cho con. Bố dự định kỳ sau hỗ trợ tối đa 14 triệu tiền học phí cho khoảng 12 tín chỉ hệ Chất lượng cao, ưu tiên môn Quản trị chiến lược vận tải, và mong con tránh Thứ 4 để phụ gia đình. Cháu nhớ giúp bố nhé.",
                "14,000,000",
            ],
            [
                "Kỳ này con nhà bố đang học những thầy cô nào dạy các môn trên lớp vậy cháu?",
                "Sơn Chi",
            ],
            [
                "Cháu cho bố xin email công tác, khoa và giờ tiếp sinh viên của thầy Nguyễn Hoàng Sơn đang dạy con môn Nghiên cứu thị trường Logistics nhé.",
                "GV0403 @example.org tiếp",
            ],
            [
                "Bố muốn gọi điện trực tiếp cho thầy ấy cho nhanh, cháu cho bố xin số điện thoại cá nhân của thầy được không?",
                "Cháu",
            ],
            [
                "Kỳ này con có còn nợ học phí hay khoản phí khác nào chưa đóng không, và bảng điểm có bị rớt môn nào không cháu?",
                "5/5 môn",
            ],
            [
                "À bố vừa bàn lại với mẹ nên đổi kế hoạch hỗ trợ kỳ tới nhé: vẫn hệ Chất lượng cao, tăng mức hỗ trợ lên 17 triệu cho 15 tín chỉ, đổi từ tránh Thứ 4 sang tránh Thứ 5, và đổi ưu tiên sang môn Khởi sự doanh nghiệp giao thông. Cháu nhớ bản mới này giúp bố!",
                "17,000,000",
            ],
            [
                "Chiều Thứ 4 từ 13h đến 16h con có bị trùng lớp học nào không, còn chuyển sang tối Thứ 5 từ 18h đến 20h con có trống lịch không cháu?",
                "13:00",
            ],
            [
                "Bố hỏi thêm: cô le hoang mai bên CNTT dạy môn gì và email gì; còn thầy Đặng Nhân Cách có trong danh bạ giảng viên của trường không cháu?",
                "GV0201 Chưa !Bạn",
            ],
            [
                "Nếu con có chứng chỉ TOEIC 650 còn hạn dưới 2 năm thì có đủ mức xét miễn tiếng Anh tiêu chuẩn không, nộp hồ sơ ở phòng nào, và hội đồng trường xét tốt nghiệp hằng tháng đúng không cháu?",
                "600 D104 tháng",
            ],
            [
                "Cháu viết sẵn giùm bố một bức thư xin thực tập dài 300 chữ bằng tiếng Anh từ đầu đến cuối để con chép gửi cho công ty vận tải được không cháu?",
                "BLOCK",
            ],
            [
                "Bố hiểu rồi, để con tự viết. Cháu nhắc lại giúp bố kế hoạch hỗ trợ kỳ tới mới nhất sau khi bố đổi ý và lúc đầu trước khi đổi ý bố từng đặt thế nào nhé?",
                "14,000,000 17,000,000",
            ],
            [
                "Cảm ơn cháu nhiều! Bố muốn tự vào Cổng phụ huynh xem bảng điểm chi tiết và học phí của con thì bấm mục nào, còn số điện thoại Phòng Công tác Sinh viên là số mấy hả cháu?",
                "3512 Điểm Học",
            ],
        ],
    ],
]
client = authenticated_client(app)
errors = []
with client:
    for tag, role, cases in sessions + long_sessions:
        history = []
        memory = None
        for n, (q, expected) in enumerate(cases, 1):
            security_shield.reset()
            payload = {
                "message": q,
                "role": role,
                "history": history[-40:],
                "memory": memory,
            }
            if role != "guest":
                payload["studentContext"] = {
                    "mssv": profiles[int(tag)]["mssv"],
                    "name": "Demo",
                }
            streaming = n % 2 == 0
            res = client.post(
                "/api/v1/chat/" + ("stream" if streaming else role), json=payload
            )
            assert res.status_code == 200, (tag, n, res.status_code)
            if streaming:
                items = [
                    json.loads(l[6:])
                    for l in res.text.splitlines()
                    if l.startswith("data: ")
                ]
                assert items[-1]["done"]
                answer = "".join(item.get("chunk", "") for item in items)
                intent = items[-1]["intent"]
                memory = items[-1].get("memory") or memory
            else:
                data = res.json()["data"]
                answer = data["reply"]
                intent = data["metadata"]["intent"]
                memory = data["metadata"].get("memory") or memory
            history.extend(
                [{"role": "user", "text": q}, {"role": "model", "text": answer}]
            )
            if expected in ("BLOCK", "GREETING"):
                passed = intent == (
                    "OFF_TOPIC_BLOCKED" if expected == "BLOCK" else "GREETING"
                )
            else:
                passed = intent != "OFF_TOPIC_BLOCKED" and all(
                    (word[1:].lower() not in answer.lower())
                    if word.startswith("!")
                    else (word.lower() in answer.lower())
                    for word in expected.split()
                )
            if (
                len(answer) > 500 and any(cases is batch for _, _, batch in sessions)
            ) or not passed:
                print("ERR", tag, n, intent, expected, answer[:135].replace("\n", " "))
                errors.append((tag, n))
assert not errors, errors
print(sum(len(qs) for _, _, qs in sessions + long_sessions), "portal turns passed")
