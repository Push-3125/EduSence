# 02. Feature Specification — EduSense

> **Đặc tả Chi tiết Toàn bộ Tính năng của Hệ thống EduSense**  
> *Tài liệu phân tích chức năng (Feature Analysis), ma trận trạng thái thực tế, luồng dữ liệu vào/ra, các trạng thái giao diện và các điểm mâu thuẫn/chưa triển khai cần lưu ý.*

---

## 1. Bảng Ma trận Trạng thái Chức năng Toàn hệ thống (Executive Status Matrix)

Nhằm đảm bảo Google AI Studio và kỹ sư Frontend không giả định sai hoặc tự suy diễn các tính năng chưa tồn tại trên Backend, toàn bộ chức năng được phân loại rõ ràng theo 4 trạng thái:
- `✅ Hoàn thiện`: Đã có đầy đủ Backend Controller, Service, Repository, DB Schema và đã vượt qua kiểm thử.
- `🟡 Đang triển khai`: Đã có API/logic trên Backend nhưng còn phụ thuộc cấu hình môi trường bên ngoài (Google OAuth2, OCR Vision, SMTP).
- `❌ Chưa triển khai`: Chưa có API hoặc chưa triển khai trong backend; hoặc bị chặn bởi quyết định sản phẩm (`DECISION-PO-01`, `DECISION-PO-02`).
- `⚠️ Chưa xác định / Mâu thuẫn`: Có sự sai lệch giữa Swagger, Frontend cũ và Backend runtime, cần làm rõ và tuân thủ chuẩn Backend runtime.

### Bảng tổng hợp trạng thái thực tế:

| Mã Tính năng | Tên Chức năng | Phân hệ | Trạng thái Thực tế | Mâu thuẫn / Chưa xác định / Chưa triển khai |
|---|---|---|:---:|---|
| **FEAT-01** | Đăng ký sinh viên (Argon2id) | Auth | `✅ Hoàn thiện` | Cấp gói `free` và hạn ngạch mặc định. Không có mâu thuẫn. |
| **FEAT-02** | Đăng nhập hệ thống | Auth | `✅ Hoàn thiện` | **Mâu thuẫn**: Swagger & BE dùng `email`, FE cũ một số nơi gửi `username`. |
| **FEAT-02B**| Refresh & Logout Token | Auth | `✅ Hoàn thiện` | **Mâu thuẫn**: Swagger & BE bắt buộc `{ refresh_token }` trong body, FE cũ nhầm là body rỗng. |
| **FEAT-03** | Đăng nhập Google OAuth2 | Auth | `🟡 Đang triển khai` | **Chưa xác định**: BE đã có router nhưng phụ thuộc `GOOGLE_CLIENT_ID` thật ở production. |
| **FEAT-03B**| Đăng nhập Facebook / Apple | Auth | `❌ Chưa triển khai` | **Chưa triển khai**: Bị chặn bởi `DECISION-PO-01`. BE chưa có API. |
| **FEAT-04** | Khôi phục mật khẩu (SMTP) | Auth | `🟡 Đang triển khai` | **Chưa xác định**: Backend có logic nhưng SMTP đang dùng mock trên local. |
| **FEAT-05** | Thông tin cá nhân (`/auth/me`) | Auth | `✅ Hoàn thiện` | **Mâu thuẫn**: Tên trường là `current_plan_code`, FE cũ một số nơi đọc `plan`. |
| **FEAT-06** | Quản lý Không gian Môn học | Workspace | `✅ Hoàn thiện` | `GET/POST /api/v1/courses`, `GET/PUT/PATCH/DELETE /api/v1/courses/{course_id}`. Phân trang `skip/limit`. |
| **FEAT-06B**| Tìm kiếm môn học qua query `search`| Workspace | `❌ Chưa triển khai` | **Chưa triển khai**: BE `GET /courses` không có param `search`. FE mới phải lọc client-side. |
| **FEAT-07** | Theo dõi Bài tập & Deadline | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/assignments`, `GET/PUT/PATCH/DELETE /api/v1/assignments/{assignment_id}`. |
| **FEAT-08** | Lịch thi & Đếm ngược ngày thi | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/exams`, `GET/PUT/PATCH/DELETE /api/v1/exams/{exam_id}`. |
| **FEAT-09** | Thời khóa biểu định kỳ | Academic | `✅ Hoàn thiện` | `GET/POST /api/v1/schedules`, `GET/DELETE /api/v1/schedules/{schedule_id}`. |
| **FEAT-10** | Lịch học tập hợp nhất (Unified) | Academic | `✅ Hoàn thiện` | `GET /api/v1/calendar` (Lưu ý: Không có đuôi `/events`). |
| **FEAT-11** | Upload tài liệu (PDF, DOCX) | Documents | `✅ Hoàn thiện` | `POST /api/v1/documents/upload` lên MinIO Private Bucket. |
| **FEAT-12** | Bóc tách & Vector Indexing RAG | Documents | `✅ Hoàn thiện` | Celery task tự động sinh chunk 800 ký tự và vector pgvector 768-dim. |
| **FEAT-12B**| OCR tài liệu scan Tesseract | Documents | `🟡 Đang triển khai` | **Chưa xác định**: Docker image chưa có Tesseract binary; fallback sang Gemini Vision qua `ENABLE_GEMINI_OCR`. |
| **FEAT-13** | Quản lý & Presigned URL Tài liệu | Documents | `✅ Hoàn thiện` | `GET /api/v1/documents`, `GET/DELETE /api/v1/documents/{document_id}` (Presigned link 15 phút). |
| **FEAT-14** | Trợ lý Gia sư AI (RAG Chat) | AI Chat | `✅ Hoàn thiện` | `POST /api/v1/chat/conversations/{conversation_id}/messages` + pgvector + trích dẫn citations. |
| **FEAT-14B**| Chat Streaming Token (SSE/WS) | AI Chat | `❌ Chưa triển khai` | **Chưa triển khai**: Hiện chỉ là REST POST synchronous thông thường, chưa có SSE streaming. |
| **FEAT-15** | Tóm tắt tài liệu AI (Summary) | AI Content | `✅ Hoàn thiện` | `POST /api/v1/documents/{document_id}/summaries`. Trả về `JobDTO` với trường `id` và `progress_percent`. |
| **FEAT-16** | Phân rã Chương mục môn học | AI Content | `✅ Hoàn thiện` | `GET/POST /api/v1/courses/{course_id}/summary` bóc tách cây chương mục `chapters`. |
| **FEAT-17** | Tự động sinh Ngân hàng câu hỏi | Practice | `✅ Hoàn thiện` | `POST /api/v1/question-banks/generate` hoặc `POST /api/v1/courses/{course_id}/question-banks/generate`. |
| **FEAT-18** | Phòng Luyện thi & Chấm điểm AI | Practice | `✅ Hoàn thiện` | `POST /api/v1/practice/banks/{bank_id}/attempts`, `POST /api/v1/practice/attempts/{attempt_id}/submit`. |
| **FEAT-18B**| Xuất đề thi ra file PDF | Practice | `❌ Chưa triển khai` | **Chưa triển khai**: Backend chưa có thư viện export PDF. |
| **FEAT-19** | Sinh Kế hoạch Học tập thích ứng | Study Plan | `✅ Hoàn thiện` | `POST /api/v1/study-plans/generate`, `GET /api/v1/study-plans`. |
| **FEAT-20** | Chấp thuận / Hoàn thành Kế hoạch | Study Plan | `✅ Hoàn thiện` | `POST /api/v1/study-plans/{plan_id}/items/{item_id}/accept` tự động đồng bộ vào Lịch. |
| **FEAT-21** | Bảng Thống kê Tiến độ (Progress) | Dashboard | `✅ Hoàn thiện` | `GET /api/v1/progress/dashboard` (overall_progress_percent, on_track_count...). |
| **FEAT-22** | Kiểm tra Gói cước Hiện tại | Subscription | `✅ Hoàn thiện` | `GET /api/v1/subscriptions/current` (plan_code, plan_name, days_remaining). |
| **FEAT-22B**| Theo dõi Số lượt AI đã dùng / Quota| Quota | `❌ Chưa có API` | **Chưa có API** phía người dùng. Backend chưa có endpoint trả về số lượt AI đã dùng trong ngày. |
| **FEAT-23** | Nâng cấp Pro qua VietQR (SePay) | Payment | `✅ Hoàn thiện` | `POST /api/v1/payments/create-qr`, `GET /api/v1/payments/{payment_id}/status`. SePay Webhook tự động kích hoạt. |
| **FEAT-23B**| Cổng Thanh toán Thẻ (Visa/Stripe)| Payment | `❌ Chưa triển khai` | **Chưa triển khai**: Bị chặn bởi `DECISION-PO-02`. Chỉ có VietQR SePay. |
| **FEAT-24** | Quản lý Người học & Khóa tài khoản| Admin | `✅ Hoàn thiện` | `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}/status`. |
| **FEAT-25** | Giám sát Chi phí AI & Quota Admin| Admin | `✅ Hoàn thiện` | `GET /api/v1/admin/ai/analytics`, `GET /api/v1/admin/system/overview`. |

---

## 2. Đặc tả Chi tiết Từng Tính năng (Feature Specifications)

---

### PHÂN HỆ 1: XÁC THỰC & QUẢN LÝ TÀI KHOẢN (AUTHENTICATION & ACCOUNT)

#### FEAT-01: Đăng ký tài khoản người học (User Registration)
- **Module**: `auth`
- **Trạng thái thực tế**: `✅ Hoàn thiện` (Đã kiểm thử và chạy ổn định).
- **Mục tiêu**: Cho phép người học tạo tài khoản mới với email, mật khẩu và họ tên.
- **Cách thức hoạt động**:
  1. Người dùng nhập: Họ tên (`full_name`), Email (`email`), Mật khẩu (`password`), Xác nhận mật khẩu (`confirm_password`).
  2. Frontend kiểm tra validation tại client:
     - Mật khẩu tối thiểu 8 ký tự, có ít nhất 1 chữ hoa, 1 chữ thường, 1 số, 1 ký tự đặc biệt.
     - `password === confirm_password`.
  3. Gửi `POST /api/v1/auth/register`. Backend băm mật khẩu bằng thuật toán **Argon2id**, gán vai trò mặc định là `student`, gán gói cước ban đầu là `free`, cấp phát bản ghi hạn ngạch `user_quotas`.
  4. Backend trả về thông tin người dùng kèm cặp token JWT (`access_token` và `refresh_token`).
- **Đầu vào (Input)**:
  - `email`: string (hợp lệ định dạng RFC 5322).
  - `password`: string (tối thiểu 8 ký tự).
  - `full_name`: string (1–100 ký tự).
- **Đầu ra (Output)**:
  - HTTP 201 Created: `{ "success": true, "data": { "access_token": string, "refresh_token": string, "token_type": "bearer", "user": UserData } }`
- **Trạng thái giao diện**:
  - *Idle*: Form trống.
  - *Submitting*: Nút bấm hiển thị spinner, disable các input.
  - *Error*: Hiển thị thông báo lỗi (409 Conflict nếu email đã tồn tại; 422 nếu mật khẩu yếu).
  - *Success*: Lưu cặp access_token và refresh_token vào Storage, chuyển hướng ngay vào `/dashboard`.
- **Mâu thuẫn phát hiện**: Không có. Payload đăng ký đã đồng nhất giữa Swagger, FE và BE.

---

#### FEAT-02: Đăng nhập hệ thống (User Login)
- **Module**: `auth`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Xác thực người học hoặc quản trị viên để cấp quyền truy cập.
- **Cách thức hoạt động**:
  1. Người dùng nhập Email và Mật khẩu.
  2. Gửi `POST /api/v1/auth/login`. Payload bắt buộc dùng trường `email` (KHÔNG DÙNG `username`).
  3. Backend kiểm tra tài khoản:
     - Nếu tài khoản có trạng thái `suspended` / `is_active == false` $\rightarrow$ Trả về 403 Forbidden ("Tài khoản của bạn đã bị khóa").
     - Xác thực hash Argon2id. Nếu sai quá số lần quy định $\rightarrow$ Áp dụng rate limit (HTTP 429).
  4. Trả về `access_token` (thời hạn 15 phút) và `refresh_token` (thời hạn 7 ngày) trong response body.
- **Đầu vào (Input)**:
  - `email`: string (bắt buộc, ví dụ: `"user@example.com"`).
  - `password`: string (bắt buộc).
- **Đầu ra (Output)**:
  - HTTP 200 OK: `{ "success": true, "data": { "access_token": string, "refresh_token": string, "token_type": "bearer", "user": UserData } }`
- **Trạng thái giao diện**:
  - *Success*: Lưu cả 2 token vào Storage. Điều hướng người học về `/dashboard`; điều hướng Admin về `/admin/users`.
- **Mâu thuẫn kỹ thuật phát hiện**:
  > [!WARNING] MÂU THUẪN PAYLOAD ĐĂNG NHẬP
  > Trong Frontend cũ, một số mockup sử dụng `{ username: "...", password: "..." }`.  
  > **Thực tế Swagger & Backend Runtime bắt buộc dùng trường `email`**. Nếu FE gửi `username`, Backend sẽ trả về lỗi `HTTP 422 Unprocessable Entity`.

---

#### FEAT-02B: Làm mới & Thu hồi phiên đăng nhập (Token Refresh & Logout)
- **Module**: `auth`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Làm mới phiên (`POST /api/v1/auth/refresh`)**:
  - Khi `access_token` 15 phút hết hạn, FE gửi request body: `{ "refresh_token": "<token>" }`.
  - Backend trả về cặp token mới `{ "access_token", "refresh_token", "token_type", "user" }`. FE cập nhật lại Storage.
- **Đăng xuất (`POST /api/v1/auth/logout`)**:
  - FE gửi request body: `{ "refresh_token": "<token>" }` để Backend thu hồi refresh token trong cơ sở dữ liệu.
  - Client xóa sạch token ở Storage và chuyển hướng về `/login`.
- **Mâu thuẫn kỹ thuật phát hiện**:
  > [!WARNING] MÂU THUẪN REFRESH & LOGOUT BODY
  > FE cũ từng giả định không cần truyền refresh_token và gọi request rỗng.  
  > **Thực tế Swagger & Backend Runtime yêu cầu cả `/refresh` và `/logout` đều bắt buộc nhận body `{ refresh_token: string }`**. Nếu gọi POST body rỗng sẽ bị lỗi 422. Gửi token qua JSON payload.

---

#### FEAT-03: Đăng nhập bằng Google (Google OAuth2)
- **Module**: `auth`
- **Trạng thái thực tế**: `🟡 Đang triển khai` (Mã nguồn Backend đã hoàn tất, nhưng đang chạy ở chế độ dev/mock do chưa cấu hình Google Client ID chính thức ở production).
- **Mục tiêu**: Đăng nhập nhanh 1 chạm bằng tài khoản Google.
- **Cách thức hoạt động**:
  1. Người dùng bấm nút *"Tiếp tục với Google"*.
  2. Frontend gọi `GET /api/v1/auth/google/url` để lấy đường dẫn xác thực Google chứa `client_id`, `redirect_uri`, `scope=openid email profile`.
  3. Trình duyệt chuyển hướng sang Google Login.
  4. Sau khi người dùng đồng ý, Google redirect về `/auth/callback?code=...&state=...`.
  5. FE bắt `code` và gửi `POST /api/v1/auth/google/callback` kèm `{ "code": code }`.
  6. Backend trao đổi code lấy thông tin Google User Profile, tự động tạo tài khoản nếu chưa có hoặc liên kết tài khoản đã có, cấp phát JWT token.
- **Điểm chưa xác định / Cần lưu ý**:
  - Môi trường development local có thể kích hoạt mock callback. Production cần cấu hình biến môi trường `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET`.

---

#### FEAT-03B: Đăng nhập Facebook / Apple / GitHub
- **Module**: `auth`
- **Trạng thái thực tế**: `❌ Chưa triển khai` (Unimplemented).
- **Lý do**: Quyết định sản phẩm `DECISION-PO-01` tạm hoãn các kênh social login khác để tập trung bảo mật tài khoản học thuật.
- **Yêu cầu FE**: Tuyệt đối **không hiển thị nút đăng nhập Facebook / Apple** trên giao diện Auth để tránh gây hiểu nhầm cho người dùng.

---

#### FEAT-04: Khôi phục mật khẩu (Password Reset Flow)
- **Module**: `auth`
- **Trạng thái thực tế**: `🟡 Đang triển khai` (Logic Backend đã hoàn thành, dịch vụ gửi email SMTP hiện cấu hình mock trong môi trường kiểm thử).
- **Mục tiêu**: Cung cấp cơ chế tự phục hồi mật khẩu qua email xác thực an toàn.
- **Cách thức hoạt động**:
  - **Bước 1 (Yêu cầu)**: Người dùng nhập email tại `/forgot-password`, gửi `POST /api/v1/auth/password-reset/request`. Backend sinh token ngẫu nhiên, lưu vào bảng `password_resets` với thời hạn 15 phút, gửi email SMTP chứa liên kết chứa token. Luôn trả về 200 để chống tấn công rà quét tài khoản (User Enumeration).
  - **Bước 2 (Xác nhận)**: Người dùng mở link email, nhập mật khẩu mới, gửi `POST /api/v1/auth/password-reset/confirm`. Backend thu hồi token và cập nhật mật khẩu mới.

---

#### FEAT-05: Quản lý hồ sơ cá nhân & Phiên hiện tại (User Profile & Me)
- **Module**: `users`, `auth`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Lấy thông tin phiên làm việc hiện tại và cập nhật hồ sơ cá nhân.
- **Dữ liệu phiên người dùng (`GET /api/v1/auth/me`)**: Trả về `UserData` gồm:
  - `id`: string (UUID)
  - `email`: string
  - `full_name`: string
  - `role`: `'student'` | `'admin'`
  - `current_plan_code`: `'free'` | `'pro'`
  - `is_active`: boolean
  - `is_email_verified`: boolean
  - `avatar_url`: string | null
- **Mâu thuẫn kỹ thuật phát hiện**:
  > [!WARNING] MÂU THUẪN TÊN TRƯỜNG GÓI CƯỚC
  > FE cũ nhiều chỗ đọc `user.plan`.  
  > **Thực tế Swagger & Backend Runtime định nghĩa trường này là `current_plan_code`**. FE mới phải đọc `user.current_plan_code` để tránh bị `undefined`.

---

### PHÂN HỆ 2: QUẢN LÝ HỌC TẬP HỌC THUẬT (ACADEMIC WORKSPACE)

#### FEAT-06: Quản lý Không gian Môn học / Khóa học (Courses Management)
- **Module**: `courses`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Cho phép người học tạo và quản lý các môn học/khóa học đang theo học.
- **Thuộc tính môn học**:
  - `name`: Tên môn học (bắt buộc, ví dụ: *"Kinh tế lượng"*).
  - `course_code`: Mã môn học (tùy chọn, ví dụ: *"ECO301"*).
  - `instructor`: Giảng viên / Tác giả phụ trách.
  - `credits`: Số tín chỉ (1–10).
  - `semester`: Học kỳ (`HK1`, `HK2`, `Hè`).
  - `academic_year`: Niên khóa (ví dụ: `2025-2026`).
  - `status`: `active` (đang học) hoặc `archived` (đã lưu trữ).
- **Hành động & Ràng buộc API**:
  - Tạo mới (`POST /api/v1/courses`).
  - Danh sách phân trang (`GET /api/v1/courses`):
    - **Query parameters hợp lệ trong Swagger**: `status` ('active' hoặc 'archived'), `semester`, `academic_year`, `skip` (mặc định 0), `limit` (mặc định 50).
    - **Phân trang**: Dùng `skip` và `limit` (KHÔNG DÙNG `page`).
    - **Cấu trúc dữ liệu trả về**: Mảng danh sách các môn học nằm trực tiếp trong `data` hoặc `data.items`, kèm `meta: { total, skip, limit }`.
  - Xem chi tiết môn học (`GET /api/v1/courses/{course_id}`).
  - Chỉnh sửa thông tin (`PATCH /api/v1/courses/{course_id}`).
  - Lưu trữ / Mở lại (`POST /api/v1/courses/{course_id}/archive`).
  - Xóa môn học (`DELETE /api/v1/courses/{course_id}`) kèm modal xác nhận cảnh báo.

---

#### FEAT-06B: Tìm kiếm Môn học qua API
- **Module**: `courses`
- **Trạng thái thực tế**: `❌ Chưa triển khai` (Unimplemented on Backend).
- **Mâu thuẫn & Chưa triển khai**:
  > [!WARNING] TÍNH NĂNG TÌM KIẾM CHƯA CÓ TRÊN BACKEND
  > Swagger và Backend API `GET /api/v1/courses` **hoàn toàn KHÔNG CÓ tham số `search`**.  
  > Frontend cũ có ô tìm kiếm nhưng nếu gọi `?search=...` lên server thì server sẽ bỏ qua tham số này.  
  > **Giải pháp bắt buộc cho FE mới**: Thực hiện tìm kiếm và lọc tức thì tại Client-side (In-memory filtering) trên danh sách môn học đã tải về.

---

#### FEAT-07: Theo dõi Bài tập & Hạn nộp (Assignments Tracking)
- **Module**: `assignments`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Quản lý danh sách bài tập, deadline nộp bài, mức độ ưu tiên.
- **Thuộc tính**:
  - `title`: Tên bài tập.
  - `course_id`: Thuộc môn học nào (UUID).
  - `due_date`: Thời hạn nộp (ISO 8601 UTC).
  - `priority`: Mức độ ưu tiên (`low`, `medium`, `high`, `urgent`).
  - `status`: Trạng thái (`pending`, `in_progress`, `completed`).
- **Hành động**: Thêm mới, đánh dấu hoàn thành nhanh qua checkbox, lọc theo môn học, lọc bài tập sắp đến hạn (< 3 ngày).

---

#### FEAT-08: Quản lý Lịch thi (Exams Management)
- **Module**: `exams`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Theo dõi lịch thi giữa kỳ, cuối kỳ, địa điểm thi và đếm ngược ngày thi.
- **Thuộc tính**:
  - `title`: Tên bài thi (ví dụ: *"Thi kết thúc học phần"*).
  - `course_id`: Thuộc môn học nào.
  - `exam_date`: Thời gian thi (ngày + giờ bắt đầu).
  - `location`: Phòng thi / Tòa nhà.
  - `seat_number`: Số báo danh / Vị trí ngồi.
  - `target_score`: Mục tiêu điểm số (ví dụ: 8.5/10).
- **UI Highlight**: Widget đồng hồ đếm ngược (Countdown badge) hiển thị số ngày còn lại đến giờ thi.

---

#### FEAT-09: Thời khóa biểu định kỳ (Schedules & Sessions)
- **Module**: `schedules`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Lưu lịch học lặp lại hàng tuần (Thứ 2 đến Chủ nhật) để tổng hợp vào Lịch và thông báo.
- **Thuộc tính**: `course_id`, `day_of_week` (0=Thứ 2 .. 6=Chủ nhật), `start_time`, `end_time`, `room`, `session_type` (`lecture`, `lab`, `tutorial`).

---

#### FEAT-10: Lịch học tập hợp nhất (Unified Calendar)
- **Module**: `calendar`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Giao diện tập trung hiển thị toàn bộ hoạt động học tập trên 1 màn hình duy nhất.
- **Cách thức hoạt động**:
  - Gọi `GET /api/v1/calendar?start_date=...&end_date=...`. (Không có hậu tố `/events`).
  - Backend gộp 4 luồng dữ liệu theo thời gian thực:
    1. Tiết học trong tuần từ `schedules`.
    2. Hạn nộp bài tập từ `assignments`.
    3. Lịch thi từ `exams`.
    4. Nhiệm vụ ôn thi từ `study_plan_items`.
- **Chế độ xem**: Tháng (Month View), Tuần (Week View), Ngày (Day View). Phân biệt sự kiện bằng màu sắc nhãn (Color coding theo môn học hoặc loại sự kiện).

---

### PHÂN HỆ 3: QUẢN LÝ & BÓC TÁCH TÀI LIỆU (DOCUMENT INGESTION & STORAGE)

#### FEAT-11: Upload tài liệu học tập (Document Ingestion)
- **Module**: `documents`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Sinh viên tải lên giáo trình, slide bài giảng, đề cương để làm nguồn dữ liệu cho AI.
- **Quy trình hoạt động**:
  1. Hỗ trợ định dạng: `.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`. Giới hạn dung lượng tối đa: **25 MB/file**.
  2. Kéo thả file vào Upload Dropzone tại `/documents` hoặc trong chi tiết môn học.
  3. Gửi multipart form-data `POST /api/v1/documents/upload` kèm `course_id` (tùy chọn) và `title`.
  4. Backend upload file lên bucket riêng tư của **MinIO Object Storage**, lưu metadata vào PostgreSQL với trạng thái `pending`.
  5. Đẩy tác vụ bóc tách vào hàng đợi Celery:
     - Bóc tách nội dung văn bản (PyPDF2/pdfplumber, docx).
     - Chia nhỏ văn bản thành các chunks 800 ký tự (overlap 100 ký tự).
     - Gọi `Google Gemini Embedding` (theo cấu hình Backend Adapter) để sinh vector nhúng 768 chiều.
     - Lưu các chunks kèm vector vào bảng `document_chunks` (PostgreSQL với tiện ích mở rộng `pgvector`).
     - Cập nhật trạng thái tài liệu sang `embedded`.
- **Trạng thái tài liệu**: `pending` (đang tải lên), `processing` (đang trích xuất & nhúng vector), `embedded` (sẵn sàng sử dụng cho AI), `failed` (lỗi định dạng hoặc lỗi bóc tách).

---

#### FEAT-12B: Bóc tách OCR cho tài liệu dạng hình ảnh / PDF scan
- **Module**: `documents`
- **Trạng thái thực tế**: `🟡 Đang triển khai`.
- **Điểm chưa xác định & Fallback**:
  - Image Docker tối giản chưa cài binary Tesseract.
  - Backend cung cấp cờ `ENABLE_GEMINI_OCR=true` để tự động fallback sang sử dụng Gemini Multimodal Vision bóc tách ký tự khi gặp file ảnh.

---

#### FEAT-13: Quản lý & Presigned URL Tài liệu
- **Module**: `documents`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Cách thức hoạt động**:
  - Do MinIO bucket được cấu hình bảo mật riêng tư (Private bucket), khi người học bấm Tải về hoặc Xem trước, Frontend gọi `GET /api/v1/documents/{document_id}`.
  - Backend kiểm tra quyền sở hữu (`user_id == current_user.id`), sinh **Presigned Download URL** có chữ ký số (thời hạn 15 phút) để client mở trực tiếp.

---

### PHÂN HỆ 4: TRỢ LÝ GIA SƯ AI & RAG CHAT (AI TUTORING & RAG)

#### FEAT-14: Hội thoại gia sư AI (Conversational RAG)
- **Module**: `chat`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Người học trò chuyện học thuật, hỏi đáp giải thích khái niệm dựa trên chính tài liệu đã tải lên.
- **Quy trình xử lý RAG (Retrieval-Augmented Generation)**:
  1. Người học tạo hội thoại mới (`POST /api/v1/chat/conversations`) và gửi câu hỏi (`POST /api/v1/chat/conversations/{conversation_id}/messages`).
  2. Người dùng có thể chọn phạm vi ngữ cảnh:
     - Toàn bộ môn học (`course_id`).
     - Một tài liệu cụ thể (`document_id`).
     - Không giới hạn (tìm trên toàn bộ tài liệu của người học).
  3. **Truy xuất vector (Retrieval)**:
     - Backend nhúng câu hỏi người dùng thành vector 768 chiều.
     - Truy vấn `cosine_distance` trên bảng `document_chunks`, bắt buộc lọc theo `user_id == current_user.id` và phạm vi tài liệu đã chọn.
     - Lấy Top 5 đoạn văn bản có độ tương đồng cao nhất.
  4. **Tạo câu trả lời (Generation)**:
     - Ghép 5 đoạn văn bản vào Prompt cùng lịch sử hội thoại gần nhất (Multi-turn memory).
     - Gọi Google Gemini AI (thông qua Backend Adapter) sinh câu trả lời Markdown.
  5. **Kiểm tra kiểm chứng nguồn (Grounding Checker)**:
     - Trích xuất danh sách trích dẫn (`citations`): Mỗi trích dẫn gồm `document_id`, `document_title`, `chunk_id`, số trang và đoạn trích dẫn đối chiếu.
  6. Lưu tin nhắn và trích dẫn vào database, trả về cho Frontend schema `SendMessageResponse` chứa `data.message` và `data.is_ai_generated`.
- **Đầu ra**: Tin nhắn AI dạng Markdown (hỗ trợ công thức KaTeX toán học `$...$` và khối code syntax highlighting) kèm các chip trích dẫn nguồn có thể bấm vào để xem đoạn văn gốc.

---

#### FEAT-14B: Chat Streaming Token-by-token (SSE / WebSocket)
- **Module**: `chat`
- **Trạng thái thực tế**: `❌ Chưa triển khai` (Unimplemented).
- **Mâu thuẫn & Chưa triển khai**:
  > [!NOTE] CHAT HIỆN TẠI LÀ REST POST SYNCHRONOUS
  > Backend chưa mở endpoint Server-Sent Events (SSE) hoặc WebSocket cho chat streaming.  
  > **Yêu cầu FE mới**: Khi người dùng bấm Gửi, hiển thị bong bóng chat với hiệu ứng "AI đang phân tích tài liệu..." (Thinking state). Khi API trả về response, render trọn vẹn câu trả lời kèm citations.

---

### PHÂN HỆ 5: TÓM TẮT KIẾN THỨC & PHÂN RÃ CHƯƠNG MỤC

#### FEAT-15: Tóm tắt tài liệu AI & Tác vụ Nền (Document Summarization & JobDTO)
- **Module**: `summaries`, `jobs`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Rút gọn tài liệu dài thành bản tóm tắt súc tích, các điểm chính cần ghi nhớ và thuật ngữ quan trọng.
- **Cơ chế xử lý linh hoạt (Sync vs Async)**:
  - Nếu tài liệu ngắn (< 5,000 ký tự): Backend gọi Gemini xử lý đồng bộ và trả về kết quả ngay (HTTP 200).
  - Nếu tài liệu dài: Backend đẩy vào Celery Worker, trả về ngay HTTP 202 Accepted kèm `{ "job_id": "uuid", "status": "pending" }`.
  - Frontend bắt `job_id` và polling `GET /api/v1/jobs/{job_id}` mỗi 2 giây.
- **Mâu thuẫn kỹ thuật phát hiện**:
  > [!WARNING] MÂU THUẪN DTO TÁC VỤ NỀN (JOB DTO)
  > FE cũ từng giả định response trả về `{ job_id, result, error }`.  
  > **Thực tế Swagger & Backend Runtime định nghĩa `JobDTO` gồm**:
  > - `id`: UUID (Mã công việc).
  > - `status`: `'pending'` | `'processing'` | `'completed'` | `'failed'`.
  > - `progress_percent`: int (0 đến 100) — *Dùng để vẽ thanh tiến trình cực kỳ mượt mà*.
  > - `result_payload`: object | null (chứa kết quả khi xong).
  > - `error_code` & `error_message`: string | null.

---

#### FEAT-16: Phân rã Chương mục học tập (Course-Level Chapters)
- **Module**: `courses`, `chapters`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Bóc tách cấu trúc học phần từ tất cả tài liệu đã tải lên trong môn học.
- **API trong Swagger**: `GET /api/v1/courses/{course_id}/summary` (trả về HTTP 200 với `data=null` khi chưa có; `status="generating"` thì hiện "Đang chuẩn bị tóm tắt..." và polling 5s; `status="completed"` thì hiển thị), `POST /api/v1/courses/{course_id}/summary`.
- **Đầu ra**: Mảng các chương học (`chapter_index`, `title`, `description`) và các khái niệm cốt lõi (`key_concepts`).

---

### PHÂN HỆ 6: KHẢO THÍ & LUYỆN TẬP AI (ASSESSMENT & PRACTICE ENGINE)

#### FEAT-17: Tự động sinh ngân hàng câu hỏi AI (Question Bank Generation)
- **Module**: `question-banks`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Chuyển đổi tài liệu học tập thành bộ câu hỏi kiểm tra đánh giá kiến thức.
- **Hai hình thức sinh đề**:
  1. Sinh tùy chỉnh từ tài liệu (`POST /api/v1/question-banks/generate`): Chọn độ khó (`easy`, `medium`, `hard`), số câu (5–30), dạng câu hỏi (`multiple_choice`, `essay`).
  2. Sinh theo Ma trận môn học (`POST /api/v1/courses/{course_id}/question-banks/generate`): Presets Ôn tập chương (15 câu), Giữa kỳ (25 câu), Cuối kỳ (27 câu).

---

#### FEAT-18: Làm bài kiểm tra & Chấm điểm Tự luận AI (Practice & AI Grading)
- **Module**: `practice`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Người học làm bài thi thử có tính giờ, nhận kết quả và lời nhận xét chi tiết của AI cho từng câu trả lời.
- **API thực tế trong Swagger**:
  - Bắt đầu lượt thi: `POST /api/v1/practice/banks/{bank_id}/attempts`.
  - Nộp bài thi: `POST /api/v1/practice/attempts/{attempt_id}/submit`.
- **Trạng thái lượt thi (`PracticeAttempt.status`)**: `in_progress`, `graded`. Giữ hỗ trợ trạng thái chấm nền (`graded_at === null`) để dùng khi Backend đổi sang bất đồng bộ.
- **Chấm điểm**:
  - Trắc nghiệm: Chấm tự động tức thì.
  - Tự luận: Gemini đánh giá theo Rubric chuẩn, trả về Điểm (0-10), Nhận xét điểm mạnh, Điểm thiếu sót và Gợi ý cải thiện.

---

#### FEAT-18B: Xuất đề thi ra tệp PDF / Word
- **Module**: `practice`
- **Trạng thái thực tế**: `❌ Chưa triển khai` (Unimplemented).
- **Yêu cầu FE**: Không dựng nút Export PDF gọi API server. Thay vào đó, nếu cần in, hỗ trợ phím tắt in trực tiếp qua CSS Print Media (`@media print`).

---

### PHÂN HỆ 7: LẬP KẾ HOẠCH HỌC TẬP THÍCH ỨNG (AI STUDY PLANNING)

#### FEAT-19: Lập kế hoạch ôn tập AI (AI Study Plan Generation)
- **Module**: `study-plans`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Tự động phân bổ khối lượng kiến thức cần ôn luyện từ ngày hiện tại đến trước ngày thi.
- **API trong Swagger**: `POST /api/v1/study-plans/generate`, `GET /api/v1/study-plans`.

---

#### FEAT-20: Tương tác & Chấp thuận Kế hoạch (Plan Interactions)
- **Module**: `study-plans`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Hành động qua API Swagger**:
  - Chấp nhận: `POST /api/v1/study-plans/{plan_id}/items/{item_id}/accept`.
  - Bỏ qua: `POST /api/v1/study-plans/{plan_id}/items/{item_id}/dismiss`.
  - Hoàn thành: `POST /api/v1/study-plans/{plan_id}/items/{item_id}/complete`.
  - Thao tác hàng loạt: `POST /api/v1/study-plans/{plan_id}/items/bulk`.
  - Tác vụ được chấp nhận sẽ tự động hiển thị trên Lịch học `/calendar`.

---

### PHÂN HỆ 8: QUẢN LÝ GÓI CƯỚC & THANH TOÁN VIETQR

#### FEAT-21: Thống kê Tiến độ Học tập (Academic Progress Dashboard)
- **Module**: `progress`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **API trong Swagger**: `GET /api/v1/progress/dashboard`.
- **Dữ liệu trả về (`DashboardProgressResponseData`)**:
  - `total_courses`: Tổng số môn học.
  - `overall_progress_percent`: Tỷ lệ hoàn thành tổng thể (%).
  - `on_track_count`: Số môn học đúng tiến độ.
  - `at_risk_count`: Số môn học có nguy cơ trễ hạn.
  - `overdue_count`: Số môn học có nhiệm vụ quá hạn.
  - `upcoming_urgent_deadlines`: Số bài tập/thi khẩn cấp trong 7 ngày.
  - `courses`: Mảng chi tiết tiến độ từng môn học.

---

#### FEAT-22: Quản lý Gói cước Người học (User Subscription)
- **Module**: `subscriptions`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **API trong Swagger**: `GET /api/v1/subscriptions/current`.
- **Dữ liệu trả về (`SubscriptionData`)**:
  - `plan_code`: Mã gói (`free` / `pro`).
  - `plan_name`: Tên gói cước hiển thị.
  - `status`: Trạng thái (`active`).
  - `is_active`: boolean.
  - `days_remaining`: Số ngày còn lại của gói cước.

---

#### FEAT-22B: Theo dõi Hạn ngạch Số lượt AI Đã Dùng (Daily Quota Tracker)
- **Module**: `quotas`
- **Trạng thái thực tế**: `❌ Chưa có API`.
- **Mâu thuẫn & Chưa triển khai**:
  > [!WARNING] CHƯA CÓ API SỐ LƯỢT AI ĐÃ DÙNG CHO CLIENT
  > Swagger và Backend hiện **chỉ có API kiểm tra gói cước (`GET /api/v1/subscriptions/current`)** và API dành cho Admin (`/api/v1/admin/ai/quotas`).  
  > **Chưa có API cấp số lượt AI đã dùng trong ngày** (`used_today / daily_limit`) cho tài khoản người học.  
  > **Do đó, banner cảnh báo quota $\ge 80\%$ chưa có API để kích hoạt ở client**. Giao diện tạm thời chỉ hiển thị gói cước hiện tại (`Free` / `Pro`) và số ngày còn lại lấy từ `GET /subscriptions/current`.

---

#### FEAT-23: Nâng cấp gói Pro qua VietQR (SePay Integration)
- **Module**: `payments`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Mục tiêu**: Thanh toán tự động qua mã VietQR, kích hoạt gói Pro trong 3 giây.
- **API chuẩn trong Swagger**:
  - Tạo mã QR: `POST /api/v1/payments/create-qr` (trả về `PaymentQRData` gồm `payment_id`, `reference_code`, `amount_vnd`, `qr_url`, `account_number`, `bank_name`, `status`).
  - Polling trạng thái: `GET /api/v1/payments/{payment_id}/status` (dừng khi `status` thuộc `{completed, paid, failed, cancelled, expired}`; `completed` hoặc `paid` là thành công, rồi làm mới `GET /api/v1/subscriptions/current`).
  - Webhook SePay xử lý tự động idempotent: `POST /api/v1/payments/sepay/webhook`.

---

#### FEAT-23B: Cổng Thanh toán Thẻ Quốc tế (Stripe, Visa, Mastercard)
- **Module**: `payments`
- **Trạng thái thực tế**: `❌ Chưa triển khai` (Unimplemented).
- **Lý do**: Bị chặn bởi `DECISION-PO-02`. Chỉ hỗ trợ duy nhất VietQR SePay.
- **Yêu cầu FE**: Không hiển thị các tùy chọn thanh toán qua thẻ tín dụng quốc tế.

---

### PHÂN HỆ 9: QUẢN TRỊ HỆ THỐNG (ADMIN PORTAL)

#### FEAT-24: Quản lý Tài khoản & Phân quyền (Admin Users)
- **Module**: `admin-users`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **API trong Swagger**: `GET /api/v1/admin/users`, `PATCH /api/v1/admin/users/{user_id}/status`, `PATCH /api/v1/admin/users/{user_id}/plan`.
- **Hành động**: Khóa/Mở tài khoản (`is_active`), đổi vai trò, đổi gói Pro/Free.

---

#### FEAT-25: Giám sát Chi phí AI & Quota Toàn trường (Admin AI Analytics)
- **Module**: `admin-analytics`
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **API trong Swagger**: `GET /api/v1/admin/ai/analytics`, `GET /api/v1/admin/system/overview`.
- **Thông số**: Thống kê số lượng token, latency, chi phí ước tính, Top người dùng tiêu thụ.
