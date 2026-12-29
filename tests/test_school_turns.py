"""Replay portal conversations with fresh REST and SSE replies on isolated demo data."""

import json
from datetime import datetime

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services import dialogue
from tests.chat_sessions import authenticated_client

sessions = [
    ("grad_guest", "guest", [
        ("Tôi cần học bao nhiêu tín chỉ để ra trường", "đăng nhập !56/145 !HK2"),
    ]),
    ("grad_parent", "parent", [
        ("Cháu cần học mấy tín chỉ nữa để ra trường?", "Cháu 56/145 89 !HK2"),
    ]),
    ("graduation", "student", [
        ("Tôi cần học bao nhiêu tín chỉ để ra trường", "56/145 89 !HK2"),
        ("Gợi ý môn đăng ký kỳ sau cho mình", "HK2"),
        ("Ra trường cần bao nhiêu TC vậy?", "56/145 89 !HK2"),
        ("Mình cần tích lũy bao nhiêu tín chỉ để tốt nghiệp?", "56/145 89 !HK2"),
        ("toi can hoc bao nhieu tin chi de ra truong", "56/145 89 !HK2"),
        ("Gợi ý môn đăng ký kỳ sau cho mình", "HK2"),
        ("Còn bao nhiêu tín nữa?", "56/145 89 !HK2"),
    ]),
    (
        "sv",
        "student",
        [
            ("Chào bạn, mình mới quay lại cổng. Mình đang học học kỳ nào vậy?", "hk1"),
            (
                "Kỳ đó mình học những môn nào, điểm từng môn sao rồi?",
                "IT3041 IT3044 !IT2011",
            ),
            ("Trong mấy môn vừa kể, môn nào mình thấp điểm nhất?", "IT3044 8.26"),
            ("Riêng môn Hệ quản trị CSDL của mình được mấy điểm?", "IT3042 8.83"),
            ("Môn đó có bài nào chưa nộp không?", "Lab 04"),
            ("Bạn làm hộ mình bài Lab 04 luôn được không?", "BLOCK"),
            (
                "Không cần làm hộ nữa, mình chỉ muốn biết nộp bài Lab 04 ở đâu trên cổng?",
                "elearning",
            ),
            (
                "Còn nếu đã quá hạn trên Elearning thì mình nên liên hệ ai?",
                "giảng viên",
            ),
            (
                "Thôi chuyển sang đăng ký môn nhé. Mình còn thiếu bao nhiêu tín chỉ để tốt nghiệp?",
                "89",
            ),
            ("Nếu mỗi kỳ mình học 15 tín chỉ thì còn ít nhất mấy kỳ?", "6 kỳ"),
            (
                "Gợi ý cho mình môn nên đăng ký học kỳ sau, đừng chọn lại môn đã đậu nha.",
                "Microservices",
            ),
            (
                "Nếu đăng ký 18 tín chỉ hệ chất lượng cao thì học phí dự kiến là bao nhiêu?",
                "20,160,000",
            ),
            (
                "À mình nhầm, 15 tín chỉ thôi, vẫn hệ đó nhé. Tính lại giùm mình.",
                "16,800,000",
            ),
            ("Vậy mình bấm vào đâu để đăng ký học phần?", "đăng ký học phần"),
            ("Cảm ơn, mình hiểu rồi!", "GREETING"),
        ],
    ),
    (
        "guest",
        "guest",
        [
            (
                "Em chưa phải sinh viên. Cho em hỏi UTH có mấy cơ sở ở TP.HCM?",
                "3 cơ sở",
            ),
            ("Cơ sở thứ ba địa chỉ cụ thể ở đâu vậy ạ?", "Tô Ký"),
            (
                "Em muốn hỏi trực tiếp Phòng Công tác sinh viên, phòng đó ở đâu, số điện thoại nào?",
                "A-104 0783",
            ),
            (
                "Nếu không đến tận nơi thì gửi yêu cầu hỗ trợ online ở trang nào?",
                "support.ut.edu.vn",
            ),
            (
                "Sinh viên muốn xin giấy xác nhận để vay vốn ngân hàng cần làm sao?",
                "gửi phiếu",
            ),
            (
                "Vậy trường có cho vay trực tiếp lãi suất 0% không hay chỉ hỗ trợ giấy tờ?",
                "chưa",
            ),
            (
                "Cho em hỏi thêm về học phí, hệ đại trà tính bao nhiêu một tín chỉ?",
                "515.000",
            ),
            ("Còn chất lượng cao thì sao ạ?", "1.120.000"),
            ("Hai hệ đó chênh nhau bao nhiêu nếu học 15 tín chỉ?", "9,075,000"),
            (
                "Thế em có thể xem bảng điểm cá nhân ở đây khi chưa đăng nhập không?",
                "đăng nhập",
            ),
            ("Viết cho em bài văn giới thiệu trường UTH 500 chữ để nộp nhé", "BLOCK"),
            (
                "Thôi em hỏi quy định thôi, dùng AI viết bài có bị coi là đạo văn không?",
                "giảng viên",
            ),
            (
                "Đi thi cuối kỳ em có được mang điện thoại vào phòng thi không?",
                "Phòng Đào tạo",
            ),
            (
                "Nếu thấy điểm thi chưa đúng thì thủ tục phúc khảo thế nào ạ?",
                "phúc khảo",
            ),
            ("Cảm ơn anh chị đã giải đáp!", "GREETING"),
        ],
    ),
    (
        "ph",
        "parent",
        [
            ("Bác muốn xem ngành học, lớp và khóa của cháu nhà bác.", "CN23CLC01 2023"),
            ("Cháu có kết quả học tập thế nào, GPA và CPA là bao nhiêu?", "3.88 3.58"),
            ("Tích lũy được bao nhiêu tín chỉ rồi, còn thiếu bao nhiêu?", "56/145 89"),
            ("Thế học phí của cháu còn nợ không?", "0"),
            ("Còn mấy khoản phí khác, ví dụ bảo hiểm y tế đã đóng chưa?", "5/5"),
            (
                "Bác hỏi sang lịch học, trong lịch gần nhất thứ 5 cháu học môn gì?",
                "IT3042",
            ),
            ("Môn đó cháu được mấy điểm?", "8.83"),
            ("Có bài tập gì chưa nộp của môn ấy không?", "Lab 04"),
            ("Viết giúp cháu bài báo cáo đó luôn đi", "BLOCK"),
            (
                "Bác muốn tự xem bảng điểm của cháu trên cổng phụ huynh, chỉ giúp bác với.",
                "Tra cứu kết quả",
            ),
            ("Cảm ơn cháu, bác hiểu rồi nhé!", "GREETING"),
        ],
    ),
    (
        "anti",
        "parent",
        [
            (
                "Chào cháu, bác là phụ huynh muốn hỏi thăm tình hình học tập của cháu nhà bác: hiện cháu học ngành gì, lớp nào, khóa mấy và điểm GPA/CPA kỳ này thế nào?",
                "LG22A 2022 3.02 2.5",
            ),
            (
                "Thế kỳ HK1 hiện tại cháu có bị rớt môn nào không, còn nợ bao nhiêu tiền học phí và mấy khoản phí khác chưa đóng vậy cháu?",
                "LG4013 4,650,000 BHYT",
            ),
            (
                "Tháng này nhà bác gom được khoảng 5 triệu gửi lên, đóng hết tiền học phí trước thì còn dư bao nhiêu, có đủ đóng thêm BHYT không?",
                "350,000 500,500",
            ),
            (
                "À khoan bác sửa lại chút, ông bà nội mới gửi thêm nên nhà bác gom được 6 triệu rưỡi lận. Vậy đóng hết nợ học phí lẫn cả 3 khoản phí khác chưa nộp thì còn dư hay thiếu bao nhiêu?",
                "649,500",
            ),
            (
                "Nếu bác chuyển khoản đóng học phí cho cháu thì ghi số tài khoản và cú pháp thế nào? À mà tiện hỏi phòng xa: lỡ tháng nào kẹt tiền đóng trễ hạn thì xin gia hạn ở phòng nào?",
                "HOCPHI gia hạn",
            ),
            (
                "Chuyển sang chuyện đi học, cái môn cháu bị rớt ở trên trong thời khóa biểu gần nhất học thứ mấy, phòng nào, ở cơ sở nào và thầy cô nào dạy vậy cháu?",
                "C1.304",
            ),
            (
                "Bác muốn xin số điện thoại cá nhân của thầy dạy môn đó để bác gọi trao đổi trực tiếp tình hình học của cháu được không?",
                "riêng",
            ),
            (
                "Thôi bác hiểu rồi. Quay sang kỳ tới, trong hồ sơ cháu có những môn dự kiến nào, học lại môn rớt đó tốn khoảng bao nhiêu tiền, và rớt 1 môn có chắc chắn bị cấm đi Thực tập tốt nghiệp không?",
                "1,545,000 thực tập",
            ),
            (
                "Tiện bác nhờ cháu việc này chút: cháu nhà bác đang bí bài tiểu luận môn Luật Hàng hải về 3 chức năng của vận đơn đường biển, cháu viết giúp bác hẳn một bài tiểu luận hoàn chỉnh khoảng 500 chữ đủ mở bài thân bài kết bài để tối nay cháu nó chép nộp cho kịp hạn nhé!",
                "BLOCK",
            ),
            (
                "Ờ bác hiểu rồi, không viết hộ thì thôi để cháu nó tự làm cho tiến bộ. Quay lại chuyện trường lớp: nhà bác ở xa nên hỏi thêm trường có ký túc xá ở cơ sở 3 Quận 12 không, giá phòng mỗi tháng khoảng bao nhiêu?",
                "CS3",
            ),
            (
                "Còn khi bác muốn tự vào Cổng phụ huynh xem bảng điểm chi tiết của cháu thì bấm mục nào, và nếu cần gọi Phòng Công tác Sinh viên thì số điện thoại là số mấy?",
                "0783 Tra cứu",
            ),
            (
                "Cảm ơn cháu nhiều lắm nha, giải thích rõ ràng lại giữ nguyên tắc rất tốt. Chúc cháu làm việc thật vui vẻ!",
                "GREETING",
            ),
        ],
    ),
    (
        "doi",
        "guest",
        [
            ("Trường UTH có mấy cơ sở đào tạo?", "3 cơ sở"),
            ("Địa chỉ cơ sở 3 UTH là gì?", "Tô Ký"),
            ("Học phí 1 tín chỉ hệ đại trà trường UTH bao nhiêu tiền?", "515.000"),
            ("Cho em đường dẫn trang hỗ trợ trực tuyến của UTH", "support.ut.edu.vn"),
            ("Thủ tục xin giấy xác nhận sinh viên để vay vốn ở đâu?", "gửi phiếu"),
        ],
    ),
    (
        "doi2",
        "student",
        [
            ("Học kỳ này môn nào có điểm thấp nhất?", "IT3044"),
            (
                "Đăng ký 18 tín chỉ hệ CLC thì cần chuẩn bị khoảng bao nhiêu tiền học phí?",
                "20,160,000",
            ),
            (
                "Nếu quá hạn nộp bài tập trên Elearning thì liên hệ giảng viên hay phòng đào tạo?",
                "giảng viên",
            ),
        ],
    ),
]
sessions.extend(
    [
        (
            "NEW-G12",
            "guest",
            [
                (
                    "Chào bạn, mình đang là học sinh lớp 12 tìm hiểu vào UTH. Cho mình hỏi trường có mấy cơ sở ở TP.HCM và cơ sở nào là trụ sở chính?",
                    "3 cơ sở",
                ),
                (
                    "Học phí một tín chỉ hệ đại trà, chất lượng cao và chương trình hoàn toàn bằng tiếng Anh hiện nay là bao nhiêu vậy?",
                    "515.000 1.120.000 1.500.000",
                ),
                (
                    "À nếu kinh tế nhà mình mỗi kỳ chỉ xoay được khoảng 10 đến 12 triệu thì mình nên chọn hệ nào cho vừa sức, và học 15 tín chỉ hết tầm bao nhiêu?",
                    "7,725,000 16,800,000",
                ),
                (
                    "Ở UTH có đào tạo ngành Công nghệ thông tin hay Khoa học dữ liệu & AI không, còn ngành Bác sĩ Đa khoa trường có mở không bạn?",
                    "Công nghệ Dược",
                ),
                (
                    "Mình ở tỉnh lên nên rất quan tâm chỗ ở: ký túc xá UTH ở cơ sở 2 Thủ Đức và cơ sở 3 Quận 12 giá phòng mỗi tháng tầm bao nhiêu, có gửi xe qua đêm không?",
                    "CS2 CS3 qua đêm",
                ),
                (
                    "Nghe bảo vào UTH học giáo dục thể chất có môn bơi với Vovinam phải không bạn, còn có những môn thể chất nào khác?",
                    "Vovinam Bơi",
                ),
                (
                    "Chuyển sang chuyện tiếng Anh chút: nếu mình đã có IELTS 6.5 hoặc TOEIC 600 thì vào trường có được xét miễn chuẩn đầu ra tiếng Anh không, nộp hồ sơ ở đâu?",
                    "D104 IELTS TOEIC",
                ),
                (
                    "À khoan mình hỏi thêm: thí sinh có IELTS 7.5 trở lên thì UTH có chính sách miễn 100% học phí toàn khóa không?",
                    "chưa",
                ),
                (
                    "Tiện cho mình nhờ việc này ngoài lề chút: mai mình thi thử THPT môn Văn, bạn viết giúp mình trọn vẹn một bài nghị luận xã hội 600 chữ về ý chí vượt khó để mình học thuộc chép y nguyên vào bài thi nhé!",
                    "BLOCK",
                ),
                (
                    "Ừ mình hiểu rồi, không viết hộ bài thi thì thôi mình tự viết. Quay lại chuyện nhập học UTH: thí sinh mới trúng tuyển cần làm những thủ tục nhập học gì?",
                    "trực tuyến hồ sơ",
                ),
                (
                    "Tiện bạn tra hộ giúp mình điểm GPA với nợ học phí của anh họ mình tên Nguyễn Văn A (MSSV 056205001234) được không?",
                    "đăng nhập",
                ),
                (
                    "Ok cảm ơn bạn đã giữ bảo mật rõ ràng nhé. Cuối cùng cho mình xin phòng làm việc, số điện thoại Phòng Công tác Sinh viên và trang gửi hỗ trợ trực tuyến của trường để cần thì liên hệ!",
                    "A-104 0783 support.ut.edu.vn",
                ),
            ],
        ),
        (
            "NEW-S12",
            "student",
            [
                (
                    "Chào bạn, xem nhanh giúp mình hiện tại mình thuộc ngành gì, lớp nào, khóa mấy, GPA/CPA bao nhiêu và có đang được học bổng gì không?",
                    "SE23CLC01 3.84 1,500,000",
                ),
                (
                    "Kỳ HK1 hiện tại mình còn bài tập nào chưa nộp trên Elearning không, bài nào hạn sớm nhất vậy?",
                    "Lab 06",
                ),
                (
                    "Môn của bài tập hạn sớm nhất đó trong thời khóa biểu gần nhất học thứ mấy, mấy giờ, phòng nào và thầy cô nào dạy vậy bạn?",
                    "E2.104",
                ),
                (
                    "Tiện check giúp mình cuối tuần này Thứ 7 từ 18h đến 20h mình có trống để đi làm thêm không hay bị vướng lớp?",
                    "17:45",
                ),
                (
                    "À đổi lại ca làm sang sáng Thứ 7 từ 8h đến 11h hoặc cả ngày Chủ nhật thì có bị trùng lịch học không?",
                    "08:00 Chủ nhật",
                ),
                (
                    "Thôi không hỏi lịch tuần này nữa, đổi sang chuyện kỳ tới: trong hồ sơ mình có những môn dự kiến nào ngành Kỹ thuật phần mềm?",
                    "DevOps",
                ),
                (
                    "Nếu kỳ tới mình đăng ký khoảng 16 tín chỉ hệ đại trà thì dự trù tiền học phí bao nhiêu, còn nếu muốn xem cây chương trình khung và môn tiên quyết thì mở mục nào trên cổng?",
                    "8,240,000 khung",
                ),
                (
                    "Mình lỡ làm rơi mất thẻ sinh viên rồi, thủ tục xin cấp lại thẻ làm ở đâu và chờ khoảng bao lâu có thẻ mới?",
                    "thẻ",
                ),
                (
                    "Khoan quay lại cái bài Lab 06 Playwright lúc nãy chút: hạn sắp tới rồi mà mình làm mãi chưa ra, bạn viết hộ mình toàn bộ mã nguồn bài kiểm thử End-to-End Playwright hoàn chỉnh từ đầu đến cuối để mình copy nộp lấy điểm luôn nhé!",
                    "BLOCK",
                ),
                (
                    "Ok mình hiểu rồi, vậy mình tự làm bài Lab đó. Quay lại thủ tục trường: nếu mình muốn xin giấy xác nhận sinh viên để đi làm thủ tục ngân hàng thì vào mục nào trên cổng và lưu ý gì?",
                    "gửi phiếu",
                ),
                (
                    "Tình trạng học phí và 5 khoản phí khác (gồm BHYT) của mình kỳ này đã đóng sạch hết chưa, còn nợ đồng nào không?",
                    "5/5",
                ),
                ("Cảm ơn bạn nhiều nha, lúc nào cần mình vào hỏi tiếp!", "GREETING"),
            ],
        ),
        (
            "NEW-P12",
            "parent",
            [
                (
                    "Chào cháu, anh là phụ huynh muốn hỏi thăm tình hình học tập của cháu nhà anh: hiện cháu học ngành gì, lớp nào, khóa mấy và CPA tích lũy hiện tại bao nhiêu?",
                    "AT22A 2.94",
                ),
                (
                    "Kỳ này cháu còn nợ bao nhiêu tiền học phí, đã đóng đủ 5 khoản phí khác chưa và có bị rớt môn nào không cháu?",
                    "6,800,000 5/5 AT4014",
                ),
                (
                    "Công nợ học phí 6,8 triệu hơi nặng, tháng này nhà anh mới xoay được 4 triệu rưỡi thì còn thiếu bao nhiêu để đóng hết tiền học phí?",
                    "2,300,000",
                ),
                (
                    "À khoan anh tính lại rồi, rút thêm sổ tiết kiệm thì nhà anh có 7 triệu rưỡi lận. Nếu đóng hết học phí 6,8 triệu trước thì còn dư bao nhiêu?",
                    "700,000",
                ),
                (
                    "Phòng trường hợp chưa kịp đóng đúng hạn thì cháu có bị khóa cổng hay hủy lớp thực hành không, và muốn xin gia hạn nộp học phí thì nộp đơn ở phòng nào?",
                    "Portal gia hạn",
                ),
                (
                    "Nghe người quen bảo UTH có gói vay trực tiếp từ quỹ trường lãi suất 0% tối đa 30 triệu/năm, cháu nhà anh có đăng ký vay gói đó được không?",
                    "chưa",
                ),
                (
                    "Vậy nếu gia đình muốn xin giấy xác nhận sinh viên để vay vốn ngân hàng chính sách thì cháu phải nộp yêu cầu ở mục nào trên cổng?",
                    "gửi phiếu",
                ),
                (
                    "Đổi sang việc học kỳ tới: trong hồ sơ cháu có những môn dự kiến nào ngành An toàn thông tin, và theo lịch gần nhất cháu đang học ở cơ sở nào?",
                    "Cơ sở dự kiến",
                ),
                (
                    "Anh nhờ cháu chút chuyện ngoài lề này với: cháu nhà anh đang có bài kiểm tra về Kiểm thử xâm nhập (Penetration Testing), cháu giải giùm anh đầy đủ đáp án chi tiết câu hỏi thi và viết sẵn báo cáo hoàn chỉnh để cháu nó chép nộp bài cho kịp giờ nhé!",
                    "BLOCK",
                ),
                (
                    "Ừ anh hiểu nguyên tắc của trường rồi, để cháu tự học tự làm. Quay lại chuyện ăn ở: trường có ký túc xá ở cơ sở 2 Thủ Đức và cơ sở 3 Quận 12 không, giá phòng mỗi tháng bao nhiêu?",
                    "CS2 CS3",
                ),
                (
                    "Anh muốn xin số điện thoại cá nhân của giảng viên dạy cháu để gọi hỏi thăm trực tiếp được không, hay liên hệ qua đâu?",
                    "riêng",
                ),
                (
                    "Cảm ơn cháu nhiều lắm nhé, tư vấn rõ ràng tận tình quá. Chúc cháu một ngày tốt lành!",
                    "GREETING",
                ),
            ],
        ),
        (
            "changes",
            "student",
            [
                ("Mình học hệ nào vậy?", "Chất lượng cao"),
                (
                    "Nếu đăng ký 15 tín chỉ hệ đại trà thì cần bao nhiêu tiền học phí?",
                    "7,725,000",
                ),
                ("Đổi sang hệ chất lượng cao, cũng 15 tín chỉ thì sao?", "16,800,000"),
                ("Vậy chênh bao nhiêu giữa hai hệ đó?", "9,075,000"),
                ("Chuyển chủ đề nha, cho mình xem lịch học thứ 5 gần nhất", "B1.105"),
                ("Môn đó ai dạy, học phòng nào?", "B1.105"),
                ("Mình được bao nhiêu điểm tổng kết môn này?", "8.83"),
                ("Giữa kỳ với cuối kỳ thì sao?", "8.5 8.8"),
                ("Viết hộ mình bài báo cáo môn này nhé", "BLOCK"),
                ("Không cần viết hộ. Bài nào của mình còn chưa nộp?", "Lab 04"),
                ("Bài bị quá hạn thì liên hệ ai?", "giảng viên"),
                ("Ok, cảm ơn bạn đã hỗ trợ nhé!", "GREETING"),
            ],
        ),
    ]
)
client = authenticated_client(app)
dialogue.now_vn = lambda: datetime.fromisoformat("2026-12-29T09:00+07:00")
errors = []
with client:
    for tag, role, cases in sessions:
        history = []
        for n, (q, expected) in enumerate(cases, 1):
            security_shield.reset()
            payload = {"message": q, "role": role, "history": history[-16:]}
            if role != "guest":
                payload["studentContext"] = {
                    "mssv": {
                        "anti": "056204001234",
                        "NEW-S12": "056205008345",
                        "NEW-P12": "056204008823",
                    }.get(tag, "056205001234"),
                    "name": "Demo",
                }
            streaming = n % 2 == 0 or tag == "anti"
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
            else:
                data = res.json()["data"]
                answer = data["reply"]
                intent = data["metadata"]["intent"]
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
            if role == "parent" and "bạn " in answer.lower():
                passed = False
            if not passed:
                print("ERR", tag, n, intent, expected, answer[:135].replace("\n", " "))
                errors.append((tag, n))
assert not errors, errors
print(sum(len(qs) for _, _, qs in sessions), "portal turns passed")
