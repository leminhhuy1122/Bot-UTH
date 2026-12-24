from backend.app.services.campus_data import LOCATIONS
from fastapi import APIRouter

router = APIRouter(prefix="/campus", tags=["Campus Info"])

@router.get("/locations")
async def get_locations():
    return {
        "success": True,
        "data": LOCATIONS,
    }

@router.get("/services")
async def get_services():
    return {
        "success": True,
        "data": {
            "library": {
                "name": "Thư viện Trung tâm UTH",
                "location": "Tầng 2-3 Nhà C, Cơ sở 1",
                "workingHours": "Thứ 2 - Thứ 6: 07:30 - 20:30; Thứ 7: 07:30 - 16:30",
            },
            "parking": {
                "bicycle": "2.000 VNĐ / lượt",
                "motorbikeDay": "4.000 VNĐ / lượt",
                "motorbikeOvernight": "10.000 VNĐ / đêm (sau 22:00)",
            },
        }
    }

