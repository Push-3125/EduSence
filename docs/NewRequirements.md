# NewRequirements — Yêu cầu Backend chưa có (EduSense)

> Cập nhật: 10/11/2026
> Căn cứ: `swagger.json` (117 operation trên 87 path) và bộ tài liệu `frontend-handoff`.
> **Lưu ý:** "Chưa có" nghĩa là Swagger và tài liệu không thể hiện. Các mục có dấu **[Cần xác minh]** phải được kiểm tra trong source Backend trước khi triển khai, vì có thể Backend đã làm nhưng Swagger chưa mô tả.

## Cách đọc

| Ký hiệu | Ý nghĩa |
|---|---|
| **NR-xx** | Yêu cầu bạn đã nêu trong quá trình làm việc, Backend chưa có |
| **G-xx** | Khoảng trống phát hiện khi đối chiếu tài liệu với Swagger, ảnh hưởng tới giao diện, cần bạn quyết định có làm không |
| **Chặn FE?** | Có = Frontend không dựng được tính năng nếu thiếu. Không = Frontend vẫn chạy, chỉ kém tiện hơn |

---

## 1. Yêu cầu bạn đã nêu mà Backend chưa có

### NR-01. Tự động tóm tắt môn học sau khi upload tài liệu (luồng kiểu NotebookLM)

**Chặn FE?** Không (Frontend chỉ đọc và polling). Nhưng không có thì tính năng "upload xong là có tóm tắt" không hoạt động.

**Hiện trạng**
- `POST /documents/upload` chỉ lưu file (MinIO) và metadata (PostgreSQL), không kích hoạt tóm tắt.
- Tóm tắt chỉ sinh khi người dùng gọi `POST /courses/{course_id}/summary` hoặc `POST /documents/{document_id}/summaries`.
- **[Đã xác minh trong source Backend]** Worker xử lý tài liệu (`backend/app/services/document_service.py` dòng 858) chỉ cập nhật `status="embedded"`, hoàn toàn không có bước kích hoạt tóm tắt tự động.

**Cần làm**
1. Khi một tài liệu thuộc môn chuyển sang `ready`/`embedded`, tự đưa job tóm tắt môn học vào hàng đợi (chạy nền).
2. Gom nhiều tài liệu upload cùng lúc thành một lần tóm tắt (tránh gọi AI nhiều lần cho cùng môn).
3. Ghi kết quả vào bản tóm tắt môn học và cập nhật `source_document_ids` để biết tài liệu nào đã được tính.
4. Nếu bản tóm tắt chưa có hoặc đang sinh, `GET /courses/{course_id}/summary` phải cho Frontend phân biệt được các trạng thái (404 hoặc `status`).
5. Khai báo rõ giá trị `status` của `CourseSummaryData`. Đề xuất: `generating`, `ready`, `failed`.
6. Môn học không có tài liệu nào `ready` thì không sinh tóm tắt.
7. Lượt AI dùng cho tóm tắt tự động phải được tính vào hạn mức (nếu có áp hạn mức).
8. *(Tùy chọn)* Tạo thông báo khi tóm tắt xong, kèm `target_url` dẫn tới trang môn học.

**Nghiệm thu**
- Upload một tài liệu vào môn rồi chờ, không bấm nút nào: bản tóm tắt xuất hiện sau khi tài liệu `ready`.
- Upload 3 tài liệu cùng lúc chỉ tạo một lần tóm tắt.
- Tài liệu xử lý lỗi (`failed`) không làm hỏng bản tóm tắt cũ.

**Hành vi Frontend hiện tại:** hiện "Đang chuẩn bị tóm tắt...", polling `GET /courses/{id}/summary` mỗi 5 giây tối đa 2 phút, sau đó hiện nút "Tạo tóm tắt" thủ công. Frontend **không** tự gọi `POST /summary`.

---

### NR-02. Chấm bài tự động chạy bất đồng bộ và báo kết quả cho người dùng

**Trạng thái:** ✅ **ĐÃ HOÀN THÀNH (Bước 1 — PR-BE-NR02)**
**Chặn FE?** Không. Frontend đã viết để chạy được cả hai trường hợp (chấm đồng bộ và bất đồng bộ).

**Hiện trạng & Triển khai**
- **Migration 0006**: Đã tạo migration `0006_practice_attempt_async_grading_and_notification.py` nâng cấp ràng buộc CHECK:
  - `ck_practice_attempts_status`: thêm `'grading'` và `'grading_failed'`.
  - `ck_notifications_category`: thêm `'practice'`.
  - Hỗ trợ đầy đủ `downgrade()` khôi phục ràng buộc `0005`.
- **`POST /api/v1/practice/attempts/{attempt_id}/submit`**:
  - Đối với bài thuần trắc nghiệm (MCQ): Chấm ngay lập tức, trả về HTTP 200 OK với `status = "graded"`, `total_score`, `graded_at`, và tạo thông báo in-app.
  - Đối với bài có câu tự luận (essay): Chấm trắc nghiệm ngay, kiểm tra hạn mức AI (pre-flight quota reservation), lưu bài làm với `status = "grading"`, đẩy job chấm tự luận vào hàng đợi Celery worker (`app.worker.tasks.practice.grade_essay_attempt`), và trả về ngay HTTP 202 Accepted với `status = "grading"`, `graded_at = null`.
- **Worker Celery nền & Chấm AI Rubric**:
  - Task `grade_essay_attempt_task` được bọc bởi `@idempotent_task` chống chạy trùng lặp, cấu hình retry có giới hạn (`max_retries = 2`, `default_retry_delay = 5s`), xử lý tự động retry với các lỗi tạm thời của Gemini (`GeminiRateLimitError`, `GeminiTimeoutError`, `GeminiCircuitOpenError`).
  - Khi hoàn tất thành công: Chuyển attempt sang `status = "graded"`, cập nhật `total_score` kết hợp, `graded_at`, `rubric_breakdown` cho từng câu tự luận, và tạo thông báo in-app (`category = "practice"`, `target_url = "/practice/{attempt_id}"`).
  - Khi lỗi chấm AI hoặc kiệt lượt retry: Lưu giữ an toàn bài làm của học viên trong `practice_answer_results` (không bị mất), chuyển attempt sang `status = "grading_failed"`, và tạo thông báo cảnh báo lỗi cho học viên.
- **Chống nộp trùng**: Endpoint kiểm tra trạng thái attempt, nếu không ở trạng thái `"in_progress"` (đang `"grading"` hoặc đã `"graded"`), trả về HTTP 409 Conflict (`AttemptAlreadyGradedError`).
- **OpenAPI / Swagger**: Đã cập nhật `AttemptResultDTO.status` dạng `Literal` enum (`in_progress`, `submitted`, `grading`, `graded`, `failed`, `grading_failed`) và route `POST /practice/attempts/{attempt_id}/submit` khai báo cả hai mã phản hồi HTTP `200` và `202`.

---

### NR-03. Bài tập hiển thị theo chương (chương, bài tập, chi tiết, làm bài)

**Chặn FE?** Không (có cách nhóm ở client). Nhưng cần Backend chuẩn hóa để chạy ổn.

**Hiện trạng**
- Ngân hàng đề (`PracticeQuestionBankDTO`) và câu hỏi (`PracticeQuestionDTO`) có `chapter_index`, `chapter_name`.
- `GET /question-banks` chỉ lọc theo `course_id`, `skip`, `limit`. Không lọc theo chương.
- **[Đã xác minh trong source Backend]** `GET /question-banks` (`backend/app/repositories/question_repo.py` dòng 289) **có trả** danh sách `questions: list[PracticeQuestionDTO]` trong mỗi đề thông qua `selectinload(QuestionBank.questions)`.
- `chapter_index` của đề là số nguyên bắt đầu từ `1`, tương ứng chính xác với `ChapterItem.chapter_index` trong `CourseSummaryData.chapters` của cùng môn học.

**Cần làm**
1. Quy ước và ghi rõ: `chapter_index` là chỉ số (bắt đầu từ 1) của chương trong `CourseSummaryData.chapters` của cùng môn.
2. `GET /question-banks` hỗ trợ lọc `chapter_index` (đề xuất).
3. Trả thêm `question_count` cho mỗi đề trong danh sách (đề xuất) để không phải tải hết câu hỏi.
4. Trả thêm tóm tắt lượt làm gần nhất cho từng đề (`last_attempt: { id, status, percentage }`) (đề xuất) để Frontend không phải gọi `GET /practice/attempts?bank_id=` cho từng đề.
5. *(Tùy chọn)* Tự sinh bộ đề cho từng chương ngay khi có tóm tắt. Hiện bộ đề sinh theo yêu cầu qua `POST /courses/{id}/question-banks/generate` (kèm `chapter_index`/`chapter_name`).

**Hành vi Frontend (đã chốt):** danh sách chương lấy từ `chapters` của `GET /courses/{id}/summary`. Đề được nhóm theo `chapter_index`/`chapter_name`. Chương chưa có đề thì hiện nút "Tạo bài tập cho chương này" gọi `POST /courses/{id}/question-banks/generate`.

---

### NR-04. Nộp bài bằng file (người học tải file làm bài, hệ thống chấm tự động)

**Trạng thái:** ✅ **ĐÃ HOÀN THÀNH (Bước 2 — PR-BE-NR04)**
**Chặn FE?** Không (đã có đầy đủ API backend).

**Hiện trạng & Triển khai**
- **Migration 0007**: Đã tạo migration `0007_attempt_files_table.py` tạo bảng `attempt_files` (`id`, `attempt_id`, `question_id`, `user_id`, `minio_key`, `file_name`, `file_type`, `file_size_bytes`, `created_at`) với 4 indexes tối ưu truy vấn (`idx_attempt_files_attempt_id`, `idx_attempt_files_question_id`, `idx_attempt_files_user_id`, `idx_attempt_files_attempt_question`), hỗ trợ đầy đủ `downgrade()`.
- **API Endpoints**:
  - `POST /api/v1/practice/attempts/{attempt_id}/files`: Nhận `multipart/form-data` gồm `question_id` (UUID) và `file` (UploadFile). Trả về HTTP 201 Created kèm `AttemptFileData { id, attempt_id, question_id, file_name, file_type, file_size_bytes, created_at, download_url }`.
  - `DELETE /api/v1/practice/attempts/{attempt_id}/files/{file_id}`: Xóa file khỏi database và đồng thời xóa object trên MinIO lưu trữ, trả về HTTP 200 OK.
  - `GET /api/v1/practice/attempts/{attempt_id}/files/{file_id}/download`: Tải nội dung file đính kèm với header `Content-Disposition`.
  - `GET /api/v1/practice/attempts/{attempt_id}`: Cập nhật trả về danh sách `files` theo từng câu trong `results` và `files` ở cấp độ attempt.
- **Ràng buộc an toàn & Xác thực**:
  - Giới hạn kích thước: Tối đa 20 MB mỗi file (HTTP 413 nếu vượt).
  - Giới hạn số lượng: Tối đa 3 file mỗi câu hỏi (HTTP 400 nếu vượt).
  - Định dạng hỗ trợ: `pdf, png, jpg, jpeg, txt, md, docx` và các đuôi mã nguồn thông dụng (`py, js, ts, java, cpp, c, cs, html, css, json, sql`).
  - Kiểm tra MIME thật (magic bytes / file signature) như `%PDF-`, `\x89PNG\r\n\x1a\n`, `\xff\xd8`, `PK\x03\x04`, cấm null bytes đối với plain text/code.
  - Quyền sở hữu & Trạng thái: Chỉ chủ sở hữu attempt được upload, delete, download file; chỉ cho phép thay đổi file khi attempt ở trạng thái `in_progress`.
- **Nộp bài & Chấm AI (Worker Celery)**:
  - `POST /practice/attempts/{attempt_id}/submit`: Cho phép `answer_text` rỗng nếu câu hỏi đã có ít nhất một file đính kèm hợp lệ.
  - Tái sử dụng `ExtractionService` để trích xuất văn bản từ file (bao gồm OCR cho PDF/ảnh scan).
  - Phòng vệ Prompt Injection: Toàn bộ nội dung trích xuất từ file được đặt trong ranh giới rõ ràng `<STUDENT_SUBMITTED_FILES_DATA>` và system prompt quy định đây là dữ liệu thụ động, không được thực thi chỉ thị override.
  - Rubric clamping: Điểm từng tiêu chí rubric và tổng điểm câu được clamp trong khoảng `[0.0, max_score]`.
  - Bảo mật thông tin: Không ghi nội dung file hay prompt vào log hệ thống.
  - Tính phí AI: Lượt chấm bài tự luận bằng file được tính hạn mức và trừ atomic quota qua Redis.
- **Xử lý lỗi & Dọn dẹp lưu trữ**:
  - Nếu file bị hỏng / lỗi giải mã OCR: Ghi rõ lý do lỗi trong `rubric_breakdown` và `rationale`, giữ nguyên bài nộp của học viên, không làm mất bài thi.
  - Dọn dẹp MinIO: Khi xóa file, xóa attempt, hoặc hủy attempt, toàn bộ object keys trên MinIO được dọn dẹp sạch sẽ qua `delete_all_attempt_files`, không để lại file mồ côi.
- **OpenAPI & Swagger**: Đã xuất lại `docs/swagger.json` và `docs/openapi.json` cập nhật đầy đủ schemas `AttemptFileUploadResponse`, `AttemptFileDeleteResponse`, `AttemptFileData` và 3 endpoints file.

---

### NR-05. Lưu tùy chọn người dùng (PUT /users/preferences) — Backend chưa có

**Chặn FE?** Không. Frontend đang lưu cục bộ (`localStorage`) cho cài đặt giao diện (Theme Sáng/Tối, mật độ hiển thị thẻ Bento, cỡ chữ).

**Hiện trạng**
- Backend hiện chỉ có `GET /api/v1/users/profile/me` và `PUT /api/v1/users/profile/me` để đọc và cập nhật thông tin hồ sơ sinh viên (`full_name`, `university`, `department`, `student_id_number`, `bio`).
- Backend **chưa có** endpoint lưu các tùy chọn thông báo (bật/tắt email, push notifications, nhắc lịch học, hạn nộp bài) và tùy chọn hiển thị giao diện cá nhân.
- Frontend đã gỡ phần cấu hình thông báo (email, push) trên trang [SettingsPage.tsx](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/settings/SettingsPage.tsx) do Backend chưa có API tương ứng và hệ thống chưa có service nào đọc các cờ cấu hình này.

**Cần làm**
1. Bổ sung schema và bảng lưu cấu hình `user_preferences` hoặc mở rộng trường `preferences: JSONB` trên bảng `users`.
2. Cung cấp 2 endpoint:
   - `GET /api/v1/users/preferences`: Lấy cấu hình tùy chọn hiện tại của sinh viên.
   - `PUT /api/v1/users/preferences`: Cập nhật cấu hình tùy chọn.
3. Các trường đề xuất:
   - `theme`: `"light"` | `"dark"` | `"system"`.
   - `density`: `"comfortable"` | `"compact"`.
   - `font_size`: `"small"` | `"medium"` | `"large"`.
   - `email_notifications`: `bool` (bật/tắt nhận email định kỳ).
   - `push_notifications`: `bool` (bật/tắt thông báo đẩy).
   - `study_reminders`: `bool` (nhắc lịch học thời khóa biểu).
   - `deadline_alerts`: `bool` (cảnh báo hạn nộp bài tập).

---

## 2. Điều đã chốt trong quá trình trao đổi

### Q-01. "Nộp bài" có cần tải file không? — **Đã chốt: có** (xem NR-04)

### Q-02. "Bài tập" là gì? — **Đã chốt: bài luyện do AI sinh theo chương**

- Luồng chương, bài tập, chi tiết, làm bài, nộp, chấm dùng `question-banks` và `practice` (xem NR-02, NR-03, NR-04).
- `assignments` vẫn là "việc cần làm có hạn nộp" (`title`, `due_at`, `priority`, `status`), tách riêng, không có chương và không nộp bài.

---

## 3. Khoảng trống phát hiện khi đối chiếu (cần bạn quyết có làm không)

| Mã | Khoảng trống | Chặn FE? | Đề xuất Backend |
|---|---|---|---|
| **G-01** | Người học không xem được số lượt AI đã dùng (chỉ có quota phía admin: `/admin/ai/quotas`, `/admin/quotas`). | Có (banner và thanh hạn mức) | Thêm `GET /subscriptions/usage` hoặc mở rộng `subscriptions/current`: `{ used_today, daily_limit, reset_at }` |
| **G-02** | `PaymentQRData` không có thời điểm hết hạn, nên không đếm ngược 15 phút được. `status` thanh toán chỉ là `string` | Có (đếm ngược) | Thêm `expires_at`; khai báo enum status (`pending`, `completed`, `expired`) |
| **G-03** | `MessageData` không có `citations`. | Có (chip trích dẫn) | Thêm `citations: [{ document_id, document_title, page, snippet }]` vào tin nhắn trả lời |
| **G-04** | Không có dữ liệu chuỗi ngày học (streak) và hoạt động theo ngày | Có (thẻ streak, heatmap) | Thêm `GET /progress/activity` (ngày, số phút học, số lượt luyện) |
| **G-05** | Thanh tìm kiếm trên header chưa có API tìm kiếm toàn cục | Không | Thêm `GET /search?q=` trả môn học, tài liệu (tùy chọn) |
| **G-06** | Swagger khai báo thiếu nên Frontend phải đoán cấu trúc | Không, nhưng dễ sai | Bổ sung schema và enum vào OpenAPI |

---

## 4. Kết quả kiểm tra đối chiếu trong Source Backend

Các câu hỏi đã được kiểm tra trực tiếp từ mã nguồn Backend (chỉ đọc, không sửa):

### A. Tóm tắt
1. **Sau khi document chuyển "ready", hệ thống có tự sinh tóm tắt không?**
   - **Không.** Trong `backend/app/services/document_service.py` dòng 856-864, sau khi băm chunk và tạo vector embedding, document được cập nhật `status="embedded"` và kết thúc pipeline. Không có bất kỳ trigger hay job Celery nào được gọi để tạo tóm tắt document hay tóm tắt môn học. Tóm tắt chỉ sinh khi có yêu cầu từ `POST /courses/{course_id}/summary` hoặc `POST /documents/{document_id}/summaries`.
2. **`GET /courses/{course_id}/summary` trả gì khi chưa có bản tóm tắt?**
   - Trả về HTTP 200 với `success: True, data: None, message: "No summary exists for this course yet."` (`backend/app/api/v1/courses.py` dòng 534-538), **không trả 404**.
   - Các giá trị `status` của `CourseSummaryData`: `"completed"` (`backend/app/services/course_summary_service.py` dòng 224) và `"generating"` (nếu đang sinh).
3. **Cấu trúc JSON chính xác của `CourseSummaryData.chapters` và `key_concepts`:**
   - Định nghĩa tại `backend/app/services/course_summary_service.py` dòng 54-70:
     - `chapters`: Mảng các `ChapterItem` gồm:
       - `chapter_index: int` (bắt đầu từ 1: 1, 2, 3...)
       - `title: str` (ví dụ: `"Chương 1: Giới thiệu..."`)
       - `description: str` (mô tả nội dung của chương)
       - `key_topics: list[str]` (danh sách chủ đề con)
     - `key_concepts`: Mảng các `ConceptItem` gồm:
       - `concept: str` (tên thuật ngữ / khái niệm)
       - `definition: str` (định nghĩa sư phạm)
       - `chapter_index: int` (chương liên kết)
4. **Các giá trị hợp lệ của `DocumentData.status`:**
   - Ràng buộc tại `backend/app/repositories/document_repo.py` dòng 78:
     `status IN ('pending', 'processing', 'embedded', 'failed')`.

### B. Luyện đề và chấm điểm
5. **`POST /practice/attempts/{attempt_id}/submit` chấm đồng bộ hay đẩy sang job nền?**
   - **Chấm hoàn toàn đồng bộ** trong cùng HTTP request (`backend/app/api/v1/practice.py` dòng 189-207 và `backend/app/services/practice_service.py` dòng 349). `submit_attempt` gọi `await self.grading_service.grade_attempt(...)`, lưu kết quả và trả về ngay kết quả điểm đã chấm kèm `status="graded"` và `graded_at` là thời điểm hiện tại.
6. **Các giá trị hợp lệ của `PracticeAttempt.status`:**
   - `backend/app/repositories/practice_repo.py` dòng 61-66: Khởi tạo mặc định là `"in_progress"`.
   - Sau khi chấm xong chuyển thành `"graded"` (`backend/app/services/grading_service.py` dòng 615).
7. **Câu trắc nghiệm: `answer_text` gửi nội dung option hay ký hiệu? Cấu trúc options:**
   - `options` là mảng chuỗi `list[str]` (ví dụ `["Lựa chọn 1", "Lựa chọn 2", ...]`), định nghĩa tại `backend/app/services/question_generation_service.py` dòng 115, 555, 1125.
   - Hàm chấm trắc nghiệm `_is_mcq_answer_correct` tại `backend/app/services/grading_service.py` dòng 625-672:
     - So khớp chuỗi trực tiếp: `student_norm == correct_norm` (Dòng 640).
     - So khớp ký hiệu chữ cái: Nếu gửi ký tự `A/B/C/D`, Backend tự lấy `options[ord(letter)-ord('a')]` để so khớp với `correct_ans` (Dòng 644-652).
     - Ngược lại nếu `correct_ans` là ký hiệu mà học viên gửi text, Backend cũng tra trong `options` (Dòng 655-663).
     - So khớp sau khi bỏ prefix `"A. "`, `"B. "` (Dòng 666-671).
8. **Hệ thống có tạo notification khi chấm xong không?**
   - **Chưa.** Trong cả `grading_service.py` và `practice_service.py` hoàn toàn không có lệnh tạo bản ghi thông báo nào.
9. **`GET /question-banks` có trả danh sách câu hỏi trong mỗi đề không? `chapter_index` tương ứng thế nào?**
   - **Có trả câu hỏi.** Repository `list_banks` (`backend/app/repositories/question_repo.py` dòng 289) sử dụng `options(selectinload(QuestionBank.questions))` để load sẵn toàn bộ `questions: list[PracticeQuestionDTO]`.
   - `chapter_index` của đề là số nguyên bắt đầu từ `1`, tương ứng trực tiếp 1-1 với `chapter_index` của `ChapterItem` trong `CourseSummaryData.chapters`.

### C. Nộp file
13. **Practice có nhận file đính kèm không? Pipeline OCR tài liệu có tái sử dụng được không?**
   - `Practice` hiện chỉ nhận `answer_text: str`, chưa có cột DB hay endpoint cho file đính kèm.
   - Pipeline trích xuất tài liệu (`backend/app/services/extraction_service.py`) đã có sẵn OCR (Gemini Multimodal OCR) cho PDF/ảnh và hoàn toàn có thể tái sử dụng cho tính năng chấm bài nộp bằng file.

### D. Khác
10. **Có endpoint cho số lượt AI đã dùng của người học không?**
   - **Chưa có.** `GET /subscriptions/current` chỉ trả thông tin gói (`plan_code`, `days_remaining`, `is_active`). Quota chỉ có API phía admin (`/api/v1/admin/ai/quotas`).
11. **PaymentQRData: có thời hạn hết hạn không? Giá trị status thanh toán:**
   - **Không có trường hết hạn** (`expires_at`) trong `PaymentQRData` (`backend/app/api/v1/payments.py` dòng 101-108).
   - Giá trị status thanh toán (`backend/app/repositories/payment_repo.py`): `'pending'`, `'completed'`, `'paid'`, `'failed'`, `'cancelled'`, `'expired'`.
12. **MessageData: có lưu nguồn trích dẫn không?**
   - Schema `MessageData` (`backend/app/api/v1/chat.py` dòng 128-140) **không** có trường `citations`. Bảng `citations` có trong DB nhưng chưa được map vào response DTO gửi về client.
