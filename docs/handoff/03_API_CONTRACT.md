# 03 — Hợp đồng API (API Contract)

## 0. Phương pháp & định nghĩa trạng thái

1. Import `app.main:app` (backend, read-only) và gọi `app.openapi()` trong bộ nhớ → 117 operation.
2. Chạy **bản sao** `frontend/scripts/generate-api-types.mjs` trên OpenAPI đó → so sánh với `frontend/src/api/schema.ts`: **khớp 100%** (chỉ khác 1 dòng comment). Vì `apiRequest` suy kiểu từ `schema.ts` và `vue-tsc` pass, **mọi lời gọi frontend khớp path/method/request/response schema đã khai báo**.
3. Đọc code router/service cho các luồng có rủi ro ngữ nghĩa (auth, chat, summaries, jobs, documents, admin).
4. **Không gọi API runtime.** Response thực tế có thể khác `response_model` ở các nhánh trả `JSONResponse` thủ công (ví dụ 429 login).

| Trạng thái | Nghĩa |
|---|---|
| **VERIFIED** | Khớp tĩnh (OpenAPI = schema.ts, type-check pass) và ngữ nghĩa frontend dùng đúng theo code backend đã đọc. Chưa test runtime. |
| **PARTIALLY VERIFIED** | Khớp contract nhưng frontend bỏ sót field quan trọng, bị giới hạn dữ liệu, hoặc ngữ nghĩa runtime chưa chắc. |
| **MISMATCH** | Frontend hiểu sai hành vi backend. |
| **NOT USED** | Có ở backend, frontend không gọi. |
| **BLOCKED** | Contract đúng nhưng tính năng không chạy được do lỗi/thiếu ở backend. |

Tất cả path dưới đây có tiền tố `/api/v1` trừ health.

## 1. Bảng endpoint

### Auth (`backend/app/api/v1/auth.py`)
| Method | Path | Auth | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|---|
| POST | /auth/register | none | RegisterView | VERIFIED | 409 email trùng, 400/422 policy mật khẩu |
| POST | /auth/login | none | stores/auth | VERIFIED | 401 sai thông tin, 403 tài khoản khóa, **429 trả `JSONResponse` thủ công** với `error.retry_after` + header `Retry-After` (`auth.py:375-387`) — client đã đọc cả hai |
| POST | /auth/refresh | body `refresh_token` | api/client | VERIFIED | **Không rotate** refresh token: chỉ trả `access_token` (`auth.py:413-429`). 401 phiên không hợp lệ, 403 user bị khóa |
| POST | /auth/logout | body `refresh_token` | stores/auth | VERIFIED | Không cần Bearer |
| GET | /auth/me | Bearer (active) | stores/auth | VERIFIED | 403 nếu inactive |
| GET | /auth/google/url | none | LoginView | VERIFIED | Query `state` |
| POST | /auth/google/callback | none | GoogleCallbackView | PARTIALLY VERIFIED | Cần `GOOGLE_REDIRECT_URI` trỏ về frontend (README backend issue #3) — **CHƯA XÁC MINH** runtime |
| POST | /auth/password-reset/request | none | ForgotPassword, Security | VERIFIED | Khi DEBUG trả `dev_token` trong response (rủi ro, xem 07) |
| POST | /auth/password-reset/confirm | none | ForgotPassword, Security | VERIFIED | Security dùng luồng này thay cho "đổi mật khẩu" (backend không có endpoint đổi mật khẩu bằng mật khẩu cũ) |

### Users / Courses / Assignments / Exams / Schedules / Calendar
| Method | Path | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|
| GET, PATCH | /users/profile/me | ProfileView | VERIFIED | |
| PUT | /users/profile/me | — | NOT USED | FE dùng PATCH |
| GET, POST | /courses | Courses, Dashboard, useCourses | PARTIALLY VERIFIED | `limit ≤ 100`; FE luôn lấy 100 đầu, không phân trang |
| GET, PUT | /courses/{course_id} | — | NOT USED | |
| PATCH, DELETE | /courses/{course_id} | CoursesView | VERIFIED | |
| POST | /courses/{course_id}/archive | CoursesView | VERIFIED | "Khôi phục" dùng PATCH status **[SL]** |
| GET, POST | /assignments | Assignments, Dashboard | PARTIALLY VERIFIED | Cắt ở 100 → nhóm/thống kê sai nếu >100 |
| GET, PUT | /assignments/{id} | — | NOT USED | |
| PATCH, DELETE | /assignments/{id} | Assignments, Dashboard | VERIFIED | |
| GET, POST | /exams | ExamsView | VERIFIED | `upcoming_only=true, limit=100` |
| GET, PUT | /exams/{id} | — | NOT USED | |
| PATCH, DELETE | /exams/{id} | ExamsView | VERIFIED | |
| GET, POST | /schedules | Calendar, Courses | VERIFIED | `day_of_week` 0–6 (`schedules.py:39`) |
| GET | /schedules/{id} | — | NOT USED | |
| DELETE | /schedules/{id} | CalendarView | VERIFIED | |
| GET | /schedules/sessions | — | NOT USED | Buổi học lấy qua `/calendar` |
| PATCH | /schedules/sessions/{session_id} | CalendarView | VERIFIED | |
| GET | /calendar | Calendar, Dashboard | VERIFIED | `from_date`, `to_date` dạng `YYYY-MM-DD` (local) |

### Documents / Tags
| Method | Path | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|
| POST | /documents/upload | DocumentsView | **BLOCKED** (ingest) | Multipart: `file` (bắt buộc), `title?`, `course_id?`. Upload thành công, tài liệu ở `pending` **mãi mãi** vì `ingest_document_task` không được dispatch ở đâu (grep `.delay(` chỉ có `summary_service.py:344`) |
| GET | /documents | Documents, Chat, Summaries, Questions, Dashboard, Quota | PARTIALLY VERIFIED | Query `q, tag, file_type, course_id, status, sort_by, sort_order, skip, limit≤100`. Status hợp lệ quan sát được: `pending`, `processing`, `embedded`, `failed` (`document_service.py:399,818,872,842`) |
| GET | /documents/{id} | DocumentsView | VERIFIED | Trả `download_url` presigned. Thời hạn URL **CHƯA XÁC MINH** |
| DELETE | /documents/{id} | DocumentsView | VERIFIED | |
| GET, POST | /documents/{id}/tags | DocumentsView | VERIFIED | |
| DELETE | /documents/{id}/tags/{tag_id} | DocumentsView | VERIFIED | |
| GET | /tags | DocumentsView | VERIFIED | |
| POST | /tags | — | NOT USED | Thẻ tạo qua gắn vào tài liệu |
| DELETE | /tags/{id} | DocumentsView | VERIFIED | |

### AI: Chat / Summaries / Question banks / Practice / Study plans / Jobs
| Method | Path | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|
| GET, POST | /chat/conversations | ChatView, Quota | VERIFIED | `limit ≤ 100` |
| GET, PATCH, DELETE | /chat/conversations/{id} | ChatView | VERIFIED | |
| POST | /chat/conversations/{id}/messages | ChatView | **MISMATCH** + BLOCKED (một phần) | Đồng bộ (gọi Gemini trong request). Lỗi: 404 = conversation không tồn tại; 422 nội dung không hợp lệ; 429 hết quota **hoặc** rate limit Gemini; 503 quota service down / circuit open; 504 timeout; 502 lỗi AI (message lộ chi tiết exception — `chat.py:477-481`). Không có ngữ cảnh → **200** + câu fallback (`chat_service.py:515-526`). FE hiểu 404 = "không có thông tin trong phạm vi" → **sai**. Response có `disclaimer`, `is_ai_generated` FE bỏ qua. **Không có citations** trong response. RAG theo tài liệu vô dụng chừng nào ingest chưa chạy |
| POST | /documents/{id}/summaries | SummariesView | PARTIALLY VERIFIED / BLOCKED | Query `async_mode`, `summary_type`; body `{summary_type}`. Response là **union** `SummaryResponse \| JobResponse`; FE phân biệt bằng `'status' in data`. Job xong có `result_payload.summary_id` (FE chưa dùng). Phụ thuộc tài liệu `embedded` → BLOCKED bởi ingest |
| GET | /documents/{id}/summaries | SummariesView | PARTIALLY VERIFIED | Không có endpoint "tất cả tóm tắt của tôi" → FE fan-out ≤ 30 request |
| GET, DELETE | /summaries/{id} | SummariesView | VERIFIED | |
| GET | /jobs/{job_id} | useJobPolling | VERIFIED | Repo map trạng thái nội bộ↔API: `running↔processing`, `completed↔succeeded` (`job_repo.py:36-42`). FE coi terminal = `completed, succeeded, failed, cancelled` → an toàn. Giá trị thực tế API trả về là bên nào **CHƯA XÁC MINH** |
| POST | /question-banks/generate | QuestionsView | PARTIALLY VERIFIED / BLOCKED | Đồng bộ; `num_questions` 1–20. Cần tài liệu `embedded` |
| GET, POST | /question-banks | Questions, Quota | VERIFIED | Trả **mảng** (không có `total`) |
| GET, DELETE | /question-banks/{id} | Questions, Practice | VERIFIED | ⚠ GET trả cả `correct_answer` khi đang làm bài (rủi ro bảo mật backend) |
| POST | /question-banks/{id}/questions | QuestionsView | VERIFIED | |
| DELETE | /question-banks/{id}/questions/{qid} | QuestionsView | VERIFIED | |
| POST | /practice/banks/{id}/attempts | QuestionsView | VERIFIED | |
| GET | /practice/attempts | QuestionsView | VERIFIED | Trả mảng |
| GET | /practice/attempts/{id} | PracticeView | VERIFIED | |
| POST | /practice/attempts/{id}/submit | PracticeView | PARTIALLY VERIFIED | Chấm tự luận đồng bộ; 409 đã nộp; 429/503/… lỗi AI. FE **không hiển thị `rubric_breakdown`**. Có thể có `score = null` ("Đang chấm") — cơ chế chấm lại/hoàn tất sau **CHƯA XÁC MINH** |
| GET | /practice/banks/{id}/statistics | QuestionsView | VERIFIED | |
| POST | /study-plans/generate | PlansView | PARTIALLY VERIFIED | Đồng bộ; thiếu `GEMINI_API_KEY` → nội dung mock (README #2) |
| GET, POST | /study-plans | Plans, Quota | VERIFIED | Trả mảng; `limit ≤ 100` |
| GET, DELETE | /study-plans/{id} | PlansView | VERIFIED | Path param tên `id` (không phải `plan_id`) |
| PATCH | /study-plans/{id}/items/{item_id} | PlansView | VERIFIED | Body `{status}` |
| POST | /study-plans/{plan_id}/items/{item_id}/accept\|dismiss\|complete | PlansView | VERIFIED | |
| POST | /study-plans/{plan_id}/items/bulk | PlansView | VERIFIED | Body `{action, item_ids?}` |

### Progress / Notifications / Payments / Subscriptions
| Method | Path | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|
| GET | /progress/dashboard | Dashboard | VERIFIED | |
| GET | /progress/courses | CoursesView | VERIFIED | |
| GET | /progress/courses/{id} | — | NOT USED | |
| POST | /progress/recalculate | CoursesView | VERIFIED | |
| GET | /notifications | Notifications, NotificationSettings | VERIFIED | `is_read`, `category`, `skip`, `limit ≤ 100` |
| GET | /notifications/unread-count | stores/notifications | VERIFIED | |
| POST | /notifications/mark-all-read | NotificationsView | VERIFIED | |
| PATCH | /notifications/{id}/read | NotificationsView | VERIFIED | |
| DELETE | /notifications/{id} | NotificationsView | VERIFIED | |
| POST | /payments/create-qr | QuotaView | PARTIALLY VERIFIED | Chế độ mock theo DECISION-PO-02; kích hoạt Pro sau thanh toán **CHƯA XÁC MINH** runtime |
| GET | /payments/{id}/status | QuotaView | VERIFIED | FE dừng polling khi `status !== 'pending'` |
| POST | /payments/sepay/webhook | — | NOT USED (đúng) | Server-to-server, bị generator loại trừ |
| GET | /subscriptions/current, /history | Quota, Dashboard | VERIFIED | |
| POST | /subscriptions/cancel | QuotaView | VERIFIED | |

### Admin (`require_admin`)
| Method | Path | FE dùng ở | Trạng thái | Ghi chú |
|---|---|---|---|---|
| GET | /admin/users | AdminUsers | VERIFIED | `page, page_size≤100, search, is_active, plan_code`; response `data[]` + `meta: PaginationMeta` |
| GET | /admin/users/{id} | AdminUsers | VERIFIED | |
| PATCH | /admin/users/{id}/status | AdminUsers | VERIFIED | Body `{is_active, reason}` |
| PATCH | /admin/users/{id}/plan | AdminUsers | VERIFIED | Body `{plan_code, duration_days?, reason?}`; `duration_days ≤ 3650` |
| GET | /admin/ai/quotas | AdminUsers, AdminStats | VERIFIED | |
| PATCH | /admin/ai/quotas/{plan_code} | AdminStats | VERIFIED | |
| GET | /admin/ai/analytics | AdminStats | VERIFIED | `days 1–365` |
| GET | /admin/ai/top-users | AdminStats | VERIFIED | `limit ≤ 100`, `days ≤ 365` |
| GET | /admin/ai/logs | AdminStats | VERIFIED | `page, page_size ≤ 100, feature, status, request_status, user_id` |
| GET, PATCH | /admin/quotas, /admin/quotas/{plan_code} | — | NOT USED | Alias trùng của `/admin/ai/quotas` (`main.py:251`) |
| GET | /admin/system/overview, /storage, /storage/top-users, /jobs | AdminUsers, AdminStats | VERIFIED | |

### Health
| GET | /health, /health/ready | — | NOT USED (đúng) | Hạ tầng |

**Tổng:** 117 operation; NOT USED 17 (2 health, 1 webhook, 14 nghiệp vụ); còn lại ~100 được dùng.

## 2. Cơ chế xác thực & phân quyền — [XM]

- Scheme: `HTTPBearer(auto_error=False)`; header `Authorization: Bearer <access_token>` (`backend/app/core/security.py:444-470`).
- Access JWT: claim `sub` (UUID), `type="access"`, `exp` (mặc định 15 phút), `jti`. Refresh JWT `type="refresh"`, 7 ngày, lưu hash ở `refresh_sessions`.
- Lỗi 401 khi: thiếu header, hết hạn (`"Token has expired."`), sai chữ ký/type, user không tồn tại. 403 khi tài khoản inactive (`get_current_active_user`).
- `get_current_user` có **cache user trong Redis** (`app/core/auth_cache.py`) → thay đổi `is_active`/role có thể trễ tới khi cache hết hạn (TTL **CHƯA XÁC MINH**).
- Role = `user.roles[0].name` (`security.py:522`) — user nhiều role có thể bị xác định sai (README backend #4).
- Admin: `require_admin` → 403 `"Admin privileges required."`.
- Ownership: service/repo lọc theo `user_id` (theo `AGENTS.md`; tôi chỉ đọc mẫu ở chat/summaries — **không audit toàn bộ**).
- Không có cookie, không có CSRF token; CORS `allow_credentials=True`, origin từ `CORS_ORIGINS`.

## 3. Định dạng response & lỗi — [XM]

Thành công: `{ success: true, data: <payload>, message?: string, meta?: {...} }`.

Lỗi (`backend/app/core/errors.py`):
```json
{ "success": false, "error": { "code": "HTTP_404", "message": "Conversation not found.", "details": null } }
```
| Nguồn | `code` | `message` | `details` |
|---|---|---|---|
| `HTTPException` (mọi router) | `HTTP_<status>` | `detail` (tiếng Anh, có thể là `str(exc)`) | `null` (hoặc detail nếu không phải string) |
| Pydantic validation | `VALIDATION_ERROR` (422) | "Request input validation failed." | mảng `{loc, msg, type, …}` |
| Exception không bắt | `INTERNAL_SERVER_ERROR` (500) | câu chung | `null` |
| Login rate limit | `RATE_LIMIT_EXCEEDED` (429) | câu chung | không có; thay bằng `error.retry_after` + header `Retry-After` |

⇒ Frontend **phải phân loại theo HTTP status**, không dựa vào `code` (trừ 3 mã trên). 422 có hai dạng: validation (có `details`) và nghiệp vụ (`HTTP_422`, message tiếng Anh).

## 4. Phân trang & lọc — [XM]

| Kiểu | Endpoint | Request | Response |
|---|---|---|---|
| offset | courses, assignments, exams, schedules, documents, chat/conversations, notifications | `skip ≥ 0`, `limit 1–100` | `data: { items, total, skip, limit }` |
| offset, không total | question-banks, practice/attempts, study-plans | `skip`, `limit ≤ 100` | `data: T[]`, `meta?` tự do |
| page | admin/users, admin/ai/logs | `page`, `page_size ≤ 100` | `data: T[]`, `meta: { page, page_size, total_count, total_pages }` |
| không phân trang | tags, document tags, sessions, calendar | — | `{ items, total }` / `{ events, total_events }` |

Không có cursor pagination, không có endpoint đếm/aggregate cho user (trừ `/progress/*`, `/notifications/unread-count`).

## 5. Upload / Download — [XM]

- Upload: `POST /documents/upload`, `multipart/form-data`; client tự tạo `FormData`, **không** set `Content-Type` (đúng). Backend giới hạn 20 MB, đuôi/MIME whitelist (`document_service.py:58-75`); FE mirror ở `utils/documents.ts`. Lỗi: 413/415/400/422 (mã chính xác theo từng nhánh **CHƯA XÁC MINH**).
- Download: lấy `download_url` (presigned MinIO) từ `GET /documents/{id}`, mở tab mới `noopener`. Không có endpoint stream file qua API.
- Xuất file phía client (không qua API): `.txt` tóm tắt/ghi chú chat, CSV người dùng, báo cáo admin.

## 6. Async / Streaming — [XM]

- **Không có WebSocket, SSE hay streaming** (grep `WebSocket|StreamingResponse|text/event-stream` = 0).
- Async duy nhất có job_id: tóm tắt (`async_mode=true`) → poll `GET /jobs/{id}`. Ingest tài liệu đáng lẽ async qua Celery nhưng **không được kích hoạt**.
- Các tác vụ AI khác **đồng bộ trong request**: chat, sinh câu hỏi, sinh kế hoạch, chấm bài → frontend cần timeout dài + trạng thái chờ rõ ràng + không cho gửi trùng.
