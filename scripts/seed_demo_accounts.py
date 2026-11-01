"""Seed default demo accounts (Student & Admin) and sample documents for EduSense.

Creates or updates:
1. student@edusense.edu.vn / Student123! (Role: student)
2. admin@edusense.edu.vn / AdminSecure123! (Role: admin)
3. 10 embedded sample study documents (with MinIO objects + pgvector chunks) for Postman testing.
"""

import asyncio
import os
import sys
import uuid
from datetime import UTC, datetime

# Ensure app is discoverable on python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
sys.path.insert(0, "/app")

from sqlalchemy import select
from sqlalchemy.orm.attributes import set_committed_value

from app.clients.storage_client import get_storage_client
from app.core.database import async_session_factory
from app.core.security import hash_password
from app.repositories.chunk_repo import DocumentChunk
from app.repositories.course_repo import Course
from app.repositories.document_repo import Document
from app.repositories.job_repo import BackgroundJob
from app.repositories.notification_repo import Notification
from app.repositories.schedule_repo import ClassSchedule, ClassSession
from app.repositories.user_repo import Role, User, UserProfile, UserRole


async def seed() -> None:
    async with async_session_factory() as session:
        # 1. Fetch roles
        student_role_res = await session.execute(select(Role).where(Role.name == "student"))
        student_role = student_role_res.scalars().first()
        admin_role_res = await session.execute(select(Role).where(Role.name == "admin"))
        admin_role = admin_role_res.scalars().first()

        if not student_role or not admin_role:
            print("ERROR: Roles 'student' or 'admin' not found in database!")
            return

        accounts = [
            {
                "email": "student@edusense.edu.vn",
                "password": "Student123!",
                "full_name": "Nguyễn Văn Sinh Viên",
                "role": student_role,
                "plan": "pro",
            },
            {
                "email": "admin@edusense.edu.vn",
                "password": "AdminSecure123!",
                "full_name": "Quản Trị Viên Hệ Thống",
                "role": admin_role,
                "plan": "pro",
            },
        ]

        for acc in accounts:
            email = acc["email"]
            pwd_hash = hash_password(acc["password"])
            existing_user_res = await session.execute(select(User).where(User.email == email))
            existing_user = existing_user_res.scalars().first()

            if existing_user:
                existing_user.password_hash = pwd_hash
                existing_user.is_active = True
                existing_user.is_email_verified = True
                existing_user.current_plan_code = acc["plan"]
                print(f"[UPDATED] {email} / Password: {acc['password']}")
            else:
                user_id = uuid.uuid4()
                user = User(
                    id=user_id,
                    email=email,
                    password_hash=pwd_hash,
                    is_active=True,
                    is_email_verified=True,
                    current_plan_code=acc["plan"],
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
                session.add(user)
                await session.flush()

                profile = UserProfile(
                    user_id=user.id,
                    full_name=acc["full_name"],
                    created_at=datetime.now(UTC),
                    updated_at=datetime.now(UTC),
                )
                session.add(profile)

                ur = UserRole(
                    user_id=user.id,
                    role_id=acc["role"].id,
                )
                session.add(ur)
                await session.flush()

                set_committed_value(user, "profile", profile)
                set_committed_value(user, "roles", [acc["role"]])
                print(f"[CREATED] {email} / Password: {acc['password']} / Role: {acc['role'].name}")

        await session.commit()

        # 2. Seed sample study documents (with MinIO object + pgvector chunks) for student
        stu_res = await session.execute(
            select(User).where(User.email == "student@edusense.edu.vn")
        )
        stu_user = stu_res.scalars().first()
        if stu_user:
            docs_res = await session.execute(
                select(Document).where(Document.user_id == stu_user.id)
            )
            existing_docs = list(docs_res.scalars().all())
            needed = max(0, 10 - len(existing_docs))
            storage = get_storage_client()
            sample_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
            sample_chunks = [
                (
                    "Chương 1: Tổng quan về Trí tuệ Nhân tạo (AI) và Học máy (Machine Learning). "
                    "Học máy được chia làm 3 nhánh chính: Học có giám sát (Supervised Learning), "
                    "Học không giám sát (Unsupervised Learning) và Học tăng cường (Reinforcement Learning)."
                ),
                (
                    "Chương 2: Mạng nơ-ron nhân tạo (Neural Networks) và Học sâu (Deep Learning). "
                    "Lan truyền ngược (Backpropagation) và Hạ gradient (Gradient Descent) giúp tối ưu hàm mất mát."
                ),
            ]
            emb_vec = [0.02] * 768
            pinned_doc_id = uuid.UUID("700cb2c1-5751-4ca7-8be5-cb11595f5c85")
            has_pinned_doc = any(d.id == pinned_doc_id for d in existing_docs)
            doc_ids_to_create = ([pinned_doc_id] if not has_pinned_doc else []) + [
                uuid.uuid4() for _ in range(needed)
            ]
            for idx, doc_id in enumerate(doc_ids_to_create):
                obj_key = f"users/{stu_user.id}/documents/{doc_id}/tai_lieu_ai_{idx + 1}.pdf"
                try:
                    storage.upload_file(
                        object_name=obj_key,
                        file_data=sample_pdf,
                        content_type="application/pdf",
                    )
                except Exception:
                    pass
                doc = Document(
                    id=doc_id,
                    user_id=stu_user.id,
                    title=f"Giáo trình Nhập môn Trí tuệ Nhân tạo - Phần {idx + 1}",
                    original_file_name=f"tai_lieu_ai_{idx + 1}.pdf",
                    storage_object_key=obj_key,
                    file_type="application/pdf",
                    file_size_bytes=len(sample_pdf),
                    page_count=2,
                    status="embedded",
                    total_chunks=len(sample_chunks),
                    chunks_processed=len(sample_chunks),
                )
                session.add(doc)
                await session.flush()
                for c_idx, content_text in enumerate(sample_chunks):
                    chunk = DocumentChunk(
                        id=uuid.uuid4(),
                        document_id=doc.id,
                        chunk_index=c_idx,
                        content=content_text,
                        page_number=c_idx + 1,
                        token_count=45,
                        embedding=emb_vec,
                    )
                    session.add(chunk)

            # 3. Ensure pinned sessionId (7a37219d-6710-4e3d-b993-aaead28095e9) exists for student
            pinned_session_id = uuid.UUID("7a37219d-6710-4e3d-b993-aaead28095e9")
            sess_res = await session.execute(
                select(ClassSession).where(ClassSession.id == pinned_session_id)
            )
            if not sess_res.scalars().first():
                from datetime import date, time, timedelta

                demo_course = Course(
                    id=uuid.uuid4(),
                    user_id=stu_user.id,
                    name="Trí tuệ Nhân tạo (Demo)",
                    course_code="CS401",
                    semester="HK1 2026-2027",
                )
                session.add(demo_course)
                await session.flush()

                demo_sched = ClassSchedule(
                    id=uuid.uuid4(),
                    course_id=demo_course.id,
                    day_of_week=1,
                    start_time=time(8, 0),
                    end_time=time(10, 0),
                    start_date=date.today(),
                    end_date=date.today() + timedelta(days=30),
                    location="Phòng A101",
                )
                session.add(demo_sched)
                await session.flush()

                demo_sess = ClassSession(
                    id=pinned_session_id,
                    schedule_id=demo_sched.id,
                    starts_at=datetime.now(UTC),
                    ends_at=datetime.now(UTC) + timedelta(hours=2),
                    location="Phòng A101",
                    status="scheduled",
                )
                session.add(demo_sess)

            # 4. Seed demo notifications for student (enables GET, PATCH /read, DELETE /notifications)
            notif_res = await session.execute(
                select(Notification).where(Notification.user_id == stu_user.id)
            )
            existing_notif_ids = {n.id for n in notif_res.scalars().all()}
            notif_id_1 = uuid.UUID("4d5e6f7a-8b9c-0d1e-2f3a-4b5c6d7e8f9a")
            notif_id_2 = uuid.UUID("5e6f7a8b-9c0d-1e2f-3a4b-5c6d7e8f9a0b")
            if notif_id_1 not in existing_notif_ids:
                session.add(Notification(
                    id=notif_id_1,
                    user_id=stu_user.id,
                    notification_type="reminder",
                    category="study_plans",
                    title="Nhắc nhở học tập: Ôn tập Đại số tuyến tính",
                    content="Bạn có phiên học tự động được lên lịch tối nay lúc 19:30.",
                    channel="in_app",
                    status="sent",
                    is_read=False,
                ))
            if notif_id_2 not in existing_notif_ids:
                session.add(Notification(
                    id=notif_id_2,
                    user_id=stu_user.id,
                    notification_type="ai",
                    category="ai",
                    title="Tài liệu AI đã vector hóa thành công",
                    content="Giáo trình Nhập môn Trí tuệ Nhân tạo đã sẵn sàng để hỏi đáp.",
                    channel="in_app",
                    status="sent",
                    is_read=False,
                ))

            # 5. Seed demo completed background job (enables GET /jobs/{jobId})
            pinned_job_id = uuid.UUID("3c631b0e-8f24-4682-a982-f1d392cf9ea1")
            job_res = await session.execute(
                select(BackgroundJob).where(BackgroundJob.id == pinned_job_id)
            )
            if not job_res.scalars().first():
                demo_job = BackgroundJob(
                    id=pinned_job_id,
                    user_id=stu_user.id,
                    job_type="document_summarization",
                    status="succeeded",
                    progress=100,
                    result={"summary_id": str(pinned_doc_id), "status": "completed"},
                    idempotency_key="demo-seed-job-pinned-001",
                    started_at=datetime.now(UTC),
                    finished_at=datetime.now(UTC),
                )
                session.add(demo_job)

            await session.commit()
            print("[SEEDED] Ensured sample documents, session, notifications, and background job for student@edusense.edu.vn")

        print("\nAll demo accounts and sample documents seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed())
