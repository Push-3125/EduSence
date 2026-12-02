# Kế hoạch Triển khai: Nâng cấp Gói Pro 99,000 VNĐ / 30 ngày & Hạn mức Free 50 / Pro 300 (`Plan_99k`)

**Ngày lập:** 2026-12-02  
**Nguồn đặc tả:** [pro_99k_pricing_spec.md](file:///d:/capcap/EduSence/docs/pro_99k_pricing_spec.md) (Approved by Product Owner — 2026-12-02)  
**Nhánh làm việc:** `feature/yc-upgrade-clean` *(tuyệt đối không sửa/push trực tiếp lên `main`)*  
**Tài liệu nghiệm thu đi kèm:** [Handoff_99k.md](file:///d:/capcap/EduSence/docs/Handoff_99k.md)

> [!IMPORTANT]
> **Ràng buộc Bắt buộc (`AGENTS.md`, `pro_99k_pricing_spec.md` & Kỷ luật Git `origin/main`):**
> - **Hạn chế tối đa sửa code gốc của nhánh `origin/main` (Additive-First):** Đặt phần lớn logic mới vào các file **mới hoàn toàn** (`0018_pro_99k_pricing_and_quotas.py`, `plan_entitlement_service.py`, `UpgradePromptModal.vue`, `test_pro_99k_pricing.py`); các file gốc của `main` chỉ chèn điểm móc nối (hook) ngắn gọn, giữ nguyên chữ ký hàm tương thích ngược (tham số mới đều có giá trị mặc định) để tránh lỗi dây chuyền.
> - **An toàn Git tuyệt đối:** Chỉ làm việc và commit nhỏ trên nhánh **`feature/yc-upgrade-clean`**, **tuyệt đối không sửa, không merge và không push lên `main`**.
> - **0 bảng database mới** (giữ nguyên toàn bộ cấu trúc bảng hiện tại; chỉ tạo 1 Alembic migration mới có `downgrade()` sạch sẽ, không sửa migration cũ `0001`–`0017`).
> - **Kiến trúc 3 tầng:** `routers/` → `services/` → `repositories/` (router không import repository hay chạy raw SQL).
> - **Fail-closed với Redis:** Cả Request Quota lẫn Daily Token Budget đều fail-closed khi Redis mất kết nối.
> - **Ponytail:** Giải pháp tối giản nhưng đầy đủ, tránh đẻ wrapper thừa, không hard-code mã màu hex trong phần UI mới/sửa, không commit `.env`.
> - **Nhịp làm việc từng task (4 bước bắt buộc):** (1) Giải thích dễ hiểu task sắp làm và **dừng chờ người dùng duyệt** → (2) Code gọn sạch + kiểm thử tự động → (3) Rebuild container cần thiết & **hướng dẫn người dùng test thủ công** → (4) Chỉ `git commit` lên `feature/yc-upgrade-clean` sau khi người dùng xác nhận ổn (không code dồn nhiều task một lúc).

---

## 1. Các Quyết định Kỹ thuật Đã Chốt với Product Owner

| Mã QĐ | Chủ đề | Quyết định đã chốt |
| :--- | :--- | :--- |
| **QĐ-99K-01** | Vị trí tài liệu & Quy trình | Lưu tại [Plan_99k.md](file:///d:/capcap/EduSence/docs/Plan_99k.md) và [Handoff_99k.md](file:///d:/capcap/EduSence/docs/Handoff_99k.md). Lập Plan + khung Handoff trước, **chờ xác nhận mới bắt đầu sửa code**. |
| **QĐ-99K-02** | Trần Token/ngày & Quy tắc Ollama *(đồng bộ 100% với §2.2 `pro_99k_pricing_spec.md`)* | Áp dụng trần **Free = `15,000` tokens/ngày**, **Pro = `80,000` tokens/ngày** đồng bộ `quota_policies` + `TokenBudgetService` + `UsageService`. **Theo đúng §2.2:** Kiểm tra đồng thời Request Limit (`50/300`) và Cloud Token Budget (`15k/80k`). Khi vượt trần Cloud Token trong ngày **nhưng vẫn còn Request Limit**: nếu `OLLAMA_ENABLED = true` → **tự động định tuyến sang Local Ollama (`0 VNĐ`, `fallback_reason="budget_exceeded"`)** để sinh viên tiếp tục học; nếu `OLLAMA_ENABLED = false` → trả **HTTP `429 TOKEN_BUDGET_EXCEEDED`** kèm gợi ý nâng cấp Pro (nếu là Free). Đồng thời vá truyền `plan_code` ở 5 service và bổ sung kiểm tra token + truyền `route_to_ollama` ở 3 service còn thiếu (`chat`, `grading`, `study_plan`). |
| **QĐ-99K-03** | Phân pha phạm vi | **Pha 1 (Triển khai đợt này):** Thực hiện đầy đủ Mục §2–§6 của đặc tả (Approval `DECISION-PO-02`, Migration `0018`, giá `99k`, quota `50/300` + `question_gen 5/50` + token `15k/80k`, đồng bộ `quota_policies` & `system_settings`, gộp quota chấm bài `grading_service.py`, Entitlement Guard upload `20MB/100tr` vs `50MB/500tr` & `<= 5` môn active cho Free, SePay verification, `GET /api/v1/subscriptions/plans`, Frontend `PricingPage.vue` động + Upgrade Prompt + Mock data). **Pha 2 (Mở rộng sau):** Khóa tự luận/file đính kèm cho Free, khóa Export đáp án + lộ trình 70/30 cho Free, Priority Celery Queue & Model routing theo gói. |
| **QĐ-99K-04** | Schema Entitlements, Auth `/plans` & Git | Lưu cấu hình quyền lợi gói vào bảng `system_settings` (`key = 'plan_entitlements'`, 0 đổi schema). `GET /api/v1/subscriptions/plans` mở **public** (không yêu cầu JWT). Làm tiếp trên nhánh `feature/yc-upgrade-clean` và cập nhật phê duyệt `DECISION-PO-02`. |

---

## 2. Kết quả Đối chiếu Hiện trạng Mã nguồn vs. Đặc tả `pro_99k_pricing_spec.md`

| Hạng mục | Hiện trạng mã nguồn | Khoảng trống / Hành động cần làm |
| :--- | :--- | :--- |
| **Approval Gate (`DECISION-PO-02`)** | [decisions.json](file:///d:/capcap/EduSence/workflow/decisions.json) đang ghi `50,000 VND / 30 days` trong `confirmed_decisions`. Lưu ý: `workflow/workflow.py approve` chỉ tìm trong `unresolved_questions`. | Cập nhật bản ghi `DECISION-PO-02` (và `DECISION-PROP-04`) sang `99,000 VND / 30 days`, `50 / 300 req/day`, `15,000 / 80,000 tokens/day` với bằng chứng phê duyệt ngày `2026-12-02` (từ `pro_99k_pricing_spec.md`). |
| **Database Seed & Migrations** | Head hiện tại là [0017_course_chapters_pending_status.py](file:///d:/capcap/EduSence/backend/migrations/versions/0017_course_chapters_pending_status.py). `subscription_plans` có `pro = 50000`; `quota_policies` có `10 / 150`, `token_limit_per_day = NULL`; `system_settings` đã có sẵn từ `0001`. | Tạo migration `0018_pro_99k_pricing_and_quotas.py`: cập nhật `subscription_plans`, `quota_policies`, upsert `system_settings['plan_entitlements']`, kèm `downgrade()` khôi phục về `50000`, `10/150`, `NULL` và xóa key `plan_entitlements`. |
| **Request Quota & Đồng bộ DB** | [quota_service.py](file:///d:/capcap/EduSence/backend/app/services/quota_service.py) hardcode `DEFAULT_FREE_DAILY_QUOTA = 10`, `DEFAULT_PRO_DAILY_QUOTA = 150`; chỉ cập nhật in-memory khi Admin gọi PATCH ([admin_service.py](file:///d:/capcap/EduSence/backend/app/services/admin_service.py#L561)), không đồng bộ giữa API worker / Celery worker. | Đổi fallback defaults thành `50 / 300`; cache policy `quota_policies` trên Redis (TTL ngắn, vd `60s`) để cả API & Celery đồng bộ ngay khi Admin chỉnh (và invalidate cache khi Admin PATCH). |
| **Token Budget (2 tầng) & Quy tắc Ollama (§2.2)** | [config.py](file:///d:/capcap/EduSence/backend/app/core/config.py#L104) đặt `daily_user_token_budget = 100000`; 5 service quên truyền `plan_code`; 3 service (`chat`, `grading`, `study_plan`) chưa gọi `check_and_reserve_daily_tokens` / chưa truyền `route_to_ollama`; [errors.py](file:///d:/capcap/EduSence/backend/app/core/errors.py) chưa map `TokenBudgetExceededError` sang HTTP `429`. | Đổi fallback sang `15,000 / 80,000` và ưu tiên đọc `token_limit_per_day` từ `quota_policies` (cache Redis TTL `60s`); giữ đúng §2.2 (`OLLAMA_ENABLED=true` → tự định tuyến sang Local Ollama `0 VNĐ` khi hết token mà còn Request Limit; `OLLAMA_ENABLED=false` → HTTP `429` kèm gợi ý nâng cấp Pro cho Free); vá truyền `plan_code` ở 5 service và móc kiểm tra token + `route_to_ollama` ở `chat`, `grading`, `study_plan`. |
| **Trừ Quota khi Chấm bài** | [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L981) gọi `quota_service.reserve()` bên trong `_evaluate_single_essay_question()` cho từng câu → bài 5 câu tự luận bị trừ 5 lượt. | Chuyển sang cơ chế **tối đa 1 lượt / 1 lần nộp bài (`submit_attempt` / `grade_attempt_async`)**: chỉ gọi `reserve_quota` 1 lần duy nhất trước câu đầu tiên thực sự cần gọi LLM; toàn bộ deterministic/Dense Embedding → `0` lượt; rollback nếu toàn bộ lượt chấm lỗi trước khi có kết quả LLM. |
| **Entitlement Guard (Upload & Course)** | [document_service.py](file:///d:/capcap/EduSence/backend/app/services/document_service.py) kiểm tra chung `50 MB / 500 trang` cho mọi gói; [course_service.py](file:///d:/capcap/EduSence/backend/app/services/course_service.py) chưa giới hạn số môn active. | Thêm domain exception `PlanLimitExceededError` (map toàn cục HTTP `403`, `code="PLAN_LIMIT_EXCEEDED"`, `details={limit_type, current_value, max_value, plan_code, upgrade_url: "/pricing"}`). Áp dụng tại `document_service.py` (`20MB/100tr` Free vs `50MB/500tr` Pro) và `course_service.py` (Free tối đa `5` môn `status='active'`). |
| **Endpoint Public Plans** | [subscriptions.py](file:///d:/capcap/EduSence/backend/app/api/v1/subscriptions.py) chỉ có `/current`, `/history`, `/cancel`, `/quota`; chưa có `/plans`. | Bổ sung `GET /api/v1/subscriptions/plans` (public) hợp nhất dữ liệu từ `subscription_plans` + `quota_policies` + `system_settings['plan_entitlements']` + `question_gen_limit_per_day`. |
| **Thanh toán SePay** | [payment_service.py](file:///d:/capcap/EduSence/backend/app/services/payment_service.py#L344) **đã** đọc động `plan.price_vnd`, [payment_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/payment_repo.py#L357) **đã** khớp `amount_vnd` khi tái sử dụng đơn pending (không dính đơn 50k cũ), và [payment_service.py](file:///d:/capcap/EduSence/backend/app/services/payment_service.py#L732) **đã** chuyển `needs_review` khi `transfer_amount < tx.amount_vnd`. | Không cần viết lại logic lõi; kiểm tra kỹ biên `underpayment` + bổ sung test hồi quy rõ cho đơn `99,000đ` nhận `50,000đ` → `needs_review` và nhận `99,000đ` → kích hoạt Pro 30 ngày. |
| **Frontend Pricing & Upgrade Prompt** | [PricingPage.vue](file:///d:/capcap/EduSence/frontend/src/features/pricing/PricingPage.vue) hardcode `50.000`, `20 lượt`, `200 lượt` & nhiều mã màu hex; chưa có UI nhắc nâng cấp khi nhận `403 PLAN_LIMIT_EXCEEDED`; [data.ts](file:///d:/capcap/EduSence/frontend/src/mocks/data.ts) và [handlers.ts](file:///d:/capcap/EduSence/frontend/src/mocks/handlers.ts) dùng `50000` và `20/200`. | Thêm API `getSubscriptionPlans()` + composable `useSubscriptionPlans()`, render động `PricingPage.vue` (thay mã hex bằng semantic tokens trong `index.css`/`DESIGN.md`), thêm `UpgradePromptModal` / handler gọn cho `PLAN_LIMIT_EXCEEDED` kèm nút sang `/pricing`, cập nhật mocks. |

### 2.1. Phân tích & Chiến lược Hạn chế Sửa Code Gốc của Nhánh `origin/main`

Đối chiếu `git diff --name-status origin/main...HEAD` cho thấy phần lớn logic mới của gói `99k` có thể cô lập vào **file mới** hoặc **file chỉ tồn tại trên `feature/yc-upgrade-clean`**, giảm tối đa bề mặt chạm vào code gốc của `origin/main`:

| Nhóm file | Danh sách cụ thể | Chiến lược hạn chế chạm `origin/main` |
| :--- | :--- | :--- |
| **Không sửa (0 dòng trên `main`)** | `payment_service.py`, `migrations/0001`–`0017`, các router/service không liên quan | Tái sử dụng nguyên trạng logic đọc động `plan.price_vnd`, tách đơn pending theo `amount_vnd` và chuyển `needs_review` của `payment_service.py`; chỉ thêm test hồi quy. |
| **Tạo file mới (0 chạm `main`)** | `0018_pro_99k_pricing_and_quotas.py`, `plan_entitlement_service.py`, `UpgradePromptModal.vue`, `test_pro_99k_pricing.py`, unit test FE pricing | Gom toàn bộ logic đọc/cache `plan_entitlements`, kiểm tra trần gói (`max_file_mb`, `max_pages`, `max_courses`) và UI hộp thoại nâng cấp vào module mới, không phình to các service gốc. |
| **File riêng của `feature/yc-upgrade-clean` (không có trên `main`)** | `token_budget_service.py`, `usage_service.py`, `clo_service.py`, `batch_summary_service.py` | Chỉnh sửa trực tiếp trần `15k/80k` và truyền `plan_code` tại đây mà không phát sinh xung đột với `origin/main`. |
| **File gốc `origin/main` chỉ móc nối gọn (~5–25 dòng/file)** | `config.py`, `errors.py`, `quota_service.py`, `quota_repo.py`, `admin_service.py`, `document_service.py` + `documents.py`, `course_service.py` + `courses.py` + `course_repo.py`, `subscriptions.py` + `subscription_service.py` + `payment_repo.py`, `grading_service.py`, `chat_service.py`, `study_plan_service.py`, `chapter_service.py`, `question_generation_service.py`, `summary_service.py`, `api/subscriptions.ts`, `api/httpClient.ts`, `stores/ui.ts`, `mocks/data.ts`, `mocks/handlers.ts` | Chỉ thêm tham số mặc định (`plan_code: str = "free"`, `token_budget_service=None`), chèn lời gọi 1–3 dòng tới `PlanEntitlementService` / `check_and_reserve_daily_tokens` / `reserve_quota` cấp attempt, đăng ký thêm 1 route `/plans` & 2 exception handler — **không tái cấu trúc** hay đổi hành vi các hàm cũ. |
| **File UI gốc `origin/main` cần cập nhật hiển thị** | `PricingPage.vue` | Chỉ thay khối thẻ giá tĩnh (`50.000`, `20/200 lượt`) sang render động từ `useSubscriptionPlans()`; giữ nguyên toàn bộ luồng VietQR Modal, polling trạng thái thanh toán và bảng lịch sử gói đang chạy ổn trên `main`. |

---

## 3. Danh sách Task Triển khai Chi tiết — Pha 1

Ký hiệu mức độ chạm code cũ:
- 🟢 **Thêm mới (0 chạm code cũ)**
- 🟡 **Sửa ít (móc nối gọn)**
- 🟠 **Sửa logic lõi**

---

### `P99-01` — Cập nhật Approval Gate (`DECISION-PO-02`) & Alembic Migration `0018`
- **Phụ thuộc:** Không (nền tảng cho toàn bộ Pha 1)
- **Mức chạm code:** 🟢 Migration mới + 🟡 cập nhật JSON quyết định
- **File tác động:**
  - [workflow/decisions.json](file:///d:/capcap/EduSence/workflow/decisions.json): cập nhật `DECISION-PO-02` sang `"Approved: Pro plan pricing 99,000 VND / 30 days, Free=50 / Pro=300 req/day, Free=15,000 / Pro=80,000 tokens/day, Free caps 20MB / 100 pages / 5 active courses (2026-12-02)"` và cập nhật `DECISION-PROP-04` tương ứng. *(Lưu ý: `workflow/workflow.py approve` hiện chỉ duyệt mục trong `unresolved_questions`; ghi rõ trong commit & handoff).*
  - *(Tạo mới)* `backend/migrations/versions/0018_pro_99k_pricing_and_quotas.py` (`down_revision = "0017_course_chapters_pending_status"`):
    1. `UPDATE subscription_plans SET price_vnd = 99000, duration_days = 30, is_active = TRUE, updated_at = CURRENT_TIMESTAMP WHERE code = 'pro';`
    2. `UPDATE quota_policies` theo `plan_id` join `subscription_plans`:
       - `free`: `request_limit_per_day = 50`, `token_limit_per_day = 15000`, `warning_threshold_percent = 80`
       - `pro`: `request_limit_per_day = 300`, `token_limit_per_day = 80000`, `warning_threshold_percent = 80`
    3. `INSERT INTO system_settings (key, value_json, description) ... ON CONFLICT (key) DO UPDATE ...` với `key = 'plan_entitlements'`:
       ```json
       {
         "free": {
           "max_file_mb": 20,
           "max_pages": 100,
           "max_courses": 5,
           "question_gen_limit_per_day": 5,
           "features": {
             "essay_grading_mode": "basic",
             "attempt_file_upload": false,
             "export_with_answers": false,
             "weakness_remediation_70_30": false,
             "priority_queue": false
           }
         },
         "pro": {
           "max_file_mb": 50,
           "max_pages": 500,
           "max_courses": null,
           "question_gen_limit_per_day": 50,
           "features": {
             "essay_grading_mode": "full_rubric",
             "attempt_file_upload": true,
             "export_with_answers": true,
             "weakness_remediation_70_30": true,
             "priority_queue": true
           }
         }
       }
       ```
    4. `downgrade()`: khôi phục `subscription_plans.price_vnd = 50000` cho `pro`; `quota_policies` về `10 / 150` và `token_limit_per_day = NULL`; `DELETE FROM system_settings WHERE key = 'plan_entitlements'`.
- **Kiểm chứng:** Chạy `alembic upgrade head` → kiểm tra giá trị 3 bảng (`subscription_plans`, `quota_policies`, `system_settings`) → `alembic downgrade -1` → kiểm tra khôi phục đúng `50000`, `10/150`, `NULL` → `alembic upgrade head`.
- **Rủi ro:** Đảm bảo không tạo thêm bảng nào (giữ nguyên số bảng hiện có sau `0017`).

---

### `P99-02` — Đồng bộ Cấu hình Quota & Token Budget 2 Tầng (`50/300` req, `15k/80k` token, HTTP `429`)
- **Phụ thuộc:** `P99-01`
- **Mức chạm code:** 🟠 Logic lõi quota & token budget + 🟡 vá 5 service thiếu `plan_code`
- **File tác động:**
  - [backend/app/core/config.py](file:///d:/capcap/EduSence/backend/app/core/config.py) & [.env.example](file:///d:/capcap/EduSence/.env.example):
    - Đổi mặc định `daily_user_token_budget` (hoặc bổ sung `free_daily_token_budget = 15000`, `pro_daily_token_budget = 80000`, giữ tương thích ngược nếu env đặt `DAILY_USER_TOKEN_BUDGET`).
    - Xác nhận `free_daily_question_gen_limit = 5`, `pro_daily_question_gen_limit = 50`.
  - [backend/app/repositories/quota_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/quota_repo.py) *(hoặc thêm ORM `SystemSetting` nhẹ trong repository tương ứng — giữ đúng layering chỉ repository chạm DB)*:
    - Thêm `SystemSetting` model + `get_setting_json(key)` để đọc `plan_entitlements` sạch sẽ không dùng raw SQL ở service.
  - [backend/app/services/quota_service.py](file:///d:/capcap/EduSence/backend/app/services/quota_service.py):
    - Đổi `DEFAULT_FREE_DAILY_QUOTA = 50`, `DEFAULT_PRO_DAILY_QUOTA = 300`.
    - Bổ sung cơ chế đọc policy từ Redis cache (`edusense:policy:quota:{plan_code}`, TTL `60s`), nếu miss thì đọc DB `quota_policies` (khi có session/provider) rồi fallback về defaults — giúp mọi worker/replica nhận ngay thay đổi từ Admin.
    - Cung cấp helper `invalidate_policy_cache(plan_code)` để [admin_service.py](file:///d:/capcap/EduSence/backend/app/services/admin_service.py) gọi khi Admin PATCH `/admin/ai/quotas/{plan_code}`.
  - [backend/app/services/token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py) & [backend/app/services/usage_service.py](file:///d:/capcap/EduSence/backend/app/services/usage_service.py):
    - `resolve_daily_budget(plan_code)` đọc trần token theo gói: ưu tiên `quota_policies.token_limit_per_day` (cache Redis TTL `60s`), fallback `15,000` (Free) / `80,000` (Pro).
    - **Quy tắc Ollama theo §2.2 (`pro_99k_pricing_spec.md`):** Khi vượt trần Cloud Token trong ngày (`allowed_flag != 1`) nhưng vẫn còn Request Limit (`50/300`):
      - Nếu `OLLAMA_ENABLED=true`: trả `TokenBudgetDecision(allowed=True, route_to_ollama=True, fallback_reason="budget_exceeded")` để tự động định tuyến sang Local Ollama (`0 VNĐ`) trên cả 9 AI service.
      - Nếu `OLLAMA_ENABLED=false`: raise `TokenBudgetExceededError(used_tokens, daily_budget, plan_code)` → trả HTTP `429 TOKEN_BUDGET_EXCEEDED` kèm gợi ý nâng cấp Pro nếu là Free.
  - [backend/app/core/errors.py](file:///d:/capcap/EduSence/backend/app/core/errors.py):
    - Đăng ký handler toàn cục cho `TokenBudgetExceededError` → trả **HTTP `429 Too Many Requests`** với `code="TOKEN_BUDGET_EXCEEDED"`, thông báo tiếng Việt rõ ràng đã đạt giới hạn token trong ngày, và gợi ý nâng cấp Pro nếu `plan_code == "free"` (kèm `details={"plan_code", "used_tokens", "daily_budget", "upgrade_url": "/pricing"}`).
    - Đăng ký thêm `PlanLimitExceededError` → trả **HTTP `403 Forbidden`** với `code="PLAN_LIMIT_EXCEEDED"` (dùng chung cho `P99-04`).
  - **Vá truyền `plan_code` ở 5 service + bổ sung check token ở 3 service còn thiếu (để không lách được trần token):**
    - 5 service vá `plan_code`: [batch_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/batch_summary_service.py) (~L247, L316), [chapter_service.py](file:///d:/capcap/EduSence/backend/app/services/chapter_service.py) (~L1021), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py) (~L412, L516), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py) (~L2277, L2697), [summary_service.py](file:///d:/capcap/EduSence/backend/app/services/summary_service.py) (~L399).
    - 3 service móc thêm `check_and_reserve_daily_tokens(..., plan_code=plan_code)` (inject tùy chọn mặc định `None` để giữ tương thích ngược test cũ): [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py), [study_plan_service.py](file:///d:/capcap/EduSence/backend/app/services/study_plan_service.py). *(Lưu ý: đặt trong `async with quota_service.reserve(...)` để nếu chạm trần token thì tự động hoàn trả 1 request quota vừa giữ).*
- **Kiểm chứng:**
  - Unit test `AIQuotaService` (`50/300`, `question_gen 5/50`, cache sync từ `quota_policies`, Redis fail-closed `503`).
  - Unit test `TokenBudgetService` + `FailoverOrchestrator`:
    1. User **Free** (`15,000`) hoặc **Pro** (`80,000`) vượt trần Cloud Token khi `OLLAMA_ENABLED=true` → `allowed=True, route_to_ollama=True, fallback_reason="budget_exceeded"` (tự chuyển Local Ollama `0 VNĐ`).
    2. User **Free** hoặc **Pro** vượt trần Cloud Token khi `OLLAMA_ENABLED=false` → raise `TokenBudgetExceededError` → HTTP `429 TOKEN_BUDGET_EXCEEDED` (kèm gợi ý nâng cấp Pro nếu là Free).
  - Kiểm tra 5 service truyền đúng `plan_code` và 3 service (`chat`, `grading`, `study_plan`) chặn đúng khi hết token.
- **Rủi ro:** Các test cũ trong `test_quota_manager.py`, `test_admin_quotas.py`, `test_ai_usage_logger.py` có thể assert cứng `10 / 150` hoặc `100000 / 300000`, và `test_ai_failover_and_ollama.py` (dòng 120) đang test nhánh `budget_exceeded` cũ → rà soát và cập nhật đồng bộ ở `P99-02` / `P99-08`.

---

### `P99-03` — Gộp Quota Chấm bài (`grading_service.py`: tối đa 1 lượt / 1 bài nộp)
- **Phụ thuộc:** `P99-02`
- **Mức chạm code:** 🟠 Logic trừ quota trong `grading_service.py`
- **File tác động:**
  - [backend/app/services/grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py):
    - Hiện tại `_evaluate_single_essay_question()` gọi `async with self.quota_service.reserve(...)` cho **từng câu** (tại nhánh Jev feedback ~L981 và nhánh Gemini/DeepSeek trực tiếp ~L1038).
    - **Thiết kế mới gọn & an toàn:**
      - Truyền một biến/helper trạng thái theo phiên chấm bài (vd `attempt_quota_reserved: list[bool]` hoặc tham số `consume_quota: bool` được quản lý ở cấp `grade_attempt_async` / `submit_attempt`):
        1. Nếu câu chấm bằng `deterministic` (MCQ, True/False, `tier1_synonym`, empty guard) hoặc `Dense Embedding` (`tier2_semantic_high` / `tier2_semantic_low`) → **không chạm quota (0 request)**.
        2. Ngay trước **lần gọi Cloud LLM đầu tiên** của bài nộp (tự luận hoặc câu ngắn rơi vào Tier 3 LLM) → gọi `await self.quota_service.reserve_quota(user_id=user_id, plan_code=plan_code)` **đúng 1 lần** và đánh dấu `quota_charged = True`.
        3. Các câu tự luận/câu ngắn thứ 2, 3, ..., N trong cùng bài nộp → **không trừ thêm request quota** (vẫn kiểm tra/ghi nhận Token Budget thực tế để tránh lạm dụng token).
        4. Nếu toàn bộ bài nộp thất bại trước khi có bất kỳ câu LLM nào chấm thành công (exception khiến attempt chuyển `grading_failed`) → gọi `await self.quota_service.refund_quota(user_id=user_id)` trả lại 1 lượt đã giữ.
- **Kiểm chứng:**
  - Test nộp bài có 5 câu tự luận → `quota_service.reserve_quota` chỉ được gọi **đúng 1 lần** (global quota tăng `1`).
  - Test nộp bài chỉ có trắc nghiệm + câu ngắn khớp Tier 1/Tier 2 Dense Embedding → `reserve_quota` gọi **0 lần**.
  - Test nộp bài tự luận gặp lỗi hệ thống LLM ngay câu đầu → hoàn lại 1 lượt (`refund_quota` gọi 1 lần).
- **Rủi ro:** Các test gọi trực tiếp `_evaluate_single_essay_question()` trong `test_essay_grading.py` / `test_jev_grading.py` / `test_short_answer_grading.py` vẫn phải chạy đúng mặc định (nếu không truyền trạng thái cấp attempt thì tự reserve 1 lần cho tương thích ngược).

---

### `P99-04` — Entitlement Guard (`plan_guard`) cho Upload Tài liệu & Tạo Môn học
- **Phụ thuộc:** `P99-01`, `P99-02`
- **Mức chạm code:** 🟢 Helper/service nhỏ `plan_entitlement_service.py` + 🟡 móc vào `document_service.py` & `course_service.py`
- **File tác động:**
  - *(Tạo mới)* `backend/app/services/plan_entitlement_service.py`:
    - Đọc `plan_entitlements` từ bảng `system_settings` (cache Redis TTL `60s`, fallback hằng số an toàn: Free = `20MB / 100 trang / 5 môn`, Pro = `50MB / 500 trang / không giới hạn`).
    - Định nghĩa DTO `PlanEntitlementDTO` (`max_file_mb`, `max_pages`, `max_courses`, `question_gen_limit_per_day`, `features`) và exception `PlanLimitExceededError` (được map `HTTP 403` + `code="PLAN_LIMIT_EXCEEDED"` tại `errors.py`).
  - [backend/app/services/document_service.py](file:///d:/capcap/EduSence/backend/app/services/document_service.py) & [backend/app/api/v1/documents.py](file:///d:/capcap/EduSence/backend/app/api/v1/documents.py):
    - Truyền `plan_code = current_user.current_plan_code or "free"` vào `upload_document(...)`.
    - Kiểm tra `file_size_bytes <= ent.max_file_mb * 1024 * 1024` và `_inspect_page_count_before_upload(...) <= ent.max_pages` **trước khi đẩy lên MinIO**.
    - Nếu vượt trần gói hiện tại (ví dụ user Free upload `25 MB` hoặc PDF `120` trang) → raise `PlanLimitExceededError` → **HTTP `403 Forbidden`** với `error.code = "PLAN_LIMIT_EXCEEDED"`. *(Nếu user Pro vượt trần tuyệt đối `50 MB / 500 trang` → giữ `413` / `400` như hiện tại).*
  - [backend/app/repositories/course_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/course_repo.py), [backend/app/services/course_service.py](file:///d:/capcap/EduSence/backend/app/services/course_service.py) & [backend/app/api/v1/courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py):
    - Thêm `count_active_by_user(user_id)` trong `CourseRepository` (đếm `status == 'active'`).
    - Khi tạo môn mới với `status == 'active'` (hoặc khôi phục môn `archived` → `active` trong `update_course`): nếu `ent.max_courses is not None` và `active_count >= ent.max_courses` → raise `PlanLimitExceededError` → **HTTP `403 Forbidden`**, `error.code = "PLAN_LIMIT_EXCEEDED"`.
- **Kiểm chứng:**
  - User `free` upload file `25 MB` → `403 PLAN_LIMIT_EXCEEDED`; upload `15 MB` (<= 100 trang) → thành công.
  - User `pro` upload file `25 MB` (<= 500 trang) → thành công.
  - User `free` đang có 5 môn `active`, tạo môn thứ 6 → `403 PLAN_LIMIT_EXCEEDED` (archive 1 môn hoặc nâng Pro → tạo thành công).
  - User `pro` tạo môn thứ 6 → thành công.
- **Rủi ro:** Cần đảm bảo không làm vỡ các test upload/course cũ (nếu `plan_entitlement_service` không được truyền trong unit test tạo service thủ công, fallback đúng cấu hình mặc định).

---

### `P99-05` — Endpoint Public Danh sách Gói (`GET /api/v1/subscriptions/plans`)
- **Phụ thuộc:** `P99-01`, `P99-02`, `P99-04`
- **Mức chạm code:** 🟡 Thêm method repo/service + 1 route mới trong `subscriptions.py`
- **File tác động:**
  - [backend/app/repositories/payment_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/payment_repo.py): thêm `list_plans(active_only: bool = True) -> list[SubscriptionPlan]` sắp xếp `price_vnd ASC NULLS FIRST, code ASC`.
  - [backend/app/services/subscription_service.py](file:///d:/capcap/EduSence/backend/app/services/subscription_service.py): thêm `list_public_plans() -> list[PublicPlanDTO]` kết hợp dữ liệu từ `subscription_plans` + `quota_policies` + `plan_entitlement_service`.
  - [backend/app/api/v1/subscriptions.py](file:///d:/capcap/EduSence/backend/app/api/v1/subscriptions.py): thêm `GET /api/v1/subscriptions/plans` (**public**, không yêu cầu JWT theo QĐ-99K-04).
    - **Response schema chuẩn envelope (`{success: true, data: [...], message: "..."}`):**
      ```json
      {
        "code": "pro",
        "name": "Pro",
        "price_vnd": 99000,
        "duration_days": 30,
        "is_active": true,
        "request_limit_per_day": 300,
        "token_limit_per_day": 80000,
        "question_gen_limit_per_day": 50,
        "max_file_mb": 50,
        "max_pages": 500,
        "max_courses": null,
        "features": { ... }
      }
      ```
- **Kiểm chứng:** Gọi `GET /api/v1/subscriptions/plans` không kèm Authorization header → `200 OK`, trả đúng `free` (`0đ`, `50` req/ngày, `15,000` tokens/ngày, `5` question_gen/ngày, `20MB / 100 trang / 5 môn`) và `pro` (`99,000đ`, `30` ngày, `300` req/ngày, `80,000` tokens/ngày, `50` question_gen/ngày, `50MB / 500 trang / null môn`).

---

### `P99-06` — Kiểm tra & Bổ sung Test Thanh toán SePay (`99,000đ` vs `50,000đ`)
- **Phụ thuộc:** `P99-01`
- **Mức chạm code:** 🟡 Chỉ bổ sung test & xác minh biên (logic động đã có sẵn)
- **File tác động:**
  - Xác minh [payment_service.py](file:///d:/capcap/EduSence/backend/app/services/payment_service.py):
    - `create_payment_qr` đọc `int(plan.price_vnd)` → tự động sinh VietQR `amount=99000`.
    - `process_sepay_webhook`: khi `transfer_amount < tx.amount_vnd` (vd đơn `99,000đ` nhưng khách chuyển `50,000đ`) → đánh dấu `needs_review` (`outcome="underpayment"`), thông báo Admin, **không** kích hoạt Pro. Khi `transfer_amount >= 99000` → hoàn tất thanh toán & kích hoạt Pro `30` ngày.
  - [backend/tests/test_sepay_webhook.py](file:///d:/capcap/EduSence/backend/tests/test_sepay_webhook.py): bổ sung/cập nhật test case tường minh cho đơn `99,000đ` nhận `50,000đ` (`needs_review`) và nhận đủ `99,000đ` (kích hoạt Pro 30 ngày).
- **Kiểm chứng:** `pytest -v tests/test_sepay_webhook.py tests/test_subscriptions.py`.

---

### `P99-07` — Frontend: `PricingPage.vue` Động, Upgrade Prompt (`PLAN_LIMIT_EXCEEDED`) & Mock Data
- **Phụ thuộc:** `P99-04`, `P99-05`
- **Mức chạm code:** 🟡 API/types/mocks/store + 🟠 cập nhật `PricingPage.vue` + 🟢 `UpgradePromptModal.vue`
- **File tác động:**
  - [frontend/src/types/index.ts](file:///d:/capcap/EduSence/frontend/src/types/index.ts) *(hoặc `types/payments.ts`)*: thêm `SubscriptionPlanDTO` khớp response `GET /api/v1/subscriptions/plans`.
  - [frontend/src/api/subscriptions.ts](file:///d:/capcap/EduSence/frontend/src/api/subscriptions.ts): thêm `getSubscriptionPlans()` (`requiresAuth: false`).
  - [frontend/src/features/pricing/composables.ts](file:///d:/capcap/EduSence/frontend/src/features/pricing/composables.ts): thêm `useSubscriptionPlans()`.
  - [frontend/src/features/pricing/PricingPage.vue](file:///d:/capcap/EduSence/frontend/src/features/pricing/PricingPage.vue):
    - Render động 100% từ `useSubscriptionPlans()`: giá tiền (`99.000 VNĐ / 30 ngày`), lượt AI/ngày (`50` / `300`), sinh đề (`5` / `50` lượt/ngày), trần token (`15.000` / `80.000` tokens/ngày), upload (`20 MB · 100 trang` / `50 MB · 500 trang`), số môn học (`5 môn` / `Không giới hạn`).
    - Xóa toàn bộ chuỗi hardcode `50.000`, `20 lượt`, `200 lượt`; xử lý đủ trạng thái loading/error/empty; không dùng mã màu hex cứng mới (chuyển sang semantic token/Tailwind class theo `DESIGN.md`).
  - **Upgrade Prompt gọn cho `PLAN_LIMIT_EXCEEDED` (và `TOKEN_BUDGET_EXCEEDED` 429 cho Free):**
    - [frontend/src/stores/ui.ts](file:///d:/capcap/EduSence/frontend/src/stores/ui.ts): thêm state `upgradePrompt: { title, message, limitType? } | null` + `showUpgradePrompt(...)` / `closeUpgradePrompt()`.
    - *(Tạo mới)* `frontend/src/components/ui/UpgradePromptModal.vue` (mount 1 lần trong `App.vue` / `MainLayout.vue`): hiển thị nguyên nhân rõ ràng + nút **"Xem gói Pro (99.000đ)"** điều hướng tới `/pricing`.
    - [frontend/src/api/httpClient.ts](file:///d:/capcap/EduSence/frontend/src/api/httpClient.ts) (hoặc helper `handlePlanLimitError` gọi tại điểm catch upload/tạo môn/AI): bắt `error.code === 'PLAN_LIMIT_EXCEEDED'` (và `TOKEN_BUDGET_EXCEEDED` khi là gói Free) để mở `UpgradePromptModal` tự động, không lặp code ở từng trang.
  - [frontend/src/features/documents/useUploadQueue.ts](file:///d:/capcap/EduSence/frontend/src/features/documents/useUploadQueue.ts), [frontend/src/features/documents/DropzoneArea.vue](file:///d:/capcap/EduSence/frontend/src/features/documents/DropzoneArea.vue) & [frontend/nginx.conf](file:///d:/capcap/EduSence/frontend/nginx.conf):
    - Nâng giới hạn upload trên trình duyệt theo gói (`20 MB` cho Free / `50 MB` cho Pro qua `getMaxFileSizeBytesForPlan`), tự bật `UpgradePromptModal` nếu Free chọn tệp `20–50 MB`, cập nhật gợi ý trên Dropzone và nới `client_max_body_size 55M` trên Nginx.
  - [frontend/src/mocks/data.ts](file:///d:/capcap/EduSence/frontend/src/mocks/data.ts) & [frontend/src/mocks/handlers.ts](file:///d:/capcap/EduSence/frontend/src/mocks/handlers.ts):
    - Thêm mock `MOCK_SUBSCRIPTION_PLANS` + handler `GET /api/v1/subscriptions/plans`.
    - Cập nhật `amount_vnd: 99000`, URL VietQR mock (`amount=99000`), `MOCK_QUOTA_POLICIES` (`50 / 300`, `15000 / 80000`).
- **Kiểm chứng:** Unit test mới cho helper format gói & `UpgradePrompt` (`frontend/src/features/pricing/...test.ts`), `npm run lint`, `npm test` (Windows runner `scripts/run-tests.mjs`), `npm run build`, và test trực quan trên `http://localhost:3000/pricing`.

---

### `P99-08` — Bộ Test Nghiệm thu Tổng hợp (Backend + Frontend + Docker Verify)
- **Phụ thuộc:** `P99-01` → `P99-07`
- **Mức chạm code:** 🟢 File test mới `backend/tests/test_pro_99k_pricing.py` + 🟡 cập nhật test cũ bị đổi giá trị mặc định
- **Nội dung:**
  1. Viết bộ test tích hợp chuyên biệt `backend/tests/test_pro_99k_pricing.py` phủ đủ **5 test case bắt buộc** trong `pro_99k_pricing_spec.md` §6:
     - TC1: `GET /api/v1/subscriptions/plans` trả đúng `free` (`0đ`, `50` req, `15k` token, `5` question_gen, `20MB/100tr/5 môn`) và `pro` (`99,000đ`, `300` req, `80k` token, `50` question_gen, `50MB/500tr/unlimited`).
     - TC2: Nộp bài thi có nhiều câu tự luận chỉ trừ **1 lượt** global quota; bài chỉ có deterministic/Dense Embedding trừ **0 lượt**.
     - TC3: User `free` upload file `25MB` (hoặc PDF >100 trang) / tạo môn active thứ `6` bị chặn **`403 PLAN_LIMIT_EXCEEDED`**; user `pro` thành công.
     - TC4: SePay webhook nhận `50,000đ` cho đơn `99,000đ` → `needs_review` (không kích hoạt Pro); nhận đủ `99,000đ` → kích hoạt Pro `30` ngày.
     - TC5: `alembic upgrade head` và `alembic downgrade -1` chạy sạch trên PostgreSQL Docker.
  2. Cập nhật các unit test cũ có assert cứng số cũ (`10/150`, `50000`, `100000/300000`) trong `test_quota_manager.py`, `test_subscriptions.py`, `test_sepay_webhook.py`, `test_admin_quotas.py`, `test_ai_usage_logger.py` (không xóa assertion, chỉ cập nhật đúng kỳ vọng mới).
  3. Rebuild Docker (`backend`, `worker`, `frontend`), verify `/api/v1/subscriptions/plans` HTTP `200`, frontend `npm run lint`, `npm test`, `npm run build`, rồi cập nhật hoàn chỉnh [Handoff_99k.md](file:///d:/capcap/EduSence/docs/Handoff_99k.md).

---

## 4. Pha 2 — Các Hạng mục Mở rộng Sau Pha 1 (Chưa Triển khai trong Đợt này theo QĐ-99K-03)

Giữ sẵn cấu hình cờ trong `system_settings['plan_entitlements']` từ Pha 1 để Pha 2 chỉ cần móc guard rất gọn:
- **`P99-P2-01` — Gating Tự luận & File đính kèm (`practice.py` / `grading_service.py`):**
  - Free: giới hạn tự luận tối đa 1 lượt/ngày (feature quota `essay_grading`) và chặn upload file đính kèm bài làm (`POST /api/v1/practice/attempts/{id}/files` → `403 PLAN_LIMIT_EXCEEDED`); Pro: mở khóa đầy đủ.
- **`P99-P2-02` — Gating Export đáp án & Lộ trình ôn bù 70/30 (`export_service.py` / `question_banks.py` / `study_plans.py`):**
  - Free: chỉ cho phép `export_question_bank(..., mode="questions_only")`, chặn `mode="with_answers"` và `weakness_70_30` với `403 PLAN_LIMIT_EXCEEDED`; Pro: mở khóa đầy đủ.
- **`P99-P2-03` — Priority Celery Queue & Model Routing theo `plan_code` (`celery_app.py` / `app/providers/`):**
  - Thêm queue `priority` cho worker xử lý task của user Pro trước Free, và định tuyến model chất lượng cao hơn cho Pro khi có cấu hình riêng trong `config.py`.

---

## 5. Rủi ro & Lưu ý Quan trọng Cần Theo dõi

1. **Tác động UX từ trần Free `15,000` / Pro `80,000` tokens/ngày (theo đúng §2.2):** Một lượt tóm tắt chương hoặc sinh bộ câu hỏi tốn khoảng `5,000–8,500` tokens. Khi `OLLAMA_ENABLED=true` (như Docker hiện tại có `edusense-ollama`), sinh viên chạm trần Cloud Token trong ngày mà vẫn còn Request Limit (`50/300`) sẽ tự động chuyển sang Local Ollama (`0 VNĐ`) để tiếp tục học. Chỉ khi `OLLAMA_ENABLED=false` (hoặc đã dùng hết Request Limit `50/300`) mới trả `HTTP 429` kèm gợi ý nâng cấp Pro cho Free.
2. **Đơn hàng `pending` cũ giá `50,000đ`:** `payment_repo.get_or_create_pending_payment_order()` đã lọc theo `PaymentTransaction.amount_vnd == amount_vnd`, nên user tạo đơn mới sau migration sẽ luôn nhận đơn mới `99,000đ` (không dính đơn cũ). Các đơn cũ `50,000đ` tự hết hạn sau 24 giờ.
3. **Thay đổi chữ ký hàm trong service:** Khi thêm tham số `plan_code: str = "free"` vào `upload_document`, `create_course`, và 5 AI service, luôn đặt giá trị mặc định `"free"` để không phá vỡ các caller/test cũ.

---

## 6. Tiêu chí Hoàn thành (Definition of Done — Pha 1)

- [ ] `DECISION-PO-02` đã được ghi nhận giá mới `99,000 VND / 30 days` trong `workflow/decisions.json`.
- [ ] Migration `0018_pro_99k_pricing_and_quotas.py` chạy sạch `alembic upgrade head` và `alembic downgrade -1` (0 bảng mới).
- [ ] Tất cả 5 nhóm test case bắt buộc tại §6 của `pro_99k_pricing_spec.md` đều **PASS** (`pytest -v`).
- [ ] Không còn chuỗi hardcode `50.000`, `20 lượt`, `200 lượt` trên `PricingPage.vue` và mock data.
- [ ] Frontend `npm run lint`, `npm test`, `npm run build` đều **PASS** (0 lỗi).
- [ ] [Handoff_99k.md](file:///d:/capcap/EduSence/docs/Handoff_99k.md) được cập nhật đầy đủ thay đổi thực tế, kết quả lệnh kiểm chứng, và rủi ro còn lại.
