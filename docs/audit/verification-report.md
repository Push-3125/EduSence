# Báo cáo xác minh hậu kiểm toán — EduSense (Prompt A)

> **Nhánh xác minh:** `fix/audit-verify` (tạo từ `fix/audit-phase-6`, đã push bản sao lưu `origin/fix/audit-phase-6`)  
> **Tag mốc trước sửa:** `pre-audit-fixes` (`8cc316c`)  
> **Phạm vi môi trường:** 100% thực thi cục bộ (Windows host + container Linux Python 3.12 + `docker-compose.yml` local). **Tuyệt đối không truy cập Azure, không đọc/in/commit `.env` hay `.env.azure`, chưa merge về `main` và chưa push `main`.**

---

## 1. Bảng đối chiếu A1 — Xác minh test mới phát hiện đúng lỗi trên mã nguồn trước kiểm toán (`pre-audit-fixes`)

Toàn bộ **34 file** `backend/tests/test_audit_*.py` đã được sao chép sang worktree tạm `../edusense-old` ở tag `pre-audit-fixes` (`8cc316c`), chạy từng file riêng lẻ (worktree tạm đã được gỡ sạch sau khi hoàn tất), kết hợp kiểm tra trực tiếp `git show pre-audit-fixes:<file>` cho các mục cấu hình/dọn dẹp:

### 1.1. Kết quả 34 file `test_audit_*.py`

| Mục | File test | Kết quả trên `pre-audit-fixes` | Ghi chú & Bằng chứng mã nguồn cũ |
|---|---|---|---|
| **P1.1** | `test_audit_p1_1_password_reset_otp.py` | **FAIL đúng lỗi** (4/4 fail) | `TypeError: AuthService.reset_password() got an unexpected keyword argument 'email'` |
| **P1.2** | `test_audit_p1_2_demo_seed.py` | **FAIL đúng lỗi** (4/4 fail) | `run_demo_seed` gọi trong lifespan; chuỗi mật khẩu cứng `Secret123!` trong `seed_demo.py` |
| **P1.3** | `test_audit_p1_3_sepay_webhook_auth.py` | **FAIL đúng lỗi** (1/3 fail) | `test_p1_3_hmac_secret_configured_forbids_api_key_downgrade` không raise `PaymentClientAuthError` (cho phép hạ cấp xuống `Apikey`) |
| **P1.4** | `test_audit_p1_4_tokens_quota.py` | **FAIL đúng lỗi** (3/4 fail ban đầu → **4/4 fail sau khi siết test `6f989e8`**) | Usage persist 2 lần (`Expected 1 persist call for gemini, got 2`); không hoàn token khi LLM lỗi (`[] == [(3775, 0)]`). Sub-test `test_p1_4_chat_service_estimates_rag_chunk_tokens_from_pre_retrieved_tuple` ban đầu pass giả vì chunk nhỏ; đã viết lại ở `6f989e8` (>3.000 token) → fail đúng `assert 2936 >= 6056` trên code cũ và pass trên code mới |
| **P1.5** | `test_audit_p1_5_celery_task_registry.py` | **FAIL đúng lỗi** (1/2 fail) | `Unregistered Celery task names dispatched: ['ai_service/quota_router.py:649 -> app.worker.tasks.summary_tasks.generate_document_summary_task']` |
| **P1.6** | `test_audit_p1_6_correlation_id.py` | **FAIL đúng lỗi** (2/2 fail) | `UnicodeEncodeError` với `X-Correlation-ID` non-ASCII và echo nguyên header dài bất hợp lệ |
| **P1.7** | `test_audit_p1_7_role_users_lazy_raise.py` | **FAIL đúng lỗi** (2/2 fail) | `Expected Role.users lazy='raise', got 'selectin'`; truy vấn dư toàn bảng `users` |
| **P1.8** | `test_audit_p1_8_change_password_and_argon2.py` | **FAIL đúng lỗi** (2/2 fail) | Gọi trực tiếp `hash_password()` blocking trong `async def` (`seed_demo.py:49`, `auth_service.py:695`); `change_password()` thiếu `ip_address`/thu hồi session |
| **P1.9** | `test_audit_p1_9_admin_delete_and_ip.py` | **FAIL đúng lỗi** (2/3 fail) | Cho phép admin xóa admin khác (`200 OK`); audit log ghi `127.0.0.1` thay vì `203.0.113.55` |
| **P2.6** | `test_audit_p2_6_settings_unused_fields.py` | **FAIL đúng lỗi** (1/2 fail) | 10 field `Settings` thừa vẫn tồn tại (`gemini_embedding_dimension`, `api_v1_prefix`, `postgres_*`, `redis_*`) |
| **P2.7** | `test_audit_p2_7_prod_security.py` | **FAIL đúng lỗi** (8/9 fail) | Production bỏ lọt default yếu của `MINIO_*`, `INTERNAL_AI_SERVICE_TOKEN`, `DATABASE_URL`, `CORS_ORIGINS=*`, `DEBUG=true`, `SEPAY_API_KEY` |
| **P3.1** | `test_audit_p3_1_dead_notebook_task.py` | **FAIL đúng lỗi** (1/2 fail) | Task chết `sync_course_document_to_notebooklm_task` vẫn đăng ký trong Celery |
| **P3.2** | `test_audit_p3_2_async_runner.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | Module `app.worker.async_runner` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes` có **12 chỗ** dùng `get_event_loop()` trong `app/` và 6+ bản `def _run_async` trùng lặp (`downgrade_task.py:31`, `payment_tasks.py:26`, `plan_tasks.py:41`, `practice_tasks.py:50`, `question_tasks.py:29`, `reminder_tasks.py:35`) |
| **P3.3** | `test_audit_p3_3_worker_engine.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | `dispose_worker_engine` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/core/database.py:55-61` tạo mới `create_async_engine(..., poolclass=NullPool)` mỗi lần gọi `create_worker_session_factory()` không có singleton hay dispose |
| **P3.4** | `test_audit_p3_4_celery_limits_idempotency.py` | **FAIL đúng lỗi** (3/4 fail ban đầu → **4/4 fail sau khi siết test `6f989e8`**) | `ingest_document missing soft_time_limit`; Beat key không deterministic; repo thiếu `ON CONFLICT RETURNING`. Sub-test `test_p3_4_idempotency_guard_atomic_acquire_single_winner` ban đầu pass giả do fake Redis quá nhanh không tạo race; đã siết ở `6f989e8` (`time.sleep(0.01)` + assert `redis.eval_calls == 8`) → fail `assert 0 == 8` trên code cũ và pass trên code mới |
| **P3.5** | `test_audit_p3_5_ingestion_tx.py` | **FAIL đúng lỗi** (1/1 fail) | Không commit sau claim và từng micro-batch trong suốt quá trình ingestion |
| **P3.6** | `test_audit_p3_6_reminder_batch_and_queue.py` | **FAIL đúng lỗi** (1/1 fail) | `reminder_tasks.py` không batch dedup và không dùng `get_queue_client` |
| **P3.7** | `test_audit_p3_7_ai_service_local_embedding.py` | **FAIL đúng lỗi** (2/2 fail) | `app.ai_service.rag.generation` thiếu `get_embedding_adapter` (gọi HTTP loopback) và `/internal/v1/grade` không truyền local embedding adapter |
| **P3.8** | `test_audit_p3_8_quota_default_and_image_limit.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | `MAX_OCR_IMAGE_BASE64_CHARS` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/ai_service/quota_router.py:105,126,145,156,167,182` đặt `enforce_quota: bool = False` trên 6 schema nội bộ và không giới hạn kích thước `image_base64` trước `b64decode` |
| **P3.9** | `test_audit_p3_9_circuit_breaker_and_pools.py` | **KHÔNG CHẠY ĐƯỢC** (`ModuleNotFoundError`) | `app.core.circuit_breaker` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/clients/ai_client.py:676` khởi tạo `RemoteNotebookLMClient(ai_client=ai_client)` mới mỗi call và viết lại `CircuitBreaker` tách biệt với `app/providers/circuit_breaker.py:43` |
| **P3.10** | `test_audit_p3_10_sync_image_ocr_loop.py` | **FAIL đúng lỗi** (1/1 fail) | `extract_text_from_image` đi qua async client cross-loop gây lỗi |
| **P4.2** | `test_audit_p4_2_upload_validation.py` | **KHÔNG CHẠY ĐƯỢC** (`ModuleNotFoundError`) | `app.core.upload_utils` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/api/v1/practice.py:327` và `backend/app/services/document_service.py:441` gọi `await file.read()` không giới hạn RAM và không kiểm tra magic bytes |
| **P4.4** | `test_audit_p4_4_prompt_injection.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | `PROMPT_INJECTION_REFUSAL_TEXT` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/services/chat_orchestrator.py:168` chỉ đánh giá rủi ro mà không chặn `RiskLevel.CRITICAL` và không sanitize query gửi NotebookLM |
| **P4.5** | `test_audit_p4_5_error_sanitization.py` | **FAIL đúng lỗi** (3/3 fail) | Lỗi `422` echo trường `'input'` (lộ password); rơi header `Retry-After`/`WWW-Authenticate` (`None == '42'`); health check lộ `str(exc)` |
| **P4.6** | `test_audit_p4_6_content_disposition.py` | **FAIL đúng lỗi** (1/2 fail) | Presigned URL chèn thẳng `\r\n` vào `Content-Disposition` (header injection) |
| **P4.7** | `test_audit_p4_7_avatar_url.py` | **FAIL đúng lỗi** (8/8 fail) | Chấp nhận scheme nguy hiểm `javascript:`, `data:`, `http://`, `ftp://` và URL quá dài |
| **P4.8** | `test_audit_p4_8_token_invalidation.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | `is_token_invalidated` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/core/auth_cache.py` có 0 tham chiếu `invalid_before` / `is_token_invalidated` |
| **P5.3** | `test_audit_p5_3_eager_loading.py` | **KHÔNG CHẠY ĐƯỢC** (`ImportError`) | `_attempt_detail_options` chưa tồn tại. **Bằng chứng code cũ:** `pre-audit-fixes:backend/app/models/practice.py:96,101,111,195` và `question.py:88,95,263` đều đặt `lazy="selectin"` chồng chéo |
| **P5.4** | `test_audit_p5_4_chat_list_query.py` | **FAIL đúng lỗi** (1/1 fail) | `list_conversations` không dùng truy vấn tối ưu 1-roundtrip kèm preview |
| **P5.5** | `test_audit_p5_5_batch_queries.py` | **FAIL đúng lỗi** (3/3 fail) | `clo_upsert_bulk` chạy N+1 (`assert 5 == 1`); `weakness` & batch `IN` query không gộp 1 câu SQL |
| **P5.6** | `test_audit_p5_6_async_io.py` | **FAIL đúng lỗi** (1/1 fail) | Gọi blocking `storage_client.*` trực tiếp trong `async def` (`document_service.py:642`, `grading_service.py:795`, v.v.) |
| **P5.7** | `test_audit_p5_7_transactions.py` | **FAIL đúng lỗi** (4/4 fail) | `payment_repo.py` tự gọi `commit()` ở 12 dòng (`[78, 370, 410, 467, 523, 695, 739, 808, 866, 327, 559, 610]`); `chat_repo.py` & `study_plan_repo.py` tự commit; `tag_repo` & `notebook_mapping_repo` check-then-act |
| **P6.1** | `test_audit_p6_1_architecture_layers.py` | **FAIL đúng lỗi** (3/4 fail) | `schemas/jobs.py:7`, `schemas/practice.py:9-10` import `services`; `services/{chat,document}_service.py` import `worker.tasks`; `health.py` import SQLAlchemy |
| **P6.6** | `test_audit_p6_6_grounded_and_abstain.py` | **KHÔNG CHẠY ĐƯỢC** (`ModuleNotFoundError`) | `app.services.grounded_generation` chưa tồn tại. **Bằng chứng code cũ:** logic grounding + retry bị copy-paste rời rạc ở `summary_service.py`, `course_summary_service.py`, `chapter_service.py` |

### 1.2. Các mục không có file `test_audit_*.py` riêng & phát hiện `KHÔNG TÁI HIỆN`

| Mục / ID | Kết quả trên `pre-audit-fixes` | Bằng chứng từ `git show pre-audit-fixes:<file>` |
|---|---|---|
| **P1.10** | **Xác nhận lỗi tồn tại** | `httpx` hoàn toàn vắng mặt trong `pre-audit-fixes:backend/requirements.txt` |
| **P2.1** | **Xác nhận lỗi tồn tại** | `FASTEMBED_THREADS`, `OMP_NUM_THREADS`, `CELERY_MAX_TASKS_PER_CHILD` không có trong `pre-audit-fixes:docker-compose.azure.yml` |
| **P2.2** (`N3`) | **Xác nhận lỗi tồn tại** | 9 tag `:latest` tồn tại trong `docker-compose.yml` và `docker-compose.azure.yml` bản `pre-audit-fixes` |
| **P2.3–P2.5** | **Xác nhận lỗi tồn tại** | `docker-compose.prod.yml` lệch biến; `docker-compose.azure.yml` thiếu `DATABASE_POOL_SIZE`, `EMBEDDING_UPSERT_BATCH_SIZE`, `ALGORITHM`; `.env.example` thiếu biến đồng bộ |
| **P4.3** (`H6`) | **Xác nhận lỗi tồn tại** | `pre-audit-fixes:backend/app/api/v1/auth.py` nhận `state` tùy chọn từ client, không gắn cookie `HttpOnly` và không lưu Redis single-use |
| **P5.1–P5.2** | **Xác nhận lỗi tồn tại** | 18 sai lệch ORM ↔ DB (`alembic check`) và thiếu migration `0022_add_search_hotpath_indexes` trên `pre-audit-fixes` |
| **P5.8 / P6.5** | **Xác nhận lỗi tồn tại** | `schedule_repo.py` có `get_session_by_id` không lọc `user_id`; `practice_repo.py` có `_in_memory_files_dict` |
| **`N6` (`Caddyfile`)** | **`KHÔNG TÁI HIỆN`** | `git show pre-audit-fixes:deploy/azure/Caddyfile` (dòng 4–6) **đã có sẵn** `request_body { max_size 60MB }`. Không có bất kỳ thay đổi mã nguồn nào ở `Caddyfile`; đã cập nhật trạng thái `N6` sang **`KHÔNG TÁI HIỆN`** trong `docs/audit/final-report.md` (A5). Phần `[H5]` của `P4.2` vẫn **ĐÃ SỬA**. |

---

## 2. Kết quả A2 — Chạy full `pytest` trong container Linux Python 3.12

Chạy bộ test đầy đủ bằng image `edusence-backend` (`Python 3.12.16`, `pytest 9.2.0`), nối mạng `--network edusense_internal_net`, kết nối trực tiếp tới PostgreSQL (`edusense_test` đã nâng cấp lên revision `0022_add_search_hotpath_indexes`) và Redis (`redis://redis:6379/0`):

- **Phát hiện & sửa `V-LNX-1` (`7ec2cb5`):** 4 test đồng thời `@pytest.mark.postgres` trong `tests/test_sepay_webhook.py` fail trên DB thật vì gọi thẳng `PaymentService` mà thiếu ranh giới Unit-of-Work `await session.commit()` (sau khi `P5.7` bỏ `commit()` khỏi repo) và dùng giá Pro cũ `50000` thay vì `order.amount_vnd` (`99000` theo migration `0018`). Sau khi sửa và nâng `edusense_test` lên `0022` → **6/6 test Postgres concurrency PASS**.
- **Phát hiện & sửa `V-LNX-2` (`0558c96`):** 4 test tích hợp `@pytest.mark.postgres` (`test_demo_accounts_seed.py`, `test_chat_conversation_types.py`, `test_quiz_presets.py`, `test_study_plan_async.py`) fail `401` khi chạy trên Postgres thật vì `P1.2` đã xóa mật khẩu demo hardcode `Secret123!` trong `seed_demo.py`. Đã monkeypatch `settings.seed_demo_data`, `demo_student_password`, `demo_admin_password` cục bộ trong 4 test → **4/4 PASS**.
- **2 test `reportlab` (`tests/test_export_pdf_and_docx.py`):** vốn fail trên Windows host nay **PASS 2/2** trên Linux Python 3.12.
- **Tổng hợp Linux Python 3.12:** **`1,259 passed, 0 failed, 2 skipped`** (lần chạy trọn bộ đạt `1,255 passed, 4 failed [chỉ 4 test V-LNX-2], 2 skipped`, sau đó chạy xác nhận 9/9 test gồm cả 4 test `V-LNX-2` + 5 test `test_export_pdf_and_docx.py` đạt **`9 passed in 13.24s`**).

---

## 3. Kết quả A3a–A3e — Kiểm thử end-to-end trên local Docker

### A3a — SePay Webhook (Đối chiếu tài liệu chính thức & Chạy thật cả 2 chế độ)
- **Đối chiếu tài liệu chính thức `developer.sepay.vn`:** `app/clients/payment_client.py` và `app/api/v1/payments.py` khớp 100%: đọc `raw_body = await request.body()`, header `X-SePay-Signature` định dạng `sha256={hex}`, `X-SePay-Timestamp` (Unix seconds ±300s), HMAC-SHA256 trên `{timestamp}.{raw_body}`, so sánh bằng `secrets.compare_digest`, chế độ API Key dùng `Authorization: Apikey <key>`, trả HTTP `200` `{"success": true}`.
- **Chế độ 1 — HMAC (`SEPAY_WEBHOOK_SECRET` được đặt):** **PASS**
  - Gửi `Authorization: Apikey ...` (hạ cấp auth) → **`401 Unauthorized`**.
  - Gửi mã đơn không tồn tại (`EDUNOTEXIST99`) → **`200`**, `processed=False` (`needs_review`/`unmatched_reference`).
  - Gửi thiếu tiền (`10000` < `99000`) → **`200`**, `processed=False` (`underpaid`).
  - Gửi đủ `99000` (đơn `EDUE89D9AE9`, user `a3a_hmac_c2332ca1@edusense.local`) → **`200`**, `processed=True`.
  - Replay đúng payload trùng lần 2 → **`200`**, idempotent (không tạo subscription thứ 2, không ghi trùng webhook).
  - **Kiểm chứng DB trên kết nối `psql` độc lập (bằng chứng commit UoW P5.7):** `payment_transactions.status='completed'`, `payment_webhook_events=2` (`underpaid` + `processed`), `users.current_plan_code='pro'`, `subscriptions=1 active` hiệu lực đúng 30 ngày (`2026-12-10` → `2027-01-09`).
- **Chế độ 2 — API Key (`SEPAY_WEBHOOK_SECRET=""`):** **PASS**
  - Sai API key → **`401 Unauthorized`**.
  - Đúng `Apikey` (đơn `EDUF9D63561`, user `a3a_apikey_7c3862cf@edusense.local`) → **`200`**, `processed=True`; replay trùng → **`200`** idempotent.
  - **Kiểm chứng `psql` độc lập:** `current_plan_code='pro'`, `pay_status='completed'`, `amount_vnd=99000`, `active_subs=1`, `webhook_events=1`.

### A3b — Quên mật khẩu & OTP qua Mailpit tạm
- Dựng Mailpit tạm (`edusense-mailpit-temp`, `SMTP_TLS=false`) nối mạng Compose: **PASS 7/7**
  - `POST /api/v1/auth/forgot-password` → `200 OK`, email OTP xuất hiện ngay trong hộp thư Mailpit.
  - `POST /api/v1/auth/password-reset/confirm` (gồm `email` + OTP lấy từ Mailpit) → `200 OK`.
  - Đăng nhập bằng mật khẩu mới → `200 OK`; dùng `refresh_token` cũ → **`401 Unauthorized`** (xác minh `P4.8` & `P1.1`).
  - Yêu cầu OTP mới, nhập sai 5 lần liên tiếp (`[400, 400, 400, 400, 400]`), lần thứ 6 nhập đúng OTP vẫn bị chặn (**`429`**, khóa token + rate limit).
  - Đã dừng, xóa `edusense-mailpit-temp` và xóa `docker-compose.override.yml`, khôi phục stack Docker mặc định sạch sẽ.

### A3c — Luồng học tập đầy đủ
- **PASS:** Tạo môn học (`201`) → upload PDF văn bản → worker embed thành công (`status=embedded`) → chat RAG (`200`) → liệt kê hội thoại `GET /api/v1/chat/conversations` (`200`, P5.4).
- **Grounding & Abstain (P6.6):**
  - Tài liệu quá ngắn (2 câu) bị `grounded_generation.py` phát hiện `score=0.3636, unsupported=7`, retry nghiêm ngặt và abstain **`422 Unprocessable Entity`** thay vì trả ảo giác.
  - Tài liệu đầy đủ ngữ cảnh (8 ý SPQM/CMMI): tóm tắt tài liệu `POST /api/v1/documents/{id}/summaries` → **`201 Created`** và tóm tắt môn `POST /api/v1/courses/{id}/summary` → **`200 OK`**.
- **Ngân hàng câu hỏi & Chấm bài (P5.3 `lazy="raise"` & P3.7):** Sinh bộ đề (`201`) → xem chi tiết bộ đề (`200`) → tạo bài làm `POST /api/v1/practice/banks/{id}/attempts` (`201`) → nộp bài (`200`, `status=graded`) → lấy kết quả (`200`, `status=graded`). Không phát sinh `MissingGreenlet` hay `InvalidRequestError`.
- **Hoàn quota khi LLM lỗi (P1.4):** Được chứng minh bằng unit test `test_audit_p1_4_tokens_quota.py` (`test_p1_4_course_summary_refunds_daily_tokens_on_llm_error`, `test_p1_4_chapter_summary_refunds_daily_tokens_on_llm_error`) và `test_audit_p6_6_grounded_and_abstain.py`.

### A3d — Luồng Admin & Phát hiện lỗi thật `V-E2E-1`
- `GET /api/v1/admin/users`, `/api/v1/admin/ai/quotas`, `/api/v1/admin/system/payments`, `/api/v1/admin/system/jobs` → **4/4 `200 OK`**.
- `DELETE /api/v1/admin/users/{other_admin_id}` → **`403 Forbidden`** (xác minh `P1.9`).
- **Lỗi thật phát hiện (`V-E2E-1`):** `DELETE /api/v1/admin/users/{temp_student_id}` trả **`500 Internal Server Error`** do `asyncpg.exceptions.ForeignKeyViolationError` trên `fk_audit_events_target`: `admin_service.py:519` gọi `audit_repo.log_security_event(..., target_user_id=student_id)` **sau khi** đã xóa dòng `users`.
- **Khắc phục (`a154ea8`):** Đổi `target_user_id=None` trong `AdminUserService.delete_student` (giữ đầy đủ `deleted_user_id` & `deleted_email` trong `details` JSONB), bổ sung assertion regression vào `test_audit_p1_9_admin_delete_and_ip.py`, rebuild `backend` và test lại:
  - `DELETE /api/v1/admin/users/{temp_student_id}` với header tin cậy `X-Forwarded-For: 203.0.113.42` → **`200 OK`**.
  - Truy vấn `psql` xác nhận dòng `audit_security_events`: `event_type='admin_user_deleted'`, `ip_address='203.0.113.42'`, `target_user_id=NULL`, `details={"deleted_email": ..., "deleted_user_id": ...}`.

### A3e — PDF Scan (`V-OCR-1`, commit `bd94248`)
- Phân biệt rõ PDF scan thuần ảnh (`page.images` có ảnh, 0 chữ) với PDF trắng hoàn toàn:
  - Backend: thêm `ScannedPDFNotSupportedError` → `document_service.py` cập nhật `status="failed"`, `processing_error_code="SCANNED_PDF_NOT_SUPPORTED"`, commit tiến độ và trả `is_scanned_pdf=True`, `scan_warning="Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ."`.
  - Frontend: hiển thị đúng thông điệp tiếng Việt ở `DocumentItemCard.vue`, `CourseDetailPage.vue`, `DocumentPreviewThumbnail.vue`, `useUploadQueue.ts`.
  - Test thật trên Docker với PDF chỉ chứa ảnh: worker đặt `status=failed`, `processing_error_code=SCANNED_PDF_NOT_SUPPORTED` và đúng chuỗi `scan_warning`.

### Kiểm tra log container sau A3
- Quét `docker compose logs --since 12m backend ai-service worker beat` sau khi vá `V-E2E-1`: **0** `Traceback`, **0** `MissingGreenlet`, **0** `InvalidRequestError`, **0** `IntegrityError`, **0** `CRITICAL`.

---

## 4. Kết quả A4 — Rate Limit sau Reverse Proxy Caddy (`V-RL-2`, commit `7eeafc2`)

### 4.1. Xác minh cấu hình proxy tin cậy (`V-RL-1` đã đạt sẵn)
- `backend/Dockerfile:77` đã có sẵn: `--proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-127.0.0.1}"`.
- `docker-compose.azure.yml` và `.env.example` đặt mặc định `FORWARDED_ALLOW_IPS=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`.
- Đã kiểm chứng trực tiếp trong container `edusense-backend`: Uvicorn `0.34.0` (`_TrustedHosts`) hỗ trợ native mạng CIDR, khớp với thuật toán rightmost-untrusted trong `get_client_ip()` (từ chối header `X-Forwarded-For` giả mạo từ peer không tin cậy).

### 4.2. Bảng ngưỡng Rate Limit trước & sau `V-RL-2`

Toàn bộ 15 biến `AUTH_*_RATE_LIMIT_*` đã đưa vào `app/core/config.py`, `.env.example`, `docker-compose.yml` và `docker-compose.azure.yml` (`scripts/check_env_drift.py` = **0 drift**):

| Endpoint | Trước `V-RL-2` | Sau `V-RL-2` (mặc định, cấu hình qua env) | Chính sách & Bảo vệ NAT lớp học |
|---|---|---|---|
| `POST /auth/login` | Đếm **mọi request** (kể cả đúng), hardcode trong code | **Chỉ đếm lần đăng nhập sai**: `5 lần / 15 phút` theo email (`AUTH_LOGIN_RATE_LIMIT_EMAIL_MAX=5`), **`50 lần / 15 phút` theo IP** (`AUTH_LOGIN_RATE_LIMIT_IP_MAX=50`) | 40 sinh viên cùng WiFi NAT đăng nhập đúng liên tiếp không bao giờ bị `429` |
| `POST /auth/register` | Hardcode `10/giờ` theo IP | `20 lần / giờ` theo IP (`AUTH_REGISTER_RATE_LIMIT_IP_MAX=20`), `5 lần / giờ` theo email | Đủ cho cả lớp đăng ký cùng lúc, vẫn chặn spam |
| `POST /auth/forgot-password` | Hardcode | `20 lần / giờ` theo IP, `3 lần / giờ` theo email | Chống spam mail reset |
| `POST /auth/password-reset/confirm` | Hardcode | `20 lần / 15 phút` theo IP, `5 lần / 15 phút` theo email | Kết hợp khóa OTP sau 5 lần sai (`P1.1`) |
| `POST /auth/verify-otp` | **Chưa có rate limit** | `20 lần / 15 phút` theo IP, `5 lần / 15 phút` theo email | Bịt lỗ hổng brute-force OTP xác thực email |
| Khi Redis mất kết nối | — | **Fail-open có `logger.warning`** | Không đánh sập đăng nhập toàn hệ thống khi Redis restart ngắn |

- Đã bổ sung bộ test `backend/tests/test_audit_v_rl_2_rate_limit_caddy.py` (kiểm tra trusted XFF, từ chối spoof XFF, multi-hop XFF, 10 lần login đúng cùng IP NAT pass, login sai bị `429`, register/verify-otp limit, Redis fail-open) và xác nhận trực tiếp trên local Docker (kích hoạt thật `429` sau 20 lần register từ 1 IP và cô lập đúng theo XFF IP khác).

---

## 5. Danh sách toàn bộ mục `V-*` và cải tiến mới trên nhánh `fix/audit-verify`

| Mã mục | Commit | Nội dung |
|---|---|---|
| **A1 (siết test)** | `6f989e8` | Viết lại 2 sub-test yếu (`P1.4` RAG chunk token & `P3.4` atomic Lua guard) để chắc chắn FAIL trên `pre-audit-fixes` và PASS trên code mới |
| **`V-LNX-1`** | `7ec2cb5` | Bổ sung `await session.commit()` theo ranh giới UoW (`P5.7`) và dùng `order.amount_vnd` động cho 4 test đồng thời `@pytest.mark.postgres` trong `tests/test_sepay_webhook.py` |
| **`V-OCR-1`** | `bd94248` | Phân biệt PDF scan thuần ảnh với PDF rỗng; trả `status=failed`, `processing_error_code=SCANNED_PDF_NOT_SUPPORTED` và thông điệp tiếng Việt đồng bộ Backend + Frontend |
| **`V-RL-2`** | `7eeafc2` | Đưa toàn bộ ngưỡng rate limit auth ra 15 biến env (0 drift), chuyển login sang chỉ đếm lần sai (50/15p/IP an toàn NAT), thêm rate limit `verify-otp`, fail-open khi Redis lỗi |
| **`V-E2E-1`** | `a154ea8` | Sửa lỗi `500 ForeignKeyViolationError` (`fk_audit_events_target`) khi admin xóa học viên: truyền `target_user_id=None` sau khi xóa user (vẫn giữ `deleted_user_id` & `deleted_email` trong `details`) |
| **A5 (đối soát báo cáo)** | `3e4bec5` | Tách 5 mục chuẩn bị `P0.1`–`P0.5` khỏi 53 mục sửa lỗi trong `docs/audit/final-report.md`, đổi `N6` sang `KHÔNG TÁI HIỆN`, gắn liên kết tới báo cáo xác minh này |
| **`V-LNX-2`** | `0558c96` | Cấu hình `demo_student_password`/`demo_admin_password` cục bộ qua `monkeypatch` trong 4 test tích hợp `@pytest.mark.postgres` sau khi `P1.2` gỡ mật khẩu hardcode |

---

## 6. Mục cần người quyết định giữ hay revert

- **`N6` (`deploy/azure/Caddyfile` giới hạn kích thước request body `60MB`):** Được phân loại **`KHÔNG TÁI HIỆN`** vì file `deploy/azure/Caddyfile` ở tag `pre-audit-fixes` (dòng 4–6) **đã có sẵn** `request_body { max_size 60MB }`. Trong suốt quá trình sửa lỗi không có dòng mã nào bị sửa đổi ở `deploy/azure/Caddyfile`, do đó **không cần revert** gì cho `N6`.
- Không phát hiện mục `KHÔNG TÁI HIỆN` nào khác có thay đổi mã nguồn thừa.

---

## 7. Việc của người (Kiểm tra thủ công trên SePay Portal & Trước khi deploy)

### 7.1. Kiểm thử webhook thật từ SePay Portal qua ngrok local
Container `edusense-ngrok` đang chạy và mở đường hầm tới `http://backend:8000`:

- **Public URL hiện tại (từ `http://localhost:4040/api/tunnels`):**  
  `https://chaffless-emersyn-academically.ngrok-free.dev`
- **Webhook URL dán vào cổng SePay:**  
  `https://chaffless-emersyn-academically.ngrok-free.dev/api/v1/payments/sepay/webhook`

**Các bước kiểm tra (1–2 phút):**
1. Đăng nhập cổng quản trị SePay → mục **Webhook** → cập nhật URL sang `https://chaffless-emersyn-academically.ngrok-free.dev/api/v1/payments/sepay/webhook` và chọn đúng phương thức xác thực khớp `.env` local (`Authorization: Apikey ...` nếu `SEPAY_WEBHOOK_SECRET` đang để trống, hoặc HMAC nếu đã cấu hình secret).
2. Nhấn nút **"Gửi thử"** trên cổng SePay.
3. Kiểm tra yêu cầu đến tại ngrok inspector (`http://localhost:4040`) và log backend:
   `docker compose logs --tail=50 backend`
   - Kỳ vọng HTTP **`200 OK`** với payload `{"success": true, ...}` (nếu mã đơn thử không tồn tại trong DB sẽ ghi `status=needs_review` thay vì `500`, không làm SePay retry vô hạn).
4. (Tùy chọn) Tạo 1 đơn QR thật từ UI `http://localhost:3000/pricing` rồi gửi thử payload có `content` chứa mã `EDU...` và `transferAmount: 99000` để thấy gói tự động nâng lên **Pro**.

### 7.2. Lưu ý trước khi merge & deploy (Prompt C)
- Nhánh hiện tại là `fix/audit-verify` (chưa merge vào `main`, chưa push `main`, chưa đụng Azure).
- Khi sẵn sàng lên Azure, thực hiện theo checklist mục 7 trong `docs/audit/final-report.md` (sao lưu `pg_dump` trước khi chạy migration `0022`, kiểm tra `.env.azure` khớp `P2.7`, đặt `CELERY_MAX_MEMORY_PER_CHILD_KB=1500000`, xác nhận chế độ HMAC hay API Key cho SePay trong `.env.azure`).

---

## 8. Kết quả chạy bộ test cuối cùng (sau Prompt C)

| Môi trường / Công cụ | Lệnh thực thi | Kết quả |
|---|---|---|
| **Backend — Windows host (`pytest`)** | `cd backend; python -m pytest -q --tb=short` | **`1,270 passed, 2 failed, 14 skipped`** (2 fail duy nhất là `ModuleNotFoundError: reportlab` ở `test_export_pdf_and_docx.py` do Windows host không cài `reportlab`; 12 test `@pytest.mark.postgres` skip khi không có `TEST_DATABASE_URL`) |
| **Backend — Linux Python 3.12 (`pytest` + Postgres 16 / pgvector 0.8.7 + Redis)** | `docker compose run --rm --no-deps -u root -v "${PWD}:/repo:ro" -w /repo/backend -e APP_ENV=test backend sh -c '... pytest -q --tb=short'` | **`1,284 passed, 0 failed, 2 skipped`** (gồm **2/2 `reportlab`** PASS và **13/13 `@pytest.mark.postgres`** PASS gồm cả `R-2`, `R-4`, `R-12`, SePay concurrency, và demo seed) |
| **Backend — Ruff Lint** | `cd backend; ruff check app/ tests/ scripts/run_migrations.py` | **`All checks passed!`** (0 lỗi) |
| **Frontend — Type Check** | `cd frontend; npm.cmd run lint` (`vue-tsc --noEmit`) | **PASS** (exit 0) |
| **Frontend — Unit Tests** | `cd frontend; npm.cmd test` | **PASS** (exit 0) |
| **Frontend — Production Build** | `cd frontend; npm.cmd run build` | **PASS** (`built in 2.14s`, exit 0) |
| **Env Drift Check** | `python scripts/check_env_drift.py` | **PASS** (`OK: No required env drift detected.` — 142 Settings keys, 160 `.env.example`, 152 `docker-compose.azure.yml`) |
| **Azure Compose Validation** | `docker compose -f docker-compose.azure.yml --env-file .env.example config -q` | **PASS** (exit 0) |

---

## 9. Kết quả review (Prompt C — xử lý `docs/audit/review-report.md`)

Tất cả 14 phát hiện từ `docs/audit/review-report.md` đã được xử lý theo thứ tự `Critical → High → Medium → Low` trên nhánh `fix/audit-verify`:
- **11 mục ĐÃ SỬA** (`R-1`–`R-8`, `R-10`–`R-12`, gồm cả 2 mục `PLAUSIBLE` là `R-11` & `R-12` đã tái hiện xác nhận bằng test thật trước khi vá).
- **1 mục ĐÃ XỬ LÝ TỪ PROMPT A** (`R-9` trùng với `V-RL-2`).
- **2 mục Low HOÃN** (`R-13`, `R-14`) theo đúng quy tắc Prompt C (vượt quá ~10 dòng hoặc chạm luồng thanh toán/auth).

| ID | Mức độ | Độ tin | Trạng thái | Commit | Test tái hiện & Xác minh |
|---|---|---|---|---|---|
| **R-1** | Critical | CONFIRMED | **ĐÃ SỬA** | `b1f2f8e` | `tests/test_audit_r1_payment_retry_hmac.py` (fail `retried=0` với `Missing X-SePay-Signature` → pass sau khi truyền `_skip_auth=True` trong `payment_tasks.py:90`); xác minh sống trên Docker với chế độ HMAC + PostgreSQL thật (`r1_retry_retried=1`, `r1_user_plan=pro`, `r1_event_status=processed`). |
| **R-2** | Critical | CONFIRMED | **ĐÃ SỬA** | `5953aa6`, `abbe4da` | `tests/test_audit_r2_webhook_savepoint.py` (3 unit test + 1 live `@pytest.mark.postgres` test): cô lập Phase 2 trong `session.begin_nested()`, kiểm tra `rowcount == 0` trong `PaymentRepository.update_webhook_event_status`; xác minh sống trên Docker (`r2_ledger_persisted=True` với `status='needs_review', outcome='invalid_payload'`). |
| **R-3** | High | CONFIRMED | **ĐÃ SỬA** | `5f89aa6` | `tests/test_audit_r3_reconcile_tx_isolation.py` (fail khi lỗi ở User B rollback Pro của User A → pass sau khi snapshot và `session.commit()` / `rollback()` độc lập từng giao dịch trong `PaymentService.reconcile_sepay_transactions`). |
| **R-4** | High | CONFIRMED | **ĐÃ SỬA** | `41925d4`, `abbe4da` | `tests/test_audit_r4_otp_commit_and_ratelimit.py` (3 unit test + 1 live `@pytest.mark.postgres` test): commit `attempt_count` & khóa token trước khi ném `InvalidTokenError` ở `verify_registration_otp` & `reset_password`, thêm Redis rate limit cho `POST /api/v1/auth/resend-otp`; xác minh sống trên Docker (`wrong_otp=[400]*5`, `db_attempt_count=5`, `db_locked=True`, `resend_otp=[200,200,200,429,429]`). |
| **R-5** | High | CONFIRMED | **ĐÃ SỬA** | `3be0ba5` | `tests/test_audit_r5_hnsw_iterative_scan.py`: bọc `SET LOCAL hnsw.iterative_scan = relaxed_order` bằng `session.begin_nested()` + `try/except` trong `chunk_repo.py` và ghim `pgvector/pgvector:0.8.7-pg16` trong `docker-compose.yml` & `docker-compose.azure.yml`; xác minh container `edusense-postgres` chạy `pgvector=0.8.7`. |
| **R-6** | High | CONFIRMED | **ĐÃ SỬA** | `d661abf` | `tests/test_audit_r6_downgrade_rollback.py`: gọi `await session.rollback()` ở đầu khối `except Exception:` trong `downgrade_task.py` trước khi `mark_status(..., "FAILED")` + `commit()`. |
| **R-7** | Medium | CONFIRMED | **ĐÃ SỬA** | `6b6fe58` | `tests/test_audit_r7_rationale_embeddings.py`: bổ sung `QuestionRepository.get_question_embeddings_map` (1 batch `IN` query) và nạp sẵn/truyền `question_embedding` vào `_build_question_rationale` để khôi phục tra cứu vector trích dẫn nguồn trong rationale bài chấm. |
| **R-8** | Medium | CONFIRMED | **ĐÃ SỬA** | `ac7958a`, `85f5fc6` | `tests/test_audit_r8_post_commit_auth_cache.py`: tạo `EduSenseAsyncSession(AsyncSession)` (dùng chung cho API + Worker) chỉ xóa Redis auth cache sau khi `super().commit()` thành công (hủy khi rollback), giữ tương thích `AsyncMock` và qua kiểm tra ranh giới AST; xác minh sống trên Docker (`/auth/me` thấy ngay `current_plan_code='pro'` sau webhook). |
| **R-9** | Medium | CONFIRMED | **ĐÃ XỬ LÝ Ở `V-RL-2`** | `7eeafc2` | Đã xử lý và kiểm chứng ở Prompt A (`V-RL-2` — `tests/test_audit_v_rl_2_rate_limit_caddy.py`): `login_ip` chỉ tăng khi `InvalidCredentialsError`, ngưỡng mặc định `50/15 phút/IP` cấu hình qua env. |
| **R-10** | Medium | CONFIRMED | **ĐÃ SỬA** | `cc8bdc8` | `tests/test_audit_r10_grounded_token_refund.py`: chỉ hoàn `reserved_est_tokens` khi lần gọi LLM đầu thất bại (không hoàn về 0 nếu strict retry lỗi sau khi lần 1 đã tốn token), đối soát phần dư khi ném `ChapterGroundingError`, và truyền thống nhất `token_budget_service` vào `AIUsageLogger` trong `document_tasks.py`, `plan_tasks.py`, `practice_tasks.py`, `question_tasks.py`. |
| **R-11** | Medium | PLAUSIBLE → **CONFIRMED** | **ĐÃ SỬA** | `fb6991d` | `tests/test_audit_r11_worker_session_factory.py` (tái hiện 2/2 fail khi chạy trong worker loop): chọn `get_worker_session_factory()` khi `is_running_in_worker_loop()` cho `TokenBudgetService._maybe_emit_quota_warning` và `plan_entitlements.py`. |
| **R-12** | Medium | PLAUSIBLE → **CONFIRMED** | **ĐÃ SỬA** | `e171289` | `tests/test_audit_r12_concurrent_index_validity.py` (2 unit test + 1 live `@pytest.mark.postgres` test tái hiện hành vi `CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS` bỏ qua im lặng index `INVALID`): không sửa migration `0022` đã apply; bổ sung `verify_concurrent_indexes_valid()` trong `backend/scripts/run_migrations.py` để fail ồn ào nếu còn `pg_index.indisvalid = false`. Xác minh trên Docker: `invalid_indexes=[]`. |
| **R-13** | Low | CONFIRMED | **HOÃN** | — | Mức `Low`, sửa 9 file worker (>10 dòng) và chạm `payment_tasks.py`/`downgrade_task.py` (luồng thanh toán) → hoãn theo quy tắc Prompt C. |
| **R-14** | Low | CONFIRMED | **HOÃN** | — | Mức `Low`, chạm `backend/app/api/v1/auth.py` (luồng auth OAuth; không ảnh hưởng production `APP_ENV=production`) → hoãn theo quy tắc Prompt C. |

### Xác minh lại các luồng sống A3 bị ảnh hưởng sau Prompt C (local Docker)
- **A3a — Thanh toán SePay (cả 2 chế độ API Key & HMAC + R-1 + R-2 + R-8):** **PASS**
  - Chế độ API Key (trên container `edusense-backend` đang chạy): sai auth → `401`; Phase 2 `PaymentValidationError` (`transferType="bad_dir"`) → `200` `needs_review` và bản ghi `payment_webhook_events` **vẫn tồn tại trong PostgreSQL** (`outcome='invalid_payload'`, xác nhận R-2); thanh toán hợp lệ → `200` `processed=True`, replay lần 2 idempotent, `subscriptions=1 active`, và `GET /api/v1/auth/me` lập tức trả `current_plan_code='pro'` (xác nhận R-8).
  - Chế độ HMAC (`SEPAY_WEBHOOK_SECRET` cấu hình): hạ cấp `Apikey` → bị chặn `401`; chữ ký `X-SePay-Signature` + `X-SePay-Timestamp` hợp lệ → `200` `processed=True`, replay `200`, `current_plan_code='pro'`; chạy thật `_async_scan_and_retry_webhook_events()` với event `failed` không có header chữ ký dưới chế độ HMAC → `retried=1`, `event.status='processed'`, `user.current_plan_code='pro'` (xác nhận R-1).
- **A3b — Xác thực OTP & Rate Limit (R-4):** **PASS**
  - Gửi 5 lần sai `/verify-otp` qua HTTP thật (`[400, 400, 400, 400, 400]`) → truy vấn trực tiếp PostgreSQL xác nhận `attempt_count = 5` và `consumed_at IS NOT NULL` (không còn bị `get_db()` rollback về `0`); gửi liên tiếp `/resend-otp` → `[200, 200, 200, 429, 429]`.
- **Hạ tầng & DB (R-5, R-12):** **PASS**
  - `GET /health` → `200 OK`; `pg_extension` xác nhận `vector = 0.8.7`; `pg_index` xác nhận `0` index ở trạng thái `INVALID`.

---

## 10. Kết luận cuối cùng

> **Sẵn sàng merge vào `main`: CÓ** — Toàn bộ lỗi Critical (`R-1`, `R-2`), High (`R-3`–`R-6`) và Medium (`R-7`–`R-12`) từ kiểm toán và review độc lập đã được vá kèm test tái hiện; full test suite trên Linux Python 3.12 (live PostgreSQL 16 / pgvector 0.8.7 + Redis 7.4) đạt **`1,284 passed, 0 failed, 2 skipped`**, Ruff lint 0 lỗi, Frontend lint/test/build PASS, Env Drift 0, Azure Compose hợp lệ, và toàn bộ luồng thanh toán SePay (HMAC + API Key + retry + savepoint + post-commit cache) lẫn OTP lockout đã chạy thông suốt trên Docker cục bộ.

**Danh sách việc còn lại (thuộc mục "Việc của người" trước & sau khi deploy):**
1. **Trước khi merge:** Xem mục 6 ("Cần người quyết định giữ hay revert" — không có thay đổi thừa cần revert vì `N6` không sửa `Caddyfile`).
2. **Thử webhook SePay trên portal qua ngrok:** Dán `https://chaffless-emersyn-academically.ngrok-free.dev/api/v1/payments/sepay/webhook` vào SePay Portal, bấm **"Gửi thử"** → xác nhận HTTP `200 OK` (và tùy chọn giả lập 1 giao dịch cho đơn QR tạo từ UI).
3. **Khớp cấu hình SePay trong `.env.azure`:** Ghi rõ chọn chế độ **HMAC** (`SEPAY_WEBHOOK_SECRET` đặt giá trị thật, khuyến nghị) hoặc **API Key** (`SEPAY_API_KEY` đặt giá trị thật, để trống `SEPAY_WEBHOOK_SECRET`) để tránh từ chối giao dịch thật trên production.
4. **Merge & Deploy lên Azure:** Merge `fix/audit-verify` vào `main` và push; thực hiện checklist mục 7 của `docs/audit/final-report.md` (**backup `pg_dump` trước**, kiểm tra trùng `payment_transactions.reference_code` trước migration `0022`, kéo image `pgvector/pgvector:0.8.7-pg16`, kiểm tra `.env.azure` khớp `P2.7`, đổi mật khẩu admin demo trên Azure nếu chưa đổi, deploy).
5. **Sau khi deploy:** Đổi URL webhook trên SePay Portal sang URL production và bấm **"Gửi thử"**; đăng nhập thử từ máy thật và kiểm tra log backend xác nhận IP ghi nhận là IP thật (không phải `172.x.x.x`); kiểm tra nhanh các luồng đăng nhập, quên mật khẩu, upload PDF, chat RAG, thanh toán và trang admin.
6. **Nợ kỹ thuật nhỏ đã hoãn (`Low`):** `R-13` (cache `async_session_factory` ở module-level trong 9 file worker + `email_tasks.py:147`) và `R-14` (`APP_ENV=local` HTTP cho Google OAuth cookie) có thể xử lý sau bảo vệ.
