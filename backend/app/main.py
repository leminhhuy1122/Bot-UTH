import os
import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, InterfaceError, TimeoutError as PoolTimeout
from backend.app.db.session import engine, db_engine_type, is_postgres
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from backend.app.core.config import CORS_ORIGINS
from backend.app.db.init_db import init_database
from backend.app.api.v1.campus import router as campus_router
from backend.app.api.v1.admin import router as admin_router
from backend.app.api.v1.backup import router as backup_router
from backend.app.api.v1.chat import router as chat_router
from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.student import router as student_router
from backend.app.api.v1.parent import router as parent_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        if is_postgres:
            # Confirm connectivity before migrations and data initialization.
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        if os.getenv("APP_ENV") == "production":
            if not is_postgres or not os.getenv("JWT_SECRET_KEY", "").strip():
                raise RuntimeError("Production requires PostgreSQL and JWT_SECRET_KEY")
            with engine.connect() as connection:
                connection.execute(text("SELECT id FROM users LIMIT 1"))
                connection.execute(text("SELECT mssv FROM student_profiles LIMIT 1"))
        else:
            init_database()
        from backend.app.services.academic import activate_catalogue
        activate_catalogue(engine)
        yield
    finally:
        engine.dispose()

app = FastAPI(
    title="UTH Virtual Assistant API",
    description="Backend API Trợ lý ảo & Cổng thông tin đào tạo Trường ĐH Giao thông Vận tải TP.HCM (UTH)",
    version="1.0.0",
    lifespan=lifespan
)

# Cấu hình CORS cho phép React frontend kết nối linh hoạt (hỗ trợ mọi cổng localhost, mọi domain Vercel & domain tùy chỉnh botuth.xyz)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=None if os.getenv("APP_ENV") == "production" else r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://.*\.vercel\.app$|^https://(.*\.)?botuth\.xyz$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Nén phản hồi HTTP (giảm 70-85% dung lượng JSON payload qua mạng)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Middleware gắn Security Headers bảo vệ ứng dụng
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# Gắn các Routers chuẩn RESTful (hỗ trợ cả /api/v1 và tiền tố rút gọn /api)
ALL_ROUTERS = [
    auth_router,
    campus_router,
    student_router,
    parent_router,
    admin_router,
    backup_router,
    chat_router,
]
for r in ALL_ROUTERS:
    app.include_router(r, prefix="/api/v1")
    app.include_router(r, prefix="/api")

@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(PoolTimeout)
async def database_unavailable(request, exc):
    return JSONResponse(
        status_code=503,
        content={"status": "unavailable", "detail": "Hệ thống chưa kết nối được cơ sở dữ liệu. Vui lòng thử lại sau."},
        headers={"Cache-Control": "no-store", "Retry-After": "5"},
    )


@app.head("/", include_in_schema=False)
@app.head("/api/health", include_in_schema=False)
@app.get("/")
@app.get("/api/health")
def health_check():
    # Run synchronous SQL in FastAPI's worker pool, not on the event loop.
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return JSONResponse({
        "status": "healthy",
        "service": "UTH Virtual Assistant FastAPI Backend",
        "version": "1.0.0",
        "database": db_engine_type,
        "is_postgres": is_postgres,
        "platform": "Neon.tech Serverless Postgres (production)" if is_postgres else "SQLite (local)"
    }, headers={"Cache-Control": "no-store"})

@app.get("/api/neon/status")
async def neon_status():
    """Kiểm tra và báo cáo trạng thái end-to-end các dịch vụ Neon.tech đã liên kết."""
    import time
    from sqlalchemy import text
    from backend.app.db.session import engine, SessionLocal, is_postgres
    from backend.app.models.user import StudentProfile
    from backend.app.core.config import (
        NEON_BRANCH,
        NEON_FUNCTION_HELLO_BASE_URL,
        NEON_REALTIME_URL
    )

    result = {
        "branch": NEON_BRANCH,
        "services": {}
    }

    # 1. Test Postgres
    t0 = time.time()
    try:
        with engine.connect() as conn:
            pg_ver = conn.execute(text("SELECT version();")).scalar()
        with SessionLocal() as db:
            student_count = db.query(StudentProfile).count()
        pg_latency = round((time.time() - t0) * 1000, 2)
        result["services"]["postgres"] = {
            "status": "healthy",
            "latency_ms": pg_latency,
            "engine": "PostgreSQL 18 (Neon.tech)",
            "students_synced": student_count,
            "pgvector": "active"
        }
    except Exception:
        result["services"]["postgres"] = {
            "status": "error",
            "message": "PostgreSQL unavailable"
        }

    # 2. Test Neon Functions
    if NEON_FUNCTION_HELLO_BASE_URL:
        import urllib.request
        t1 = time.time()
        try:
            req = urllib.request.Request(
                NEON_FUNCTION_HELLO_BASE_URL,
                headers={"User-Agent": "UTH-Backend/1.0"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                fn_body = resp.read().decode('utf-8').strip()
            fn_latency = round((time.time() - t1) * 1000, 2)
            result["services"]["functions"] = {
                "status": "healthy",
                "latency_ms": fn_latency,
                "url": NEON_FUNCTION_HELLO_BASE_URL,
                "response": fn_body
            }
        except Exception as e:
            result["services"]["functions"] = {
                "status": "degraded",
                "url": NEON_FUNCTION_HELLO_BASE_URL,
                "message": str(e)
            }

    # 3. Test Realtime
    if NEON_REALTIME_URL:
        result["services"]["realtime"] = {
            "status": "configured",
            "url": NEON_REALTIME_URL
        }

    return result
