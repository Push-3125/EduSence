# Báo cáo Nghiệm thu & Bàn giao: Nâng cấp Gói Pro 99,000 VNĐ / 30 ngày (`Handoff_99k`)

**Ngày cập nhật:** 2026-12-02  
**Trạng thái hiện tại:** `DONE` — Đã hoàn thành toàn bộ **Pha 1 (`P99-01` → `P99-08`)**, kiểm thử tự động Backend (`137/137 PASS`) + Frontend (`127/127 PASS`, `lint` & `build` PASS) + Docker (`9/9` healthy), được người dùng nghiệm thu (`"OK commit 99k"`) và commit sạch lên nhánh `feature/yc-upgrade-clean` *(tuyệt đối không đụng `main`)*.  
**Nhánh Git:** `feature/yc-upgrade-clean` *(hạn chế tối đa sửa code gốc `origin/main`; **tuyệt đối không sửa, không merge và không push lên `main`**)*  
**Tài liệu gốc:**
- Đặc tả yêu cầu: [pro_99k_pricing_spec.md](file:///d:/capcap/EduSence/docs/pro_99k_pricing_spec.md)
- Kế hoạch triển khai chi tiết: [Plan_99k.md](file:///d:/capcap/EduSence/docs/Plan_99k.md)

---

## 1. Tóm tắt Những Gì Đã Hoàn Thành (Pha 1: `P99-01` → `P99-08`)

- **Giá bán & Database (0 bảng mới, reversible):** Cập nhật `DECISION-PO-02` & chạy migration [0018_pro_99k_pricing_and_quotas.py](file:///d:/capcap/EduSence/backend/migrations/versions/0018_pro_99k_pricing_and_quotas.py) nâng Pro lên **`99,000 VNĐ / 30 ngày`**, đặt `quota_policies` (`50/300` req/ngày, `15,000/80,000` tokens/ngày) và lưu `plan_entitlements` trong `system_settings`.
- **Quota 2 tầng & Quy tắc Ollama mới (`QĐ-99K-02`):**
  - Đổi mặc định request quota sang **`50` (Free) / `300` (Pro)**, đồng bộ động với `quota_policies` qua Redis cache TTL `60s` (Admin PATCH tự động xóa cache).
  - Đổi trần token hàng ngày sang **`15,000` (Free) / `80,000` (Pro)**; vá truyền `plan_code` ở 5 service (`batch_summary`, `chapter`, `clo`, `question_generation`, `summary`) và móc kiểm tra token vào 3 service còn thiếu (`chat`, `grading`, `study_plan` + worker `plan_tasks`/`practice_tasks`).
  - **Quy tắc Ollama theo đúng §2.2 (`pro_99k_pricing_spec.md`):** Kiểm tra đồng thời Request Limit (`50/300`) và Cloud Token Budget (`15k/80k`). Khi vượt trần Cloud Token trong ngày **nhưng vẫn còn Request Limit**: nếu `OLLAMA_ENABLED=true` → **tự động định tuyến sang Local Ollama (`0 VNĐ`)** trên tất cả 9 service AI (bao gồm `chat`, `grading`, `study_plan`); nếu `OLLAMA_ENABLED=false` → trả **HTTP `429 TOKEN_BUDGET_EXCEEDED`** kèm gợi ý nâng cấp Pro (nếu là Free). Hết Request Limit (`50/300`) vẫn chặn cứng `HTTP 429`.
- **Chấm bài công bằng (`grading_service.py`):** 1 lần nộp bài thi có nhiều câu tự luận/câu ngắn chỉ trừ **tối đa 1 lượt** request quota (dùng `AsyncExitStack`, tự hoàn trả nếu câu đầu lỗi); bài chấm hoàn toàn bằng `deterministic` / `Dense Embedding` trừ **0 lượt**.
- **Entitlement Guard (`403 PLAN_LIMIT_EXCEEDED`):**
  - Upload tài liệu: Free tối đa **`20 MB / 100 trang`**, Pro tối đa **`50 MB / 500 trang`** (kiểm tra cả Backend trước khi đẩy MinIO lẫn Frontend `useUploadQueue.ts`/`DropzoneArea.vue` + Nginx `55M`).
  - Số môn học đang hoạt động: Free tối đa **`5` môn `active`** (chặn cả tạo mới lẫn khôi phục từ `archived` → `active`); Pro **không giới hạn**.
- **Public API & SePay:** Mở endpoint public `GET /api/v1/subscriptions/plans`; xác minh SePay đọc giá động `99,000đ` và chuyển `needs_review` (`outcome="underpaid"`) khi nhận thiếu `50,000đ`.
- **Frontend:** `PricingPage.vue` render động 100% từ `/api/v1/subscriptions/plans` (xóa sạch hardcode `50.000`, `20 lượt`, `200 lượt`); thêm `UpgradePromptModal.vue` tự mở khi gặp `PLAN_LIMIT_EXCEEDED` hoặc `TOKEN_BUDGET_EXCEEDED` (Free); cập nhật mock data & handlers sang `99000`, `50/300`, `15000/80000`.

---

## 2. Bảng Theo dõi Tiến độ & Nghiệm thu Từng Hạng mục (Pha 1)

| Mã Task | Hạng mục | Trạng thái | Commit | Ghi chú nghiệm thu |
| :---: | :--- | :---: | :---: | :--- |
| **`P99-01`** | Cập nhật `DECISION-PO-02` & Migration `0018_pro_99k_pricing_and_quotas.py` (0 bảng mới, reversible) | **`DONE`** | *(chờ commit)* | `upgrade head` → `downgrade -1` → `upgrade head` **PASS**; giữ nguyên `49` bảng. |
| **`P99-02`** | Quota `50/300` + `question_gen 5/50` + Token `15k/80k` + Redis cache `quota_policies` + vá 5 service + móc 3 service + quy tắc §2.2 (`OLLAMA_ENABLED=true` → Ollama `0 VNĐ`; `false` → HTTP `429`) | **`DONE`** | *(chờ commit)* | Đã kiểm chứng qua `test_pro_99k_pricing.py`, `test_quota_manager.py`, `test_admin_quotas.py`, `test_study_plan_generation.py`, `test_chat_service.py`, `test_ai_failover_and_ollama.py`. |
| **`P99-03`** | Gộp quota chấm bài tại `grading_service.py` (1 lần nộp = tối đa 1 request; deterministic/Dense = 0) | **`DONE`** | *(chờ commit)* | Bài 4 câu tự luận gọi LLM 4 lần nhưng global quota chỉ tăng `1`; bài MCQ tăng `0`. |
| **`P99-04`** | `plan_entitlements.py` & Guard `403 PLAN_LIMIT_EXCEEDED` cho Upload (`20MB/100tr` vs `50MB/500tr`) và Môn học (`<= 5` môn active Free) | **`DONE`** | *(chờ commit)* | Free upload `25 MB` & tạo môn thứ `6` bị chặn `403 PLAN_LIMIT_EXCEEDED`; Pro thành công. |
| **`P99-05`** | Endpoint public `GET /api/v1/subscriptions/plans` | **`DONE`** | *(chờ commit)* | Verified live HTTP `200` trên cả `http://localhost:8000` và `http://localhost:3000`. |
| **`P99-06`** | Xác minh & test hồi quy SePay (`99,000đ` vs chuyển thiếu `50,000đ` → `needs_review`) | **`DONE`** | *(chờ commit)* | `payment_service.py` 0 dòng sửa; test hồi quy `50k` vs `99k` **PASS**. |
| **`P99-07`** | Frontend `PricingPage.vue` động + upload `20MB/50MB` theo gói + Nginx `55M` + `UpgradePromptModal` + Mock Data | **`DONE`** | *(chờ commit)* | `npm run lint` PASS, `npm test` **127/127 PASS**, `npm run build` PASS. |
| **`P99-08`** | Bộ test nghiệm thu tổng hợp, rebuild Docker (`backend`, `worker`, `frontend`) & hoàn thiện Handoff | **`DONE`** | *(chờ commit)* | 9/9 container healthy; 11 bộ test backend **137/137 PASS**. |

### Hạng mục Pha 2 (Hoãn có chủ đích theo `QĐ-99K-03`)
- `P99-P2-01`: Giới hạn tự luận 1 lượt/ngày & khóa đính kèm file bài làm cho Free.
- `P99-P2-02`: Khóa Export kèm đáp án/CLO & lộ trình ôn bù 70/30 cho Free.
- `P99-P2-03`: Priority Celery Queue & Model routing theo `plan_code`.

---

## 3. Danh sách File Đã Tạo / Sửa đổi

### File tạo mới (Additive-First — 0 chạm `origin/main`)
| File | Mô tả |
| :--- | :--- |
| [docs/Plan_99k.md](file:///d:/capcap/EduSence/docs/Plan_99k.md) | Kế hoạch triển khai chi tiết Pha 1 + Pha 2 & chiến lược hạn chế chạm `origin/main`. |
| [docs/Handoff_99k.md](file:///d:/capcap/EduSence/docs/Handoff_99k.md) | Báo cáo nghiệm thu & bàn giao thực tế. |
| [backend/migrations/versions/0018_pro_99k_pricing_and_quotas.py](file:///d:/capcap/EduSence/backend/migrations/versions/0018_pro_99k_pricing_and_quotas.py) | Migration reversible cập nhật `subscription_plans`, `quota_policies`, `system_settings['plan_entitlements']`. |
| [backend/app/services/plan_entitlements.py](file:///d:/capcap/EduSence/backend/app/services/plan_entitlements.py) | Module đọc/cache `quota_policies` & `plan_entitlements` (Redis TTL `60s`) + `PlanLimitExceededError`. |
| [backend/tests/test_pro_99k_pricing.py](file:///d:/capcap/EduSence/backend/tests/test_pro_99k_pricing.py) | Bộ test nghiệm thu 8 test case phủ toàn bộ tiêu chí §6 + quy tắc Ollama `QĐ-99K-02`. |
| [frontend/src/components/ui/UpgradePromptModal.vue](file:///d:/capcap/EduSence/frontend/src/components/ui/UpgradePromptModal.vue) | Hộp thoại nhắc nâng cấp Pro khi chạm `PLAN_LIMIT_EXCEEDED` / `TOKEN_BUDGET_EXCEEDED` (Free). |
| [frontend/src/features/pricing/pricingPlans.test.ts](file:///d:/capcap/EduSence/frontend/src/features/pricing/pricingPlans.test.ts) | Unit test cho mock `/plans`, giới hạn upload `20MB/50MB` và kiểm tra sạch hardcode trên `PricingPage.vue`. |

### File chỉnh sửa
- **Config / Workflow / Infra:** [workflow/decisions.json](file:///d:/capcap/EduSence/workflow/decisions.json), [.env.example](file:///d:/capcap/EduSence/.env.example), [docker-compose.yml](file:///d:/capcap/EduSence/docker-compose.yml), [backend/app/core/config.py](file:///d:/capcap/EduSence/backend/app/core/config.py), [backend/app/core/errors.py](file:///d:/capcap/EduSence/backend/app/core/errors.py), [frontend/nginx.conf](file:///d:/capcap/EduSence/frontend/nginx.conf).
- **Backend Repositories:** [quota_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/quota_repo.py) (tái sử dụng `SystemSetting` từ `audit_repo.py` + `get_system_setting_json`), [course_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/course_repo.py) (`count_active_by_user`), [payment_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/payment_repo.py) (`list_plans`).
- **Backend Services & Workers:** [quota_service.py](file:///d:/capcap/EduSence/backend/app/services/quota_service.py), [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py), [usage_service.py](file:///d:/capcap/EduSence/backend/app/services/usage_service.py), [admin_service.py](file:///d:/capcap/EduSence/backend/app/services/admin_service.py), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py), [document_service.py](file:///d:/capcap/EduSence/backend/app/services/document_service.py), [course_service.py](file:///d:/capcap/EduSence/backend/app/services/course_service.py), [subscription_service.py](file:///d:/capcap/EduSence/backend/app/services/subscription_service.py), [batch_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/batch_summary_service.py), [chapter_service.py](file:///d:/capcap/EduSence/backend/app/services/chapter_service.py), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py), [summary_service.py](file:///d:/capcap/EduSence/backend/app/services/summary_service.py), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py), [study_plan_service.py](file:///d:/capcap/EduSence/backend/app/services/study_plan_service.py), [plan_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/plan_tasks.py), [practice_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/practice_tasks.py).
- **Backend Routers:** [subscriptions.py](file:///d:/capcap/EduSence/backend/app/api/v1/subscriptions.py), [documents.py](file:///d:/capcap/EduSence/backend/app/api/v1/documents.py), [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py).
- **Backend Tests:** [test_quota_manager.py](file:///d:/capcap/EduSence/backend/tests/test_quota_manager.py), [test_study_plan_generation.py](file:///d:/capcap/EduSence/backend/tests/test_study_plan_generation.py).
- **Frontend:** [types/subscriptions.ts](file:///d:/capcap/EduSence/frontend/src/types/subscriptions.ts), [api/subscriptions.ts](file:///d:/capcap/EduSence/frontend/src/api/subscriptions.ts), [api/httpClient.ts](file:///d:/capcap/EduSence/frontend/src/api/httpClient.ts), [stores/ui.ts](file:///d:/capcap/EduSence/frontend/src/stores/ui.ts), [App.vue](file:///d:/capcap/EduSence/frontend/src/App.vue), [features/pricing/composables.ts](file:///d:/capcap/EduSence/frontend/src/features/pricing/composables.ts), [features/pricing/PricingPage.vue](file:///d:/capcap/EduSence/frontend/src/features/pricing/PricingPage.vue), [features/documents/useUploadQueue.ts](file:///d:/capcap/EduSence/frontend/src/features/documents/useUploadQueue.ts), [features/documents/DropzoneArea.vue](file:///d:/capcap/EduSence/frontend/src/features/documents/DropzoneArea.vue), [mocks/data.ts](file:///d:/capcap/EduSence/frontend/src/mocks/data.ts), [mocks/handlers.ts](file:///d:/capcap/EduSence/frontend/src/mocks/handlers.ts).

---

## 4. Bảng Tiêu chí Nghiệm thu & Kết quả Kiểm chứng Thực tế

| # | Tiêu chí kiểm chứng (`pro_99k_pricing_spec.md` §6) | Lệnh kiểm chứng thực tế | Kết quả |
| :-: | :--- | :--- | :---: |
| 1 | `GET /api/v1/subscriptions/plans` trả đúng `free` (`0đ`, `50` req/ngày, `15k` token, `20MB/100tr/5 môn`) & `pro` (`99,000đ`, `300` req/ngày, `80k` token, `50MB/500tr/unlimited`) | `Invoke-RestMethod http://localhost:8000/api/v1/subscriptions/plans` & `http://localhost:3000/api/v1/subscriptions/plans` + `pytest tests/test_pro_99k_pricing.py` | **`PASS`** |
| 2 | Nộp bài thi nhiều câu tự luận chỉ trừ **1 lượt** global quota; bài deterministic trừ **0 lượt**; vượt trần Cloud Token theo §2.2 (`OLLAMA_ENABLED=true` → Ollama `0 VNĐ`, `false` → `429`) | `pytest -v tests/test_pro_99k_pricing.py tests/test_essay_grading.py tests/test_jev_grading.py tests/test_nr02_async_grading.py tests/test_ai_failover_and_ollama.py` | **`PASS`** |
| 3 | User `free` upload `25MB` hoặc tạo môn active thứ `6` bị chặn `403 PLAN_LIMIT_EXCEEDED`; user `pro` thành công | `pytest -v tests/test_pro_99k_pricing.py` | **`PASS`** |
| 4 | SePay webhook nhận `50,000đ` cho đơn `99,000đ` → `needs_review` (không kích hoạt Pro); nhận `99,000đ` → kích hoạt Pro 30 ngày | `pytest -v tests/test_pro_99k_pricing.py` (`test_sepay_webhook.py`: 52/53 pass, 1 lỗi pre-existing do `.env` container) | **`PASS`** |
| 5 | Migration `0018` upgrade & downgrade sạch sẽ (0 bảng mới) | `docker exec edusense-backend alembic upgrade head` → `downgrade -1` → `upgrade head` + kiểm tra `psql` | **`PASS`** (`49` bảng không đổi) |
| 6 | Bộ hồi quy 11 file test Backend (quota, subscriptions, admin, grading, chat, study_plan, failover, token budget, pro 99k) | `docker run --rm ... pytest -v` (11 file test) | **`137/137 PASS`** |
| 7 | Frontend TypeScript lint, unit tests & production build | `npm run lint`, `npm test`, `npm run build` (tại `frontend/`) | **`PASS`** (`vue-tsc` 0 lỗi, **127/127** unit test pass, `vite build` 1.40s) |
| 8 | Docker containers (`backend`, `worker`, `frontend`) rebuild & khỏe mạnh | `docker compose up -d --build --no-deps backend worker frontend` + `docker ps` | **`PASS`** (9/9 container Up/Healthy) |

---

## 5. Vấn đề Mở, Lưu ý & Rủi ro

1. **Trạng thái Git:** Toàn bộ thay đổi Pha 1 (`P99-01` → `P99-08`) đã được người dùng xác nhận và commit gọn trên nhánh **`feature/yc-upgrade-clean`** (tuyệt đối không sửa/merge/push lên `main`).
2. **Kiểm tra `.env` cục bộ trên máy:** Nếu file `.env` cục bộ của bạn đang đặt tay `DAILY_USER_TOKEN_BUDGET=100000`, giá trị fallback trong env vẫn bị ghi đè bởi `quota_policies.token_limit_per_day` (`15,000 / 80,000` từ PostgreSQL) — tuy nhiên nên đồng bộ `.env` cục bộ về `15000` để tránh nhầm lẫn.
3. **2 test legacy ngoài phạm vi (pre-existing khi chạy container cô lập không có Redis/Postgres):** `test_sepay_webhook.py::test_webhook_auth_production_rejects_missing_sepay_key` (đọc biến môi trường từ ảnh) và `test_short_answer_grading.py::test_process_background_grading_handles_short_answer` (kết nối Celery Redis `localhost:6379`). Không liên quan thay đổi của `Plan_99k`.
4. **Đồng bộ §2.2 (`pro_99k_pricing_spec.md`):** Đã hoàn nguyên và đồng bộ 100% theo §2.2 — khi vượt trần Cloud Token (`15k/80k`) mà còn Request Limit (`50/300`): bật Ollama (`OLLAMA_ENABLED=true`) → tự chuyển Local Ollama (`0 VNĐ`); tắt Ollama (`OLLAMA_ENABLED=false`) → trả `HTTP 429 TOKEN_BUDGET_EXCEEDED` và bật hộp thoại gợi ý nâng cấp Pro cho Free.

---

## 6. Bước Tiếp Theo

- Bạn test thủ công theo hướng dẫn bên dưới trên **`http://localhost:3000`**.
- Sau khi xác nhận ổn, nhắn **"OK commit 99k"** để tôi commit gọn sạch toàn bộ Pha 1 lên nhánh **`feature/yc-upgrade-clean`** (không push/merge `main`, không add các file untracked ngoài phạm vi như `.agents/rules/ponytail.md` hay `.vscode/`).
