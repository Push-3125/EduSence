# Đặc tả Kiến trúc: Tách bạch Khung chương (`CourseChapter`) khỏi Tệp vật lý (`Document`)

- **Phiên bản**: v4 (Production-Ready — đã đối chiếu mã nguồn thật và PostgreSQL 16.16)
- **Mục tiêu**: Thoát khỏi giả định *happy case* ("1 file = 1 chapter" / "1 textbook duy nhất"), bảo toàn dữ liệu học tập của sinh viên, chống race condition trên Celery + PostgreSQL và đảm bảo triển khai an toàn theo mô hình **Expand → Migrate → Contract**.

---

## 1. Dữ liệu hệ thống đã kiểm chứng

Kiểm tra trực tiếp trên PostgreSQL 16.16 (`pgvector 0.8.7`) và mã nguồn `main` (`6b062b6`):

1. **Vector store**: `document_chunks.embedding` dùng `pgvector` (`Vector(384)`, model `intfloat/multilingual-e5-small`), index `idx_document_chunks_embedding_hnsw` và `idx_document_chunks_chapter_id` nằm chung bảng `document_chunks`. Không có Qdrant/Chroma tách rời — cập nhật `document_chunks.chapter_id` đồng bộ tức thì cho truy xuất RAG theo chương.
2. **Toàn bộ khóa ngoại (`pg_constraint`) trỏ tới `course_chapters.id`** (đúng 4 FK):
   - `document_chunks.chapter_id` → `ON DELETE SET NULL`
   - `questions.chapter_id` → `ON DELETE SET NULL` (kèm 2 cột snapshot denormalized `questions.chapter_index`, `questions.chapter_name` và `question_banks.chapter_index`, `question_banks.chapter_name` — trong đó `question_banks` hiện **chưa có** cột `chapter_id`).
   - `chapter_clo_mappings.chapter_id` → `ON DELETE CASCADE`
   - `user_weakness_profiles.chapter_id` → `ON DELETE CASCADE`
3. **Điểm yếu & hysteresis**: `WeaknessService.recalculate_and_get_analysis()` ([weakness_service.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/weakness_service.py)) tính lại toàn bộ `history_rows` theo thứ tự `graded_at ASC` qua `evaluate_scope_attempts()` nên bảo toàn chính xác hysteresis (`min_q`, `weak_thresh`, `recover_thresh`).
4. **Mở khóa Bài thi Tổng kết**: `practice_service.py` đang suy diễn "chương cuối" bằng `max(chapter_index)` rồi đối chiếu `QuestionBank.chapter_index == last_chapter.chapter_index`.

---

## 2. Kiến trúc mục tiêu (Spec v4)

### 2.1. Tổng hợp đa tài liệu cho một Chương (Multi-document Chapter Aggregation)
- Đổi nguồn đọc của `summarize_chapter()` và các luồng cấp chương sang truy vấn `document_chunks WHERE chapter_id = :id` (chỉ đọc fallback theo `(source_document_id, start_chunk_index..end_chunk_index)` trước khi hoàn tất Contract migration ở Commit 7).
- **Thứ tự đọc xác định (deterministic)**: sắp xếp theo `(documents.created_at ASC, documents.id ASC, document_chunks.chunk_index ASC)` trong từng nhóm nguồn để tránh rối thứ tự khi `created_at` trùng nhau trong cùng transaction upload hàng loạt.
- **Phân bổ Token Budget theo tỷ lệ token thật (`count_tokens`)**:
  - Khi chương có cả `textbook` và `lecture`: cấp **`70%` budget cho `textbook` và `30%` budget cho `lecture`** (nếu có tài liệu `other` được gắn thủ công vào chương, trích tối đa `15%` từ phần lớn hơn).
  - **Spillover tự động**: nếu một nhóm dùng không hết hạn mức được cấp, phần dư tự động nhường lại cho nhóm còn lại (chương chỉ có 1 nguồn được dùng `100%` budget).
- Bỏ guard `if chapter.source_document_id is not None` khi đồng bộ tóm tắt tổng quan để chương tạo từ `syllabus_outline` hoặc chương bị xóa file gốc vẫn cập nhật trạng thái bình thường.

### 2.2. Vai trò tài liệu (`document_role`) & Upload Queue
- **UI Upload Queue (`DropzoneArea` / `useUploadQueue`)**: tách `document_role` độc lập cho từng tệp trong hàng đợi, kèm gợi ý role theo tên tệp (`đề cương` → `syllabus`, `giáo trình` → `textbook`, `đề thi / bài tập / ngân hàng` → `other`) và dropdown tùy chọn `target_chapter_id` ("Gắn vào chương có sẵn").
- **`syllabus`**: trong cùng 1 lần gọi LLM extraction (giữ trần `4.500` token), bổ sung trường optional `chapters: [{index, title}]` đặt ở cuối JSON schema kèm rule *chỉ trích xuất nếu đề cương liệt kê rõ cấu trúc Chương/Chapter; nếu chỉ có lịch giảng theo Tuần/Buổi thì trả về `[]`*. Parse riêng phần `chapters` ở bước hậu xử lý để lỗi hoặc cắt cụt phần này **không bao giờ làm mất danh sách CLO**. Khi môn chưa có chương, khởi tạo khung `source_mode = 'syllabus_outline'`, `origin_mode = 'syllabus_outline'`.
- **`other`**: mặc định `chapter_id = NULL` (trừ khi sinh viên chọn `target_chapter_id` lúc upload). Giai đoạn 2 mới cân nhắc auto-tagging qua centroid sau khi calibrate ngưỡng.

### 2.3. Chuẩn hóa In-place Promotion 2 pha & Khớp có thứ tự khi upload `textbook`
Tách rõ 2 pha để tránh giữ lock DB khi gọi AI/embedding và tránh vòng lặp retry (livelock) khi upload hàng loạt:
- **Pha 1 — Ngoài lock (chỉ làm 1 lần, không phụ thuộc cấu trúc môn)**:
  - Chunking, tạo chunk embedding, trích xuất TOC giáo trình, tính embedding tiêu đề chương bằng cùng model `intfloat/multilingual-e5-small` (384 chiều, tiền tố `passage:` thống nhất).
- **Pha 2 — Trong transaction ngắn dưới lock `pg_advisory_xact_lock(64001, hashtext(CAST(:course_id AS text)))`**:
  - Chạy logic quyết định nhẹ trên các vector/metadata đã tính sẵn (DP alignment 1-1 có thứ tự trên tiêu đề `syllabus_outline` và `lecture_1to1` kèm ngưỡng `top1` + khoảng cách `margin` với hạng nhì, kết hợp số chương parse từ tiêu đề gốc như `Chương 3` → `3`).
  - **Trường hợp tự tin cao**: cập nhật đè tại chỗ (**in-place `UPDATE`**, giữ nguyên khóa chính `course_chapters.id` và giữ `origin_mode`) dùng cơ chế dịch `chapter_index` 2 pha (`+10000` tạm rồi về `1..N`) để không đụng `uq_course_chapters_course_index`.
  - **Trường hợp khớp mơ hồ (hoặc lệch 1:N / N:1, khác ngôn ngữ)**: không ép promote hay gán nhầm CLO — lưu gợi ý vào bảng `chapter_match_suggestions` (`status = 'pending'`) để người học xác nhận ghép thủ công qua cùng hàm gộp chuẩn.
  - **Khi gộp nhiều chương phụ (`secondary_ids`) vào 1 chương chính (`primary_id`)**:
    1. Re-point `document_chunks.chapter_id = :primary_id`.
    2. Đồng bộ `chapter_id`, `chapter_index`, `chapter_name` trên **cả `questions` lẫn `question_banks`** cho **tất cả các chương bị gộp HOẶC bị dời `chapter_index`**.
    3. Gộp `chapter_clo_mappings` bằng `INSERT INTO chapter_clo_mappings (chapter_id, clo_id) SELECT DISTINCT :primary_id, clo_id FROM chapter_clo_mappings WHERE chapter_id = ANY(:secondary_ids) ON CONFLICT (chapter_id, clo_id) DO NOTHING`.
    4. **Tính lại `user_weakness_profiles` trong cùng transaction trước khi `DELETE` chương phụ** cho toàn bộ user có `practice_answers` gắn với các chương bị ảnh hưởng (nếu đo thực tế trên staging vượt ngưỡng lock mục tiêu, chuyển sang cơ chế đánh dấu chuyển tiếp idempotent ngoài lock).
    5. `DELETE` các dòng chương phụ chỉ sau khi bước 1–4 đã hoàn tất trong transaction.
  - **Trường hợp `textbook` thứ hai trùng chỉ số/tiêu đề**: gộp chunk vào chương `textbook_toc` tương ứng thay vì nhân đôi chương.
  - **Slide ngoại lệ không khớp**: đẩy xuống cuối sau dãy chương giáo trình (`max_index + 1`).

### 2.4. Bảo vệ đồng bộ (Concurrency, Idempotency, Submission Race & IDOR)
- **Phạm vi lock**: mọi luồng thay đổi cấu trúc chương (Celery post-ingestion, `delete_document`, tạo/sửa/đổi tên chương, xác nhận `chapter_match_suggestions`, gắn `target_chapter_id`) đều dùng chung helper `acquire_course_chapter_lock(session, course_id)`.
- **HTTP `lock_timeout`**: mọi endpoint HTTP lấy lock đặt `SET LOCAL lock_timeout = '3s'`; nếu hết timeout, bắt lỗi Postgres và trả HTTP `409`/`503` với thông báo tiếng Việt thân thiện để UI hiển thị thử lại sau.
- **Race với luồng nộp bài**: khi student nộp bài đang giữ `question.chapter_id` cũ vừa bị gộp/xóa, bắt lỗi FK khi upsert weakness → đọc lại `question.chapter_id` mới nhất và retry upsert.
- **Idempotency worker**: đánh dấu `documents.chapters_processed_at` và kiểm tra lại dưới lock để Celery retry (`acks_late`) không tạo chương trùng hoặc promote 2 lần.
- **`target_chapter_id`**: validate chặt `target_chapter.course_id == document.course_id` và quyền user tại API (chống IDOR); trong worker dưới lock nếu `target_chapter_id` không còn tồn tại (đã bị gộp/xóa trước đó), fallback an toàn thay vì crash task.

### 2.5. Diệt "Chương ma" an toàn & Bảo vệ `syllabus_outline`
- Mọi kiểm tra chương rỗng đều đếm `COUNT(document_chunks.id) WHERE chapter_id = :id` (tuyệt đối không suy từ `source_document_id IS NULL`).
- Khi `delete_document` đưa `chunk_count` của chương về `0`:
  - Nếu `origin_mode == 'syllabus_outline'`: **hạ cấp về `source_mode = 'syllabus_outline'`** (không xóa dòng, bảo toàn 100% `chapter_clo_mappings`).
  - Chỉ tự động xóa hẳn chương khi **đủ cả 4 điều kiện**: `chunk_count == 0`, `is_edited == False`, `origin_mode != 'syllabus_outline'`, và không còn `questions` hay lịch sử làm bài gắn vào chương.
  - Các trường hợp còn lại giữ nguyên bản ghi và trả `has_source_chunks = False`; endpoint `summarize_chapter()` **chặn trực tiếp ở server** (HTTP `400`/`409`) khi `chunk_count == 0`, đồng bộ với UI khóa nút Tóm tắt lại.

### 2.6. Version Counter & Compare-and-Set (CAS) cho Tóm tắt
- Cấp môn học: `courses.chapter_structure_version` (tăng mỗi khi thêm/xóa tài liệu, promote, gộp, đổi cấu trúc chương) và `course_summaries.based_on_structure_version` + `summary_generation_seq`.
  - Môn bị coi là cần cập nhật tổng quan (`is_overview_stale`) khi `courses.chapter_structure_version > COALESCE(course_summaries.based_on_structure_version, -1)`.
- Cấp chương: `course_chapters.content_version` (tăng tại mọi điểm thêm/gỡ/re-point chunk của chương) và `course_chapters.summary_based_on_version` + `summary_generation_seq`.
- Ghi kết quả tóm tắt bằng điều kiện **CAS (`<=` + `summary_generation_seq` đơn điệu)**:
  - Đọc `start_version` lúc bắt đầu job, cấp `new_seq` mới.
  - `UPDATE ... WHERE COALESCE(based_on_version, -1) <= :start_version AND summary_generation_seq < :new_seq` → cho phép user chủ động "Tóm tắt lại" khi cấu trúc không đổi (`==`), nhưng chặn tuyệt đối job cũ chạy chậm ghi đè kết quả mới hơn.

### 2.7. Mở khóa Bài thi Tổng kết (`Final Exam Unlock`)
- Định nghĩa "chương cuối" là **chương cuối có nội dung luyện tập thực sự** (có `QuestionBank` hoặc `questions` gắn với chương), bỏ qua `syllabus_outline` rỗng, chương có `has_source_chunks = False` hoặc slide phụ chưa luyện tập.
- Lưu đơn điệu `courses.final_exam_unlocked_at`: một khi học viên đã mở khóa bài thi tổng kết cho môn học, không bao giờ bị khóa lại khi cấu trúc chương thay đổi hoặc khi tải thêm tài liệu mới. *(Đã xác nhận trên `courses`: mỗi bản ghi `Course` gắn chặt 1 `user_id NOT NULL` là không gian học tập cá nhân, tương đồng với `courses.final_exam_prompted_at`, nên cột trên `courses` đã mang ngữ nghĩa theo từng học viên.)*

---

## 3. Chiến lược triển khai theo 7 Commit độc lập (Expand → Migrate → Contract)

| Commit | Phạm vi & Mục tiêu |
| :-: | :--- |
| **1** | **Expand Migration `0023` + ORM Models**: thêm `origin_mode` (nullable ở Expand — code đọc dùng `COALESCE(origin_mode, source_mode)` để bản `0022` rollback không ghi nhầm), các cột version/seq với `server_default` đầy đủ, `courses.final_exam_unlocked_at`, `question_banks.chapter_id`, `documents.target_chapter_id`/`chapters_processed_at`, `post_update=True` trên `CourseChapter.source_document`, bảng `chapter_match_suggestions` với partial unique index cho `status = 'pending'`, nới `ck_course_chapters_source_mode`. **Giữ nguyên** `start/end_chunk_index` và **không đổi hành vi runtime**. `downgrade()` chặn fabricate dữ liệu nếu còn `syllabus_outline`. |
| **2** | **Concurrency & Security Guard**: helper `acquire_course_chapter_lock`, `SET LOCAL lock_timeout = '3s'` cho HTTP kèm trả `409`/`503`, kiểm tra IDOR cho `target_chapter_id`, gắn lock vào mọi luồng ghi chương. |
| **3** | **Batch Backfill + Multi-doc Read Path**: script backfill độc lập (ngoài Alembic) cập nhật `document_chunks.chapter_id` theo batch (phát hiện & log range chồng nhau, `VACUUM ANALYZE`) và `question_banks.chapter_id` (yêu cầu khớp đồng thời cả `chapter_index` + `chapter_name` chuẩn hóa, đối chiếu chéo `questions.chapter_id`; lệch thì giữ `NULL` và xuất báo cáo). Đổi read path `summarize_chapter()` sang `chapter_id` (`70/30` token budget + spillover, fallback range dữ liệu cũ, chặn `chunk_count == 0` phía server). |
| **4** | **Version Counter & CAS**: tăng `chapter_structure_version` / `content_version` ở mọi điểm thay đổi; ghi CAS với `<=` + `summary_generation_seq` cho tóm tắt tổng quan và tóm tắt chương. |
| **5** | **Promotion, Merge, Unlock Fix & Upload Queue (sau Feature Flag)**: bật 2-phase promotion/merge, đồng bộ `questions`/`question_banks`, recompute weakness trong transaction (+ retry race khi nộp bài), sửa `Final Exam Unlock` (`final_exam_unlocked_at`), diệt chương ma bảo vệ `syllabus_outline` và câu hỏi lịch sử, tách `document_role` + `target_chapter_id` trên UI. |
| **6** | **Syllabus Outline + Ordered DP Alignment + Pending Match UI**: trích `chapters` tách lỗi khỏi CLO, khớp 1-1 bằng `e5-small` DP có thứ tự, API + UI duyệt `chapter_match_suggestions`. |
| **7** | **Contract Migration (sau khi 5–6 ổn định trên Production)**: bỏ `start_chunk_index`, `end_chunk_index` và nhánh fallback range cũ. |

**Quy trình tiền deploy (từ Commit 5 trở đi):** chỉ chạy dry-run trên VM staging Azure hoặc dump đã ẩn danh hóa (không restore PII lên máy cá nhân); luôn tạo backup mới ngay trước migration và test restore ít nhất 1 lần.

---

## 4. Ma trận kiểm thử bắt buộc (PostgreSQL 16 thật)

1. **Migration & Expand/Downgrade**: `0023` nâng cấp sạch, `downgrade()` báo lỗi khi còn `syllabus_outline` và xuống lại `0022` sạch khi đã dọn.
2. **Concurrency 2 connection thật**: `asyncio.gather` chạy song song 2 session cùng môn (ingest đồng thời, ingest vs `delete_document`, HTTP `lock_timeout` trả `409`/`503`).
3. **Hysteresis Equivalence**: test so sánh profile tính lại qua `WeaknessService` trên dữ liệu lịch sử với profile hiện tại cho kết quả trùng khớp 100% (`weighted_score`, `questions_answered`, `is_weak`).
4. **Submission vs Merge Race**: nộp bài khi `question.chapter_id` trỏ chương vừa bị gộp/xóa phải tự resolve sang chương mới, không vỡ FK.
5. **Final Exam Unlock Edge Cases**: 3 test case bắt buộc cho: (a) chương cuối `syllabus_outline` 0 chunk, (b) promotion giữ slide ngoại lệ ở cuối, (c) chương `has_source_chunks = False` ở cuối sau xóa tài liệu + giữ trạng thái đã mở khóa vĩnh viễn.
6. **Multi-doc Budget & Deduplication**: chia đúng `70/30` theo token (`count_tokens`) + spillover; 2 bank gộp chung chương không làm trùng câu hỏi hoặc lệch tỷ lệ sinh đề.

---

## 5. Câu hỏi mở (Cần đo trước khi chốt ngưỡng ở Commit 5–6)

1. **Ngưỡng khớp tiêu đề bằng `intfloat/multilingual-e5-small`**: cần calibrate thực nghiệm ngưỡng `top1` cosine và khoảng cách `margin = top1 - top2` (cùng prefix `passage:`) trên các bộ giáo trình/đề cương tiếng Việt và song ngữ thật của dự án (như `POS361`).
2. **Thời gian thực thi `WeaknessService` trong lock**: cần đo p95 latency thực tế của hàm tính lại weakness khi giữ advisory lock trên dữ liệu staging; nếu vượt ngưỡng chấp nhận, chuyển sang phương án giữ bảng đệm trung gian và recompute batch bất đồng bộ sau commit.
3. **Chính sách xóa thủ công chương đang có câu hỏi/lịch sử**: chốt UX khi người học chủ động bấm "Xóa chương" đối với chương đã có ngân hàng câu hỏi hoặc lượt làm bài (chuyển `questions.chapter_id = NULL` vào mục "Chưa phân loại", yêu cầu chọn chương đích để chuyển, hay cho phép ẩn/archive chương).

---

## 6. Ghi chú hệ quả kiến trúc bổ sung (mang theo từ Commit 1)

1. **`effective_origin_mode` và bẫy `NULL` từ Expand → Contract**:
   - Trong pha Expand (migration `0023`), `course_chapters.origin_mode` được giữ nullable để tương thích khi rollback về code `0022`.
   - Mọi đường đọc ở Python PHẢI đi qua helper `effective_origin_mode(chapter)` (`chapter.origin_mode or chapter.source_mode`) và mọi truy vấn SQL PHẢI dùng `COALESCE(origin_mode, source_mode)`. Không bao giờ so sánh trực tiếp `chapter.origin_mode != 'syllabus_outline'` vì `None != 'syllabus_outline'` là `True` trong Python trong khi `NULL != 'syllabus_outline'` là `NULL` (falsy) trong SQL.
   - Mọi luồng code mới tạo chương phải gán `origin_mode` tường minh; migration Contract sau này phải chạy `UPDATE course_chapters SET origin_mode = source_mode WHERE origin_mode IS NULL` trước khi siết `NOT NULL`.
2. **`Course` thuộc sở hữu một học viên (`user_id` đơn nhất)**:
   - Mỗi khóa học chỉ gắn với 1 `user_id`, nên tính lại weakness (`WeaknessService`) trong transaction gộp chương chỉ xử lý cho 1 user — độ trễ hoàn toàn kiểm soát được trong course advisory lock.
   - Chống IDOR cho `target_chapter_id` chỉ cần xác minh khóa học/chương đích thuộc `current_user.id` và đúng `course_id`.
3. **Ràng buộc & lịch sử `chapter_match_suggestions`**:
   - Partial unique index `uq_chapter_match_suggestions_pending_pair` dùng `WHERE status = 'pending'`. Lưu ý nếu sau này có gợi ý với `target_chapter_id IS NULL` (tạo chương mới), cần cân nhắc `NULLS NOT DISTINCT` ở Postgres 16 để tránh trùng lặp.
   - Gợi ý gắn FK `ON DELETE CASCADE` tới `course_chapters`: khi chấp nhận gộp và xóa chương nguồn, bản ghi gợi ý cũng bị dọn theo (hoặc cần chuyển sang `SET NULL` + snapshot tên chương nếu về sau muốn giữ audit log).
   - Nên lưu `chapter_structure_version` tại thời điểm tạo gợi ý để phát hiện gợi ý lỗi thời khi user bấm áp dụng.
4. **Cập nhật `content_version` tường minh (không dùng trigger/`before_update` mù)**:
   - Do quan hệ vòng `CourseChapter` ↔ `Document` dùng `post_update=True`, SQLAlchemy sẽ phát sinh thêm câu `UPDATE` sau `INSERT` chương mới. Vì vậy không tăng `content_version` bằng listener `before_update` chung chung hay trigger mù; mọi tăng `content_version` phải được thực hiện tường minh tại service/repository nghiệp vụ (Commit 4).
5. **Backlog vận hành bổ sung**:
   - **Cảnh báo & metric Production cho lock guard**: Gắn counter/alert khi cảnh báo thiếu `acquire_course_lock` xuất hiện trên Production để phát hiện sớm đường ghi mới bị sót lock (tránh chìm trong log).
   - **Dọn file mồ côi trên MinIO**: Thêm Celery Beat / cron job đối soát định kỳ giữa bucket MinIO và bảng `documents` để dọn rác trong các trường hợp upload xong MinIO nhưng lỗi DB hoặc xóa DB thành công nhưng lỗi xóa MinIO.
