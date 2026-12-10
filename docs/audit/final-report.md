# Báo cáo tổng kết sửa lỗi sau kiểm toán — EduSense (Chế độ liền mạch)

> **Nhánh thực hiện:** `fix/audit-phase-6` (chuỗi nhánh kế tiếp `main` → `fix/audit-phase-1` → `fix/audit-phase-2` → `fix/audit-phase-3` → `fix/audit-phase-4` → `fix/audit-phase-5` → `fix/audit-phase-6`; nhánh xác minh bổ sung: `fix/audit-verify`)  
> **Tag quay lui:** `pre-audit-fixes` (`8cc316c`) · `pre-refactor` (`5867040`)  
> **Phạm vi môi trường:** 100% thực thi trên máy cục bộ và `docker-compose.yml` local — **tuyệt đối không truy cập Azure, không đọc/in/commit `.env` hay `.env.azure`, chưa merge về `main` và chưa push lên remote**.  
> **Xác minh hậu kiểm toán:** Đã được xác minh bởi `docs/audit/verification-report.md`.

---

## 1. Tóm tắt tổng quan

| Nhóm hạng mục | Số lượng | Danh sách chi tiết |
|---|---|---|
| **Phần 0 — Chuẩn bị (tách riêng)** | **5 mục** | `P0.1`–`P0.5` (snapshot/tag, baseline, kiểm tra môi trường — không gộp vào số mục sửa lỗi) |
| **Phần 1–6 — ĐÃ SỬA** | **50 / 53 mục** | `P1.1`–`P1.10` (10), `P2.1`–`P2.7` (7), `P3.1`–`P3.11` & `P3.13` (12), `P4.2`–`P4.8` (7), `P5.1`–`P5.8` (8), `P6.1`–`P6.6` (6) |
| **Phần 1–6 — HOÃN (theo mặc định 0b)** | **3 / 53 mục** | `P3.12` (OCR PDF scan — đã bổ sung thông báo lỗi `SCANNED_PDF_NOT_SUPPORTED` ở `V-OCR-1`), `P4.1` (bật chặn `ai_data_consent`), `P6.7` (tách 2 God service) |
| **KHÔNG TÁI HIỆN (mức ID Phụ lục A)** | **1 ID** | `N6` (`deploy/azure/Caddyfile` đã có `request_body { max_size 60MB }` từ trước ở `pre-audit-fixes:deploy/azure/Caddyfile:4-6`; `P4.2` vẫn **ĐÃ SỬA** cho `[H5]` magic bytes + chunked reader) |
| **Cổng kiểm tra (Phase Gates)** | **7/7 ĐẠT** | `P1-GATE`, `P2-GATE`, `P3-GATE`, `P4-GATE`, `P5-GATE`, `P6-GATE`, `P7-FINAL` |

- **Độ phủ kiểm thử Backend (`pytest`):** tăng từ **`1143 passed, 2 failed, 11 skipped`** (baseline `docs/audit/baseline.txt`) lên **`1243 passed, 2 failed, 11 skipped`** (**+100 test mới**, **0 regression**). Hai test fail cố hữu là `tests/test_export_pdf_and_docx.py` do Python host Windows chưa cài `reportlab` (đã có trong `backend/requirements.txt` khi build Docker).
- **Lint Backend:** `ruff check app/ tests/` trả về **0 lỗi**.
- **Frontend:** `npm run lint` (`vue-tsc --noEmit`), `npm test` và `npm run build` đều **PASS 100%**.
- **Migration & Schema:** `alembic upgrade head` tới `0022_add_search_hotpath_indexes`, `alembic check` trả về **`No new upgrade operations detected.`**, `downgrade -1` ↔ `upgrade head` chạy sạch.

---

## 2. Bảng truy vết đầy đủ Phụ lục A (Mọi ID → Trạng thái, Commit, Test)

### 2.1. Báo cáo 1 — Danh sách ưu tiên (`H1`–`H18`, `M1`–`M8`, `L1`–`L4`)

| ID | Phát hiện | Mục sửa | Trạng thái | Commit | Kiểm chứng / Test |
|---|---|---|---|---|---|
| **H1** | Brute-force OTP đặt lại mật khẩu, bộ đếm sai không tăng, không rate limit | `P1.1` | **ĐÃ SỬA** | `b71442b` | `tests/test_audit_p1_1_password_reset_otp.py`, `tests/test_auth_password_reset.py` |
| **H2** | `Role.users` `lazy="selectin"` tải toàn bảng `users` | `P1.7` | **ĐÃ SỬA** | `6679967` | `tests/test_audit_p1_7_role_users_lazy_raise.py` |
| **H3** | `require_ai_data_consent` fail-open, chưa gắn route | `P4.1` | **HOÃN** | — | Grep toàn repo xác nhận frontend chưa có luồng consent; hoãn theo mặc định 0b |
| **H4** | `enforce_production_security` bỏ sót dev default & CORS `*` | `P2.7` | **ĐÃ SỬA** | `e622e54` | `tests/test_audit_p2_7_prod_security.py` |
| **H5** | Upload thiếu magic bytes, đọc cả file vào RAM | `P4.2` | **ĐÃ SỬA** | `cd0e243`, `f4bbfd0` | `tests/test_audit_p4_2_upload_validation.py`, `tests/test_documents.py`, `tests/test_nr04_file_submission.py` |
| **H6** | Google OAuth thiếu `state` | `P4.3` | **ĐÃ SỬA** | `d03e3cd` | `tests/test_auth_login.py` (cookie `HttpOnly` + Redis single-use `state`), smoke test live |
| **H7** | `change_password` không thu hồi session, Argon2 blocking, access token cũ còn sống | `P1.8`, `P4.8` | **ĐÃ SỬA** | `31338a5`, `6588968` | `tests/test_audit_p1_8_change_password_and_argon2.py`, `tests/test_audit_p4_8_token_invalidation.py`, smoke test live (`401` cho token cũ) |
| **H8** | Prompt injection, bypass sanitizer ở NotebookLM | `P4.4` | **ĐÃ SỬA** | `31677f4` | `tests/test_audit_p4_4_prompt_injection.py` (kèm benchmark 20 câu học thuật 0% false positive) |
| **H9** | `GroundingChecker` loopback HTTP trong AI Service | `P3.7` | **ĐÃ SỬA** | `d6bfafe` | `tests/test_audit_p3_7_ai_service_local_embedding.py` |
| **H10** | Ghi usage 2 lần, cộng trùng token; pool sai ở worker | `P1.4`, `P3.3` | **ĐÃ SỬA** | `7f91069`, `6bb542b`, `6f989e8` | `tests/test_audit_p1_4_tokens_quota.py` (đã siết test ở A1), `tests/test_audit_p3_3_worker_engine.py` |
| **H11** | Transaction dài suốt document ingestion | `P3.5` | **ĐÃ SỬA** | `24360bb` | `tests/test_audit_p3_5_ingestion_tx.py` |
| **H12** | Blocking MinIO/extract trong `async def` | `P5.6` | **ĐÃ SỬA** | `bc4f979` | `tests/test_audit_p5_6_async_io.py` (AST guardrail) |
| **H13** | Thiếu GIN, `hnsw.iterative_scan`, index hot-path | `P5.2` | **ĐÃ SỬA** | `239103d` | Migration `0022_add_search_hotpath_indexes`, `EXPLAIN` xác nhận Index/Bitmap Scan, `alembic downgrade -1` & `upgrade head` |
| **H14** | Eager-loading chồng chéo `PracticeAttempt` / `QuestionBank` | `P5.3` | **ĐÃ SỬA** | `15a9540` | `tests/test_audit_p5_3_eager_loading.py` |
| **H15** | Sai tên task `handle_summarize`, thiếu time limit, retry vô hiệu, idempotency Beat | `P1.5`, `P3.4` | **ĐÃ SỬA** | `78614fb`, `a1ab24b`, `fba6c77` | `tests/test_audit_p1_5_celery_task_registry.py`, `tests/test_audit_p3_4_celery_limits_idempotency.py` |
| **H16** | Race `TaskIdempotencyRepository.acquire`, cross-loop `AIRequestClient` | `P3.4`, `P3.10` | **ĐÃ SỬA** | `a1ab24b`, `ed2e4cc`, `6f989e8` | `tests/test_audit_p3_4_celery_limits_idempotency.py` (đã siết Lua atomic test ở A1), `tests/test_audit_p3_10_sync_image_ocr_loop.py` |
| **H17** | Token RAG chunk = 0; thiếu `httpx` trong `requirements.txt` | `P1.4`, `P1.10` | **ĐÃ SỬA** | `7f91069`, `be01771` | `tests/test_audit_p1_4_tokens_quota.py`, Docker build `requirements.txt` |
| **H18** | Vi phạm layering (`health.py`, `TaskQueueClient`, `schemas/` → `services/`) | `P6.1` | **ĐÃ SỬA** | `7adfa9f` | `tests/test_audit_p6_1_architecture_layers.py` (AST guardrail) |
| **M1** | Lộ `str(exc)` và Pydantic `"input"`; rơi `exc.headers` | `P4.5` | **ĐÃ SỬA** | `bb606c9` | `tests/test_audit_p4_5_error_sanitization.py` |
| **M2** | Header injection `Content-Disposition`; `X-Correlation-ID` gây 500 | `P4.6`, `P1.6` | **ĐÃ SỬA** | `962bfb7`, `80c8663` | `tests/test_audit_p4_6_content_disposition.py`, `tests/test_audit_p1_6_correlation_id.py` |
| **M3** | SePay HMAC downgrade; admin xóa admin; IP audit; `enforce_quota=False`, `image_base64` | `P1.3`, `P1.9`, `P3.8` | **ĐÃ SỬA** | `abd1efb`, `9f3826f`, `419944d`, `a154ea8` | `tests/test_audit_p1_3_sepay_webhook_auth.py`, `tests/test_audit_p1_9_admin_delete_and_ip.py` (kèm `V-E2E-1` sửa FK `target_user_id=None`), `tests/test_audit_p3_8_quota_default_and_image_limit.py` |
| **M4** | 10 `AsyncEngine` không dispose; rò rỉ pool HTTP/Redis; CB thừa round-trip | `P3.3`, `P3.9` | **ĐÃ SỬA** | `6bb542b`, `29a5fbb`, `fba6c77` | `tests/test_audit_p3_3_worker_engine.py`, `tests/test_audit_p3_9_circuit_breaker_and_pools.py` |
| **M5** | N+1 reminder; upsert CLO/Weakness; batch query; `list_conversations` | `P3.6`, `P5.5`, `P5.4` | **ĐÃ SỬA** | `22b99b2`, `b6af82c`, `68518e2` | `tests/test_audit_p3_6_reminder_batch_and_queue.py`, `tests/test_audit_p5_5_batch_queries.py`, `tests/test_audit_p5_4_chat_list_query.py` |
| **M6** | Repo tự `commit()`; index trùng | `P5.7`, `P5.2` | **ĐÃ SỬA** | `e019a9c`, `4034916`, `239103d` | `tests/test_audit_p5_7_transactions.py`, `tests/test_sepay_webhook.py` |
| **M7** | Nuốt exception; logic trong router; envelope lệch | `P3.13`, `P6.2` | **ĐÃ SỬA** | `6e4b353`, `b8b1cd4` | `tests/test_token_budget_and_failover.py`, `tests/test_sepay_webhook.py`, `tests/test_admin_accounts.py`, `tests/test_admin_quotas.py` (giữ nguyên envelope theo 0b) |
| **M8** | `_run_async` x12; sync provider chết; summary/chat trùng; God services | `P3.2`, `P6.3`, `P6.6`, `P6.7` | **ĐÃ SỬA** (`P3.2`/`P6.3`/`P6.6`) · **HOÃN** (`P6.7`) | `ed3470a`, `72a7ce9`, `f437cc6` | `tests/test_audit_p3_2_async_runner.py`, `tests/test_gemini_adapter.py`, `tests/test_audit_p6_6_grounded_and_abstain.py` (`P6.7` hoãn theo 0b) |
| **L1** | `avatar_url`; `TokenBudgetService` bắt hẹp `RedisError` | `P4.7`, `P3.13` | **ĐÃ SỬA** | `d79e0a5`, `6e4b353` | `tests/test_audit_p4_7_avatar_url.py`, `tests/test_token_budget_and_failover.py` |
| **L2** | Thiếu `embedding_adapter` ở `/internal/v1/grade`; cookie NotebookLM đồng bộ | `P3.7`, `P3.11` | **ĐÃ SỬA** | `d6bfafe`, `2bb442d` | `tests/test_audit_p3_7_ai_service_local_embedding.py`, `tests/test_notebooklm_provider.py` |
| **L3** | Dead repo methods; `SELECT` thừa; test double trong `PracticeRepository` | `P5.8`, `P6.5`, `P6.3` | **ĐÃ SỬA** | `5d62067`, `cbe2e83`, `72a7ce9` | `tests/test_practice_attempts.py`, `tests/test_essay_grading.py`, `tests/test_question_generation.py` |
| **L4** | Helper trùng, alias OpenAPI, hằng số chết, `pytesseract` | `P6.4`, `P6.3`, `P3.12` | **ĐÃ SỬA** (`P6.4`/`P6.3`) · **HOÃN** (`P3.12`) | `ed1d900`, `72a7ce9` | OpenAPI alias check OK, `tests/test_admin_quotas.py`, `tests/test_question_generation.py` |

### 2.2. Báo cáo 1 — Chi tiết Nhóm 1–3 không có ID riêng

| Phát hiện | Mục sửa | Trạng thái | Commit |
|---|---|---|---|
| `numpy`/`kombu` khai báo nhưng không import trực tiếp | `P6.3` | **ĐÃ SỬA** (giữ pin dependency bắc cầu kèm comment giải thích) | `72a7ce9` |
| `ai_client.py` tự viết lại CircuitBreaker; `RemoteNotebookLMClient` tạo mới mỗi request | `P3.9` | **ĐÃ SỬA** | `29a5fbb` |
| `shutdown_email_executor` rỗng vẫn được gọi trong lifespan | `P6.3` | **ĐÃ SỬA** | `72a7ce9` |
| Chỉ `summary_service` hoàn token khi lỗi | `P1.4`, `P6.6` | **ĐÃ SỬA** | `7f91069`, `f437cc6` |
| `chat_service` lặp khối `abstain`, trùng retrieval gate | `P6.6` | **ĐÃ SỬA** | `f437cc6` |
| 6 Protocol không dùng trong `interfaces.py` | `P6.3` | **ĐÃ SỬA** | `72a7ce9` |
| `queue_client.send_task` đồng bộ trên request path | `P3.11` | **ĐÃ SỬA** | `2bb442d` |
| `circuit_breaker.py` GET+DEL mỗi call, TTL probe 30s < Ollama 75s | `P3.9` | **ĐÃ SỬA** | `29a5fbb` |
| `redis_client.py` ghi đè pool không `aclose()` | `P3.9` | **ĐÃ SỬA** | `29a5fbb` |
| `jev_adapter`/`payment_client` tạo `httpx.AsyncClient` mỗi request | `P3.9` | **ĐÃ SỬA** | `29a5fbb` |
| `usage_logger.py` global `QueuePool` trong prefork | `P3.3` | **ĐÃ SỬA** | `6bb542b` |
| `tag_repo.py`, `notebook_mapping_repo.py` check-then-act | `P5.7` | **ĐÃ SỬA** | `e019a9c` |
| `plan_entitlements`/`quota_service`/`token_budget_service` nuốt lỗi | `P3.13` | **ĐÃ SỬA** | `6e4b353` |
| Reminder: rollback dedup gây gửi email trùng | `P3.6` | **ĐÃ SỬA** | `22b99b2` |
| `schedule_repo.get_session_by_id` không lọc `user_id` | `P5.8` | **ĐÃ SỬA** | `5d62067` |
| `ai_service/main.py` chưa `close_ai_client()` khi shutdown | `P3.7` | **ĐÃ SỬA** | `d6bfafe` |

### 2.3. Báo cáo 2 (`R2.1`–`R2.7`) & Rà soát chéo (`N1`–`N7`)

| ID | Phát hiện | Mục sửa | Trạng thái | Commit | Kiểm chứng |
|---|---|---|---|---|---|
| **R2.1** | Celery task chết `sync_course_document_to_notebooklm_task` | `P3.1` | **ĐÃ SỬA** | `e7da6d9` | `tests/test_audit_p3_1_dead_notebook_task.py` (giữ nguyên NotebookLM chat failover) |
| **R2.2** | 10 field `Settings` không được đọc | `P2.6` | **ĐÃ SỬA** | `84ac5b1` | `tests/test_audit_p2_6_settings_unused_fields.py` |
| **R2.3** | `docker-compose.prod.yml` lệch ~75 biến | `P2.3` | **ĐÃ SỬA** | `ca53900` | Gắn `# DEPRECATED — dùng docker-compose.azure.yml` (giữ file vì `test_architecture_compliance_v15.py` tham chiếu) |
| **R2.4** | `docker-compose.yml` / `azure` thiếu 7 biến | `P2.4` | **ĐÃ SỬA** | `b020214` | `docker compose -f docker-compose.azure.yml --env-file .env.example config -q` (exit 0) |
| **R2.5** | `.env.example` thiếu 5+ biến | `P2.5` | **ĐÃ SỬA** | `b7d366f` | `python scripts/check_env_drift.py` → `OK: No required env drift detected.` |
| **R2.6** | fastembed: 4 bản ONNX, thread contention, thiếu `max-tasks-per-child` | `P2.1` | **ĐÃ SỬA** | `5f25487` | `FASTEMBED_THREADS=1`, `OMP_NUM_THREADS=1`, `TOKENIZERS_PARALLELISM=false`, `CELERY_MAX_TASKS_PER_CHILD=100` |
| **R2.7** | 18 sai lệch index/constraint ORM ↔ DB | `P5.1` | **ĐÃ SỬA** | `22b521c` | `alembic check` → `No new upgrade operations detected.` |
| **N1** | Seed tài khoản demo trong lifespan API | `P1.2` | **ĐÃ SỬA** | `eb61b82` | `tests/test_audit_p1_2_demo_seed.py`, log container `edusense-migration` |
| **N2** | Khóa SePay mặc định rỗng trong compose azure | `P1.3` | **ĐÃ SỬA** | `abd1efb` | `tests/test_audit_p1_3_sepay_webhook_auth.py`, live webhook không auth → `401` |
| **N3** | Image dùng `:latest` | `P2.2` | **ĐÃ SỬA** | `0b4817f` | 0 chuỗi `:latest` trong `docker-compose.azure.yml` |
| **N4** | Hai bản code khác nhau | `P0.1` | **ĐÃ SỬA** | `8cc316c` | Snapshot commit + tag `pre-audit-fixes` |
| **N5** | Đường OCR PDF scan có thể hỏng | `P3.12` | **HOÃN** | — | Xác minh PDF scan trả 0 ký tự; ghi 3 phương án ở mục 4 bên dưới |
| **N6** | Caddy chưa giới hạn kích thước request body | `P4.2` | **KHÔNG TÁI HIỆN** | — | `git show pre-audit-fixes:deploy/azure/Caddyfile` (dòng 4–6) đã có sẵn `request_body { max_size 60MB }`; 0 thay đổi mã nguồn ở `Caddyfile` (phần `[H5]` của `P4.2` vẫn **ĐÃ SỬA**) |
| **N7** | Chưa xác minh login/register có rate limit | `P1.1` | **ĐÃ SỬA** | `b71442b` | Redis rate limit IP/email cho register, login và password-reset |

---

## 3. Quyết định mặc định đã áp dụng (Người vận hành cần xem lại)

| Mục | Quyết định mặc định (0b) đã áp dụng | Điều cần xác nhận trước khi deploy |
|---|---|---|
| **P1.3** (`[N2][M3]`) | Giữ cả 2 cơ chế xác thực webhook SePay (`Apikey` và `HMAC-SHA256`), **nhưng** khi `SEPAY_WEBHOOK_SECRET` đã cấu hình thì **bắt buộc HMAC** (cấm hạ cấp xuống API key); từ chối khóa rỗng/header rỗng. | Xác nhận cấu hình webhook thực tế trên portal SePay có gửi header chữ ký HMAC hay chỉ dùng `Authorization: Apikey ...` để điền đúng biến trong `.env.azure`. |
| **P2.3** (`[R2.3]`) | Giữ lại `docker-compose.prod.yml` kèm cảnh báo `# DEPRECATED — dùng docker-compose.azure.yml` vì `tests/test_architecture_compliance_v15.py` đang đọc file này. | Nếu muốn xóa hẳn sau bảo vệ, cập nhật `test_architecture_compliance_v15.py` sang đọc `docker-compose.azure.yml`. |
| **P3.12** (`[N5]`) | Không cài thêm `tesseract-ocr` và không tự bật `ENABLE_GEMINI_OCR=true` (tránh tăng kích thước image & chi phí API). | Chọn 1 trong 3 phương án ở mục 4 bên dưới nếu cần hỗ trợ PDF scan. |
| **P3.13** (`[M7][L1]`) | Giữ nguyên chính sách hiện hành (quota/token reservation **fail-closed**, cache policy **fail-open** về giá trị mặc định) và bổ sung `logger.warning` thống nhất qua `REDIS_ERRORS`. | Không cần đổi nếu hài lòng với hành vi degrade an toàn khi Redis mất kết nối tạm thời. |
| **P4.1** (`[H3]`) | **Không** bật `Depends(require_ai_data_consent)` ở chế độ fail-closed vì `frontend/src` hiện chưa có màn hình/nút cấp đồng ý AI (0 tham chiếu `ai_data_consent`). | Cần bổ sung modal/checkbox consent trên frontend + backfill cho user cũ trước khi kích hoạt enforcement. |
| **P4.8** (`[H7]`) | Khi Redis lỗi lúc kiểm tra `token_invalid_before:{user_id}` trong `get_current_user`, áp dụng **fail-open có `logger.warning`** để không làm sập toàn bộ API khi Redis restart ngắn. | Có thể đổi sang fail-closed sau khi có Redis HA nếu yêu cầu bảo mật cao hơn. |
| **P6.2** (`[M7]`) | Chỉ bổ sung `response_model` mô tả đúng payload hiện có trên các admin route; **không** thay đổi cấu trúc response envelope để tránh breaking change trên frontend. | Thống nhất envelope toàn cục ở sprint sau nếu cần. |
| **P6.4** (`[L4]`) | Đặt `include_in_schema=False` cho alias router `/api/v1/admin/quotas` và `/api/v1/admin/payments` + `/jobs/{id}/retry` thay vì xóa hẳn (vì `frontend/src/api/admin.ts` vẫn gọi `/api/v1/admin/quotas`). | Có thể bỏ alias sau khi frontend chuyển hẳn sang `/api/v1/admin/ai/quotas`. |
| **P6.7** (`[M8]`) | Hoãn tách 2 God service (`question_generation_service.py` 3.278 dòng, `grading_service.py` 2.275 dòng) do môi trường local không có `pytest-cov` để chứng minh coverage ≥ 60%. | Chỉ refactor sau buổi bảo vệ khi đã cài `pytest-cov` và đạt coverage characterization ≥ 60%. |

---

## 4. Các mục `HOÃN` và lý do

1. **`P3.12` · `[N5]` — Đường OCR cho PDF scan (ảnh không có lớp text):**
   - **Hiện trạng xác minh:** PDF thuần ảnh trả về 0 ký tự (`EmptyDocumentError`). `pytesseract` và gói hệ điều hành `tesseract-ocr` không có trong `backend/requirements.txt` và `backend/Dockerfile`; `ENABLE_GEMINI_OCR=false` mặc định.
   - **3 phương án để người vận hành chọn sau này:**
     - *Phương án A (nhẹ image, có phí API):* đặt `ENABLE_GEMINI_OCR=true` (có sẵn guard trong `extraction_service.py` & `gemini_adapter.py`).
     - *Phương án B (offline, tăng ~150–250 MB image + RAM):* cài `tesseract-ocr`, `tesseract-ocr-vie`, `pytesseract` vào `Dockerfile`/`requirements.txt`.
     - *Phương án C (khuyến nghị trước bảo vệ):* giữ nguyên và thông báo rõ trên UI chỉ hỗ trợ PDF có lớp văn bản (text-selectable PDF).
2. **`P4.1` · `[H3]` — Enforcement `ai_data_consent`:**
   - **Hiện trạng xác minh:** Backend đã có cột `User.ai_data_consent`, endpoint `/api/v1/users/me/ai-consent` và hàm `require_ai_data_consent` nhưng chưa gắn vào route nào; `UserDTO`/`auth_cache` chưa mang trường này và `frontend/src` có **0 tham chiếu** `ai_data_consent`. Bật fail-closed ngay sẽ trả `403` cho toàn bộ tài khoản đang dùng trước buổi bảo vệ.
3. **`P6.7` · `[M8]` — Tách God service (`question_generation_service.py` & `grading_service.py`):**
   - **Lý do:** `pytest-cov` không được cài trong môi trường kiểm thử (`ModuleNotFoundError: No module named 'pytest_cov'`), không thể đo coverage đạt ngưỡng ≥ 60% theo yêu cầu mục 0b; rủi ro hồi quy cao nếu tách hai service lõi > 5.500 dòng ngay trước bảo vệ.

---

## 5. Ảnh hưởng Frontend (Đã cập nhật đồng bộ trong cùng commit)

Chỉ có **5 file frontend** thay đổi (`+25 / -2` dòng), toàn bộ đã vượt qua `vue-tsc --noEmit`, `npm test` và `npm run build`:

1. **`P1.1` (Password Reset OTP gắn `email`):**
   - `frontend/src/types/auth.ts`: bổ sung `email: string` vào `PasswordResetConfirmPayload`.
   - `frontend/src/features/auth/ForgotPasswordPage.vue`: truyền `?email=...` sang trang đặt lại mật khẩu.
   - `frontend/src/features/auth/ResetPasswordPage.vue`: bổ sung ô nhập/hiển thị `email` và gửi kèm trong payload xác nhận OTP.
2. **`P1.8` (Đổi mật khẩu cấp cặp token mới):**
   - `frontend/src/api/auth.ts`: đọc `access_token` và `refresh_token` mới trả về từ `POST /api/v1/auth/change-password` để cập nhật phiên đăng nhập ngay (tránh bị `401` do P4.8 thu hồi token cũ).
3. **`P4.3` (Google OAuth `state` cookie `HttpOnly`):**
   - `frontend/src/api/httpClient.ts` & `frontend/src/api/auth.ts`: bật `credentials: 'include'` để trình duyệt lưu và gửi cookie `edusense_oauth_state` trong luồng `/google/url` → `/google/callback`.
4. **Các thay đổi backend khác (`P4.2` 400/413/415, `P4.5` bỏ `"input"` khỏi lỗi 422, `P6.2` giữ nguyên envelope, `P6.4` giữ hoạt động alias `/api/v1/admin/quotas`):** tương thích ngược hoàn toàn với frontend hiện tại.

---

## 6. Biến môi trường mới / đã đổi / đã xóa

Đã đồng bộ đầy đủ giữa `app/core/config.py`, `.env.example`, `docker-compose.yml`, `docker-compose.azure.yml` và kiểm chứng bằng `python scripts/check_env_drift.py` (**0 drift**):

- **Thêm mới:**
  - `SEED_DEMO_DATA` (mặc định `false`, chỉ tạo tài khoản demo khi bật rõ ràng) — `P1.2`
  - `DEMO_ADMIN_PASSWORD`, `DEMO_STUDENT_PASSWORD` (bỏ mật khẩu hardcode; bỏ qua seed nếu để trống) — `P1.2`
  - `FASTEMBED_THREADS` (mặc định `1`), `OMP_NUM_THREADS=1`, `TOKENIZERS_PARALLELISM=false` — `P2.1`
  - `CELERY_MAX_TASKS_PER_CHILD` (mặc định `100`), `CELERY_MAX_MEMORY_PER_CHILD_KB` (mặc định tắt `0`; khuyến nghị đặt `1500000` sau khi đo ở Phần 7) — `P2.1`
- **Bổ sung vào `x-common-env` của 2 file compose (`P2.4`):**
  - `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, `DATABASE_ECHO`, `EMBEDDING_UPSERT_BATCH_SIZE`, `ALGORITHM`
- **Xóa 10 field thừa không được đọc (`P2.6`):**
  - Xóa 10 field chết khỏi `Settings` và xóa `GEMINI_EMBEDDING_DIMENSION` khỏi compose/`.env.example` (giữ `extra='ignore'` trong `SettingsConfigDict` nên file `.env` cũ vẫn khởi động bình thường).

---

## 7. Checklist người vận hành trước khi deploy lên Azure (KHÔNG tự động chạy)

> Agent đã tuân thủ tuyệt đối Quy tắc 1 (không đụng Azure). Trước khi người vận hành triển khai lên VM Azure `Standard_B2ms`:

1. **Merge & Backup DB trước khi chạy migration `0022`:**
   - Review diff từ `pre-audit-fixes..fix/audit-phase-6`, chạy merge về `main` khi hài lòng.
   - SSH lên Azure VM và sao lưu PostgreSQL **trước khi deploy**:
     `docker compose -f docker-compose.azure.yml exec -T postgres pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB" > backup_pre_audit_$(date +%Y%m%d_%H%M%S).dump`
2. **Kiểm tra `.env.azure` (đáp ứng `enforce_production_security` ở `P2.7`):**
   - Không còn giá trị placeholder cho `SECRET_KEY` (≥ 32 ký tự), `INTERNAL_AI_SERVICE_TOKEN` (≥ 32 ký tự), `DATABASE_URL` password, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`.
   - `DEBUG=false`, `ALLOW_INSECURE_WEBHOOK=false`, `CORS_ORIGINS` không chứa `*`, `FORWARDED_ALLOW_IPS` không phải `*`.
   - Cấu hình `SEED_DEMO_DATA=false` trên production (hoặc nếu cần seed, đặt mật khẩu mạnh cho `DEMO_ADMIN_PASSWORD` và `DEMO_STUDENT_PASSWORD`).
   - Cấu hình `SEPAY_ACCOUNT_NUMBER`, `SEPAY_API_KEY` và/hoặc `SEPAY_WEBHOOK_SECRET` (lưu ý: nếu đặt `SEPAY_WEBHOOK_SECRET`, SePay **bắt buộc** phải gửi chữ ký HMAC hợp lệ).
   - Đặt `FASTEMBED_THREADS=1`, `CELERY_MAX_TASKS_PER_CHILD=100`, và cân nhắc đặt **`CELERY_MAX_MEMORY_PER_CHILD_KB=1500000`** (dựa trên số đo thực tế Phần 7 bên dưới).
3. **Đổi mật khẩu tài khoản admin demo trên Azure** nếu đã tồn tại từ các lần seed trước đây (nhánh mới không tự ghi đè mật khẩu user cũ).
4. **Dọn message Redis còn sót của task cũ (nếu có):** kiểm tra hàng đợi Celery trên Redis để chắc chắn không còn message trỏ vào `sync_course_document_to_notebooklm_task` (đã xóa ở `P3.1`).
5. **Deploy & theo dõi migration:**
   - Chạy: `docker compose -f docker-compose.azure.yml --env-file .env.azure up -d --build`
   - Theo dõi container `migration` chạy xong `alembic upgrade head` (bao gồm `0022_add_search_hotpath_indexes` dùng `CREATE INDEX CONCURRENTLY`, không khóa ghi kéo dài) và thoát với mã `0`.
   - Xác minh `/health/ready`, đăng nhập, đổi mật khẩu, upload 1 PDF và 1 webhook SePay không chữ ký trả `401`.

---

## 8. Kết quả kiểm chứng cuối (Phần 7) & Số đo `docker stats`

### 8.1. Kiểm chứng tự động & tĩnh

| Hạng mục kiểm chứng | Lệnh / Phạm vi | Kết quả |
|---|---|---|
| **Backend full pytest** | `cd backend; python -m pytest -q --tb=short` | **`1243 passed, 2 failed, 11 skipped`** (baseline `docs/audit/baseline.txt`: `1143 passed, 2 failed, 11 skipped` → **+100 test mới, 0 lỗi mới**; 2 fail cũ đều là `ModuleNotFoundError: reportlab` ở `test_export_pdf_and_docx.py`) |
| **Backend Ruff lint** | `cd backend; ruff check app/ tests/` | **`All checks passed!`** (0 lỗi) |
| **Frontend lint / test / build** | `vue-tsc --noEmit`, `npm test`, `npm run build` | **PASS 100%** (built in 2.42s) |
| **Alembic migration & check** | `alembic upgrade head`, `downgrade -1`, `upgrade head`, `alembic check` | **PASS** — revision `0022_add_search_hotpath_indexes`, `No new upgrade operations detected.` |
| **Env drift check** | `python scripts/check_env_drift.py` | **PASS** — `OK: No required env drift detected.` |
| **Azure compose validation** | `docker compose -f docker-compose.azure.yml --env-file .env.example config -q` | **PASS** (exit 0) |
| **Static grep audit** | `get_event_loop()` trong `app/` = `0`; `Role.users` = `lazy="raise"`; `:latest` trong `docker-compose.azure.yml` = `0`; `await file.read()` không giới hạn = `0`; `except Exception` lộ `str(exc)` trong `app/api/` = `0`; P1.5 Celery task registry test = `PASS` | **6/6 PASS** |

### 8.2. Smoke test trên local Docker (`docker-compose.yml`)

Tất cả 6 image build thành công (`ai-service`, `backend`, `worker`, `beat`, `migration`, `frontend`) và 8/8 service dài hạn đạt trạng thái **`Up (healthy)`** (`edusense-migration` thoát mã `0` ở revision `0022_add_search_hotpath_indexes`):

- `GET http://localhost:3000/` & `/dashboard` (SPA fallback): **200 OK**
- `GET http://localhost:8000/health` với `X-Correlation-ID` dài/không hợp lệ: **200 OK**, trả UUID mới hợp lệ (`P1.6`)
- `GET http://localhost:8000/health/ready`: **200 OK** (`database/redis/minio: ok`, không lộ `str(exc)`) (`P4.5`)
- `POST /api/v1/payments/sepay/webhook` không header xác thực: **401 Unauthorized** (`P1.3`)
- `GET /api/v1/auth/google/url`: **200 OK**, đặt cookie `edusense_oauth_state` cờ `HttpOnly` (`P4.3`)
- `POST /api/v1/auth/password-reset/confirm` thiếu `email`: **422 Unprocessable Entity** (`P1.1`)
- Đăng ký → đăng nhập → `POST /api/v1/auth/change-password`: **200 OK** trả cặp token mới; gọi `/api/v1/users/me` bằng **access token cũ → `401`**, bằng **access token mới → `200`** (`P1.8`, `P4.8`)
- Tạo môn học → upload file `.pdf` giả magic bytes → **400 Rejected** (`P4.2`) → upload PDF hợp lệ có text → worker trích xuất & embed thành công sang trạng thái **`embedded`** (`P2.1`, `P3.5`) → chat RAG **`200 OK`** → tạo đơn VietQR **`201 Created`** (`P5.7`).

### 8.3. Số đo tài nguyên `docker stats --no-stream` (sau smoke test)

| Container | CPU % | RAM đang dùng / Giới hạn host | % RAM host |
|---|---:|---:|---:|
| `edusense-worker` | 0.12% | **1.463 GiB** / 7.621 GiB | 19.20% |
| `edusense-ai` | 0.81% | **982.1 MiB** / 7.621 GiB | 12.58% |
| `edusense-backend` | 0.79% | **331.6 MiB** / 7.621 GiB | 4.25% |
| `edusense-beat` | 0.00% | **126.9 MiB** / 7.621 GiB | 1.63% |
| `edusense-minio` | 0.10% | **84.16 MiB** / 7.621 GiB | 1.08% |
| `edusense-postgres` | 0.04% | **75.93 MiB** / 7.621 GiB | 0.97% |
| `edusense-frontend` | 0.00% | **13.29 MiB** / 7.621 GiB | 0.17% |
| `edusense-ngrok` | 0.96% | **13.04 MiB** / 7.621 GiB | 0.17% |
| `edusense-redis` | 1.01% | **9.371 MiB** / 7.621 GiB | 0.12% |
| **Tổng cộng toàn stack** | **~3.83%** | **~3.09 GiB** / 8 GiB VM Azure | **~38.6%** |

**Đo RSS theo tiến trình trong `edusense-worker` (để chọn `CELERY_MAX_MEMORY_PER_CHILD_KB`):**
- Tiến trình cha `celery` (`PID 1`): `159,612 kB` (~156 MiB)
- Worker child nhàn rỗi chưa nạp ONNX (`PID 8` — nhờ lazy-load P2.1): `136,112 kB` (~133 MiB)
- Worker child sau khi nạp `fastembed` (`intfloat/multilingual-e5-small`) và embed PDF (`PID 7`): **`995,188 kB` (~972 MiB)**
- **Khuyến nghị cấu hình trên Azure VM 8 GB RAM:** `995,188 × 1.5 ≈ 1,492,782 kB` → đặt **`CELERY_MAX_MEMORY_PER_CHILD_KB=1500000`** (~1.43 GiB/child) kết hợp `CELERY_MAX_TASKS_PER_CHILD=100` để chống rò rỉ bộ nhớ mà không kích hoạt recycle giả sau mỗi job embedding.
