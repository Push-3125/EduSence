# 08. API Integration Mapping — EduSense (Chuẩn hóa 100% theo Swagger)

> **Bảng Đối chiếu Tích hợp Toàn bộ 117 Endpoints Swagger với Frontend (Complete API Matrix)**  
> *Đặc tả chi tiết giao thức, tham số truy vấn, payload request/response theo đúng Schema Swagger thực tế.*

---

## 1. Chuẩn Giao thức & Cấu trúc Phản hồi (Envelope & Pagination Standards)

Mọi yêu cầu gửi tới Backend đều tuân thủ các quy tắc sau:
- **Base URL**: `http://localhost:8000` (Localhost) hoặc biến môi trường `VITE_API_BASE_URL`.
- **Header Xác thực**: `Authorization: Bearer <access_token>` (đối với các API có biểu tượng 🔒).

### 1.1. Cấu trúc Phản hồi Thành công (Success Response Envelopes)
Hệ thống phân biệt rõ 2 loại phản hồi thành công:

#### A. Đối tượng đơn lẻ (Single Object / Action):
```json
{
  "success": true,
  "data": { ... },
  "message": "Thực hiện thành công"
}
```

#### B. Danh sách Phân trang Người học (Paginated List — Áp dụng cho 10 endpoints tài nguyên):
- **Tham số phân trang bắt buộc (Query Parameters)**: `skip: integer = 0` và `limit: integer = 50` (hoặc 20).
- **Cấu trúc dữ liệu trả về**:
```json
{
  "success": true,
  "data": {
    "items": [ ... ],
    "total": 120,
    "skip": 0,
    "limit": 50
  },
  "message": "Retrieved successfully."
}
```
> [!IMPORTANT]
> **Lưu ý sống còn cho Lập trình viên Frontend (FE Rule)**:
> 1. Mảng danh sách dữ liệu **nằm tại `response.data.data.items`**, KHÔNG PHẢI `response.data.data` (vì `data` là một đối tượng chứa `items`).
> 2. Các trường phân trang `total`, `skip`, `limit` **nằm trực tiếp bên trong `response.data.data`**, KHÔNG PHẢI trong `meta`.
> 3. Để tính tổng số trang: $\text{totalPages} = \lceil \text{total} / \text{limit} \rceil$. Số trang hiện tại: $\text{currentPage} = \lfloor \text{skip} / \text{limit} \rfloor + 1$.

#### C. Danh sách Phân trang Quản trị (Admin Pagination — `/api/v1/admin/users`, `/api/v1/admin/ai/logs`):
- Tham số truy vấn: `page: integer = 1` và `limit: integer = 20`.
- Cấu trúc trả về: `{ "success": true, "data": { "users": [...], "total": 100, "page": 1, "limit": 20 } }`.

---

### 1.2. Cấu trúc Phản hồi Lỗi: Swagger Schema vs Runtime Backend

> [!NOTE]
> **Giải thích sai lệch giữa Swagger Schema và Runtime Backend**:
> - **Trên Swagger UI / Schema**: FastAPI tự động sinh định dạng lỗi mặc định cho mã 422 là `HTTPValidationError` (`{"detail": [{"loc": [...], "msg": "...", "type": "..."}]}`).
> - **TRÊN RUNTIME THỰC TẾ CỦA BACKEND**: Nhờ middleware `register_exception_handlers` trong `app/core/errors.py`, **100% lỗi HTTP (400, 401, 403, 404, 422, 429, 500)** đều được bắt và chuẩn hóa đồng nhất:
> ```json
> {
>   "success": false,
>   "error": {
>     "code": "VALIDATION_ERROR" | "HTTP_401" | "HTTP_404" | "QUOTA_EXCEEDED" | "INTERNAL_SERVER_ERROR",
>     "message": "Mô tả nguyên nhân lỗi bằng tiếng Việt rõ ràng",
>     "details": [ ... ]
>   }
> }
> ```
> **Quy tắc cho FE Interceptor**: Khi bắt lỗi `catch(err)`, hãy đọc thông báo lỗi từ `err.response?.data?.error?.message` và mã lỗi tại `err.response?.data?.error?.code`.

---

## 2. Ma trận Đối chiếu 117 Endpoints (Theo 24 Nhóm Module)

---

### Module 1: `auth` — Xác thực & Phân quyền (10 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/auth/register` | 🌐 Public | `{ "email": "...", "password": "...", "full_name": "..." }` | `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": UserData }` | `RegisterView`: Đăng ký tài khoản mới. |
| `POST` | `/api/v1/auth/login` | 🌐 Public | `LoginRequest`: `{ "email": "...", "password": "..." }` *(BẮT BUỘC dùng field `email`, KHÔNG DÙNG `username`)* | `TokenResponseData`: `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": UserData }` | `LoginView`: Nhận cả access & refresh token. |
| `POST` | `/api/v1/auth/refresh` | 🌐 Public | `RefreshRequest`: `{ "refresh_token": "..." }` *(BẮT BUỘC gửi `refresh_token` trong Body)* | `TokenResponseData`: `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": UserData }` | Axios Interceptor: Gọi khi gặp lỗi 401 để đổi token mới. |
| `POST` | `/api/v1/auth/logout` | 🌐 Public | `LogoutRequest`: `{ "refresh_token": "..." }` *(BẮT BUỘC gửi `refresh_token` trong Body để thu hồi)* | `{ "message": "Logged out successfully" }` | Header Avatar Menu: Đăng xuất người dùng. |
| `GET` | `/api/v1/auth/me` | 🔒 Bearer | None | `UserData`: `{ "id": "uuid", "email": "...", "full_name": "...", "role": "student"\|"admin", "current_plan_code": "free"\|"pro", "is_active": true, "is_email_verified": true, "created_at": "...", "avatar_url": null }` | `AppLayout`: Khôi phục phiên làm việc. *(Lưu ý: field tên là `current_plan_code`, KHÔNG PHẢI `plan`)*. |
| `GET` | `/api/v1/auth/google/url` | 🌐 Public | None | `{ "authorization_url": "https://accounts.google.com/..." }` | `LoginView`: Bấm nút *"Tiếp tục với Google"*. |
| `GET` | `/api/v1/auth/google/callback` | 🌐 Public | Query: `?code=...&state=...` | Redirect trình duyệt | Google chuyển hướng callback. |
| `POST` | `/api/v1/auth/google/callback` | 🌐 Public | `{ "code": "...", "state": "..." }` | `TokenResponseData`: `{ "access_token": "...", "refresh_token": "...", "token_type": "bearer", "user": UserData }` | `GoogleCallbackView`: Đổi mã lấy phiên JWT. |
| `POST` | `/api/v1/auth/password-reset/request`| 🌐 Public | `{ "email": "..." }` | `{ "message": "Password reset instructions sent." }` | `ForgotPasswordView`: Yêu cầu gửi link qua email. |
| `POST` | `/api/v1/auth/password-reset/confirm`| 🌐 Public | `{ "token": "...", "new_password": "..." }` | `{ "message": "Password reset successfully." }` | `ForgotPasswordView`: Đặt mật khẩu mới. |

---

### Module 2: `users` — Hồ sơ người dùng (3 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/users/profile/me` | 🔒 Bearer | None | `UserProfileResponse`: `{ "id", "email", "full_name", "role", "university", "faculty", "student_id", "academic_year", "avatar_url" }` | `ProfileView`: Xem hồ sơ cá nhân. |
| `PUT` | `/api/v1/users/profile/me` | 🔒 Bearer | `UpdateProfileSchema`: Toàn bộ các trường | `UserProfileResponse` | `ProfileView`: Cập nhật toàn bộ thông tin. |
| `PATCH` | `/api/v1/users/profile/me` | 🔒 Bearer | `PatchProfileSchema`: `{ "university"?, "faculty"?, "student_id"?, ... }` | `UserProfileResponse` | `ProfileView`: Sửa từng trường học vấn. |

---

### Module 3: `courses` — Quản lý Khóa học / Môn học (9 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/courses` | 🔒 Bearer | `CourseCreateSchema`: `{ "name", "course_code"?, "credits"?, "semester"?, "academic_year"?, "instructor"?, "color_code"? }` | `CourseResponse`: `{ "id", "name", "course_code", ... }` | `CoursesView`: Modal thêm môn học. |
| `GET` | `/api/v1/courses` | 🔒 Bearer | Query: `status` ('active'\|'archived'), `semester`, `academic_year`, `skip` (mặc định 0), `limit` (mặc định 50). *(KHÔNG CÓ param `search` trong Swagger; FE lọc tên môn ở Client trên mảng items)* | `CourseListResponse`: `{ "items": CourseData[], "total": 12, "skip": 0, "limit": 50 }` | `CoursesView`: Đọc danh sách từ `data.items`. |
| `GET` | `/api/v1/courses/{id}` | 🔒 Bearer | Path: `id` (UUID) | `CourseResponse`: `{ "id", "name", "course_code", "instructor", "credits", "semester", "academic_year", "status", ... }` | `CourseDetailView`: Nạp thông tin môn học. |
| `PUT` | `/api/v1/courses/{id}` | 🔒 Bearer | `CourseUpdateSchema` | `CourseResponse` | `CoursesView`: Cập nhật toàn bộ môn học. |
| `PATCH` | `/api/v1/courses/{id}` | 🔒 Bearer | `CoursePatchSchema` | `CourseResponse` | `CourseDetailView`: Chỉnh sửa nhanh tên môn. |
| `DELETE` | `/api/v1/courses/{id}` | 🔒 Bearer | Path: `id` (UUID) | `{ "message": "Course deleted successfully." }` | `CoursesView`: Xóa môn học. |
| `POST` | `/api/v1/courses/{id}/archive` | 🔒 Bearer | Path: `id` (UUID) | `CourseResponse` (`status: "archived"`) | `CoursesView`: Lưu trữ môn học. |
| `GET` | `/api/v1/courses/{id}/summary` | 🔒 Bearer | Path: `id` (UUID) | HTTP 200: `CourseSummaryResponse` (`data=null` khi chưa có; `status="generating"` khi đang sinh tóm tắt; `status="completed"` khi xong kèm `{ "overview": "...", "chapters": [...], "key_concepts": [...] }`) | `CourseDetailView`: Lấy tóm tắt môn học. Khi `null` là chưa có, `generating` hiện "Đang chuẩn bị tóm tắt..." và polling 5s, `completed` hiển thị. |
| `POST` | `/api/v1/courses/{id}/summary` | 🔒 Bearer | Path: `id` (UUID) | `{ "overview": "...", "chapters": [...] }` | `CourseDetailView`: Bấm "Tạo bản tóm tắt AI". |

---

### Module 4: `assignments` — Quản lý Bài tập (6 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/assignments` | 🔒 Bearer | `{ "course_id", "title", "due_date", "priority"?, "description"? }` | `AssignmentResponse` | `AssignmentsView`: Tạo bài tập mới. |
| `GET` | `/api/v1/assignments` | 🔒 Bearer | Query: `course_id`?, `status`?, `priority`?, `skip`=0, `limit`=50 | `{ "items": AssignmentData[], "total": int, "skip": int, "limit": int }` | `AssignmentsView`: Mảng bài tập ở `data.items`. |
| `GET` | `/api/v1/assignments/{id}` | 🔒 Bearer | Path: `id` | `AssignmentResponse` | `AssignmentsView`: Chi tiết bài tập. |
| `PUT` | `/api/v1/assignments/{id}` | 🔒 Bearer | Full update schema | `AssignmentResponse` | `AssignmentsView`: Sửa bài tập. |
| `PATCH` | `/api/v1/assignments/{id}` | 🔒 Bearer | `{ "status": "completed" }` | `AssignmentResponse` | `AssignmentsView`: Checkbox hoàn thành. |
| `DELETE` | `/api/v1/assignments/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Deleted successfully." }` | `AssignmentsView`: Xóa bài tập. |

---

### Module 5: `exams` — Lịch thi & Chứng chỉ (6 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/exams` | 🔒 Bearer | `{ "course_id", "title", "exam_date", "duration_minutes"?, "location"?, "target_score"? }` | `ExamResponse` | `ExamsView`: Tạo lịch thi mới. |
| `GET` | `/api/v1/exams` | 🔒 Bearer | Query: `course_id`?, `skip`=0, `limit`=50 | `{ "items": ExamData[], "total": int, "skip": int, "limit": int }` | `ExamsView`: Mảng kỳ thi ở `data.items`. |
| `GET` | `/api/v1/exams/{id}` | 🔒 Bearer | Path: `id` | `ExamResponse` | `ExamsView`: Chi tiết kỳ thi. |
| `PUT` | `/api/v1/exams/{id}` | 🔒 Bearer | Full update schema | `ExamResponse` | `ExamsView`: Sửa phòng thi, ngày thi. |
| `PATCH` | `/api/v1/exams/{id}` | 🔒 Bearer | Partial update | `ExamResponse` | `ExamsView`: Cập nhật mục tiêu điểm. |
| `DELETE` | `/api/v1/exams/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Deleted successfully." }` | `ExamsView`: Xóa kỳ thi. |

---

### Module 6: `schedules` — Thời khóa biểu (6 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/schedules` | 🔒 Bearer | `{ "course_id", "sessions": [{ "day_of_week", "start_time", "end_time", "room"? }] }` | `ScheduleResponse` | `CalendarView`: Tạo thời khóa biểu môn. |
| `GET` | `/api/v1/schedules` | 🔒 Bearer | Query: `course_id`?, `skip`=0, `limit`=50 | `ScheduleResponse[]` | `CalendarView`: Danh sách thời khóa biểu. |
| `GET` | `/api/v1/schedules/sessions` | 🔒 Bearer | Query: `day_of_week`? (0-6) | `SessionResponse[]` | `DashboardView`: Tiết học hôm nay. |
| `PATCH`| `/api/v1/schedules/sessions/{id}` | 🔒 Bearer | `{ "status": "cancelled" }` | `SessionResponse` | `CalendarView`: Báo nghỉ tiết học. |
| `GET` | `/api/v1/schedules/{id}` | 🔒 Bearer | Path: `id` | `ScheduleResponse` | `CalendarView`: Chi tiết tiết học. |
| `DELETE`| `/api/v1/schedules/{id}`| 🔒 Bearer | Path: `id` | `{ "message": "Deleted successfully." }` | `CalendarView`: Xóa thời khóa biểu. |

---

### Module 7: `calendar` — Lịch học tập tích hợp (1 Endpoint)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/calendar` | 🔒 Bearer | Query: `start_date` (YYYY-MM-DD), `end_date` (YYYY-MM-DD) | `CalendarEventResponse[]` (Gộp lịch học, bài tập, kỳ thi, ôn tập) | `CalendarView`, `DashboardView`: Lưới lịch. |

---

### Module 8: `documents` — Quản lý & Bóc tách Tài liệu (7 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/documents/upload` | 🔒 Bearer | Multipart Form: `file` (PDF/Word/Ảnh $\le 25\text{MB}$), `title`?, `course_id`? | `DocumentData`: `{ "id", "title", "file_name", "file_size_bytes", "status": "pending", ... }` | `DocumentsView`, `CourseDetailView`: Upload. Status: `pending`, `processing`, `embedded`, `failed`. |
| `GET` | `/api/v1/documents` | 🔒 Bearer | Query: `course_id`?, `tag_id`?, `status`?, `skip`=0, `limit`=50 | `DocumentListResponse`: `{ "items": DocumentData[], "total": int, "skip": int, "limit": int }` | `DocumentsView`: Danh sách file ở `data.items`. "Sẵn sàng" = `embedded`; đang xử lý = `pending` hoặc `processing`. |
| `GET` | `/api/v1/documents/{id}` | 🔒 Bearer | Path: `id` | `DocumentData` kèm trường `download_url` (Presigned URL MinIO có hạn 15 phút) | Bấm Xem trước hoặc Tải file về máy. |
| `DELETE`| `/api/v1/documents/{id}`| 🔒 Bearer | Path: `id` | `{ "message": "Document deleted successfully." }` | `DocumentsView`: Xóa tài liệu. |
| `POST` | `/api/v1/documents/{id}/tags` | 🔒 Bearer | `{ "tag_id": "uuid" }` | `DocumentData` | `DocumentsView`: Gán nhãn cho tài liệu. |
| `GET` | `/api/v1/documents/{id}/tags` | 🔒 Bearer | Path: `id` | `TagResponse[]` | `DocumentsView`: Xem các nhãn gắn với file. |
| `DELETE`| `/api/v1/documents/{id}/tags/{tag_id}`| 🔒 Bearer | Path: `id`, `tag_id` | `{ "message": "Tag removed from document." }` | `DocumentsView`: Gỡ nhãn. |

---

### Module 9: `tags` — Nhãn tài liệu (3 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/tags` | 🔒 Bearer | None | `TagResponse[]`: `[{ "id", "name", "color_code" }]` | `DocumentsView`: Danh mục nhãn phân loại. |
| `POST` | `/api/v1/tags` | 🔒 Bearer | `{ "name": "...", "color_code": "#7C3AED" }` | `TagResponse` | `DocumentsView`: Tạo nhãn mới. |
| `DELETE`| `/api/v1/tags/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Tag deleted successfully." }` | `DocumentsView`: Xóa nhãn. |

---

### Module 10: `chat` — Gia sư AI RAG (6 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/chat/conversations` | 🔒 Bearer | `{ "title"?, "course_id"?, "document_id"? }` | `ConversationData` | `ChatView`: Tạo cuộc trò chuyện mới. |
| `GET` | `/api/v1/chat/conversations` | 🔒 Bearer | Query: `course_id`?, `document_id`?, `skip`=0, `limit`=50 | `{ "items": ConversationData[], "total": int, "skip": int, "limit": int }` | `ChatView`: Lịch sử chat ở `data.items`. |
| `GET` | `/api/v1/chat/conversations/{id}` | 🔒 Bearer | Path: `id` | `{ "id", "title", "messages": [ChatMessageData] }` | `ChatView`: Xem tin nhắn trong hội thoại. |
| `PATCH`| `/api/v1/chat/conversations/{id}`| 🔒 Bearer | `{ "title": "Tiêu đề mới" }` | `ConversationData` | `ChatView`: Đổi tên cuộc trò chuyện. |
| `DELETE`| `/api/v1/chat/conversations/{id}`| 🔒 Bearer | Path: `id` | `{ "message": "Conversation deleted successfully." }` | `ChatView`: Xóa cuộc trò chuyện. |
| `POST` | `/api/v1/chat/conversations/{conversation_id}/messages` | 🔒 Bearer | `{ "content": "Câu hỏi học thuật", "scope_course_id"?, "scope_doc_id"? }` | `ChatResponseData`: `{ "is_ai_generated": true, "disclaimer": "...", "message": { "id": "uuid", "conversation_id": "uuid", "role": "assistant", "content": "...", "model_name": "...", "prompt_tokens": int, "completion_tokens": int, "latency_ms": int, "created_at": "..." } }` | `ChatView`: Gửi câu hỏi, nhận lời giải KaTeX. |

---

### Module 11: `summaries` — Tóm tắt Tài liệu AI (4 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/documents/{id}/summaries` | 🔒 Bearer | Path: `id` | `SummaryResponse` HOẶC Job 202: `{ "job_id": "uuid", "status": "pending" }` | `SummariesView`: Tạo tóm tắt (ngắn trả ngay, dài trả `job_id`). |
| `GET` | `/api/v1/documents/{id}/summaries` | 🔒 Bearer | Path: `id` | `SummaryResponse[]` | `SummariesView`: Danh sách các bản tóm tắt của file. |
| `GET` | `/api/v1/summaries/{id}` | 🔒 Bearer | Path: `id` | `SummaryResponse`: `{ "id", "overview", "key_points": [...], "glossary": [...] }` | `SummariesView`: Đọc chi tiết bản tóm tắt. |
| `DELETE`| `/api/v1/summaries/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Summary deleted successfully." }` | `SummariesView`: Xóa bản tóm tắt. |

---

### Module 12: `question-banks` — Ngân hàng Đề thi AI (8 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/question-banks/generate` | 🔒 Bearer | `{ "document_id", "topic"?, "num_questions": 15, "difficulty": "medium", "question_types": ["multiple_choice", "essay"] }` | `QuestionBankDetailResponse` | `QuestionsView`: Modal sinh đề tùy chỉnh. |
| `POST` | `/api/v1/courses/{id}/question-banks/generate` | 🔒 Bearer | Path: `id`, Body: `{ "preset_type": "chapter_review"\|"midterm"\|"final", "chapter_index"?, "chapter_title"? }` | `QuestionBankDetailResponse` | `CourseDetailView`: Sinh đề theo ma trận chuẩn. |
| `POST` | `/api/v1/question-banks` | 🔒 Bearer | `{ "name", "course_id"? }` | `QuestionBankResponse` | `QuestionsView`: Tạo bộ đề rỗng thủ công. |
| `GET` | `/api/v1/question-banks` | 🔒 Bearer | Query: `course_id`?, `skip`=0, `limit`=50 | `{ "items": QuestionBankData[], "total": int, "skip": int, "limit": int }` | `QuestionsView`: Danh sách bộ đề ở `data.items`. |
| `GET` | `/api/v1/question-banks/{id}` | 🔒 Bearer | Path: `id` | `QuestionBankDetailResponse`: `{ "id", "name", "questions": [QuestionData] }` | `QuestionsView`: Xem các câu hỏi trong bộ đề. |
| `DELETE`| `/api/v1/question-banks/{id}`| 🔒 Bearer | Path: `id` | `{ "message": "Bank deleted successfully." }` | `QuestionsView`: Xóa bộ đề. |
| `POST` | `/api/v1/question-banks/{id}/questions` | 🔒 Bearer | `{ "question_type", "content", "options"?, "correct_answer"?, "explanation"? }` | `QuestionData` | `QuestionsView`: Thêm câu hỏi thủ công. |
| `DELETE`| `/api/v1/question-banks/{id}/questions/{q_id}`| 🔒 Bearer | Path: `id`, `q_id` | `{ "message": "Question deleted successfully." }` | `QuestionsView`: Xóa một câu hỏi. |

---

### Module 13: `practice` — Luyện tập & Chấm thi Tự luận (5 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/practice/banks/{id}/attempts` | 🔒 Bearer | Path: `id` (bank_id) | `{ "attempt_id": "uuid", "bank_name": "...", "duration_minutes": 20, "questions": [...] }` *(Ẩn đáp án đúng)* | `QuestionsView`: Bắt đầu làm bài thi. |
| `GET` | `/api/v1/practice/attempts` | 🔒 Bearer | Query: `bank_id`?, `skip`=0, `limit`=50 | `{ "items": PracticeAttemptData[], "total": int, "skip": int, "limit": int }` | `QuestionsView`: Lịch sử thi ở `data.items`. `PracticeAttempt.status` gồm `in_progress`, `graded` (hỗ trợ `graded_at: null` khi chấm ngầm). |
| `GET` | `/api/v1/practice/attempts/{id}` | 🔒 Bearer | Path: `id` | `PracticeAttemptDetailResponse`: `{ "id", "score", "status", "questions": [...], "answers": [...] }` | `PracticeView`: Nạp câu hỏi hoặc xem lại kết quả. Status: `in_progress` \| `graded`. |
| `POST` | `/api/v1/practice/attempts/{id}/submit` | 🔒 Bearer | `{ "answers": [{ "question_id": "uuid", "selected_option": "A", "essay_answer": "..." }] }` | `{ "score": 8.5, "max_score": 10.0, "time_spent_seconds": 1150, "graded_answers": [{ "question_id", "is_correct", "score_awarded", "ai_feedback": { "strengths", "weaknesses", "improvement_suggestions" } }] }` | `PracticeView`: Nộp bài & nhận đánh giá AI. |
| `GET` | `/api/v1/practice/banks/{id}/statistics` | 🔒 Bearer | Path: `id` | `{ "total_attempts": 5, "average_score": 7.8, "highest_score": 9.5 }` | `QuestionsView`: Thống kê điểm của bộ đề. |

---

### Module 14: `study-plans` — Lập Kế hoạch Ôn tập AI (10 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/study-plans/generate` | 🔒 Bearer | `{ "course_id"?, "exam_id"?, "target_days"?: 14 }` | `StudyPlanResponse` | `PlansView`: Sinh kế hoạch học tập AI. |
| `POST` | `/api/v1/study-plans` | 🔒 Bearer | `{ "title", "course_id"? }` | `StudyPlanResponse` | `PlansView`: Tạo kế hoạch thủ công. |
| `GET` | `/api/v1/study-plans` | 🔒 Bearer | Query: `course_id`?, `skip`=0, `limit`=50 | `{ "items": StudyPlanData[], "total": int, "skip": int, "limit": int }` | `PlansView`: Mảng kế hoạch ở `data.items`. |
| `GET` | `/api/v1/study-plans/{id}` | 🔒 Bearer | Path: `id` | `StudyPlanDetailResponse`: `{ "id", "title", "items": [PlanItemData] }` | `PlansView`: Xem các nhiệm vụ học tập. |
| `DELETE`| `/api/v1/study-plans/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Study plan deleted successfully." }` | `PlansView`: Xóa kế hoạch. |
| `PATCH`| `/api/v1/study-plans/{id}/items/{item_id}` | 🔒 Bearer | `{ "scheduled_date"?, "duration_minutes"? }` | `PlanItemData` | `PlansView`: Điều chỉnh ngày của nhiệm vụ. |
| `POST` | `/api/v1/study-plans/{id}/items/{item_id}/accept` | 🔒 Bearer | Path: `id`, `item_id` | `PlanItemData` (`status: "accepted"`) | `PlansView`: Chấp nhận đưa vào lịch học. |
| `POST` | `/api/v1/study-plans/{id}/items/{item_id}/dismiss` | 🔒 Bearer | Path: `id`, `item_id` | `PlanItemData` (`status: "dismissed"`) | `PlansView`: Bỏ qua nhiệm vụ. |
| `POST` | `/api/v1/study-plans/{id}/items/{item_id}/complete`| 🔒 Bearer | Path: `id`, `item_id` | `PlanItemData` (`status: "completed"`) | `PlansView`: Đánh dấu đã học xong. |
| `POST` | `/api/v1/study-plans/{id}/items/bulk` | 🔒 Bearer | `{ "action": "accept"\|"dismiss", "item_ids": ["uuid", ...] }` | `{ "updated_count": 8 }` | `PlansView`: Bấm "Chấp nhận tất cả lộ trình". |

---

### Module 15: `progress` — Báo cáo Tiến độ (4 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/progress/dashboard` | 🔒 Bearer | None | `DashboardProgressResponseData`: `{ "total_courses": int, "overall_progress_percent": float, "on_track_count": int, "at_risk_count": int, "overdue_count": int, "courses": [CourseProgressResponseData], "upcoming_urgent_deadlines": int }` | `DashboardView`: Nạp dữ liệu tiến độ tổng hợp. |
| `GET` | `/api/v1/progress/courses` | 🔒 Bearer | None | `CourseProgressResponse[]`: `[{ "course_id", "course_name", "progress_percent" }]` | `CoursesView`: Thanh tiến độ từng môn. |
| `GET` | `/api/v1/progress/courses/{course_id}` | 🔒 Bearer | Path: `course_id` | `CourseProgressResponse` | `CourseDetailView`: Tiến độ môn hiện tại. |
| `POST` | `/api/v1/progress/recalculate` | 🔒 Bearer | None | `{ "message": "Progress recalculated successfully." }` | Nút làm mới dữ liệu thống kê. |

---

### Module 16: `jobs` — Quản lý Tác vụ Nền Celery (1 Endpoint)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/jobs/{job_id}` | 🔒 Bearer | Path: `job_id` (UUID) | `JobDTO`: `{ "id": "uuid", "job_type": "...", "status": "pending"\|"processing"\|"completed"\|"failed", "progress_percent": 65, "result_payload": { ... }\|null, "error_code": null, "error_message": null, "queued_at": "...", "completed_at": null }` | Polling tác vụ AI nền. *(Lưu ý: ID nằm tại field `id`, KHÔNG PHẢI `job_id`; có field `progress_percent` (0-100) để bind trực tiếp vào ProgressBar)*. |

---

### Module 17: `notifications` — Thông báo & Cảnh báo (5 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/notifications` | 🔒 Bearer | Query: `is_read`? (bool), `skip`=0, `limit`=50 | `{ "items": NotificationData[], "total": int, "skip": int, "limit": int }` | `NotificationsView`: Danh sách ở `data.items`. |
| `GET` | `/api/v1/notifications/unread-count` | 🔒 Bearer | None | `{ "unread_count": 3 }` | `AppLayout`: Chấm đỏ trên icon chuông. |
| `POST` | `/api/v1/notifications/mark-all-read` | 🔒 Bearer | None | `{ "message": "All notifications marked as read." }` | `NotificationsView`: Nút "Đánh dấu tất cả đã đọc". |
| `PATCH`| `/api/v1/notifications/{id}/read` | 🔒 Bearer | Path: `id` | `NotificationData` (`is_read: true`) | Bấm vào một thông báo để đọc. |
| `DELETE`| `/api/v1/notifications/{id}` | 🔒 Bearer | Path: `id` | `{ "message": "Notification deleted successfully." }` | Xóa thông báo khỏi danh sách. |

---

### Module 18: `payments` — Thanh toán VietQR & Webhook SePay (3 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `POST` | `/api/v1/payments/create-qr` | 🔒 Bearer | `{ "plan": "pro" }` | `PaymentQRData`: `{ "payment_id": "uuid", "reference_code": "EDUPRO_89210", "amount_vnd": 50000, "qr_url": "https://img.vietqr.io/...", "account_number": "...", "bank_name": "...", "status": "pending" }` | `QuotaView`: Mở `PaymentQrModal.vue`. |
| `GET` | `/api/v1/payments/{payment_id}/status` | 🔒 Bearer | Path: `payment_id` | `{ "payment_id": "uuid", "status": "pending"\|"completed"\|"paid"\|"failed"\|"cancelled"\|"expired", "amount": 50000 }` | `PaymentQrModal`: Polling mỗi 3 giây, dừng khi `status` thuộc `{completed, paid, failed, cancelled, expired}`; `completed` hoặc `paid` là thành công, rồi làm mới `GET /subscriptions/current`. |
| `POST` | `/api/v1/payments/sepay/webhook` | 🌐 Public (SePay Gateway) | SePay Webhook Payload (giới hạn 64KB) | `{ "success": true, "message": "Webhook processed." }` | SePay tự động gọi khi tài khoản nhận tiền. |

---

### Module 19: `subscriptions` — Quản lý Gói cước (3 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/subscriptions/current` | 🔒 Bearer | None | `SubscriptionData`: `{ "id": "uuid"\|null, "plan_code": "free"\|"pro", "plan_name": "Gói Miễn Phí", "status": "active", "starts_at": "..."\|null, "ends_at": "..."\|null, "is_active": true, "days_remaining": 0 }` *(Lưu ý: Backend chưa có API cấp số lượt AI đã dùng; banner quota >= 80% chưa có API)*. | `QuotaView`: Nạp trạng thái gói cước. |
| `GET` | `/api/v1/subscriptions/history` | 🔒 Bearer | None | `SubscriptionHistoryData[]` | `QuotaView`: Bảng lịch sử các lần thanh toán. |
| `POST` | `/api/v1/subscriptions/cancel` | 🔒 Bearer | None | `{ "message": "Subscription cancelled successfully." }` | `QuotaView`: Hủy gia hạn gói Pro. |

---

### Module 20: `admin-users` — Quản trị Tài khoản Người học (4 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Ghi chú |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/admin/users` | 🔒 Admin | Query: `search`?, `status`?, `plan`?, `page`=1, `limit`=20 | `{ "users": AdminUserData[], "total": int, "page": int, "limit": int }` | `AdminUsersView`: Danh sách người dùng toàn trường. |
| `GET` | `/api/v1/admin/users/{id}` | 🔒 Admin | Path: `id` | `AdminUserDetailData`: `{ "id", "email", "full_name", "role", "plan", "storage_used_bytes", ... }` | `AdminUsersView`: Xem chi tiết hoạt động user. |
| `PATCH`| `/api/v1/admin/users/{id}/status`| 🔒 Admin | `{ "status": "active" \| "suspended" }` | `AdminUserData` | `AdminUsersView`: Khóa hoặc mở khóa tài khoản. |
| `PATCH`| `/api/v1/admin/users/{id}/plan` | 🔒 Admin | `{ "plan": "pro", "days": 30 }` | `AdminUserData` | `AdminUsersView`: Can thiệp nâng cấp gói thủ công. |

---

### Module 21: `admin-quotas` — Quản trị Chính sách Hạn ngạch (2 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/admin/quotas` | 🔒 Admin | None | `QuotaPolicyData[]`: `[{ "plan_code": "free", "daily_limit": 20, ... }]` | `AdminStatsView`: Xem chính sách hạn ngạch. |
| `PATCH`| `/api/v1/admin/quotas/{plan_code}`| 🔒 Admin | `{ "daily_limit": 200, "warning_threshold": 80 }` | `QuotaPolicyData` | `AdminStatsView`: Điều chỉnh hạn ngạch gói. |

---

### Module 22: `admin-ai-quotas` — Báo cáo Tiêu thụ AI (5 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/admin/ai/quotas` | 🔒 Admin | None | `QuotaPolicyData[]` | `AdminStatsView`: Bảng hạn ngạch AI. |
| `PATCH`| `/api/v1/admin/ai/quotas/{plan}`| 🔒 Admin | `{ "daily_limit": int, ... }` | `QuotaPolicyData` | `AdminStatsView`: Cập nhật hạn ngạch. |
| `GET` | `/api/v1/admin/ai/analytics` | 🔒 Admin | Query: `days`=30 | `{ "daily_usage": [{ "date", "tokens_used", "requests_count" }], "total_tokens": int }` | `AdminStatsView`: Biểu đồ sử dụng Gemini. |
| `GET` | `/api/v1/admin/ai/top-users` | 🔒 Admin | Query: `limit`=10 | `[{ "user_id", "email", "full_name", "total_tokens" }]` | `AdminStatsView`: Top người dùng tiêu thụ token. |
| `GET` | `/api/v1/admin/ai/logs` | 🔒 Admin | Query: `page`=1, `limit`=50 | `{ "logs": [AiLogData], "total": int, "page": int }` | `AdminStatsView`: Nhật ký telemetry gọi Gemini. |

---

### Module 23: `admin-system` — Giám sát Cơ sở Hạ tầng (4 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/api/v1/admin/system/overview` | 🔒 Admin | None | `{ "database": { "status": "ok" }, "redis": { "status": "ok" }, "minio": { "status": "ok" } }` | `AdminStatsView`: Tổng quan hạ tầng. |
| `GET` | `/api/v1/admin/system/storage` | 🔒 Admin | None | `{ "minio_bytes": 1073741824, "total_files": 45, "pgvector_rows": 1280 }` | `AdminStatsView`: Dung lượng MinIO & số vector. |
| `GET` | `/api/v1/admin/system/storage/top-users`| 🔒 Admin| Query: `limit`=10 | `[{ "user_id", "email", "total_bytes", "file_count" }]` | `AdminStatsView`: Top lưu trữ nhiều tài liệu. |
| `GET` | `/api/v1/admin/system/jobs` | 🔒 Admin | None | `{ "active_jobs": 0, "queued_jobs": 0, "failed_jobs": 0 }` | `AdminStatsView`: Hàng đợi Celery Worker. |

---

### Module 24: `health` — Kiểm tra Sức khỏe Hệ thống (2 Endpoints)

| Method | Đường dẫn API | Xác thực | Payload Request / Query | Payload Data Response | Màn hình Frontend & Thao tác |
|---|---|:---:|---|---|---|
| `GET` | `/health` | 🌐 Public | None | `{ "status": "ok", "app": "EduSense API" }` | Liveness Probe kiểm tra server đang sống. |
| `GET` | `/health/ready` | 🌐 Public | None | `{ "status": "ready", "checks": { "database": {"status": "ok"}, "redis": {"status": "ok"}, "minio": {"status": "ok"} } }` | Readiness Probe kiểm tra DB, Redis, MinIO sẵn sàng. |
