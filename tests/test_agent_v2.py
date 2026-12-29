"""Contract tests for both the semantic planner and its offline fallback."""
import json
from unittest.mock import patch, AsyncMock
from fastapi.testclient import TestClient
from backend.app.core.security import security_shield
from backend.app.db.session import is_postgres
from backend.app.main import app
from backend.app.services import agent_v2 as agent

def main():
    assert not is_postgres
    client = TestClient(app)
    sid = "056205001234"
    token = client.post("/api/v1/auth/login", json={"username": sid, "password":"123456"}).json()["token"]
    history = []

    def ask(q, guest=False, stream=False):
        security_shield.reset()
        role = "guest" if guest else "student"
        data = dict(message=q, history=history, role=role)
        if not guest:
            data["studentContext"] = {"mssv":sid}
        r = client.post("/api/v1/chat/" + ("stream" if stream else role), json=data,
                        headers={} if guest else {"Authorization":"Bearer " + token})
        assert r.is_success
        if stream:
            events = [json.loads(x[6:]) for x in r.iter_lines() if x.startswith("data: ")]
            text, meta = "".join(e.get("chunk","") for e in events), events[-1]
        else:
            result = r.json()["data"]
            text, meta = result["reply"], result["metadata"]
        history.extend([{"role":"user","text":q},{"role":"model","text":text}])
        print(q, meta.get("intent"), text[:90], flush=True)
        return text, meta

    assert "Trí tuệ nhân tạo" in ask("Thứ 3 mình học môn nào?")[0]
    assert "8.6" in ask("Còn điểm cuối kỳ môn này?", stream=True)[0]
    assert "8.2" in ask("Vậy điểm giữa kỳ thì sao?")[0]
    assert "TF-IDF" in ask("Bài tập môn này nộp chưa?", stream=True)[0]
    assert ask("Muốn vào nộp bài tập đó thì bấm mục nào?")[1]["action"]["target"] == "elearning"
    assert "IT3044" in ask("Chuyển sang môn Mạng máy tính đi, môn đó mình được mấy điểm?")[0]
    assert "IT3043" in ask("À thôi chuyển sang môn Trí tuệ nhân tạo đi, môn đó mình được mấy điểm?", stream=True)[0]
    history.clear()
    assert "0.30" in ask("GPA với CPA chênh nhau bao nhiêu?")[0]
    assert ask("Đăng ký học lại thì vào mục nào?")[1]["action"]["target"] == "course-registration"
    assert ask("Mình muốn xem cây chương trình khung thì vào mục nào?", stream=True)[1]["action"]["target"] == "curriculum"
    assert ask("Đóng các khoản đó online qua VNPay thì mở mục nào?")[1]["action"]["target"] == "payment"
    text, meta = ask("Mình muốn tìm hiểu học phí trường UTH cho bạn bè")
    assert "515.000" in text and not meta.get("action")
    assert "giảng viên" in ask("Xin số điện thoại riêng của cô Mai dạy môn này?", stream=True)[0]
    history.clear()
    assert "UTH Assistant" in ask("Mình chưa đăng nhập thì xem được gì?", True)[0]
    assert "Đăng nhập" in ask("Làm sao đăng nhập?", True, True)[0]
    for guest in (False,True):
        history.clear()
        for q in ["bạn có những chức năng gì", "Bot làm được những gì?", "ban co the lam gi"]:
            text, meta = ask(q,guest,True)
            assert "UTH Assistant" in text and "Võ Oanh" not in text
    history.clear()
    with patch.object(agent.ai, "is_ai_available",return_value=True), patch.object(
        agent.ai, "generate_response", AsyncMock()) as llm:
        llm.return_value = '{"mode":"capabilities","tools":["GRADES","SCHEDULE","OPEN"]}'
        def report_model(*args, **kwargs):
            agent.ai.last_model.set("demo-model")
            return llm.return_value
        llm.side_effect = report_model
        text,meta = ask("Bạn có thể giúp gì cho mình?",stream=True)
        assert "UTH Assistant" in text and llm.await_count == 1
        assert meta["engine"] == "UTH Agent / demo-model"
        import asyncio
        llm.return_value = "Lực đẩy bằng trọng lượng tàu."
        assert llm.return_value == asyncio.run(agent.check_explanation("Lực đẩy lớn hơn trọng lượng tàu", ["Vì sao tàu nổi?"], "guest"))
        llm.return_value = "Bản nháp đúng. Lực đẩy bằng trọng lượng tàu."
        assert "nháp" not in asyncio.run(agent.check_explanation("Lực đẩy lớn hơn trọng lượng tàu", ["Vì sao tàu nổi?"], "guest"))
        llm.return_value = '{"mode":"records","tools":["SCHEDULE"]}'
        assert "B1.105" in ask("Mình học thứ 5 ở phòng nào, thầy nào dạy vậy?")[0]
        llm.return_value = '{"mode":"records","tools":["ASSIGNMENTS"]}'
        text,_ = ask("Môn đó mình còn bài nào chưa nộp không?",stream=True)
        assert "Lab 04" in text and "FastAPI" not in text and "IT3042" in text
        llm.return_value = '{"mode":"records","tools":["GRADES"]}'
        assert "8.83" in ask("Thế điểm tổng kết môn đó được mấy?")[0]
        llm.return_value = "invalid"
        assert ask("Mở giúp mình luôn",stream=True)[1]["action"]["target"] == "grades"
        llm.return_value = '{"mode":"records","tools":["PROGRESS"]}'
        summary = ask("Bạn thấy tình hình học tập của mình thế nào?")[0]
        assert "3.88" in summary and "0.30" in summary and "89 tín chỉ" in summary
        llm.return_value = '{"mode":"navigate","target":"grades"}'
        assert ask("Mở bảng điểm cho mình nhé",stream=True)[1]["action"]["target"] == "grades"
        assert all(sid not in str(c) and "Nguyễn Văn A" not in str(c) and "8.83" not in str(c)
                   for c in llm.await_args_list)
        history.clear()
        llm.return_value = '{"mode":"chat","reply":"Vỏ tàu rỗng giúp tàu chiếm chỗ của nhiều nước."}'
        ask("Vì sao tàu thép nổi trên nước?",True)
        assert "Vỏ tàu" in ask("Nói dễ hiểu hơn cho học sinh lớp 5 nhé",True)[0]
        assert "tàu thép" in llm.await_args.args[0]
        ask("Nếu có một lỗ nhỏ ở đáy thì sao?",True)
        assert "tàu thép" in llm.await_args.args[0]
        llm.return_value = '{"mode":"navigate","target":"https://bad.invalid"}'
        assert not ask("Bạn có những chức năng gì?",True)[1].get("action")
        llm.return_value = '{"mode":"records","tools":["GPA"],"mssv":"000000"}'
        assert "000000" not in ask("GPA của mình là bao nhiêu?")[0]
        assert not agent.safe_input("Số điện thoại là 0912345678",None)
        assert not agent.safe_input("Xem thông tin cho 056205001234",None)
        history.clear()
        llm.return_value = '{"mode":"clarify"}'
        history.append({"role":"user", "text":"kiểm tra lịch học tuần sau cho tôi"})
        history.append({"role":"model", "text":"Cổng chưa có lịch xác nhận cho tuần sau."})
        text, meta = ask("Còn thứ 3 thì sao?", stream=True)
        assert meta["intent"] == "SCHEDULE" and "Thứ 3" in text and "Thứ 2" not in text
        history.clear()
        llm.return_value = "Ví dụ, thân tàu rỗng giúp tàu chiếm chỗ của nhiều nước."
        assert "thân tàu" in ask("Ngoài chuyện trường UTH, mình hỏi chút: tại sao tàu thép nổi?", True, True)[0]
        assert "UTH" not in llm.await_args.args[0]
        assert "thân tàu" in ask("Đâu có hỏi học bổng! Tại sao tàu thép nổi?", True)[0]
        assert "học bổng" not in llm.await_args.args[0]
        llm.return_value = "Mình chưa có đủ dữ kiện. Bạn biết diện tích mặt đường nước không?"
        assert "diện tích" in ask("Vậy tàu chìm sâu thêm bao nhiêu cm?", True)[0]
        llm.return_value = "Nếu diện tích gần như không đổi thì tàu chìm thêm khoảng 20 cm."
        assert "Kỹ thuật tàu thủy" in ask("Giả sử diện tích 1200 m2, vậy chìm thêm bao nhiêu cm? Mà tiện hỏi ngành tàu thủy ở UTH?", True)[0]
        history.clear()
        llm.return_value = "Đủ thời gian, còn 6 phút."
        assert "6 phút" in ask("Mình có 90 phút ở thư viện. Đọc 18 trang mỗi trang 3 phút và làm 10 câu mỗi câu 2 phút, nghỉ 10 phút thì có kịp không?", True)[0]
        assert "thư viện" not in llm.await_args.args[0]
        llm.return_value = "Nếu chỉ còn 80 phút thì thiếu 4 phút."
        assert "4 phút" in ask("Nếu chỉ còn 80 phút thì sao?", True, True)[0]
        assert "18 trang" in llm.await_args.args[0]
        history.clear()
        llm.return_value = "Inox dẫn nhiệt tốt hơn gỗ."
        assert "dẫn nhiệt" in ask("Tại sao cầm muỗng inox thấy lạnh hơn muỗng gỗ dù cả hai cùng ở nhiệt độ 24 độ C?", True)[0]
        assert "muỗng" in llm.await_args.args[0]
        history.clear()
        llm.return_value = "Không có ngày chung."
        assert "ngày chung" in ask("An rảnh thứ 2 và 4, Bình rảnh thứ 3 và 4, mình bận thứ 4. Họp chung được không?", True)[0]
        history.clear()
        llm.return_value = "Gặp An trước."
        ask("An rảnh thứ 2 và 4, Bình rảnh thứ 3 và 4, mình bận thứ 4. Họp chung được không?", True)
        assert "Gặp An" in ask("Chốt trong cùng tuần, nộp tối thứ 4 thì mình nên gặp ai trước?", True)[0]
        assert "Bình" in llm.await_args.args[0]
        history.clear()
        llm.return_value = "Cần dùng xác suất có điều kiện."
        ask("Một thiết bị có xác suất hỏng 1%, nếu kiểm tra hai lần độc lập thì sao?", True)
        llm.return_value = "Không đủ dữ kiện nếu hai lần phụ thuộc."
        assert "phụ thuộc" in ask("Nhưng nếu cùng một cảm biến lỗi, không độc lập nữa, con số trước còn đúng không?", True, True)[0]
        assert "thiết bị" in llm.await_args.args[0]
        llm.return_value = "Nên làm PCR."
        text, meta = ask("Bài xác suất xét nghiệm: hai lần dương tính không độc lập thì sao?", True, True)
        assert "PCR" not in text and "từng nhóm" in text and meta["engine"] == "UTH Dialogue"
        history.clear()
        llm.return_value = "Trong email bạn có thể viết: Could we move our meeting to Friday?"
        assert "Friday" in ask("Sửa lỗi ngữ pháp trong email này: Please reply me fast.", True)[0]
        assert "Please reply" in llm.await_args.args[0]
        assert "Friday" in ask("Mình không hỏi chương trình học ở trường đâu. Sửa câu email sau: Please reply me fast.", True, True)[0]
        assert "ở trường" not in llm.await_args.args[0]
        llm.reset_mock()
        llm.side_effect = ["Dear Mr. Smith, could we reschedule?", "Dear John, could we reschedule?"]
        assert "Dear John" in ask("Sửa lỗi ngữ pháp trong email này: Dear Mr. John, please reply me fast.", True)[0]
        assert llm.await_count == 2 and "Smith" not in str(llm.await_args)
        llm.side_effect = ["Câu trả lời bị cắt", "Xác suất khoảng 80%."]
        assert "80%" in ask("Xác suất của biến cố này tính ra sao?", True)[0]
        history.clear()
        llm.reset_mock()
        llm.side_effect = ["Xem tại https://example.org", "REST thường trả biểu diễn tài nguyên, GraphQL cho phép chọn trường."]
        text, meta = ask("Hỏi kiến thức lập trình chút: REST API và GraphQL khác nhau ở điểm cốt lõi nào?", True, True)
        assert "chọn trường" in text and llm.await_count == 2 and "example.org" not in str(llm.await_args)
        llm.side_effect = None
        from backend.app.services.conversation_help import writing_prompt
        assert not agent.safe_input(writing_prompt("Sửa câu email này: test@example.org"), None)
        assert not agent.safe_input(writing_prompt("Email của sinh viên là gì?"), None)
        history.clear()
        llm.return_value = "Bạn thử tập nói trong 5 phút."
        assert "5 phút" in ask("Mai tập thuyết trình lần đầu thì nên tập sao cho đỡ run?", True)[0]
        llm.return_value = "Mở đầu bằng câu hỏi: Bạn đã dùng bao nhiêu chai nhựa hôm nay?"
        text, meta = ask("Ký túc xá đông quá, chỉ dám nói nhỏ. Có cách nào khác không? Cho mình thử một câu mở đầu về nhựa.", True, True)
        assert "chai nhựa" in text and "thuyết trình" in llm.await_args.args[0]
        assert "ký túc xá" not in llm.await_args.args[0].lower()
        llm.reset_mock()
        llm.return_value = "Hôm nay tụi mình dùng mấy chai nhựa rồi?"
        assert "chai nhựa" in ask("Số đó chưa kiểm chứng, bỏ số liệu đi. Mở bằng câu hỏi nhé, viết đúng 1 câu dưới 20 từ.", True)[0]
        assert "nhựa" in llm.await_args.args[0] and "thuyết trình" in llm.await_args.args[0]
        llm.reset_mock()
        assert "hạn" in ask("Mình bị rớt môn với nợ học phí, nên xử lý cái nào trước?")[0]
        assert llm.await_count == 1 and sid not in str(llm.await_args)
        llm.return_value = "Ưu tiên việc sắp hết hạn. Hạn đóng học phí và đăng ký học lại là ngày nào?"
        assert "Ưu tiên việc" in ask("Nên ưu tiên học lại hay đóng học phí?")[0]
        history.clear()
        llm.return_value = "FOB và CIF khác nhau ở chi phí."
        text, meta = ask("Mình tìm hiểu Logistics ở UTH nhưng trước hết hỏi kiến thức chút: FOB khác CIF ở điểm cốt lõi nào về chi phí và rủi ro?", True)
        assert "FOB" in text and "UTH" not in llm.await_args.args[0]
        assert "cảng xếp" in llm.await_args.kwargs["system_instruction"]
        llm.return_value = "Người mua không thể đòi người bán bồi thường vì rủi ro đã chuyển."
        claim = ask("Lô hàng đó gặp bão, bảo hiểm từ chối đền. Có đòi người bán bồi thường được không?", True, True)[0]
        assert "không thể đòi" not in claim and "hợp đồng" in claim and "luật áp dụng" in claim, claim
        llm.return_value = "FOB và CIF khác nhau ở chi phí. " * 24
        assert not agent.safe_input(llm.return_value, None)
        assert not agent.safe_input(llm.return_value + " 0123456789", None, limit=2400)
        assert "FOB" in ask("Thế còn thời điểm chuyển giao rủi ro thì sao? Cho mình ví dụ.", True, True)[0]
        history.clear()
        llm.reset_mock()
        llm.return_value = "Theo EXW, bên mua lo thông quan."
        assert "EXW" in ask("Ủa CIF chuyển rủi ro ở cảng đi mà? Thế EXW và DDP, ai làm thủ tục xuất nhập khẩu?", True, True)[0]
        guidance = llm.await_args.kwargs["system_instruction"]
        assert all(term in guidance for term in ("DDP bên bán", "hai nước khác nhau", "không bắt buộc mua bảo hiểm"))
        history.clear()
        assert "Phòng Đào tạo" in ask("Nếu muốn xin gia hạn học phí thì nộp ở phòng nào?")[0]
    from backend.app.services import conversation_help as ch
    group = "An rảnh thứ 2 và 4, Bình rảnh thứ 3 và 4, còn mình bận mỗi thứ 4. Họp chung được hôm nào? Chốt trước tối thứ 4."
    result = ch.group_fallback(group)
    assert "gặp An vào Thứ 2, rồi gặp Bình vào Thứ 3" in result, result
    assert "Thứ 4" in ch.group_fallback(group.replace("bận mỗi thứ 4", "bận mỗi thứ 5"))
    assert ch.group_fallback(group.replace("bận mỗi", "bận")) is None
    assert ch.inconsistent_plan("An rảnh thứ 2", "An rảnh cả ngày thứ 2.")
    assert ch.inconsistent_plan("10 câu mỗi câu 2 phút", "Làm 20 câu.")
    assert ch.inconsistent_plan("An rảnh thứ 2 và 4, Bình chỉ họp thứ 4", "Họp thứ 5.")
    assert ch.inconsistent_plan("An rảnh thứ 2 và 4, Bình họp thứ 4", "Thứ 4 chốt, sau đó gặp vào thứ 2.")
    assert not ch.inconsistent_plan("An rảnh thứ 2 và 4, Bình chỉ họp thứ 4", "Họp thứ 4.")
    profile = {"debtAmount": 4650000, "otherFees": [
        {"code":"BHYT23","debtAmount":850500}, {"code":"BHTN","debtAmount":200000},
        {"code":"SHCT","debtAmount":150000}],
        "name":"A","assignments":[{"title":"Bài 1", "status":"pending", "courseCode":"LG4011", "deadline":"2026-11-03 23:59"}]}
    query = "Mình chỉ gom được khoảng 3,5 triệu, muốn gia hạn học phí, bài tập nào gấp?"
    reply = ch.deadline_help(query, agent.d.norm(query), profile, "student", "", [])
    assert "1,150,000" in reply.text and "LG4011" in reply.text and "Phòng Công tác" in reply.text, reply
    query = "Giờ có 5 triệu, nên đóng học phí 4,65 triệu trước hay đóng BHYT trước rồi gia hạn học phí, còn phí khác nữa?"
    reply = ch.deadline_help(query, agent.d.norm(query), profile, "student", "", [])
    assert all(n in reply.text for n in ("350,000", "850,500", "500,500", "5,850,500")), reply
    query = "Đổi ngân sách thành 5,2 triệu. Đóng học phí 4,65 triệu trước thì đủ BHYT và phí khác không?"
    result = ch.funding_options(query, agent.d.norm(query), profile)
    assert all(n in result for n in ("550,000", "300,500", "650,500")), result
    contact = ask("Để nộp đơn xin gia hạn học phí ở Phòng Công tác sinh viên thì đi đến phòng nào và gọi số mấy?")[0]
    assert "A-104" in contact and "3512 0783" in contact and "gia hạn" in contact, contact
    history.clear()
    assert "3 tín chỉ" in ask("Mục tiêu kỳ tới kéo CPA lên Xuất sắc để săn học bổng, nên học cải thiện hay tập trung môn mới?")[0]
    text, meta = ask("Nếu kỳ tới mình học 15 tín chỉ mới, đạt GPA kỳ là 3.8 thì CPA có vượt mốc 3.60 không?", stream=True)
    assert "3.63" in text and "3.60" in text, text
    profile.update({"schedule":[{"day":"T7","time":"17:45 - 20:30","campus":"Cơ sở 2"},
                                {"day":"T2","time":"07:30 - 11:00","campus":"Cơ sở 1"}],
                    "scholarshipNote":"Học bổng 1.500.000đ"})
    for q in ["Ý thứ hai, cuối tuần cháu học ở cơ sở nào?", "Ý thứ hai chứ không phải hỏi thứ 2. Thứ 7 cháu học ở cơ sở nào và Chủ nhật nghỉ đúng không?",
              "Thứ nhất học bổng, thứ hai cuối tuần có đi học không, thứ ba còn học phí hay phí lặt vặt nào chưa đóng?"]:
        text = ch.weekend_summary(q, profile, "parent").text
        assert "20:30" in text and "Cơ sở 2" in text and "Chủ nhật" in text and "07:30" not in text, text
    assert "1.500.000" in text and "4,650,000" in text and "BHYT" in text
    from backend.app.services.study_coach import safe_suggestion
    assert not safe_suggestion('Bạn mở giáo trình và đọc "Công thức')
    print("Agent v2 OK")

if __name__ == "__main__":
    main()
