# Báo cáo Kiểm toán Mã nguồn Toàn diện EduSense (Ponytail Review)

**Phạm vi kiểm toán:** 2 commit nâng cấp gần nhất `eba5662` (*YC 1, YC 4, YC 5 — Tóm tắt, Chỉnh sửa trực tiếp & CLO*) và `a327d36` (*YC 1–13, Failover AI 3 tầng & Local Ollama* — 96 file, +17.228 / −1.779 dòng) cùng toàn bộ mã nguồn liên kết (caller, repository, Celery worker, migration `0015`–`0018`, cấu hình Docker và giao diện Vue 3), đối chiếu trực tiếp với [edusense_upgrade_spec.md](file:///d:/capcap/EduSence/docs/edusense_upgrade_spec.md) và [AGENTS.md](file:///d:/capcap/EduSence/AGENTS.md).

**Tải vận hành giả định:** Hệ thống SaaS hỗ trợ tự học đại học đa người dùng triển khai bằng Docker Compose (`WEB_CONCURRENCY=2` uvicorn worker + `celery -c 2` = 4 tiến trình hệ điều hành độc lập), hàng chục đến hàng trăm sinh viên truy cập đồng thời, tài liệu PDF tới 50 MB / 500 trang, hội thoại chat dài (>50 tin nhắn), và chạy Local Ollama trên CPU (`qwen2.5:3b`).

---

## 1. Tổng quan Đánh giá

**Thay đổi này làm gì:** Nâng cấp đồng bộ hệ thống EduSense theo 13 yêu cầu (YC 1–13) và ràng buộc UI/UX: chỉnh sửa trực tiếp bản tóm tắt, xử lý tài liệu lớn theo Map-Reduce có checkpoint, đếm token chính xác bằng `tiktoken` kèm ngân sách token 2 cấp, 3 chế độ tóm tắt theo tiến độ học, quản lý & trích xuất Chuẩn đầu ra (CLO), tầng Dense Embedding nội bộ 384 chiều (`intfloat/multilingual-e5-small`), chấm điểm ngữ nghĩa 3 tầng, log độ tin cậy minh bạch kèm cổng chặn RAG Chat, cá nhân hóa phần yếu và ôn bù 70/30, xuất file DOCX/PDF, sinh bài tập không khóa cứng có lọc trùng bằng embedding, và kiến trúc Failover AI 3 tầng (DeepSeek → Gemini → Local Ollama → Graceful Degradation).

**Kết luận cuối cùng (Verdict): FAIL** — Không nên đưa lên môi trường phát hành trước khi xử lý các lỗi Critical và High dưới đây. Mặc dù khung kiến trúc nền và nhiều thành phần rời rạc được thiết kế tốt (và Frontend vượt qua `vue-tsc`, `vite build` và 106/106 unit test), quá trình kiểm toán đã xác nhận **12 lỗi Nghiêm trọng (Critical)** và **21 lỗi Cao (High)** cùng **3 file test backend hiện có đang bị hỏng**. Nhiều tính năng YC mới chỉ chạy trong unit test độc lập mà chưa được nối vào luồng chạy thực tế (API/Celery), kèm theo lỗ hổng rò rỉ dữ liệu liên người dùng, XSS qua link trong Markdown, kiểm soát ngân sách token bị mở lọt (fail-open), cơ chế giới hạn đồng thời Ollama bị vô hiệu hóa hoàn toàn.

### Kết quả Lệnh Kiểm thử & Kiểm tra Tĩnh
| Kiểm tra | Kết quả | Ghi chú |
| :--- | :--- | :--- |
| `frontend`: `npm run lint` (`vue-tsc --noEmit`) | **ĐẠT** | Exit code 0 |
| `frontend`: `npm run build` (`vite build`) | **ĐẠT** | Build thành công trong 2.22s (có 1 cảnh báo nhỏ về dynamic/static import ở `ForbiddenPage.vue`) |
| `frontend`: `npm test` (`tsx --test src/**/*.test.ts`) | **LỖI (glob Windows)** | PowerShell không tự mở rộng glob `src/**/*.test.ts`; khi truyền danh sách file trực tiếp, **106/106 test đều ĐẠT** |
| `backend`: `pytest` / `ruff` / `mypy` | **Không chạy được tại chỗ** | Python 3.13 trên máy host không có virtualenv backend và container `edusense-backend` chỉ cài `requirements.txt` runtime (không cài dev tools). Kiểm tra tĩnh đã xác nhận **3 file test backend bị hỏng chắc chắn** khi chạy `pytest`. |

---

## 2. Các Yêu cầu Đã Xác nhận Hoạt động Đúng

| Hạng mục | Hành vi Đã Xác nhận Hoạt động trong Mã nguồn |
| :--- | :--- |
| **YC 1 (Chỉnh sửa trực tiếp — Backend & UI Môn học/Chương)** | Các endpoint `PATCH /api/v1/summaries/{summary_id}`, `PATCH /api/v1/courses/{course_id}/chapters/{chapter_id}/summary`, và `PATCH /api/v1/courses/{course_id}/summary` đều bắt buộc đăng nhập + kiểm tra chặt quyền sở hữu `user_id`/`course_id`, ghi đè trực tiếp `content`/`detailed_summary`/`overview`, cập nhật `is_edited=True`, `updated_at=NOW()` và chạy mượt trên `ChapterDetailPage.vue`, `CourseDetailPage.vue`. |
| **YC 2 (Polling Job & Thuật toán Batch độc lập)** | `GET /api/v1/jobs/{job_id}` kiểm tra chặt quyền sở hữu và trả đủ `progress_percent`, `completed_batches`, `total_batches`, `current_stage`, `status`. Các hàm `split_texts_into_token_batches`, `normalize_markdown_structure`, `postprocess_markdown_with_dedup` hoạt động đúng khi chạy riêng (chỉ chưa được nối vào worker thực tế). |
| **YC 3 (Schema Chi phí & Bảng Thống kê Usage)** | `GET /api/v1/usage/summary` lọc chặt theo `user_id` và khớp hoàn toàn schema với `frontend/src/api/usage.ts` và tab Thống kê chi phí trong `SettingsPage.vue`. Bộ tiền lọc `prefilter_document_pages` đã được nối vào `chunking_service.py`. |
| **YC 4 (3 Chế độ Tóm tắt & Cảnh báo Ghi đè)** | Chế độ `full_document` bị chặn trả HTTP 400 ở cả `SummaryService` và `CourseSummaryService`. Chế độ `chapter_cluster` tái sử dụng trực tiếp bản tóm tắt chương sẵn có với 0 lần đọc raw PDF. `summarize_chapter_current` chặn ghi đè bản đã sửa tay (`is_edited=True`) bằng HTTP 409 nếu chưa có `confirm_overwrite=True`. |
| **YC 5 (CRUD CLO, Trích xuất & Ánh xạ theo Chương)** | Toàn bộ 7 endpoint trong `clos.py` đều bắt buộc auth + kiểm tra quyền sở hữu `user_id`/`course_id`. Tóm tắt chương/cụm chương và sinh đề tùy chỉnh/môn học chỉ nạp đúng CLO của chương mục tiêu, lọc bỏ nhãn `[CLOx]` AI tự bịa, lưu `clo_ids` vào DB và hiển thị badge `[CLOx]` + banner nhắc thiếu CLO trên giao diện Vue. |
| **YC 6 & 7 (Dense Embedding & Khung Chấm 3 tầng)** | Đã xóa hoàn toàn thuật toán đếm từ `compute_ngram_overlap` khỏi code production. Tiền tố E5 `"query: "` / `"passage: "` được tự động gắn trong `embedding_adapter.py`. Hybrid BM25 chỉ rerank trên `top_k * 2` kết quả HNSW (không quét toàn bảng). Pipeline chấm 3 tầng (`accepted_synonyms` → cosine similarity → LLM rubric) giữ lại điểm chấm tức thì cho Trắc nghiệm/Tầng 1–2 và đánh dấu `pending_regrade` (HTTP 202) cho Tự luận khi AI gián đoạn. |
| **YC 8 (Cổng Chặn RAG < 0.35 & Badge Độ tin cậy)** | `evaluate_rag_gate` từ chối gọi LLM ngay khi `top_score < 0.35`, không có khoảng hở biên tại `0.495`; badge xanh/vàng/đỏ hiển thị đúng trên `ChatPage.vue` và `PracticeAttemptPage.vue`. |
| **YC 10 (Bảo mật Export DOCX & Khóa Đáp án)** | `ExportService` kiểm tra chặt `user_id` (trả 404 nếu không phải chủ sở hữu), khóa chế độ `with_answers` và xuất bản xem lại cho đến khi có lượt đã chấm (403), thoát ký tự XML trong ReportLab và đã cài sẵn font `fonts-dejavu-core` trong `backend/Dockerfile`. |
| **YC 12 & 13 (Lưới an toàn Tier 4 & Bảo vệ Key)** | Exception handler toàn cục cho `AllAIProvidersUnavailableError` trong `core/errors.py` chặn trả HTTP 500; `key_pool.py` băm API key trước khi log và `sanitize_error_message` che bí mật/cookie. |
| **Migration `0015`–`0018` & Phân tầng Router** | Chuỗi revision liền mạch (`0014` → `0018`), có `downgrade()` an toàn, migration `0017` tuân thủ đúng thứ tự `DROP INDEX → ALTER COLUMN TYPE vector(384) USING NULL → CREATE INDEX`, và không có router nào import repository trực tiếp. |

---

## 3. Lỗi, Lỗ hổng & Vấn đề Đã Xác nhận (Phân nhóm theo Mức độ)

Tất cả phát hiện được đánh số liên tục (`#1`–`#48`) để bạn dễ chọn sửa trực tiếp (ví dụ: *"sửa #1, #3 và #13"*).

### Nghiêm trọng — Critical (Bắt buộc sửa trước khi phát hành)

1. **`BatchSummaryService` & `batch_job_checkpoints` là mã chết (chưa nối vào hệ thống) và không commit checkpoint sau từng lô (`YC 2`)**
   - **Vị trí:** [summary_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/summary_tasks.py#L68-L124), [batch_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/batch_summary_service.py#L168-L315), [batch_checkpoint_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/batch_checkpoint_repo.py#L75-L107)
   - **Mô tả vấn đề:** `BatchSummaryService`, `BatchCheckpointRepository`, và `postprocess_markdown_with_dedup` **không có bất kỳ lời gọi nào trong toàn bộ `backend/app/`** (chỉ được gọi trong file unit test). Ngoài ra, `BatchCheckpointRepository.upsert_checkpoint()` chỉ gọi `session.flush()` mà không gọi `commit()`.
   - **Tại sao nghiêm trọng:** Tài liệu lớn thực tế không hề chạy Map-Reduce, không lưu checkpoint, không khử trùng lặp bằng Dense Embedding, và `GET /api/v1/jobs/{job_id}` luôn trả `completed_batches: 0, total_batches: 0`. Ngay cả khi nối vào worker mà không `commit()` từng lô, lỗi ở lô `k` sẽ rollback cả transaction và làm mất sạch checkpoint của lô `0..k-1`.
   - **Kịch bản thực tế:** Sinh viên bấm tóm tắt bất đồng bộ một giáo trình PDF 300 trang; worker gọi thẳng 1 request LLM khổng lồ, bị quá thời gian hoặc cắt cụt, không có dòng checkpoint nào được lưu và lần chạy lại phải làm từ đầu.
   - **Giải pháp đề xuất:** Nối `BatchSummaryService` + `BatchCheckpointRepository` vào `summary_tasks.py` cho tác vụ nhiều lô, gọi `commit()` sau mỗi `upsert_checkpoint` và cập nhật tiến độ job (`completed_batches`, `total_batches`, `current_stage`) vào `background_jobs.result`.

2. **Tự động retry tóm tắt bất đồng bộ luôn crash vì vi phạm ràng buộc PostgreSQL `CheckViolationError` (`YC 2`)**
   - **Vị trí:** [summary_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/summary_tasks.py#L144-L155), [job_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/job_repo.py#L37-L40) & [job_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/job_repo.py#L100-L103)
   - **Mô tả vấn đề:** Khi gặp lỗi AI có thể retry, `generate_summary_task` gọi `job_repo.update_job_status(..., status="pending")` rồi commit. Tuy nhiên `STATUS_TO_DB` chỉ ánh xạ `"running" → "processing"` và `"completed" → "succeeded"`, trong khi ràng buộc `ck_background_jobs_status` của DB chỉ cho phép `('queued', 'processing', 'succeeded', 'failed', 'cancelled')`.
   - **Tại sao nghiêm trọng:** Mọi lần tự động retry khi AI gián đoạn đều bị crash ngay bằng lỗi toàn vẹn DB trước khi kịp gọi `self.retry()`.
   - **Kịch bản thực tế:** Cloud AI trả HTTP 429/503 trong lúc tóm tắt nền; thay vì chờ 30 giây chạy lại, Celery task chết hẳn với `CheckViolationError`.
   - **Giải pháp đề xuất:** Đổi `status="pending"` thành `status="queued"` ở `summary_tasks.py:146` (và bổ sung ánh xạ `"pending": "queued"` trong `STATUS_TO_DB`).

3. **Semaphore giới hạn đồng thời Local Ollama bị khởi tạo mới ở mỗi request — vô hiệu hóa hoàn toàn (`YC 13`)**
   - **Vị trí:** [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L802-L815), [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L878-L882), [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L1014-L1018), [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L1818-L1837)
   - **Mô tả vấn đề:** `get_gemini_adapter()` để `self._ollama_adapter = None`, nên `_get_ollama_fallback()` tạo mới một `OllamaAdapter()` (kèm một `Semaphore(2)` mới tinh) cho **từng request**. Hơn nữa, semaphore trong RAM cũng không dùng chung giữa 4 tiến trình Docker (`WEB_CONCURRENCY=2` + `celery -c 2`).
   - **Tại sao nghiêm trọng:** Local Ollama chạy CPU (`qwen2.5:3b`) không hề được bảo vệ chống quá tải khi chuyển dự phòng hoặc vượt ngân sách.
   - **Kịch bản thực tế:** Cloud AI gặp sự cố lúc 15 sinh viên đang chat/chấm bài; cả 15 request đều tạo `OllamaAdapter` riêng, tự chiếm slot 1/2 và dồn cùng lúc vào Ollama gây treo CPU / OOM / timeout 75 giây.
   - **Giải pháp đề xuất:** Cache duy nhất 1 `self._ollama_adapter` (và `self._deepseek_adapter`) trên `GeminiAdapter`, đồng thời dùng Redis semaphore/lease nguyên tử (TTL = `ollama_timeout_seconds + 10`) để giới hạn `OLLAMA_MAX_CONCURRENCY` trên toàn cụm tiến trình.

4. **Kiểm tra Ngân sách Token Ngày bị Fail-OPEN khi Redis sập (Vi phạm Invariant 7 & `YC 3`)**
   - **Vị trí:** [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L335-L347), [summary_service.py](file:///d:/capcap/EduSence/backend/app/services/summary_service.py#L545-L564), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L416-L428)
   - **Mô tả vấn đề:** `TokenBudgetService.check_and_reserve_daily_tokens()` ném `TokenBudgetUnavailableError` khi Redis lỗi, nhưng cả 3 nơi gọi đều `except TokenBudgetUnavailableError` rồi nuốt lỗi (`return False, "none"` / `pass`) và cho chạy tiếp Cloud LLM.
   - **Tại sao nghiêm trọng:** Trái trực tiếp với `AGENTS.md` §5 (*"if Redis is down, fail closed"*) và YC 3.
   - **Kịch bản thực tế:** Container Redis khởi động lại hoặc mất kết nối; mọi yêu cầu gọi Cloud LLM trả phí vẫn chạy thoải mái không có chốt chặn chi phí.
   - **Giải pháp đề xuất:** Xóa các khối nuốt `TokenBudgetUnavailableError` và đăng ký handler trả HTTP 503 trong `app/core/errors.py`.

5. **Ngân sách Token Ngày bị bỏ qua ở 6 Service AI + toàn bộ Worker, và bị tính GẤP ĐÔI ở 3 Service có kiểm tra (`YC 3`)**
   - **Vị trí:** [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py#L52), [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py#L372-L416), [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py#L454-L474), [usage_logger.py](file:///d:/capcap/EduSence/backend/app/providers/usage_logger.py#L506-L515); bị bỏ qua tại [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1723), [course_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/course_summary_service.py#L537), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L623), [assignment_service.py](file:///d:/capcap/EduSence/backend/app/services/assignment_service.py#L702), [study_plan_service.py](file:///d:/capcap/EduSence/backend/app/services/study_plan_service.py#L355), [chapter_service.py](file:///d:/capcap/EduSence/backend/app/services/chapter_service.py#L782), [summary_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/summary_tasks.py#L83-L94), [practice_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/practice_tasks.py#L104-L114), [assignment_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/assignment_tasks.py#L77-L86)
   - **Mô tả vấn đề:** (a) Ở Chat/Summary/Grading: trước khi gọi AI cộng trước `estimated_tokens` vào Redis, sau khi xong `AIUsageLogger.log_ai_call` lại gọi `record_daily_tokens(actual_tokens)` cộng thêm 1 lần nữa thay vì gọi `reconcile_actual_tokens()` (hàm này bị bỏ không, không ai gọi) → tính gần gấp đôi token thật. (b) 6 service AI lớn khác và toàn bộ Celery worker hoàn toàn không inject hoặc kiểm tra `TokenBudgetService`.
   - **Tại sao nghiêm trọng:** Sinh viên dùng Chat/Chấm bài bị ép đẩy sang Ollama sớm khi mới dùng ~50% ngân sách, trong khi người đã vượt ngân sách vẫn gọi Cloud LLM không giới hạn qua Sinh đề, Tóm tắt môn, Trích CLO, Study Plan, Bài tập và các worker nền.
   - **Giải pháp đề xuất:** Gom kiểm tra đặt chỗ ngân sách + `reconcile_actual_tokens(estimated, actual)` vào một lớp dùng chung tại biên gọi AI cho toàn bộ service và Celery worker, và bỏ cộng trùng `record_daily_tokens` trong `usage_logger.py`.

6. **Truy vấn Vector RAG bị Crash `TypeError: float(None)` khi gặp Embedding `NULL` sau Migration `0017` (`YC 6 & 7`)**
   - **Vị trí:** [chunk_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/chunk_repo.py#L307-L338), [0017_yc2_3_6_7_8_9_11_upgrade.py](file:///d:/capcap/EduSence/backend/migrations/versions/0017_yc2_3_6_7_8_9_11_upgrade.py#L38-L42), được gọi với `min_similarity=0.0` từ [chat_provider.py](file:///d:/capcap/EduSence/backend/app/providers/chat_provider.py#L192), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L724), và [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L1305)
   - **Mô tả vấn đề:** Migration `0017` đổi `document_chunks.embedding` sang `vector(384) USING NULL`, nhưng `search_similar_chunks` không lọc `DocumentChunk.embedding.is_not(None)`. Khi gọi với `min_similarity=0.0`, PostgreSQL trả về `NULL` cho `1.0 - (NULL <=> query_embedding)` và dòng `float(row[1])` nổ `TypeError`.
   - **Tại sao nghiêm trọng:** Làm chết HTTP 500 toàn bộ tính năng RAG Chat và chấm tự luận ngay sau khi chạy migration `0017` cho đến khi toàn bộ chunk cũ được re-embed xong.
   - **Giải pháp đề xuất:** Thêm điều kiện `DocumentChunk.embedding.is_not(None)` vào `.where(...)` tại `chunk_repo.py:314-317`.

7. **Truy vấn Vector không lọc `user_id` trong `GradingService` VÀ Lỗ hổng Rò rỉ Câu hỏi Liên người dùng trong `query_global_pool` (Bảo mật / Invariants 2, 6, 9)**
   - **Vị trí:** [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1994-L2013) và [question_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/question_repo.py#L1069-L1160) (gọi từ [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1997-L2028))
   - **Mô tả vấn đề:** (a) `_build_question_rationale` viết thẳng câu `select(...)` SQLAlchemy trong tầng Service (vi phạm Invariant 2) với **không có điều kiện `Document.user_id == user_id`** và không lọc `embedding.is_not(None)`. (b) `query_global_pool` (Priority 2) tìm câu hỏi trên toàn hệ thống theo tên/mã môn học (`Course.course_code` / `Course.name`) mà **không lọc `user_id`**.
   - **Tại sao nghiêm trọng:** Vi phạm `AGENTS.md` §5–§6 và đặc tả §1.2 (Tenant Isolation). Câu hỏi sinh từ tài liệu riêng hoặc bản tóm tắt tự sửa tay của Sinh viên A có thể bị trả về cho Sinh viên B chỉ vì đặt trùng tên môn `"Giải tích 1"` / `"MAT101"`.
   - **Giải pháp đề xuất:** Chuyển truy vấn trong `_build_question_rationale` sang `DocumentChunkRepository` có bắt buộc `user_id` + `embedding.is_not(None)`. Khóa chặt `query_global_pool` theo `user_id` (hoặc gỡ Priority 2 liên người dùng nếu chưa có sự đồng ý chính thức của PO về ngân hàng chia sẻ ẩn danh).

8. **Tạo lại bài tập Âm thầm XÓA SẠCH câu hỏi cũ & Xóa dây chuyền Lịch sử điểm đã chấm (`YC 11`)**
   - **Vị trí:** [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1325-L1351), [question_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/question_repo.py#L438-L474), [question_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/question_repo.py#L570-L585)
   - **Mô tả vấn đề:** `_resolve_or_create_bank` mặc định `allow_duplicate=False`, tìm bộ đề trùng `(user_id, name, course_id, source_type)` rồi gọi `clear_bank_questions(dup.id)` → `DELETE FROM questions WHERE question_bank_id = dup.id`.
   - **Tại sao nghiêm trọng:** Phá hủy toàn bộ câu hỏi cũ, xóa sạch vector `question_embedding` (làm vô hiệu lọc trùng YC 11 cho lần sau) và kích hoạt `ON DELETE CASCADE` xóa sạch các bản ghi `practice_answer_results` — làm mất lịch sử chấm bài và hỏng thống kê phần yếu YC 9.
   - **Giải pháp đề xuất:** Đổi mặc định `allow_duplicate=True` để mỗi lần sinh mới tạo một bộ đề riêng (thêm số thứ tự/timestamp), giữ nguyên toàn bộ câu hỏi cũ, embedding và lịch sử điểm.

9. **`WeaknessService` Không bao giờ được gọi sau khi chấm bài & Chế độ Ôn bù 70/30 chưa được triển khai (`YC 9`)**
   - **Vị trí:** [practice_service.py](file:///d:/capcap/EduSence/backend/app/services/practice_service.py#L687-L774), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1155-L1896), [practice_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/practice_tasks.py#L87-L128), [weakness_service.py](file:///d:/capcap/EduSence/backend/app/services/weakness_service.py#L300-L325), [PracticePage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticePage.vue#L53-L70)
   - **Mô tả vấn đề:** (a) Cả chấm đồng bộ (`grade_attempt`) lẫn chấm nền Celery (`process_background_grading`) đều không gọi `WeaknessService.recalculate_and_get_analysis()` hay `boost_study_plan_with_weaknesses()`. (b) URL gợi ý truyền `?mode=weakness_70_30&chapter_ids=...`, nhưng `PracticePage.vue` chỉ đổi `difficulty` sang `'easy'`; cả Frontend lẫn Backend không hề chia tỷ lệ 70% phần yếu + 30% củng cố hay tăng dần độ khó.
   - **Tại sao nghiêm trọng:** Nếu sinh viên làm bài `< 60%` rồi làm lại ngay đạt `66%` mà chưa kịp mở trang `/progress/weaknesses` ở giữa, DB chưa từng lưu `is_weak=True` (`previously_weak=False`), khiến quy tắc trễ (chỉ gỡ nhãn yếu khi đạt `>= 75%`) bị bỏ qua hoàn toàn.
   - **Giải pháp đề xuất:** Gọi `WeaknessService` ngay sau `save_answer_results(..., status="graded")` ở cả luồng sync và async (và tính `previously_weak` theo trình tự thời gian từ lịch sử làm bài). Bổ sung hỗ trợ `weak_chapter_ids` / `mode="weakness_70_30"` trong `GenerateCustomQuestionsRequest` và `PracticePage.vue`.

10. **Tính năng Xuất PDF bị Chặn cứng bằng HTTP 400 ở Backend & Bỏ thiếu ở Frontend (`YC 10`)**
    - **Vị trí:** [question_banks.py](file:///d:/capcap/EduSence/backend/app/api/v1/question_banks.py#L1027-L1031), [practice.py](file:///d:/capcap/EduSence/backend/app/api/v1/practice.py#L543-L547), [questionBanks.ts](file:///d:/capcap/EduSence/frontend/src/api/questionBanks.ts#L186-L195), [practice.ts](file:///d:/capcap/EduSence/frontend/src/api/practice.ts#L119-L124)
    - **Mô tả vấn đề:** Cả 2 endpoint xuất file đều chặn `format != "docx"` bằng HTTP 400 mặc dù `ExportService._render_pdf` và `fonts-dejavu-core` đã được cài đặt sẵn, còn Frontend hardcode `?format=docx`.
    - **Tại sao nghiêm trọng:** Vi phạm trực tiếp YC 10 và Tiêu chí nghiệm thu #8 (*hỗ trợ cả PDF và DOCX*). Đồng thời làm `_render_pdf` thành code chưa từng chạy (che giấu lỗi `#27` bên dưới).
    - **Giải pháp đề xuất:** Sửa `#27` trước (`registerFontFamily`, chuẩn hóa cột bảng PDF, lọc ký tự điều khiển XML), sau đó gỡ chặn `if format != "docx"` ở 2 router và thêm tùy chọn xuất `PDF` / `DOCX` trên giao diện.

11. **Luồng Gợi ý Tạo Bài tập Tổng kết môn 1 lần (`final_exam_prompted_at`) Chưa được Triển khai (`Mục 3.3`)**
    - **Vị trí:** [course_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/course_repo.py#L65-L67), [course_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/course_repo.py#L307-L318), [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py#L160-L178), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue), [PracticePage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticePage.vue#L58-L105)
    - **Mô tả vấn đề:** Cột `courses.final_exam_prompted_at` mới chỉ dừng ở DB migration `0017`: chưa có trên `CourseDTO`/`CourseData`, bị thiếu khỏi `allowed_fields` của `CourseRepository.update()`, chưa có endpoint ghi nhận đã nhắc, chưa có Modal/Banner khi `completed_chapters == total_chapters > 0`, và `PracticePage.vue` không đọc `?preset=final`.
    - **Tại sao nghiêm trọng:** Mục 3.3 và Tiêu chí nghiệm thu #9 đang ở mức 0% hoàn thiện đầu-cuối.
    - **Giải pháp đề xuất:** Trả `final_exam_prompted_at` trong `CourseData`, thêm endpoint `POST /api/v1/courses/{course_id}/final-exam-prompt/ack`, hiện Modal 1 lần duy nhất khi tóm tắt xong chương cuối cùng, và đọc `route.query.preset` trên `PracticePage.vue`.

12. **Vi phạm Quy tắc UI/UX Mục 3.2: Còn nút Tạo bài tập bị cấm trên Trang Môn học & Thiếu điểm điều hướng Ôn phần yếu (`Mục 3.1, 3.2`)**
    - **Vị trí:** [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L2411-L2418), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L2450-L2452), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L1727-L1752), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L807-L1264), [StudyPlansPage.vue](file:///d:/capcap/EduSence/frontend/src/features/studyPlans/StudyPlansPage.vue)
    - **Mô tả vấn đề:** `CourseDetailPage.vue` vẫn đặt nút chính **"Sinh đề luyện tập AI"** ngay đầu tab Bài tập kể cả khi đã có đề, các nhóm trống thiếu EmptyState dẫn link sang 2 điểm vào chuẩn, và còn nhúng `ChapterQuizConfigModal` ngay trong `CourseDetailPage`. Ngược lại, trang Kết quả (`PracticeAttemptPage`) và `StudyPlansPage` hoàn toàn không có nút gợi ý ôn phần yếu dẫn sang `Công cụ AI → Luyện tập`.
    - **Tại sao nghiêm trọng:** Vi phạm trực tiếp quy tắc "Đúng 2 Điểm vào" tại Mục 3.1–3.2 và luồng ôn bù sau khi nộp bài của YC 9.
    - **Giải pháp đề xuất:** Xóa nút ở `CourseDetailPage.vue:2411-2418`, chỉ hiện EmptyState có link dẫn sang Tóm tắt chương / `/practice` khi danh sách trống, và thêm thẻ gợi ý ôn phần yếu trên `PracticeAttemptPage` (khi đã chấm) và `StudyPlansPage`.

---

### Cao — High (Cần sửa sớm)

13. **Lỗ hổng XSS qua liên kết `javascript:` / `data:` trong `AIMarkdown.vue` (Bảo mật / Invariant 13)**
    - **Vị trí:** [renderAIMarkdown.ts](file:///d:/capcap/EduSence/frontend/src/lib/renderAIMarkdown.ts#L176-L180), [AIMarkdown.vue](file:///d:/capcap/EduSence/frontend/src/components/ui/AIMarkdown.vue#L59)
    - **Mô tả vấn đề:** `renderAIMarkdownHtml` tắt `allowDangerousHtml` (chặn thẻ `<script>` thô) nhưng không kiểm tra giao thức của `<a href>` trước khi xuất ra `v-html`.
    - **Kịch bản thực tế:** Tài liệu bị chèn prompt injection hoặc AI xuất ra `[Xem chi tiết](javascript:alert(localStorage.getItem('edusense_access_token')))` tạo ra link XSS thực thi JS và đánh cắp JWT token đang lưu trong `localStorage`.
    - **Giải pháp đề xuất:** Ở nhánh `tag === 'a'` trong `renderAIMarkdown.ts`, chỉ cho phép `http:`, `https:`, `mailto:` hoặc đường dẫn tương đối bắt đầu bằng `/`; các giao thức khác xóa `href` hoặc đổi thành `#`.

14. **Prompt Injection vào `system_instruction` qua mô tả CLO / Tiêu đề Chương & Thiếu `PromptSanitizer` ở General Chat (Bảo mật / Invariant 13)**
    - **Vị trí:** [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L191-L201), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L825-L835), [course_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/course_summary_service.py#L513-L532), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L688-L721), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L1063-L1068)
    - **Mô tả vấn đề:** Nội dung CLO trích từ file Syllabus (nguồn không tin cậy), tên môn học/chương/tài liệu được nối thẳng vào `system_instruction` nằm ngoài hàng rào `<untrusted_student_context>`. Chế độ General Chat bỏ qua hoàn toàn `PromptSanitizer` và `SECURITY_DEFENSE_INSTRUCTION`.
    - **Giải pháp đề xuất:** Làm sạch mô tả CLO và tiêu đề bằng `PromptSanitizer.sanitize_document_context` và đặt trong khối dữ liệu có rào chắn; áp dụng `PromptSanitizer.sanitize_user_input` + `SECURITY_DEFENSE_INSTRUCTION` cho General Chat.

15. **Ghi Log nguyên văn Output của LLM khi lỗi Parse JSON (Bảo mật / Invariant 7)**
    - **Vị trí:** [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L1231-L1236), [embedding_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/embedding_adapter.py#L358), [embedding_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/embedding_adapter.py#L447)
    - **Mô tả vấn đề:** `logger.error("... (Raw text: %s)", ..., clean_text)` in toàn bộ văn bản thô LLM trả về (thường trích nguyên bài làm sinh viên, nội dung tài liệu hoặc dữ liệu cá nhân) ra log ở mức `ERROR`.
    - **Giải pháp đề xuất:** Chỉ log `len(clean_text)` và `sanitize_error_message(str(exc))`, tuyệt đối không log `clean_text` hay raw `{response}`.

16. **Circuit Breaker chỉ lưu trong RAM từng tiến trình + Race Condition ở `HALF_OPEN` + Retry làm chậm Failover (`YC 12`)**
    - **Vị trí:** [circuit_breaker.py](file:///d:/capcap/EduSence/backend/app/providers/circuit_breaker.py#L62-L94), [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L612), [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L715), [docker-compose.yml](file:///d:/capcap/EduSence/docker-compose.yml#L141)
    - **Mô tả vấn đề:** (a) Trạng thái lưu cục bộ theo tiến trình (trên 4 worker Docker cần tới 12 lỗi mới ngắt hết). (b) Sau 180 giây `OPEN`, `_check_and_update_state` chuyển sang `HALF_OPEN` mà không khóa giới hạn 1 request thăm dò — tất cả request đồng thời đều lọt qua cùng lúc (thundering herd). (c) Ở môi trường non-dev, `max_retries=3` chạy bên trong `cb.acall()`, mất tới ~83 giây mới tính 1 lỗi CB.
    - **Giải pháp đề xuất:** Thêm cờ khóa probe đơn (`_half_open_probe_active`), đồng bộ trạng thái CB qua Redis (fallback cục bộ nếu Redis lỗi), và giới hạn vòng retry nằm gọn trong `cloud_llm_timeout_seconds`.

17. **Lỗi Phân trang Lịch sử Chat làm Rớt Tin nhắn thứ 51 trở đi — LLM không nhận được Câu hỏi mới của Sinh viên (`Hồi quy`)**
    - **Vị trí:** [chat_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/chat_repo.py#L363-L374), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L464), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L688-L704), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L853-L859)
    - **Mô tả vấn đề:** `chat_repo.get_messages()` truy vấn `ORDER BY created_at ASC LIMIT 50`. Khi cuộc trò chuyện General Chat đạt 50 tin nhắn, tin nhắn #51 (câu hỏi vừa gửi!) được lưu vào DB nhưng `get_messages(limit=50)` chỉ lấy tin #1–#50 — LLM **không bao giờ thấy tin #51+** và trả lời lặp lại tin #50 mãi mãi! RAG `_load_recent_turns` cũng bị đóng băng trí nhớ sau 100 tin, và `get_conversation` ẩn các tin sau #100.
    - **Giải pháp đề xuất:** Truy vấn `ORDER BY created_at DESC LIMIT :limit` rồi đảo ngược danh sách trong Python (hoặc dùng subquery).

18. **Thiếu Log Độ tin cậy YC 8 trên Tóm tắt & Sinh câu hỏi + Lỗi Mâu thuẫn Vùng Cảnh báo (`YC 8`)**
    - **Vị trí:** [confidence_service.py](file:///d:/capcap/EduSence/backend/app/services/confidence_service.py#L95-L99), [confidence_service.py](file:///d:/capcap/EduSence/backend/app/services/confidence_service.py#L167-L186), [chat_provider.py](file:///d:/capcap/EduSence/backend/app/providers/chat_provider.py#L298-L299), [response_normalizer.py](file:///d:/capcap/EduSence/backend/app/providers/response_normalizer.py#L147-L150), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1261-L1273)
    - **Mô tả vấn đề:** (a) `compute_generation_confidence` bị bỏ không 100% (và còn tự bịa mặc định `0.75` khi rỗng); các luồng Tóm tắt và Sinh câu hỏi đều ghi `NULL` độ tin cậy vào `ai_usage_logs`. Câu Trắc nghiệm và câu bỏ trống cũng ghi `NULL` vào `practice_answer_results`. (b) Ở vùng cảnh báo (`0.35 <= top_ret < 0.50`), `confidence_service.py:97` chỉ hạ `"high" → "medium"` (trái với chính comment dòng 96 `# Caution zone never exceeds "low"`), khiến badge màu vàng hiện cạnh banner cảnh báo đỏ. (c) `chat_provider.py:298` ghép `RAG_LOW_CONFIDENCE_WARNING` **trước** khi đưa vào `GroundingChecker`, làm `GroundingChecker` chấm luôn câu cảnh báo hệ thống là "phát biểu không có căn cứ" và kéo tụt `grounding_score`!
    - **Giải pháp đề xuất:** Tính cosine similarity thực bằng Dense Embedding cho Tóm tắt & Sinh câu hỏi (xóa con số bịa `0.75`), ghi `deterministic_mcq`/`deterministic_empty` trong `grading_service.py`, sửa `if decision == "caution": level = "low"`, và chỉ ghép `RAG_LOW_CONFIDENCE_WARNING` *sau* bước `GroundingChecker.verify_and_ground`.

19. **Bẫy Phủ định Bị Lọt với Tiếng Việt Không Dấu ở Tầng 2 Chấm điểm Ngữ nghĩa (`YC 6 & 7`)**
    - **Vị trí:** [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L2149-L2162), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L2230)
    - **Mô tả vấn đề:** `_has_negation_mismatch` chỉ dò từ phủ định có dấu (`không phải`, `trái ngược`, ...). Nếu sinh viên gõ không dấu `"thuat toan tim kiem nhi phan khong phai co do phuc tap O(log n)"`, hàm trả `False` và Tầng 2 chấm 85–100% điểm cho một câu trả lời hoàn toàn sai nghĩa thay vì đẩy lên Tầng 3 LLM.
    - **Giải pháp đề xuất:** Chạy kiểm tra phủ định thêm trên văn bản đã bỏ dấu (`khong phai`, `khong`, `chua`, `chang`, `trai nguoc`, `nguoc lai`, `ngoai tru`, `khong dung`).

20. **`GroundingChecker` Pattern C Đánh Nhầm Dấu ngoặc Code/Toán (`arr[mid]`, `[0, 1]`) là Trích dẫn Bịa đặt (`YC 6 & 7`)**
    - **Vị trí:** [grounding_checker.py](file:///d:/capcap/EduSence/backend/app/services/grounding_checker.py#L363-L406), [grounding_checker.py](file:///d:/capcap/EduSence/backend/app/services/grounding_checker.py#L451-L458)
    - **Mô tả vấn đề:** Regex Pattern C cho phép bỏ qua tiền tố `doc:`, nên mọi dấu ngoặc vuông kỹ thuật như `arr[mid]`, `[left, right]`, `[CLO1]` đều bị coi là trích dẫn không tồn tại, trừ `0.50` điểm grounding và gắn nhầm cảnh báo đỏ lên câu trả lời chính xác.
    - **Giải pháp đề xuất:** Bắt buộc Pattern C phải có tiền tố rõ ràng (`doc:`, `document:`, `tài liệu:`) hoặc hậu tố `, page/trang N` mới coi là dấu trích dẫn tài liệu.

21. **Ghi Sai `model_name`/Chi phí khi Failover, Chưa Áp dụng `max_output_tokens`, Không Chặn Tổng số câu/Request, còn Sót `.split()` & `[:60]` (`YC 3 & YC 11`)**
    - **Vị trí:** [usage_logger.py](file:///d:/capcap/EduSence/backend/app/providers/usage_logger.py#L388-L424), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1821-L1834), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L2157), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L2550), [study_plan_service.py](file:///d:/capcap/EduSence/backend/app/services/study_plan_service.py#L485-L498), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1075-L1113), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L592), [question_banks.py](file:///d:/capcap/EduSence/backend/app/api/v1/question_banks.py#L140-L148)
    - **Mô tả vấn đề:** (a) `AIUsageLogger` tính tiền theo `model_name` caller truyền vào trước khi lấy `captured_usage.model_name` (failover sang Ollama miễn phí vẫn bị tính giá USD của DeepSeek!), và bỏ qua số token thật từ API mỗi khi caller truyền số ước lượng khác `0` (bao gồm `.split()` trong Question Gen & Study Plan). (b) `max_output_tokens` không được truyền ở bất kỳ lời gọi nào và thiếu hẳn trong chữ ký `agenerate_chat`/`agenerate_structured`. (c) Còn sót cắt cứng `all_chunks[:60]` và `chunks[:30]`. (d) Request sinh đề tùy chỉnh cho phép yêu cầu tới **80 câu** (50 TN + 20 TLN + 10 TL) trong 1 lần gọi LLM.
    - **Giải pháp đề xuất:** Ưu tiên `captured_usage` (token + `model_name`) trước `calculate_cost()`, bổ sung `max_output_tokens` cho mọi hàm adapter và truyền từ `get_feature_token_budget(feature)`, thay `[:60]`/`[:30]`/`.split()` bằng `fit_contexts_to_token_budget`/`count_tokens`, và đặt trần tổng số câu mỗi request (vd `<= 30`).

22. **Nhánh Pool Tái sử dụng Bỏ qua Bản Tóm tắt Đã Sửa Tay & Nhánh Bù Thiếu Câu hỏi Nhân bản Trùng lặp, Mất CLO/Từ đồng nghĩa (`YC 1 & YC 11`)**
    - **Vị trí:** [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1435-L1490), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1997-L2075), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L2303-L2333), [question_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/question_tasks.py#L147)
    - **Mô tả vấn đề:** (a) `generate_custom_question_bank` trả câu hỏi cũ từ pool trước khi kiểm tra xem chương mục tiêu có `is_edited=True` hay không, khiến nội dung sinh viên tự chỉnh sửa bị bỏ qua. (b) Khi bộ lọc trùng loại bỏ các câu trùng lặp, nhánh bù thiếu lại gọi `_sample_db_questions` và **insert bản sao câu hỏi trùng vào DB**, đồng thời làm mất `clo_ids`, `accepted_synonyms` và `citation_metadata`. `question_tasks.py:147` vẫn hardcode `0.85` thay vì đọc `settings.question_dedup_similarity_threshold`.
    - **Giải pháp đề xuất:** Bỏ qua pool cũ nếu chương có `is_edited=True`; gắn câu tái sử dụng qua bảng liên kết `question_bank_items` (hoặc gọi LLM sinh bù 1 lượt) và bảo toàn `clo_ids`/`accepted_synonyms`/`citation_metadata`; đọc ngưỡng từ `settings`.

23. **`EmbeddingAdapter` Có Race Condition lúc Cold-Start, Block Event Loop & Startup Check Chưa Kiểm tra Số Chiều Thực của Model (`YC 6 & 7`)**
    - **Vị trí:** [embedding_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/embedding_adapter.py#L98-L141), [embedding_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/embedding_adapter.py#L224-L279), [embedding_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/embedding_adapter.py#L491), [response_normalizer.py](file:///d:/capcap/EduSence/backend/app/providers/response_normalizer.py#L106)
    - **Mô tả vấn đề:** (a) `_get_or_load_local_model()` không có `threading.Lock()`, nên 2 request đầu tiên đồng thời sẽ tranh chấp gọi `TextEmbedding.add_custom_model` (gây lỗi trùng model) và tải đúp model ONNX vào RAM. (b) `verify_db_vector_dimension()` chỉ so sánh cột DB với biến môi trường `settings.embedding_dimension`, **không đo số chiều thực tế của model** (đổi sang `BAAI/bge-m3` 1024d mà quên sửa `EMBEDDING_DIMENSION=384` vẫn qua startup rồi crash lúc chạy). (c) `ResponseNormalizer._fallback_chunk_matching` chạy ONNX đồng bộ thẳng trên event loop FastAPI, làm treo các request khác.
    - **Giải pháp đề xuất:** Khóa double-checked `threading.Lock()` khi load model; kiểm tra thêm `model_dim == db_dim` thực tế lúc startup; bọc `_fallback_chunk_matching` và lời gọi Gemini embed sync bằng `asyncio.to_thread`.

24. **`compact_prompt_for_ollama` Có Thể Cắt Mất Thẻ Đóng `</untrusted_student_context>` và `<user_query>` (`YC 13` / Invariant 13)**
    - **Vị trí:** [ollama_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/ollama_adapter.py#L155-L175)
    - **Mô tả vấn đề:** Khi phần khung ngoài vượt `prompt_limit - 216`, `inner_budget` bị kẹp tối thiểu `200`, làm `rebuilt > prompt_limit`; dòng 175 cắt từ cuối chuỗi, cắt mất luôn `</untrusted_student_context>` và toàn bộ câu hỏi `<user_query>` của sinh viên!
    - **Giải pháp đề xuất:** Cho phép `inner_budget` giảm xuống `0` và luôn giữ nguyên `</untrusted_student_context>` + `<user_query>` khi rút gọn prompt.

25. **Trừ Quota 2 Lần khi Nộp/Chấm lại Tự luận + Trừ Quota oan khi RAG Từ chối + Tự khôi phục Lượt `'grading'` bị Treo Là Mã Chết (`Hồi quy`)**
    - **Vị trí:** [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L551-L614), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1479-L1482), [grading_service.py](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L1930-L1933), [practice_service.py](file:///d:/capcap/EduSence/backend/app/services/practice_service.py#L608-L658), [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L1076-L1170)
    - **Mô tả vấn đề:** (a) `async with quota_service.reserve(...): pass` ở lúc nộp/chấm lại trừ mất 1 lượt quota trước khi worker chạy và trừ thêm 1 lượt nữa (sinh viên Free còn 1 lượt sẽ bị fail ngay trong worker). (b) `_send_rag_message` trừ quota và token budget *trước* khi truy xuất; khi `< 0.35` từ chối không gọi LLM thì vẫn bị mất oan quota + token. (c) `practice_service.get_attempt` không bao giờ gọi `grading_service.get_attempt` (nơi chứa cơ chế auto-recovery sau 15 phút), nên bài bị crash worker sẽ kẹt ở `'grading'` mãi mãi.
    - **Giải pháp đề xuất:** Dùng `check_quota()` (chỉ đọc) ở `grade_attempt`/`regrade_attempt`; chạy truy xuất + `evaluate_rag_gate` trước khi đặt chỗ quota/token trong RAG chat; gọi kiểm tra stale-grading ngay trong `practice_service.get_attempt`.

26. **Giới hạn 500 Trang Chỉ Kiểm tra Sau khi Đã Upload MinIO, Bỏ qua `MAX_DOCUMENT_PAGES` & Làm Mất Cảnh báo PDF Scan (`YC 2`)**
    - **Vị trí:** [document_service.py](file:///d:/capcap/EduSence/backend/app/services/document_service.py#L391-L469), [document_service.py](file:///d:/capcap/EduSence/backend/app/services/document_service.py#L1074-L1127), [extraction_service.py](file:///d:/capcap/EduSence/backend/app/services/extraction_service.py#L155), [extraction_service.py](file:///d:/capcap/EduSence/backend/app/services/extraction_service.py#L220-L255)
    - **Mô tả vấn đề:** (a) File PDF 600 trang vẫn được lưu lên MinIO và trả `201 Created` rồi mới bị Celery từ chối (gây rác file trên MinIO). (b) `PDFExtractor` chỉ đọc `max_pdf_pages`, bỏ qua `MAX_DOCUMENT_PAGES`; thông báo lỗi quá dung lượng vẫn ghi cứng `"20 MB"` thay vì `50 MB`. (c) PDF scan không chạy OCR, cắt `pages[:30]` sau bước kiểm tra `has_any_text` (dễ trả về rỗng), và `DocumentService` bỏ qua hoàn toàn `is_scanned_pdf`/`scan_warning` (không lưu DB, không trả về UI).
    - **Giải pháp đề xuất:** Đếm số trang PDF/PPTX trong `upload_document` trước khi upload MinIO; đọc đồng bộ `settings.max_document_pages` và `max_document_size_mb`; lưu và trả `is_scanned_pdf`/`scan_warning` trên `DocumentDTO`.

27. **Lỗi Crash Chữ đậm `<b>` ReportLab PDF (Thiếu `registerFontFamily`), Bảng PDF Lệch Cột/Tràn Lề, Crash Ký tự Điều khiển XML & Tiêm Header `Content-Disposition` (`YC 10` / Bảo mật)**
    - **Vị trí:** [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L87-L111), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L158-L204), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L532), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L553-L570), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L680-L712), [practice.py](file:///d:/capcap/EduSence/backend/app/api/v1/practice.py#L523), [assignments.py](file:///d:/capcap/EduSence/backend/app/api/v1/assignments.py#L544)
    - **Mô tả vấn đề:** (a) `_render_pdf` dùng `<b>...</b>` với font `EduSenseUnicode` nhưng quên gọi `pdfmetrics.registerFontFamily(...)` → nổ `ValueError` hoặc rơi về `Helvetica-Bold` gây lỗi ô vuông tiếng Việt. (b) `_render_pdf` không bù cột cho bảng Markdown thiếu ô và không đặt `colWidths`; `_render_docx` bỏ qua bảng Markdown trong đáp án/nhận xét/giải thích. (c) Ký tự điều khiển XML 1.0 (`\x0c` hay gặp trong PDF) làm `python-docx`/ReportLab crash HTTP 500. (d) `download_attempt_file` & `download_assignment_file` nối trực tiếp `file_name` người dùng tải lên vào header `Content-Disposition` (nguy cơ tiêm header / lỗi mã hóa latin-1).
    - **Giải pháp đề xuất:** Gọi `registerFontFamily` trong `_ensure_unicode_pdf_fonts()`, bù cột + chia `colWidths` trong `_render_pdf`, dùng `_append_docx_rich` cho mọi trường, xóa `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`, và làm sạch tên file ở `Content-Disposition` + key MinIO.

28. **Worker Bài tập (`Assignments`) Sai Khóa Idempotency, Kẹt `"grading"` Vĩnh viễn, HTTP 500 với File 0-Byte & Cắt Mất 22.000 Ký tự Bài nộp (`Hồi quy`)**
    - **Vị trí:** [assignment_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/assignment_tasks.py#L45-L64), [assignment_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/assignment_tasks.py#L88-L130), [assignments.py](file:///d:/capcap/EduSence/backend/app/api/v1/assignments.py#L471-L485), [assignment_service.py](file:///d:/capcap/EduSence/backend/app/services/assignment_service.py#L684-L732)
    - **Mô tả vấn đề:** (a) Do `bind=True`, `args[0]` là `self`, nên `_build_review_idempotency_key` tạo khóa `f"{self}:{token}"` thay vì `assignment_id`. (b) Thiếu nhánh `except Exception:` nên lỗi bất ngờ sẽ để `ai_review_status="grading"` kẹt vĩnh viễn. (c) `assignments.py` không bắt `InvalidSubmissionError` khi upload file 0-byte → HTTP 500. (d) `sanitize_document_context` mặc định `max_length=10000`, âm thầm cắt bỏ 22.000 ký tự cuối trong giới hạn `32000`; điểm rubric không được kẹp biên và cộng lại bằng Python.
    - **Giải pháp đề xuất:** Lấy `args[1]` (hoặc truyền keyword) trong `_build_review_idempotency_key`, bổ sung `except Exception:` chuyển `grading_failed`, bắt `InvalidSubmissionError` → 422, truyền `max_length=MAX_EXTRACTED_CHARS_FOR_REVIEW`, và tự kẹp/cộng điểm rubric.

29. **Trang Làm bài (`PracticeAttemptPage.vue`) Bị Hỏng Hoàn toàn ở Trạng thái `pending_regrade` (`YC 12 & 13`)**
    - **Vị trí:** [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L584-L597), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L1053), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L1085), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L1099), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L1251)
    - **Mô tả vấn đề:** Khi Backend trả `status="pending_regrade"` (AI gián đoạn Tier 4), giao diện rơi vào nhánh polling `grading` với 2 thông báo mâu thuẫn, không khóa ô nhập bài, ẩn toàn bộ điểm Trắc nghiệm & Câu ngắn đã chấm tức thì (`v-if="isGraded && item.resultItem"`), và lại hiện nút **"Nộp bài & Chấm điểm AI"** (bấm vào bị lỗi 409).
    - **Giải pháp đề xuất:** Xử lý rõ trạng thái `pending_regrade`: khóa toàn bộ ô nhập khi `status !== 'in_progress'`, hiển thị kết quả từng câu khi `isGraded || isPendingRegrade`, và chỉ hiện nút Nộp bài khi `status === 'in_progress'`.

30. **`ChapterDetailPage.vue` Ẩn nút "Tạo bài tập" sau khi Tạo 1 Đề (`YC 11`) & Backend `has_summary` Luôn Trả `true`**
    - **Vị trí:** [chapterQuizHelpers.ts](file:///d:/capcap/EduSence/frontend/src/features/courses/chapterQuizHelpers.ts#L59-L71), [ChapterDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/ChapterDetailPage.vue#L105-L124), [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py#L455), [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py#L1310-L1483)
    - **Mô tả vấn đề:** (a) Sau khi tạo 1 bộ đề cho chương, `getChapterExerciseButtonState` đổi nút `"Tạo bài tập"` thành `"Làm bài ngay"`, khiến sinh viên không thể tạo đề thứ 2 từ Điểm vào 1 (vi phạm YC 11) và không kiểm tra `chapter.status === 'generating'`. (b) Cả 3 endpoint chi tiết chương đều quên truyền `has_summary=detail.has_summary`, nên chương chưa tóm tắt vẫn trả `"has_summary": true`.
    - **Giải pháp đề xuất:** Giữ nút `"Tạo bài tập"` luôn hiện khi `hasDetailedSummary && status === 'completed' && !isSummarizing` (đặt `"Làm bài ngay"` cạnh bên nếu đã có đề), và truyền `has_summary=detail.has_summary` trong `courses.py`.

31. **`ChatPage.vue` Làm Hỏng Hiển thị Tier 4 Degraded RAG (Ẩn Trích dẫn & Mất Định dạng Markdown)**
    - **Vị trí:** [ChatPage.vue](file:///d:/capcap/EduSence/frontend/src/features/chat/ChatPage.vue#L740-L757)
    - **Mô tả vấn đề:** Tin nhắn ở chế độ suy giảm hiển thị `{{ m.content }}` thô trong thẻ `<p>` (làm mất toàn bộ xuống dòng và Markdown từ `_build_rag_degraded_excerpts`) và ẩn luôn `CitationChipsSection` dù Backend đã gắn kèm trích dẫn nguồn.
    - **Giải pháp đề xuất:** Render nội dung suy giảm bằng `<FormattedMessage>` và hiển thị `CitationChipsSection` bất cứ khi nào `m.citations?.length > 0`.

32. **`downloadBlob.ts` Thiếu Refresh JWT 401 + CORS Thiếu `Content-Disposition`, và Race Condition Khi Nạp Nháp `draftStorage`**
    - **Vị trí:** [downloadBlob.ts](file:///d:/capcap/EduSence/frontend/src/api/downloadBlob.ts#L4-L30), [main.py](file:///d:/capcap/EduSence/backend/app/main.py#L209-L215), [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L462-L497), [draftStorage.ts](file:///d:/capcap/EduSence/frontend/src/features/practice/draftStorage.ts#L23-L90)
    - **Mô tả vấn đề:** (a) `downloadAuthenticatedBlob` bỏ qua `httpClient` nên khi access token hết hạn (15 phút) sẽ báo lỗi thô `HTTP 401` thay vì tự refresh (và nuốt mất thông báo lỗi 403 chi tiết từ server); `CORSMiddleware` thiếu `expose_headers=["Content-Disposition"]`; gọi `revokeObjectURL` đồng bộ dễ làm đứt tải file trên Firefox/Safari. (b) Khi F5 trang làm bài, nếu `attemptData` về trước `authStore.user`, `loadPracticeDraft` tìm nhầm khóa `:anonymous:<id>` thay vì `:<userId>:<id>` và bỏ sót bài nháp đã lưu. Ngoài ra `CourseDetailPage`, `ChapterDetailPage`, `ExamsPage` bỏ qua `state.latestGradingAttempt` và tạo lượt làm trùng mới.
    - **Giải pháp đề xuất:** Thêm `expose_headers=["Content-Disposition"]` ở `main.py`, hỗ trợ refresh 401 + đọc thông báo lỗi + trì hoãn `revokeObjectURL` trong `downloadBlob.ts`, dùng `attemptData.user_id` làm khóa nháp, dọn nháp cũ >7 ngày, và kiểm tra `latestGradingAttempt` trước khi gọi `startAttempt`.

33. **Thiếu Giao diện Chỉnh sửa Trực tiếp Tóm tắt Tài liệu YC 1 (`api/summaries.ts` Chưa Được Dùng)**
    - **Vị trí:** [summaries.ts](file:///d:/capcap/EduSence/frontend/src/api/summaries.ts#L11-L52), [DocumentsPage.vue](file:///d:/capcap/EduSence/frontend/src/features/documents/DocumentsPage.vue)
    - **Mô tả vấn đề:** YC 1 yêu cầu chỉnh sửa trực tiếp cho *cả* tóm tắt tài liệu (`summaries`) và tóm tắt chương/môn học, nhưng `api/summaries.ts` hiện có 0 lời gọi trong toàn bộ `frontend/src/`. Thêm nữa `createDocumentSummary` dùng `requestData` nên làm mất cờ `degraded`/`message` khi Backend trả HTTP 202 suy giảm.
    - **Giải pháp đề xuất:** Bổ sung ngăn/modal xem và chỉnh sửa trực tiếp tóm tắt tài liệu trên `DocumentsPage.vue` (đổi `createDocumentSummary` sang `requestEnvelope`), hoặc chốt rõ với PO nếu toàn bộ UI tóm tắt đã gộp vào trang Môn học/Chương.

---

### Trung bình — Medium (Nên sửa)

34. **`boost_study_plan_with_weaknesses` Không Đẩy Lên Đầu Kế hoạch Học, Bỏ Sót Kế hoạch Active & Không Thêm Lại Khi Tái Yếu (`YC 9`)**
    - **Vị trí:** [weakness_service.py](file:///d:/capcap/EduSence/backend/app/services/weakness_service.py#L338-L390), [study_plan_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/study_plan_repo.py#L83)
    - **Mô tả vấn đề:** `StudyPlan.items` sắp xếp theo `scheduled_start ASC` trước `display_order`; `list_plans(limit=5)` không lọc `status="active"`; các mục đã hoàn thành/bỏ qua vẫn chặn tiêu đề trùng nếu sinh viên bị yếu lại; mục mới có `status="pending"` nên không xuất hiện trên Lịch học.
    - **Giải pháp đề xuất:** Lọc `list_plans(status="active", limit=1)` (tự tạo mới nếu chưa có), đặt lịch sớm hơn mục active đầu tiên (hoặc ưu tiên `display_order`), chỉ chống trùng với các mục đang mở, và cân nhắc đặt `status="accepted"` để hiện trên lịch.

35. **Trọng số Thời gian Áp dụng Theo Từng Câu Hỏi Làm Méo Điểm Trong Cùng 1 Đề & 1 Câu Đúng Xóa Sạch Nhãn Yếu (`YC 9`)**
    - **Vị trí:** [weakness_service.py](file:///d:/capcap/EduSence/backend/app/services/weakness_service.py#L113-L148)
    - **Mô tả vấn đề:** Mọi câu trong cùng 1 bài thi có cùng `graded_at`, nhưng `w = 0.85 ** rank` lại suy giảm theo từng dòng câu hỏi (câu #1 nặng gấp 50 lần câu #25 trong cùng 1 đề theo thứ tự SQL ngẫu nhiên!). Ngoài ra chỉ cần làm đúng 1/1 câu dễ ở lượt mới đã gỡ ngay nhãn yếu dù điểm trung bình có trọng số vẫn rất thấp.
    - **Giải pháp đề xuất:** Áp dụng suy giảm theo *lượt làm bài* (hoặc số ngày trôi qua) và yêu cầu `len(latest_recs) >= min_q` (hoặc `weighted_score >= recovery_threshold`) để gỡ `is_weak`.

36. **Tranh chấp Ghi Trùng Dòng ở `user_weakness_profiles`, Thiếu Lọc `user_id` & Hardcode `Vector(384)` trên `Question` (`YC 9` / DB)**
    - **Vị trí:** [weakness_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/weakness_repo.py#L187-L235), [question_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/question_repo.py#L167), [0017_yc2_3_6_7_8_9_11_upgrade.py](file:///d:/capcap/EduSence/backend/migrations/versions/0017_yc2_3_6_7_8_9_11_upgrade.py#L240-L249)
    - **Mô tả vấn đề:** `replace_course_profiles` chạy `DELETE` + `INSERT` không khóa và bảng không có ràng buộc unique → 2 request GET đồng thời tạo dòng trùng. `get_chapter_and_clo_metadata` thiếu điều kiện `user_id`. `Question.question_embedding` hardcode `Vector(384)` thay vì `Vector(settings.embedding_dimension)`.
    - **Giải pháp đề xuất:** Tạo migration bổ sung partial unique index + `ON CONFLICT DO UPDATE`, truyền `user_id` vào `get_chapter_and_clo_metadata`, và dùng `Vector(settings.embedding_dimension)` trên `Question`.

37. **Cache theo Input-Hash Thiếu Cách ly Người dùng (`user_id`/`course_id`) & Cả Cache Lẫn Model Routing Đều Là Mã Chết (`YC 3`)**
    - **Vị trí:** [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py#L298-L324), [token_budget_service.py](file:///d:/capcap/EduSence/backend/app/services/token_budget_service.py#L475-L504)
    - **Mô tả vấn đề:** `compute_input_cache_key` không chứa `user_id`/`course_id` (rủi ro rò rỉ cache liên tenant), và cả `get_cached_result`/`set_cached_result` lẫn `select_model_for_task` đều chưa có lời gọi nào trong production.
    - **Giải pháp đề xuất:** Bổ sung `user_id` (và `course_id`) vào khóa cache và nối cache vào luồng tóm tắt.

38. **Vi phạm Phân tầng Router `courses.py`, Lộ Trạng thái Liên người dùng qua Lock 409 & Mở khóa Không An toàn (Kiến trúc / Bảo mật)**
    - **Vị trí:** [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py#L12), [courses.py](file:///d:/capcap/EduSence/backend/app/api/v1/courses.py#L859-L933)
    - **Mô tả vấn đề:** Router import thẳng `get_redis_client`, chiếm khóa `summary_lock:{course_id}` *trước* khi kiểm tra quyền sở hữu môn học (kẻ tấn công đoán UUID môn của người khác sẽ nhận 409 thay vì 404 nếu chủ môn đang tóm tắt), và `delete(lock_key)` trong `finally` không kiểm tra token sở hữu khóa.
    - **Giải pháp đề xuất:** Chuyển lock vào `CourseSummaryService` *sau* bước kiểm tra quyền sở hữu, gắn `user_id:course_id` vào key, và giải phóng bằng Lua script so sánh token.

39. **`CLOService` Nuốt Lỗi Quota & Gọi LLM Không Ghi Log/Ngân sách (`YC 5` / Invariant 7)**
    - **Vị trí:** [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L646-L652), [clo_service.py](file:///d:/capcap/EduSence/backend/app/services/clo_service.py#L824-L869)
    - **Mô tả vấn đề:** `extract_clos_from_syllabus` bắt mọi `Exception` kể cả `QuotaExceededError`/`QuotaServiceUnavailableError` (làm handler 429/503 trong `clos.py` thành mã chết). `auto_map_clos_to_chapters` gọi `agenerate_structured` không qua quota, không qua ngân sách token và không log vào `ai_usage_logs`.
    - **Giải pháp đề xuất:** Ném lại `QuotaError` trước nhánh regex fallback, và ghi log + kiểm soát ngân sách cho `auto_map_clos_to_chapters`.

40. **`SummaryService` Đọc Toàn bộ Tài liệu Khi Chưa Có Chương & Sửa Session Đè Mất `course_summaries.overview` (`YC 4`)**
    - **Vị trí:** [summary_service.py](file:///d:/capcap/EduSence/backend/app/services/summary_service.py#L432-L439), [course_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/course_summary_service.py#L2227-L2235)
    - **Mô tả vấn đề:** Khi gọi `chapter_current` trên tài liệu chưa có bảng chương, hệ thống đọc toàn bộ chunk không giới hạn token; khi sửa inline bất kỳ summary session nào cũng ghi đè luôn lên `course_summaries.overview`.
    - **Giải pháp đề xuất:** Bọc nhánh fallback bằng `fit_contexts_to_token_budget` và chỉ đồng bộ vào `course_summaries.overview` khi `summary_scope_mode == "document_outline"`.

41. **Suy giảm Độ phủ Lọc trùng HNSW (`find_similar_question`) & Prompt Thiếu Hướng dẫn `accepted_synonyms` (`YC 11`)**
    - **Vị trí:** [question_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/question_repo.py#L857-L883), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L810-L813), [question_generation_service.py](file:///d:/capcap/EduSence/backend/app/services/question_generation_service.py#L1680-L1705)
    - **Mô tả vấn đề:** Truy vấn HNSW có `WHERE user_id = ... LIMIT 1` dễ trả rỗng khi 40 vector gần nhất toàn cục thuộc người dùng/môn khác; embed cả `content + options` làm câu trắc nghiệm trùng nội dung chính dễ lọt dưới `0.88`; prompt chưa yêu cầu rõ LLM sinh `accepted_synonyms`; `generate_questions_from_document` bỏ qua CLO.
    - **Giải pháp đề xuất:** Bật `SET LOCAL hnsw.iterative_scan = relaxed_order` (hoặc tính cosine trực tiếp trên tập câu của môn đó), chỉ embed phần đề `content` khi lọc trùng, và thêm chỉ dẫn sinh `accepted_synonyms` vào prompt.

42. **Các hàm Sync của `GeminiAdapter` Thiếu Timeout Cloud & Render Export Đồng bộ Block Event Loop + Lỗi Đổi LaTeX**
    - **Vị trí:** [gemini_adapter.py](file:///d:/capcap/EduSence/backend/app/providers/gemini_adapter.py#L283-L288), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L114-L174), [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L353-L366)
    - **Mô tả vấn đề:** Các lời gọi Gemini đồng bộ không cấu hình `HttpOptions.timeout`; `_render_pdf`/`_render_docx` chạy đồng bộ làm nghẽn event loop Uvicorn; `_LATEX_REPLACEMENTS` chưa xử lý `\log`, `\sin`, chỉ số dưới và làm hỏng cặp tiền tệ `"$5 and $10"`.
    - **Giải pháp đề xuất:** Đặt `HttpOptions(timeout=...)` trên `genai.Client`, chạy render export qua `asyncio.to_thread`, và siết lại regex đổi công thức.

43. **Hiệu năng & Mở rộng: Truy vấn N+1, Nạp Thừa Dữ liệu Lớn & Polling 3 Giây Vô tận trên Frontend**
    - **Vị trí:** [chat_repo.py](file:///d:/capcap/EduSence/backend/app/repositories/chat_repo.py#L222-L233), [practice_service.py](file:///d:/capcap/EduSence/backend/app/services/practice_service.py#L460-L462), [summary_service.py](file:///d:/capcap/EduSence/backend/app/services/summary_service.py#L730-L735), [course_summary_service.py](file:///d:/capcap/EduSence/backend/app/services/course_summary_service.py#L1069-L1071), [composables.ts](file:///d:/capcap/EduSence/frontend/src/features/courses/composables.ts#L102-L110)
    - **Mô tả vấn đề:** `list_conversations` tải toàn bộ tin nhắn của 100 hội thoại (~15–25 MB) chỉ để đếm số lượng và lấy preview; `start_attempt` tải tới 500 lượt làm + kết quả câu trả lời chỉ để kiểm tra mở khóa đề; `list_document_summaries`/`list_summary_sessions` lặp N+1 truy vấn CLO; `document_outline` nạp toàn bộ chunk của môn học 500 trang vào RAM; `useCourseDocuments` gọi API mỗi 3 giây mãi mãi kể cả khi mọi tài liệu đã xong.
    - **Giải pháp đề xuất:** Dùng SQL `COUNT`/subquery cho danh sách chat, `SELECT DISTINCT question_bank_id` cho kiểm tra mở khóa, gom batch truy vấn CLO, giới hạn SQL cho `document_outline`, và tắt polling `useCourseDocuments` khi không còn tài liệu đang xử lý.

44. **Mã Thừa/Trùng lặp & Thiếu Biến Môi trường Docker (Lean / Khả năng Bảo trì)**
    - **Vị trí:** [ai_gateway.py](file:///d:/capcap/EduSence/backend/app/providers/ai_gateway.py#L79-L305) (`AIGateway` có 0 caller), [chat_provider.py](file:///d:/capcap/EduSence/backend/app/providers/chat_provider.py#L360-L411) (nhánh NotebookLM không chạm tới được), [docker-compose.yml](file:///d:/capcap/EduSence/docker-compose.yml#L4-L53) (thiếu `MAX_OUTPUT_TOKENS_*`, `OLLAMA_PROMPT_*`), [courses.ts](file:///d:/capcap/EduSence/frontend/src/api/courses.ts#L240-L296) (nhóm hàm `SummarySession` chết), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L171-L198) (file 3.126 dòng, quên reset 4 ref khi đổi môn học).
    - **Giải pháp đề xuất:** Xóa mã chết `SummarySession` ở frontend, quyết định dùng hoặc xóa lớp bọc `AIGateway`, truyền đủ biến môi trường trong `docker-compose.yml`, reset 4 ref còn thiếu trong `watch(id)` và tách `CourseDetailPage.vue` theo từng tab.

45. **Lỗi UX & Vi phạm Token Màu sắc trên Frontend (`CourseDetailPage`, `PracticePage`, `DashboardPage`, `SettingsPage`, Dark Mode)**
    - **Vị trí:** [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L923-L934) (watcher timeout 120s không bao giờ chạy lại), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L2344-L2359) (nút "Tải về" giả chỉ hiện toast), [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L2288) & [CourseDetailPage.vue](file:///d:/capcap/EduSence/frontend/src/features/courses/CourseDetailPage.vue#L2690) (chữ cũ `"200 trang"` & fallback `"5 câu"`), [PracticePage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticePage.vue#L211-L221) (nhập số thập phân gây HTTP 422), [DashboardPage.vue](file:///d:/capcap/EduSence/frontend/src/features/dashboard/DashboardPage.vue#L58-L63) (chỉ đồng bộ phần yếu của môn đầu tiên), [SettingsPage.vue](file:///d:/capcap/EduSence/frontend/src/features/settings/SettingsPage.vue#L70-L79) (gọi API usage ngay khi mở trang và trắng màn hình khi lỗi), [ChatPage.vue](file:///d:/capcap/EduSence/frontend/src/features/chat/ChatPage.vue#L796-L798) (cảnh báo vùng caution quá mờ nhạt), cộng với nhiều mã màu hex cứng (`#7C3AED`, `bg-white`, ...) ở `PracticeAttemptPage`, `SettingsPage`, `DashboardPage`, `ExamsPage` trái với `docs/DESIGN.md`.
    - **Giải pháp đề xuất:** Sửa từng lỗi UI cục bộ và thay mã màu hex cứng bằng token ngữ nghĩa trong `docs/DESIGN.md`.

46. **Khóa Mở Đề Giữa kỳ/Cuối kỳ (`ExamLockedError`) Xung đột với Gợi ý Cuối kỳ Mục 3.3 & YC 11**
    - **Vị trí:** [practice_service.py](file:///d:/capcap/EduSence/backend/app/services/practice_service.py#L440-L483), [examUnlockUtils.ts](file:///d:/capcap/EduSence/frontend/src/features/practice/examUnlockUtils.ts#L17)
    - **Mô tả vấn đề:** Đề Giữa kỳ/Cuối kỳ bị chặn làm bài bằng 403 `ExamLockedError` nếu chưa hoàn thành 50%/100% bài tập chương — mâu thuẫn với Mục 3.3 (gợi ý sinh viên tạo và làm Bài tập tổng kết môn ngay khi vừa tóm tắt xong các chương).
    - **Giải pháp đề xuất:** Xác nhận với PO xem có gỡ bỏ `ExamLockedError` theo YC 11 / Mục 3.3 không (và ít nhất phải thêm `'pending_regrade'` vào `COMPLETED_ATTEMPT_STATUSES`).

47. **Idempotency Guard Đánh Dấu `"pending_regrade"` là `COMPLETED` suốt 24 Giờ (`YC 12 & 13`)**
    - **Vị trí:** [idempotency.py](file:///d:/capcap/EduSence/backend/app/worker/idempotency.py#L414-L418), [practice_tasks.py](file:///d:/capcap/EduSence/backend/app/worker/tasks/practice_tasks.py#L176-L181)
    - **Mô tả vấn đề:** `practice_tasks.py:176` vừa giải phóng khóa xong thì trả `{"status": "pending_regrade"}`; `@idempotent_task` không nhận diện đây là trạng thái lỗi nên ghi đè ngay thành `COMPLETED` trong 24h (hiện chỉ tạm không bị kẹt vì `regrade_attempt` gọi `release()` thêm lần nữa).
    - **Giải pháp đề xuất:** Thêm `"pending_regrade"` vào `("failed", "grading_failed", "pending_regrade")` ở `idempotency.py:384,414`.

---

### Thấp — Low (Tối ưu & Dọn dẹp)

48. **Các Lỗi Nhỏ về Giao diện, Tên file Export & Biên Logic**
    - [PracticeAttemptPage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticeAttemptPage.vue#L999): `Câu 0{{ item.idx + 1 }}` hiển thị `Câu 010`, `Câu 011` → dùng `padStart(2, '0')`.
    - [PracticePage.vue](file:///d:/capcap/EduSence/frontend/src/features/practice/PracticePage.vue#L1393): dùng chung `isPending` làm mọi hàng bộ đề đều quay spinner cùng lúc → theo dõi `startingBankId` theo từng hàng.
    - [ExamsPage.vue](file:///d:/capcap/EduSence/frontend/src/features/exams/ExamsPage.vue#L204): hardcode UUID dự phòng `'22222222-...'` khi chưa có môn học.
    - [practice.ts](file:///d:/capcap/EduSence/frontend/src/api/practice.ts#L64): `saveAttemptDraftKeepalive` quên `.replace(/\/$/, '')` ở `getApiBaseUrl()`.
    - [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L87-L111) & [export_service.py](file:///d:/capcap/EduSence/backend/app/services/export_service.py#L213-L215): `_safe_filename` biến chữ tiếng Việt có dấu thành dấu gạch dưới (nên bỏ dấu bằng `NFKD` trước); ghi log cảnh báo nếu không tìm thấy font Unicode TTF.
    - [circuit_breaker.py](file:///d:/capcap/EduSence/backend/app/providers/circuit_breaker.py#L72): dùng `elapsed > recovery_timeout` thay vì `>=`.
    - [chat_service.py](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L1110-L1115): khi RAG abstain ghi `retrieval_score: 0.0` thay vì điểm thực đo được (`< 0.35`).
    - [package.json](file:///d:/capcap/EduSence/frontend/package.json#L13): `tsx --test src/**/*.test.ts` lỗi trên Windows PowerShell (nên dùng script chạy test tương thích đa nền tảng).

---

## 4. Test Bị Lỗi & Khoảng Trống Kiểm thử

### Các File Test Backend Hiện Có Bị Hỏng (Hồi quy Ngay lập tức)
1. [test_grounding_checker.py](file:///d:/capcap/EduSence/backend/tests/test_grounding_checker.py#L44-L52): Import `compute_ngram_overlap` và `tokenize` đã bị xóa → **`ImportError` ngay lúc pytest thu thập test**.
2. [test_short_answer_grading.py](file:///d:/capcap/EduSence/backend/tests/test_short_answer_grading.py#L125): Khẳng định cũ `grader_model == "deterministic_short_answer_evaluator"` (nay là `"tier1_synonym_evaluator"`).
3. [test_jev_grading.py](file:///d:/capcap/EduSence/backend/tests/test_jev_grading.py#L413): Khẳng định cũ `res_err["confidence_score"] is None` (nay luôn trả về một số float).

### Khoảng Trống Kiểm thử Quan trọng
- **Unit test tách rời che giấu code chưa nối vào hệ thống:** `test_yc2_3_6_7_8_9_10_11.py` và `test_yc12_13_failover_and_ollama.py` tự khởi tạo trực tiếp `BatchSummaryService`, `OllamaAdapter`, `TokenBudgetService`, `ExportService` bằng fake trên RAM hoặc mock toàn bộ service — bỏ lọt `#1` (chưa nối worker + mất checkpoint khi rollback), `#2` (crash `status="pending"`), `#3` (khởi tạo lại `OllamaAdapter` mỗi request), `#4`–`#5` (fail-open / bỏ qua / tính đúp ngân sách token), và `#10` (chặn PDF 400).
- **Không có test xuất PDF:** `test_yc2_3_6_7_8_9_10_11.py:640-769` ghi mô tả test PDF & DOCX nhưng thực tế chỉ chạy `fmt="docx"`.
- **Bộ hiệu chỉnh 10 cặp câu tiếng Việt chạy trên mock túi từ:** `test_yc2_3_6_7_8_9_10_11.py:356-398` dùng `EmbeddingAdapter(test_mode=True)` (băm token), chưa từng kiểm chứng ngưỡng thực tế trên `intfloat/multilingual-e5-small` hay phủ định không dấu.
- **Thiếu hoàn toàn HTTP integration test** cho `/api/v1/progress/weaknesses`, `/api/v1/question-banks/{id}/export`, `/api/v1/practice/attempts/{id}/export` (kèm kiểm tra IDOR 404), `summary_tasks.py` và vòng `alembic upgrade/downgrade`.
- **Frontend test chỉ đọc chuỗi file:** `summaryEditAndClo.test.ts` dùng `fs.readFileSync` kiểm tra chuỗi mã nguồn `.vue` thay vì test hành vi runtime; chưa có test XSS trong `aiMarkdown.test.ts`, chưa có test cho `downloadBlob.ts`, trạng thái `pending_regrade` hay ràng buộc Mục 3.

---

## 5. Rủi ro Hồi quy Tiềm ẩn

1. **Sập RAG Chat & Chấm bài ngay sau Migration `0017` (`#6`):** Mọi DB có dữ liệu cũ chạy migration `0017` sẽ nổ HTTP 500 ngay khi truy vấn vector cho tới khi re-embed xong 100% chunk.
2. **Mất Dữ liệu Lịch sử Làm bài (`#8`):** Sinh viên tạo lại bài tập cùng chương/giữa kỳ/cuối kỳ sẽ vô tình xóa dây chuyền câu hỏi cũ và lịch sử điểm đã chấm.
3. **Hỏng Hội thoại Chat Dài (`#17`):** General Chat >50 tin và RAG Chat >100 tin âm thầm ngừng gửi câu hỏi mới của sinh viên lên LLM.
4. **Hỏng Lượt Nộp Tự luận Cuối cùng của Tài khoản Free (`#25`):** Do bị trừ quota 2 lần, sinh viên còn 1 lượt quota sẽ nộp thành công HTTP 202 nhưng bị worker đánh fail `QuotaExceededError`.
5. **Bộ Test Backend Hỏng Sẵn:** 3 file test cũ không thể collect/pass sau đợt refactor YC 6–8.
6. **Tên Model Gemini Mặc định Cần Xác minh Thực tế:** [config.py](file:///d:/capcap/EduSence/backend/app/core/config.py#L165-L170) đang đặt mặc định `gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-embedding-2`. Cần đối chiếu tài liệu Google Gemini API hiện hành (theo `AGENTS.md` §7) trước khi tin cậy vào tầng dự phòng Cloud 2 Gemini.

---

## 6. Thứ tự Ưu tiên Khắc phục Đề xuất

1. **P0 — Bảo mật & Chặn Mất Dữ liệu / Crash Ngay:**
   - `#6` Thêm `DocumentChunk.embedding.is_not(None)` vào `chunk_repo.search_similar_chunks`.
   - `#7` Lọc chặt `user_id` trong `_build_question_rationale` (chuyển vào repo) và `query_global_pool`.
   - `#13` Chặn giao thức `javascript:`/`data:` trong `<a href>` ở `renderAIMarkdown.ts`.
   - `#14` & `#15` Rào chắn/làm sạch CLO & tiêu đề khỏi `system_instruction`, thêm sanitizer cho General Chat, ngừng log raw LLM text ở `gemini_adapter.py:1235`.
   - `#8` Đổi mặc định `allow_duplicate=True` trong `_resolve_or_create_bank` để không xóa lịch sử điểm.
   - `#27` Làm sạch tên file ở `Content-Disposition` & key MinIO (`practice.py:523`, `assignments.py:544`), lọc ký tự điều khiển XML trong `export_service.py`.
2. **P1 — Đúng Đặc tả Cốt lõi YC 1–13 & Độ ổn định:**
   - `#3` & `#16` Cache `OllamaAdapter` trên `GeminiAdapter`, đồng bộ semaphore Ollama & Circuit Breaker bằng Redis, khóa probe đơn cho `HALF_OPEN`.
   - `#4`, `#5`, `#21` Ép token budget fail-closed ở mọi nơi, áp dụng đồng nhất cho mọi service + worker kèm `reconcile_actual_tokens`, ưu tiên `captured_usage` trước khi tính chi phí, áp trần `max_output_tokens`, xóa `[:60]`/`.split()`, giới hạn tổng số câu mỗi request.
   - `#1` & `#2` Sửa `status="queued"` ở `summary_tasks.py:146`, nối `BatchSummaryService` có `commit()` từng lô vào `summary_tasks.py`.
   - `#10` & `#27` Bổ sung `registerFontFamily("EduSenseUnicode", ...)` + chuẩn hóa bảng PDF, sau đó mở lại `format=pdf` trên cả 2 endpoint export và nút UI.
   - `#9`, `#34`, `#35`, `#36` Nối `WeaknessService` sau bước chấm sync/async, triển khai chế độ ôn bù 70/30 tăng dần độ khó, sửa suy giảm theo lượt làm bài, đẩy đúng lên đầu Study Plan và thêm unique index.
   - `#17`, `#18`, `#19`, `#20`, `#25`, `#28` Sửa phân trang chat `ORDER BY DESC`, hoàn thiện log confidence cho Tóm tắt/Sinh đề + caution `level="low"` + ghép cảnh báo sau grounding, sửa phủ định tiếng Việt không dấu + ngoặc Pattern C, sửa trừ đúp quota + auto-recovery stale grading + worker Assignments.
3. **P2 — Tuân thủ UI/UX Mục 3 & Độ tin cậy Frontend:**
   - `#11` Hoàn thiện API + Modal gợi ý Bài tập tổng kết môn 1 lần (`final_exam_prompted_at`) + `?preset=final`.
   - `#12`, `#29`, `#30`, `#31`, `#32`, `#33` Gỡ nút tạo đề bị cấm trên `CourseDetailPage`, sửa giao diện `pending_regrade`, cho phép tạo đề không giới hạn trên `ChapterDetailPage` + sửa `has_summary`, sửa hiển thị Tier 4 trên `ChatPage`, sửa `downloadBlob` 401/CORS + race condition `draftStorage`, và chốt phương án UI sửa tóm tắt tài liệu.
4. **P3 — Kiểm thử, Hiệu năng & Dọn mã:**
   - Sửa 3 file test backend bị hỏng và thêm integration test cho mọi bản vá P0/P1.
   - Xử lý `#22`, `#23`, `#24`, `#26`, `#37`–`#48` (N+1 queries, polling 3s, token Dark Mode, xóa ~550+ dòng mã chết ở `SummarySession` frontend, `AIGateway` chưa dùng và nhánh NotebookLM không tới được).

---

## 7. Kết luận Cuối cùng (Verdict)

**FAIL** — Còn các lỗi nghiêm trọng về bảo mật/cách ly dữ liệu (`#7`, `#13`, `#14`, `#15`), lỗi crash trực tiếp trên production (`#2`, `#6`, `#17`, `#27`), và nhiều yêu cầu cốt lõi chưa được nối vào luồng chạy thực (`#1`, `#3`, `#4`, `#5`, `#9`, `#10`, `#11`, `#12`, `#18`) cần khắc phục trước khi phát hành.

- **Tinh gọn (Lean):** Có thể xóa khoảng **~550+ dòng mã chết/trùng lặp** (`SummarySession` frontend, lớp bọc `AIGateway` không dùng, nhánh NotebookLM bị chặn).
- **Chưa kiểm tra được:** Chưa thể chạy trực tiếp `pytest`, `ruff`, `mypy`, `alembic upgrade/downgrade` trên PostgreSQL thật và model ONNX `intfloat/multilingual-e5-small` / Ollama thật (máy host chưa có virtualenv backend và container backend không cài công cụ dev; phần frontend đã chạy và vượt qua `vue-tsc`, `vite build` cùng toàn bộ 106 unit test).
