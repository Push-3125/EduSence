# 04. Business Rules — EduSense

> **Bộ quy tắc nghiệp vụ, ràng buộc hệ thống & cơ chế kiểm soát (System Invariants & Policies)**  
> *Quy chuẩn cốt lõi đảm bảo Frontend xây dựng mới tuân thủ 100% logic bảo mật và nghiệp vụ Backend.*

---

## 1. Xác thực & Vòng đời phiên làm việc (Authentication & Session Lifecycle)

### 1.1. Chính sách mật khẩu (Password Policy)
- Mật khẩu người dùng bắt buộc:
  - Độ dài tối thiểu: **8 ký tự**.
  - Phải chứa ít nhất: 1 chữ cái in hoa (`A-Z`), 1 chữ cái in thường (`a-z`), 1 chữ số (`0-9`), và 1 ký tự đặc biệt (`!@#$%^&*...`).
- Thuật toán băm mật khẩu tại Backend: **Argon2id** (chuẩn OWASP khuyến nghị, chống tấn công GPU/ASIC).
- Tuyệt đối không bao giờ trả về mật khẩu hoặc chuỗi băm mật khẩu trong bất kỳ phản hồi API nào.

### 1.2. Cơ chế Token kép (Dual Token Architecture & Explicit Body Flow)
- **Access Token (JWT)**:
  - Thời hạn sống ngắn: **15 phút**.
  - Chứa claims: `sub` (user_id), `role` (`student` hoặc `admin`), `current_plan_code` (`free` hoặc `pro`), `exp`.
  - Frontend lưu trữ trong bộ nhớ tạm (Pinia/Redux Store hoặc biến in-memory).
  - Phải được đính kèm vào Header của mọi request bảo vệ: `Authorization: Bearer <access_token>`.
- **Refresh Token**:
  - Thời hạn sống dài: **7 ngày**.
  - **Cơ chế truyền nhận qua JSON Body theo chuẩn Swagger**:
    - Khi đăng nhập (`/auth/login`), đăng ký (`/auth/register`), đổi mã Google (`/auth/google/callback`) hoặc làm mới (`/auth/refresh`), Backend trả về cả 2 token trong payload:
      ```json
      {
        "access_token": "eyJhbGciOi...",
        "refresh_token": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
        "token_type": "bearer",
        "user": { ... }
      }
      ```
    - Frontend PHẢI lưu trữ `refresh_token` an toàn tại Web Storage (LocalStorage) hoặc bộ nhớ ứng dụng phía client.
    - Khi gọi `POST /api/v1/auth/refresh`: BẮT BUỘC gửi JSON Body: `{ "refresh_token": "<token>" }`.
    - Khi gọi `POST /api/v1/auth/logout`: BẮT BUỘC gửi JSON Body: `{ "refresh_token": "<token>" }` để Backend thu hồi session.

### 1.3. Cơ chế tự động làm mới Token (Silent Refresh & Queue Interceptor)
- Khi Access Token hết hạn, API Backend sẽ phản hồi HTTP `401 Unauthorized` kèm mã lỗi `TOKEN_EXPIRED` (hoặc `HTTP_401`).
- **Quy tắc bắt buộc ở Frontend**:
  1. Trình chặn HTTP (Axios / Fetch Interceptor) phải bắt lỗi 401.
  2. Tạm dừng các request gửi tiếp theo vào một hàng đợi (Queue).
  3. Lấy `refresh_token` đang lưu tại client, gửi request `POST /api/v1/auth/refresh` với Body `{ "refresh_token": token }`.
  4. Nếu làm mới thành công: Nhận cặp token mới, cập nhật vào Store và thực thi lại các request bị tạm dừng trong hàng đợi.
  5. Nếu làm mới thất bại (Refresh Token hết hạn, sai hoặc bị thu hồi): Xóa toàn bộ token khỏi Storage/Store và chuyển hướng người dùng về trang `/login`.

---

### 1.4. Quy chuẩn Phân trang & Cấu trúc Phản hồi (Pagination & Envelope Invariant)
- **10 Endpoints tài nguyên danh sách** (`courses`, `assignments`, `exams`, `schedules`, `documents`, `conversations`, `question-banks`, `attempts`, `study-plans`, `notifications`):
  - Phân trang dùng query params: `skip` (mặc định 0) và `limit` (mặc định 50).
  - Cấu trúc trả về:
    ```json
    {
      "success": true,
      "data": {
        "items": [ ... ],
        "total": 120,
        "skip": 0,
        "limit": 50
      },
      "message": "..."
    }
    ```
  - **Quy tắc bất biến cho FE**: Mảng danh sách là `data.items`, không phải `data`! Tổng số bản ghi là `data.total`, không nằm trong `meta`.

### 1.5. Cơ chế Xử lý Lỗi Toàn cục (Runtime Error Envelope vs Swagger)
- Swagger Schema tự động sinh schema lỗi 422 mặc định là `HTTPValidationError`.
- Tuy nhiên tại Runtime thực tế, Backend qua `app/core/errors.py` luôn chuẩn hóa toàn bộ lỗi (400, 401, 403, 404, 422, 429, 500) thành:
  ```json
  {
    "success": false,
    "error": {
      "code": "VALIDATION_ERROR" | "HTTP_401" | "HTTP_404" | "QUOTA_EXCEEDED" | "INTERNAL_SERVER_ERROR",
      "message": "Mô tả nguyên nhân lỗi bằng tiếng Việt rõ ràng",
      "details": [ ... ]
    }
  }
  ```
- FE bắt buộc phải parse thông báo lỗi từ `error.response.data.error.message`.

---

## 2. Phân quyền & Cô lập dữ liệu người dùng (Authorization & Data Isolation)

### 2.1. Phân quyền theo vai trò (Role-Based Access Control - RBAC)
Hệ thống có 2 vai trò duy nhất:
1. `student` (Sinh viên): Người dùng thông thường, có quyền quản lý toàn bộ học tập của chính mình.
2. `admin` (Quản trị viên): Có toàn quyền của sinh viên, đồng thời được phép truy cập phân hệ quản trị `/api/v1/admin/*`.

| Tuyến đường (Route / API) | Sinh viên (`student`) | Quản trị viên (`admin`) |
|---|:---:|:---:|
| `/dashboard`, `/courses`, `/documents`, `/chat`... | Cho phép | Cho phép |
| `/settings/quota`, `/settings/profile`... | Cho phép | Cho phép |
| `/admin/users`, `/admin/stats` | **Bị chặn (403 Forbidden)** | Cho phép |
| `GET /api/v1/admin/*` | **Bị chặn (403 Forbidden)** | Cho phép |

### 2.2. Quy tắc cô lập quyền sở hữu tài nguyên (Strict Ownership Isolation)
- **Bất biến kiến trúc**: Một sinh viên **chỉ được phép xem, sửa hoặc xóa tài nguyên do chính mình tạo ra**.
- Tuyệt đối không bao giờ tin cậy `user_id` do client gửi lên. Mọi truy vấn trong Database đều lấy `user_id` từ Token đã xác thực:
  $$\text{WHERE } \text{user\_id} = \text{current\_user.id}$$
- Nếu sinh viên cố tình truy cập vào ID tài liệu, bài tập, đề thi của sinh viên khác: Backend phản hồi **404 Not Found** (hoặc 403) để tránh để lộ sự tồn tại của dữ liệu.
- **Ràng buộc truy xuất Vector (pgvector)**: Mọi câu lệnh truy vấn tìm kiếm vector trong bảng `document_chunks` bắt buộc phải kèm điều kiện lọc:
  $$\text{WHERE } \text{user\_id} = \text{current\_user.id} \text{ AND } \text{document\_id} = \dots$$
  Nghiêm cấm tuyệt đối việc thực thi tìm kiếm vector không có phạm vi người dùng (Unscoped Vector Query).

---

## 3. Hệ thống Hạn ngạch AI & Kiểm soát lượt dùng (Quota & Rate Limiting)

### 3.1. Bảng hạn mức sử dụng hàng ngày (Daily Quota Policy)

| Loại tài nguyên AI | Gói Miễn phí (`free`) | Gói Nâng cao (`pro`) |
|---|:---:|:---:|
| **Tin nhắn Chat gia sư AI** | 20 tin nhắn / ngày | 200 tin nhắn / ngày |
| **Lượt tóm tắt tài liệu AI** | 5 lượt / ngày | 50 lượt / ngày |
| **Lượt sinh ngân hàng câu hỏi AI** | 3 bộ đề / ngày | 30 bộ đề / ngày |
| **Lượt lập kế hoạch học tập AI** | 2 kế hoạch / ngày | 20 kế hoạch / ngày |
| **Dung lượng tải lên tối đa/file** | 25 MB | 50 MB |
| **Thời điểm reset hạn ngạch** | **00:00 UTC** mỗi ngày | **00:00 UTC** mỗi ngày |

### 3.2. Cơ chế Giữ chỗ & Cam kết hạn ngạch (Reserve & Commit Pattern)
Để chống cạn kiệt tài nguyên do gửi đồng thời (Race Condition) và bảo vệ chi phí API Gemini:
1. Trước khi gọi AI: Backend kiểm tra bộ đếm nguyên tử trong Redis (`INCRBY`).
2. Nếu số lượng còn lại đủ $\rightarrow$ Cho phép thực thi cuộc gọi AI.
3. Nếu Redis gặp sự cố $\rightarrow$ Áp dụng chính sách **Fail-Closed** (tạm dừng gọi AI để tránh phát sinh chi phí ngoài tầm kiểm soát).
4. Nếu người dùng chạm ngưỡng:
   - **Đạt $\ge 80\%$ hạn ngạch**: Frontend hiển thị Banner màu vàng cảnh báo sắp hết lượt và nút *"Nâng cấp Pro"*.
   - **Đạt $100\%$ hạn ngạch**: Chặn cuộc gọi tiếp theo, Backend trả về HTTP `429 Too Many Requests` kèm mã `QUOTA_EXCEEDED`. Frontend tự động kích hoạt Modal nâng cấp gói.

---

## 4. Quy tắc Gói cước & Thanh toán VietQR (Subscription & VietQR Rules)

### 4.1. Bảng giá & Chu kỳ
- Giá gói Pro: **50.000 VNĐ / tháng** (1 tháng = 30 ngày tính từ thời điểm kích hoạt).
- Hình thức thanh toán: Chuyển khoản ngân hàng tức thì qua **VietQR** (hỗ trợ tất cả ngân hàng Việt Nam và ví điện tử qua Napas 247).

### 4.2. Quy tắc sinh mã đơn hàng & Mã chuyển khoản
- Mỗi lượt yêu cầu thanh toán sinh ra một bản ghi trong `payment_orders` với mã chuyển khoản duy nhất:
  $$\text{transfer\_code} = \text{"EDUPRO\_"} + \text{6 chữ số ngẫu nhiên (ví dụ: EDUPRO\_829104)}$$
- Thời gian hiệu lực của đơn hàng: **Chính xác 15 phút** (`expires_at = created_at + 15 minutes`).
- Nếu quá 15 phút chưa thanh toán: Đơn hàng chuyển sang trạng thái `expired`, mã VietQR bị vô hiệu hóa.

### 4.3. Quy tắc xử lý Webhook SePay & Chống trùng lặp (Idempotency)
- Khi ngân hàng ghi nhận tiền vào tài khoản, cổng SePay bắn Webhook `POST /api/v1/payments/sepay/webhook`.
- Backend thực hiện kiểm tra an toàn 4 lớp:
  1. **Xác thực chữ ký**: Khớp API Key / Secret Token cấu hình giữa SePay và Backend.
  2. **Giới hạn kích thước gói tin**: Middleware chặn các payload vượt quá **64 KB** để chống tấn công tràn bộ nhớ.
  3. **Khớp mã đơn hàng & số tiền**: Nội dung chuyển khoản phải chứa đúng `transfer_code` và số tiền thực chuyển $\ge 50.000$ VNĐ.
  4. **Chống xử lý trùng lặp (Idempotent Ledger)**:
     - Trước khi cộng ngày sử dụng, kiểm tra `transaction_id` trong bảng `webhook_event_ledger`.
     - Nếu giao dịch này đã được ghi nhận trước đó $\rightarrow$ Trả về ngay HTTP 200 OK mà không cộng dồn lần hai.
- **Cộng dồn thời hạn sử dụng**:
  - Nếu sinh viên đang dùng gói Free hoặc gói Pro đã hết hạn:
    $$\text{subscription\_expires\_at} = \text{now()} + 30\text{ ngày}$$
  - Nếu sinh viên đang có gói Pro còn hạn (ví dụ còn 10 ngày):
    $$\text{subscription\_expires\_at} = \text{subscription\_expires\_at cũ} + 30\text{ ngày}$$
  - Trạng thái gói `plan` trong bảng `users` được cập nhật thành `pro`.

### 4.4. Quy tắc Polling trạng thái thanh toán VietQR
- Client thực hiện polling `GET /api/v1/payments/{payment_id}/status` mỗi 3 giây.
- **Điều kiện dừng polling**: Khi `status` thuộc tập `{completed, paid, failed, cancelled, expired}`.
- **Xác định thành công**: Nếu `status` là `completed` hoặc `paid`, giao dịch được coi là thành công $\rightarrow$ đóng Modal thanh toán và làm mới thông tin gói cước qua `GET /api/v1/subscriptions/current` và `GET /api/v1/subscriptions/history`.

---

## 5. Quy tắc Tác vụ chạy ngầm & Tính bất biến (Async Celery & Idempotency)

### 5.1. Quy tắc trạng thái tài liệu (`DocumentData.status`)
- Tập giá trị hợp lệ: `pending`, `processing`, `embedded`, `failed`.
- "Sẵn sàng" cho AI: Trạng thái `embedded` (tài liệu đã được bóc tách và tạo vector nhúng đầy đủ).
- "Đang xử lý": Trạng thái `pending` (đang tải lên/chờ) hoặc `processing` (đang bóc tách/nhúng).
- Frontend lọc tài liệu chọn cho Chat và Sinh đề chỉ nhận tài liệu có `status === 'embedded'`, hiển thị thanh tiến trình khi `pending` hoặc `processing`, và vô hiệu hóa nút hành động khi chưa có tài liệu sẵn sàng.

### 5.2. Quy tắc Tóm tắt môn học (`GET /api/v1/courses/{id}/summary`)
- Khi môn học chưa có bản tóm tắt, API trả về HTTP 200 với `data: null`.
- Khi `status === 'generating'`: Frontend hiển thị "Đang chuẩn bị tóm tắt..." và kích hoạt polling mỗi 5 giây.
- Khi `status === 'completed'`: Hiển thị nội dung tóm tắt hoàn chỉnh (tổng quan, chương mục, khái niệm cốt lõi).

### 5.3. Quy tắc Lượt làm bài thi (`PracticeAttempt.status`)
- Tập giá trị hợp lệ: `in_progress`, `graded`.
- Frontend luôn duy trì hỗ trợ trạng thái chấm nền (`graded_at === null`) để sẵn sàng khi Backend chuyển sang xử lý bất đồng bộ.

### 5.4. Cơ chế Polling chuẩn & Tác vụ ngầm

1. **Phân loại tác vụ**:
   - Tác vụ nhẹ (< 3 giây, ví dụ: lưu môn học, sửa bài tập): Chạy trực tiếp trong Request-Response.
   - Tác vụ nặng (Bóc tách tài liệu, tóm tắt giáo trình dài, sinh 30 câu hỏi): **Bắt buộc** chạy trong hàng đợi Celery Worker.
2. **Cơ chế Polling chuẩn**:
   - API trả về ngay HTTP `202 Accepted` kèm cấu trúc:
     ```json
     {
       "success": true,
       "data": {
         "job_id": "7b8f9a2e-...",
         "status": "pending",
         "message": "Tác vụ đang được xử lý ngầm"
       }
     }
     ```
   - Frontend thực hiện Polling vào `GET /api/v1/jobs/{job_id}` với tần suất **2 giây/lần**.
   - Trạng thái hợp lệ của Job: `pending` $\rightarrow$ `processing` $\rightarrow$ `completed` / `failed`.
   - Khi `completed`: Thuộc tính `result` chứa dữ liệu đích (summary_id, bank_id...).
   - Khi `failed`: Thuộc tính `error` chứa thông báo lỗi rõ ràng để hiển thị cho người dùng.

---

## 6. Bảo vệ an toàn dữ liệu & Chống Prompt Injection

1. **Nguyên tắc dữ liệu không tin cậy (Untrusted Data Principle)**:
   - Toàn bộ văn bản trích xuất từ tài liệu người dùng tải lên và câu hỏi người dùng nhập vào hệ thống đều được xem là **Dữ liệu thô (Untrusted User Data)**, không bao giờ được coi là chỉ thị thực thi (System Instruction).
   - Nội dung tài liệu luôn được bọc trong các thẻ XML phân định rõ ràng khi ghép vào Prompt của Google Gemini (ví dụ: `<context>...</context>`).
2. **Bảo mật nhật ký (No Plain Logging)**:
   - Nghiêm cấm ghi log toàn bộ nội dung tài liệu, mật khẩu hoặc câu hỏi riêng tư của sinh viên ra màn hình console ở môi trường sản xuất.
3. **Giới hạn kích thước tải lên**:
   - Tối đa 25MB đối với file tài liệu học tập.
   - Định dạng chấp nhận: PDF, DOCX, TXT, PNG, JPG, JPEG. Chặn hoàn toàn các file thực thi (`.exe`, `.sh`, `.bat`, `.js`).
