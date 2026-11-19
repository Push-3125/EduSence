# 05. AI/RAG Specification — EduSense

> **Đặc tả toàn diện Kiến trúc Trí tuệ Nhân tạo & Hệ thống Truy xuất Tăng cường (AI & RAG Architecture)**  
> *Chi tiết mô hình ngôn ngữ, quy trình bóc tách văn bản, nhúng vector, truy xuất ngữ nghĩa, kiểm chứng nguồn trích dẫn và sinh câu hỏi.*

---

## 1. Tổng quan Kiến trúc AI & Mô hình sử dụng

EduSense triển khai mô hình **Grounded RAG (Retrieval-Augmented Generation)** nhằm đảm bảo mọi phản hồi học thuật của AI đều được neo chặt vào tài liệu học tập thực tế của sinh viên, triệt tiêu hiện tượng ảo giác (hallucination).

```
┌────────────────────────────────────────────────────────────────────────┐
│                        AI / RAG PIPELINE OVERVIEW                      │
├───────────────────────┬───────────────────────┬────────────────────────┤
│ 1. INGESTION          │ 2. RETRIEVAL (Search) │ 3. GENERATION          │
│ File Upload (MinIO)   │ User Query            │ Context Assembly       │
│    │                  │    │                  │    │                   │
│ Text Extraction       │ Query Embedding (768) │ Google Gemini AI       │
│    │                  │    │                  │    │                   │
│ Chunking (800 chars)  │ Cosine Similarity     │ Grounding Checker      │
│    │                  │ (pgvector in Postgres)│    │                   │
│ Gemini Embedding      │    │                  │ Response + Citations   │
│ (768 dimensions)      │ Top 5 Relevant Chunks │ (KaTeX, Code, Chips)   │
└───────────────────────┴───────────────────────┴────────────────────────┘
```

### 1.1. Bảng cấu hình Mô hình AI (Configured Models)
- **Shared Adapter Pattern**: Toàn bộ hệ thống Backend chỉ gọi Google Gemini thông qua một module duy nhất (`app/providers/gemini_adapter.py` và `app/providers/embedding_adapter.py`). Routers và Celery tasks tuyệt đối không gọi trực tiếp Google GenAI SDK.
- **Mô hình Tạo văn bản (Generation Model)**: Google Gemini AI (được cấu hình qua biến môi trường `GEMINI_MODEL`, quản lý tập trung tại Backend).
- **Mô hình Nhúng Vector (Embedding Model)**: Google Gemini Embedding (được cấu hình qua biến `GEMINI_EMBEDDING_MODEL`), độ dài vector cố định: **768 chiều (dimensions)**.

---

## 2. Quy trình Bóc tách & Lập chỉ mục tài liệu (Ingestion & Indexing Pipeline)

```mermaid
flowchart LR
    A[File PDF / DOCX / TXT / Ảnh] --> B[Extraction Service]
    B --> C[Văn bản thô sạch]
    C --> D[Chunking Service: 800 ký tự / Overlap 100]
    D --> E[Danh sách các Chunks ngữ nghĩa]
    E --> F[Embedding Adapter: pgvector 768]
    F --> G[Vectors 768 chiều]
    G --> H[(PostgreSQL + pgvector: document_chunks)]
```

### 2.1. Bóc tách văn bản đa định dạng (Text Extraction)
- **Tệp PDF**: Sử dụng thư viện `pdfplumber` hoặc `pypdf`. Trích xuất theo từng trang, lưu giữ thông tin số trang (`page_number`).
- **Tệp Microsoft Word (`.docx`)**: Sử dụng thư viện `python-docx` để bóc tách theo từng đoạn văn (paragraphs) và bảng biểu.
- **Tệp Văn bản thuần (`.txt`)**: Đọc trực tiếp với bộ mã UTF-8.
- **Hình ảnh chụp tài liệu (`.png`, `.jpg`, `.jpeg`)**:
  - Mặc định: Trích xuất qua OCR cục bộ (Tesseract) nếu có.
  - Khi bật cờ cấu hình `ENABLE_GEMINI_OCR=true`: Gọi Gemini Vision để nhận diện chữ viết học thuật phức tạp hoặc ký hiệu toán học.

### 2.2. Chiến lược phân đoạn ngữ nghĩa (Chunking Strategy)
Để đảm bảo các đoạn trích không bị mất ngữ cảnh giữa các câu:
- **Kích thước đoạn (Chunk size)**: **800 ký tự**.
- **Độ gối đầu (Chunk overlap)**: **100 ký tự** (giữ lại ngữ cảnh câu trước đó).
- **Quy tắc phân tách**: Ưu tiên ngắt tại dấu chấm câu (`. `), dấu xuống dòng (`\n\n`) hoặc tiêu đề mục, tránh ngắt gãy đôi một từ vựng hoặc công thức.

### 2.3. Lập chỉ mục Vector với `pgvector`
- Mỗi chunk sau khi sinh vector 768 chiều sẽ được lưu vào bảng `document_chunks`:
  ```sql
  CREATE TABLE document_chunks (
      id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
      user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      course_id UUID REFERENCES courses(id) ON DELETE SET NULL,
      chunk_index INT NOT NULL,
      content TEXT NOT NULL,
      page_number INT,
      embedding vector(768),
      created_at TIMESTAMPTZ DEFAULT now()
  );
  ```
- **Chỉ mục tìm kiếm nhanh (HNSW Index)**:
  ```sql
  CREATE INDEX idx_document_chunks_embedding 
  ON document_chunks USING hnsw (embedding vector_cosine_ops);
  ```

---

## 3. Quy trình Truy xuất Ngữ nghĩa & Lựa chọn Ngữ cảnh (Retrieval & Context Selection)

Khi sinh viên đặt câu hỏi trong hội thoại (`/chat`):

### 3.1. Truy vấn Vector có phạm vi (Scoped Vector Search)
1. Câu hỏi của người dùng được đưa qua `EmbeddingAdapter` để sinh `query_vector` (768 chiều).
2. Thực thi câu lệnh tìm kiếm khoảng cách Cosine trong PostgreSQL:
   ```sql
   SELECT 
       id, 
       document_id, 
       page_number, 
       content,
       1 - (embedding <=> :query_vector) AS cosine_similarity
   FROM document_chunks
   WHERE user_id = :current_user_id
     AND (:scope_doc_id IS NULL OR document_id = :scope_doc_id)
     AND (:scope_course_id IS NULL OR course_id = :scope_course_id)
   ORDER BY embedding <=> :query_vector ASC
   LIMIT 5;
   ```
3. **Ngưỡng lọc tương đồng (Similarity Threshold)**:
   - Các đoạn trích có độ tương đồng Cosine $< 0.60$ sẽ bị loại bỏ để tránh nạp dữ liệu rác vào context.
   - Giữ lại tối đa **Top 5 chunks** có điểm số cao nhất.

### 3.2. Lắp ráp Ngữ cảnh (Context Assembly)
5 đoạn trích ngữ nghĩa được bọc vào khung ngữ cảnh rõ ràng trước khi gửi cho LLM:
```xml
<context>
  [Tài liệu: Giao_trinh_Co_so_du_lieu.pdf | Trang 35 | Đoạn 1]
  Khóa chính (Primary Key) là một trường hoặc tập hợp các trường dùng để định danh duy nhất cho mỗi bản ghi trong bảng...

  [Tài liệu: Giao_trinh_Co_so_du_lieu.pdf | Trang 38 | Đoạn 2]
  Khóa ngoại (Foreign Key) là một trường dùng để liên kết dữ liệu giữa hai bảng...
</context>
```

---

## 4. Đặc tả Trợ lý Gia sư AI & Kiểm chứng Nguồn (Chatbot & GroundingChecker)

### 4.1. System Persona & Nguyên tắc hướng dẫn (System Prompt)
```
Bạn là EduSense Academic Tutor — một gia sư đại học thông minh, tận tâm và chính xác.
Nhiệm vụ của bạn là giải thích cặn kẽ các khái niệm học thuật dựa trên tài liệu sinh viên đã tải lên.

NGUYÊN TẮC BẮT BUỘC:
1. Chỉ trả lời dựa trên thông tin có trong thẻ <context> được cung cấp. Nếu tài liệu không đề cập, hãy thông báo lịch sự rằng tài liệu hiện có chưa chứa nội dung này.
2. Trình bày bằng tiếng Việt rõ ràng, mạch lạc, có cấu trúc (gạch đầu dòng, bảng so sánh nếu cần).
3. Định dạng công thức toán học/khoa học bằng KaTeX: inline bằng $...$ và block bằng $$...$$.
4. Định dạng code bằng khối markdown ```<ngôn ngữ>.
5. Luôn ghi chú số trang và tên tài liệu tham chiếu khi đưa ra các định nghĩa hoặc công thức.
```

### 4.2. Bộ kiểm chứng độ chính xác (GroundingChecker)
Trước khi trả câu trả lời về cho Frontend:
- Backend chạy `GroundingChecker` để bóc tách các đoạn trích dẫn thực tế (`citations`).
- Cấu trúc dữ liệu `citations` trả về trong phản hồi API:
  ```json
  [
    {
      "id": "c7a8b9-...",
      "document_id": "4fa2c1-...",
      "document_title": "Giao_trinh_Co_so_du_lieu.pdf",
      "chunk_id": "89e1a-...",
      "page_number": 35,
      "excerpt": "Khóa chính (Primary Key) là một trường dùng để định danh duy nhất...",
      "relevance_score": 0.92
    }
  ]
  ```
- **Hành vi trên giao diện Frontend**:
  - Tin nhắn của AI hiển thị kèm các nút bấm nhỏ dạng chip (ví dụ: `📄 Giao_trinh_Co_so_du_lieu.pdf (Trang 35)`).
  - Khi sinh viên bấm vào chip, một Modal hoặc Tooltip bung ra hiển thị nguyên văn đoạn trích gốc để đối chiếu ngay lập tức.

---

## 5. Đặc tả Tóm tắt & Phân rã Chương mục (Summaries & Chapters Engine)

### 5.1. Tóm tắt tài liệu (`/summaries`)
- **Mục tiêu**: Bóc tách nội dung cô đọng từ một tài liệu cụ thể.
- **Cấu trúc JSON đầu ra yêu cầu từ Gemini**:
  ```json
  {
    "overview": "Đoạn văn ngắn gọn (3-5 câu) tóm lược mục tiêu và chủ đề cốt lõi của tài liệu.",
    "key_points": [
      "Ý chính quan trọng thứ nhất cần nắm vững",
      "Ý chính quan trọng thứ hai kèm ví dụ",
      "Ý chính quan trọng thứ ba"
    ],
    "glossary": [
      { "term": "ACID", "definition": "Bốn thuộc tính đảm bảo giao dịch cơ sở dữ liệu tin cậy (Atomicity, Consistency, Isolation, Durability)." },
      { "term": "Index", "definition": "Cấu trúc dữ liệu giúp tăng tốc độ truy vấn trên bảng." }
    ]
  }
  ```

### 5.2. Bóc tách Cấu trúc Chương mục Môn học (`/courses/{id}/summary`)
- **Mục tiêu**: Quét toàn bộ tài liệu trong một môn học để lập sơ đồ khung chương trình.
- **Cấu trúc JSON đầu ra**:
  ```json
  {
    "overview": "Môn học trang bị kiến thức nền tảng và nâng cao về...",
    "chapters": [
      {
        "chapter_index": 1,
        "title": "Tổng quan và Mô hình Quan hệ",
        "description": "Các khái niệm thực thể, quan hệ, khóa chính và ràng buộc toàn vẹn."
      },
      {
        "chapter_index": 2,
        "title": "Ngôn ngữ Truy vấn SQL",
        "description": "Truy vấn DDL, DML, phép kết nối JOIN và các hàm tổng hợp."
      }
    ]
  }
  ```

---

## 6. Đặc tả Sinh Đề thi & Bộ máy Chấm điểm AI (Assessment Engine)

### 6.1. Quy cách sinh câu hỏi trắc nghiệm & tự luận
- **Prompt Injection Guard**: Yêu cầu Gemini trả về cấu trúc **Pure JSON**, không bao bọc thêm bất kỳ lời dẫn nào ngoài markdown code block.
- **Định dạng câu hỏi Trắc nghiệm (Multiple Choice)**:
  - 4 phương án lựa chọn phân biệt rõ ràng: A, B, C, D.
  - Chỉ có duy nhất 1 đáp án đúng (`correct_answer`).
  - Đi kèm lời giải thích (`explanation`) chỉ rõ lý do tại sao đúng và tại sao các phương án khác sai.
- **Định dạng câu hỏi Tự luận (Subjective Essay)**:
  - Đề bài yêu cầu giải thích, so sánh hoặc áp dụng công thức.
  - Biểu điểm chấm (`rubric`) gồm 3 tiêu chí:
    1. Độ chính xác kiến thức (Knowledge Accuracy - 40%).
    2. Đầy đủ các luận điểm / bước giải (Completeness - 30%).
    3. Trình bày logic, rõ ràng (Structure & Clarity - 30%).

### 6.2. Bộ máy Chấm điểm Tự luận AI (Subjective Essay Grading Service)
Khi sinh viên nộp bài làm:
1. Backend gửi câu hỏi, câu trả lời của sinh viên và rubric chuẩn lên Gemini:
   ```
   [Đề bài]: Nêu sự khác biệt giữa Clustered Index và Non-Clustered Index.
   [Câu trả lời của sinh viên]: Clustered index sắp xếp dữ liệu vật lý trên đĩa còn non-clustered thì tạo bảng phụ lưu con trỏ.
   [Rubric]: Đủ định nghĩa (4đ), Phân tích tốc độ đọc/ghi (3đ), Số lượng tối đa trên 1 bảng (3đ).
   ```
2. **Gemini đánh giá ngữ nghĩa và trả về JSON**:
   ```json
   {
     "score": 6.5,
     "max_score": 10.0,
     "strengths": "Nêu đúng bản chất lưu trữ vật lý của Clustered Index và cấu trúc con trỏ của Non-Clustered Index.",
     "weaknesses": "Chưa đề cập đến việc mỗi bảng chỉ có duy nhất 1 Clustered Index trong khi có thể có nhiều Non-Clustered Index, và chưa so sánh hiệu năng khi ghi dữ liệu (INSERT/UPDATE).",
     "improvement_suggestions": "Nên bổ sung thêm ví dụ thực tế và nêu rõ tác động đến tốc độ ghi khi có quá nhiều index."
   }
   ```
3. Frontend hiển thị khối nhận xét trực quan với màu sắc phản hồi (Xanh cho Strengths, Cam cho Weaknesses, Tím cho Improvement Suggestions).

---

## 7. Cơ chế Dự phòng & Khả năng chịu lỗi (Resiliency & Fallbacks)

1. **Xử lý sự cố Gemini Rate Limit (HTTP 429 Resource Exhausted)**:
   - Backend sử dụng thuật toán **Exponential Backoff with Jitter** (thử lại tối đa 3 lần với khoảng cách 1s, 2s, 4s).
   - Nếu cả 3 lần đều thất bại do cạn Quota API toàn hệ thống $\rightarrow$ Phản hồi HTTP `503 Service Unavailable` kèm thông báo thân thiện: *"Hệ thống AI đang tiếp nhận lưu lượng cao, vui lòng thử lại sau ít phút."*
2. **Xử lý ngắt kết nối mạng phía Client**:
   - Khi làm bài kiểm tra (`/practice/:id`), câu trả lời của sinh viên được tự động lưu tạm thời vào `localStorage` của trình duyệt.
   - Nếu sinh viên vô tình tải lại trang hoặc rớt mạng, giao diện tự động khôi phục toàn bộ câu trả lời chưa nộp.
