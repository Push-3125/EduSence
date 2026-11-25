# EduSense API — Danh mục toàn bộ Endpoints và APIs

**Phiên bản API**: `1.0.0`  
**Chuẩn OpenAPI**: `3.1.0`  
**Base URL**: `http://localhost:8000` (hoặc `http://127.0.0.1:8000`)  
**Tổng số endpoints**: `117` endpoints phân bổ qua `24` modules  

Tất cả endpoints bảo vệ đều yêu cầu Header: `Authorization: Bearer <access_token>` (lấy từ `POST /api/v1/auth/login`).

---

## Mục lục nhóm API (24 Modules)

- [**admin-ai-quotas**](#tag-admin-ai-quotas) (5 endpoints): Administrator AI usage analytics and quota allocation controls.
- [**admin-quotas**](#tag-admin-quotas) (2 endpoints): Administrator system-wide AI token monitoring and quota policy management.
- [**admin-system**](#tag-admin-system) (4 endpoints): Administrator infrastructure storage usage, database table metrics, and health reports.
- [**admin-users**](#tag-admin-users) (4 endpoints): Administrator student account management, account activation, and status suspension.
- [**assignments**](#tag-assignments) (6 endpoints): Course assignments, submission deadlines, priorities, and completion tracking.
- [**auth**](#tag-auth) (10 endpoints): User registration, Argon2id authentication, JWT issuance, refresh sessions, password recovery, and Google OAuth2.
- [**calendar**](#tag-calendar) (1 endpoints): Unified academic calendar aggregation across courses, exams, assignments, and study plans.
- [**chat**](#tag-chat) (6 endpoints): AI conversational tutor with multi-turn chat memory and document citations.
- [**courses**](#tag-courses) (9 endpoints): Academic course CRUD operations, syllabus tracking, and enrolled subjects.
- [**documents**](#tag-documents) (7 endpoints): MinIO object storage, presigned URLs, document text extraction (PDF/DOCX/Images), and pgvector chunk indexing.
- [**exams**](#tag-exams) (6 endpoints): Midterm and final exam schedules, exam rooms, and target goals.
- [**health**](#tag-health) (2 endpoints): System health and readiness probes for uptime monitoring and container orchestration.
- [**jobs**](#tag-jobs) (1 endpoints): Asynchronous Celery background job status polling.
- [**notifications**](#tag-notifications) (5 endpoints): In-app alerts, deadline reminders, and notification preferences.
- [**payments**](#tag-payments) (3 endpoints): VietQR payment generation and secure SePay webhook callback handling.
- [**practice**](#tag-practice) (5 endpoints): Interactive quiz practice attempts, real-time score tracking, and subjective essay evaluation.
- [**progress**](#tag-progress) (4 endpoints): Academic progress dashboard, completion rates, study streaks, and subject mastery analytics.
- [**question-banks**](#tag-question-banks) (8 endpoints): Automated question generation (multiple-choice and subjective essay questions) grounded in study materials.
- [**schedules**](#tag-schedules) (6 endpoints): Weekly recurring timetable for lectures, lab sessions, and classroom assignments.
- [**study-plans**](#tag-study-plans) (10 endpoints): AI-assisted personalized study plan generation, item acceptance, and calendar synchronization.
- [**subscriptions**](#tag-subscriptions) (3 endpoints): Student subscription tier management (Free vs Pro) and AI quota allocations.
- [**summaries**](#tag-summaries) (4 endpoints): AI-powered document summarization (sync short documents, async worker jobs for large documents).
- [**tags**](#tag-tags) (3 endpoints): Document categorization and custom tagging.
- [**users**](#tag-users) (3 endpoints): Student profile management, university/department information, and preferences.

---

### Module: `admin-ai-quotas` (5 endpoints)
*Administrator AI usage analytics and quota allocation controls.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/ai/quotas` | List plan quota policies | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/admin/ai/quotas/{plan_code}` | Update daily limits and warning threshold for a plan | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/ai/analytics` | Aggregated system-wide AI usage analytics | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/ai/top-users` | Top AI consuming users | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/ai/logs` | Paginated AI telemetry logs | 🔒 Bearer JWT |

### Module: `admin-quotas` (2 endpoints)
*Administrator system-wide AI token monitoring and quota policy management.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/quotas` | List plan quota policies (alias) | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/admin/quotas/{plan_code}` | Update plan quota policy (alias) | 🔒 Bearer JWT |

### Module: `admin-system` (4 endpoints)
*Administrator infrastructure storage usage, database table metrics, and health reports.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/system/overview` | Get unified system dashboard overview | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/system/storage` | Get document storage & vector database metrics | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/system/storage/top-users` | Get top students by storage consumption | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/system/jobs` | Get background Celery job execution telemetry | 🔒 Bearer JWT |

### Module: `admin-users` (4 endpoints)
*Administrator student account management, account activation, and status suspension.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/admin/users` | List student accounts with search, filters, and pagination | 🔒 Bearer JWT |
| `GET` | `/api/v1/admin/users/{user_id}` | Retrieve full student account details | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/admin/users/{user_id}/status` | Activate or suspend a student account | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/admin/users/{user_id}/plan` | Override student subscription plan manually | 🔒 Bearer JWT |

### Module: `assignments` (6 endpoints)
*Course assignments, submission deadlines, priorities, and completion tracking.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/assignments` | Create Assignment | 🔒 Bearer JWT |
| `GET` | `/api/v1/assignments` | List Assignments | 🔒 Bearer JWT |
| `GET` | `/api/v1/assignments/{assignment_id}` | Get Assignment | 🔒 Bearer JWT |
| `PUT` | `/api/v1/assignments/{assignment_id}` | Update Assignment | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/assignments/{assignment_id}` | Patch Assignment | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/assignments/{assignment_id}` | Delete Assignment | 🔒 Bearer JWT |

### Module: `auth` (10 endpoints)
*User registration, Argon2id authentication, JWT issuance, refresh sessions, password recovery, and Google OAuth2.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Register a new student account | 🌐 Public |
| `POST` | `/api/v1/auth/login` | User login and token issuance | 🌐 Public |
| `POST` | `/api/v1/auth/refresh` | Refresh access token | 🌐 Public |
| `POST` | `/api/v1/auth/logout` | Revoke refresh token session | 🌐 Public |
| `GET` | `/api/v1/auth/me` | Get current user profile | 🔒 Bearer JWT |
| `GET` | `/api/v1/auth/google/url` | Generate Google OAuth authorization URL | 🌐 Public |
| `GET` | `/api/v1/auth/google/callback` | Google OAuth browser redirect callback | 🌐 Public |
| `POST` | `/api/v1/auth/google/callback` | Google OAuth login callback | 🌐 Public |
| `POST` | `/api/v1/auth/password-reset/request` | Request password reset | 🌐 Public |
| `POST` | `/api/v1/auth/password-reset/confirm` | Confirm password reset | 🌐 Public |

### Module: `calendar` (1 endpoints)
*Unified academic calendar aggregation across courses, exams, assignments, and study plans.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/calendar` | Get Calendar | 🔒 Bearer JWT |

### Module: `chat` (6 endpoints)
*AI conversational tutor with multi-turn chat memory and document citations.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/chat/conversations` | Create Conversation | 🔒 Bearer JWT |
| `GET` | `/api/v1/chat/conversations` | List Conversations | 🔒 Bearer JWT |
| `GET` | `/api/v1/chat/conversations/{conversation_id}` | Get Conversation | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/chat/conversations/{conversation_id}` | Update Conversation Title | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/chat/conversations/{conversation_id}` | Delete Conversation | 🔒 Bearer JWT |
| `POST` | `/api/v1/chat/conversations/{conversation_id}/messages` | Send Message | 🔒 Bearer JWT |

### Module: `courses` (9 endpoints)
*Academic course CRUD operations, syllabus tracking, and enrolled subjects.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/courses` | Create Course | 🔒 Bearer JWT |
| `GET` | `/api/v1/courses` | List Courses | 🔒 Bearer JWT |
| `GET` | `/api/v1/courses/{course_id}` | Get Course | 🔒 Bearer JWT |
| `PUT` | `/api/v1/courses/{course_id}` | Update Course Put | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/courses/{course_id}` | Update Course Patch | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/courses/{course_id}` | Delete Course | 🔒 Bearer JWT |
| `POST` | `/api/v1/courses/{course_id}/archive` | Archive Course | 🔒 Bearer JWT |
| `GET` | `/api/v1/courses/{course_id}/summary` | Get course-level summary and chapters | 🔒 Bearer JWT |
| `POST` | `/api/v1/courses/{course_id}/summary` | Generate or update course-level summary | 🔒 Bearer JWT |

### Module: `documents` (7 endpoints)
*MinIO object storage, presigned URLs, document text extraction (PDF/DOCX/Images), and pgvector chunk indexing.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/upload` | Upload study document | 🔒 Bearer JWT |
| `GET` | `/api/v1/documents` | List authenticated student's documents | 🔒 Bearer JWT |
| `GET` | `/api/v1/documents/{document_id}` | Get document metadata and presigned download URL | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete study document | 🔒 Bearer JWT |
| `POST` | `/api/v1/documents/{document_id}/tags` | Add tag to document | 🔒 Bearer JWT |
| `GET` | `/api/v1/documents/{document_id}/tags` | List tags attached to document | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/documents/{document_id}/tags/{tag_id}` | Remove tag from document | 🔒 Bearer JWT |

### Module: `exams` (6 endpoints)
*Midterm and final exam schedules, exam rooms, and target goals.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/exams` | Create Exam | 🔒 Bearer JWT |
| `GET` | `/api/v1/exams` | List Exams | 🔒 Bearer JWT |
| `GET` | `/api/v1/exams/{exam_id}` | Get Exam | 🔒 Bearer JWT |
| `PUT` | `/api/v1/exams/{exam_id}` | Update Exam | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/exams/{exam_id}` | Patch Exam | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/exams/{exam_id}` | Delete Exam | 🔒 Bearer JWT |

### Module: `health` (2 endpoints)
*System health and readiness probes for uptime monitoring and container orchestration.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Health Liveness | 🌐 Public |
| `GET` | `/health/ready` | Health Readiness | 🌐 Public |

### Module: `jobs` (1 endpoints)
*Asynchronous Celery background job status polling.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/jobs/{job_id}` | Poll status of a background job | 🔒 Bearer JWT |

### Module: `notifications` (5 endpoints)
*In-app alerts, deadline reminders, and notification preferences.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/notifications` | List Notifications | 🔒 Bearer JWT |
| `GET` | `/api/v1/notifications/unread-count` | Get Unread Count | 🔒 Bearer JWT |
| `POST` | `/api/v1/notifications/mark-all-read` | Mark All Notifications As Read | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/notifications/{id}/read` | Mark Notification As Read | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/notifications/{id}` | Delete Notification | 🔒 Bearer JWT |

### Module: `payments` (3 endpoints)
*VietQR payment generation and secure SePay webhook callback handling.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/payments/create-qr` | Create VietQR payment order | 🔒 Bearer JWT |
| `GET` | `/api/v1/payments/{payment_id}/status` | Poll payment order status | 🔒 Bearer JWT |
| `POST` | `/api/v1/payments/sepay/webhook` | Receive and verify SePay bank transfer webhook | 🌐 Public |

### Module: `practice` (5 endpoints)
*Interactive quiz practice attempts, real-time score tracking, and subjective essay evaluation.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/practice/banks/{bank_id}/attempts` | Start a new practice attempt | 🔒 Bearer JWT |
| `GET` | `/api/v1/practice/attempts` | List student's practice attempts | 🔒 Bearer JWT |
| `GET` | `/api/v1/practice/attempts/{attempt_id}` | Get practice attempt details with questions and results | 🔒 Bearer JWT |
| `GET` | `/api/v1/practice/attempts/{attempt_id}/export` | Export graded practice attempt review (PDF or DOCX) | 🔒 Bearer JWT |
| `POST` | `/api/v1/practice/attempts/{attempt_id}/submit` | Submit answers and receive graded evaluation | 🔒 Bearer JWT |
| `GET` | `/api/v1/practice/banks/{bank_id}/statistics` | Get question bank practice statistics | 🔒 Bearer JWT |

### Module: `progress` (4 endpoints)
*Academic progress dashboard, completion rates, study streaks, and subject mastery analytics.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/progress/dashboard` | Get Dashboard | 🔒 Bearer JWT |
| `GET` | `/api/v1/progress/courses` | List Course Progress | 🔒 Bearer JWT |
| `GET` | `/api/v1/progress/courses/{course_id}` | Get Course Progress | 🔒 Bearer JWT |
| `POST` | `/api/v1/progress/recalculate` | Recalculate Progress | 🔒 Bearer JWT |

### Module: `question-banks` (8 endpoints)
*Automated question generation (multiple-choice and subjective essay questions) grounded in study materials.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/question-banks/generate` | Generate question bank from document using AI | 🔒 Bearer JWT |
| `POST` | `/api/v1/courses/{course_id}/question-banks/generate` | Generate question bank for a course based on approved preset matrix | 🔒 Bearer JWT |
| `POST` | `/api/v1/question-banks` | Create an empty question bank manually | 🔒 Bearer JWT |
| `GET` | `/api/v1/question-banks` | List student's question banks | 🔒 Bearer JWT |
| `GET` | `/api/v1/question-banks/{bank_id}` | Get question bank details with questions | 🔒 Bearer JWT |
| `GET` | `/api/v1/question-banks/{bank_id}/export` | Export question bank to PDF or DOCX (`questions_only` / `with_answers`) | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/question-banks/{bank_id}` | Delete a question bank and its questions | 🔒 Bearer JWT |
| `POST` | `/api/v1/question-banks/{bank_id}/questions` | Add a question manually to a question bank | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/question-banks/{bank_id}/questions/{question_id}` | Delete a question from a question bank | 🔒 Bearer JWT |

### Module: `schedules` (6 endpoints)
*Weekly recurring timetable for lectures, lab sessions, and classroom assignments.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/schedules` | Create Schedule | 🔒 Bearer JWT |
| `GET` | `/api/v1/schedules` | List Schedules | 🔒 Bearer JWT |
| `GET` | `/api/v1/schedules/sessions` | List Sessions | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/schedules/sessions/{session_id}` | Update Session Status | 🔒 Bearer JWT |
| `GET` | `/api/v1/schedules/{schedule_id}` | Get Schedule | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/schedules/{schedule_id}` | Delete Schedule | 🔒 Bearer JWT |

### Module: `study-plans` (10 endpoints)
*AI-assisted personalized study plan generation, item acceptance, and calendar synchronization.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/study-plans/generate` | Generate AI study & revision plan | 🔒 Bearer JWT |
| `POST` | `/api/v1/study-plans` | Create study plan manually | 🔒 Bearer JWT |
| `GET` | `/api/v1/study-plans` | List student study plans | 🔒 Bearer JWT |
| `GET` | `/api/v1/study-plans/{id}` | Get study plan details | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/study-plans/{id}` | Delete a study plan | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/study-plans/{id}/items/{item_id}` | Update study plan item status | 🔒 Bearer JWT |
| `POST` | `/api/v1/study-plans/{plan_id}/items/{item_id}/accept` | Accept a study plan item | 🔒 Bearer JWT |
| `POST` | `/api/v1/study-plans/{plan_id}/items/{item_id}/dismiss` | Dismiss a study plan item | 🔒 Bearer JWT |
| `POST` | `/api/v1/study-plans/{plan_id}/items/{item_id}/complete` | Complete a study plan item | 🔒 Bearer JWT |
| `POST` | `/api/v1/study-plans/{plan_id}/items/bulk` | Bulk accept or dismiss study plan items | 🔒 Bearer JWT |

### Module: `subscriptions` (3 endpoints)
*Student subscription tier management (Free vs Pro) and AI quota allocations.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/subscriptions/current` | Get current active plan and subscription | 🔒 Bearer JWT |
| `GET` | `/api/v1/subscriptions/history` | List past subscription history | 🔒 Bearer JWT |
| `POST` | `/api/v1/subscriptions/cancel` | Cancel active subscription | 🔒 Bearer JWT |

### Module: `summaries` (4 endpoints)
*AI-powered document summarization (sync short documents, async worker jobs for large documents).*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/{document_id}/summaries` | Generate document summary (Sync or Async Job) | 🔒 Bearer JWT |
| `GET` | `/api/v1/documents/{document_id}/summaries` | List all summaries for a study document | 🔒 Bearer JWT |
| `GET` | `/api/v1/summaries/{summary_id}` | Get single summary details | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/summaries/{summary_id}` | Delete a document summary | 🔒 Bearer JWT |

### Module: `tags` (3 endpoints)
*Document categorization and custom tagging.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/tags` | List authenticated student's tags | 🔒 Bearer JWT |
| `POST` | `/api/v1/tags` | Create a new tag | 🔒 Bearer JWT |
| `DELETE` | `/api/v1/tags/{tag_id}` | Delete a tag | 🔒 Bearer JWT |

### Module: `users` (3 endpoints)
*Student profile management, university/department information, and preferences.*

| Phương thức | Đường dẫn (Path) | Tóm tắt (Summary) | Xác thực (Auth) |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/users/profile/me` | Get current user profile | 🔒 Bearer JWT |
| `PUT` | `/api/v1/users/profile/me` | Update current user profile | 🔒 Bearer JWT |
| `PATCH` | `/api/v1/users/profile/me` | Partial update current user profile | 🔒 Bearer JWT |
