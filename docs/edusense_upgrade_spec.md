# Đặc tả Yêu cầu Kỹ thuật Chi tiết — Nâng cấp Hệ thống EduSense (YC 1–13 & Ràng buộc UI/UX)

> [!IMPORTANT]
> Tài liệu này là nguồn chuẩn kỹ thuật (Single Source of Truth) để đội ngũ phát triển / AI Agent triển khai đồng bộ trên cả Backend (FastAPI, PostgreSQL + pgvector, Celery, Redis) và Frontend (Vue 3 + TypeScript + Tailwind CSS), tuân thủ nghiêm ngặt các Invariants trong `AGENTS.md`.

---

## 1. Tổng quan Kiến trúc & Nguyên tắc Bắt buộc

### 1.1. Sơ đồ luồng tổng thể sau nâng cấp

```mermaid
flowchart TD
    UI["Vue 3 Frontend<br/>(2 Entry Points + Inline Edit + Cost & Confidence UI)"] --> API["FastAPI Routers (Thin Layer)"]
    API --> SVC["Service Layer<br/>(Summary / CLO / Grading / Personalization / Export)"]
    SVC --> GATE["Unified AI Gateway (app/providers/)<br/>Token Budget + Cache + Circuit Breaker"]
    GATE --> C1["Cloud Provider 1<br/>(DeepSeek / Gemini)"]
    GATE --> C2["Cloud Provider 2<br/>(Gemini / DeepSeek)"]
    GATE --> OL["Local Ollama<br/>(qwen2.5:3b / 7b)"]
    GATE --> GD["Graceful Degradation<br/>(Vector Snippets / Pending Regrade)"]
    SVC --> EMB["Shared Dense Embedding Layer<br/>(intfloat/multilingual-e5-small 384d / bge-m3 1024d)"]
    SVC --> CEL["Celery Workers + Redis<br/>(Map-Reduce Batch + Checkpoints + Polling)"]
    SVC --> REPO["Repositories (PostgreSQL + pgvector + MinIO)"]
```

### 1.2. Ràng buộc kiến trúc (EduSense Invariants)
- **Layering:** `routers/` → `services/` → `repositories/`. Router không chứa business logic và không import repository trực tiếp.
- **Single AI Gateway:** Mọi lời gọi Cloud LLM, Local Ollama và Dense Embedding chỉ đi qua `app/providers/`.
- **Tenant Isolation:** Mọi truy vấn DB, Vector DB (`pgvector`), Cache và Export phải lọc chặt theo `user_id` và `course_id`.
- **Untrusted Context Fencing:** Toàn bộ nội dung tài liệu, bài làm sinh viên và bản tóm tắt chỉnh tay đi vào prompt đều phải bọc qua `PromptSanitizer`.
- **Reversible Migrations:** Mọi thay đổi schema chỉ thực hiện qua Alembic migration có `downgrade()` an toàn.

---

## 2. Đặc tả Chi tiết Từng Yêu cầu

### Nhóm A: Tóm tắt theo tiến độ, Dữ liệu lớn, Token & Chuẩn đầu ra (YC 1–5)

#### YC 1 — Chỉnh sửa trực tiếp phần tóm tắt (Inline Editor)
- **Phạm vi:** Áp dụng cho cả **Tóm tắt tài liệu** (`summaries`) và **Tóm tắt chương / môn học** (`course_summaries` / `course_chapters`).
- **Hành vi UI:** Cho phép chỉnh sửa trực tiếp ngay trên khung hiển thị (inline editor Markdown/plain text), có nút *Lưu* và *Hủy*.
- **API Contracts:**
  - `PATCH /api/v1/summaries/{summary_id}`
  - `PATCH /api/v1/courses/{course_id}/chapters/{chapter_id}/summary`
  - Payload: `{ "content": "<updated_markdown_text>" }`
- **Lưu trữ & Đồng bộ:**
  - Ghi đè trực tiếp lên cột `content` (không lưu lịch sử nhiều phiên bản).
  - Cập nhật `is_edited = true` và `updated_at = NOW()`.
  - **Bắt buộc:** Toàn bộ luồng phía sau (tổng hợp cụm chương, sinh bài tập chương, sinh đề cuối kỳ/tổng kết môn, gợi ý ôn phần yếu) phải đọc trực tiếp từ bản `content` mới nhất đã chỉnh sửa.

#### YC 2 — Xử lý dữ liệu lớn (`Batch Processing` + `Post-processing`)
- **Giới hạn đầu vào:** Tối đa **50MB** và **500 trang** mỗi tài liệu (validate trước khi lưu/ingest). Ưu tiên PDF/DOCX dạng text chuẩn; với PDF scan (không có text layer hoặc tỷ lệ text quá thấp), hiển thị cảnh báo rõ và giới hạn số trang xử lý (cấu hình qua `MAX_SCAN_OCR_PAGES`).
- **Pipeline Map-Reduce bất đồng bộ (Celery):**
  1. **Tiền xử lý & Chia lô (Batching):** Làm sạch text, chia theo ranh giới chương/đoạn vừa khít Token Budget từng lô.
  2. **Map Phase:** Tóm tắt song song/tuần tự từng lô qua Celery worker.
  3. **Checkpoint từng lô:** Sau mỗi lô hoàn tất, lưu trạng thái và kết quả trung gian (`batch_index`, `status`, `partial_output`) vào bảng `batch_job_checkpoints` (hoặc Redis kèm persistence) để khi gặp lỗi mạng/worker restart có thể **resume từ đúng lô lỗi**, không chạy lại từ đầu.
  4. **Reduce & Post-processing Phase:** Gộp các kết quả trung gian, chạy bước hậu xử lý để **khử ý trùng lặp** (dùng Dense Embedding kiểm tra tương đồng câu/đoạn) và **chuẩn hóa cấu trúc Markdown** (heading, bullet, bảng, công thức).
- **Cập nhật tiến độ:** Frontend gọi **Polling** (`GET /api/v1/jobs/{job_id}`) để lấy `progress_percent`, `completed_batches`, `total_batches`, `current_stage`, `status`.

#### YC 3 — Kiểm soát chi phí Token toàn diện
- **Đo lường chính xác:**
  - Loại bỏ hoàn toàn cơ chế cắt cứng `[:60]` chunk và ước lượng thô bằng `.split()`.
  - Dùng **tokenizer chuẩn** (vd `tiktoken` / model tokenizer) để đếm token **trước khi gửi** (preflight check) và ghi nhận **actual usage** (`prompt_tokens`, `completion_tokens`, `total_tokens`) từ response API sau khi gọi.
- **Trần ngân sách 2 cấp (Token Budget):**
  1. **Cấp tính năng / Request:** Cấu hình trần `max_input_tokens` và `max_output_tokens` riêng cho từng tác vụ (`chat`, `summary`, `question_gen`, `grading`, `clo_extract`).
  2. **Cấp người dùng / Ngày:** Bộ đếm nguyên tử trong Redis theo `user_id` + ngày (`fail-closed` nếu Redis down).
- **Tối ưu đầu vào & Định tuyến:**
  - **Pre-filter tự động:** Lọc bỏ header/footer lặp lại, số trang, mục lục thừa, danh mục tài liệu tham khảo (References/Bibliography) trước khi embed hoặc gửi LLM.
  - **Cache kết quả trùng lặp:** Hash `(content_hash, clo_hash, mode, model)` lưu cache Redis/DB để tái sử dụng nếu đầu vào không đổi.
  - **Model Routing:** Tác vụ nhẹ (trích xuất nhanh, chuẩn hóa) dùng model nhẹ/rẻ; tác vụ phức tạp (chấm tự luận khó, Reduce tổng hợp) dùng model chính.
- **Hành vi khi chạm trần ngân sách:** **Tự động chuyển sang Local Ollama** (`fallback_reason = "budget_exceeded"`). Chỉ chặn request khi Local Ollama cũng không khả dụng.
- **Theo dõi chi phí:**
  - Lưu `estimated_cost` (tính theo bảng giá cấu hình từng provider/model) vào `ai_usage_logs`.
  - Cung cấp API `GET /api/v1/usage/summary` và **bảng thống kê gọn** trên giao diện (tổng token, chi phí ước tính phân theo tính năng & provider).

#### YC 4 — Tùy chọn tóm tắt theo tiến độ học
- **Bỏ hoàn toàn** tính năng tóm tắt toàn bộ tài liệu một lúc để tránh lãng phí token khi người dùng chỉ học từng phần.
- **Định dạng cố định:** Không cung cấp tùy chọn độ dài hay văn phong; đầu ra luôn cố định ở chế độ **Chi tiết + Định dạng trọng tâm ôn tập (thi, kiểm tra)**.
- **3 chế độ phạm vi người dùng được chọn:**
  1. `chapter_current` — **Tóm tắt chương hiện tại (mặc định):** Chỉ đọc chunk thuộc chương đang chọn.
  2. `chapter_cluster` — **Tổng hợp cụm chương đã học:** Tái sử dụng trực tiếp các bản tóm tắt chương sẵn có (ưu tiên bản đã sửa tay `is_edited = true`) để tổng hợp liên kết kiến thức, không đọc lại raw PDF.
  3. `document_outline` — **Tổng quan khung tài liệu:** Chỉ đọc mục lục / tiêu đề / đoạn mở đầu để dựng khung kiến thức tổng quan.
- **Quy tắc 1 bản duy nhất/chương:** Mỗi chương chỉ giữ 1 bản tóm tắt hiện hành. Nếu người dùng bấm tóm tắt lại trên chương đang có `is_edited = true`, Frontend bắt buộc hiện hộp thoại **cảnh báo xác nhận ghi đè bản đã chỉnh sửa**.

#### YC 5 — Bám sát Chuẩn đầu ra (CLO — Course Learning Outcomes)
- **2 cách nạp CLO:**
  1. **Tự động:** AI trích xuất danh sách CLO từ file Đề cương môn học (Syllabus) mà người dùng tải lên.
  2. **Thủ công:** API & UI cho phép người dùng thêm, sửa, xóa CLO trực tiếp trong môn học.
- **Cấu trúc lưu trữ & Ánh xạ:**
  - Lưu danh sách CLO ở cấp **Môn học** (`course_clos`: `code` như `CLO1`, `CLO2`, `description`, `source`).
  - Ánh xạ chi tiết xuống từng **Chương** (`chapter_clo_mappings`) để khi tóm tắt hoặc sinh câu hỏi cho chương $X$, prompt **chỉ nạp đúng các CLO thuộc chương $X$**.
- **Fallback khi thiếu CLO:** Nếu môn học chưa có CLO, hệ thống vẫn chạy ở chế độ tiêu chuẩn bình thường, kèm **banner gợi ý bổ sung CLO** trên UI.
- **Gắn nhãn hiển thị:** Lưu `clo_ids` (JSONB) vào từng mục tóm tắt và từng câu hỏi trong DB; hiển thị badge **`[CLO1]`**, **`[CLO2]`** trực tiếp trên từng mục tóm tắt và từng câu hỏi.

---

### Nhóm B: Chấm điểm ngữ nghĩa, Bỏ đếm từ & Log độ tin cậy (YC 6–8)

#### YC 6 & 7 — Dense Embedding, Chấm theo từ đồng nghĩa & Bỏ thuật toán đếm từ
- **Loại bỏ hoàn toàn:**
  - Xóa/thay thế thuật toán đếm từ / n-gram overlap (`compute_ngram_overlap`) trong `grounding_checker.py`.
  - Bỏ cơ chế so khớp chuỗi cứng đơn thuần trong `grading_service.py`.
- **Tầng Dense Embedding dùng chung (`app/providers/embedding_adapter.py`):**
  - Chọn model dựa trên benchmark MTEB đa ngôn ngữ, cấu hình hoàn toàn qua biến môi trường:
    - Mặc định (máy CPU/RAM nhẹ): `EMBEDDING_MODEL=intfloat/multilingual-e5-small` (`EMBEDDING_DIMENSION=384`).
    - Nâng cấp (khi có GPU/RAM dư): `EMBEDDING_MODEL=BAAI/bge-m3` (`EMBEDDING_DIMENSION=1024`).
  - Dùng chung 1 tầng Dense Embedding này cho: **RAG Retrieval**, **Grounding Verification**, **Chấm điểm ngữ nghĩa**, và **Lọc trùng câu hỏi**.
  - *(Tùy chọn)* Cho phép kết hợp nhẹ **BM25** (Hybrid Search) riêng ở khâu truy xuất RAG để tăng độ chính xác cho thuật ngữ kỹ thuật/mã môn chuyên ngành.
- **Pipeline Chấm điểm 3 tầng (cho Câu trả lời ngắn & Tự luận):**
  1. **Tầng 1 — Chuẩn hóa + Khớp `accepted_synonyms` (0 token):** Khi sinh câu hỏi ngắn, AI sinh kèm danh sách `accepted_synonyms` (các từ đồng nghĩa/viết tắt hợp lệ). Chuẩn hóa văn bản và đối chiếu khớp ngay lập tức nếu trùng.
  2. **Tầng 2 — Dense Embedding Cosine Similarity:** Tính độ tương đồng ngữ nghĩa giữa câu trả lời của sinh viên và đáp án chuẩn / các ý chính (xử lý tốt từ đồng nghĩa ngoài danh sách định sẵn).
     - Điểm similarity cao rõ rệt (câu ngắn, không chứa phủ định đối nghịch) → quy đổi điểm thành phần ngay.
     - Điểm similarity rất thấp → điểm thấp/0.
  3. **Tầng 3 — LLM chấm theo Rubric ý chính:** Bắt buộc kích hoạt cho **toàn bộ câu Tự luận (`essay`)** và **vùng điểm lưng chừng của câu ngắn** (tránh bẫy câu phủ định như *"không phải..."*, *"trái ngược với..."* mà Cosine Similarity dễ chấm nhầm).
  - **Đầu ra chấm điểm:** Trả **điểm thành phần (`0–100%`)** quy đổi về thang điểm câu, kèm nhận xét ngắn gọn, rõ ý đúng/thiếu; backend tự cộng tổng điểm từ breakdown và kẹp biên `[0, max_score]`.

> [!WARNING]
> **Ràng buộc Migration pgvector & Startup Check (Bắt buộc cho Phase 1):**
> - Chốt mặc định **`384` chiều (`intfloat/multilingual-e5-small`)** cho máy demo nhẹ.
> - Alembic migration đổi từ `vector(768)` sang `vector(384)` bắt buộc theo đúng trình tự an toàn: **Drop index cũ → `ALTER COLUMN ... TYPE vector(384) USING NULL` → Tạo lại index → Chạy script / Celery task re-embed lại toàn bộ dữ liệu cũ**.
> - Thêm bước **startup verification** kiểm tra `model_dim == DB_VECTOR_DIM` ngay khi khởi động app (fail-fast nếu lệch chiều).
> - **Tiền tố E5 & Cấu hình ngưỡng:** Khi dùng dòng `intfloat/multilingual-e5`, bắt buộc tự động gắn tiền tố `"query: "` cho truy vấn và `"passage: "` cho đoạn văn/tài liệu. Toàn bộ ngưỡng confidence (`0.35` / `0.50` / `0.75`), ngưỡng chấm điểm và ngưỡng lọc trùng phải đưa vào `config/settings` (không hardcode), kèm **1 file test hiệu chỉnh 10 cặp câu tiếng Việt** (đồng nghĩa, phủ định, khác nghĩa) để căn chỉnh ngưỡng thực tế.

#### YC 8 — Log độ tin cậy (`confidence`) của câu trả lời AI
- **Phạm vi áp dụng:** Mọi luồng cốt lõi — **RAG Chat**, **Chấm bài**, **Tóm tắt chương**, **Sinh câu hỏi**.
- **Cách tính minh bạch (không để LLM tự bịa con số):**
  - Tính `confidence_score` ($0.0 \text{ – } 1.0$) từ các tín hiệu đo được của Dense Embedding:
    - `retrieval_score`: điểm cosine similarity trung bình/top-k của các chunk nguồn truy xuất được.
    - `grounding_score`: điểm cosine similarity giữa từng phát biểu/câu trả lời đầu ra và các chunk nguồn.
  - Công thức tổng hợp lưu rõ các thành phần trong `confidence_breakdown` (JSONB).
- **3 ngưỡng phân loại (`confidence_level`):**
  - **Cao (`high`):** `confidence_score >= 0.75` (Badge xanh lá)
  - **Trung bình (`medium`):** `0.50 <= confidence_score < 0.75` (Badge vàng/cam)
  - **Thấp (`low`):** `confidence_score < 0.50` (Badge đỏ)
- **Lưu trữ:** Ghi `confidence_score`, `confidence_level`, `confidence_breakdown` vào `ai_usage_logs` (và cột tương ứng trên `chat_messages`, `practice_answer_results`).
- **Quy tắc cổng chặn riêng cho RAG Chat:**
  - `retrieval_score < 0.35`: **Từ chối trả lời bịa**, trả ngay thông báo tài liệu môn học không có thông tin liên quan (không gọi LLM sinh câu trả lời).
  - `0.35 <= retrieval_score <= 0.49`: Vẫn trả lời nhưng hiển thị **cảnh báo đỏ độ tin cậy thấp** kèm **trích dẫn đoạn gốc** để sinh viên tự đối chiếu.

---

### Nhóm C: Cá nhân hóa ôn tập, Export & Sinh bài tập không khóa cứng (YC 9–11)

#### YC 9 — Lịch sử học & Phương án ôn tập phần yếu
- **Nguồn dữ liệu thống kê:** Thu thập từ **tất cả** các lần làm bài: bài ôn tập chương thường xuyên, bài kiểm tra giữa kỳ, và bài thi cuối kỳ/tổng kết môn.
- **Mức chi tiết:** Tổng hợp theo từng **Chương (`chapter_id`)**, **mục kiến thức**, và **CLO (`clo_id`)**.
- **Trọng số thời gian:** Áp dụng trọng số cao hơn cho **các lần làm gần nhất** và **bài thi cuối kỳ mới nhất** (exponential decay / recency weight).
- **Quy tắc gắn & gỡ nhãn Phần/Chương yếu:**
  - **Gắn nhãn Yếu (`is_weak = true`):** Khi điểm trung bình có trọng số **`< 60%`** **VÀ** đã làm tối thiểu **`3–5` câu** (cấu hình `WEAKNESS_MIN_QUESTIONS=3` hoặc `5`) để tránh nhiễu mẫu nhỏ.
  - **Gỡ nhãn Yếu (`is_weak = false`):** Chỉ gỡ khi sinh viên làm bài ôn tập lại và đạt **`>= 75%`** ở chương/CLO đó.
- **Đề xuất Phương án ôn tập hợp lý (ngay sau khi nộp bài có phần yếu):**
  1. Xếp hạng các chương/CLO yếu theo mức độ ưu tiên (điểm thấp nhất + trọng số CLO cao nhất).
  2. Dẫn link trực tiếp về đúng **bản tóm tắt chương / mục CLO đang hổng**.
  3. Đề xuất tạo bộ đề luyện bù theo tỷ lệ **70% phần yếu + 30% củng cố**, độ khó nâng dần từ Cơ bản → Vận dụng.
  4. Tự động đẩy các chặng ôn bù lên **đầu Study Plan**.

#### YC 10 — Xuất bài ôn tập (Export PDF & DOCX)
- **Phạm vi:** Chỉ xây dựng **Export** (không làm Import).
- **Định dạng hỗ trợ:** **PDF** và **DOCX**, đảm bảo hiển thị đầy đủ **font tiếng Việt** (nhúng font Unicode như Noto Sans / DejaVu Sans), **công thức toán học**, và **bảng biểu**.
- **2 chế độ xuất (`mode`):**
  1. `questions_only`: Chỉ đề bài (dùng để in tự làm).
  2. `with_answers`: Đề bài kèm đáp án chuẩn, lời giải thích chi tiết và nhãn `[CLOx]`.
- **Đối tượng áp dụng:**
  - Bài ôn tập theo chương (`GET /api/v1/question-banks/{bank_id}/export?format=pdf|docx&mode=...`).
  - Bộ đề cá nhân hóa chương yếu.
  - Bài thi thử giữa kỳ / cuối kỳ.
  - Bản xem lại bài đã làm (`GET /api/v1/practice/attempts/{attempt_id}/export?format=pdf|docx` — xuất kèm bài làm của sinh viên, điểm từng câu và nhận xét chấm bài).

#### YC 11 — Sinh bài tập không khóa cứng & Lọc trùng bằng Dense Embedding
- **Giữ nguyên:** Tham số chọn `chapter_ids` và `difficulty` (`easy` / `medium` / `hard`) đã có trong `question_banks.py`.
- **Bỏ khóa cứng:** Loại bỏ hoàn toàn cơ chế khóa cứng số lần tạo hoặc giới hạn tổng số câu theo chương áp dụng cho **tất cả các dạng bài tập**. Người dùng muốn tạo bao nhiêu lần thì hệ thống sinh bấy nhiêu.
- **Trần an toàn mỗi lượt gọi:** Giới hạn số câu tối đa trên mỗi 1 request sinh đề để khớp với Token Budget (YC 3).
- **Lọc trùng câu hỏi bằng Dense Embedding:**
  - Trước khi lưu câu hỏi mới, tính vector embedding cho nội dung câu hỏi mới và so sánh Cosine Similarity với toàn bộ câu hỏi đã tồn tại trong cùng `course_id` / `chapter_id`.
  - Loại bỏ hoặc yêu cầu sinh thay thế các câu vượt ngưỡng trùng lặp (vd `similarity >= 0.88`), giúp đa dạng hóa cách hỏi và bao quát dần toàn bộ kiến thức trong chương.

---

### Nhóm D: Kiến trúc Failover 3 tầng & Kết nối Local Ollama (YC 12–13)

#### YC 12 & 13 — AI Gateway 3 tầng & Local Ollama
- **Chuỗi Failover 3 tầng thống nhất (`app/providers/`):**
  ```text
  Tầng 1: Cloud Provider 1 (Primary)
      │ (Lỗi mạng / Timeout / HTTP 429, 5xx)
      ▼
  Tầng 2: Cloud Provider 2 (Secondary)
      │ (Cả 2 Cloud lỗi HOẶC chạm trần Token Budget YC 3)
      ▼
  Tầng 3: Local Ollama (OLLAMA_BASE_URL, OLLAMA_MODEL)
      │ (Ollama tắt / timeout / quá tải)
      ▼
  Tầng 4: Graceful Degradation (Tuyệt đối không HTTP 500)
  ```
- **Circuit Breaker & Timeout:**
  - **Circuit Breaker:** Nếu 1 provider gặp **3 lỗi liên tiếp**, chuyển trạng thái `OPEN` (tạm ngắt) trong **3 phút** (180s), sau đó chuyển `HALF-OPEN` thăm dò 1 request trước khi khôi phục.
  - **Timeout riêng:** Cloud Provider **15–20 giây**; Local Ollama **60–90 giây**.
- **Cấu hình & Chống quá tải Local Ollama:**
  - Biến môi trường: `OLLAMA_BASE_URL` (vd `http://host.docker.internal:11434` hoặc `http://ollama:11434`), `OLLAMA_MODEL` (mặc định `qwen2.5:3b` cho máy CPU demo; dễ đổi sang `qwen2.5:7b` khi có GPU), `OLLAMA_MAX_CONCURRENCY=2`.
  - Giới hạn **1–2 request chạy song song** bằng asyncio Semaphore / Celery queue riêng.
  - Tự động **rút gọn prompt** (giảm context & bỏ hướng dẫn thừa) khi định tuyến sang Ollama để giữ tốc độ phản hồi chấp nhận được.
- **Telemetry:** Ghi nhận `provider_used` (`deepseek` | `gemini` | `ollama` | `degraded`) và `fallback_reason` (`none` | `cloud_outage` | `budget_exceeded`) vào `ai_usage_logs`.
- **Tầng 4 — Graceful Degradation (tuyệt đối không trả HTTP 500):**
  - **RAG Chat:** Trả trực tiếp các đoạn trích tài liệu gốc từ Vector DB kèm thông báo hệ thống AI đang tạm gián đoạn.
  - **Chấm bài:** Vẫn chấm tức thì Trắc nghiệm và Câu ngắn (Tầng 1–2); riêng Câu tự luận (và câu ngắn cần Tầng 3) gắn trạng thái **`pending_regrade` ("Chờ chấm lại")** để chạy lại sau.
  - **Tóm tắt / Sinh đề:** Trả thông báo thân thiện kèm nút **Thử lại** hoặc giữ job trong hàng đợi Celery để retry tự động.

---

## 3. Ràng buộc Luồng Giao diện (UI/UX) Tạo bài tập & Bài tổng kết môn

### 3.1. Quy tắc Đúng 2 Điểm vào (Entry Points) Tạo bài tập
Trên toàn bộ ứng dụng Frontend, **chỉ được phép tạo mới bài tập tại đúng 2 vị trí**:

| Vị trí | Quy tắc hiển thị & Hành vi |
| :--- | :--- |
| **1. Trang Tóm tắt chương** | Đặt nút **Tạo bài tập** ngay cạnh nút **Tóm tắt**. Nút này **chỉ hiển thị khi chương đã tóm tắt xong** (`status = completed`); ẩn hoàn toàn khi chưa tóm tắt hoặc đang chạy xử lý nền. |
| **2. Dropdown Công cụ AI → Mục Luyện tập** | Trung tâm tạo bài tập cho mọi chế độ: theo chương, giữa kỳ, cuối kỳ/tổng kết môn, hoặc ôn phần yếu. |

### 3.2. Các màn hình bị cấm đặt nút tạo bài tập trực tiếp
- **Trang Môn học (`CourseDetail`):** **Ẩn/xóa toàn bộ nút tạo mới bài tập** tại các tab/mục *Bài tập chương*, *Bài tập giữa kỳ*, *Bài tập cuối kỳ*. Người dùng chỉ xem danh sách và bấm làm bài; nếu danh sách trống thì hiển thị **Empty State kèm link điều hướng** sang 1 trong 2 điểm vào trên.
- **Đồng bộ tự động:** Mọi bài tập tạo từ 2 điểm vào tự động xuất hiện đúng mục tương ứng trong Trang Môn học.
- **Nút gợi ý ôn phần yếu (YC 9):** Tại màn hình *Kết quả*, *Lịch sử* và *Study Plan*, bấm nút ôn phần yếu sẽ **điều hướng sang `Công cụ AI → Luyện tập`** (với danh sách chương yếu và tỷ lệ 70/30 được điền sẵn), không sinh bài trực tiếp tại chỗ.

### 3.3. Luồng Thông báo tạo Bài tập tổng kết môn (Cuối kỳ)
- **Điều kiện kích hoạt:** Ngay khi chương cuối cùng của môn học hoàn tất tóm tắt (`completed_chapters == total_chapters > 0`) và môn học chưa từng hiển thị gợi ý này (`final_exam_prompted_at IS NULL`).
- **Hiển thị:** Hiện **1 lần duy nhất** (Modal hoặc Banner nổi bật) gợi ý tạo **Bài tập tổng kết môn** với 2 nút:
  - **Tạo ngay:** Đánh dấu đã hiển thị, điều hướng sang **`Công cụ AI → Luyện tập`** ở chế độ **Cuối kỳ / Tổng kết môn** (tự chọn sẵn toàn bộ chương, ưu tiên chương/CLO yếu theo lịch sử nếu có). Nguồn sinh đề **tái sử dụng các bản tóm tắt chương sẵn có** (kể cả bản sửa tay) để tiết kiệm token.
  - **Để sau:** Đóng thông báo và ghi nhận `final_exam_prompted_at` để không làm phiền lại.

---

## 4. Thay đổi Database Schema & Biến môi trường

### 4.1. Biến môi trường mới (cập nhật `.env.example`)
```env
# Dense Embedding (YC 6, 7)
EMBEDDING_PROVIDER=local_dense
EMBEDDING_MODEL=intfloat/multilingual-e5-small
EMBEDDING_DIMENSION=384
HYBRID_BM25_ENABLED=true

# Batch Processing & Upload Limits (YC 2)
MAX_DOCUMENT_SIZE_MB=50
MAX_DOCUMENT_PAGES=500
MAX_SCAN_OCR_PAGES=30

# Token Budget (YC 3)
DAILY_USER_TOKEN_BUDGET=100000
MAX_INPUT_TOKENS_SUMMARY=6000
MAX_INPUT_TOKENS_QUESTION_GEN=4000
MAX_INPUT_TOKENS_GRADING=3000
MAX_INPUT_TOKENS_CHAT=4000

# Confidence & Semantic Grading Thresholds (YC 6, 7, 8 — No Hardcoding)
CONFIDENCE_HIGH_THRESHOLD=0.75
CONFIDENCE_MEDIUM_THRESHOLD=0.50
RAG_CHAT_ABSTAIN_THRESHOLD=0.35
GRADING_SEMANTIC_HIGH_THRESHOLD=0.82
GRADING_SEMANTIC_LOW_THRESHOLD=0.45

# Weakness & Deduplication Thresholds (YC 9, 11)
WEAKNESS_SCORE_THRESHOLD=0.60
WEAKNESS_RECOVERY_THRESHOLD=0.75
WEAKNESS_MIN_QUESTIONS=3
QUESTION_DEDUP_SIMILARITY_THRESHOLD=0.88

# Local Ollama & Circuit Breaker (YC 12, 13)
OLLAMA_ENABLED=true
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT_SECONDS=75
OLLAMA_MAX_CONCURRENCY=2
CLOUD_LLM_TIMEOUT_SECONDS=20
CIRCUIT_BREAKER_FAILURE_THRESHOLD=3
CIRCUIT_BREAKER_RECOVERY_SECONDS=180
```

### 4.2. Tóm tắt thay đổi bảng PostgreSQL (Alembic Migrations)
1. **`summaries`, `course_summaries`, `course_chapters`:** Thêm `is_edited` (bool, default `false`), `clo_ids` (JSONB), `summary_scope_mode` (varchar).
2. **`courses`:** Thêm `final_exam_prompted_at` (timestamptz, nullable).
3. **Bảng mới `course_clos` & `chapter_clo_mappings`:** Lưu CLO cấp môn và liên kết N-N xuống từng chương.
4. **Bảng mới `batch_job_checkpoints`:** Lưu checkpoint từng lô (`job_id`, `batch_index`, `total_batches`, `status`, `partial_result`, `error_message`).
5. **`document_chunks` & `questions`:** Cập nhật cột `embedding` sang `vector(N)` theo `EMBEDDING_DIMENSION`; thêm `clo_ids` (JSONB), `accepted_synonyms` (JSONB), `question_embedding` (`vector(N)`) vào `questions`.
6. **`ai_usage_logs`:** Thêm `estimated_cost` (numeric), `confidence_score` (float), `confidence_level` (varchar), `confidence_breakdown` (JSONB), `provider_used` (varchar), `fallback_reason` (varchar).
7. **`chat_messages` & `practice_answer_results`:** Thêm `confidence_score`, `confidence_level`, `confidence_breakdown`; mở rộng trạng thái chấm `pending_regrade`.
8. **Bảng mới `user_weakness_profiles`:** Lưu thống kê điểm có trọng số theo `(user_id, course_id, chapter_id, clo_id)`, `questions_answered`, `is_weak`, `updated_at`.

---

## 5. Lộ trình Triển khai Đề xuất (5 Phases)

1. **Phase 1 — Hạ tầng lõi (YC 3, 6, 7, 12, 13) *(Làm cuốn chiếu — phải verify đạt 100% mới sang Phase 2)*:**
   - Triển khai `DenseEmbeddingAdapter` mặc định `intfloat/multilingual-e5-small` (384 chiều, tự động gắn prefix `"query: "` / `"passage: "`), cấu hình toàn bộ ngưỡng trong `settings`, kèm file test hiệu chỉnh 10 cặp câu tiếng Việt (đồng nghĩa, phủ định, khác nghĩa).
   - Viết Alembic migration đổi `vector(768)` → `vector(384)` theo đúng thứ tự: Drop index → `ALTER COLUMN ... USING NULL` → Recreate index → script/Celery task re-embed dữ liệu cũ + kiểm tra `model_dim == DB_VECTOR_DIM` lúc startup.
   - Nâng cấp AI Gateway 3 tầng (`Cloud 1 → Cloud 2 → Local Ollama → Graceful Degradation`), cấu hình `OLLAMA_BASE_URL` linh hoạt (hỗ trợ `host.docker.internal:11434` hoặc service `ollama` có mount volume trong Docker Compose), kèm Semaphore giới hạn 1–2 concurrent requests, Circuit Breaker (3 lỗi / 3 phút), Token Counter & Budget 2 cấp + Cost Dashboard API.
   - **Cổng nghiệm thu Phase 1:** Chạy pass toàn bộ test verify (migration upgrade/downgrade, embedding + 10 cặp câu tiếng Việt, failover 3 tầng, circuit breaker, token budget) trước khi chuyển sang Phase 2.
2. **Phase 2 — Tóm tắt, Batch Processing & CLO (YC 1, 2, 4, 5):**
   - Xây dựng CLO CRUD + Syllabus extraction + mapping xuống chương.
   - Bỏ tóm tắt toàn tài liệu, triển khai 3 chế độ tóm tắt, Map-Reduce Celery với checkpoint + Polling, Post-processing và API `PATCH` chỉnh sửa trực tiếp.
3. **Phase 3 — Chấm điểm 3 tầng & Confidence Logging (YC 6, 7, 8):**
   - Thay `grounding_checker.py` sang Dense Embedding; áp dụng gate `< 0.35` và cảnh báo `0.35–0.49` cho RAG Chat.
   - Nâng cấp `grading_service.py` theo pipeline 3 tầng (`synonyms → cosine → LLM rubric`) và lưu `confidence_*` toàn hệ thống.
4. **Phase 4 — Cá nhân hóa, Sinh đề không khóa cứng & Export (YC 9, 10, 11):**
   - Xây dựng `WeaknessService` (tính điểm trọng số `< 60%`, gỡ `>= 75%`, phương án ôn 70/30, đồng bộ Study Plan).
   - Bỏ khóa cứng sinh bài tập + lọc trùng bằng Dense Embedding.
   - Xây dựng dịch vụ Export **PDF & DOCX** (đủ tiếng Việt, công thức, bảng, 2 chế độ + bản xem lại bài đã làm).
5. **Phase 5 — Frontend UI/UX & Kiểm thử tích hợp (Phần 5):**
   - Cắt giảm về đúng **2 điểm vào tạo bài tập**, dọn nút tạo ở Trang Môn học, thêm Inline Editor, badge `[CLOx]`, badge Confidence, bảng chi phí Token, và Modal gợi ý Bài tập tổng kết môn.

---

## 6. Tiêu chí Nghiệm thu & Chiến lược Kiểm thử
- **Backend Verification:** `pytest -v`, `ruff check .`, `mypy .`, `alembic upgrade head` và `alembic downgrade -1` (mọi external call Cloud LLM, Ollama, MinIO đều phải được mock trong unit/integration tests).
- **Frontend Verification:** `npm run lint`, `npm run test:unit -- --run`, `npm run build`.
- **Các nhóm Test Case bắt buộc:**
  1. Sửa inline tóm tắt → sinh đề / tổng hợp cụm chương đọc đúng nội dung đã sửa tay; bấm tóm tắt lại hiện cảnh báo ghi đè.
  2. Tài liệu lớn chạy Map-Reduce bị gián đoạn ở lô $k$ → retry tiếp tục từ lô $k$ nhờ checkpoint.
  3. Vượt Token Budget hoặc cả 2 Cloud Provider lỗi 3 lần → Circuit Breaker mở, tự chuyển Ollama và log đúng `fallback_reason`; khi Ollama tắt → trả Graceful Degradation (HTTP 200/202, không 500).
  4. Câu hỏi ngắn dùng từ đồng nghĩa (Tầng 1 & Tầng 2) chấm đúng mà không gọi LLM; câu có từ phủ định ở vùng lưng chừng đẩy sang Tầng 3 LLM chấm chính xác.
  5. RAG Chat khi `retrieval_score < 0.35` từ chối bịa; `0.35–0.49` trả kèm cảnh báo đỏ + trích dẫn.
  6. Sinh viên làm sai `< 60%` ($\ge 3$ câu) → gắn nhãn yếu + gợi ý ôn 70/30; làm lại đạt `>= 75%` → tự động gỡ nhãn yếu.
  7. Sinh đề liên tiếp nhiều lần trên cùng chương không bị khóa cứng và không sinh câu hỏi trùng lặp (`similarity >= 0.88`).
  8. Export PDF & DOCX hiển thị chuẩn tiếng Việt, đủ 2 chế độ và bản xem lại bài đã làm.
  9. UI chỉ có đúng 2 điểm vào tạo bài tập; Modal tạo Bài tập tổng kết môn chỉ hiện 1 lần khi `completed_chapters == total_chapters > 0`.
