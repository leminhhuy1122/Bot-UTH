import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from sqlalchemy import text
from backend.app.db.session import engine, Base, SessionLocal, is_postgres, db_engine_type
from backend.app.models.user import User, StudentProfile
from backend.app.models.knowledge import KnowledgeDocument
from backend.app.db.seed_20_students import seed_database

def ensure_student_profile_columns():
    """Đảm bảo các cột mở rộng trên student_profiles tồn tại (chỉ chạy ALTER TABLE nếu thiếu)."""
    with engine.connect() as conn:
        try:
            if is_postgres:
                existing = {
                    row[0]
                    for row in conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_name = 'student_profiles';"
                        )
                    ).fetchall()
                }
                alter_stmts = []
                if 'birth_place' not in existing:
                    alter_stmts.append("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS birth_place VARCHAR(100) DEFAULT 'TP. Hồ Chí Minh';")
                if 'education_level' not in existing:
                    alter_stmts.append("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS education_level VARCHAR(50) DEFAULT 'Đại học - chính quy';")
                if 'specialization' not in existing:
                    alter_stmts.append("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS specialization VARCHAR(100) DEFAULT 'Công nghệ thông tin';")
                if 'assignments' not in existing:
                    alter_stmts.append("ALTER TABLE student_profiles ADD COLUMN IF NOT EXISTS assignments JSONB DEFAULT '[]'::jsonb;")
                for stmt in alter_stmts:
                    conn.execute(text(stmt))
                if alter_stmts:
                    conn.commit()
            else:
                cols = {row[1] for row in conn.execute(text("PRAGMA table_info(student_profiles);")).fetchall()}
                added = False
                if 'birth_place' not in cols:
                    conn.execute(text("ALTER TABLE student_profiles ADD COLUMN birth_place VARCHAR(100) DEFAULT 'TP. Hồ Chí Minh';"))
                    added = True
                if 'education_level' not in cols:
                    conn.execute(text("ALTER TABLE student_profiles ADD COLUMN education_level VARCHAR(50) DEFAULT 'Đại học - chính quy';"))
                    added = True
                if 'specialization' not in cols:
                    conn.execute(text("ALTER TABLE student_profiles ADD COLUMN specialization VARCHAR(100) DEFAULT 'Công nghệ thông tin';"))
                    added = True
                if 'assignments' not in cols:
                    conn.execute(text("ALTER TABLE student_profiles ADD COLUMN assignments JSON DEFAULT '[]';"))
                    added = True
                if added:
                    conn.commit()
        except Exception as e:
            print(f"ℹ️ Kiểm tra cột mở rộng student_profiles: {e}")


def init_database():
    """Tạo bảng và nạp 20 sinh viên mẫu + 1 Admin ban đầu."""
    print(f"🔌 Đang kết nối cơ sở dữ liệu: [{db_engine_type}]")

    # Fast-path: nếu bảng, cột mở rộng và dữ liệu 20 SV + Admin đã sẵn sàng thì bỏ qua DDL thừa khi cold-start
    db_fast = SessionLocal()
    try:
        ensure_student_profile_columns()
        student_count = db_fast.query(StudentProfile).count()
        admin_exists = db_fast.query(User).filter_by(username="admin").first()
        kb_exists = db_fast.query(KnowledgeDocument).first()
        if student_count == 20 and admin_exists and kb_exists:
            print(f"⚡ CSDL ({db_engine_type}) đã sẵn sàng (20 SV + Admin + Tri thức). Bỏ qua DDL cold-start.")
            return
    except Exception:
        pass
    finally:
        db_fast.close()

    # Nếu đang dùng PostgreSQL / Neon.tech, cố gắng kích hoạt pgvector extension
    if is_postgres:
        try:
            with engine.connect() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
                conn.commit()
                print("⚡ Đã kích hoạt extension pgvector thành công trên Neon.tech PostgreSQL!")
        except Exception as e:
            # Bỏ qua nếu user không có quyền superuser hoặc extension đã được tạo
            print(f"ℹ️ Kiểm tra extension pgvector: {e}")

    Base.metadata.create_all(bind=engine)
    ensure_student_profile_columns()

    # Tự động tạo các B-Tree Indexes phục vụ tối ưu hóa truy vấn quy mô lớn
    index_statements = [
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_full_name ON student_profiles (full_name);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_faculty ON student_profiles (faculty);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_cohort ON student_profiles (cohort);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_class_id ON student_profiles (class_id);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_tuition_status ON student_profiles (tuition_status);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_gpa4 ON student_profiles (gpa4);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_training_point ON student_profiles (training_point);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_debt_amount ON student_profiles (debt_amount);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_faculty_cohort ON student_profiles (faculty, cohort);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_tuition_debt ON student_profiles (tuition_status, debt_amount);",
        "CREATE INDEX IF NOT EXISTS ix_student_profiles_gpa_ranking ON student_profiles (gpa4, ranking);",
    ]
    with engine.connect() as conn:
        for stmt in index_statements:
            try:
                conn.execute(text(stmt))
            except Exception:
                pass
        conn.commit()

    db = SessionLocal()

    try:
        # Nếu chưa có đủ 20 sinh viên thì chạy seed_database()
        student_count = db.query(StudentProfile).count()
        admin_exists = db.query(User).filter_by(username="admin").first()

        if student_count < 20 or not admin_exists:
            print(f"🚀 Đang đồng bộ CSDL ({db_engine_type}): Nạp 20 hồ sơ sinh viên UTH & 1 Admin...")
            seed_database()

        # Nạp đầy đủ tri thức dự án & trường học UTH nếu chưa có
        if db.query(KnowledgeDocument).count() == 0:
            from backend.app.db.seed_project_knowledge import seed_project_knowledge
            seed_project_knowledge()

    except Exception as e:
        db.rollback()
        print(f"Lỗi khởi tạo CSDL: {e}")
    finally:
        db.close()
