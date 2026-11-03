# BACKEND ISSUES — Các Vấn đề & Giới hạn Phía Backend Đã Ghi Nhận

Tài liệu này tổng hợp các lỗi, giới hạn hoặc điểm lệch hành vi của Backend (`backend/`) được phát hiện và xác minh bằng mã nguồn trong quá trình tái cấu trúc Frontend. Theo ràng buộc tuyệt đối (**Backend 100% Read-Only**), không có bất kỳ file Python nào bị chỉnh sửa; mọi biện pháp giảm thiểu hợp lệ đã được thực hiện ở phía Frontend.

---

## 1. Các lỗi nghiệm trọng chặn luồng tính năng (Critical Blockers)

### BE-01 — `ingest_document_task` không bao giờ được gọi sau khi tải tài liệu lên (`BLOCKED` cho luồng RAG thật)
- **Bằng chứng Backend:**
  - `backend/app/services/document_service.py` (`upload_document`): Lưu tệp lên MinIO và tạo bản ghi `Document` với `status="pending"`, nhưng **không** gọi `ingest_document_task.delay(...)`.
  - `backend/app/worker/tasks/document_tasks.py:37` (`ingest_document_task`): Hàm Celery task đã được định nghĩa nhưng không có caller nào trong toàn bộ `backend/app/`.
- **Hệ quả:** Mọi tài liệu tải lên từ giao diện đều giữ trạng thái `pending` vô thời hạn (`status` không bao giờ chuyển sang `embedded`), dẫn đến:
  - Không thể chọn tài liệu để tạo tóm tắt (`SummariesView.vue`).
  - Không thể chọn tài liệu để tạo câu hỏi bằng AI (`QuestionsView.vue`).
  - Không có ngữ cảnh tài liệu đã nhúng trong Trợ lý AI (`ChatView.vue`).
- **Workaround phía Frontend (`DocumentsView.vue`):**
  - Tự động phát hiện khi người dùng có tài liệu ở trạng thái `pending` quá 30 giây và hiển thị cảnh báo rõ ràng (`chip-warning` / banner trạng thái) giải thích rằng hàng đợi xử lý tài liệu (`ingest_document_task`) trên máy chủ chưa kích hoạt, giúp người dùng không phải chờ đợi vô ích.

---

## 2. Các vấn đề cấu hình, xác thực & worker

### BE-02 — Thiếu `GEMINI_API_KEY` khiến AI trả về dữ liệu giả lập (Mock)
- **Bằng chứng Backend:** `backend/app/providers/gemini_provider.py` trả về chuỗi `[Mock Gemini Chat] Response to: ...` hoặc `mock_rationale` khi biến môi trường `GEMINI_API_KEY` trống.
- **Workaround phía Frontend:** Hiển thị nguyên vẹn nội dung từ API nhưng đảm bảo tăng `timeoutMs` lên `AI_TIMEOUT_MS = 60_000` khi gọi Gemini thật để tránh ngắt kết nối sớm.

### BE-03 — `GOOGLE_REDIRECT_URI` mặc định trỏ vào endpoint POST của Backend
- **Bằng chứng Backend:** `backend/app/core/config.py:72` đặt mặc định `GOOGLE_REDIRECT_URI = "http://localhost:8000/api/v1/auth/google/callback"`, trong khi `backend/app/routers/auth.py:78` chỉ khai báo `@router.post("/google/callback")`. Khi Google chuyển hướng trình duyệt bằng `GET`, backend trả về `405 Method Not Allowed` trừ khi cấu hình `.env` đặt `GOOGLE_REDIRECT_URI=http://localhost:5173/auth/google/callback`.
- **Workaround phía Frontend (`LoginView.vue` & `GoogleCallbackView.vue`):** Xử lý đầy đủ `state` CSRF và hiển thị thông báo tiếng Việt rõ ràng khi máy chủ chưa cấu hình Google OAuth.

### BE-04 — Xác định vai trò (`role`) lấy phần tử đầu tiên `roles[0]`
- **Bằng chứng Backend:** `backend/app/services/auth_service.py` lấy `roles[0]` khi tạo thông tin người dùng; nếu tài khoản có cả `student` và `admin`, thứ tự bản ghi có thể khiến admin bị trả về role `student`, hoặc khác hoa/thường (`Admin` vs `admin`).
- **Workaround phía Frontend (`src/stores/auth.ts`):** Chuẩn hóa kiểm tra quyền `isAdmin` không phân biệt hoa thường (`user.value?.role?.toLowerCase() === 'admin'`).

### BE-05 — Lỗi `RuntimeError: Event loop is closed` trong Celery Beat
- **Bằng chứng Backend:** Task định kỳ `scan_and_downgrade_expired_subscriptions` trong worker gặp lỗi event loop ở lần chạy đầu tiên trước khi tự retry. Không ảnh hưởng trực tiếp tới request HTTP của Frontend.

---

## 3. Các vấn đề Bảo mật & Hợp đồng Dữ liệu (Security & Contract Gaps)

### BE-06 — Lộ `correct_answer` trong payload khi sinh viên đang làm bài luyện tập
- **Bằng chứng Backend:** `GET /api/v1/question-banks/{bank_id}` trả về danh sách `QuestionDTO` bao gồm cả trường `correct_answer` và `explanation` trước khi sinh viên nộp bài (`POST /api/v1/practice-sessions/{session_id}/submit`).
- **Workaround phía Frontend (`PracticeView.vue`):** Tuyệt đối không render `correct_answer` hay `explanation` trong lúc làm bài; chỉ hiển thị kết quả từ `PracticeSessionResultDTO` sau khi nộp bài thành công.

### BE-07 — `POST /api/v1/auth/password-reset/request` trả `reset_token` trong response khi `DEBUG=true`
- **Bằng chứng Backend:** `backend/app/routers/auth.py:86-93` trả kèm mã khôi phục trong JSON khi bật chế độ debug.
- **Workaround phía Frontend (`ForgotPasswordView.vue`, `SecurityView.vue`):** Không bao giờ tự động điền hoặc hiển thị `reset_token` từ response; luôn yêu cầu người dùng nhập mã từ hộp thư email.

### BE-08 — Nhiều thông báo lỗi nghiệp vụ từ Backend trả về bằng tiếng Anh
- **Bằng chứng Backend:** Các exception trong `backend/app/services/*.py` trả về `error.message` tiếng Anh (`Invalid credentials`, `Quota exceeded`, `File too large`, v.v.).
- **Workaround phía Frontend (`src/utils/format.ts`):** Bổ sung từ điển ánh xạ `ENGLISH_ERROR_MAP` và hàm `extractFieldErrors(error)` để dịch thông báo lỗi phổ biến và lỗi trường dữ liệu (`422 VALIDATION_ERROR`) sang tiếng Việt thân thiện, đồng thời ẩn hoàn toàn chi tiết lỗi nội bộ khi `status >= 500`.

### BE-09 — Thiếu các API cho một số tính năng trong thiết kế Figma
- **Chi tiết:**
  - Chưa có API trả số lượt AI đã dùng trong ngày của sinh viên (`used_today / daily_limit`).
  - Chưa có API đổi mật khẩu bằng mật khẩu hiện tại (`current_password` → `new_password`).
  - Chưa có API quản lý danh sách thiết bị đăng nhập, xác thực 2 bước (2FA), nhật ký bảo mật cá nhân, tự xóa tài khoản, và cấu hình bật/tắt từng kênh thông báo.
  - `ChatMessageDTO` chưa trả danh sách đoạn trích (`citations` + số trang).
- **Workaround phía Frontend (`QuotaView.vue`, `SecurityView.vue`, `NotificationSettingsView.vue`, `ChatView.vue`):**
  - Không bịa số liệu giả (đã xóa biểu đồ 7 ngày gây hiểu nhầm trong `QuotaView.vue`).
  - Gom các tính năng chưa có API trong `SecurityView.vue` và `NotificationSettingsView.vue` vào khối thu gọn `<UnavailableFeaturesCollapsible>` ở cuối trang (Progressive Disclosure).
