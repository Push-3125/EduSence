# 10. Discrepancies & Feature Status Matrix — EduSense

> **Bảng Ma trận Trạng thái Tính năng & Báo cáo Đối chiếu Mâu thuẫn (Swagger vs. Frontend vs. Backend)**  
> *Tài liệu phân tích đối chiếu chuyên sâu đối với `docs/swagger.json` dành cho Google AI Studio và Đội ngũ Phát triển Frontend. Bóc tách toàn bộ trạng thái hoàn thiện, các tính năng chưa triển khai, các mâu thuẫn kỹ thuật và các điểm chưa xác định.*

---

## 1. Nguyên tắc Chân lý Dữ liệu (Source of Truth Hierarchy)

Khi xây dựng lại giao diện Frontend bằng Google AI Studio, nếu gặp mâu thuẫn giữa các tài liệu hoặc mã nguồn cũ, AI Agent **bắt buộc tuân thủ thứ tự ưu tiên** sau:

1. **Backend Runtime & Database Models (`backend/app/`)** — *Chân lý số 1 (Highest Authority)*: Mọi logic nghiệp vụ, tên trường DTO, tham số query và HTTP status code thực tế trả về từ server là căn cứ tối thượng.
2. **Swagger / OpenAPI Schema (`docs/swagger.json` hoặc `/openapi.json`)** — *Chân lý số 2*: Khai báo hợp đồng API chính thức của hệ thống (100% khớp với 87 route thực tế).
3. **Tài liệu Đặc tả Handoff này (`docs/frontend-handoff/`)** — *Chân lý số 3*: Đã được phân tích và chuẩn hóa theo Backend Runtime và Swagger Schema.
4. **Frontend Cũ (`frontend/src/`)** — *Chỉ tham khảo ngữ cảnh*: Code FE cũ có nhiều chỗ viết mock data, dùng sai tên trường hoặc giả định sai về API. **Tuyệt đối không sao chép các sai lệch này**.

---

## 2. Bảng Ma trận Trạng thái Chức năng Toàn hệ thống (Executive Status Matrix)

Hệ thống được phân loại rành mạch theo 4 trạng thái kiểm soát:
- `✅ Hoàn thiện`: Đã có đầy đủ Backend Controller, Service, Repository, DB Schema và đã vượt qua kiểm thử. Khớp 100% với route trong `docs/swagger.json`.
- `🟡 Đang triển khai`: Đã có khung logic và API trên Backend nhưng còn phụ thuộc cấu hình môi trường bên thứ ba hoặc còn luồng dở dang.
- `❌ Chưa triển khai`: Chưa có API hoặc chưa triển khai trong backend; hoặc bị chặn bởi quyết định sản phẩm (`DECISION-PO-01`, `DECISION-PO-02`).
- `⚠️ Chưa xác định / Mâu thuẫn`: Có sự sai lệch giữa Swagger, FE cũ và BE, cần tuân thủ giải pháp chuẩn hóa.

### Bảng tổng hợp trạng thái chi tiết từng tính năng (Chuẩn hóa 100% theo Swagger):

| Mã Feature | Tên Tính năng | Phân hệ | Trạng thái Thực tế | Backend Route Thật trong Swagger | Ghi chú & Điểm cần lưu ý |
|---|---|---|:---:|---|---|
| **FEAT-01** | Đăng ký tài khoản (Argon2id) | Auth | `✅ Hoàn thiện` | `POST /api/v1/auth/register` | Tự động cấp gói `free` và hạn ngạch mặc định. |
| **FEAT-02** | Đăng nhập hệ thống | Auth | `✅ Hoàn thiện` | `POST /api/v1/auth/login` | Body dùng `email`, không dùng `username`. |
| **FEAT-02B**| Làm mới & Thu hồi token | Auth | `✅ Hoàn thiện` | `POST /api/v1/auth/refresh`<br>`POST /api/v1/auth/logout` | Cả 2 đều bắt buộc body `{ refresh_token }`. Lưu tại client storage. |
| **FEAT-03** | Đăng nhập Google OAuth2 | Auth | `🟡 Đang triển khai` | `GET /api/v1/auth/google/url`<br>`POST /api/v1/auth/google/callback` | Backend đã có code xử lý, nhưng môi trường local dùng Mock/Dev code; cần Google Client ID thật để chạy production. |
| **FEAT-03B**| Đăng nhập Facebook / Apple | Auth | `❌ Chưa triển khai` | Chưa có API | Bị chặn bởi `DECISION-PO-01`. Chưa triển khai trên Backend. |
| **FEAT-04** | Lấy thông tin cá nhân (`/me`) | Auth | `✅ Hoàn thiện` | `GET /api/v1/auth/me` | Trả về `current_plan_code`, `is_active`, `is_email_verified`. |
| **FEAT-05** | Quản lý Không gian Môn học | Workspace | `✅ Hoàn thiện` | `GET /api/v1/courses`<br>`POST /api/v1/courses`<br>`GET/PUT/PATCH/DELETE /api/v1/courses/{course_id}` | Phân trang `skip/limit`. **Chưa triển khai param `search` ở BE**. |
| **FEAT-06** | Tìm kiếm môn học qua API | Workspace | `❌ Chưa triển khai` | Không có query param `search` | Backend chưa hỗ trợ lọc text. FE mới phải filter client-side. |
| **FEAT-07** | Quản lý Bài tập & Đồ án | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/assignments`<br>`GET/PUT/PATCH/DELETE /api/v1/assignments/{assignment_id}` | Trạng thái: `pending`, `submitted`, `graded`. |
| **FEAT-08** | Lịch thi & Đếm ngược ngày thi | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/exams`<br>`GET/PUT/PATCH/DELETE /api/v1/exams/{exam_id}` | Có phòng thi, loại đề thi, ngày thi. |
| **FEAT-09** | Thời khóa biểu tuần | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/schedules`<br>`GET/DELETE /api/v1/schedules/{schedule_id}` | Thứ trong tuần `day_of_week` (0-6), tiết học, phòng học. |
| **FEAT-10** | Lịch học Hợp nhất (Unified) | Academic | `✅ Hoàn thiện` | `GET /api/v1/calendar` | Tổng hợp tự động Exam, Assignment, Schedule. (Lưu ý: Không có đuôi `/events`). |
| **FEAT-11** | Tải lên tài liệu (PDF, DOCX) | Documents | `✅ Hoàn thiện` | `POST /api/v1/documents/upload` | Hỗ trợ tối đa 25MB. Upload lưu MinIO Silo. |
| **FEAT-12** | Bóc tách & Vector Indexing | Documents | `✅ Hoàn thiện` | `backend/app/tasks/document_tasks.py` | Celery Worker tự động tách chunk và tạo vector pgvector 768-dim. |
| **FEAT-12B**| OCR tài liệu qua Tesseract | Documents | `🟡 Đang triển khai` | Biến `ENABLE_GEMINI_OCR` | Image Docker tối giản chưa cài binary Tesseract; hiện fallback dùng Gemini Vision OCR. |
| **FEAT-13** | Quản lý Kho tài liệu học tập | Documents | `✅ Hoàn thiện` | `GET /api/v1/documents`<br>`GET/DELETE /api/v1/documents/{document_id}` | Trạng thái: `pending`, `processing`, `embedded`, `failed`. Sẵn sàng = `embedded`. Presigned URL qua `GET /documents/{document_id}`. |
| **FEAT-14** | Trợ lý Gia sư AI (RAG Chat) | AI Chat | `✅ Hoàn thiện` | `POST /api/v1/chat/conversations/{conversation_id}/messages` | RAG vector search + GroundingChecker + Gemini AI qua backend adapter. |
| **FEAT-14B**| Streaming Token Chat (SSE/WS)| AI Chat | `❌ Chưa triển khai` | Chưa có streaming route | Chat hiện là REST POST synchronous request/response thông thường. Chưa có SSE/WebSocket streaming. |
| **FEAT-15** | Tóm tắt Kiến thức tài liệu | AI Content | `✅ Hoàn thiện` | `POST /api/v1/documents/{document_id}/summaries`<br>`GET /api/v1/documents/{document_id}/summaries` | Trả về `JobDTO` nếu xử lý nền Celery, hoặc kết quả ngay nếu văn bản ngắn. |
| **FEAT-16** | Phân rã Chương mục học tập | AI Content | `✅ Hoàn thiện` | `GET/POST /api/v1/courses/{course_id}/summary` | Bóc tách cây chương mục `chapters` và `key_concepts`. Khi chưa có trả về HTTP 200 data=null; `status="generating"` hiện "Đang chuẩn bị tóm tắt..." và polling 5s; `status="completed"` hiển thị. |
| **FEAT-17** | Sinh Câu hỏi Trắc nghiệm & Tự luận| Practice | `✅ Hoàn thiện` | `POST /api/v1/question-banks/generate`<br>`POST /api/v1/courses/{course_id}/question-banks/generate` | Tự động tạo ngân hàng câu hỏi phân cấp Bloom từ tài liệu hoặc khóa học. |
| **FEAT-18** | Phòng Luyện thi & Chấm điểm Tự động| Practice | `✅ Hoàn thiện` | `POST /api/v1/practice/banks/{bank_id}/attempts`<br>`POST /api/v1/practice/attempts/{attempt_id}/submit` | `PracticeAttempt.status`: `in_progress`, `graded`. Giữ hỗ trợ trạng thái chấm nền (`graded_at === null`) để dùng khi Backend đổi sang bất đồng bộ. |
| **FEAT-18B**| Xuất đề thi ra file PDF | Practice | `❌ Chưa triển khai` | Chưa có API export PDF | Hiện chỉ xem và làm trực tiếp trên web, chưa có PDF exporter. |
| **FEAT-19** | Sinh Kế hoạch Học tập thích ứng | Study Plan | `✅ Hoàn thiện` | `POST /api/v1/study-plans/generate`<br>`GET /api/v1/study-plans` | Phân bổ bài học dựa trên ngày thi và khối lượng tài liệu. |
| **FEAT-20** | Tương tác & Chấp thuận Kế hoạch | Study Plan | `✅ Hoàn thiện` | `POST /api/v1/study-plans/{plan_id}/items/{item_id}/accept`<br>`POST /api/v1/study-plans/{plan_id}/items/{item_id}/dismiss`<br>`POST /api/v1/study-plans/{plan_id}/items/{item_id}/complete` | Tác vụ `accept` tự động đồng bộ vào Lịch học `/calendar`. |
| **FEAT-21** | Bảng Thống kê Tiến độ (Progress) | Dashboard | `✅ Hoàn thiện` | `GET /api/v1/progress/dashboard` | Cung cấp `overall_progress_percent`, `on_track_count`, `at_risk_count`, `overdue_count`, `upcoming_urgent_deadlines`. |
| **FEAT-22** | Kiểm tra Gói cước Hiện tại | Subscription | `✅ Hoàn thiện` | `GET /api/v1/subscriptions/current` | Trả về `plan_code`, `plan_name`, `status`, `days_remaining`, `is_active`. |
| **FEAT-22B**| Số lượt AI đã dùng / Quota User | Quota | `❌ Chưa có API` | **Chưa có API** phía người dùng | Backend chưa có endpoint trả về `used_today / daily_limit` cho người học. Do đó banner quota $\ge 80\%$ chưa có API. |
| **FEAT-23** | Nâng cấp Gói Pro qua VietQR | Payment | `✅ Hoàn thiện` | `POST /api/v1/payments/create-qr`<br>`GET /api/v1/payments/{payment_id}/status` | Tạo mã VietQR chuẩn NAPAS 247; SePay Webhook tự động kích hoạt. |
| **FEAT-23B**| Cổng Thanh toán Thẻ (Visa/Stripe)| Payment | `❌ Chưa triển khai` | Chưa có API | Bị chặn bởi `DECISION-PO-02`. Hiện chỉ hỗ trợ duy nhất VietQR SePay. |
| **FEAT-24** | Quản trị Người dùng (Admin) | Admin | `✅ Hoàn thiện` | `GET /api/v1/admin/users`<br>`PATCH /api/v1/admin/users/{user_id}/status` | Khóa/Mở tài khoản (`is_active`), đổi vai trò, đổi gói. |
| **FEAT-25** | Giám sát Chi phí AI & Quota Admin| Admin | `✅ Hoàn thiện` | `GET /api/v1/admin/ai/analytics`<br>`GET /api/v1/admin/system/overview` | Thống kê token, latency, chi phí Gemini theo ngày/tháng. |

---

## 3. Bảng Đối chiếu Chi tiết 14 Điểm Mâu thuẫn & Lệch Route so với Swagger

Dưới đây là bảng phân tích toàn bộ **14 điểm mâu thuẫn và sai lệch route** so với `docs/swagger.json`. Frontend mới xây dựng bằng Google AI Studio **phải tuân thủ cột "Giải pháp Chuẩn cho Frontend Mới"**.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                           BẢNG ĐỐI CHIẾU MÂU THUẪN VÀ LỆCH ROUTE SWAGGER TOÀN DIỆN                             │
└────────────────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

### Mâu thuẫn 1: Payload Đăng nhập (`/api/v1/auth/login`)
- **Tài liệu cũ / Mock**: Dùng `{ "username": "user@example.com", "password": "..." }`.
- **Swagger khai báo**: `LoginRequest` nhận `email` (string) và `password` (string).
- **Hậu quả nếu code sai**: Backend ném lỗi `HTTP 422 Unprocessable Entity` ("field 'email' is required").
- **Giải pháp chuẩn cho FE mới**: Bắt buộc gửi payload JSON: `{ "email": "user@example.com", "password": "..." }`.

---

### Mâu thuẫn 2: Cơ chế Refresh Token (`/api/v1/auth/refresh`)
- **Tài liệu cũ / Mock**: Giả định refresh token được lưu ngầm và gọi `POST /auth/refresh` với body rỗng.
- **Swagger khai báo**: `RefreshRequest` bắt buộc body: `{ "refresh_token": "string" }`.
- **Hậu quả nếu code sai**: Backend ném lỗi `HTTP 422 Unprocessable Entity`.
- **Giải pháp chuẩn cho FE mới**: FE lưu `refresh_token` trong Web Storage và truyền rõ ràng trong Request Body: `{ "refresh_token": "<refreshTokenString>" }`.

---

### Mâu thuẫn 3: Cơ chế Đăng xuất (`/api/v1/auth/logout`)
- **Tài liệu cũ / Mock**: Gọi `POST /api/v1/auth/logout` không gửi body.
- **Swagger khai báo**: `LogoutRequest` bắt buộc body: `{ "refresh_token": "string" }`.
- **Hậu quả nếu code sai**: Backend ném lỗi `HTTP 422`. Token không được đưa vào danh sách thu hồi.
- **Giải pháp chuẩn cho FE mới**: Gửi request body `{ "refresh_token": "<currentRefreshToken>" }`.

---

### Mâu thuẫn 4: Chuẩn Phân trang (`skip/limit` vs `page/limit`)
- **Tài liệu cũ / Mock**: Dùng `page` và `pageSize` (ví dụ: `page=1&limit=10`).
- **Swagger khai báo**: Hơn 10 endpoints danh sách dùng query parameters: `skip` (int, default 0) và `limit` (int, default 20/50).
- **Hậu quả nếu code sai**: Nếu FE gửi `page=2`, Backend bỏ qua param này và lấy `skip=0`, danh sách không đổi trang.
- **Giải pháp chuẩn cho FE mới**: Dùng công thức: `skip = (page - 1) * limit`. Gửi query: `?skip=0&limit=50`.

---

### Mâu thuẫn 5: Chức năng Tìm kiếm Môn học (`GET /api/v1/courses`)
- **Tài liệu cũ / Mock**: Gửi param `?search=OOP`.
- **Swagger khai báo**: `GET /api/v1/courses` chỉ nhận: `status`, `semester`, `academic_year`, `skip`, `limit`. **KHÔNG CÓ tham số `search`**.
- **Hậu quả nếu code sai**: BE bỏ qua tham số `search`, người dùng gõ tìm kiếm nhưng không lọc được kết quả.
- **Giải pháp chuẩn cho FE mới**: Thực hiện **Client-side Filtering** (lọc trực tiếp trên mảng danh sách đã tải về).

---

### Mâu thuẫn 6: Tên trường Thông tin Gói cước (`/api/v1/auth/me`)
- **Tài liệu cũ / Mock**: Đọc trường `user.plan`.
- **Swagger khai báo**: Schema `UserData` định nghĩa trường là `current_plan_code` (string: `'free'` | `'pro'`).
- **Hậu quả nếu code sai**: `user.plan` luôn trả về `undefined`, FE khóa nhầm tính năng.
- **Giải pháp chuẩn cho FE mới**: Đọc chính xác `user.current_plan_code`.

---

### Mâu thuẫn 7: Cấu trúc Trạng thái Tác vụ Nền (`GET /api/v1/jobs/{job_id}`)
- **Tài liệu cũ / Mock**: Trả về `{ job_id, result, error }`.
- **Swagger khai báo**: Schema `JobDTO` gồm: `id` (UUID), `status`, `progress_percent` (int 0-100), `result_payload` (dict), `error_code`, `error_message`.
- **Giải pháp chuẩn cho FE mới**: Dùng `job.id`, hiển thị thanh tiến trình từ `job.progress_percent` và lấy kết quả từ `job.result_payload`.

---

### Mâu thuẫn 8: Sai lệch Route Tạo Mã Thanh toán VietQR
- **Tài liệu cũ ghi**: `POST /api/v1/payments/create-order`
- **Swagger khai báo THẬT**: `POST /api/v1/payments/create-qr` (Response HTTP 201: `PaymentQRResponse`).
- **Schema Response thực tế từ Swagger (`PaymentQRData`)**:
  ```json
  {
    "success": true,
    "message": "Payment QR code generated successfully.",
    "data": {
      "payment_id": "uuid-string",
      "reference_code": "EDUPRO_8921",
      "amount_vnd": 50000,
      "qr_url": "https://img.vietqr.io/...",
      "account_number": "123456789",
      "bank_name": "MBBank",
      "status": "pending"
    }
  }
  ```

---

### Mâu thuẫn 9: Sai lệch Route Kiểm tra Trạng thái Thanh toán & Điều kiện dừng Polling
- **Tài liệu cũ ghi**: `GET /api/v1/payments/check-status/{code}` hoặc `{order_code}`
- **Swagger khai báo THẬT**: `GET /api/v1/payments/{payment_id}/status` (Path param là `payment_id` dạng UUID).
- **Quy tắc Polling FE**: Polling dừng khi `status` thuộc `{completed, paid, failed, cancelled, expired}`; `completed` hoặc `paid` là thành công, sau đó kích hoạt làm mới `GET /api/v1/subscriptions/current`.

---

### Mâu thuẫn 10: Sai lệch Route Thống kê Dashboard & Thiếu Quota User API
- **Tài liệu cũ ghi**: `GET /api/v1/progress/summary` và `GET /api/v1/quotas/my-quota`.
- **Swagger khai báo THẬT**:
  1. `GET /api/v1/progress/dashboard` (Response HTTP 200: `DashboardProgressResponse`).
     **Schema Response thực tế từ Swagger (`DashboardProgressResponseData`)**:
     ```json
     {
       "success": true,
       "message": "Academic progress dashboard retrieved successfully.",
       "data": {
         "total_courses": 4,
         "overall_progress_percent": 68.5,
         "on_track_count": 3,
         "at_risk_count": 1,
         "overdue_count": 0,
         "upcoming_urgent_deadlines": 2,
         "courses": [
           {
             "course_id": "uuid",
             "course_name": "Kinh tế lượng",
             "course_code": "ECO301",
             "progress_percent": 75.0,
             "status": "on_track",
             "completed_assignments": 3,
             "total_assignments": 4,
             "completed_exams": 1,
             "total_exams": 2
           }
         ]
       }
     }
     ```
  2. `GET /api/v1/subscriptions/current` (Response HTTP 200: `SubscriptionResponse`).
     **Schema Response thực tế từ Swagger (`SubscriptionData`)**:
     ```json
     {
       "success": true,
       "message": "Subscription retrieved successfully.",
       "data": {
         "id": "uuid",
         "plan_code": "free",
         "plan_name": "Gói Miễn Phí",
         "status": "active",
         "starts_at": "2026-01-01T00:00:00Z",
         "ends_at": null,
         "is_active": true,
         "days_remaining": 0
       }
     }
     ```
  3. **LƯU Ý QUAN TRỌNG VỀ QUOTA**: Backend **CHƯA CÓ API** cấp số lượt AI đã dùng trong ngày (`used_today / daily_limit`) cho người học. Do đó, banner cảnh báo quota $\ge 80\%$ chưa có API để kích hoạt ở client.

---

### Mâu thuẫn 11: Sai lệch Route và Response Gửi Tin Nhắn Chat
- **Tài liệu cũ ghi**: `POST /api/v1/chat/threads/{id}/messages`
- **Swagger khai báo THẬT**: `POST /api/v1/chat/conversations/{conversation_id}/messages` (Response HTTP 200: `SendMessageResponse`).
- **Schema Response thực tế từ Swagger (`ChatResponseData`)**:
  ```json
  {
    "success": true,
    "message": "Response generated successfully.",
    "data": {
      "is_ai_generated": true,
      "disclaimer": "AI-Generated response. Please verify critical academic information.",
      "message": {
        "id": "uuid",
        "conversation_id": "uuid",
        "role": "assistant",
        "content": "Nội dung phản hồi Markdown...",
        "model_name": "google-gemini",
        "prompt_tokens": 120,
        "completion_tokens": 350,
        "latency_ms": 1250,
        "created_at": "2026-11-08T15:00:00Z"
      }
    }
  }
  ```

---

### Mâu thuẫn 12: Sai lệch Route Lịch học Hợp nhất
- **Tài liệu cũ ghi**: `GET /api/v1/calendar/events`
- **Swagger khai báo THẬT**: `GET /api/v1/calendar` (Tham số: `start_date`, `end_date`, `course_id`).

---

### Mâu thuẫn 13: Sai lệch Route Tóm tắt & Phân rã Chương mục
- **Tài liệu cũ ghi**: `POST /api/v1/summaries/generate` và `POST /api/v1/chapters/generate`.
- **Swagger khai báo THẬT**:
  * Tóm tắt tài liệu: `POST /api/v1/documents/{document_id}/summaries`.
  * Bóc tách chương mục môn học: `POST /api/v1/courses/{course_id}/summary` (Xem lại qua `GET /api/v1/courses/{course_id}/summary`).

---

### Mâu thuẫn 14: Sai lệch Route Phòng Luyện thi & Tương tác Kế hoạch
- **Tài liệu cũ ghi**: `/api/v1/practice/sessions` và `PUT /api/v1/study-plans/items/{id}`.
- **Swagger khai báo THẬT**:
  * Bắt đầu lượt luyện thi: `POST /api/v1/practice/banks/{bank_id}/attempts`.
  * Nộp bài kiểm tra: `POST /api/v1/practice/attempts/{attempt_id}/submit`.
  * Thao tác kế hoạch: `POST /api/v1/study-plans/{plan_id}/items/{item_id}/accept` (hoặc `dismiss`, `complete`).

---

## 4. Danh sách các Tính năng "Chưa triển khai" & "Chưa có API" (Cần lưu ý)

### 4.1. Các tính năng "Chưa triển khai" / "Chưa có API"
1. **Chưa có API theo dõi số lượt AI đã dùng của người dùng (User Quota Usage API)**:
   - *Hiện trạng*: Trong `docs/swagger.json`, hệ thống chỉ có `GET /api/v1/subscriptions/current` (trả về gói cước) và các API quota dành cho Admin (`/api/v1/admin/ai/quotas`). **Chưa có API cấp số lượt đã dùng trong ngày** (`rag_queries_used`, `summaries_used`, `daily_limit`) cho tài khoản người học bình thường.
   - *Yêu cầu FE*: **Chưa có API** để hiển thị thanh tiến trình % quota đã dùng và banner cảnh báo quota $\ge 80\%$. Tạm thời hiển thị gói cước hiện tại (`Free` / `Pro`) và số ngày còn lại lấy từ `GET /api/v1/subscriptions/current`.
2. **Đăng nhập Mạng xã hội khác (Facebook, Apple, GitHub)**:
   - Backend **chưa có API**. Bị hoãn bởi `DECISION-PO-01`. Chỉ hỗ trợ Email/Mật khẩu và Google Login.
3. **Cổng Thanh toán Thẻ Quốc tế (Stripe, VNPAY, Momo)**:
   - Backend **chưa có API**. Bị hoãn bởi `DECISION-PO-02`. Chỉ hỗ trợ duy nhất VietQR SePay.
4. **Chat Streaming Token (Server-Sent Events / WebSockets)**:
   - Backend **chưa có API** streaming. `POST /api/v1/chat/conversations/{conversation_id}/messages` trả về đồng bộ trọn vẹn tin nhắn. FE hiển thị trạng thái "Đang suy nghĩ..." khi chờ response.
5. **Xuất đề thi ra tệp PDF / Word**:
   - Backend **chưa có API**. FE hỗ trợ in trực tiếp bằng `@media print`.
6. **Tham số tìm kiếm môn học phía Backend**:
   - `GET /api/v1/courses` không có param `search`. FE lọc client-side trên danh sách.

---

## 5. Tóm tắt Chỉ dẫn Kỹ thuật cho Google AI Studio

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        QUY TẮC VÀNG CHO GOOGLE AI STUDIO                               │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Luôn đối chiếu đường dẫn API với docs/swagger.json.                                 │
│ 2. Đăng nhập bắt buộc gửi { email, password } (không gửi username).                    │
│ 3. Refresh và Logout bắt buộc gửi Body { refresh_token } qua payload JSON.             │
│ 4. Phân trang dùng công thức: skip = (page - 1) * limit.                               │
│ 5. Đọc gói cước từ user.current_plan_code hoặc GET /subscriptions/current.             │
│ 6. Tiến trình tác vụ đọc từ JobDTO.progress_percent và result_payload.                 │
│ 7. Giao diện: Phương án 1 (Modern Purple & Minimal) + Layout tự do tối ưu E-Learning. │
└────────────────────────────────────────────────────────────────────────────────────────┘
```
