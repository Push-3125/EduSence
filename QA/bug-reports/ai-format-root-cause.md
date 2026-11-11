# Báo cáo Điều tra Nguyên nhân Gốc rễ: Định dạng Nội dung AI (Bảng, Công thức, Markdown)

**Mã tài liệu:** `QA/bug-reports/ai-format-root-cause.md`  
**Ngày thực hiện:** 2026-11-11  
**Tác giả:** Senior Full-Stack Engineer  
**Hệ thống:** EduSense (FastAPI + React 19 / Vite + PostgreSQL / pgvector)  
**Branch thực hiện:** `fix/ai-content-formatting`  

---

## 1. Tóm tắt Hiện trạng & Bối cảnh

Từ ảnh chụp màn hình thực tế trang `/chat` với câu hỏi *"Tóm tắt sự khác biệt giữa Cây AVL và Cây Đỏ-Đen trong giáo trình"*:
- Chữ in đậm (`**...**`) và inline code (`` `...` ``) hiển thị đúng định dạng.
- Toàn bộ bảng so sánh hiển thị dạng text thô với ký tự `| Đặc điểm | Cây AVL ... |` và `| :--- | :--- | :--- |`.
- Các công thức toán LaTeX hiển thị nguyên văn dạng text thô: `$1.44 \log n$`, `$2 \log(n+1)$`.

---

## 2. Kết quả Điều tra Chi tiết (Phase 1)

### 2.1. Liệt kê MỌI nơi hiển thị văn bản do AI sinh ra

Qua rà soát toàn bộ mã nguồn Frontend (`frontend/src/`):

| Vị trí / Màn hình | File mã nguồn | Thuộc tính / Dữ liệu AI hiển thị | Cách thức render hiện tại | Đánh giá hiện trạng |
| :--- | :--- | :--- | :--- | :--- |
| **Trang Trò chuyện (Chat)** | `frontend/src/features/chat/ChatPage.tsx` (dòng 533) | `m.content` (câu trả lời của AI Assistant) | Gọi component `<FormattedMessage content={m.content} isUser={false} />` | Bị lỗi bảng và công thức toán do parser tự chế thiếu tính năng |
| **Luyện tập - Câu hỏi** | `frontend/src/features/practice/PracticeAttemptPage.tsx` (dòng 386) | `q.content` (đề bài câu hỏi tự luận/trắc nghiệm) | `<p className="...">{q.content}</p>` | Text thuần; nếu câu hỏi chứa công thức toán hoặc bảng sẽ hiện thô |
| **Luyện tập - Đáp án trắc nghiệm** | `frontend/src/features/practice/PracticeAttemptPage.tsx` (dòng 409) | `optStr` (các lựa chọn đáp án A, B, C, D) | `{optStr}` bên trong thẻ `<button>` | Text thuần; không hỗ trợ LaTeX công thức toán |
| **Luyện tập - Nhận xét AI** | `frontend/src/features/practice/PracticeAttemptPage.tsx` (dòng 442) | `resultItem.feedback` (nhận xét từ AI sau chấm) | `<p className="leading-relaxed">{resultItem.feedback}</p>` | Text thuần |
| **Luyện tập - Căn cứ lý thuyết** | `frontend/src/features/practice/PracticeAttemptPage.tsx` (dòng 453) | `resultItem.rationale` (giải thích chi tiết của AI) | `<p className="leading-relaxed">{resultItem.rationale}</p>` | Text thuần |
| **Luyện tập - Đáp án chuẩn** | `frontend/src/features/practice/PracticeAttemptPage.tsx` (dòng 464) | `resultItem.reference_answer` (lời giải mẫu AI) | `<p className="leading-relaxed font-mono">{resultItem.reference_answer}</p>` | Text thuần với font monospace |
| **Tóm tắt môn học - Tổng quan** | `frontend/src/features/courses/CourseDetailPage.tsx` (dòng 564) | `summary.overview` (AI Course Summary) | `<p className="...">{summary.overview}</p>` | Text thuần |
| **Tóm tắt môn học - Chương học** | `frontend/src/features/courses/CourseDetailPage.tsx` (dòng 593) | `chap.description` / `chap.summary` | `<p className="...">{chapDesc}</p>` | Text thuần |
| **Tóm tắt môn học - Khái niệm cốt lõi** | `frontend/src/features/courses/CourseDetailPage.tsx` (dòng 651) | `concept.definition` (định nghĩa key concept) | `<span className="...">{concept.definition}</span>` | Text thuần |
| **Kế hoạch học tập (Study Plan)** | `frontend/src/features/studyPlans/StudyPlansPage.tsx` (dòng 741, 860) | `activePlan.description`, `item.description` | `<p className="...">{item.description}</p>` | Text thuần |
| **Trang chủ Demo RAG** | `frontend/src/features/landing/LandingPage.tsx` (dòng 829) | `activePrompt.answer` (câu trả lời RAG demo) | `<p className="...">{activePrompt.answer}</p>` | Text thuần |

### 2.2. Xác định Renderer hiện tại & Danh sách Plugin

1. **Thực trạng renderer hiện có:**
   - Chỉ duy nhất `frontend/src/features/chat/FormattedMessage.tsx` được sử dụng để định dạng văn bản cho Chat.
   - Đọc trực tiếp mã nguồn `FormattedMessage.tsx`:
     ```typescript
     export const FormattedMessage: React.FC<FormattedMessageProps> = ({ content, isUser = false }) => {
       const renderInline = (text: string) => {
         const parts = text.split(/(\*\*[\s\S]*?\*\*|`[^`]+`|\*[^*]+?\*)/g);
         // Chỉ xử lý **bold**, `code`, *italic*
         ...
       }
       const lines = content.split('\n');
       // Chỉ duyệt dòng: line.startsWith('### '), line.startsWith('## '), line.startsWith('# '),
       // danh sách số, danh sách gạch đầu dòng.
       // Mọi dòng khác đều trả về: <p>{renderInline(line)}</p>
     }
     ```
   - **Phân tích:** Đây là một parser tự viết sơ khai bằng regex split dòng, **hoàn toàn không phải** một bộ parse Markdown tiêu chuẩn.
   - **Thiếu sót:**
     - Không có bộ dựng Markdown Table (GFM Table). Mọi dòng `| Đặc điểm | Cây AVL ... |` đều bị ép vào thẻ `<p>` thông thường.
     - Không có bộ dựng LaTeX / KaTeX (không bắt cú pháp `$ ... $` hay `$$ ... $$`).
     - Không có CSS của KaTeX được import trong toàn bộ ứng dụng (mặc dù thư viện `katex: ^0.19.1` đã có trong `package.json`).
     - Các màn hình khác ngoài Chat hoàn toàn tự render text thô vào thẻ `<p>`.

### 2.3. Dữ liệu thô trong Cơ sở Dữ liệu (`ai_messages`)

Truy vấn trực tiếp bản ghi tin nhắn từ PostgreSQL `edusense_db.ai_messages` (ID: `c05c573b-3636-481c-800b-aab2d3fae5c1`):
```markdown
### So sánh Cây AVL và Cây Đỏ-Đen

| Đặc điểm | Cây AVL (Adelson-Velsky and Landis) | Cây Đỏ-Đen (Red-Black Tree) |
| :--- | :--- | :--- |
| **Độ cân bằng** | Cân bằng rất nghiêm ngặt. Độ lệch chiều cao giữa 2 cây con tối đa là 1. | Cân bằng tương đối (lỏng lẻo hơn). Đường dẫn dài nhất không quá 2 lần đường dẫn ngắn nhất. |
| **Chiều cao** | Thấp hơn (xấp xỉ $1.44 \log n$). | Cao hơn (tối đa $2 \log(n+1)$). |
| **Tốc độ Tìm kiếm** | **Nhanh hơn** vì cây cực kỳ cân bằng và có chiều cao tối ưu. | Chậm hơn một chút so với AVL do chiều cao lớn hơn. |
| **Tốc độ Thêm/Xóa** | **Chậm hơn** do phải thực hiện nhiều phép xoay để duy trì sự cân bằng nghiêm ngặt. | **Nhanh hơn** do yêu cầu cân bằng ít khắt khe hơn, ít phải xoay cây hơn. |
| **Bộ nhớ lưu trữ** | Cần lưu trữ "Hệ số cân bằng" (Balance Factor) tại mỗi nút. | Chỉ cần 1 bit để lưu trữ màu sắc (Đỏ hoặc Đen) tại mỗi nút. |
| **Trường hợp sử dụng** | Phù hợp cho các ứng dụng có **nhiều thao tác tìm kiếm** và ít thay đổi dữ liệu. | Phù hợp cho các ứng dụng có **thao tác thêm/xóa thường xuyên** (như `std::map` trong C++ hoặc `TreeMap` trong Java). |
```

**Kết luận xác minh:**
- Bảng markdown được LLM xuất ra hoàn toàn chuẩn GFM: có header, có delimiter row `| :--- | :--- | :--- |`, có dòng trống phía trước (`\n\n`) và có dòng trống phía sau (`\n\n`).
- Cú pháp toán học là inline LaTeX `$1.44 \log n$` và `$2 \log(n+1)$`.
- Cơ sở dữ liệu và Backend API truyền nguyên văn Markdown thô (raw markdown), không bị filter hay biến đổi HTML.
- **Khẳng định nguyên nhân gốc rễ:** Lỗi 100% nằm ở việc Frontend chưa có bộ phân giải GFM Table và LaTeX renderer hoàn chỉnh, chứ không phải do dữ liệu bị cắt dòng hay hỏng trong DB.

### 2.4. Khảo sát Streaming trong Chat

- Kiểm tra `frontend/src/api/chat.ts` và `backend/app/api/v1/chat.py`:
  - Endpoint gửi tin nhắn: `POST /api/v1/chat/conversations/{conversation_id}/messages`.
  - Phản hồi dạng JSON đồng bộ đóng gói chuẩn `ChatResponseData`.
  - **Hiện tại KHÔNG dùng SSE (Server-Sent Events) hay WebSocket streaming.**
  - Tuy nhiên, component render dùng chung vẫn cần được thiết kế có memoization và bọc an toàn để sẵn sàng nếu sau này kích hoạt streaming (hoặc khi render nội dung lớn).

### 2.5. Khảo sát Output dạng JSON (Quiz, Study Plan, Grading)

- Các dịch vụ backend sinh JSON có cấu trúc (`agenerate_structured`):
  - `question_generation_service.py` -> `GeneratedQuestionSet`
  - `study_plan_service.py` -> `StudyPlanGenerationResult`
  - `course_summary_service.py` -> `GeneratedCourseSummary`
  - `grading_service.py` -> `AttemptGradingResult`
- **Nguy cơ lỗi Backslash trong chuỗi JSON:**
  - Theo chuẩn RFC 8259, ký tự backslash `\` trong chuỗi JSON phải được escape thành `\\`.
  - Ký tự escape hợp lệ trong JSON chỉ bao gồm: `\"`, `\\`, `\/`, `\b`, `\f`, `\n`, `\r`, `\t`, `\uXXXX`.
  - Nếu LLM sinh ra công thức LaTeX dạng unescaped backslash:
    * `\frac` -> `\f` bị hiểu là Form Feed (`0x0C`), làm chuỗi trở thành `\x0crac` và làm sai công thức KaTeX.
    * `\times` hoặc `\theta` -> `\t` bị hiểu là Tab (`0x09`), làm chuỗi trở thành `\times` biến thành `<TAB>imes`.
    * `\log`, `\sqrt`, `\alpha`, `\cdot`, `\le` -> Ký tự escape `\l`, `\s`, `\a`, `\c` là **bất hợp pháp (Invalid \escape)**, dẫn tới việc `model_validate_json` ném ngoại lệ `JSONDecodeError` và khiến request bị lỗi 500!
- **Giải pháp cần làm:**
  - Ở Backend (Phase 3): Thêm chỉ dẫn hệ thống (System Prompt Contract) yêu cầu LLM luôn escape dấu backslash trong JSON (`\\frac`, `\\log`, `\\times`), hoặc sử dụng chuẩn format nhất quán.
  - Tại `GeminiAdapter._parse_structured_response`: Bổ sung bước làm sạch tiền xử lý (pre-clean invalid backslashes trong chuỗi JSON) trước khi gọi `model_validate_json`.
  - Ở Frontend (Phase 2): Bộ tiền xử lý markdown của component dùng chung sẽ chuẩn hóa các ký hiệu toán học trước khi render.

---

## 3. Kiến trúc Kỹ thuật Giải pháp Đề xuất

1. **Bộ renderer Frontend (`AIMarkdown`):**
   - Nâng cấp `FormattedMessage.tsx` thành `<AIMarkdown content={...} isUser={...} className={...} />`.
   - Sử dụng kiến trúc plugin chuẩn an toàn:
     - Thư viện Markdown Renderer GFM + LaTeX hỗ trợ React 19.
     - Cấu hình KaTeX: `throwOnError: false` (nếu công thức lỗi cú pháp thì render an toàn nguyên văn có cảnh báo nhẹ, không làm crash ứng dụng).
     - Import file CSS `katex/dist/katex.min.css` vào `frontend/src/main.tsx` hoặc `index.css`.
     - Container bọc table: `overflow-x: auto`, border phân biệt, header rõ ràng, hỗ trợ responsive mobile 375px.
     - Hàm chuẩn hóa thuần `normalizeAIMarkdown(content: string): string` (viết unit test độc lập):
       * Chuyển `\( ... \)` -> `$ ... $` và `\[ ... \]` -> `$$ ... $$`.
       * Tự động thêm dòng trống trước và sau bảng markdown nếu thiếu.
       * Loại bỏ code fence ` ```markdown ` hoặc ` ```md ` bao quanh toàn bộ câu trả lời.
       * Chuẩn hóa xuống dòng `\r\n` -> `\n`.
       * Bảo vệ ký hiệu tiền tệ `$` không bị hiểu nhầm thành công thức toán học.
2. **Hợp đồng Đầu ra LLM (Backend System Prompt Contract):**
   - Tạo hằng số định dạng dùng chung `AI_OUTPUT_FORMAT_INSTRUCTIONS` trong `backend/app/core/prompts.py` (hoặc module tương ứng).
   - Tích hợp vào tất cả các service sinh nội dung: Chat, Summary, Course Summary, Question Generation, Grading, Study Plan.
3. **Phủ khắp toàn bộ Ứng dụng:**
   - Thay thế toàn bộ các điểm render văn bản AI đã liệt kê ở Bảng 2.1 bằng `<AIMarkdown />`.
