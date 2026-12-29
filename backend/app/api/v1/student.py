from backend.app.services.campus_demo import timetable
from fastapi import APIRouter, Depends, HTTPException, status
import copy
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel
from backend.app.db.session import get_db
from backend.app.models.user import User, StudentProfile
from backend.app.core.security import decode_access_token
from backend.app.db.seed_student_assignments import parse_or_generate_assignments
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

router = APIRouter(prefix="/student", tags=["Student Services (Protected)"])
security_scheme = HTTPBearer(auto_error=False)

def get_current_student(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
    db: Session = Depends(get_db)
) -> StudentProfile:
    """
    Xác thực sinh viên qua JWT Bearer Token.
    Chỉ sinh viên hoặc quản trị viên mới được phép truy xuất dữ liệu học tập cá nhân.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập tài khoản sinh viên UTH để truy cập thông tin này."
        )
    
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn hoặc không hợp lệ. Vui lòng đăng nhập lại."
        )
    
    if payload.get("role") not in {"student", "admin"}:
        raise HTTPException(status_code=403, detail="Vui lòng sử dụng tài khoản sinh viên.")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Thông tin định danh trong token không hợp lệ."
        )

    # Truy vấn kết hợp O(1) qua Index khóa chính
    profile = (
        db.query(StudentProfile)
        .join(User, StudentProfile.user_id == User.id)
        .filter((User.id == user_id) | (User.username == user_id))
        .first()
    )
    if not profile:
        # Nếu chưa map user_id, tra cứu theo username/mssv để tự động đồng bộ liên kết
        user = db.query(User).filter((User.id == user_id) | (User.username == user_id)).first()
        if user:
            profile = db.query(StudentProfile).filter(StudentProfile.mssv == user.username).first()
            if profile and profile.user_id != user.id:
                profile.user_id = user.id
                try:
                    db.commit()
                except Exception:
                    db.rollback()

    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Không tìm thấy hồ sơ sinh viên tương ứng với tài khoản này. Vui lòng liên hệ Phòng Đào tạo UTH."
        )
    return profile

def _build_student_profile_payload(student: StudentProfile, parsed_asms: list) -> Dict[str, Any]:
    """Đóng gói hồ sơ sinh viên chuẩn hóa từ StudentProfile."""
    return {
        "mssv": student.mssv,
        "name": student.full_name,
        "cohort": student.cohort,
        "gender": student.gender or "Nam",
        "birthDate": student.birth_date or "15/08/2005",
        "birthPlace": getattr(student, "birth_place", None) or "TP. Hồ Chí Minh",
        "educationLevel": getattr(student, "education_level", None) or "Đại học - chính quy",
        "trainingType": student.training_type or "Chất lượng cao",
        "faculty": student.faculty or "Công nghệ thông tin",
        "major": student.major or "Công nghệ thông tin",
        "specialization": getattr(student, "specialization", None) or student.major or "Công nghệ thông tin",
        "avatarUrl": student.avatar_url or "/student_avatar_ai.svg",
        "email": student.email or f"{student.mssv}@ut.edu.vn",
        "phone": student.phone or "0912 345 678",
        "classId": student.class_id or "CN23CLC01",
        "status": student.status or "Đang học",
        "gpa10": student.gpa10,
        "gpa4": student.gpa4,
        "cpa4": student.cpa4,
        "ranking": student.ranking or "Giỏi",
        "accumulatedCredits": student.accumulated_credits,
        "requiredCredits": student.required_credits or 145,
        "totalCreditsRequired": student.required_credits or 145,
        "trainingPoint": student.training_point or 85,
        "debtAmount": student.debt_amount,
        "paidAmount": student.paid_amount,
        "totalTuition": student.total_tuition,
        "discountAmount": student.discount_amount or 0,
        "amountToPay": student.amount_to_pay or student.total_tuition,
        "tuitionStatus": student.tuition_status or "Đã hoàn thành",
        "registeredCourses": student.registered_courses or [],
        "upcomingCourses": student.upcoming_courses or [],
        "assignments": parsed_asms,
        "otherFees": (student.extra_data or {}).get("otherFees", []),
    }


@router.get("/dashboard")
async def get_my_dashboard(student: StudentProfile = Depends(get_current_student)):
    """Endpoint gộp: trả về toàn bộ hồ sơ, lịch học, bảng điểm, bài tập & học phí khác trong 1 query duy nhất."""
    parsed_asms = parse_or_generate_assignments(student)
    schedule_list = timetable(student.schedule or [])
    semesters_list = student.semesters_grades or []
    other_fees = (student.extra_data or {}).get("otherFees", [])
    summary = {
        "gpa10": student.gpa10,
        "gpa4": student.gpa4,
        "cpa4": student.cpa4,
        "ranking": student.ranking or "Giỏi",
        "accumulatedCredits": student.accumulated_credits,
        "totalCreditsRequired": student.required_credits or 145,
        "trainingPoint": student.training_point or 85,
    }
    return {
        "success": True,
        "data": {
            "profile": _build_student_profile_payload(student, parsed_asms),
            "schedule": schedule_list,
            "grades": {
                "summary": summary,
                "semesters": semesters_list,
            },
            "assignments": parsed_asms,
            "otherFees": other_fees,
        },
    }


@router.get("/me")
async def get_my_profile(student: StudentProfile = Depends(get_current_student)):
    """Lấy thông tin lý lịch cá nhân và chỉ số học tập của sinh viên hiện tại."""
    parsed_asms = parse_or_generate_assignments(student)

    return {
        "success": True,
        "data": _build_student_profile_payload(student, parsed_asms),
    }

@router.get("/schedule")
async def get_my_schedule(student: StudentProfile = Depends(get_current_student)):
    """Lấy thời khóa biểu học tập của sinh viên trong tuần."""
    return {
        "success": True,
        "mssv": student.mssv,
        "data": timetable(student.schedule or [])
    }

@router.get("/grades")
async def get_my_grades(student: StudentProfile = Depends(get_current_student)):
    """Lấy bảng điểm chi tiết các học kỳ của sinh viên."""
    return {
        "success": True,
        "mssv": student.mssv,
        "summary": {
            "gpa10": student.gpa10,
            "gpa4": student.gpa4,
            "cpa4": student.cpa4,
            "ranking": student.ranking or "Giỏi",
            "accumulatedCredits": student.accumulated_credits,
            "totalCreditsRequired": student.required_credits or 145,
            "trainingPoint": student.training_point or 85
        },
        "semesters": student.semesters_grades or []
    }

@router.get("/tuition")
async def get_my_tuition(student: StudentProfile = Depends(get_current_student)):
    """Lấy dữ liệu công nợ và lịch sử thanh toán học phí."""
    extra = student.extra_data or {}
    default_pay_date = "15/09/2026" if (student.paid_amount or 0) > 0 else "Chưa thanh toán"
    return {
        "success": True,
        "mssv": student.mssv,
        "debtAmount": student.debt_amount,
        "status": student.tuition_status or "Đã hoàn thành",
        "currentSemester": {
            "semesterName": "Học kỳ 1 - Năm học 2026-2027",
            "totalCredits": 18,
            "tuitionFee": student.total_tuition,
            "discount": student.discount_amount,
            "amountToPay": student.amount_to_pay,
            "paidAmount": student.paid_amount,
            "remainingDebt": student.debt_amount,
            "paymentDate": extra.get("paymentDate") or default_pay_date,
            "paymentMethod": extra.get("paymentMethod") or "Cổng VNPay - Vietcombank",
            "receiptNumber": f"UTH-BL-2026-{student.mssv[-6:]}"
        },
        "otherFees": extra.get("otherFees", [])
    }

class SubmitAssignmentRequest(BaseModel):
    submissionNote: Optional[str] = None
    attachmentUrl: Optional[str] = None

@router.get("/assignments")
async def get_my_assignments(student: StudentProfile = Depends(get_current_student)):
    """Lấy danh sách các khóa học và bài tập trực tuyến (Elearning UTH) của sinh viên."""
    asms = parse_or_generate_assignments(student)

    return {
        "success": True,
        "mssv": student.mssv,
        "studentName": student.full_name,
        "data": asms or []
    }

@router.post("/assignments/{assignment_id}/submit")
async def submit_assignment(
    assignment_id: str,
    req: SubmitAssignmentRequest,
    student: StudentProfile = Depends(get_current_student),
    db: Session = Depends(get_db)
):
    """Nộp bài tập trực tuyến trên Elearning UTH."""
    current_assignments = copy.deepcopy(parse_or_generate_assignments(student))
    found = False
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    for asm in current_assignments:
        if asm.get("id") == assignment_id:
            asm["status"] = "submitted"
            asm["submissionDate"] = now_str
            asm["daysLeft"] = 0
            if req.submissionNote:
                asm["submissionNote"] = req.submissionNote
            if req.attachmentUrl:
                asm["attachmentUrl"] = req.attachmentUrl
            found = True
            break

    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy bài tập với mã '{assignment_id}' trong danh sách của bạn."
        )

    student.assignments = current_assignments
    flag_modified(student, "assignments")
    db.commit()
    try:
        from backend.app.api.v1.chat import invalidate_student_cache
        invalidate_student_cache(student.mssv)
    except Exception:
        pass

    return {
        "success": True,
        "message": "Nộp bài tập thành công! Hệ thống Elearning UTH đã ghi nhận bài làm của bạn.",
        "data": current_assignments
    }


@router.get("/academic")
def get_academic(student: StudentProfile = Depends(get_current_student)):
    from backend.app.services.academic import snapshot
    from backend.app.api.v1.chat import extract_live_student_data
    data = snapshot(extract_live_student_data(student))
    if not data:
        raise HTTPException(status_code=404, detail="Chưa có khung đào tạo phù hợp.")
    return data
