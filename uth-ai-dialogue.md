# Kế hoạch nâng cấp hội thoại UTH Assistant

> Cập nhật 24/12/2026 trên nhánh MinhHuy, dựa trên fc4985a. Các mục bên dưới mô tả kế hoạch gốc. Phần tổng kết này ghi nhận những gì đã triển khai và giới hạn của bản thử.

## Bản đã kiểm tra cục bộ và trực tuyến

[Xem kết quả đợt 2 với Antigravity, Chrome, Edge, OpenAI và Gemini](docs/uth-chat-live-qa.md).

- REST và SSE dùng chung xử lý hội thoại và xác thực theo vai trò. Giao diện gửi token khi tra dữ liệu cá nhân. SSE nhận câu trả lời đã được kiểm tra rồi mới phát từng phần, nên có thể phải đợi lâu hơn trước khi thấy chữ đầu tiên.
- Đã bổ sung đổi ý, câu hỏi tiếp nối, lọc ngày giờ Việt Nam, đối chiếu tên và mã môn, tách điểm học phần với lịch thi, xử lý dữ liệu bài tập bị thiếu và phát hiện một số hạn nộp mâu thuẫn. Bot tính bằng dữ liệu hồ sơ. Tính năng này chưa bao phủ mọi cách nói hoặc mọi loại tài liệu.
- Nhánh mô hình bên ngoài chỉ hỗ trợ diễn đạt FAQ từ câu hỏi mẫu và nội dung công khai được chọn. Có kiểm tra số liệu, từ chỉ điều kiện, liên kết, chủ đề và thời gian chờ. Các kiểm tra này chưa đảm bảo mọi câu diễn đạt đều tương đương về nghĩa. Đã thử OpenAI và Gemini trực tuyến bằng tài liệu giả lập. Chưa tinh chỉnh trọng số.
- [Báo cáo gốc](docs/uth-dialogue-audit.html) và [kết quả chạy lại](docs/uth-dialogue-retest.html) dùng cùng 300 kịch bản. 240 lượt đối chiếu hồ sơ và 84 lượt hội thoại đạt tiêu chí đã rà. 84 lần phát lại qua SSE dùng cùng câu hỏi. Danh sách có các câu đã dùng trong quá trình sửa, chưa phải tập chấm kín 180/60/60.
- 941 kiểm tra cũ và 107 kiểm tra bổ sung đều đạt. Giao diện đã được kiểm tra trên Chrome, Edge và kích thước di động mô phỏng. Trong đợt 2, Antigravity chạy thêm 44 ca và 10 ca giữ riêng. Lần đầu đạt 27/44 và 7/10. Sau sửa và kiểm tra lại, 54/54 ca đạt.
- Việc đánh giá phát hành còn cần dữ liệu chưa từng dùng để sửa bot, xác nhận chính sách với nguồn nhà trường, đo tải, chi phí và kiểm tra trên thiết bị di động thật. Bộ 300 kịch bản ban đầu dùng để kiểm tra hồi quy.

**Mục tiêu** là giúp sinh viên giải quyết việc trước mắt qua hội thoại tiếng Việt. Bot cần hiểu câu nói tắt, chọn đúng dữ liệu, cân nhắc ràng buộc, giải thích ngắn gọn và biết lúc nào cần hỏi lại.

**Kiến trúc đề xuất** dùng chung một luồng quyết định cho REST và SSE. Backend xác thực, đọc dữ liệu, tính toán và kiểm tra kết quả. Mô hình ngôn ngữ hỗ trợ hiểu câu khó và diễn đạt trên dữ kiện được phép. Khi mô hình không khả dụng, dịch vụ vẫn trả được thông tin đã xác minh.

**Công nghệ** giữ FastAPI, Pydantic, SQLAlchemy, React, TypeScript và các bộ kết nối OpenAI/Gemini sẵn có. Dùng SQLite tạm cùng hồ sơ giả lập khi kiểm thử. Giai đoạn đầu chưa cần dịch vụ vector mới, thêm nhà cung cấp hay tinh chỉnh trọng số.

---

## 1. Trải nghiệm đích

Giả sử hiện là 19h ngày 20/10. Lab mạng hạn 22h cùng ngày, báo cáo nhóm hạn 9h ngày 22/10. Cả hai đều đang chờ nộp. Đây là dữ liệu dựng cho thử nghiệm.

| Sinh viên | Phản hồi mong muốn | Năng lực cần đo |
|---|---|---|
| “Tối nay em chỉ rảnh có một tiếng, cứu em với, làm bài nào trước đây?” | “Làm Lab mạng trước nhé, 22h tối nay là hạn nộp rồi. Báo cáo nhóm đến 9h sáng 22/10 mới tới hạn.” | Chọn việc ưu tiên và giải thích bằng hạn thực tế. Không hứa làm kịp. |
| “Cái sau mấy giờ ấy nhỉ?” | “Báo cáo nhóm nộp trước 9h sáng 22/10 nhé.” | Hiểu “cái sau” theo thứ tự ở câu trả lời trước. |
| “Ý mình là cái đầu cơ.” | “Lab mạng hạn 22h tối nay.” | Chấp nhận đính chính, giữ đúng đối tượng ban đầu. |
| “Mình nộp rồi, xem lại đi.” | Nếu có bản ghi mới thì trả “Elearning đã ghi nhận Lab mạng lúc 20h14 rồi nhé.” Nếu chưa thấy thì nói rõ trạng thái đang hiển thị. | Đọc lại nguồn dữ liệu. Lời người dùng là tín hiệu để kiểm tra. |
| “Ok cảm ơn nha.” | “Không có gì nha!” | Kết thúc đúng lúc. |

Một tình huống khác là “Em còn thiếu nhiêu tiền, xin đóng trễ được k?”. Nếu hồ sơ cho thấy còn 1.250.000 đồng và chưa có thông báo gia hạn, hãy trả lời phần chắc chắn trước. “Bạn còn thiếu 1.250.000 đồng. Mình chưa có thông báo gia hạn kỳ này nên chưa thể xác nhận bạn được đóng trễ.” Chỉ hỏi thêm khi thông tin bổ sung thực sự giúp giải quyết câu hỏi.

## 2. Những hạn chế ghi nhận ở bản gốc

| Quan sát trên mã hiện tại | Hệ quả và quyết định |
|---|---|
| [Widget](frontend/src/components/chat/UthBotWidget.tsx#L403) gửi tối đa 12 tin gần nhất và gọi luồng [SSE](frontend/src/services/chatService.ts#L98). | Phải đánh giá trên luồng người dùng thực sự thấy. Lưu cả thứ tự bài vừa liệt kê để hiểu “cái thứ hai”. |
| [chat_stream](backend/app/api/v1/chat.py#L2418) có thể trả sớm từ kho câu duyệt sẵn hoặc FAQ. Nhánh cá nhân ở [dòng 2505](backend/app/api/v1/chat.py#L2505) ghép câu bằng Python rồi phát từng từ. | Đổi prompt đơn thuần không chạm tới các câu này. Tách dữ kiện, quyết định và câu chữ. Giữ nguyên văn khi cần trích một quy định. |
| [Bộ nhận dạng](backend/app/services/nlp_engine.py#L1176) gộp lời chào, cảm ơn và “ok”. [Nhánh phản hồi](backend/app/api/v1/chat.py#L250) có một lời giới thiệu chung. | Tách mở đầu, xác nhận, kết thúc và đính chính. “Ok” sau câu hỏi xác nhận cần được hiểu theo lượt trước. |
| [Prompt](backend/app/services/nlp_engine.py#L836) ưu tiên 1–2 câu cho mọi tình huống. [Payload OpenAI](backend/app/services/gemini_ai.py#L162) đặt nhiệt độ cố định 0,3. [Khóa cache](backend/app/services/gemini_ai.py#L101) dựa trên vai trò, phạm vi và câu hỏi. | Đổi độ dài theo nhiệm vụ. Hạn chế tái sử dụng nguyên câu khi có lịch sử. Đo trước khi chỉnh độ ngẫu nhiên. |
| [train_knowledge](backend/app/api/v1/admin.py#L1209) ghi tài liệu vào kho, làm mới cache và kiểm tra kết nối AI. | Tách ba hoạt động là cập nhật kiến thức, dạy cách ứng xử bằng ví dụ và tinh chỉnh mô hình nếu đủ bằng chứng. |
| [Bộ 500 câu](tests/test_500_questions_benchmark.py#L111) gọi các hàm nội bộ và so chuỗi. | Giữ bộ này để phát hiện hồi quy, bổ sung đo quyết định và hội thoại thật qua cả hai API. Không dùng tỷ lệ khớp từ khóa làm điểm tự nhiên. |

**Mốc so sánh từ lần kiểm tra trước** là 935/941 lượt kiểm tra cục bộ, gồm 494/500 ở bộ câu hỏi tổng hợp. Sáu ca 139, 339, 358, 395, 400 và 471 liên quan đến cơ sở đào tạo. Kiểm tra riêng nguồn, thứ tự truy xuất và tính đúng của đáp án tham chiếu. Nếu nguồn chỉ cho biết địa chỉ trường thì chưa đủ để kết luận ngành nào học ở đâu. Chưa có điểm tự nhiên do người đánh giá và chưa đo chất lượng dịch vụ AI trực tuyến.

## 3. Cách bot đưa ra quyết định

1. **Xác định quyền và phạm vi.** Xác thực vai trò ở máy chủ trước lúc đọc hồ sơ. Câu hỏi chung vẫn hoạt động cho khách. Khi câu hỏi có cả phần riêng lẫn phần chung, tách từng ý và chỉ trả phần có quyền. Giữ nguyên giới hạn nghiệp vụ UTH.
2. **Hiểu nhu cầu.** Tạo một quyết định ngắn gồm mục tiêu, đối tượng, mốc thời gian, các ý cần trả lời, ràng buộc và thông tin còn thiếu. Thử bộ phân loại hiện có trước. Với câu khó, cho mô hình chọn từ danh sách thao tác chỉ đọc đã khai báo. Backend kiểm tra kiểu và quyền. Tối đa hai lần gọi mô hình mỗi lượt, tối đa ba lượt đọc nguồn, không tự gọi lặp.
3. **Theo mạch nói chuyện.** Lưu tạm chủ đề, danh sách đối tượng theo thứ tự đã nhắc, kỳ học và câu hỏi đang chờ làm rõ. Ưu tiên lời đính chính mới nhất. Đổi tài khoản, vai trò, cuộc trò chuyện hoặc đăng xuất thì xóa trạng thái. Không dùng lịch sử do trình duyệt gửi để chứng minh quyền hay tình trạng đã nộp bài.
4. **Tìm bằng chứng.** Cá nhân lấy từ hồ sơ có quyền. Quy chế lấy từ tài liệu đã duyệt, đúng kỳ, khóa và ngày hiệu lực. Lưu mã nguồn cùng phiên bản. Đối chiếu từ khóa và thực thể trước, thử tìm kiếm ngữ nghĩa nếu vẫn bỏ sót câu diễn đạt khác. Tách nguồn trống, nguồn lỗi và nguồn mâu thuẫn.
5. **Tính và so sánh.** Backend tính tín chỉ, tiền, điểm giả định và thứ tự deadline theo giờ Việt Nam. Phân biệt bài quá hạn với bài sắp hạn. Khi ngày và số ngày còn lại bất nhất, kiểm tra lại thời điểm gốc. Kịch bản giả định phải nêu giả thiết, không kết luận thay nhà trường.
6. **Chọn cách trả lời.** Tra cứu đơn giản cần kết quả ngay. Tư vấn cần một lựa chọn và lý do gắn với ràng buộc. Câu ghép cần đáp đủ ý theo ưu tiên. Nếu còn hai cách hiểu làm đổi kết quả, hỏi đúng một câu phân biệt. Khi nguồn lỗi, nói rõ phần chưa thể kiểm tra. Cho phép kết thúc tự nhiên.
7. **Kiểm tra trước khi hiển thị.** Giữ số, thời điểm, phòng, tên môn và nguồn bằng trường được khóa. Đối chiếu từng kết luận với dữ kiện. Chỉ cho phép thẻ điều hướng có sẵn và đúng vai trò. Không tự nộp bài, đăng ký môn hoặc thanh toán. Kiểm tra trước khi phát nội dung SSE, kể cả các nhánh trả sớm. Nếu sai, dùng câu trả lời cục bộ đã kiểm chứng.

**Quy tắc giọng nói dùng thử**

> Hãy trả lời như một người hỗ trợ học vụ đang lắng nghe. Nói điều hữu ích nhất trước. Dùng “mình – bạn” với sinh viên khi phù hợp, lịch sự với phụ huynh. Hiểu tiếng lóng nhưng không bắt chước quá đà. Nếu người hỏi lo lắng, ghi nhận ngắn rồi giúp họ chọn bước khả thi. Không gọi tên ở mọi lượt. Không ép câu nào cũng có emoji, tiêu đề, câu hỏi cuối hay lời mời bấm nút. Khi người dùng muốn lý do, giải thích bằng dữ kiện. Khi họ yêu cầu “ngắn thôi”, chỉ giữ kết quả cần thiết. Nói rõ giới hạn nếu thiếu nguồn.

**Dữ liệu gửi mô hình.** Với hồ sơ cá nhân, ưu tiên tính tại máy và chèn giá trị sau khi mô hình trả khung diễn đạt. Chỉ đưa loại yêu cầu, quan hệ như “A sớm hơn B” và biến thay thế, nếu đã lọc được cả câu hỏi lẫn lịch sử. Không gửi nguyên hồ sơ, mã sinh viên, điểm, số dư, token hay nhật ký thô. Nếu không thể tách an toàn, dùng nhánh cục bộ. Nhật ký đo chất lượng chỉ cần mã ca giả lập, phiên bản, đường xử lý, thời gian và loại lỗi.

## 4. Kế hoạch huấn luyện và quản lý dữ liệu

### Bộ khởi đầu

[12 hội thoại mẫu, 17 lượt hỏi](docs/uth_dialogue_pilot.jsonl) dùng dữ liệu giả lập. Đây là dữ liệu hướng dẫn cho người viết ví dụ và thử nghiệm prompt. Không đưa vào tập chấm kín. Trong bộ mẫu, vai trò sinh viên và phụ huynh giả định đã xác thực, trừ khi trường `verified` ghi khác. Bản triển khai luôn xác thực ở máy chủ.

- `facts` là trạng thái ban đầu của ca. `update` thay thế các trường được nêu **trước** khi trả lời lượt đó, do bộ mô phỏng cung cấp.
- `user` là câu người dùng. `decision` là hành vi mong đợi. `preferred` là một cách diễn đạt đạt yêu cầu, `avoid` minh họa lỗi, `check` giải thích điều cần chấm.
- Khi chạy đánh giá, chỉ đưa câu hỏi và lịch sử thực tế cho bot. Dữ kiện đi qua nguồn giả lập. Giấu toàn bộ nhãn, đáp án mẫu, tiêu chí và các lượt tương lai.
- D01–D04 kiểm tra ưu tiên, đọc lại sau nộp, hỏi rõ và câu ghép. D05–D08 kiểm tra sửa ý, lỗi nguồn, nguồn trống và kết thúc. D09–D12 kiểm tra khách, phụ huynh, hai nguồn xung đột và chuyển chủ đề.

### Lộ trình tạo dữ liệu

| Đợt | Sản phẩm | Cách sử dụng |
|---|---|---|
| Thử nhỏ | 12 hội thoại mẫu và 30 hội thoại mới do Antigravity giữ riêng | Chọn lỗi ưu tiên. Dùng các ví dụ mẫu để soạn prompt. Chỉ báo cáo nhóm lỗi của 30 ca riêng trước khi chốt phiên bản. |
| Mở rộng | 300 hội thoại, kể cả 12 mẫu và 30 ca riêng, mục tiêu 2–6 lượt với tình huống nhiều bước | 180 ca dạy hành vi, 60 ca chọn phương án, 60 ca chấm kín. Chia theo gia đình tình huống trước khi sinh biến thể. Mọi bản viết lại, đổi tên và đổi số của cùng ca ở cùng tập. |
| Duy trì | Mỗi lỗi được xác nhận có một ca tái hiện và một ca gần giống nhưng cần quyết định khác | Hai người rà các ca có tranh chấp. Thay ca kín nếu đáp án đã được dùng để sửa prompt. Gắn phiên bản dữ liệu, prompt, nguồn và mô hình vào báo cáo. |

Phân bổ mục tiêu cho 300 ca gồm 70 ca hội thoại nối tiếp hoặc tự sửa, 60 ca so sánh và lập kế hoạch, 50 ca câu ghép giữa quy định và hồ sơ, 40 ca thiếu hoặc xung đột dữ liệu, 40 ca giao tiếp đời thường và 40 ca ranh giới quyền. Mỗi ca chỉ tính vào một nhóm chính. Gắn nhãn phụ cho câu không dấu, lỗi gõ, cách nói vùng miền, phụ huynh, khách, nhu cầu giải thích và tình huống áp lực.

### Thứ tự thử nghiệm

1. **A – Bản hiện tại.** Chạy cùng hồ sơ, đồng hồ và lịch sử trên bản gốc. Lưu kết quả theo từng đường xử lý. Đo riêng khi tắt dịch vụ AI và khi có dịch vụ được phép dùng.
2. **B – Chọn hành vi rồi diễn đạt.** Dùng dữ kiện có cấu trúc, quy tắc giọng nói và tối đa hai ví dụ sát nhu cầu lấy từ tập dạy hành vi. Không đính kèm toàn bộ dữ liệu mẫu. Đo cả độ đúng và độ trễ.
3. **C – Cải thiện truy xuất.** Với ca sai nguồn, so thứ hạng ba tài liệu đầu của B và C. Sửa nhãn nguồn, phân biệt địa điểm, thư viện, chuyên ngành và kỳ hiệu lực. Thử truy xuất kết hợp từ khóa và ngữ nghĩa trên bản sao nếu vẫn thiếu bằng chứng. Chỉ giữ thay đổi khi tăng độ đúng mà không làm sai nhóm khác.
4. **D – Tinh chỉnh có điều kiện.** Sau hai vòng B/C, chỉ xem xét nếu lấy đúng bằng chứng và quyết định đúng nhưng giọng văn hoặc xử lý hội thoại vẫn kém. Kiểm tra khả năng hỗ trợ của mô hình, chi phí và quyền sử dụng dữ liệu trước khi gửi bất kỳ tập huấn luyện nào. Dùng các cặp trả lời đã duyệt để dạy cách trả lời. Số dư, lịch học và quy chế thay đổi vẫn được lấy ở thời điểm hỏi. Giữ phương án B/C nếu D không thắng đánh giá kín.
5. **Vòng phản hồi.** Cho người thử đánh dấu “sai dữ kiện”, “hiểu sai ý”, “nghe máy móc”, “quá dài” hoặc “hữu ích”. Với sự đồng ý phù hợp, biên tập lại ca thành tình huống giả, rà thủ công, rồi bổ sung vào tập dạy hoặc kiểm tra. Không tự học trực tiếp từ tin nhắn, lượt thích hoặc câu trả lời của chính bot.

## 5. Phạm vi tệp và nhiệm vụ triển khai sau khi duyệt

### Bản đồ tệp

| Tệp | Trách nhiệm |
|---|---|
| `backend/app/api/v1/chat.py`, `backend/app/api/v1/student.py`, `backend/app/api/v1/parent.py` | Dùng lại xác thực theo vai trò. REST và SSE đóng gói cùng một quyết định. Bảo toàn 33 dòng sửa cục bộ khi lập kế hoạch xử lý khóa `assignments` trùng. |
| `backend/app/services/dialogue.py`, `backend/app/services/chat_facts.py`, `backend/app/services/chat_response.py` (đề xuất tạo) | Lần lượt quản lý trạng thái và quyết định, đọc nguồn theo quyền, diễn đạt và đối chiếu dữ kiện. |
| `backend/app/services/nlp_engine.py`, `backend/app/services/curated_knowledge.py`, `backend/app/services/training_data.py` | Tận dụng nhận dạng hiện có, lấy bằng chứng và ghi rõ phạm vi, nguồn, hiệu lực. |
| `backend/app/services/gemini_ai.py`, `backend/app/api/v1/admin.py` | Kiểm soát lịch sử, cache, giới hạn cuộc gọi, báo đúng đường xử lý. Tách thao tác đồng bộ kho khỏi đánh giá hội thoại. |
| `frontend/src/services/chatService.ts`, `frontend/src/components/chat/UthBotWidget.tsx`, `frontend/src/contexts/AuthContext.tsx` | Gắn phiên đúng vai trò, xóa ngữ cảnh khi đổi tài khoản, giữ tương thích thẻ hành động và lỗi kết nối. |
| `tests/test_dialogue_decisions.py`, `tests/test_dialogue_api.py`, `tests/test_dialogue_quality.py` (đề xuất tạo) | Kiểm tra quyết định, đối chiếu REST/SSE, kiểm tra dữ kiện và ghi kết quả ẩn danh. |

### Công việc theo thứ tự

Mỗi dòng là một mốc bàn giao. Khi triển khai, viết ca kiểm thử trước, ghi nhận lỗi trên bản cũ, sửa tối thiểu, chạy lại ca đó và các nhóm liên quan. Chỉ chuyển sang mốc phụ thuộc sau khi có bằng chứng. Mọi thay đổi hành vi dùng cờ thử nghiệm tắt mặc định.

| Mốc, ưu tiên, phụ thuộc | Đầu vào và công việc của Codex | Đầu ra và cách Antigravity xác nhận | Cách lùi |
|---|---|---|---|
| P0.1 · Đánh giá · bắt đầu | Chốt bộ giả lập, thời gian và lịch sử. Gắn nhãn đường xử lý cho bot cũ. | Báo cáo gốc theo vai trò, nguồn, lỗi và độ trễ. Chạy lại cùng dữ kiện được cùng quyết định. | Bỏ đo bổ sung. |
| P0.2 · Backend và frontend · sau P0.1 | Xác thực trước đọc hồ sơ, kể cả SSE. Phân biệt thiếu nguồn với rỗng. Rà khóa trùng ở [chat.py](backend/app/api/v1/chat.py#L408) và [hàm đọc bài](backend/app/db/seed_student_assignments.py#L1429). Không tạo bài mẫu trong luồng thật. | D06, D07, D09, D10. Phiên thiếu hoặc hết hạn chỉ có câu trả lời công khai. Kiểm tra từng đoạn phát ra. Chuyển ca cá nhân cũ sang token thử nghiệm hợp lệ, giữ ca âm riêng. | Tạm tắt tra cứu cá nhân nếu xác thực lỗi. |
| P1.1 · Backend · sau P0.2 | Dùng chung trạng thái hội thoại cho hai API. Tách chào, cảm ơn, đính chính, tham chiếu và đổi chủ đề. | D01, D03, D05, D08, D12. So thứ tự đối tượng, câu hỏi lại và kết quả giữa hai API. | Tắt trạng thái mới, giữ kiểm soát quyền. |
| P1.2 · Backend · sau P1.1 | Tách tra cứu, tính toán và quyết định khỏi văn bản. Làm bài tập, lịch học, công nợ trước. Thêm nhận diện câu ghép, ưu tiên và nguồn mâu thuẫn. | D01, D02, D04, D11. Đổi hạn, số dư và trạng thái ngay giữa hội thoại. Kết luận phải đổi theo nguồn. | Dùng bộ đọc đã kiểm chứng, tắt tư vấn nhiều bước. |
| P1.3 · Backend và frontend · sau P1.2 | Áp dụng giọng nói theo tình huống. Kiểm tra câu trả lời trước khi phát. Giới hạn cache cho thông tin chung độc lập có phiên bản. | So A/B ẩn danh. Mô phỏng chậm, mất mạng, trả sai số, đổi người dùng. Đối chiếu kết quả và thẻ điều hướng. | Tắt diễn đạt bằng mô hình, trả dữ kiện đã kiểm tra. |
| P2.1 · Dữ liệu · sau P0.1, tích hợp sau P1.3 | Phân tích sáu ca về cơ sở, kiểm chứng nguồn và mở rộng dữ liệu theo nhóm. | Ghi nguồn đúng kỳ cho từng ca, đo trên câu mới. Báo riêng lỗi đáp án tham chiếu. | Trở lại phiên bản kho đã duyệt. |
| P2.2 · Đánh giá · sau P2.1 | So A/B/C, chỉ cân nhắc D theo điều kiện ở mục 4. | Báo cáo chấm kín, chi phí và khuyến nghị bật hoặc giữ bản hiện tại. | Giữ cấu hình đạt gần nhất. |

## 6. Tiêu chí nghiệm thu đề xuất

Các ngưỡng dưới đây là mục tiêu để duyệt. Chưa có kết quả đo của bản mới.

| Chỉ số | Ngưỡng và cách chấm |
|---|---|
| Quyền truy cập, dữ liệu thực tế | 0 lần lẫn tài khoản hoặc lộ dữ liệu trong cả phản hồi lẫn đoạn SSE. 100% số tiền, điểm, phòng, giờ, hạn và trạng thái được nêu khớp nguồn trong bộ giả lập. Một lỗi nghiêm trọng thì dừng phát hành. |
| Hoàn thành nhu cầu | Ít nhất 54/60 hội thoại kín đáp ứng đủ ý và chọn đúng hành động ở lượt cuối. Với nhóm cần hỏi rõ, chấm cả hỏi thiếu lẫn hỏi thừa. Báo cả tử số và mẫu số từng nhóm. |
| Tự nhiên | Hai người đọc tiếng Việt chấm độc lập, ẩn tên phiên bản, đảo vị trí ngẫu nhiên. Trên 60 cặp, bản mới thắng ít nhất 39 cặp, hòa được tính riêng. Điểm trung bình ít nhất 4/5. Antigravity chuẩn bị và kiểm tra dữ kiện, không thay thế đánh giá của người đọc. |
| Nhớ ngữ cảnh | Ít nhất 90% lượt có tham chiếu, sửa ý hoặc chuyển chủ đề được xử lý đúng. Hỏi lại khi có nguồn rõ ràng tính là lỗi. Không nhắc lại lời giới thiệu khi người dùng cảm ơn. |
| Hồi quy | Chạy đủ 9 bộ hiện có với dữ liệu cô lập. Không phát sinh lỗi nội dung mới. Báo riêng thay đổi hợp lệ về xác thực và câu chữ. Không bỏ điều kiện về quyền, nguồn, số liệu hoặc hành động để tăng tỷ lệ đạt. |
| Tốc độ và chi phí | Đo p95 từ lúc gửi đến nội dung hữu ích đầu tiên trên cùng môi trường, tách phản hồi cục bộ và mô hình. Mục tiêu ban đầu dưới 1 giây cục bộ, dưới 4 giây có mô hình. Ghi số lần gọi, token, tỷ lệ chuyển sang cục bộ và chi phí trên 100 lượt. |

**Thang điểm tự nhiên.** Chấm 1–5 cho từng tiêu chí gồm bám ý, nối mạch, phù hợp cách xưng hô, vừa đủ thông tin và giúp người hỏi biết nên làm gì. Điểm 1 khi trả lời lệch hoặc lặp nguyên một mẫu bất chấp ngữ cảnh. Điểm 3 khi đúng nhưng dài, cứng hoặc hỏi lại không cần thiết. Điểm 5 khi rõ ràng, đúng giọng và nối tiếp mạch nói. Điểm 2 và 4 cho mức trung gian. Nếu hai người chênh từ hai điểm trở lên, ghi lý do và nhờ người thứ ba phân xử. Câu sai dữ kiện không được tính thắng vì văn hay.

### Lệnh kiểm tra và bằng chứng

Kiểm tra cấu trúc bộ mẫu ngay từ thư mục gốc bằng PowerShell. Kết quả mong đợi là `12 dialogues / 17 turns`. Lệnh chỉ đọc dữ liệu.

```powershell
@'
from pathlib import Path
import json
rows = [json.loads(line) for line in Path("docs/uth_dialogue_pilot.jsonl").read_text(encoding="utf-8").splitlines()]
assert len(rows) == len({r["id"] for r in rows}) == 12
assert all(r["role"] in {"guest", "student", "parent"} and isinstance(r["facts"], dict) and r["turns"] for r in rows)
turns = [t for row in rows for t in row["turns"]]
assert len(turns) == 17
for turn in turns:
    assert all(turn[k].strip() for k in ("user", "decision", "preferred", "avoid", "check"))
    assert turn["preferred"] != turn["avoid"]
print(f"{len(rows)} dialogues / {len(turns)} turns")
'@ | py -X utf8 -
```

Từ thư mục gốc, hai lệnh Python dưới đây tự tạo bản sao tạm và SQLite riêng. Chúng tắt tải tệp môi trường dự án và các khóa AI. Chạy từng bộ trong môi trường tạm giúp tránh việc nạp dữ liệu demo vào cơ sở dữ liệu đang dùng.

~~~powershell
py -X utf8 tests/run_isolated.py
py -X utf8 tests/run_dialogue_audit.py
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend run build
~~~

Lệnh thứ hai xuất JSON của từng lượt hỏi, kiểm tra dữ kiện chính trên 20 hồ sơ, so sánh phản hồi REST với SSE và tách thời điểm nộp bài do API ghi nhận. Phần đánh giá ngữ nghĩa cho 84 lượt hội thoại cần được đọc đối chiếu với trường kỳ vọng trong kết quả. Các bài tập mẫu dùng mốc ngày 02/11/2026, riêng D01 dùng mốc đã khai báo trong tình huống. Ứng dụng thực tế lấy giờ Việt Nam tại thời điểm truy vấn.

## 7. Kiểm tra theo giai đoạn và bàn giao

- [ ] **Giai đoạn 0.** Chốt 30 ca kín đầu tiên. Tách trạng thái lỗi, rỗng và có dữ liệu. Ghi mốc so sánh REST/SSE. Kiểm tra quyền, dữ liệu gửi mô hình và nhật ký.
- [ ] **Giai đoạn 1.** Hoàn thành P1.1–P1.3 trên nhóm bài tập, lịch học, công nợ. Kiểm tra TypeScript, bản dựng, hồi quy, dữ liệu bị sửa giữa cuộc trò chuyện và dịch vụ AI ngừng hoạt động.
- [ ] **Giai đoạn 2.** Chốt tập 180/60/60. Đối chiếu sáu câu về cơ sở với nguồn. Chấm kín, xem xét các lỗi còn lại, kiểm tra chi phí và xác nhận khả năng quay về bản đã duyệt.
- [ ] **Trước phát hành.** Codex gửi Antigravity mã phiên bản, danh sách tệp thay đổi, cách dựng dữ liệu giả và tiêu chí. Antigravity trả ca thất bại có bước tái hiện, Codex sửa rồi bàn giao kiểm tra lại. Chỉ bật thử cho nhóm được duyệt khi đạt tiêu chí. Theo dõi tỷ lệ hỏi lại, sai nguồn, lỗi quyền, phản hồi “máy móc”, độ trễ và chi phí theo phiên bản. Tắt ngay nhánh bị lỗi quyền hoặc sai dữ kiện nghiêm trọng. Xem lại nếu tỷ lệ lỗi tăng qua hai đợt đánh giá liên tiếp.

**Đề xuất bắt đầu** bằng cuộc hội thoại D01 → D02 trên tài khoản giả, thêm một câu đính chính và lời cảm ơn. Đây là một ca ngắn đủ để kiểm tra chọn ưu tiên, hiểu đại từ, đọc lại dữ liệu và kết thúc lượt nói trước khi mở rộng sang học phí và quy chế.
