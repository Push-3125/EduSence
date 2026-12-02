# Đặc tả Yêu cầu: Nâng cấp Gói Pro lên 99,000 VNĐ / 30 ngày & Hạn mức Free 50 / Pro 300

> [!IMPORTANT]
> **Trạng thái: ĐÃ CHỐT (Approved by Product Owner — 2026-12-02)**
> - Chốt mức giá Pro: **`99,000 VNĐ / 30 ngày`**, hạn mức **Free = 50 / Pro = 300 requests/ngày**.
> - Chốt giữ giới hạn gói Free ở **`20 MB / 100 trang / 5 môn học`**.
> - Người triển khai thực hiện theo đúng các mục bên dưới, **không tạo thêm bảng database mới** (giữ nguyên 46 bảng hiện tại) và tuân thủ các Invariants trong `AGENTS.md`.

---

## 1. Bảng Quyền lợi & Hạn mức Mới (Free vs Pro)

| Tiêu chí | Gói **Free** | Gói **Pro** | Ghi chú triển khai |
| :--- | :--- | :--- | :--- |
| **Giá bán / Chu kỳ** | `0 VNĐ` / Không giới hạn | **`99,000 VNĐ` / 30 ngày** | Cập nhật `DECISION-PO-02` & `subscription_plans` |
| **Tổng AI Requests / ngày** | **`50`** requests/ngày | **`300`** requests/ngày | Lưu tại `quota_policies.request_limit_per_day` |
| **Sinh bộ câu hỏi (`question_gen`)** | **`5`** lượt/ngày | **`50`** lượt/ngày | Giới hạn theo feature trong `quota_service.py` |
| **Trần Cloud Token / ngày (Fair-use)** | **`15,000`** tokens/ngày | **`80,000`** tokens/ngày | Lưu tại `quota_policies.token_limit_per_day` (~2.4M tokens/tháng, bảo toàn biên lãi ~50%) |
| **Giới hạn kích thước & số trang file** | Tối đa **`20 MB`**, **`100` trang** | Tối đa **`50 MB`**, **`500` trang** | Kiểm tra theo `plan_code` tại endpoint upload `documents.py` |
| **Số môn học đang hoạt động** | Tối đa **`5` môn** | **Không giới hạn** | Kiểm tra theo `plan_code` khi tạo mới tại `courses.py` |
| **Chấm tự luận & đính kèm file** | Chấm trắc nghiệm & câu ngắn cơ bản; tự luận tối đa 1 lượt/ngày (hoặc giới hạn text) | **Mở khóa đầy đủ** chấm Tự luận AI Rubric + đọc file đính kèm (PDF/DOCX/ảnh) | Kiểm tra quyền tại `practice.py` / `grading_service.py` |
| **Cá nhân hóa & Export (YC 9, 10)** | Study Plan cơ bản; Export chỉ đề bài (PDF/DOCX) | **Full:** Lộ trình ôn bù chương yếu (70/30) + **Export kèm đáp án, giải thích & nhãn CLO** | Kiểm tra tại `study_plans.py` & endpoint export |
| **Định tuyến Model & Hàng đợi** | Model tiêu chuẩn / hàng đợi thường | **Ưu tiên Cloud Model chất lượng cao + Priority Celery Queue** | Định tuyến theo `plan_code` trong `app/providers/` |

---

## 2. Cơ chế Bảo vệ Chi phí & Trừ Quota Công bằng

### 2.1. Sửa cách trừ Quota khi Chấm bài (`grading_service.py`)
* **Hiện trạng lỗi UX:** Hiện tại `grading_service.py` gọi `quota_service.reserve()` **cho từng câu tự luận/câu ngắn**, khiến 1 bài thi Giữa kỳ có 5 câu tốn tới 5 lượt quota.
* **Yêu cầu mới:**
  * Gộp tính **1 lần nộp bài thi (`submit_attempt`) = tối đa 1 request quota** (nếu trong bài có ít nhất 1 câu cần gọi LLM).
  * Nếu toàn bộ bài được chấm bằng tầng `deterministic` / `Dense Embedding` không gọi Cloud LLM → **không trừ quota (0 request)**.

### 2.2. Kiểm soát hai tầng: Request + Cloud Token Budget (`quota_service.py`)
* Kiểm tra đồng thời `requests_used < request_limit_per_day` **và** `tokens_used < token_limit_per_day` trên Redis (fail-closed nếu Redis không khả dụng).
* **Khi vượt trần Cloud Token trong ngày nhưng vẫn còn Request Limit:**
  * Nếu đã kích hoạt Local Ollama (theo đặc tả Phase 1): tự động định tuyến sang Local Ollama (`0 VNĐ`) để sinh viên vẫn tiếp tục học được.
  * Nếu Local Ollama tắt: trả HTTP `429` kèm thông báo rõ đã đạt giới hạn token trong ngày và gợi ý nâng cấp Pro (nếu đang ở gói Free).

---

## 3. Thay đổi Database (0 Bảng Mới — Reversible Migration)

Giữ nguyên 46 bảng hiện tại, chỉ tạo **1 Alembic migration mới** (không sửa đổi các migration `0001`, `0002` đã chạy):

1. **Cập nhật dữ liệu `subscription_plans`:**
   ```sql
   UPDATE subscription_plans
   SET price_vnd = 99000, duration_days = 30, is_active = TRUE, updated_at = CURRENT_TIMESTAMP
   WHERE code = 'pro';
   ```
2. **Cập nhật dữ liệu `quota_policies`:**
   * Gói `free`: `request_limit_per_day = 50`, `token_limit_per_day = 15000`, `warning_threshold_percent = 80`.
   * Gói `pro`: `request_limit_per_day = 300`, `token_limit_per_day = 80000`, `warning_threshold_percent = 80`.
3. **Cấu hình quyền lợi gói (không cần bảng mới):**
   * Lưu JSON cấu hình giới hạn theo gói (`max_file_mb`, `max_pages`, `max_courses`, `features`) trong bảng **`system_settings`** (`key = 'plan_entitlements'`) để Admin chỉnh được runtime mà không đổi schema. *(Hoặc tùy chọn thêm duy nhất 1 cột `features JSONB` vào `subscription_plans`).*
4. **Hàm `downgrade()`:** Khôi phục lại `price_vnd = 50000` và `request_limit_per_day` về `10 / 150`, `token_limit_per_day = NULL`.

---

## 4. Thay đổi Backend (`backend/app/`)

1. **Bổ sung Endpoint công khai danh sách gói (`subscriptions.py`):**
   * `GET /api/v1/subscriptions/plans` (yêu cầu đăng nhập hoặc public): Trả về danh sách gói `free`, `pro` đọc trực tiếp từ `subscription_plans` + `quota_policies` + `plan_entitlements`, gồm: `code`, `name`, `price_vnd`, `duration_days`, `request_limit_per_day`, `token_limit_per_day`, `question_gen_limit_per_day`, `features`.
2. **Cập nhật `config.py` & `quota_service.py`:**
   * Đổi fallback defaults: `DEFAULT_FREE_DAILY_QUOTA = 50`, `DEFAULT_PRO_DAILY_QUOTA = 300`, `FREE_DAILY_QUESTION_GEN_LIMIT = 5`, `PRO_DAILY_QUESTION_GEN_LIMIT = 50`.
   * Cập nhật `AIQuotaService` ưu tiên đọc `request_limit_per_day` và `token_limit_per_day` từ `quota_policies` (cache Redis TTL ngắn) để đồng bộ khi Admin thay đổi.
3. **Bổ sung Entitlement Guard (`plan_guard` / Service checks):**
   * `documents.py` / `document_service.py`: Check `file_size_bytes <= max_file_mb * 1024 * 1024` và số trang theo gói (`20MB / 100 trang` cho Free; `50MB / 500 trang` cho Pro) → trả HTTP `403 Forbidden` (kèm error code `PLAN_LIMIT_EXCEEDED`) nếu vượt.
   * `courses.py` / `course_service.py`: Check số môn active của user Free $\le 5$.
4. **Kiểm tra Thanh toán SePay (`payments.py` / `payment_service.py`):**
   * Đảm bảo đơn tạo VietQR đọc giá động từ `subscription_plans.price_vnd` (`99000`).
   * Webhook SePay đối soát số tiền thực nhận `>= 99000`; nếu chuyển khoản thiếu (vd chuyển `50000` theo giá cũ) giữ trạng thái `needs_review` và không kích hoạt Pro.

---

## 5. Thay đổi Frontend & Mock Data (`frontend/src/`)

1. **Sửa `PricingPage.vue` (Xóa bỏ hardcode):**
   * Gọi `GET /api/v1/subscriptions/plans` để render động giá tiền (`99.000 VNĐ / tháng`), số lượt AI mỗi ngày (`50 lượt` / `300 lượt`), giới hạn dung lượng upload (`20MB` / `50MB`) và danh sách quyền lợi — xóa bỏ hoàn toàn các chuỗi hardcode `50.000`, `20 lượt`, `200 lượt`.
2. **Hiển thị thông báo nâng cấp gọn gàng (Upgrade Prompt):**
   * Khi API trả mã lỗi `PLAN_LIMIT_EXCEEDED` (vượt 20MB, quá 5 môn, hoặc chạm tính năng Pro), Frontend hiển thị thông báo rõ nguyên nhân kèm nút dẫn sang trang `/pricing`.
3. **Cập nhật Mock Data (`mocks/data.ts`, `mocks/handlers.ts`):**
   * Cập nhật `amount_vnd: 99000`, URL VietQR mock, và quota `50 / 300` khớp với backend mới.

---

## 6. Tiêu chí Nghiệm thu & Kiểm thử

* **Approval Gate (`AGENTS.md`):** Cần cập nhật `DECISION-PO-02` qua `python workflow/workflow.py approve` để ghi nhận mức giá mới `99,000 VND / 30 days` trước khi triển khai.
* **Test Cases bắt buộc (`pytest -v`):**
  1. `GET /api/v1/subscriptions/plans` trả đúng `free` (`0đ`, `50` req/ngày) và `pro` (`99,000đ`, `300` req/ngày).
  2. Nộp bài thi có nhiều câu tự luận chỉ trừ **1 lượt** trong global quota thay vì trừ theo từng câu.
  3. User `free` upload file `25MB` hoặc tạo môn thứ `6` bị chặn `403 PLAN_LIMIT_EXCEEDED`; user `pro` thực hiện thành công.
  4. SePay webhook nhận `50,000đ` cho đơn `99,000đ` → chuyển `needs_review` (không kích hoạt Pro); nhận đủ `99,000đ` → kích hoạt Pro 30 ngày thành công.
  5. Test `alembic upgrade head` và `alembic downgrade -1` sạch sẽ.
* **Verify Frontend:** `npm run lint`, `npm run test:unit -- --run`, `npm run build` pass không lỗi.
