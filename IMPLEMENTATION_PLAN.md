# KẾ HOẠCH TRIỂN KHAI CHI TIẾT (IMPLEMENTATION PLAN) — EDUSENSE
> **Căn cứ**: Tài liệu *Đặc tả Yêu cầu Hệ thống & Kiến trúc Kỹ thuật – EduSense* (6 trang) đối chiếu với mã nguồn thực tế (`backend/`, `frontend/`) và chuỗi Alembic Migrations (`0001` – `0008`).  
> **Nguyên tắc**: Tái sử dụng tối đa kiến trúc và mã nguồn hiện có (`FastAPI + PostgreSQL/pgvector + Celery/Redis + MinIO` ở Backend; `React 19 + TypeScript + Tailwind CSS v4 + React Query` ở Frontend), tuân thủ nghiêm ngặt các bất biến kiến trúc trong `AGENTS.md` và `docs/DECISIONS.md`.

---

## PHẦN 1: BÁO CÁO ĐỐI CHIẾU HIỆN TRẠNG (GAP ANALYSIS)

### 1.1. Lưu ý Quan trọng về Hiện trạng Công nghệ & Tài liệu
1. **Frontend Stack thực tế**: Mặc dù `AGENTS.md §2` ghi định hướng Vue 3, toàn bộ mã nguồn thực tế trong `frontend/` (`package.json`, `src/App.tsx`, `src/features/*`) đã được xây dựng hoàn chỉnh bằng **React 19 (`^19.0.1`) + TypeScript (`.tsx`) + Vite 8 + Tailwind CSS v4 + React Router v7 + TanStack React Query v5 + Zustand v5**. Theo nguyên tắc *"Ưu tiên tái sử dụng kiến trúc và code hiện tại, không xây dựng lại những chức năng đã có"*, toàn bộ các task Frontend sẽ mở rộng trực tiếp trên các component `.tsx` hiện hữu.
2. **Schema SQL tài liệu vs. Alembic Migrations**: File `docs/project-documents/EduSense_PostgreSQL_Schema_Revised.sql` đang dừng ở 38 bảng baseline (`0001_initial_baseline.py`), trong khi Database thực tế đã tiến tới migration `0008_add_pptx_file_type.py` (đã có `course_summaries`, `attempt_files`, `short_answer`, `taxonomy_level`). Mọi thay đổi schema mới sẽ được thực hiện qua Alembic migration mới (`0009+`) có hỗ trợ `downgrade()` đầy đủ.

---

### 1.2. Bảng Đối chiếu Chi tiết theo 6 Phân hệ trong Đặc tả Mới

| Phân hệ | Yêu cầu trong Đặc tả mới | Hiện trạng Code & DB | Trạng thái | Tệp / Bảng bị ảnh hưởng chính |
| :--- | :--- | :--- | :---: | :--- |
| **1. Quản lý Tài liệu, Phân chia Chương & Syllabus** | **1.1.** Phân loại tài liệu tải lên (Bài giảng từng buổi vs Giáo trình tổng hợp 1 file vs Đề cương/Syllabus). | Bảng `documents` và `POST /documents/upload` chỉ lưu `file`, `title`, `course_id`, `file_type` (MIME). Chưa có trường phân loại vai trò tài liệu (`document_role`). | ❌ **Chưa hoàn thành** | `documents` table, `document_repo.py`, `document_service.py`, `documents.py`, `DocumentsPage.tsx`, `CourseDetailPage.tsx` |
| | **1.1.** Tự động tách chương: (TH1) 1–1 theo từng file bài giảng; (TH2) 1 file giáo trình tổng hợp dùng AI phân tích mục lục (TOC) + đề mục cấp cao kèm chỉ mục trang/đoạn văn bản. | Hiện tại `course_summaries.chapters` chỉ là mảng JSONB sinh từ 50 chunks đầu tiên khi gọi thủ công `POST /courses/{id}/summary`. Chưa có bảng chương độc lập (`course_chapters`), chưa có `chapter_id` UUID, chưa lưu chỉ mục trang/đoạn (`start_page`, `end_page`, `start_chunk_index`, `end_chunk_index`), chưa có nhánh tách 1–1 vs TOC AI. | ❌ **Chưa hoàn thành** | Migration mới `course_chapters`, `document_chunks`, `course_summary_service.py`, `document_tasks.py` |
| | **1.2.** Vai trò Syllabus (CLOs) & Non-blocking Fallback (Content-Driven Mode): Không chặn AI khi thiếu Syllabus; trích xuất khái niệm/định nghĩa/chủ đề ngầm; hiển thị banner trạng thái; tải bổ sung Syllabus sau không ghi đè cấu trúc chương đã tạo. | Chưa lưu cấu trúc CLOs của Syllabus. `course_summary_repo.upsert_summary` hiện ghi đè toàn bộ `chapters` khi chạy lại. Giao diện `CourseDetailPage.tsx` chưa có banner *"Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"*. | ❌ **Chưa hoàn thành** | `courses` / `course_summaries` table, `course_summary_service.py`, `course_summary_repo.py`, `CourseDetailPage.tsx` |
| **2. Nghiệp vụ Sinh đề & Bài tập (2 Chế độ)** | **Chế độ 1 (Tự định nghĩa 4 bước)**: B1 Chọn môn -> B2 Chọn tài liệu nguồn (mặc định tick hết) -> B3 Lọc chương tự động theo tài liệu đã chọn -> B4 Nhập số lượng cụ thể cho 3 dạng (`Trắc nghiệm`, `Câu hỏi ngắn`, `Tự luận`) + Độ khó (`Dễ / Trung bình / Khó`). | Backend `POST /question-banks/generate` chỉ nhận **1 `document_id`**, 1 tổng số câu (`num_questions`), 1 loại câu hỏi (`multiple_choice \| essay \| mixed` — đang bỏ sót `short_answer` ở hàm này). Frontend `PracticePage.tsx` chỉ có `<select>` chọn 1 tài liệu và 1 ô tổng số câu. | 🔧 **Cần chỉnh sửa lớn** | `question_banks.py`, `question_generation_service.py`, `PracticePage.tsx`, `CourseDetailPage.tsx`, `types/questionBanks.ts` |
| | **Chế độ 2 (Theo Barem hệ thống)**: Chọn môn -> Chọn cấu trúc (`Bài tập chương`, `Giữa kỳ`, `Cuối kỳ`) -> Nếu Bài tập chương thì hiện danh sách chương (click lấy toàn bộ nội dung chương), nếu Giữa/Cuối kỳ thì ẩn hoàn toàn chọn chương -> Tự áp dụng ma trận đề chuẩn. | **Đã có nền tảng tốt**: `PRESET_CONFIGS` trong `question_generation_service.py` đã có đủ 3 cấu hình (`chapter_review`, `midterm`, `final`) với 3 loại câu hỏi & ma trận nhận thức; `PracticePage.tsx` đã tự ẩn ô chọn chương khi chọn Giữa/Cuối kỳ. Cần thêm hậu kiểm tỷ lệ câu hỏi/chương ở Backend và đồng bộ modal lên `CourseDetailPage.tsx`. | ✅ **Đã có cơ bản / Cần tinh chỉnh** | `question_generation_service.py`, `PracticePage.tsx`, `CourseDetailPage.tsx` |
| | Hỗ trợ loại câu hỏi `short_answer` (Câu hỏi ngắn) xuyên suốt DB, sinh đề, chấm điểm, giao diện làm bài. | DB (`0004`), `grading_service.py` (exact match + AI semantic grading) và `PracticeAttemptPage.tsx` **đã hoàn thành**. Chỉ còn thiếu cho phép `"short_answer"` trong `generate_questions_from_document` và `add_question`. | 🔧 **Cần chỉnh sửa nhỏ** | `question_generation_service.py` |
| **3. Kiến trúc Ngân hàng Câu hỏi (Question Bank)** | Bảng vật lý tập trung đánh composite index theo `(course_id, chapter_id, question_type)` (hỗ trợ phân vùng theo `course_id`). | Bảng `questions` hiện chỉ có `question_bank_id` và `chapter_index`, **chưa có cột `course_id` và `chapter_id`**, chưa có composite index `(course_id, chapter_id, question_type)`. | ❌ **Chưa hoàn thành** | Migration mới trên bảng `questions`, `question_repo.py` |
| | Hiển thị UI/API theo từng môn học gồm **3 tab rõ ràng**: `Trắc nghiệm`, `Câu hỏi ngắn`, `Tự luận`. | API `GET /question-banks` hiện trả theo danh sách bộ đề (`QuestionBank`), chưa có API & UI xem ngân hàng câu hỏi tập trung của môn học theo 3 tab loại câu hỏi. | ❌ **Chưa hoàn thành** | `question_banks.py`, `question_repo.py`, `CourseDetailPage.tsx`, `PracticePage.tsx` |
| | Tự động làm giàu dữ liệu: Mọi câu hỏi hợp lệ do AI sinh ra đều lưu ngược vào ngân hàng kèm metadata (`course_id`, `chapter_id`, `question_type`, `difficulty`) để tái sử dụng. | Đã lưu vào `questions` và có `consolidate_course_questions_task` (chạy mỗi 10 lần sinh đề để clone sang bank mới), nhưng chưa gắn trực tiếp `course_id`, `chapter_id` ngay khi sinh để truy vấn/tái sử dụng tức thì. | 🔧 **Cần chỉnh sửa** | `question_generation_service.py`, `question_repo.py`, `question_tasks.py` |
| **4. Tích hợp `notebooklm-py` làm AI Provider Dự phòng cho RAG Chatbot** | **4.1.** `ChatProviderInterface` đóng gói `PrimaryRAGProvider` (ưu tiên 1) và `NotebookLMFallbackProvider` (`notebooklm-py`), tự động failover khi gặp `429 RateLimitError`, `ResourceExhausted`, `502`, `503`, `TimeoutError`. | Chưa cài `notebooklm-py`, chưa có `ChatProviderInterface` và `NotebookLMFallbackProvider`. `ChatService._send_rag_message` đang gọi trực tiếp `GeminiAdapter`. Đã có `CircuitBreaker` tại `app/providers/circuit_breaker.py`. | ❌ **Chưa hoàn thành** | `requirements.txt`, `app/providers/chat_provider.py`, `app/providers/notebooklm_provider.py`, `chat_service.py` |
| | **4.2.** Đồng bộ tài liệu 1–1 theo `course_id`: Bảng `course_notebook_mappings` (`course_id`, `notebook_id`, `sync_status`, `last_synced_at`) + Background Worker tự động đồng bộ khi upload/update/delete tài liệu. | Chưa có bảng `course_notebook_mappings` và chưa có Celery task đồng bộ tài liệu lên NotebookLM. | ❌ **Chưa hoàn thành** | Migration mới `course_notebook_mappings`, `notebook_sync_repo.py`, `document_tasks.py`, `document_service.py`, `course_service.py` |
| | **4.3.** Context Injection (3–5 lượt hội thoại gần nhất) & Response Normalizer (`content`, `citations`, `provider: "notebooklm_fallback"`). | `_send_rag_message` trong `chat_service.py` hiện chỉ gửi câu hỏi đơn lẻ (chưa đính kèm 3–5 lượt chat gần nhất). `MessageData` trong `chat.py` và `types/chat.ts` chưa trả `citations` và `provider` về Frontend. | ❌ **Chưa hoàn thành** | `chat_service.py`, `app/providers/response_normalizer.py`, `chat.py`, `ChatPage.tsx`, `types/chat.ts` |
| | **4.4.** Phân quyền Middleware (`user_id` vs `course_id`), cô lập `notebook_id` 1–1 phía Server, mã hóa Session/Cookies của `notebooklm-py` trong biến môi trường/Secret Manager. | Đã có kiểm tra ownership `(course_id, user_id)` trong `CourseRepository`. Chưa có module mã hóa/giải mã Fernet cho session/cookies `notebooklm-py` và bộ lọc redact cookie trong `usage_logger.py`. | ❌ **Chưa hoàn thành** | `config.py`, `app/providers/notebooklm_provider.py`, `usage_logger.py` |
| | **4.5.** `GlobalChatExceptionHandler` xử lý Graceful Degradation cho 3 kịch bản lỗi ở lớp dự phòng (Hết quota -> Circuit Breaker 3–5p; Hết hạn cookie -> Alert Admin; Chưa đồng bộ xong -> Đẩy ưu tiên đầu hàng đợi Worker). | `chat.py` đang trả mã lỗi HTTP 429/502/503/504 thô; Frontend `ChatPage.tsx` chỉ hiện toast lỗi đỏ. Chưa có `GlobalChatExceptionHandler`, chưa gửi Alert Admin khi hết hạn cookie, chưa đẩy ưu tiên sync task. | ❌ **Chưa hoàn thành** | `app/core/errors.py`, `chat.py`, `chat_service.py`, `ChatPage.tsx` |
| **5. Chiến lược Dự phòng Tổng thể khi Cạn kiệt Token / Quota** | **5.1.** Question Bank Fallback: Khi AI sinh đề lỗi hết token/quota, tự động bắt ngoại lệ và truy vấn từ `question_bank` theo bộ lọc (`course_id`, `chapter_id`, `question_type`, `difficulty`) để lắp ghép thành đề kèm thông báo nhẹ nhàng. | Hiện tại `question_generation_service.py` văng thẳng lỗi 429/503 ra router, chưa fallback sang truy vấn câu hỏi có sẵn trong DB. | ❌ **Chưa hoàn thành** | `question_generation_service.py`, `question_repo.py`, `question_banks.py`, `PracticePage.tsx`, `CourseDetailPage.tsx` |
| | **5.2.** Lưu cứng bản tóm tắt (Zero-Token Caching): Gọi AI 1 lần duy nhất ngay sau khi tải tài liệu lên và lưu DB; mọi lượt xem tóm tắt môn học & chi tiết chương về sau đọc từ DB tốn 0 token. | Đã lưu cache `course_summaries` trong DB (đọc lại tốn 0 token), nhưng **chưa tự động chạy ngay sau khi upload tài liệu** (`ingest_document_task` kết thúc ở `status="embedded"`) và chưa lưu cứng nội dung tóm tắt chi tiết từng chương (`course_chapters.detailed_summary`). | 🔧 **Cần chỉnh sửa** | `document_tasks.py`, `course_summary_service.py`, `summary_service.py` |
| | **5.3.** Xoay vòng API Key (Key Pool) & Hạ cấp Model tự động (chuỗi model dự phòng sang Flash/Lite khi chạm ngưỡng quota). | `config.py` chỉ nhận 1 `GEMINI_API_KEY` đơn lẻ. `_DEV_FALLBACK_MODELS` trong `gemini_adapter.py` chỉ chạy ở `development` và gán đè `self.model` trên singleton gây nguy cơ race condition. | ❌ **Chưa hoàn thành** | `config.py`, `app/providers/gemini_adapter.py`, `app/providers/key_pool.py` |
| | **5.4.** Giới hạn tần suất theo tài khoản (User Rate Limiting): Áp dụng hạn mức lượt sinh đề AI mới trong ngày cho từng tài khoản (không giới hạn lượt lấy đề từ ngân hàng có sẵn). | `AIQuotaService` hiện dùng chung 1 counter `quota:ai:{user_id}:{date}` cho mọi tính năng AI; chưa có hạn mức tách riêng cho lượt sinh đề AI mới trong ngày (`quota:ai:question_gen:{user_id}:{date}`). Lấy đề có sẵn hiện đã miễn phí (0 quota). | 🔧 **Cần chỉnh sửa** | `quota_service.py`, `config.py`, `question_generation_service.py` |
| **6. Thiết kế Giao diện & Trải nghiệm Người dùng (UI/UX) – Tóm tắt Môn học** | **6.1.** Trang Chi tiết môn học (Danh sách chương): Bỏ bố cục 2 cột, chuyển sang **Layout 1 cột xếp dọc (Full-width Stacked Cards)**; mỗi thẻ chương chỉ hiển thị Tiêu đề (`Chương [Số]: [Tên chương]`) + Đoạn giới thiệu ngắn gọn (2–3 câu). | `CourseDetailPage.tsx` (dòng 534) đang dùng lưới **2 cột** (`grid-cols-1 sm:grid-cols-2`) và hiển thị cả markdown dài lẫn danh sách `#topic` badges ngay trên thẻ. | 🔧 **Cần chỉnh sửa** | `CourseDetailPage.tsx` |
| | **6.2.** Trang Chi tiết chương & Điều hướng: Click vào thẻ chương điều hướng sang `/courses/:courseId/chapters/:chapterId` đọc nội dung tóm tắt chi tiết; Breadcrumb cố định ở đầu trang: `Trang chủ / Khóa học / Chi tiết môn học / Chương ___`. | Chưa có API `GET /courses/{course_id}/chapters/{chapter_id}`, chưa có route `/courses/:courseId/chapters/:chapterId`, chưa có `ChapterDetailPage.tsx`, thẻ chương chưa click được, và Breadcrumb trong `LearnerLayout.tsx` đang hardcode tĩnh, chưa sticky riêng. | ❌ **Chưa hoàn thành** | `courses.py`, `App.tsx`, `LearnerLayout.tsx`, `CourseDetailPage.tsx`, `ChapterDetailPage.tsx` (mới) |

---

## PHẦN 2: KIẾN TRÚC TÍCH HỢP & ĐẢM BẢO BẤT BIẾN (ARCHITECTURAL INVARIANTS)

Để triển khai đặc tả mới mà **không vi phạm** các nguyên tắc cốt lõi trong `AGENTS.md` và `docs/DECISIONS.md`, kế hoạch áp dụng các giải pháp thiết kế sau:

1. **Ranh giới Provider (`AGENTS.md §5` — Single AI Adapter Boundary)**:
   - Mọi lệnh gọi Google Gemini (bao gồm **Key Pool Rotation** và **Model Fallback Chain**) đều nằm gọn bên trong `backend/app/providers/gemini_adapter.py` và `backend/app/providers/key_pool.py`.
   - Mọi lệnh gọi `notebooklm-py` được đóng gói hoàn toàn trong `backend/app/providers/notebooklm_provider.py` thông qua giao diện `ChatProviderInterface` (`backend/app/providers/chat_provider.py`). Tuyệt đối không gọi `notebooklm-py` trực tiếp từ `routers/`, `services/` hay `worker/tasks/`.
   - **Question Bank Fallback** (truy vấn DB khi AI hết quota) được đặt tại `QuestionGenerationService` (tầng `services/` gọi `QuestionRepository`), tuân thủ bất biến *"Only the repository layer touches PostgreSQL"* (không để `providers/` gọi `repositories/`).
2. **Bảo toàn `GroundingChecker` & Citations (`AGENTS.md §5` & `.agents/rules/ai-rag.md`)**:
   - Trong `ChatService._send_rag_message`, bước truy vấn `RetrievalService.retrieve_context()` trên pgvector (đã lọc theo `user_id` và `course_id`) luôn chạy trước.
   - Khi `PrimaryRAGProvider` gặp lỗi hạn mức/hạ tầng và chuyển sang `NotebookLMFallbackProvider`, phản hồi từ NotebookLM sẽ đi qua `ResponseNormalizer` và tiếp tục được kiểm chứng qua `GroundingChecker.verify_and_ground(normalized_text, retrieved_chunks)` để ánh xạ trích dẫn về đúng `document_chunks` của học viên và trả `citations` + `provider: "notebooklm_fallback"` về giao diện.
3. **Bảo toàn Quota Redis & Không trừ Quota oan (`DECISION-CONFIRMED-05`)**:
   - **Zero-Token Caching**: Kiểm tra bản tóm tắt chương/môn học trong PostgreSQL **TRƯỚC** khi vào block `async with self.quota_service.reserve(...)`. Đọc từ DB tiêu tốn đúng **0 token và 0 lượt quota**.
   - **Question Bank Fallback**: Đặt khối `try ... except (QuotaExceededError, GeminiAdapterError)` **bọc bên ngoài** khối `async with self.quota_service.reserve(...)`. Khi Gemini hết quota hoặc lỗi hạ tầng, context manager `reserve()` tự động thực thi `REFUND_LUA_SCRIPT` hoàn lại lượt quota trên Redis trước khi tầng Service lấy câu hỏi có sẵn từ bảng `questions` trả về cho học viên.
4. **Tương thích ngược (Backward Compatibility) cho Ngân hàng Câu hỏi**:
   - Giữ nguyên mối quan hệ `practice_attempts -> question_banks -> questions` để toàn bộ luồng Làm bài tập, Nộp file (`NR-04`) và Chấm điểm tự luận bất đồng bộ (`NR-02`) hiện tại hoạt động không gián đoạn.
   - Mở rộng bảng `questions` thêm các cột `course_id`, `chapter_id` và đánh Composite Index `idx_questions_course_chapter_type (course_id, chapter_id, question_type)`. Nhờ đó bảng `questions` vừa đóng vai trò bảng tập trung `question_bank` vật lý (phục vụ truy vấn 3 tab theo môn học và Question Bank Fallback cực nhanh), vừa giữ nguyên liên kết với các đề thi đã tạo.

---

## PHẦN 3: SƠ ĐỒ PHỤ THUỘC & THỨ TỰ TRIỂN KHAI (DEPENDENCY GRAPH)

```mermaid
flowchart TD
    P1["Phase 1: Database Schema & Migrations (0009)<br/>(course_chapters, course_notebook_mappings, questions composite index, syllabus metadata)"]
    P2["Phase 2: Quản lý Tài liệu, Phân tách Chương Tự động,<br/>Syllabus Fallback & Zero-Token Caching (Mục 1, 5.2, 6 API)"]
    P3["Phase 3: Hạ tầng Dự phòng AI: Key Pool, Model Fallback,<br/>User Rate Limiting & Question Bank 3-Tab / Sinh đề 2 Chế độ (Mục 2, 3, 5.1, 5.3, 5.4)"]
    P4["Phase 4: Tích hợp notebooklm-py Failover, Worker Đồng bộ<br/>& GlobalChatExceptionHandler cho RAG Chatbot (Mục 4)"]
    P5["Phase 5: Thiết kế & Chuyển đổi Giao diện Frontend (UI/UX)<br/>(Mục 1.2, 2, 3, 4.5, 5.1, 6.1, 6.2)"]
    P6["Phase 6: Kiểm thử Tích hợp, Kiểm toán Bảo mật & Nghiệm thu Toàn hệ thống"]

    P1 --> P2
    P1 --> P3
    P1 --> P4
    P2 --> P3
    P2 --> P5
    P3 --> P5
    P4 --> P5
    P3 --> P6
    P4 --> P6
    P5 --> P6
```

---

## PHẦN 4: KẾ HOẠCH TRIỂN KHAI CHI TIẾT THEO PHASE & TASK

### PHASE 1: Nâng cấp Cơ sở dữ liệu & Models (Database Foundation)
- **Mục tiêu**: Chuẩn bị đầy đủ cấu trúc bảng, cột và chỉ mục (Composite Index) qua Alembic migration `0009` có khả năng rollback (`downgrade()`) an toàn, không làm mất dữ liệu hiện có.
- **Mức độ ưu tiên**: **P0 (Critical — Chặn tất cả các Phase sau)**
- **Phụ thuộc**: Không (Kế thừa migration `0008_add_pptx_file_type.py`).

#### Task 1.1: Thiết kế và tạo Alembic Migration `0009_chapters_question_bank_and_notebooklm_sync.py`
- **Agent phụ trách**: `backend-architect` (phối hợp `edusense-security-reviewer` rà soát constraint)
- **Ưu tiên**: P0
- **Chi tiết công việc**:
  1. **Bảng `documents`**:
     - Thêm cột `document_role VARCHAR(30) NOT NULL DEFAULT 'lecture'` với `CHECK (document_role IN ('lecture', 'textbook', 'syllabus', 'other'))`.
     - Thêm cột `notebook_source_id VARCHAR(255) NULL` và `notebook_sync_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'` (`CHECK (notebook_sync_status IN ('PENDING', 'SYNCED', 'FAILED'))`).
  2. **Bảng `courses`**:
     - Thêm cột `has_syllabus BOOLEAN NOT NULL DEFAULT FALSE`.
     - Thêm cột `syllabus_clos JSONB NOT NULL DEFAULT '[]'::jsonb` (lưu danh sách Chuẩn đầu ra / CLOs trích xuất từ Đề cương).
     - Thêm cột `reference_mode VARCHAR(30) NOT NULL DEFAULT 'content_driven'` (`CHECK (reference_mode IN ('syllabus', 'content_driven'))`).
  3. **Bảng mới `course_chapters`** (Lưu trữ chương độc lập phục vụ Mục 1, 3, 5.2, 6):
     - Các cột: `id UUID PK`, `course_id UUID NOT NULL FK -> courses(id) ON DELETE CASCADE`, `user_id UUID NOT NULL FK -> users(id) ON DELETE CASCADE`, `source_document_id UUID NULL FK -> documents(id) ON DELETE SET NULL`, `chapter_index INTEGER NOT NULL`, `title VARCHAR(500) NOT NULL`, `short_description TEXT NOT NULL DEFAULT ''` (2–3 câu giới thiệu ngắn), `detailed_summary TEXT NOT NULL DEFAULT ''` (nội dung tóm tắt chi tiết toàn bộ kiến thức chương — Zero-Token Caching), `key_topics JSONB NOT NULL DEFAULT '[]'::jsonb`, `key_concepts JSONB NOT NULL DEFAULT '[]'::jsonb` (khung tham chiếu ngầm khi không có Syllabus), `start_page INTEGER NULL`, `end_page INTEGER NULL`, `start_chunk_index INTEGER NULL`, `end_chunk_index INTEGER NULL`, `source_mode VARCHAR(30) NOT NULL DEFAULT 'lecture_1to1'` (`'lecture_1to1' | 'textbook_toc'`), `status VARCHAR(20) NOT NULL DEFAULT 'ready'` (`'generating' | 'ready' | 'failed'`), `created_at`, `updated_at`.
     - Indexes & Constraints: `UNIQUE (course_id, chapter_index)`, `idx_course_chapters_course_id (course_id)`.
  4. **Bảng `document_chunks`**:
     - Thêm cột `chapter_id UUID NULL FK -> course_chapters(id) ON DELETE SET NULL` và index `idx_document_chunks_chapter_id (chapter_id)` để lọc nhanh các đoạn văn bản thuộc 1 chương khi sinh đề hoặc tóm tắt chương.
  5. **Bảng `questions` (Ngân hàng câu hỏi tập trung vật lý — Mục 3)**:
     - Thêm cột `course_id UUID NULL FK -> courses(id) ON DELETE CASCADE` (kèm câu lệnh SQL backfill `UPDATE questions q SET course_id = qb.course_id FROM question_banks qb WHERE q.question_bank_id = qb.id`).
     - Thêm cột `chapter_id UUID NULL FK -> course_chapters(id) ON DELETE SET NULL`.
     - Tạo **Composite Index chuẩn theo đặc tả**: `idx_questions_course_chapter_type ON questions (course_id, chapter_id, question_type)` và `idx_questions_course_type_diff ON questions (course_id, question_type, difficulty)`.
  6. **Bảng mới `course_notebook_mappings` (Mục 4.2)**:
     - Các cột: `course_id UUID PRIMARY KEY FK -> courses(id) ON DELETE CASCADE`, `user_id UUID NOT NULL FK -> users(id) ON DELETE CASCADE`, `notebook_id VARCHAR(255) NULL UNIQUE`, `sync_status VARCHAR(20) NOT NULL DEFAULT 'PENDING'` (`CHECK (sync_status IN ('PENDING', 'SYNCED', 'FAILED'))`), `last_synced_at TIMESTAMPTZ NULL`, `error_message TEXT NULL`, `created_at`, `updated_at`.
  7. Cập nhật đồng bộ các SQLAlchemy ORM models trong `course_repo.py`, `document_repo.py`, `question_repo.py`, và tạo mới `chapter_repo.py`, `notebook_mapping_repo.py`.
- **Tiêu chí nghiệm thu (Acceptance Criteria)**:
  - Chạy `alembic upgrade head` và `alembic downgrade -1` rồi `alembic upgrade head` thành công không lỗi.
  - Backfill `questions.course_id` bảo toàn 100% câu hỏi hiện có.
  - Kiểm tra `EXPLAIN` truy vấn lọc `questions` theo `(course_id, chapter_id, question_type)` sử dụng đúng `idx_questions_course_chapter_type`.

---

### PHASE 2: Quản lý Tài liệu, Phân tách Chương Tự động, Syllabus Fallback & Zero-Token Caching (Mục 1, 5.2, 6 API)
- **Mục tiêu**: Tự động hóa luồng phân tách chương (1–1 hoặc AI TOC), xử lý linh hoạt Syllabus vs. Content-Driven Mode, tự động sinh và lưu cứng (Zero-Token Caching) bản tóm tắt chương ngay sau khi upload, và cung cấp API danh sách/chi tiết chương.
- **Mức độ ưu tiên**: **P0 (Critical)**
- **Phụ thuộc**: Phase 1.

#### Task 2.1: Phân loại tài liệu tải lên & Xử lý Đề cương (Syllabus vs. Content-Driven Fallback)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/api/v1/documents.py`, `backend/app/services/document_service.py`, `backend/app/services/course_summary_service.py`, `backend/app/repositories/course_repo.py`.
- **Chi tiết công việc**:
  1. Mở rộng `POST /api/v1/documents/upload` nhận tham số tùy chọn `document_role: Literal["lecture", "textbook", "syllabus"] = "lecture"` (kèm bộ nhận diện tự động gợi ý nếu tiêu đề/tên file chứa `"syllabus"`, `"đề cương"`, `"giáo trình"`).
  2. Khi tài liệu có `document_role == "syllabus"` hoàn tất trích xuất văn bản:
     - Trích xuất danh sách Chuẩn đầu ra / Mục tiêu môn học (`syllabus_clos`) và lưu vào `courses.syllabus_clos`, bật `courses.has_syllabus = True`, `courses.reference_mode = "syllabus"`.
     - **Bảo toàn cấu trúc chương (Mục 1.2)**: Nếu môn học đã có các bản ghi trong `course_chapters` trước đó, **chỉ cập nhật `syllabus_clos` và `reference_mode`** để làm khung tham chiếu cho các tác vụ AI phát sinh về sau, tuyệt đối không xóa hay ghi đè các chương đã tạo.
  3. Khi môn học chưa có Syllabus (`has_syllabus == False`):
     - Hệ thống tự động hoạt động ở chế độ `reference_mode = "content_driven"` (không chặn bất kỳ tính năng AI nào).
     - API `GET /api/v1/courses/{course_id}` và `GET /api/v1/courses/{course_id}/summary` trả về `has_syllabus: bool`, `reference_mode: "syllabus" | "content_driven"`, và `syllabus_status_message: "Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"` (khi `has_syllabus == False`).
- **Tiêu chí nghiệm thu**:
  - Upload tài liệu bài giảng vào môn chưa có Syllabus -> `has_syllabus == False`, `reference_mode == "content_driven"`, trả kèm đúng thông báo trạng thái.
  - Upload bổ sung file Syllabus sau khi môn học đã có 3 chương -> `has_syllabus` chuyển sang `True`, `syllabus_clos` được cập nhật, 3 chương cũ trong `course_chapters` giữ nguyên ID và cấu trúc.

#### Task 2.2: Pipeline Phân tách Chương Tự động (1–1 vs. Giáo trình tổng hợp) & Zero-Token Caching (Mục 1.1 & 5.2)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/services/chapter_service.py` (mới), `backend/app/repositories/chapter_repo.py` (mới), `backend/app/worker/tasks/document_tasks.py`, `backend/app/services/course_summary_service.py`.
- **Chi tiết công việc**:
  1. Tích hợp bước tiền xử lý chương tự động vào Celery pipeline ngay sau khi `ingest_document_task` hoàn tất nhúng vector (`status = "embedded"`):
     - **Trường hợp 1 — Tài liệu theo từng bài giảng/buổi học (`document_role == "lecture"` hoặc môn học có nhiều file bài giảng)**:
       - Ánh xạ tỷ lệ 1–1: Tạo 1 bản ghi `course_chapters` độc lập ứng với tài liệu bài giảng đó, gán `chapter_id` cho toàn bộ `document_chunks` của tài liệu.
     - **Trường hợp 2 — Chỉ có 1 file giáo trình tổng hợp (`document_role == "textbook"`)**:
       - Sử dụng AI phân tích các chunk đầu tiên (Mục lục / Table of Contents) và quét các đề mục cấp cao (`Chương`, `Phần`, `Chapter`, `Part`...) để tách thành danh sách chương riêng biệt kèm chỉ mục trang/đoạn (`start_page`, `end_page`, `start_chunk_index`, `end_chunk_index`).
       - Tạo các bản ghi `course_chapters` tương ứng và ánh xạ `document_chunks.chapter_id` theo khoảng trang/chunk.
  2. **Trích xuất khung tham chiếu ngầm & Zero-Token Caching (Mục 1.2 & 5.2)**:
     - Ngay trong job tiền xử lý của mỗi chương mới, gọi AI **1 lần duy nhất** (có đối chiếu `syllabus_clos` nếu `has_syllabus == True`, hoặc bám sát nội dung gốc nếu `content_driven`) để sinh và lưu cứng vào bảng `course_chapters`:
       - `short_description`: Đoạn giới thiệu ngắn gọn (2–3 câu) khái quát nội dung trọng tâm của chương.
       - `detailed_summary`: Bản tóm tắt chi tiết toàn bộ kiến thức của chương (Markdown).
       - `key_concepts` & `key_topics`: Danh sách khái niệm cốt lõi, định nghĩa và chủ đề trọng tâm của chương (làm khung tham chiếu ngầm thay thế khi chưa có Syllabus).
     - Đồng bộ ngược danh sách tóm tắt chương vào `course_summaries.chapters` để giữ tương thích ngược với các API cũ.
- **Tiêu chí nghiệm thu**:
  - Upload 3 file bài giảng (`lecture`) -> Tự động tạo 3 chương độc lập tỷ lệ 1–1.
  - Upload 1 file giáo trình tổng hợp (`textbook`) -> Tự động phân tách thành nhiều chương kèm chỉ mục `start_page`/`end_page` và `start_chunk_index`/`end_chunk_index`.
  - Bản tóm tắt chương (`short_description` & `detailed_summary`) được lưu cứng trong DB ngay sau khi xử lý xong file.

#### Task 2.3: Xây dựng API Danh sách Chương & Chi tiết Chương (0 Token Read — Mục 5.2 & 6)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/api/v1/courses.py`, `backend/app/services/chapter_service.py`.
- **Chi tiết công việc**:
  1. `GET /api/v1/courses/{course_id}/chapters`:
     - Kiểm tra quyền sở hữu `(course_id, current_user.id)`.
     - Đọc trực tiếp từ bảng `course_chapters` theo thứ tự `chapter_index ASC` (tiêu tốn **0 token**, không gọi `quota_service` hay `gemini_adapter`).
     - Trả về danh sách chương gồm: `id` (`chapter_id`), `chapter_index`, `title`, `short_description` (2–3 câu), `source_document_id`, `start_page`, `end_page`, `status`, cùng metadata môn học (`has_syllabus`, `reference_mode`, `syllabus_status_message`).
  2. `GET /api/v1/courses/{course_id}/chapters/{chapter_id}`:
     - Kiểm tra quyền sở hữu `(course_id, current_user.id)` và lấy chi tiết chương theo `chapter_id` (hoặc hỗ trợ cả `chapter_index` nếu truyền số nguyên).
     - Trả về trực tiếp từ DB (tiêu tốn **0 token**): `id`, `course_id`, `course_title`, `chapter_index`, `title`, `short_description`, `detailed_summary`, `key_topics`, `key_concepts`, `source_document_id`, `start_page`, `end_page`, `updated_at`.
- **Tiêu chí nghiệm thu**:
  - Gọi `GET /courses/{course_id}/chapters` và `GET /courses/{course_id}/chapters/{chapter_id}` nhiều lần liên tiếp: thời gian phản hồi `< 50ms`, không phát sinh bất kỳ bản ghi mới nào trong `ai_usage_logs` và không tăng bộ đếm quota trên Redis.

---

### PHASE 3: Hạ tầng Dự phòng AI (Key Pool, Model Fallback, Rate Limit), Ngân hàng Câu hỏi Tập trung & Sinh đề 2 Chế độ (Mục 2, 3, 5.1, 5.3, 5.4)
- **Mục tiêu**: Nâng cấp `GeminiAdapter` với Key Pool & Model Fallback an toàn cho Production, tách hạn mức sinh đề AI mới trong ngày, hoàn thiện Ngân hàng câu hỏi tập trung (3 tab + tự động làm giàu) và nghiệp vụ Sinh đề 2 chế độ kèm Question Bank Fallback.
- **Mức độ ưu tiên**: **P0 (Critical)**
- **Phụ thuộc**: Phase 1, Phase 2.

#### Task 3.1: Xoay vòng API Key (Key Pool) & Chuỗi Hạ cấp Model Tự động (Mục 5.3)
- **Agent phụ trách**: `backend-architect` (phối hợp `edusense-security-reviewer`)
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/core/config.py`, `backend/app/providers/key_pool.py` (mới), `backend/app/providers/gemini_adapter.py`, `.env.example`.
- **Chi tiết công việc**:
  1. Cập nhật `Settings` trong `config.py` và `.env.example`:
     - Thêm `gemini_api_keys: list[str]` (`GEMINI_API_KEYS`, hỗ trợ danh sách phân tách bằng dấu phẩy, tự động gộp `GEMINI_API_KEY` nếu có).
     - Thêm `gemini_fallback_models: list[str]` (`GEMINI_FALLBACK_MODELS`, mặc định chuỗi hạ cấp từ model tiêu chuẩn sang Flash -> Flash-Lite).
  2. Xây dựng `GeminiKeyPoolManager` trong `backend/app/providers/key_pool.py`:
     - Định danh mỗi key bằng SHA-256 prefix 8 ký tự (`key_id`), tuyệt đối không ghi key thật vào Redis hay log.
     - Chọn key theo Round-Robin qua Redis atomic counter (`ai:keypool:rr_index`) kết hợp kiểm tra cờ cooldown (`ai:keypool:cooldown:{key_id}`).
     - Khi gặp lỗi `429 ResourceExhausted` / `RateLimitError` trên một key, tự động đánh dấu cooldown key đó trên Redis (ví dụ 60s) và thử ngay với key tiếp theo trong Pool.
  3. Chuẩn hóa **Stateless Model Fallback Chain** trong `GeminiAdapter`:
     - Khi toàn bộ key trên model chính đều chạm quota 429 hoặc quá tải 503, tự động chuyển sang model nhẹ hơn tiếp theo trong `gemini_fallback_models` ngay trong phạm vi request đó (**không ghi đè thuộc tính `self.model` trên singleton** để tránh race condition khi chạy bất đồng bộ).
- **Tiêu chí nghiệm thu**:
  - Unit test giả lập Key 1 trả về 429 -> Tự động xoay sang Key 2 thành công.
  - Unit test giả lập cả Key Pool trên model chuẩn trả về 429 -> Tự động hạ cấp xuống model Flash/Lite trong `gemini_fallback_models` mà không làm thay đổi `adapter.model` toàn cục.

#### Task 3.2: Giới hạn tần suất Sinh đề AI mới theo tài khoản (User Rate Limiting — Mục 5.4)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P1
- **Files tác động**: `backend/app/core/config.py`, `backend/app/services/quota_service.py`, `backend/app/api/v1/subscriptions.py`.
- **Chi tiết công việc**:
  1. Bổ sung cấu hình hạn mức lượt sinh đề AI mới trong ngày theo gói tài khoản trong `config.py` (ví dụ: `free_daily_question_gen_limit: int = 5`, `pro_daily_question_gen_limit: int = 50`).
  2. Mở rộng `AIQuotaService` với phương thức kiểm tra và giữ chỗ hạn mức theo tính năng `reserve(user_id, plan_code, feature="question_gen")` dùng khóa Redis `quota:ai:question_gen:{user_id}:{YYYY-MM-DD}` (atomic Lua script đảm bảo kiểm tra cả hạn mức sinh đề mới lẫn hạn mức tổng ngày, và tự động hoàn trả cả hai khi `refund_quota`).
  3. Đảm bảo toàn bộ các thao tác xem đề, lấy đề có sẵn từ `question_bank` và làm bài tập (`practice_attempts`) **không gọi `quota_service.reserve`** (không giới hạn lượt lấy đề từ ngân hàng có sẵn).
- **Tiêu chí nghiệm thu**:
  - Khi tài khoản chạm trần lượt sinh đề AI mới trong ngày, `AIQuotaService` ném `QuotaExceededError(feature="question_gen")` để kích hoạt Question Bank Fallback, trong khi người dùng vẫn lấy và làm đề có sẵn không giới hạn.

#### Task 3.3: Ngân hàng Câu hỏi Tập trung (3 Tab) & Tự động làm giàu dữ liệu (Mục 3)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/repositories/question_repo.py`, `backend/app/services/question_generation_service.py`, `backend/app/api/v1/question_banks.py`, `backend/app/api/v1/courses.py`.
- **Chi tiết công việc**:
  1. **Tự động làm giàu dữ liệu (`Auto-Enrichment`)**:
     - Sửa `QuestionGenerationService` và `QuestionRepository.add_questions_bulk`: Mọi câu hỏi hợp lệ do AI tạo ra (ở cả Chế độ 1 và Chế độ 2) đều được ghi đầy đủ metadata `(course_id, chapter_id, chapter_index, chapter_name, question_type, difficulty, taxonomy_level)` ngay khi lưu vào bảng `questions`.
     - Kiểm tra trùng lặp bằng vector similarity (`question_embedding`) trên phạm vi `(course_id, question_type)` trước khi lưu để ngân hàng câu hỏi của môn luôn sạch và giàu dữ liệu.
  2. **API Ngân hàng Câu hỏi theo Môn học (Chia 3 Tab)**:
     - Bổ sung endpoint `GET /api/v1/courses/{course_id}/question-bank`:
       - Tham số truy vấn: `question_type: Literal["multiple_choice", "short_answer", "essay"] | None = None`, `chapter_id: UUID | None = None`, `difficulty: Literal["easy", "medium", "hard"] | None = None`, `skip: int = 0`, `limit: int = 50`.
       - Sử dụng trực tiếp Composite Index `idx_questions_course_chapter_type (course_id, chapter_id, question_type)`.
       - Trả về danh sách câu hỏi cùng bộ đếm tổng hợp cho 3 tab: `counts_by_type: { "multiple_choice": X, "short_answer": Y, "essay": Z }`.
- **Tiêu chí nghiệm thu**:
  - Sinh 1 đề mới bằng AI -> Các câu hỏi xuất hiện ngay lập tức trong `GET /api/v1/courses/{course_id}/question-bank` với đầy đủ `course_id`, `chapter_id`, `question_type`, `difficulty`.
  - Lọc theo từng tab (`multiple_choice`, `short_answer`, `essay`) và theo `chapter_id` trả về kết quả chính xác.

#### Task 3.4: Nghiệp vụ Sinh đề 2 Chế độ độc lập & Dự phòng Ngân hàng Câu hỏi (Mục 2 & 5.1)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P0
- **Files tác động**: `backend/app/api/v1/question_banks.py`, `backend/app/api/v1/courses.py`, `backend/app/services/question_generation_service.py`, `backend/app/repositories/question_repo.py`.
- **Chi tiết công việc**:
  1. **Chế độ 1 — API Sinh đề Tự định nghĩa (`POST /api/v1/courses/{course_id}/question-banks/generate-custom` & mở rộng `POST /api/v1/question-banks/generate`)**:
     - Schema đầu vào hỗ trợ đúng 4 bước:
       - Bước 1: `course_id: UUID`
       - Bước 2: `document_ids: list[UUID] | None` (nếu `None` hoặc rỗng -> mặc định lấy toàn bộ tài liệu `embedded` của môn học).
       - Bước 3: `chapter_ids: list[UUID] | None` (lọc theo các chương thuộc danh sách tài liệu đã chọn ở Bước 2).
       - Bước 4: Cấu hình số lượng cụ thể cho từng dạng:
         - `num_multiple_choice: int = Field(default=0, ge=0, le=50)`
         - `num_short_answer: int = Field(default=0, ge=0, le=20)`
         - `num_essay: int = Field(default=0, ge=0, le=10)`
         - *(Tổng số câu `>= 1`)* + `difficulty: Literal["easy", "medium", "hard"] = "medium"`.
     - Sửa `generate_questions_from_document` và `add_question` để hỗ trợ đầy đủ cả 3 dạng `'multiple_choice'`, `'short_answer'`, `'essay'`.
     - Khi môn học có Syllabus (`has_syllabus == True`), bơm `syllabus_clos` vào prompt sinh câu hỏi để bám sát mục tiêu đào tạo; khi không có Syllabus, đối chiếu với `key_concepts`/`key_topics` của chương.
  2. **Chế độ 2 — API Sinh đề theo Barem hệ thống (`POST /api/v1/courses/{course_id}/question-banks/generate`)**:
     - Hỗ trợ nhận `preset: Literal["chapter_review", "midterm", "final"]` và `chapter_id: UUID | None` (hoặc `chapter_index: int | None` khi `preset == "chapter_review"`).
     - Nếu `preset == "chapter_review"`: Lấy toàn bộ nội dung chunks của chương được chọn (`chapter_id`).
     - Nếu `preset in ("midterm", "final")`: Bỏ qua tham số chương, tự động lấy phạm vi nửa đầu các chương của môn học (`midterm`) hoặc toàn bộ các chương của môn học (`final`) và áp dụng ma trận đề chuẩn trong `PRESET_CONFIGS` (tổng số câu, tỷ lệ 3 dạng câu hỏi, phân bổ độ khó và trọng số chương).
     - Bổ sung bước hậu kiểm (post-validation): đảm bảo số lượng từng dạng câu hỏi khớp với ma trận; nếu AI sinh thiếu câu ở dạng nào thì tự động bù từ bảng `questions` của môn học.
  3. **Dự phòng Sinh đề từ Ngân hàng câu hỏi (`Question Bank Fallback` — Mục 5.1)**:
     - Đặt khối `try ... except (QuotaExceededError, GeminiRateLimitError, GeminiTimeoutError, GeminiCircuitOpenError, GeminiAdapterError)` **bên ngoài** `async with self.quota_service.reserve(...)` (để tự động hoàn trả quota nếu Gemini lỗi).
     - Khi bắt được ngoại lệ hết token/quota, tự động truy vấn trực tiếp từ bảng `questions` của `course_id` theo đúng bộ lọc người dùng đã chọn (`course_id`, `chapter_id`, `question_type`, `difficulty`) với thứ tự ngẫu nhiên (`ORDER BY RANDOM()`), lắp ghép thành một `QuestionBank` hoàn chỉnh để học viên làm bài ngay.
     - Trả về kèm cờ `is_fallback: true` và `fallback_message: "Hệ thống AI đang chạm hạn mức xử lý. Đề luyện tập đã được tổng hợp tự động từ Ngân hàng câu hỏi của môn học."` (HTTP 200/201 bình thường để không làm gián đoạn trải nghiệm).
- **Tiêu chí nghiệm thu**:
  - Chế độ 1: Gửi request với 2 tài liệu, 2 chương, `num_multiple_choice=5, num_short_answer=2, num_essay=1, difficulty="hard"` -> Tạo đề đúng 8 câu theo đúng cơ cấu.
  - Chế độ 2: Gửi request `midterm` / `final` -> Tạo đề đúng ma trận chuẩn không cần truyền chương.
  - Question Bank Fallback: Giả lập `GeminiRateLimitError` (429) hoặc hết quota sinh đề ngày -> API vẫn trả về HTTP 201 kèm bộ đề lắp ghép từ `questions` đúng bộ lọc, `is_fallback == True`, và không trừ lượt quota của học viên.

---

### PHASE 4: Tích hợp `notebooklm-py` làm AI Provider Dự phòng cho RAG Chatbot (Mục 4)
- **Mục tiêu**: Xây dựng lớp trừu tượng hóa `ChatProviderInterface` (`PrimaryRAGProvider` + `NotebookLMFallbackProvider`), cơ chế đồng bộ tài liệu 1–1 theo `course_id` qua Background Worker, Context Injection 3–5 lượt hội thoại, Response Normalizer, bảo mật Session/Cookies và `GlobalChatExceptionHandler`.
- **Mức độ ưu tiên**: **P1 (High)**
- **Phụ thuộc**: Phase 1, Phase 3 (Task 3.1).

#### Task 4.1: Cài đặt `notebooklm-py`, Mã hóa Session/Cookies & Lớp trừu tượng `ChatProviderInterface` (Mục 4.1 & 4.4)
- **Agent phụ trách**: `backend-architect` + `edusense-security-reviewer`
- **Ưu tiên**: P1
- **Files tác động**: `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/providers/chat_provider.py` (mới), `backend/app/providers/notebooklm_provider.py` (mới), `backend/app/providers/usage_logger.py`.
- **Chi tiết công việc**:
  1. Bổ sung `notebooklm-py` và `cryptography` vào `backend/requirements.txt`; cập nhật `config.py` và `.env.example` với:
     - `NOTEBOOKLM_FALLBACK_ENABLED: bool = True`
     - `NOTEBOOKLM_ENCRYPTION_KEY: str | None = None`
     - `NOTEBOOKLM_ENCRYPTED_SESSION: str | None = None`
     - `NOTEBOOKLM_CIRCUIT_BREAKER_TIMEOUT_SECONDS: int = 240` (3–5 phút theo đặc tả Mục 4.5).
  2. Xây dựng tiện ích mã hóa/giải mã Fernet (`AES-128-CBC + HMAC-SHA256`) cho session/cookies của `notebooklm-py` và cập nhật `sanitize_error_message` trong `usage_logger.py` để lọc bỏ mọi chuỗi cookie (`SID`, `HSID`, `__Secure-1PSID`...) khỏi log.
  3. Định nghĩa `ChatProviderInterface` (`backend/app/providers/chat_provider.py`) với 2 cài đặt độc lập:
     - `PrimaryRAGProvider`: Thực thi pipeline Vector DB (`RetrievalService`) + `GeminiAdapter` (kèm Key Pool & Model Fallback). Luôn được ưu tiên gọi trước cho mọi truy vấn.
     - `NotebookLMFallbackProvider`: Giao tiếp bất đồng bộ qua `notebooklm-py`, chỉ khởi tạo phiên làm việc với duy nhất `notebook_id` đã ánh xạ với `course_id` hợp lệ.
  4. Định nghĩa điều kiện kích hoạt chuyển đổi tự động (Failover): Chỉ chuyển sang `NotebookLMFallbackProvider` khi `PrimaryRAGProvider` phát sinh lỗi hạn mức hoặc gián đoạn dịch vụ:
     - `429 RateLimitError` / `ResourceExhausted` / `GeminiRateLimitError`
     - `502 Bad Gateway`, `503 Service Unavailable`, `TimeoutError` / `GeminiTimeoutError`, `GeminiCircuitOpenError`.
- **Tiêu chí nghiệm thu**:
  - Khi `PrimaryRAGProvider` hoạt động bình thường, `NotebookLMFallbackProvider` không bao giờ được gọi.
  - Khi `PrimaryRAGProvider` ném lỗi 429/502/503/Timeout, yêu cầu tự động chuyển sang `NotebookLMFallbackProvider` với đúng `notebook_id` của `course_id`.
  - Session/cookie được giải mã an toàn trong bộ nhớ và bị che (`[REDACTED]`) nếu xuất hiện trong chuỗi lỗi.

#### Task 4.2: Đồng bộ Tài liệu 1–1 theo Khóa học (`course_id`) qua Background Worker (Mục 4.2)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P1
- **Files tác động**: `backend/app/repositories/notebook_mapping_repo.py` (mới), `backend/app/services/notebook_sync_service.py` (mới), `backend/app/worker/tasks/notebook_tasks.py` (mới), `backend/app/services/document_service.py`, `backend/app/services/course_service.py`.
- **Chi tiết công việc**:
  1. Quản lý bảng `course_notebook_mappings`: Đảm bảo ánh xạ cô lập 1–1 (`course_id <-> notebook_id`), tuyệt đối không dùng chung notebook giữa nhiều khóa học.
  2. Xây dựng các Celery tasks chạy nền (bọc `@idempotent_task`):
     - `sync_course_document_to_notebooklm_task(course_id, document_id, action="upsert" | "delete")`:
       - Nếu khóa học chưa có `notebook_id`, tạo mới 1 Notebook riêng trên NotebookLM và lưu vào `course_notebook_mappings` (`sync_status = 'PENDING'`).
       - Khi tải lên hoặc cập nhật tài liệu: đẩy nội dung tài liệu đã làm sạch lên đúng `notebook_id` của `course_id`, lưu `notebook_source_id` và cập nhật `sync_status = 'SYNCED'`, `last_synced_at = now()`.
       - Khi xóa tài liệu hoặc xóa khóa học: gỡ source tương ứng khỏi `notebook_id` (hoặc xóa notebook khi xóa khóa học).
     - Hỗ trợ hàng đợi ưu tiên (`queue="high_priority"` hoặc `priority=9`) khi cần đồng bộ khẩn cấp từ `GlobalChatExceptionHandler`.
  3. Gắn hook phát sự kiện bất đồng bộ vào `DocumentService.upload_document` (sau khi `embedded`), `DocumentService.update_document` và `DocumentService.delete_document`.
- **Tiêu chí nghiệm thu**:
  - Upload, cập nhật hoặc xóa tài liệu trong khóa học tự động đẩy job vào Celery worker để đồng bộ với đúng `notebook_id` của `course_id` đó mà không làm chậm pipeline xử lý chính.

#### Task 4.3: Context Injection (3–5 lượt hội thoại), Response Normalizer & Phân quyền Middleware (Mục 4.3 & 4.4)
- **Agent phụ trách**: `backend-architect`
- **Ưu tiên**: P1
- **Files tác động**: `backend/app/services/chat_service.py`, `backend/app/providers/response_normalizer.py` (mới), `backend/app/api/v1/chat.py`.
- **Chi tiết công việc**:
  1. **Xác thực quyền truy cập tại Backend (Mục 4.4)**:
     - Trước khi gọi bất kỳ AI Provider nào trong `ChatService`, kiểm tra quyền sở hữu/ghi danh của `user_id` đối với `course_id` (`course_repo.get_by_id_and_user(course_id, user_id)`). Client tuyệt đối không lưu trữ và không truyền `notebook_id`.
  2. **Bơm ngữ cảnh hội thoại (`Context Injection` — Mục 4.3)**:
     - Trong `ChatService._send_rag_message`, trích xuất **3–5 lượt hội thoại gần nhất** (`limit=5` cặp user/assistant gần nhất từ `chat_repo.list_messages`) của phiên chat hiện tại từ DB EduSense để đính kèm làm ngữ cảnh đầu vào trước khi gửi câu hỏi sang cả `PrimaryRAGProvider` và `NotebookLMFallbackProvider`.
  3. **Chuẩn hóa phản hồi (`Response Normalizer` — Mục 4.3)**:
     - Xây dựng `ResponseNormalizer` tại `backend/app/providers/response_normalizer.py`: chuyển đổi nội dung Markdown và trích dẫn nguồn từ `notebooklm-py` (kết hợp đối chiếu với `retrieved_chunks` qua `GroundingChecker`) về đúng cấu trúc JSON chuẩn của EduSense:
       - `content`: Nội dung câu trả lời Markdown.
       - `citations`: Danh sách trích dẫn chuẩn `[{ chunk_id, document_id, document_title, page_number, excerpt }]`.
       - `provider`: `"primary_rag"` hoặc `"notebooklm_fallback"`.
     - Lưu vào bảng lịch sử hội thoại chung (`messages` + `answer_citations`) và cập nhật `MessageData` / `ChatResponseData` trong `backend/app/api/v1/chat.py` trả đầy đủ `citations` và `provider` về cho Frontend.
- **Tiêu chí nghiệm thu**:
  - Hội thoại RAG tiếp nối mạch ngữ cảnh của 3–5 lượt hỏi đáp trước đó.
  - Phản hồi từ `NotebookLMFallbackProvider` có định dạng JSON giống hệt `PrimaryRAGProvider` kèm `provider: "notebooklm_fallback"` và `citations` hợp lệ.
  - User A gửi `course_id` của User B -> Bị chặn ngay với lỗi 404/403 trước khi chạm tới Provider.

#### Task 4.4: Xây dựng `GlobalChatExceptionHandler` & Cơ chế Graceful Degradation (Mục 4.5)
- **Agent phụ trách**: `backend-architect` + `edusense-security-reviewer`
- **Ưu tiên**: P1
- **Files tác động**: `backend/app/core/errors.py`, `backend/app/api/v1/chat.py`, `backend/app/services/chat_service.py`, `backend/app/repositories/notification_repo.py`, `backend/app/repositories/audit_repo.py`.
- **Chi tiết công việc**:
  Thiết lập lớp xử lý ngoại lệ tập trung `GlobalChatExceptionHandler` cho toàn bộ các tình huống khi cả hệ thống chính và NotebookLM đều không khả dụng:
  1. **Tình huống 1 — NotebookLM hết quota / lỗi dịch vụ (`NotebookLMQuotaError` / `NotebookLMServiceError`)**:
     - Ghi log mức `ERROR`.
     - Kích hoạt ngắt mạch tạm thời (`CircuitBreaker`) cho `NotebookLMFallbackProvider` trong **3–5 phút (240 giây)** để tránh nghẽn luồng.
     - Trả về phản hồi êm ái với thông báo chuẩn: *"Trợ lý AI hiện đang quá tải hoặc tạm hết hạn mức xử lý. Bạn vui lòng thử lại sau ít phút nhé."* (`degraded: true`, `reason: "quota_or_service_error"`).
  2. **Tình huống 2 — Session/Cookie `notebooklm-py` hết hạn (`NotebookLMSessionExpiredError`)**:
     - Ghi sự kiện `audit_security_events` và gửi cảnh báo (`ALERT` qua In-App Notification + Email Admin với `deduplication_key` theo ngày) tới quản trị viên để làm mới phiên đăng nhập dịch vụ.
     - Trả về phản hồi êm ái với thông báo chuẩn: *"Hệ thống trợ lý AI đang được bảo trì kết nối. Bạn có thể tham khảo nội dung tại mục Tóm tắt chương trong lúc chờ đợi."* (`degraded: true`, `reason: "session_expired"`).
  3. **Tình huống 3 — Tài liệu khóa học chưa đồng bộ xong (`NotebookLMNotSyncedError` khi `sync_status != 'SYNCED'`)**:
     - Đẩy ưu tiên tác vụ đồng bộ tài liệu của `course_id` lên đầu hàng đợi Worker (`apply_async(..., priority=9)`).
     - Trả về phản hồi êm ái với thông báo chuẩn: *"Tài liệu của khóa học đang được đồng bộ lên hệ thống dự phòng. Vui lòng thử lại sau giây lát."* (`degraded: true`, `reason: "sync_in_progress"`).
- **Tiêu chí nghiệm thu**:
  - Kiểm thử đủ 3 kịch bản lỗi ở lớp dự phòng: hệ thống trả về đúng chính xác 100% câu thông báo tiếng Việt theo bảng đặc tả Mục 4.5, kích hoạt đúng hành động phía Backend (Circuit Breaker 3–5 phút / Alert Admin / Đẩy ưu tiên Worker queue).

---

### PHASE 5: Thiết kế & Cập nhật Giao diện Người dùng (Frontend UI/UX — Mục 1.2, 2, 3, 4.5, 5.1, 6)
- **Mục tiêu**: Cập nhật giao diện Frontend theo đúng quy trình `docs/ui-agent-team.md` và đặc tả mới: Layout 1 cột cho danh sách chương, Trang đọc chi tiết chương kèm Breadcrumb cố định, Luồng sinh đề 2 chế độ độc lập, Ngân hàng câu hỏi 3 tab, Banner trạng thái Syllabus và hiển thị Graceful Degradation trên Chatbot/Sinh đề.
- **Mức độ ưu tiên**: **P0 / P1**
- **Phụ thuộc**: Phase 2, Phase 3, Phase 4.

#### Task 5.1: Định hướng Nghệ thuật & Kiểm duyệt Thiết kế cho các Màn hình thay đổi (UI Governance)
- **Agent phụ trách**: `ui-art-director` -> `stitch-designer` -> `ui-reviewer`
- **Ưu tiên**: P1
- **Files tham chiếu**: `docs/DESIGN.md`, `docs/ui-agent-team.md`.
- **Chi tiết công việc**:
  - Chuẩn hóa Design Brief & kiểm duyệt tuân thủ token `docs/DESIGN.md` (không hard-code mã màu hex, chống AI slop, đảm bảo chuẩn WCAG AA) cho:
    1. Bố cục 1 cột xếp dọc (Full-width Stacked Cards) của danh sách chương và Banner trạng thái thiếu Đề cương trên Trang Chi tiết môn học.
    2. Trang Đọc nội dung tóm tắt chi tiết chương (`/courses/:courseId/chapters/:chapterId`) kèm thanh Breadcrumb cố định ở đầu trang.
    3. Giao diện Sinh đề 2 chế độ (4 bước) và Ngân hàng câu hỏi 3 tab (`Trắc nghiệm`, `Câu hỏi ngắn`, `Tự luận`).
- **Tiêu chí nghiệm thu**:
  - Đạt kiểm duyệt `[PASS - ĐẠT TIÊU CHUẨN THIẾT KẾ]` từ `ui-reviewer` theo đúng `docs/DESIGN.md`.

#### Task 5.2: Cải tổ Trang Chi tiết Môn học (Layout 1 Cột, Banner Syllabus, Upload Role) & Trang Chi tiết Chương (Mục 1.2, 6.1, 6.2)
- **Agent phụ trách**: `vue-frontend-builder` (thực thi trên codebase `frontend/src/`)
- **Ưu tiên**: P0
- **Files tác động**:
  - `frontend/src/App.tsx`
  - `frontend/src/components/layout/LearnerLayout.tsx`
  - `frontend/src/features/courses/CourseDetailPage.tsx`
  - `frontend/src/features/courses/ChapterDetailPage.tsx` (mới)
  - `frontend/src/features/documents/DocumentsPage.tsx`, `frontend/src/features/documents/DropzoneArea.tsx`
  - `frontend/src/api/courses.ts`, `frontend/src/api/documents.ts`, `frontend/src/types/courses.ts`, `frontend/src/types/documents.ts`.
- **Chi tiết công việc**:
  1. **Chọn loại tài liệu khi tải lên & Banner trạng thái Syllabus (Mục 1.1 & 1.2)**:
     - Bổ sung tùy chọn phân loại tài liệu (`Bài giảng từng buổi` | `Giáo trình tổng hợp` | `Đề cương môn học - Syllabus`) trong modal/khu vực tải tài liệu (`CourseDetailPage.tsx`, `DocumentsPage.tsx`).
     - Khi môn học chưa có Syllabus (`!course.has_syllabus`), hiển thị rõ thông báo trạng thái trên giao diện môn học: *"Môn học chưa có Đề cương — nội dung AI đang được tổng hợp trực tiếp từ tài liệu bài giảng"*.
  2. **Trang Chi tiết môn học — Danh sách các chương 1 cột (Mục 6.1)**:
     - Tại `CourseDetailPage.tsx`, loại bỏ hoàn toàn bố cục chia 2 cột (`grid-cols-1 sm:grid-cols-2`).
     - Chuyển sang **Layout 1 cột xếp dọc (`flex flex-col gap-4` / `grid-cols-1`)**, mỗi chương hiển thị dưới dạng **1 thẻ dài nằm ngang chiếm toàn bộ chiều rộng vùng nội dung (Full-width Stacked Card)**.
     - Nội dung hiển thị trên mỗi thẻ chương chỉ gồm:
       - Tiêu đề chương (`Chương [Số]: [Tên chương]`).
       - Đoạn văn bản giới thiệu ngắn gọn (2–3 câu) khái quát nội dung trọng tâm của chương (`short_description`).
  3. **Trang Chi tiết chương & Điều hướng Breadcrumb cố định (Mục 6.2)**:
     - Đăng ký route `/courses/:courseId/chapters/:chapterId` trong `frontend/src/App.tsx`.
     - Gắn sự kiện click (`<Link to={/courses/${courseId}/chapters/${chap.id}}>`) trên toàn bộ thẻ chương tại `CourseDetailPage.tsx` để điều hướng sang `ChapterDetailPage.tsx`.
     - Xây dựng `ChapterDetailPage.tsx`: Hiển thị toàn bộ nội dung tóm tắt chi tiết kiến thức của chương (`detailed_summary`, `key_concepts`, `key_topics`) đọc trực tiếp từ API (0 token), hỗ trợ đầy đủ 4 trạng thái UI (Loading, Empty, Error, Data).
     - Cập nhật thanh **Breadcrumb cố định (sticky) ở đầu trang** trong `LearnerLayout.tsx` / `ChapterDetailPage.tsx` hiển thị chính xác theo cấu trúc:
       `Trang chủ / Khóa học / Chi tiết môn học / Chương ___` (với các mắt xích có thể click điều hướng ngược lại tương ứng `/courses/:courseId/chapters/:chapterId`).
- **Tiêu chí nghiệm thu**:
  - Danh sách chương trên `/courses/:id` hiển thị đúng 1 cột full-width, mỗi thẻ chỉ gồm tiêu đề chương và đoạn mô tả ngắn 2–3 câu.
  - Click vào thẻ chương bất kỳ chuyển hướng sang `/courses/:courseId/chapters/:chapterId`, hiển thị nội dung tóm tắt chi tiết của chương và thanh Breadcrumb cố định ở đầu trang đúng chuẩn `Trang chủ / Khóa học / Chi tiết môn học / Chương ___`.

#### Task 5.3: Giao diện Sinh đề 2 Chế độ độc lập & Ngân hàng Câu hỏi 3 Tab (Mục 2, 3, 5.1)
- **Agent phụ trách**: `vue-frontend-builder`
- **Ưu tiên**: P0
- **Files tác động**:
  - `frontend/src/features/practice/PracticePage.tsx`
  - `frontend/src/features/courses/CourseDetailPage.tsx`
  - `frontend/src/features/practice/QuestionBankTabs.tsx` (mới)
  - `frontend/src/api/questionBanks.ts`, `frontend/src/types/questionBanks.ts`.
- **Chi tiết công việc**:
  1. **Giao diện Sinh đề tách 2 Chế độ hoạt động độc lập (Mục 2)**:
     - **Chế độ 1 — Người dùng tự định nghĩa (4 Bước)**:
       - *Bước 1 (Phạm vi môn)*: Chọn Môn học (`course_id`).
       - *Bước 2 (Nguồn tài liệu)*: Danh sách checkbox các tài liệu của môn — **mặc định tự động tick chọn toàn bộ tài liệu của môn**.
       - *Bước 3 (Phạm vi chương)*: Tự động lọc danh sách chương tương ứng với các tài liệu đã được tick chọn ở Bước 2.
       - *Bước 4 (Cấu hình câu hỏi)*: 3 ô nhập số lượng cụ thể cho từng dạng (`1. Trắc nghiệm`, `2. Câu hỏi ngắn`, `3. Tự luận`) + Chọn Độ khó (`Dễ` / `Trung bình` / `Khó`).
     - **Chế độ 2 — Theo Barem hệ thống (4 Bước)**:
       - *Bước 1 (Phạm vi môn)*: Chọn Môn học (`course_id`).
       - *Bước 2 (Cấu trúc bài kiểm tra)*: Chọn 1 trong 3 cấu trúc: `Bài tập chương` | `Giữa kỳ` | `Cuối kỳ`.
       - *Bước 3 (Phạm vi chương)*:
         - Nếu chọn **Bài tập chương**: Hiển thị danh sách chương; click chọn chương nào sẽ lấy toàn bộ nội dung chương đó.
         - Nếu chọn **Giữa kỳ** hoặc **Cuối kỳ**: **Ẩn hoàn toàn mục chọn chương**.
       - *Bước 4 (Cấu hình câu hỏi)*: Hiển thị tóm tắt ma trận đề chuẩn được hệ thống áp dụng tự động (tổng số câu, tỷ lệ 3 dạng câu hỏi, phân bổ độ khó và trọng số chương).
  2. **Giao diện Ngân hàng Câu hỏi theo Môn học gồm 3 Tab (Mục 3)**:
     - Trong không gian mỗi môn học (`CourseDetailPage.tsx` và `PracticePage.tsx`), xây dựng khu vực **Ngân hàng câu hỏi** chia làm **3 tab độc lập**:
       - Tab 1: **Trắc nghiệm** (`multiple_choice`)
       - Tab 2: **Câu hỏi ngắn** (`short_answer`)
       - Tab 3: **Tự luận** (`essay`)
     - Hỗ trợ lọc theo chương, độ khó và xem chi tiết câu hỏi/đáp án/giải thích.
  3. **Hiển thị thông báo nhẹ nhàng khi kích hoạt Question Bank Fallback (Mục 5.1)**:
     - Khi API sinh đề trả về `is_fallback: true`, hiển thị banner thông báo trạng thái nhẹ nhàng (info/warning mềm, không báo lỗi đỏ) và mở đề luyện tập bình thường cho người dùng.
- **Tiêu chí nghiệm thu**:
  - Chế độ 1 mặc định tick toàn bộ tài liệu của môn, bỏ tick tài liệu nào thì danh sách chương ở Bước 3 tự động lọc lại tương ứng, nhập được số lượng riêng cho cả 3 dạng câu hỏi.
  - Chế độ 2 hiển thị chọn chương khi chọn `Bài tập chương` và ẩn hoàn toàn mục chọn chương khi chọn `Giữa kỳ` / `Cuối kỳ`.
  - Ngân hàng câu hỏi trong từng môn hiển thị đúng 3 tab (`Trắc nghiệm`, `Câu hỏi ngắn`, `Tự luận`).

#### Task 5.4: Cập nhật Giao diện Chatbot hỗ trợ `citations`, `provider` & Graceful Degradation (Mục 4.3 & 4.5)
- **Agent phụ trách**: `vue-frontend-builder`
- **Ưu tiên**: P1
- **Files tác động**:
  - `frontend/src/features/chat/ChatPage.tsx`
  - `frontend/src/types/chat.ts`, `frontend/src/api/chat.ts`.
- **Chi tiết công việc**:
  1. Cập nhật `MessageData` và `ChatResponseData` trong `types/chat.ts` nhận thêm `citations` và `provider` (`"primary_rag" | "notebooklm_fallback"`).
  2. Hiển thị danh sách nguồn trích dẫn (`citations`) bên dưới câu trả lời của AI trên `ChatPage.tsx` (cho cả `primary_rag` và `notebooklm_fallback`).
  3. Hiển thị thông báo trạng thái êm ái (inline callout/banner thân thiện thay vì chỉ bắn toast lỗi đỏ) cho 3 tình huống Graceful Degradation từ `GlobalChatExceptionHandler` (kèm nút dẫn nhanh tới mục *Tóm tắt chương* khi hệ thống báo bảo trì kết nối).
- **Tiêu chí nghiệm thu**:
  - Câu trả lời từ cả Primary RAG và NotebookLM Fallback hiển thị đầy đủ nội dung Markdown và trích dẫn nguồn (`citations`) đồng nhất.
  - Khi cả hai provider không khả dụng, giao diện hiển thị đúng thông báo tiếng Việt êm ái theo đặc tả Mục 4.5.

---

### PHASE 6: Kiểm thử Tự động, Kiểm toán Bảo mật & Nghiệm thu Toàn diện
- **Mục tiêu**: Đảm bảo toàn bộ các tính năng mới và tính năng hiện có vượt qua bộ kiểm thử tự động (pytest, Vitest, ruff, mypy, npm build) và kiểm toán bảo mật/chất lượng code.
- **Mức độ ưu tiên**: **P0 (Critical)**
- **Phụ thuộc**: Phase 1 -> Phase 5.

#### Task 6.1: Viết Unit Tests & Integration Tests cho Backend & Frontend
- **Agent phụ trách**: `test-engineer`
- **Ưu tiên**: P0
- **Files tác động**:
  - `backend/tests/test_chapters_and_syllabus.py` (mới)
  - `backend/tests/test_question_bank_and_modes.py` (mới)
  - `backend/tests/test_notebooklm_failover.py` (mới)
  - `backend/tests/test_key_pool_and_quota_fallback.py` (mới)
  - `frontend/src/features/courses/__tests__/` & `frontend/src/features/practice/__tests__/`.
- **Chi tiết công việc**:
  - Mock hoàn toàn Gemini SDK, `notebooklm-py`, SMTP và MinIO trong tests (tuân thủ `AGENTS.md §10`).
  - Viết test kiểm chứng:
    1. Phân tách chương 1–1 vs. Giáo trình tổng hợp (AI TOC) và bảo toàn chương khi tải bổ sung Syllabus sau.
    2. Zero-Token Caching: đọc danh sách chương và chi tiết chương tốn 0 token, 0 quota.
    3. Sinh đề Chế độ 1 (multi-doc, lọc chương, 3 dạng câu hỏi) & Chế độ 2 (3 barem chuẩn).
    4. Ngân hàng câu hỏi 3 tab + Composite Index + Question Bank Fallback khi AI hết quota (đảm bảo hoàn trả quota Redis, không trừ quota oan).
    5. Failover tự động từ `PrimaryRAGProvider` sang `NotebookLMFallbackProvider` khi gặp lỗi 429/502/503/Timeout; Context Injection 3–5 lượt hội thoại; cô lập quyền truy cập `(user_id, course_id)` chống truy cập chéo `notebook_id`; và cả 3 kịch bản `GlobalChatExceptionHandler`.
    6. UI tests cho Layout 1 cột danh sách chương, điều hướng `/courses/:courseId/chapters/:chapterId`, Breadcrumb cố định, và form Sinh đề 2 chế độ.
- **Tiêu chí nghiệm thu**:
  - Backend: `pytest -v`, `ruff check .`, `mypy .` PASS 100%.
  - Frontend: `npm run lint`, `npm run test:unit -- --run`, `npm run build` PASS 100%.

#### Task 6.2: Kiểm toán Bảo mật, Giao diện & Code Review Độc lập
- **Agent phụ trách**: `code-reviewer`, `edusense-security-reviewer`, `ui-reviewer`
- **Ưu tiên**: P0
- **Chi tiết công việc**:
  - `edusense-security-reviewer`: Kiểm toán mã hóa session/cookies `notebooklm-py`, lọc log (`sanitize_error_message`), chống truy cập chéo `notebook_id` giữa các khóa học/sinh viên, và an toàn quota Redis.
  - `ui-reviewer`: Kiểm toán giao diện Chi tiết môn học (1 cột), Chi tiết chương, Breadcrumb cố định, Sinh đề 2 chế độ và Ngân hàng câu hỏi 3 tab trên các độ phân giải (Desktop 1440px, Tablet 820px, Mobile 390px).
  - `code-reviewer`: Kiểm tra phân lớp `routers -> services -> repositories`, `app/providers/`, và kiểm tra diff cuối cùng đảm bảo không có thay đổi ngoài phạm vi.
- **Tiêu chí nghiệm thu**:
  - Không còn lỗi bảo mật hay kiến trúc mức High/Medium; giao diện đạt chuẩn `docs/DESIGN.md` và đặc tả mới.

---

## PHẦN 5: BẢNG TỔNG HỢP PHÂN CÔNG AGENT & ƯỚC LƯỢNG ĐỘ ƯU TIÊN

| Phase | Task ID | Tên Task | Agent Chủ trì | Agent Phối hợp / Review | Độ ưu tiên |
| :---: | :---: | :--- | :--- | :--- | :---: |
| **Phase 1** | **T1.1** | Migration `0009` (`course_chapters`, `course_notebook_mappings`, `questions` composite index, `syllabus`) | `backend-architect` | `edusense-security-reviewer` | **P0** |
| **Phase 2** | **T2.1** | Phân loại tài liệu upload & Cơ chế Syllabus vs. Content-Driven Fallback | `backend-architect` | `code-reviewer` | **P0** |
| | **T2.2** | Pipeline tách chương tự động (1–1 vs. Giáo trình TOC) & Zero-Token Caching | `backend-architect` | `code-reviewer` | **P0** |
| | **T2.3** | API Danh sách chương & Chi tiết chương (`/courses/:courseId/chapters/:chapterId`) | `backend-architect` | `code-reviewer` | **P0** |
| **Phase 3** | **T3.1** | Gemini API Key Pool Rotation & Production Model Fallback Chain | `backend-architect` | `edusense-security-reviewer` | **P0** |
| | **T3.2** | User Rate Limiting riêng cho lượt sinh đề AI mới trong ngày | `backend-architect` | `edusense-security-reviewer` | **P1** |
| | **T3.3** | Ngân hàng câu hỏi tập trung (API 3 Tab) & Tự động làm giàu dữ liệu | `backend-architect` | `code-reviewer` | **P0** |
| | **T3.4** | API Sinh đề 2 chế độ độc lập & Question Bank Fallback khi cạn quota | `backend-architect` | `code-reviewer` | **P0** |
| **Phase 4** | **T4.1** | Tích hợp `notebooklm-py`, Mã hóa Session/Cookies & `ChatProviderInterface` | `backend-architect` | `edusense-security-reviewer` | **P1** |
| | **T4.2** | Đồng bộ tài liệu 1–1 (`course_notebook_mappings`) qua Celery Worker | `backend-architect` | `edusense-security-reviewer` | **P1** |
| | **T4.3** | Context Injection (3–5 lượt chat), Response Normalizer & Phân quyền Middleware | `backend-architect` | `edusense-security-reviewer` | **P1** |
| | **T4.4** | `GlobalChatExceptionHandler` & 3 kịch bản Graceful Degradation (Circuit Breaker / Alert / Priority Sync) | `backend-architect` | `edusense-security-reviewer` | **P1** |
| **Phase 5** | **T5.1** | Design Brief & Kiểm duyệt UI trên Stitch / Design Tokens (`DESIGN.md`) | `ui-art-director` | `stitch-designer`, `ui-reviewer` | **P1** |
| | **T5.2** | UI Trang Chi tiết môn học (Layout 1 cột, Banner Syllabus) & Trang Chi tiết chương + Breadcrumb cố định | `vue-frontend-builder` | `ui-reviewer` | **P0** |
| | **T5.3** | UI Sinh đề 2 chế độ (4 bước) & Ngân hàng câu hỏi 3 Tab + Thông báo Fallback | `vue-frontend-builder` | `ui-reviewer` | **P0** |
| | **T5.4** | UI Chatbot hiển thị `citations`, `provider` & thông báo Graceful Degradation | `vue-frontend-builder` | `ui-reviewer` | **P1** |
| **Phase 6** | **T6.1** | Unit & Integration Tests toàn diện (Backend pytest & Frontend Vitest) | `test-engineer` | `code-reviewer` | **P0** |
| | **T6.2** | Kiểm toán Bảo mật, Giao diện & Nghiệm thu tổng thể trước bàn giao | `code-reviewer` | `edusense-security-reviewer`, `ui-reviewer` | **P0** |
