# Báo cáo Tối ưu Hiệu năng Backend EduSense

- **Nhánh thực hiện**: `optimize/backend` (tách từ commit gốc `61aed2a`)
- **Phạm vi**: FastAPI Backend (`backend/app/`), PostgreSQL Schema Indexes (`backend/migrations/versions/0003_optimize_backend_indexes.py`), cấu hình mẫu (`.env.example`)
- **Tuân thủ ràng buộc**:
  - **Không thay đổi API contract**: Giữ nguyên 100% URL, HTTP method, tên trường request/response, HTTP status code và cấu trúc envelope (`{ success, data, meta }` / `{ success, false, error }`).
  - **Bảo mật cấu hình**: Không đọc, không in, không chỉnh sửa và không commit `.env` / `backend/.env`.
  - **Không thêm thư viện ngoài**: Không thay đổi `requirements.txt` hay `requirements-dev.txt`.
  - **Git discipline**: Mỗi hạng mục tối ưu được đóng gói trong một commit độc lập và được đo kiểm lại bằng Newman ngay sau khi build lại container `edusense-backend`.

---

## 1. Phương pháp đo & Môi trường Benchmark

- **Hạ tầng chạy thực tế**: Docker Compose gồm `edusense-postgres` (PostgreSQL 16 + `pgvector` 0.8.7), `edusense-redis` (Redis 7.4), `edusense-minio` (MinIO), `edusense-backend` (FastAPI + Uvicorn, Python 3.12), `edusense-worker` & `edusense-beat` (Celery).
- **Bộ kiểm thử chuẩn**:
  - Collection: `docs/EduSense_113_API.postman_collection.json` (`114` HTTP requests thực thi tuần tự qua tất cả phân hệ: Health, Auth, Users, Courses, Assignments, Exams, Schedules, Calendar, Progress, Documents, Tags, Summaries, Chat, Question Banks, Practice, Study Plans, Jobs, Notifications, Payments, Subscriptions, Admin).
  - Environment: `docs/EduSense.postman_environment.json` (`114` assertions kiểm tra mã trạng thái và cấu trúc dữ liệu).
  - Công cụ chạy: `npx newman run docs/EduSense_113_API.postman_collection.json -e docs/EduSense.postman_environment.json -r json`.
- **Quy trình đo**:
  1. Đo mốc **Baseline** trước khi sửa mã nguồn (container đang chạy ấm).
  2. Sau **mỗi commit tối ưu**, build & khởi động lại `edusense-backend`, chạy toàn bộ bộ Newman `114` requests (điều kiện *Cold-start* ngay sau khi container vừa lên) và xác nhận không có bất kỳ request/assertion nào giảm so với mốc `114/114`.
  3. Sau khi hoàn tất toàn bộ chuỗi tối ưu và chạy full `pytest` (`891` tests), đo cả hai kịch bản **Final (Cold)** (ngay sau khi recreate container) và **Final (Warm)** (container đã ấm connection pool & cache — đồng điều kiện với Baseline).

---

## 2. Tổng hợp Kết quả Trước / Sau

### 2.1. So sánh Tổng thể Toàn bộ Bộ Test (`114` Requests)

| Chỉ số | Baseline (Trước tối ưu) | Sau tối ưu — Cold Container | Sau tối ưu — Warm Container | Mức cải thiện (Warm vs Baseline) |
| :--- | ---: | ---: | ---: | ---: |
| **Requests Pass** | `114 / 114` | `114 / 114` | `114 / 114` | Giữ nguyên `100%` |
| **Assertions Pass** | `114 / 114` | `114 / 114` | `114 / 114` | Giữ nguyên `100%` |
| **Tổng thời gian chạy Newman** | `22,560 ms` (`22.56 s`) | `14,731 ms` (`14.73 s`) | `13,130 ms` (`13.13 s`) | **`-41.8%`** (nhanh hơn `9.43 s`) |
| **Tổng thời gian phản hồi HTTP** | `13,196 ms` (`13.20 s`) | `5,148 ms` (`5.15 s`) | `3,995 ms` (`4.00 s`) | **`-69.7%`** (nhanh gấp **`3.3x`**) |
| **Độ trễ trung bình (`Avg`)** | `115.8 ms` | `45.2 ms` | `35.0 ms` | **`-69.8%`** |
| **Trung vị (`p50`)** | `43.0 ms` | `28.0 ms` | `28.0 ms` | **`-34.9%`** |
| **Phân vị `p90`** | `88.5 ms` | `47.8 ms` | `48.4 ms` | **`-45.3%`** |
| **Phân vị `p95`** | `141.5 ms` | `55.7 ms` | `69.1 ms` | **`-51.2%`** (`-60.6%` ở Cold/opt7) |
| **Phân vị `p99`** | `362.1 ms` | `298.4 ms` | `173.2 ms` | **`-52.2%`** |
| **Độ trễ cực đại (`Max`)** | `6,964 ms` | `1,177 ms` | `384 ms` | **`-94.5%`** |

> **Ghi chú về `Max` (`1,177 ms` vs `384 ms`)**: Endpoint `POST /api/v1/documents/{documentId}/summaries` ở chế độ đồng bộ phụ thuộc trực tiếp vào thời gian phản hồi mạng từ Google Gemini API bên ngoài (dao động `~1.1s` khi gọi thực tế hoặc `~40ms` khi tóm tắt tài liệu ngắn / job). Toàn bộ thời gian xử lý nội bộ của backend trên endpoint này đã giảm xuống mức vài chục mili-giây.

### 2.2. Tiến trình Cải thiện qua Từng Commit

| Giai đoạn / Commit | Pass Rate | Tổng Run (`ms`) | Tổng HTTP (`ms`) | `Avg` (`ms`) | `p50` (`ms`) | `p90` (`ms`) | `p95` (`ms`) | `p99` (`ms`) | `Max` (`ms`) |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Baseline (`61aed2a`)** | `114/114` | `22,560` | `13,196` | `115.8` | `43.0` | `88.5` | `141.5` | `362.1` | `6,964` |
| **Commit 1 (`0429d8e`)** — Offload SMTP | `114/114` | `16,743` | `7,675` | `67.3` | `40.0` | `118.7` | `198.6` | `294.5` | `1,358` |
| **Commit 2 (`bced6d4`)** — Shared Pools & SQL Echo | `114/114` | `15,481` | `6,246` | `54.8` | `35.0` | `65.4` | `119.0` | `396.8` | `1,188` |
| **Commit 3 (`3d64fb1`)** — Redis Auth Cache | `114/114` | `14,936` | `5,559` | `48.8` | `29.0` | `55.1` | `110.0` | `382.0` | `1,197` |
| **Commit 4 (`a0dce94`)** — Batch Progress N+1 | `114/114` | `14,476` | `5,034` | `44.2` | `26.0` | `48.4` | `63.4` | `344.5` | `1,095` |
| **Commit 5 (`6f6aeb3`)** — Thread Offload Argon2/MinIO | `114/114` | `14,396` | `5,109` | `44.8` | `26.5` | `49.7` | `79.8` | `301.8` | `1,110` |
| **Commit 6 (`a5f6e89`)** — Domain Query & Vector Defer | `114/114` | `14,407` | `5,172` | `45.4` | `27.0` | `47.0` | `83.5` | `259.1` | `1,281` |
| **Commit 7 (`0b5f599`)** — DB Indexes & GZip (Cold) | `114/114` | `14,731` | `5,148` | `45.2` | `28.0` | `47.8` | `55.7` | `298.4` | `1,177` |
| **Final (`a070950`)** — Warm Container | `114/114` | `13,130` | `3,995` | `35.0` | `28.0` | `48.4` | `69.1` | `173.2` | `384` |

---

## 3. So sánh Trước / Sau trên các Endpoint Chậm nhất

Bảng dưới đây thống kê các endpoint chậm nhất ở mốc Baseline và kết quả đo lại sau khi hoàn tất chuỗi tối ưu:

| Hạng (Baseline) | Endpoint | Baseline (`ms`) | Sau tối ưu — Cold (`ms`) | Sau tối ưu — Warm (`ms`) | Cải thiện (Cold / Warm) | Nguyên nhân chính được xử lý |
| :---: | :--- | ---: | ---: | ---: | ---: | :--- |
| 1 | `POST /api/v1/auth/password-reset/request` | `6,964` | `27` | `31` | **`-99.6%` / `-99.6%`** | Đẩy kết nối SMTP đồng bộ sang background thread pool thay vì chặn HTTP response |
| 2 | `POST /api/v1/auth/google/callback` | `382` | `301` | `384` | `-21.2%` / `0%` | Tái sử dụng `httpx.AsyncClient` dùng chung (phần trễ còn lại là RTT tới `oauth2.googleapis.com`) |
| 3 | `POST /api/v1/auth/register` | `229` | `281` | `121` | `+22.7%`* / **`-47.2%`** | Bỏ reload `User`, tắt SQL stdout echo, offload Argon2id sang worker thread (*Cold chịu chi phí khởi tạo kết nối đầu tiên) |
| 4 | `GET /api/v1/progress/dashboard` | `170` | `36` | `43` (Final) | **`-78.8%` / `-74.7%`** | Gom chuỗi truy vấn N+1 (`7N + 4` queries) thành 5 truy vấn SQL batch + bulk upsert `ON CONFLICT` |
| 5 | `GET /api/v1/progress/courses` | `162` | `30` | `35` | **`-81.5%` / `-78.4%`** | Batch tải assignments/exams/study-plan counts cho toàn bộ học phần + bulk upsert |
| 6 | `POST /api/v1/progress/recalculate` | `150` | `30` | `30` | **`-80.0%` / `-80.0%`** | Loại bỏ vòng lặp tính toán & `SELECT`/`INSERT` từng học phần |
| 7 | `GET /health/ready` | `137` | `11` | `< 25` | **`-92.0%`** | Chạy song song 3 probe (DB, Redis, MinIO) bằng `asyncio.gather` trên shared client pools |
| 8 | `POST /api/v1/study-plans/generate` | `131` | `57` | `66` | **`-56.5%` / `-49.6%`** | Bỏ vòng lặp N+1 `session.refresh(item)`, bỏ `COUNT(*)` thừa và không reload lại plan sau insert |
| 9 | `POST /api/v1/auth/login` (Admin) | `126` | `115` | `112` | **`-8.7%` / `-11.1%`** | Index hàm `LOWER(email)`, tắt SQL echo, offload Argon2id `verify_password` sang thread |
| 10 | `POST /api/v1/auth/login` (Student) | `118` | `95` | `96` | **`-19.5%` / `-18.6%`** | Index hàm `LOWER(email)`, tắt SQL echo, offload Argon2id `verify_password` sang thread |
| 11 | `POST /api/v1/practice/attempts/{id}/submit` | `114` | `50` | `75` | **`-56.1%` / `-34.2%`** | Truyền `preloaded_attempt` sang `GradingService`, thay vòng lặp xóa từng kết quả bằng bulk `DELETE` |
| 12 | `GET /api/v1/admin/system/overview` | `90` | `33` | `16` | **`-63.3%` / `-82.2%`** | Gộp đếm `users` (1 query `FILTER`) và `documents` (bỏ 2 truy vấn `GROUP BY` không dùng) + Redis auth cache |
| 13 | `POST /api/v1/chat/conversations/{id}/messages` | `85` | `41` | `50` | **`-51.8%` / `-41.2%`** | Gộp kiểm tra quyền sở hữu hội thoại vào `JOIN` trực tiếp trong `get_messages` (1 query thay vì 3) |
| 14 | `PATCH /api/v1/chat/conversations/{id}` | `81` | `41` | `45` | **`-49.4%` / `-44.4%`** | Redis auth cache + composite index `(user_id, updated_at DESC)` |
| 15 | `POST /api/v1/schedules` | `78` | `27` | `31` | **`-65.4%` / `-60.3%`** | Tắt SQL stdout echo trên bulk session insert + Redis auth cache |
| 16 | `PATCH /api/v1/admin/users/{userId}/status` | `77` | `51` | `59` | **`-33.8%` / `-23.4%`** | Dùng `joinedload(User.profile)` 1:1 thay vì `selectinload` + đồng bộ vô hiệu hóa cache |
| 17 | `PATCH /api/v1/admin/quotas/{planCode}` | `75` | `37` | `54` | **`-50.7%` / `-28.0%`** | Tái sử dụng shared Redis connection pool thay vì tạo/đóng TCP connection mỗi request |
| 18 | `POST /api/v1/study-plans` | `70` | `39` | `< 30` | **`-44.3%` / `> -57%`** | Gán `set_committed_value(plan, "items", [])` và bỏ 3 truy vấn reload thừa sau `INSERT` |
| 19 | `DELETE /api/v1/study-plans/{planId}` | `65` | `28` | `< 30` | **`-56.9%` / `> -53%`** | Tắt SQL echo + Redis auth cache |
| 20 | `POST /api/v1/documents/{documentId}/tags` | `64` | `40` | `49` | **`-37.5%` / `-23.4%`** | Đếm trực tiếp trên `(user_id, tag_id)` với index mới thay vì `OUTER JOIN` toàn bộ tag của user |
| 21 | `GET /api/v1/chat/conversations/{id}` | `61` | `22` | `30` | **`-63.9%` / `-50.8%`** | Tái sử dụng `conv.messages` đã eager-load sẵn thay vì gọi lại `get_messages` (1 query thay vì 4) |
| 22 | `POST /api/v1/question-banks/generate` | `58` | `30` | `47` | **`-48.3%` / `-19.0%`** | `defer(DocumentChunk.embedding)` để không truyền mảng vector 768 chiều từ PostgreSQL lên Python |
| 23 | `GET /api/v1/study-plans` | `57` | `29` | `35` | **`-49.1%` / `-38.6%`** | Redis auth cache + tắt SQL echo |
| 24 | `DELETE /api/v1/courses/{courseId}` | `57` | `37` | `19` (Final) | **`-35.1%` / `-66.7%`** | Index `idx_study_plan_items_course_status` giúp `ON DELETE SET NULL` không phải quét tuần tự bảng `study_plan_items` |
| — | `GET /api/v1/admin/ai/logs` *(đỉnh phụ `193 ms` ở opt6)* | `54` (`193` khi bảng lớn dần) | `< 31` | `< 30` | **`> -84%` so với khi bảng phình** | Thêm index `(created_at DESC, request_status)` & `(request_status, created_at DESC)` + nén `GZipMiddleware` |

---

## 4. Chi tiết Kỹ thuật Từng Hạng mục Đã Thực hiện

### 4.1. Commit 1 (`0429d8e`) — Xử lý Bất đồng bộ Gửi Email Đặt lại Mật khẩu
- **Vấn đề**: `POST /api/v1/auth/password-reset/request` gọi trực tiếp `smtplib.SMTP` đồng bộ ngay trong coroutine xử lý request (`timeout=10.0s`), khiến event loop và client bị treo gần `7 giây` (`6,964 ms`) khi kết nối/handshake tới SMTP server.
- **Giải pháp**:
  - Bổ sung bounded `ThreadPoolExecutor(max_workers=4)` và hàm `enqueue_email()` / `shutdown_email_executor()` trong `backend/app/services/email_service.py`.
  - Cập nhật `backend/app/api/v1/auth.py` để đẩy tác vụ gửi email sang background worker thread ngay sau khi token khôi phục đã được lưu an toàn vào PostgreSQL, và đóng pool gọn gàng trong `backend/app/core/lifespan.py`.
- **Kết quả**: Độ trễ `POST /api/v1/auth/password-reset/request` giảm từ **`6,964 ms` xuống `24–31 ms` (`-99.6%`)**.

### 4.2. Commit 2 (`bced6d4`) — Shared Connection Pools (Redis, MinIO, HTTPX), Song song hóa Readiness Probe & Tắt SQL Echo Mặc định
- **Vấn đề**:
  1. `AIQuotaService`, `AuthService` (login rate limiter) và `/health/ready` khởi tạo rồi đóng một kết nối Redis mới trên **mỗi request**.
  2. `/health/ready` tạo mới `Minio(...)` client mỗi lần gọi và kiểm tra tuần tự DB -> Redis -> MinIO trên main event loop.
  3. `AuthService.exchange_google_oauth_code` khởi tạo mới `httpx.AsyncClient` mỗi lần xác thực OAuth.
  4. `backend/app/core/database.py` cấu hình `echo=settings.debug` khiến mọi câu lệnh SQL (kể cả vector 768 chiều) bị format và ghi ra `stdout` của Docker container ở môi trường `DEBUG=true`, đồng thời `pool_size=5` khá hẹp.
- **Giải pháp**:
  - Tạo module `backend/app/clients/redis_client.py` quản lý singleton `redis.asyncio.Redis` với `ConnectionPool(max_connections=50)` dùng chung toàn ứng dụng (vẫn giữ nguyên cơ chế **fail-closed** của `AIQuotaService` khi Redis sự cố).
  - Tái sử dụng singleton `get_storage_client()` cho MinIO, chạy song song 3 kiểm tra DB + Redis + MinIO bằng `asyncio.gather` (bọc MinIO sync check trong `asyncio.to_thread`) tại `backend/app/api/health.py`.
  - Quản lý shared `httpx.AsyncClient` cho Google OAuth và dọn tài nguyên tập trung tại `backend/app/core/lifespan.py`.
  - Tách cờ `SQL_ECHO: bool = False` độc lập với `DEBUG` trong `backend/app/core/config.py` (cập nhật `.env.example`) và nâng `pool_size=10, max_overflow=20, pool_recycle=1800` trong `backend/app/core/database.py`.
- **Kết quả**: `/health/ready` giảm từ **`137 ms` xuống `10–23 ms` (`-92%`)**; tổng thời gian phản hồi HTTP toàn bộ suite giảm thêm `1,429 ms`.

### 4.3. Commit 3 (`3d64fb1`) — Redis Auth User Cache & Tối ưu Truy vấn `UserRepository`
- **Vấn đề**: Mọi API có xác thực (`get_current_user` trong `backend/app/core/security.py`) đều thực thi 3 câu lệnh SQL tới PostgreSQL (`SELECT users` + `selectinload(profile)` + `selectinload(roles)`) trên **từng request**, chiếm chi phí lặp lại trên hơn 95/114 endpoints. Ngoài ra, các hàm tạo/cập nhật user luôn reload lại toàn bộ entity sau `flush()`.
- **Giải pháp**:
  - Xây dựng `backend/app/core/auth_cache.py` lưu cache `UserDTO` đã xác thực trong Redis dưới namespace `auth:user:{user_id}` với `TTL = 60s` (Redis chỉ đóng vai trò read-through cache, tự động fallback an toàn về PostgreSQL nếu cache miss hoặc Redis lỗi).
  - Chủ động vô hiệu hóa cache (`invalidate_cached_auth_user`) ngay tại mọi điểm thay đổi trạng thái tài khoản, hồ sơ, quyền hoặc gói cước (`UserRepository.update_last_login`, `upsert_profile`, `assign_role`, `update_user_status`, `update_current_plan` và `PaymentRepository`).
  - Chuyển quan hệ 1:1 `User.profile` sang `joinedload(User.profile)` và dùng `set_committed_value` để bỏ các truy vấn reload thừa khi tạo mới tài khoản.
- **Kết quả**: Giảm `2–3` truy vấn SQL trên mọi request có JWT; trung vị `p50` toàn hệ thống giảm từ `35.0 ms` xuống `29.0 ms`, `p90` giảm từ `65.4 ms` xuống `55.1 ms`.

### 4.4. Commit 4 (`a0dce94`) — Triệt tiêu Truy vấn N+1 trên Tiến độ Học tập & Dashboard
- **Vấn đề**: `ProgressService.get_dashboard`, `list_course_progress` và `recalculate_all_progress` lặp tuần tự qua từng học phần `N` và trong mỗi vòng lặp thực hiện tới `7` truy vấn riêng lẻ (tổng cộng **`7N + 4` câu lệnh SQL** cho một request dashboard).
- **Giải pháp**:
  - Bổ sung các phương thức truy vấn gom lô (batched SQL) giữ nguyên cô lập tenant `user_id`:
    - `CourseRepository.list_all_by_user` (bỏ `COUNT(*)` thừa khi không phân trang).
    - `AssignmentRepository.list_by_courses` (1 câu `SELECT ... WHERE course_id IN (...)`).
    - `StudyPlanRepository.get_item_counts_by_courses` (1 câu `GROUP BY course_id` kết hợp `COUNT(*) FILTER (WHERE status = 'completed')`).
    - `ExamRepository.list_upcoming_by_courses` (1 câu `SELECT` không kèm `COUNT(*)`).
    - `ProgressRepository.bulk_upsert_course_progress` (1 câu multi-row `INSERT INTO course_progress ... ON CONFLICT (user_id, course_id) DO UPDATE RETURNING`).
  - Tái cấu trúc `ProgressService` để tính toán toàn bộ học phần và danh sách deadline khẩn cấp trong **5 câu lệnh SQL hằng số (`O(1)` số truy vấn theo `N`)**.
- **Kết quả**:
  - `GET /api/v1/progress/courses`: **`162 ms -> 30 ms` (`-81.5%`)**
  - `POST /api/v1/progress/recalculate`: **`150 ms -> 30 ms` (`-80.0%`)**
  - `GET /api/v1/progress/dashboard`: **`170 ms -> 36–43 ms` (`-74.7%` đến `-78.8%`)**
  - `p95` toàn bộ suite giảm sâu từ `110.0 ms` xuống `63.4 ms`.

### 4.5. Commit 5 (`6f6aeb3`) — Offload Tác vụ Chặn Event Loop (Argon2id, MinIO Sync SDK, Trích xuất Văn bản)
- **Vấn đề**:
  - `hash_password` và `verify_password` sử dụng thuật toán Argon2id tiêu tốn CPU & `64 MiB` RAM chạy trực tiếp trên asyncio event loop (kể cả việc tính sẵn `_DUMMY_PASSWORD_HASH` ngay lúc import module).
  - `DocumentService` gọi trực tiếp các hàm đồng bộ của MinIO SDK (`upload_file`, `download_file`, `delete_file`) và bộ trích xuất PDF/DOCX/chunking ngay trong `async def`, làm nghẽn các request đồng thời khác.
- **Giải pháp**:
  - Khởi tạo lười (lazy-init) `_get_dummy_password_hash()` và đưa toàn bộ lệnh gọi `hash_password` / `verify_password` vào `await asyncio.to_thread(...)` trong `backend/app/services/auth_service.py`.
  - Đưa các thao tác I/O đồng bộ với MinIO và trích xuất/chunk văn bản trong `backend/app/services/document_service.py` vào `await asyncio.to_thread(...)`.
- **Kết quả**: Giải phóng hoàn toàn main asyncio event loop khỏi các tác vụ CPU-bound/blocking I/O; `p99` giảm từ `344.5 ms` xuống `301.8 ms`.

### 4.6. Commit 6 (`a5f6e89`) — Tối ưu Truy vấn Miền Nghiệp vụ & Tránh Tải Thừa Cột Vector `pgvector`
- **Vấn đề & Giải pháp**:
  1. **Tránh tải vector `embedding(768)` khi chỉ cần văn bản**: Thêm `DocumentChunkRepository.get_text_chunks_by_document` sử dụng `defer(DocumentChunk.embedding)` cho `SummaryService` và `QuestionGenerationService`, tránh truyền và giải mã hàng trăm mảng 768 số thực từ PostgreSQL qua `asyncpg`.
  2. **Study Plans**: Bỏ vòng lặp N+1 `await self.session.refresh(item)` trong `StudyPlanRepository.add_items`; dùng `set_committed_value(plan, "items", [])` và `plan_exists` + câu lệnh đơn `UPDATE study_plan_items` trong `bulk_update_status` thay vì tải toàn bộ kế hoạch và danh sách mục học tập nhiều lần.
  3. **Practice & Grading**: Truyền `preloaded_attempt` từ `PracticeService.submit_attempt` sang `GradingService.grade_attempt` (tránh tải lại chuỗi 4 bảng `PracticeAttempt -> QuestionBank -> Questions -> Results`), thay vòng lặp xóa kết quả cũ bằng câu lệnh đơn `DELETE`, và bổ sung `PracticeRepository.get_bank_attempt_stats` + `QuestionRepository.bank_exists` để tính thống kê bằng **1 câu SQL aggregate** thay vì tải tới `1,000` lượt làm bài lên Python.
  4. **AI Chat**: Gộp kiểm tra quyền sở hữu hội thoại vào `INNER JOIN ai_conversations` ngay trong `ChatRepository.get_messages` (1 query thay vì 3) và tái sử dụng `conv.messages` đã eager-load trong `ChatService.get_conversation`.
  5. **Tags & Admin Overview**: Thêm `TagRepository.get_tag_document_count` (1 câu `COUNT` theo tag thay vì `OUTER JOIN` mọi tag của sinh viên), dùng `joinedload` / `contains_eager` cho `UserRepository.list_users`, và gộp các truy vấn đếm tổng quan hệ thống trong `UserRepository.get_user_counts` + `DocumentRepository.get_system_storage_totals` (giảm từ 8 xuống 5 câu SQL gọn nhẹ).
- **Kết quả**: `p99` giảm tiếp xuống `259.1 ms`; các endpoint `study-plans`, `practice/submit`, `chat/conversations`, `question-banks/generate` và `admin/system/overview` giảm từ `37%` đến `64%` độ trễ.

### 4.7. Commit 7 (`0b5f599`) & Polish (`a070950`) — Migration 12 Chỉ mục PostgreSQL & Nén HTTP `GZipMiddleware`
- **Vấn đề**: Schema baseline thiếu chỉ mục hàm `LOWER(email)` cho đăng nhập/đăng ký, thiếu chỉ mục khóa ngoại `(course_id, status)` trên `study_plan_items` (gây quét tuần tự khi tính tiến độ học phần hoặc xóa học phần), thiếu chỉ mục sắp xếp `(user_id, updated_at DESC)` cho hội thoại AI và thiếu chỉ mục thời gian/trạng thái trên `ai_usage_logs` (khiến `GET /api/v1/admin/ai/logs` mất tới `193 ms` khi bảng log tăng kích thước).
- **Giải pháp**:
  - Tạo migration thuận nghịch `backend/migrations/versions/0003_optimize_backend_indexes.py` bổ sung **12 chỉ mục B-tree composite & functional**:
    - `idx_users_email_lower ON users (LOWER(email))`
    - `idx_users_active_created ON users (is_active, created_at DESC)`
    - `idx_courses_user_status_created ON courses (user_id, status, created_at DESC)`
    - `idx_study_plan_items_course_status ON study_plan_items (course_id, status)`
    - `idx_ai_conversations_user_updated ON ai_conversations (user_id, updated_at DESC)`
    - `idx_documents_user_created ON documents (user_id, created_at DESC)`
    - `idx_document_tags_user_tag ON document_tags (user_id, tag_id)`
    - `idx_practice_attempts_user_bank_status ON practice_attempts (user_id, question_bank_id, status, created_at DESC)`
    - `idx_ai_usage_logs_created_status ON ai_usage_logs (created_at DESC, request_status)`
    - `idx_ai_usage_logs_status_created ON ai_usage_logs (request_status, created_at DESC)`
    - `idx_audit_security_events_severity_created ON audit_security_events (severity, created_at DESC)`
    - `idx_audit_security_events_type_created ON audit_security_events (event_type, created_at DESC)`
  - Bật `GZipMiddleware(minimum_size=1000)` trong `backend/app/main.py` để tự động nén các JSON payload danh sách/báo cáo lớn (`>= 1 KB`) khi client hỗ trợ `Accept-Encoding: gzip`.
  - Xử lý triệt để cảnh báo biến cục bộ `mypy` và directive `ruff` trong commit `a070950`.
- **Kết quả**: `GET /api/v1/admin/ai/logs` giảm từ `193 ms` xuống `< 31 ms`; `p95` giảm xuống **`55.7 ms`** (`-60.6%` so với Baseline).

---

## 5. Kết quả Kiểm chứng Tự động

Toàn bộ các bước kiểm chứng tiêu chuẩn của dự án đã được thực thi thực tế và xác nhận thành công:

1. **API Integration & Performance Benchmark (Newman)**:
   - `114 / 114` requests thực thi thành công (`0` lỗi).
   - `114 / 114` assertions pass (`0` lỗi) ở tất cả các mốc đo.
2. **Backend Unit & Integration Tests (`pytest`)**:
   - Lệnh chạy: `pytest -q` (từ `backend/`).
   - Kết quả: **`891 passed in 37.75s`**.
3. **Static Type Checking (`mypy`)**:
   - Lệnh chạy: `mypy .` (từ `backend/`).
   - Kết quả: **`Success: no issues found in 97 source files`**.
4. **Database Migration Reversibility (`alembic`)**:
   - Kiểm chứng cả hai chiều `alembic downgrade 0002_sepay_payment_status` và `alembic upgrade head` trên PostgreSQL 16 container, xác nhận đủ 12 chỉ mục trong `pg_indexes`.
5. **Linter (`ruff`)**:
   - Tất cả các file được tạo mới hoặc chỉnh sửa trong nhánh `optimize/backend` không phát sinh bất kỳ lỗi `ruff` nào (toàn repo còn 3 cảnh báo nhỏ tồn tại sẵn từ mã gốc ở các file không liên quan: `summary_service.py:351`, `downgrade_task.py:29`, `reminder_tasks.py:33`, được giữ nguyên theo nguyên tắc không sửa code ngoài phạm vi).

---

## 6. Những Hạng mục Chưa làm / Giới hạn Hiện tại & Đề xuất Tiếp theo

1. **Độ trễ mạng ngoại vi tới Google Gemini API & Google OAuth2 (`~300 ms – 1,200 ms`)**:
   - Các lệnh gọi trực tiếp ra Internet tới Google Gemini (`POST /documents/{id}/summaries` chế độ đồng bộ, `POST /chat/conversations/{id}/messages`, `POST /study-plans/generate`, `POST /question-banks/generate`) và `oauth2.googleapis.com` (`POST /auth/google/callback`) bị chi phối bởi thời gian sinh token của mô hình LLM và RTT mạng ngoại vi.
   - *Chưa làm do ràng buộc giữ nguyên hợp đồng API*: Không chuyển các endpoint đang trả kết quả đồng bộ `200`/`201` sang cơ chế trả `202 Accepted` + `job_id` hoặc Server-Sent Events (SSE) streaming. Khi nâng cấp phiên bản API tiếp theo, nên ưu tiên SSE streaming cho Chat/Summaries và Celery async job mặc định cho sinh ngân hàng câu hỏi / kế hoạch học tập.
2. **Chi phí CPU cố hữu của Argon2id (`~80 – 100 ms` mỗi lần đăng ký/đăng nhập)**:
   - Theo yêu cầu bảo mật của dự án, mật khẩu bắt buộc băm bằng Argon2id (`memory_cost = 64 MiB`). Dù đã được offload sang `asyncio.to_thread` để không chặn event loop, bản thân một request `/auth/login` hoặc `/auth/register` vẫn cần `~80–100 ms` CPU để hoàn tất phép băm chống brute-force. Không giảm thông số Argon2id để tránh hạ mức an toàn bảo mật.
3. **Chuyển đổi tác vụ gửi Email sang Celery Task bền vững**:
   - Hiện tại `POST /auth/password-reset/request` đã đẩy tác vụ SMTP sang background `ThreadPoolExecutor` trong tiến trình web để giữ tương thích hoàn toàn với luồng phát triển hiện hữu mà không thay đổi giao diện hàng đợi. Ở môi trường production tải cao, nên chuyển sang Celery task có retry bền vững qua Redis broker để tránh mất email nếu container web khởi động lại đúng lúc đang gửi.
4. **Mở rộng đa tiến trình (Multi-worker) & Connection Multiplexing khi tải lớn**:
   - Cấu hình Docker hiện chạy 1 tiến trình Uvicorn phục vụ phát triển/kiểm thử. Khi triển khai production nhiều vCPU, nên chạy Gunicorn + `UvicornWorker` (2–4 workers) kết hợp **PgBouncer** phía trước PostgreSQL và bảng tổng hợp định kỳ (materialized rollup) cho `ai_usage_logs` khi số bản ghi vượt hàng triệu dòng.
