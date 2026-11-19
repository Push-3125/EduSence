# 06. Data Structure & Relationships — EduSense

> **Cấu trúc Dữ liệu, Sơ đồ Quan hệ Thực thể & Yêu cầu Dữ liệu cho từng Màn hình (Data Dictionary & ERD)**  
> *Mô hình hóa chi tiết 22+ bảng cơ sở dữ liệu và bản đồ dữ liệu hiển thị (Data Mapping) cho Frontend.*

---

## 1. Sơ đồ Quan hệ Thực thể Toàn diện (Entity-Relationship Diagram)

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "has"
    users ||--o{ courses : "creates"
    users ||--o{ documents : "uploads"
    users ||--o{ conversations : "participates"
    users ||--o{ study_plans : "owns"
    users ||--o{ assignments : "tracks"
    users ||--o{ exams : "schedules"
    users ||--o{ schedules : "manages"
    users ||--o{ practice_attempts : "attempts"
    users ||--o{ notifications : "receives"
    users ||--o{ payment_orders : "orders"
    users ||--|| user_quotas : "allocated"

    courses ||--o{ documents : "contains"
    courses ||--o{ assignments : "has"
    courses ||--o{ exams : "has"
    courses ||--o{ schedules : "has"
    courses ||--o| course_summaries : "summarized_by"
    courses ||--o{ question_banks : "generates"

    documents ||--o{ document_chunks : "chunked_into"
    documents ||--o{ document_tags : "tagged_with"
    documents ||--o{ summaries : "summarized_into"
    documents ||--o{ question_banks : "generates"
    tags ||--o{ document_tags : "categorizes"

    conversations ||--o{ chat_messages : "contains"
    chat_messages ||--o{ citations : "references"

    question_banks ||--o{ questions : "contains"
    question_banks ||--o{ practice_attempts : "tested_by"
    practice_attempts ||--o{ practice_answers : "records"
    questions ||--o{ practice_answers : "answered"

    study_plans ||--o{ study_plan_items : "contains"
    schedules ||--o{ schedule_sessions : "repeats"
```

---

## 2. Từ điển Dữ liệu Chi tiết các Thực thể Cốt lõi (Data Dictionary)

---

### Nhóm 1: Người dùng, Phiên làm việc & Hạn ngạch (Auth & Quotas)

#### 1. `users`
Bảng lưu trữ thông tin tài khoản sinh viên và quản trị viên.
- `id` (UUID, PK): Mã định danh duy nhất (mặc định `gen_random_uuid()`).
- `email` (VARCHAR(255), UNIQUE, NOT NULL): Email sinh viên.
- `password_hash` (VARCHAR(255), NULLABLE): Hash mật khẩu Argon2id (null nếu dùng Google OAuth2).
- `full_name` (VARCHAR(150), NOT NULL): Họ và tên sinh viên.
- `avatar_url` (TEXT, NULLABLE): Đường dẫn ảnh đại diện.
- `role` (VARCHAR(50), DEFAULT `'student'`): Vai trò (`student` hoặc `admin`).
- `plan` (VARCHAR(50), DEFAULT `'free'`): Gói cước (`free` hoặc `pro`). *(Lưu ý: Trong API Response DTO `UserData`, trường này được serialize thành `current_plan_code`)*.
- `status` (VARCHAR(50), DEFAULT `'active'`): Trạng thái (`active` hoặc `suspended`). Trong `UserData` có cờ `is_active: bool`.
- `university` (VARCHAR(150), NULLABLE): Tên trường / Tổ chức.
- `faculty` (VARCHAR(150), NULLABLE): Khoa / Ngành đào tạo.
- `student_id` (VARCHAR(50), NULLABLE): Mã số sinh viên.
- `academic_year` (VARCHAR(50), NULLABLE): Niên khóa (ví dụ: `2022-2026`).
- `subscription_expires_at` (TIMESTAMPTZ, NULLABLE): Thời điểm hết hạn gói Pro.
- `created_at` / `updated_at` (TIMESTAMPTZ, NOT NULL).

#### 2. `user_quotas`
Bảng theo dõi số lượng tài nguyên AI đã dùng trong ngày của người dùng.
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, UNIQUE, NOT NULL)
- `chat_messages_today` (INT, DEFAULT 0): Số tin nhắn đã gửi hôm nay.
- `summaries_today` (INT, DEFAULT 0): Số lần tóm tắt đã dùng hôm nay.
- `questions_today` (INT, DEFAULT 0): Số lượt sinh câu hỏi hôm nay.
- `study_plans_today` (INT, DEFAULT 0): Số lượt lập kế hoạch học tập hôm nay.
- `reset_at` (TIMESTAMPTZ, NOT NULL): Thời điểm reset hạn ngạch tiếp theo (00:00 UTC).

#### 3. `refresh_tokens`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `token_hash` (VARCHAR(255), UNIQUE, NOT NULL)
- `expires_at` (TIMESTAMPTZ, NOT NULL)
- `revoked_at` (TIMESTAMPTZ, NULLABLE)

---

### Nhóm 2: Môn học, Bài tập, Lịch thi & Thời khóa biểu (Academic Hub)

#### 4. `courses`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `name` (VARCHAR(255), NOT NULL): Tên môn học (ví dụ: *"Kinh tế vi mô"*).
- `course_code` (VARCHAR(50), NULLABLE): Mã môn (ví dụ: *"ECO101"*).
- `instructor` (VARCHAR(150), NULLABLE): Tên giảng viên.
- `credits` (INT, DEFAULT 3): Số tín chỉ.
- `semester` (VARCHAR(50), NULLABLE): Học kỳ (`HK1`, `HK2`, `Hè`).
- `academic_year` (VARCHAR(50), NULLABLE): Năm học (ví dụ: `2025-2026`).
- `color_code` (VARCHAR(20), DEFAULT `'#5B34E6'`): Mã màu đại diện hiển thị trên Calendar.
- `status` (VARCHAR(20), DEFAULT `'active'`): `active` hoặc `archived`.
- `created_at` / `updated_at` (TIMESTAMPTZ).

#### 5. `assignments`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `course_id` (UUID, FK -> `courses.id`, NOT NULL)
- `title` (VARCHAR(255), NOT NULL): Tên bài tập.
- `description` (TEXT, NULLABLE): Chi tiết yêu cầu bài tập.
- `due_date` (TIMESTAMPTZ, NOT NULL): Hạn chót nộp bài.
- `priority` (VARCHAR(20), DEFAULT `'medium'`): `low`, `medium`, `high`, `urgent`.
- `status` (VARCHAR(20), DEFAULT `'pending'`): `pending`, `in_progress`, `completed`.
- `completed_at` (TIMESTAMPTZ, NULLABLE).

#### 6. `exams`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `course_id` (UUID, FK -> `courses.id`, NOT NULL)
- `title` (VARCHAR(255), NOT NULL): Tên kỳ thi (ví dụ: *"Thi giữa kỳ"*).
- `exam_date` (TIMESTAMPTZ, NOT NULL): Ngày giờ diễn ra bài thi.
- `duration_minutes` (INT, DEFAULT 60): Thời lượng thi (phút).
- `location` (VARCHAR(150), NULLABLE): Phòng thi / Cơ sở.
- `seat_number` (VARCHAR(50), NULLABLE): Số báo danh / Vị trí ngồi.
- `target_score` (FLOAT, NULLABLE): Điểm số mục tiêu (0.0 - 10.0).

#### 7. `schedules` & `schedule_sessions`
- `schedules.id` (UUID, PK), `user_id`, `course_id`.
- `schedule_sessions.id` (UUID, PK), `schedule_id`.
- `day_of_week` (INT, NOT NULL): 0 (Thứ 2) đến 6 (Chủ nhật).
- `start_time` / `end_time` (TIME, NOT NULL).
- `room` (VARCHAR(100), NULLABLE).
- `session_type` (VARCHAR(50), DEFAULT `'lecture'`): `lecture`, `lab`, `tutorial`.

---

### Nhóm 3: Tài liệu, Vectors & Tóm tắt (Documents & RAG)

#### 8. `documents`
- `id` (UUID, PK)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `course_id` (UUID, FK -> `courses.id`, NULLABLE)
- `title` (VARCHAR(255), NOT NULL): Tên tài liệu hiển thị.
- `file_name` (VARCHAR(255), NOT NULL): Tên file gốc tải lên.
- `file_size_bytes` (BIGINT, NOT NULL): Kích thước file (bytes).
- `mime_type` (VARCHAR(100), NOT NULL): Định dạng file (`application/pdf`, etc.).
- `storage_path` (VARCHAR(500), NOT NULL): Đường dẫn object key trong MinIO.
- `status` (VARCHAR(50), DEFAULT `'pending'`): `pending`, `processing`, `embedded`, `failed`.
- `chunk_count` (INT, DEFAULT 0): Số lượng đoạn trích vector đã tạo.
- `error_message` (TEXT, NULLABLE).

#### 9. `document_chunks`
- `id` (UUID, PK)
- `document_id` (UUID, FK -> `documents.id`, NOT NULL)
- `user_id` (UUID, FK -> `users.id`, NOT NULL)
- `course_id` (UUID, FK -> `courses.id`, NULLABLE)
- `chunk_index` (INT, NOT NULL): Thứ tự của đoạn văn bản trong tài liệu.
- `content` (TEXT, NOT NULL): Nội dung văn bản của đoạn (khoảng 800 ký tự).
- `page_number` (INT, NULLABLE): Số trang gốc.
- `embedding` (VECTOR(768), NOT NULL): Vector nhúng 768 chiều.

#### 10. `summaries` & `course_summaries`
- `summaries`: Tóm tắt tài liệu đơn lẻ (`overview`, `key_points` dạng JSONB, `glossary` dạng JSONB).
- `course_summaries`: Tóm tắt toàn bộ môn học (`overview`, `chapters` dạng JSONB: mảng các chương gồm `chapter_index`, `title`, `description`).

---

### Nhóm 4: Ngân hàng câu hỏi, Luyện tập & Gia sư AI (Assessment & Chat)

#### 11. `question_banks` & `questions`
- `question_banks`: `id`, `user_id`, `course_id`, `document_id`, `name`, `preset_type` (`custom`, `chapter_review`, `midterm`, `final`).
- `questions`:
  - `id` (UUID, PK)
  - `bank_id` (UUID, FK -> `question_banks.id`, NOT NULL)
  - `question_type` (VARCHAR(50)): `multiple_choice` hoặc `essay`.
  - `content` (TEXT, NOT NULL): Nội dung đề bài.
  - `options` (JSONB, NULLABLE): Mảng 4 lựa chọn `[{"key": "A", "text": "..."}, ...]`.
  - `correct_answer` (VARCHAR(10), NULLABLE): Đáp án đúng (ví dụ: `"B"`).
  - `explanation` (TEXT, NULLABLE): Lời giải thích chi tiết.
  - `rubric` (JSONB, NULLABLE): Tiêu chí chấm điểm tự luận.

#### 12. `practice_attempts` & `practice_answers`
- `practice_attempts`: Lưu một lượt làm bài kiểm tra (`score`, `max_score`, `time_spent_seconds`, `status`: `in_progress`, `completed`).
- `practice_answers`: Lưu từng câu trả lời (`selected_option`, `essay_answer`, `is_correct`, `score_awarded`, `ai_feedback` dạng JSONB gồm `strengths`, `weaknesses`, `improvement_suggestions`).

#### 13. `conversations`, `chat_messages` & `citations`
- `conversations`: `id`, `user_id`, `course_id`, `document_id`, `title`, `created_at`.
- `chat_messages`: `id`, `conversation_id`, `sender` (`user` hoặc `ai`), `content` (Markdown KaTeX text).
- `citations`: `id`, `message_id`, `document_id`, `document_title`, `chunk_id`, `page_number`, `excerpt`, `relevance_score`.

---

### Nhóm 5: Kế hoạch học tập, Thanh toán & Thông báo (Planning & Payments)

#### 14. `study_plans` & `study_plan_items`
- `study_plans`: `id`, `user_id`, `course_id`, `title`, `status`.
- `study_plan_items`: `id`, `plan_id`, `title`, `scheduled_date` (DATE), `duration_minutes`, `status` (`suggested`, `accepted`, `completed`, `dismissed`).

#### 15. `payment_orders` & `webhook_event_ledger`
- `payment_orders`: `id`, `user_id`, `plan_code` (`pro`), `amount_vnd` (50000), `transfer_code` (ví dụ: `EDUPRO_891241`), `status` (`pending`, `completed`, `expired`), `expires_at`, `completed_at`.
- `webhook_event_ledger`: `id`, `gateway` (`sepay`), `transaction_id` (UNIQUE), `payload` (JSONB), `processed_at`.

#### 16. `notifications`
- `id` (UUID, PK), `user_id`, `title`, `message`, `type` (`deadline`, `exam`, `ai_job`, `quota`, `system`), `is_read` (BOOLEAN, DEFAULT false), `link` (VARCHAR).

#### 17. `background_jobs` / `JobDTO`
- Lưu trữ và giám sát các tác vụ Celery nền (Tóm tắt tài liệu, Ingestion vector).
- `id` (UUID, PK): Mã tác vụ (lưu ý trường là `id`, KHÔNG PHẢI `job_id`).
- `user_id` (UUID, FK -> `users.id`, NULLABLE).
- `job_type` (VARCHAR): Loại tác vụ (ví dụ: `'document_summarization'`).
- `status` (VARCHAR): `'pending'` | `'processing'` | `'completed'` | `'failed'`.
- `progress_percent` (INT, DEFAULT 0): Tỷ lệ hoàn thành (0 - 100), FE dùng trực tiếp cho ProgressBar.
- `result_payload` (JSONB, NULLABLE): Kết quả trả về khi completed (ví dụ: `{"summary_id": "uuid"}`).
- `error_code` & `error_message` (VARCHAR / TEXT, NULLABLE): Thông tin lỗi khi failed.

---

## 3. Bản đồ Nhu cầu Dữ liệu cho từng Màn hình Frontend (Page Data Mapping)

| Đường dẫn (Route) | Tên Màn hình | Các Entity chính cần nạp | API Backend tương ứng |
|---|---|---|---|
| `/dashboard` | **Tổng quan học tập** | `user_quotas`, `assignments` (gần hạn), `exams` (sắp tới), `courses`, `notifications` (chưa đọc), `progress` | `GET /api/v1/progress/dashboard`<br>`GET /api/v1/auth/me`<br>`GET /api/v1/calendar` |
| `/calendar` | **Lịch học tích hợp** | `schedules`, `assignments`, `exams`, `study_plan_items` | `GET /api/v1/calendar?start_date=...&end_date=...` |
| `/courses` | **Danh sách môn học** | `courses`, `documents` (count) | `GET /api/v1/courses` |
| `/courses/:id` | **Chi tiết môn học** | `courses`, `course_summaries`, `documents`, `question_banks` | `GET /api/v1/courses/{id}`<br>`GET /api/v1/courses/{id}/summary`<br>`GET /api/v1/documents?course_id={id}`<br>`GET /api/v1/question-banks?course_id={id}` |
| `/documents` | **Kho tài liệu** | `documents`, `tags`, `document_tags` | `GET /api/v1/documents`<br>`GET /api/v1/tags` |
| `/chat` | **Gia sư AI RAG** | `conversations`, `chat_messages`, `citations`, `courses` | `GET /api/v1/chat/conversations`<br>`GET /api/v1/chat/conversations/{id}` |
| `/summaries` | **Tóm tắt tài liệu** | `summaries`, `documents` | `GET /api/v1/documents/{doc_id}/summaries` |
| `/questions` | **Ngân hàng câu hỏi** | `question_banks`, `questions` | `GET /api/v1/question-banks` |
| `/practice/:attemptId` | **Làm bài & Chấm thi**| `practice_attempts`, `questions`, `practice_answers` | `GET /api/v1/practice/attempts/{attempt_id}` |
| `/plans` | **Kế hoạch ôn tập** | `study_plans`, `study_plan_items`, `exams` | `GET /api/v1/study-plans` |
| `/assignments` | **Quản lý bài tập** | `assignments`, `courses` | `GET /api/v1/assignments` |
| `/exams` | **Lịch thi** | `exams`, `courses` | `GET /api/v1/exams` |
| `/notifications` | **Thông báo** | `notifications` | `GET /api/v1/notifications` |
| `/settings/quota` | **Hạn ngạch & Nâng Pro**| `user_quotas`, `users`, `subscriptions`, `payment_orders` | `GET /api/v1/subscriptions/current`<br>`POST /api/v1/payments/create-qr` |
| `/admin/users` | **Quản lý sinh viên** | `users`, `user_quotas` | `GET /api/v1/admin/users` |
| `/admin/stats` | **Báo cáo hệ thống** | `ai_usage_logs`, MinIO stats, Table row counts | `GET /api/v1/admin/system/overview`<br>`GET /api/v1/admin/ai/analytics` |
