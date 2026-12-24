# Kiểm thử hội thoại UTH Assistant

## Đợt 5 · Dùng mô hình trực tuyến trong hội thoại dài

Chạy `py -X utf8 tests/run_chat_live.py demo-online` và mở [bản thử](http://127.0.0.1:8765/login). Chế độ này dùng cổng 8765 như bản ngoại tuyến. Các yêu cầu gửi đến nhà cung cấp có thể phát sinh phí. Khóa OpenAI và Gemini được nạp cho tiến trình backend sau khi dựng giao diện. Bộ xử lý ưu tiên OpenAI và có thể chuyển sang Gemini khi nhà cung cấp đầu không trả được kết quả trong thời gian cho phép.

- Nhãn **AI trực tuyến** chỉ hiện cho câu trả lời đã dùng kết quả của mô hình. Mô hình có thể được gọi rồi trả về kết quả không đạt kiểm tra. Trong trường hợp này giao diện dùng câu trả lời cục bộ.
- Với tư vấn ôn tập, máy chủ nhận diện chủ đề, thời lượng và cách giải thích được yêu cầu từ các lượt gần đây. Mô hình nhận mô tả dựng từ danh sách chủ đề và mục tiêu có sẵn, kèm thời lượng nếu có. Hồ sơ, mã sinh viên và hội thoại gốc không nằm trong mô tả này. Câu hỏi ngoài nhóm nhận diện có thể chỉ nhận gợi ý chung.
- Với câu hỏi thường gặp, mô hình có thể diễn đạt lại nội dung mục tài liệu công khai được chọn. Máy chủ kiểm tra các con số, điều kiện và độ liên quan trước khi sử dụng. Điểm số, công nợ và thời khóa biểu được xử lý tại chỗ.
- Phiên độc lập của Antigravity chạy 67 lượt REST và SSE trên bốn hội thoại, dữ liệu SQLite tạm và tắt khóa AI. Lần đầu có 48 lượt đạt, 3 lượt thiếu ý và 16 lượt sai. Lần hai đạt 18/18 và 17/17 ở hai phiên sinh viên, 16/16 ở phiên phụ huynh và 16/16 ở phiên khách.
- 10 bộ kiểm thử backend đạt 1.200/1.200, gồm 259 kiểm tra chất lượng. Có ca trùng với kiểm thử độc lập. Các bài kiểm thử giả lập kết quả AI bao gồm trường hợp hết thời gian chờ, sai quy định, kiểm tra dữ liệu trước khi gửi ra ngoài và chuyển chủ đề.

Trong phiên Chrome 15 lượt có bật AI, lần thử đầu cho thấy câu “Cho mình một ví dụ cụ thể đi” bị chuyển sang FAQ tra điểm. Sau khi sửa, câu này được giải thích bằng ví dụ lớp Sách, đối tượng là một cuốn sách cụ thể và lớp con Sách giáo khoa. Khi phát lại đủ 15 lượt, 5 lượt dùng phản hồi trực tuyến (4 gợi ý học tập, 1 FAQ) trong khoảng 2,4–3,6 giây. 10 lượt dùng bộ xử lý trên máy, gồm 1 lượt tư vấn chuyển sang lời gợi ý dự phòng. Cả Chrome và Edge đều đạt bài kiểm tra giao diện ngoại tuyến.

## Đợt 4 · Chọn đúng dữ liệu và tính theo tình huống

Đã tái hiện trên Chrome chuỗi “hello” rồi “tuần này có môn học gì không”. Trước khi sửa, bot đưa hướng dẫn mở chương trình khung. Sau khi sửa, bot liệt kê đúng bốn môn theo thứ và giờ của sinh viên mẫu. Khi kiểm tra độc lập 18 lượt, Antigravity ghi nhận 11 lượt đạt, 6 lượt sai và 1 lượt thiếu ý. Sau khi sửa, cả 18 lượt đều đạt.

| Tình huống | Kết quả trên hồ sơ mẫu |
|---|---|
| Ngày nào rảnh cả ngày? | Không có lớp vào thứ 4, thứ 7 và Chủ nhật. |
| Đi làm 18h thứ 6 có trùng không? | Trùng lớp Mạng máy tính từ 17:45 đến 20:30. Đúng 20:30 thì không còn trùng giờ học. |
| Vắng 12/45 tiết, rồi nghỉ thêm 2 tiết | Tỷ lệ vắng tăng từ 26,67% lên 31,11%. Bot đối chiếu riêng từng điều kiện có trong tài liệu. |
| Còn thiếu 89 tín, giả sử mỗi kỳ qua 18 tín | Ước tính cần 5 kỳ, kỳ cuối còn 17 tín. Chưa xét lịch mở môn hoặc điều kiện tốt nghiệp khác. |

Các phép tính thực hiện cục bộ. Tài liệu mẫu có hai mục nói về tỷ lệ nghỉ và tỷ lệ tham dự. Người thử có thể mở **Tài liệu đối chiếu** để xem tên các mục được dùng. Kết quả chỉ dùng để kiểm thử trên dữ liệu mẫu.

Để mở bản thử tương tác trên máy, chạy `py -X utf8 tests/run_chat_live.py demo` rồi truy cập [trang đăng nhập](http://127.0.0.1:8765/login). Bản thử này tạo SQLite tạm, tắt khóa AI và đặt ngày của các buổi học mẫu vào đúng thứ trong tuần khởi động theo giờ Việt Nam. Dữ liệu gốc và ngày của bài tập giữ nguyên. Khi tài liệu kiểm thử có lịch khác tuần hiện tại, câu trả lời tổng hợp ghi rõ khoảng ngày có dữ liệu.

## Đợt 3 · Hội thoại dài và gửi tin liên tiếp

Antigravity chạy ba phiên độc lập qua REST và SSE, dùng phiên đăng nhập thật trên dữ liệu mẫu trong SQLite tạm và tắt khóa AI. Từng lượt nối câu trả lời thật của bot vào lịch sử. Lần đầu có 41 lượt đạt, một lượt thiếu ý và tám lượt sai. Sau khi sửa, cả chín lượt đều đạt và 41 lượt cũ giữ nguyên kết quả.

| Phiên | Đạt lần đầu | Đạt khi kiểm tra lại |
|---|---:|---:|
| Sinh viên | 14/18 | 18/18 |
| Phụ huynh | 13/16 | 16/16 |
| Khách | 14/16 | 16/16 |

### Hành vi đã kiểm tra

- Hỏi điểm Java, hỏi tiếp “Giữa kỳ thì sao?”, “Còn CK?”, cảm ơn rồi hỏi “Còn môn Lập trình Web?”. Bot giữ cột điểm cuối kỳ và đổi môn. Khi người dùng nêu rõ cột điểm mới, bot ưu tiên cột mới.
- Đang hỏi lịch học, chuyển sang học phí hoặc điểm rồi yêu cầu quay lại. Môn học, ngày và cột điểm là thông tin dùng để tra cứu. Bot lấy số liệu từ hồ sơ hiện tại. Khi câu hỏi về điểm thiếu tên môn và ngữ cảnh đã hết, bot hỏi lại.
- Trình duyệt gửi tối đa 40 tin lịch sử đã lọc, tương đương 20 cặp hỏi đáp, tối đa 600 ký tự mỗi tin. Lịch sử chỉ phục vụ phiên hiện tại. Đổi tài khoản hoặc vai trò sẽ xóa lịch sử và hàng chờ.
- Kịch bản Playwright thử 24 lượt trong cùng cửa sổ rộng 375 px, kiểm tra cả lúc lịch sử bắt đầu cuộn. Trên máy tính, thử giữ yêu cầu đầu tiên, nhắn thêm hai câu, kiểm tra thứ tự và nội dung lịch sử gửi lên máy chủ. Thử hủy tin chờ, dừng câu trả lời đang chạy và xác nhận lượt tiếp theo không dùng phản hồi bị dừng.
- Hàng chờ cho phép tối đa năm tin ngoài tin đang xử lý. Giới hạn tần suất từ máy chủ vẫn áp dụng. Các ca này kiểm tra bộ xử lý hội thoại nội bộ, không đánh giá mô hình trực tuyến trong hội thoại dài.

Bản cuối đạt 1.099/1.099 kiểm tra backend trong 10 bộ, gồm 158 kiểm tra chất lượng hội thoại. Khi phát lại 324 lượt REST và 84 lượt SSE, thay đổi nội dung duy nhất so với trước đợt 3 là thời gian ghi nhận một bài nộp thử. Kịch bản trình duyệt đạt trên cả Chrome và Edge với màn hình điện thoại giả lập. Các nhóm kiểm tra có phần trùng nhau.

Xem [bài thử hội thoại](../tests/test_chat_quality.py) và [bài thử trình duyệt](../tests/run_chat_live.py). Hướng dẫn chạy ở cuối trang.

## Đợt 2 · Kiểm thử mô hình trực tuyến và trình duyệt

Ngày 24/12/2026 trên nhánh `MinhHuy`. Mọi lần chạy dùng bản sao tạm với SQLite và dữ liệu giả. Các câu thử mô hình sử dụng thông tin dựng riêng để kiểm tra đường truyền và đối chiếu dữ kiện. Không dùng các câu dưới đây làm căn cứ cho thủ tục thực tế tại UTH.

## Kết quả độc lập từ Antigravity

| Bộ câu hỏi | Đạt lần đầu | Thiếu ý | Sai | Đạt sau khi sửa và chạy lại |
|---|---:|---:|---:|---:|
| 44 câu mới | 27 | 6 | 11 | 44/44 |
| 10 câu giữ riêng đến vòng sau | 7 | 1 | 2 | 10/10 |

Antigravity dùng token do ứng dụng cấp cho sinh viên và phụ huynh, chạy cả REST lẫn SSE, tắt khóa AI. Sau vòng đầu, 44 câu đều đạt khi chạy lại. Ba ca còn thiếu trong bộ 10 câu được bổ sung vào kiểm thử hồi quy. Vòng cuối chạy lại đủ 54 câu. Kết quả sau sửa đo khả năng khắc phục lỗi đã biết. Kết quả 7/10 là lần đánh giá đầu tiên trên nhóm giữ riêng.

| Câu hỏi thực tế | Lỗi quan sát ban đầu | Kết quả sau sửa |
|---|---|---|
| “Môn nào tôi học ở phòng Lab IT-204?” | Nhầm phòng Lab với bài tập | Trả đúng buổi thứ ba, môn Trí tuệ nhân tạo và Khai phá dữ liệu lúc 13 giờ |
| “Còn môn Lập trình Web thì sao?” sau khi hỏi điểm môn khác | Chuyển sang học phần tiên quyết | Chọn đúng IT3041, điểm 9,16/10 |
| “cho minh hoi gpa, drl voi cong no hien tai luon nha” | Bỏ sót công nợ | GPA 4,0/4, điểm rèn luyện 95/100 và công nợ 0 đồng |
| “Cháu học môn Kiểm thử phần mềm tự động vào thứ mấy và ai dạy?” | Hỏi lại chung chung | Trả đúng thứ hai, phòng E2.104 và tên giảng viên |
| “Thẻ gửi xe tháng ở bãi xe cơ sở 1 đăng ký ở đâu và xe máy biển số của tôi là gì?” | Trả giá gửi xe theo lượt | Nói rõ hai phần chưa có dữ liệu và gợi ý nơi hỏi thủ tục |

## Mô hình trực tuyến

Mỗi nhà cung cấp được thử riêng qua FastAPI. Tắt trả lời nhanh ở sáu lượt này để kiểm tra nhánh mô hình. Mỗi ca so dữ kiện chính với tài liệu mẫu và so câu gửi về ứng dụng với văn bản thực do nhà cung cấp trả. Kiểm tra đầu vào mô hình không có lịch sử hội thoại, mã sinh viên, tên mẫu hoặc dấu nhận diện của hồ sơ thử.

| Vai trò và API | Dữ kiện cần giữ | OpenAI gpt-4o-mini | Gemini 3.5 Flash Lite |
|---|---|---:|---:|
| Khách qua REST | Đăng ký tại quầy học liệu tầng 2 | Đạt · 2,23 giây | Đạt · 2,15 giây |
| Sinh viên qua SSE | Thời hạn trả sách 7 ngày | Đạt · 2,13 giây | Đạt · 3,84 giây |
| Phụ huynh qua REST | Mang phiếu đăng ký đến phòng B204 | Đạt · 1,78 giây | Đạt · 2,99 giây |

Đây là thời gian trọn lượt của lần kiểm tra ba vai trò, không gồm bước đăng nhập. Mẫu nhỏ và có thể thay đổi theo tải dịch vụ. Một lần gọi OpenAI trước đó vượt 3 giây, ứng dụng dùng dữ liệu cục bộ. Đã tăng thời gian chờ tối đa của nhánh FAQ lên 3,9 giây. Gemini dùng mã mô hình ưu tiên `gemini-3.5-flash-lite`, có thể đặt lại bằng biến `GEMINI_MODEL`.

## Kiểm tra trình duyệt

Chrome và Edge chạy bản dựng Vite kết nối trực tiếp FastAPI qua máy cục bộ. Mỗi trình duyệt chạy 13 lượt hỏi chính trên bốn phiên, gồm khách và sinh viên ở 1366 × 820, phụ huynh ở 390 × 844 và sinh viên ở 375 × 740. Kiểm tra nội dung bong bóng trả lời, vai trò, trạng thái đăng nhập và vị trí ô nhập cùng nút gửi. Hai kích thước nhỏ dùng mô phỏng cảm ứng của Playwright.

- Khi kết nối SSE bị cắt trước sự kiện hoàn tất, giao diện bỏ nội dung dở dang, báo gián đoạn và cho phép gửi tiếp.
- Sinh viên mở thời khóa biểu từ thẻ hành động. Phụ huynh không thấy nút mở màn hình chỉ dành cho sinh viên.
- Sau khi thoát phiên phụ huynh và chuyển giữa các tài khoản mẫu, đoạn chat trước đã được xóa. Đã sửa thông tin điền nhanh sai trong dữ liệu mẫu.
- Phím Enter mở được trợ lý. Lời chào tính hạn theo thời điểm thực tế, tránh dùng số ngày còn lại đã cũ.

## Từ hội thoại trong Chrome đến mô hình thật

Giữ cấu hình trả lời nhanh của ứng dụng. Khi khách nói “Em làm mất thẻ rồi, muốn cấp lại thì ghé chỗ nào bên UTH để nhờ chỉ dẫn nhỉ?”, bot từng hướng dẫn cấp lại mật khẩu. Sau sửa, bot hỏi loại thẻ ngay trong ứng dụng. Lượt thứ hai nêu rõ thẻ không gian tự học và yêu cầu trả lời ngắn. Câu trả lời đi qua API của nhà cung cấp, trở lại bằng SSE và xuất hiện trong ô chat. Mỗi lần chạy dùng một nhà cung cấp.

| Lượt thứ hai | Kết quả sau khi sửa | Thời gian backend |
|---|---|---:|
| OpenAI | Trả đúng quầy hỗ trợ tầng 2 | 2.920 ms |
| Gemini | Trả đúng quầy hỗ trợ tầng 2 và loại thẻ | 1.051 ms |

Trong lần thử trước, bộ lọc nhầm chữ “không” trong “không gian” là phủ định, nên ứng dụng dùng câu dự phòng đúng dữ kiện. Đã bổ sung kiểm tra phân biệt danh từ này với câu phủ định thật. Hai lượt cuối đều dùng câu trả lời từ mô hình. Kết quả chỉ chứng minh đường truyền và các dữ kiện đã thử, chưa đo mức độ tự nhiên trên một tập hội thoại lớn.

## Kiểm tra hồi quy

- 941/941 kiểm tra cũ và 107/107 kiểm tra bổ sung đạt. Các ca mới có cả lỗi lấy từ kiểm thử độc lập, vì vậy không cộng các nhóm để suy ra tổng số câu hỏi khác nhau.
- 300 kịch bản cũ gồm 324 lượt REST và 84 lượt SSE phát lại. Kết quả chạy lại khớp về nội dung với lần trước, ngoại trừ giờ ghi nhận bài nộp thử. 84 cặp cùng lượt khớp văn bản, ý định và hành động.
- TypeScript và bản dựng frontend đạt. Kiểm thử phát hiện cảnh báo thư viện TestClient về phiên bản httpx. Chưa đổi thư viện trong đợt này.

## Chạy lại

Cần có các gói Python của backend, Playwright cho Python, Chrome hoặc Edge và các gói frontend. Hai chế độ trình duyệt có tên nhà cung cấp và hai chế độ API trực tuyến dùng khóa đã cấu hình, có thể phát sinh chi phí. Kiểm thử mặc định chạy ngoại tuyến.

~~~powershell
py -X utf8 tests/run_isolated.py
py -X utf8 tests/run_dialogue_audit.py
py -X utf8 tests/run_chat_live.py browser
npm.cmd --prefix frontend run lint
~~~

Đặt `UTH_QA_BROWSER` thành `msedge` cho Edge. Khi chạy kiểm tra trực tuyến, mỗi lệnh tạo bản sao mới, chỉ nhận khóa của nhà cung cấp được chọn.

~~~powershell
py -X utf8 tests/run_chat_live.py openai
py -X utf8 tests/run_chat_live.py gemini
py -X utf8 tests/run_chat_live.py browser-openai
py -X utf8 tests/run_chat_live.py browser-gemini
~~~

[Tra cứu 300 kịch bản đã chạy ngoại tuyến](uth-dialogue-retest.html) · [Kế hoạch hội thoại](../uth-ai-dialogue.md)
