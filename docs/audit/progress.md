# EduSense Audit Fix Progress (Chế độ liền mạch)

| ID | Trạng thái | Commit | Ghi chú ngắn |
|---|---|---|---|
| P0.1 | ĐÃ SỬA | 8cc316c | Snapshot uncommitted changes (`chore: snapshot before audit fixes`), xác nhận workspace `D:\LENOVO\Documents\Capstone 1\EduSence`, tạo branch `fix/audit-phase-1` |
| P0.2 | ĐÃ SỬA | 8cc316c | Gắn tag quay lui `pre-audit-fixes` tại `8cc316c` |
| P0.4 | ĐÃ SỬA | 8cc316c | Python 3.14.2, FastAPI 0.162.0, SQLAlchemy 2.0.54, Alembic 1.20.1, pydantic 2.13.5, pydantic-settings 2.15.0, Celery 5.6.3, httpx 0.28.1, onnxruntime 1.30.0; pgvector=0.8.7; `Settings.model_config`: `extra='ignore'`, `env_file=('.env', '../.env', 'backend/.env')` |
| P0.5 | ĐÃ SỬA | 8cc316c | `DATABASE_URL` trỏ `localhost:5432/edusense_db` (local); `alembic_version` = `0021_add_doc_embedding_meta` (= head) |
| P0.3 | ĐÃ SỬA | 070790b | Baseline full suite: `1143 passed, 2 failed, 11 skipped` (2 fail sẵn: `tests/test_export_pdf_and_docx.py`), lưu tại `docs/audit/baseline.txt` |
| P1.1 | ĐÃ SỬA | b71442b | [H1][N7] Gắn `email` bắt buộc vào `password-reset/confirm` + tra OTP theo user + `secrets.compare_digest` + khóa sau 5 lần sai + Redis rate limit (IP/email) cho register/login/reset + cập nhật Frontend (`ForgotPasswordPage.vue`, `ResetPasswordPage.vue`, `types/auth.ts`); 71 tests pass |
| P1.2 | ĐÃ SỬA | eb61b82 | [N1] Bỏ demo seed khỏi API lifespan, chạy sau `run_migrations.py`, bỏ mật khẩu hardcode, thêm `SEED_DEMO_DATA`/`DEMO_ADMIN_PASSWORD`/`DEMO_STUDENT_PASSWORD`, không ghi đè mật khẩu user cũ; 4 tests mới pass |
| P1.3 | ĐÃ SỬA | abd1efb | [N2][M3] Bắt buộc HMAC khi có `SEPAY_WEBHOOK_SECRET` (cấm hạ cấp về API key), từ chối khóa rỗng/header rỗng; 72 tests pass (mặc định 0b: giữ cả 2 cơ chế, ghi báo cáo để người xác nhận) |
| P1.4 | ĐÃ SỬA | 7f91069 | [H17][H10] Unpack `pre_retrieved` tuple để tính token RAG chunk trong `chat_service.py`; bỏ gọi trùng `auto_persist_adapter_usage` ở `generation.py`; thêm hoàn trả daily token khi lỗi LLM trong `course_summary_service.py` và `chapter_service.py`; 4 tests mới pass |
| P1.5 | ĐÃ SỬA | 78614fb | [H15] Sửa tên task `handle_summarize` thành `app.worker.tasks.summary.generate_summary` (kèm `job_id`, `plan_code`) + thêm AST test kiểm tra toàn bộ dispatched/beat tasks tồn tại trong `celery_app.tasks`; 10 tests pass |
| P1.6 | ĐÃ SỬA | 80c8663 | [M2] Validate `X-Correlation-ID` khớp `^[A-Za-z0-9._-]{1,64}$`, bỏ qua & sinh UUID mới khi non-ASCII/quá dài; 2 tests mới pass |
| P1.7 | ĐÃ SỬA | 6679967 | [H2] Đổi `Role.users` sang `lazy="raise"`, `create_user` truy vấn `select(Role.id)` (0 truy vấn bảng `users`/`user_profiles`); 2 tests mới pass |
| P1.8 | ĐÃ SỬA | 31338a5 | [H7] `change_password` thu hồi toàn bộ refresh session + cấp cặp token mới (đồng bộ `frontend/src/api/auth.ts`); bọc toàn bộ Argon2 trong `async def` bằng `asyncio.to_thread` + AST test; 2 tests mới pass |
| P1.9 | ĐÃ SỬA | 9f3826f | [M3] Cấm xóa admin/non-student (HTTP 403) và tự xóa; đồng bộ `get_client_ip(request)` (tôn trọng `FORWARDED_ALLOW_IPS`) cho toàn bộ admin audit log; 3 tests mới pass |
| P1.10 | ĐÃ SỬA | be01771 | [H17] Thêm `httpx==0.28.1` vào `backend/requirements.txt` (khớp `requirements-dev.txt` và bản đang cài) |
| P1-GATE | ĐẠT | be01771 | Full pytest gate Phần 1: `1169 passed, 2 failed (baseline reportlab), 11 skipped` (+26 test mới, 0 regression) |
| P2.1 | ĐÃ SỬA | 5f25487 | [R2.6] Thêm `FASTEMBED_THREADS=1` (truyền vào `TextEmbedding`, lazy-loaded), `OMP_NUM_THREADS=1`, `TOKENIZERS_PARALLELISM=false`, `CELERY_MAX_TASKS_PER_CHILD=100` (`CELERY_MAX_MEMORY_PER_CHILD_KB` mặc định tắt chờ đo Phần 7) |
| P2.2 | ĐÃ SỬA | 0b4817f | [N3] Ghim toàn bộ tag `:latest` (`pgsty/silo@sha256:7bb2aff...`, `ngrok/ngrok@sha256:ff3b5c...`, `ollama/ollama:0.6.5`, `mher/flower:2.0`, `redis/redisinsight:2.64`); ghi nhận `pgvector/pgvector:pg16` (pgvector 0.8.7) |
| P2.3 | ĐÃ SỬA | ca53900 | [R2.3] `test_architecture_compliance_v15.py` còn đọc `docker-compose.prod.yml` -> giữ file và gắn `# DEPRECATED — dùng docker-compose.azure.yml` theo quyết định mặc định 0b |
| P2.4 | ĐÃ SỬA | b020214 | [R2.4] Bổ sung 7 biến (`DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, `DATABASE_ECHO`, `EMBEDDING_UPSERT_BATCH_SIZE`, `ALGORITHM`) vào `x-common-env` của cả 2 file compose |
| P2.5 | ĐÃ SỬA | b7d366f | [R2.5] Đồng bộ đầy đủ biến còn thiếu + biến mới vào `.env.example` và thêm `scripts/check_env_drift.py` (0 drift, exit 0) |
| P2.6 | ĐÃ SỬA | 84ac5b1 | [R2.2] Xóa 10 field thừa khỏi `Settings` và xóa `GEMINI_EMBEDDING_DIMENSION` khỏi compose/`.env.example`; xác nhận `extra='ignore'` khởi động tốt với `.env` cũ; 2 tests mới pass |
| P2.7 | ĐÃ SỬA | e622e54 | [H4] Siết chặt `enforce_production_security()` (placeholder secrets, `SECRET_KEY`/`INTERNAL_AI_SERVICE_TOKEN` < 32 ký tự, DB password mặc định, `CORS_ORIGINS=*`, `DEBUG=True`, SePay); xác nhận `.env.azure` nằm trong `.gitignore` và chưa từng commit; 15 tests pass |
| P2-GATE | ĐẠT | e622e54 | Full pytest gate Phần 2: `1180 passed, 2 failed (baseline reportlab), 11 skipped` (+37 test so với baseline, 0 regression) |
