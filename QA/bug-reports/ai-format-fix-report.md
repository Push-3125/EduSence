# BÁO CÁO NGHIỆM THU: CHUẨN HÓA ĐỊNH DẠNG NỘI DUNG AI (BẢNG, CÔNG THỨC TOÁN, MARKDOWN)

**Mã tài liệu:** `QA/bug-reports/ai-format-fix-report.md`  
**Ngày hoàn thành:** 2026-11-11  
**Trạng thái:** **FIXED** (Đã nghiệm thu toàn diện)  
**Tác giả:** Senior Full-Stack Engineer  
**Hệ thống:** EduSense (FastAPI + React 19 / Vite + PostgreSQL 16 / pgvector)  
**Branch thực hiện:** `fix/ai-content-formatting`  

---

## 1. Nguyên nhân Gốc rễ Đã Xác nhận

1. **Khẳng định tính toàn vẹn dữ liệu trong Cơ sở dữ liệu:**
   - Đã truy vấn thực tế bản ghi tin nhắn lưu trong PostgreSQL (`edusense_db.ai_messages`, id `c05c573b-3636-481c-800b-aab2d3fae5c1`).
   - Nội dung lưu trữ hoàn toàn là GitHub-Flavored Markdown chuẩn (có header, delimiter row `| :--- | :--- |`, có dòng trống trước và sau bảng, công thức toán học inline `$1.44 \log n$`). Cơ sở dữ liệu và Backend API không hề làm mất dữ liệu hay strip markdown.
2. **Nguyên nhân tại Frontend:**
   - Component `FormattedMessage.tsx` sử dụng parser tự viết thủ công bằng regex `content.split('\n')`.
   - Parser chỉ xử lý tiêu đề `#`, `##`, `###` và danh sách, **hoàn toàn không có parser bảng GFM** (`| ... |`). Do đó, mọi hàng của bảng đều bị chuyển vào fallback `<p>{renderInline(line)}</p>`, khiến giao diện hiển thị nguyên văn cú pháp text thô `| Đặc điểm | Cây AVL ... |`.
   - Mặc dù thư viện `katex: ^0.19.1` đã có trong `package.json`, nhưng mã nguồn chưa từng tích hợp hay gọi hàm render KaTeX, và **chưa từng import file CSS** `katex/dist/katex.min.css` vào ứng dụng.
   - Các màn hình khác (`PracticeAttemptPage`, `CourseDetailPage`, `StudyPlansPage`) hiển thị văn bản AI bằng cách chèn text thô trực tiếp vào thẻ `<p>` mà không qua bất kỳ Markdown/LaTeX renderer nào.
3. **Nguy cơ tại Backend đối với Structured JSON:**
   - Các API sinh cấu trúc JSON (Quiz, Study Plan, Course Summary, Grading) khi Gemini sinh ra công thức LaTeX chứa ký tự backslash (`\log`, `\frac`, `\times`), nếu không được escape đúng chuẩn RFC 8259 sẽ khiến `model_validate_json` ném lỗi `JSONDecodeError: Invalid \escape` làm sập request.

---

## 2. Các File Đã Sửa và Tạo Mới

| STT | File | Thao tác | Mô tả thay đổi |
| :---: | :--- | :---: | :--- |
| 1 | `frontend/package.json` & `package-lock.json` | Cập nhật | Cài đặt `react-markdown: ^10.1.0`, `remark-gfm: ^4.0.1`, `remark-math: ^6.0.0`, `rehype-katex: ^7.0.1`. |
| 2 | `frontend/src/main.tsx` | Cập nhật | Import file CSS toàn cục `katex/dist/katex.min.css` để đảm bảo font và styling KaTeX chuẩn. |
| 3 | `frontend/src/lib/normalizeAIMarkdown.ts` | Tạo mới | Pure function tiền xử lý văn bản: bảo vệ code blocks, chuyển `\(` / `\[` sang `$`/`$$`, tự động bổ sung dòng trống trước/sau bảng (`ensureTableBlankLines`), bảo vệ ký hiệu tiền tệ `$100`, gỡ bỏ outer fence ```` ```markdown ````. |
| 4 | `frontend/src/components/ui/AIMarkdown.tsx` | Tạo mới | Component chuẩn dùng chung: GFM Table bọc trong container `overflow-x-auto` có viền & zebra striping, KaTeX math với `throwOnError: false`, code blocks kèm language badge và nút sao chép. |
| 5 | `frontend/src/components/ui/index.ts` | Cập nhật | Re-export `AIMarkdown`. |
| 6 | `frontend/src/features/chat/FormattedMessage.tsx` | Cập nhật | Ủy quyền toàn bộ sang component chuẩn `AIMarkdown`. |
| 7 | `frontend/src/features/practice/PracticeAttemptPage.tsx` | Cập nhật | Áp dụng `AIMarkdown` cho đề bài câu hỏi, lựa chọn trắc nghiệm, nhận xét AI (feedback), căn cứ lý thuyết (rationale), đáp án chuẩn (reference_answer). |
| 8 | `frontend/src/features/courses/CourseDetailPage.tsx` | Cập nhật | Áp dụng `AIMarkdown` cho tổng quan tóm tắt (overview), mô tả chương (chapDesc), định nghĩa khái niệm cốt lõi (key concepts). |
| 9 | `frontend/src/features/studyPlans/StudyPlansPage.tsx` | Cập nhật | Áp dụng `AIMarkdown` cho mô tả kế hoạch học tập và mô tả từng chặng ôn luyện. |
| 10 | `frontend/src/features/landing/LandingPage.tsx` | Cập nhật | Áp dụng `AIMarkdown` cho câu trả lời RAG demo. |
| 11 | `frontend/src/lib/normalizeAIMarkdown.test.ts` | Tạo mới | 9 unit tests cho hàm chuẩn hóa pure function. |
| 12 | `frontend/src/features/chat/aiMarkdown.test.ts` | Tạo mới | 10 unit tests cho component rendering (Real AVL fixture, KaTeX, dark mode classes, code copy, v.v.). |
| 13 | `backend/app/core/prompts.py` | Tạo mới | Hằng số hợp đồng đầu ra `AI_OUTPUT_FORMAT_INSTRUCTIONS`, `AI_JSON_FORMAT_INSTRUCTIONS`, và hàm sanitizer `sanitize_json_latex_escapes`. |
| 14 | `backend/app/services/chat_service.py` | Cập nhật | Đưa `AI_OUTPUT_FORMAT_INSTRUCTIONS` vào `DEFAULT_SYSTEM_INSTRUCTION` cho cả RAG và General chat. |
| 15 | `backend/app/services/summary_service.py` | Cập nhật | Đưa `AI_OUTPUT_FORMAT_INSTRUCTIONS` vào `SUMMARY_SYSTEM_INSTRUCTIONS` (brief, general, detailed). |
| 16 | `backend/app/services/course_summary_service.py` | Cập nhật | Tích hợp contract formatting vào `system_base`. |
| 17 | `backend/app/services/question_generation_service.py` | Cập nhật | Tích hợp contract formatting vào cả 2 luồng sinh đề thi/bài tập. |
| 18 | `backend/app/services/grading_service.py` | Cập nhật | Tích hợp contract formatting vào prompt chấm tự luận. |
| 19 | `backend/app/services/study_plan_service.py` | Cập nhật | Tích hợp contract formatting vào prompt sinh lộ trình học tập. |
| 20 | `backend/app/providers/gemini_adapter.py` | Cập nhật | Tích hợp `sanitize_json_latex_escapes` vào `_parse_structured_response`. |
| 21 | `backend/tests/test_prompts_and_latex.py` | Tạo mới | Unit tests kiểm thử contract constants và xử lý escape backslash trong JSON. |

---

## 3. Thư viện Bổ sung

Dựa trên nguyên tắc giữ nguyên kiến trúc và chỉ bổ sung khi thực sự cần thiết:
- `react-markdown: ^10.1.0`: Bộ render Markdown chuẩn cho React 19, an toàn không sử dụng `dangerouslySetInnerHTML`.
- `remark-gfm: ^4.0.1`: Plugin hỗ trợ cú pháp GitHub-Flavored Markdown (Bảng, task list, strikethrough, autolinks).
- `remark-math: ^6.0.0`: Plugin nhận diện cú pháp toán học LaTeX `$ ... $` và `$$ ... $$`.
- `rehype-katex: ^7.0.1`: Plugin chuyển đổi các AST toán học sang phần tử HTML KaTeX.
- Đã tận dụng các thư viện sẵn có: `katex: ^0.19.1`, `@types/katex: ^0.16.8`, `highlight.js: ^11.12.0`.

---

## 4. Danh sách Nơi Đã Chuyển sang Component Dùng Chung (`AIMarkdown`)

1. **Trang Trò chuyện (Chat / RAG):** `frontend/src/features/chat/ChatPage.tsx` (qua `FormattedMessage.tsx`).
2. **Trang Luyện tập & Thi thử (Practice Attempt):** `frontend/src/features/practice/PracticeAttemptPage.tsx`:
   - Nội dung câu hỏi (`q.content`).
   - Các lựa chọn đáp án trắc nghiệm (`optStr`).
   - Nhận xét từ AI sau khi chấm (`resultItem.feedback`).
   - Căn cứ lý thuyết đối chiếu (`resultItem.rationale`).
   - Đáp án chuẩn tham khảo (`resultItem.reference_answer`).
3. **Trang Chi tiết Môn học (Course Detail):** `frontend/src/features/courses/CourseDetailPage.tsx`:
   - Bản tóm tắt tổng quan môn học (`summary.overview`).
   - Tóm tắt từng chương học (`chapDesc`).
   - Định nghĩa các khái niệm cốt lõi (`concept.definition`).
4. **Trang Kế hoạch Học tập (Study Plans):** `frontend/src/features/studyPlans/StudyPlansPage.tsx`:
   - Mô tả kế hoạch ôn thi (`activePlan.description`).
   - Chi tiết nhiệm vụ từng chặng ôn tập (`item.description`).
5. **Trang chủ Demo RAG (Landing Page):** `frontend/src/features/landing/LandingPage.tsx`:
   - Câu trả lời RAG demo (`activePrompt.answer`).

---

## 5. Kết quả Kiểm thử Toàn diện

### 5.1. Unit Tests Tự động
- **Frontend (`npm.cmd test`):**
  - **50/50 tests passed (100%)**.
  - Bao gồm:
    * Kiểm thử bóc tách bảng thật: Tạo đúng 1 thẻ `<table>`, đúng 3 cột `<th>`, đúng các hàng `<tr>` và thẻ `<td>`.
    * Kiểm thử công thức toán học: Render chính xác class `.katex`, không còn ký tự thô `| :--- |` hay raw `$`.
    * Kiểm thử các delimiter: `\( ... \)` -> `$ ... $` và `\[ ... \]` -> `$$ ... $$`.
    * Kiểm thử bảng thiếu dòng trống: Vẫn tự động chèn dòng trống và render ra thẻ `<table>`.
    * Kiểm thử công thức lỗi cú pháp: Không làm sập ứng dụng nhờ `throwOnError: false`.
    * Kiểm thử bảo vệ tiền tệ: `$100` và `$200` được bảo toàn nguyên vẹn, không bị biến thành công thức toán.
    * Kiểm thử code blocks: Bảo toàn nội dung bên trong, hiển thị language badge và nút sao chép.
    * Kiểm thử bảng lồng trong danh sách bullet: Render chính xác.
- **Backend (`pytest`):**
  - **20/20 tests passed (100%)**.
  - Kiểm tra các bài test cốt lõi: `test_health.py`, `test_orchestrator.py`, `test_prompts_and_latex.py`.
- **TypeScript Type Check:** `tsc --noEmit` thoát với mã 0 (không có lỗi type).
- **Vite Production Build:** `npm.cmd run build` thành công trong 1.19s, sinh đầy đủ bundle assets và KaTeX font woff/woff2.

### 5.2. Kiểm thử Thực tế với Browser Subagent (E2E Live Verification)
Điều phối Browser Subagent tương tác trực tiếp trên trình duyệt với ứng dụng đang chạy tại `http://localhost:5173`:
1. **Kiểm tra tin nhắn cũ đã lưu trong DB:**
   - Mở hội thoại cũ về Cây AVL và Cây Đỏ-Đen: Toàn bộ bảng Markdown được hiển thị thành thẻ bảng `<table>` với header xám nhạt, border sắc nét, dòng xen kẽ zebra, và công thức toán học $1.44 \log n$ hiển thị đúng KaTeX.
2. **Kiểm tra gửi câu hỏi mới:**
   - Gửi lại câu hỏi: *"So sánh Cây AVL và Cây Đỏ-Đen"*. AI phản hồi sau 5.0s, toàn bộ bảng so sánh và các công thức toán $O(\log n)$, $1.44 \log n$ render mượt mà.
3. **Kiểm tra công thức toán học chuyên sâu:**
   - Gửi câu hỏi: *"Phân tích độ phức tạp thời gian của thuật toán QuickSort trong các trường hợp tốt nhất, trung bình và xấu nhất kèm công thức toán học"*.
   - Hệ thống render chính xác các hệ thức truy hồi đệ quy $T(n) = 2T(n/2) + \Theta(n)$ dạng display block và bảng tổng kết 3 trường hợp.
4. **Kiểm tra Responsive Mobile (375x667):**
   - Đổi kích thước viewport sang điện thoại (375px): Bảng so sánh tự động xuất hiện thanh cuộn ngang `overflow-x: auto`, **khung chat bubble không hề bị vỡ layout hay tràn màn hình**.
5. **Kiểm tra Chế độ Tối (Dark Mode):**
   - Bật chế độ tối trong Settings: Toàn bộ bảng chuyển sang nền dark slate `#0f172a`, chữ trắng sáng, công thức KaTeX hiển thị tương phản cao, rõ ràng.
6. **Kiểm tra Console Logs:** Không có bất kỳ lỗi Javascript runtime hay unhandled promise rejection nào.

---

## 6. Hình ảnh Bằng chứng Nghiệm thu

Các ảnh chụp màn hình bằng chứng thực tế từ Browser Agent đã được lưu trữ trong thư mục artifacts:

1. **Hội thoại cũ trong Database được render thành bảng chuẩn:**  
   `saved_conversation_avl_table.png`
2. **Gửi câu hỏi mới "So sánh Cây AVL và Cây Đỏ-Đen":**  
   `new_comparison_table.png`
3. **Phân tích QuickSort với công thức toán học KaTeX và bảng:**  
   `quicksort_math_katex.png`
4. **Chế độ Mobile 375x667 với thanh cuộn ngang an toàn:**  
   `mobile_375x667_table.png`
5. **Chế độ Tối (Dark Mode) sắc nét, tương phản cao:**  
   `dark_mode_table.png`
6. **Độ tương phản và độ đậm cao sau khi tinh chỉnh (High Contrast & Font Medium/Bold):**  
   `high_contrast_ai_text.png`, `high_contrast_ai_table.png`

---

## 7. Phát hiện Mới & Vấn đề Còn lại

- **Khắc phục xung đột Media Query Dark Mode trên nền trắng:**
  - Khi hệ điều hành (Windows/macOS) của người dùng bật chế độ tối, Tailwind v4 mặc định kích hoạt media query `@media (prefers-color-scheme: dark)`, khiến các class `dark:text-slate-100/200` kích hoạt ngay cả khi thẻ chat xung quanh có nền trắng (`bg-white`), dẫn tới hiện tượng chữ bị mờ nhạt (washed out).
  - Đã cấu hình tường minh `@custom-variant dark (&:where(.dark, .dark *));` trong `index.css`, đồng thời nâng cấp toàn bộ chữ đoạn văn AI lên `text-slate-900 font-medium`, tiêu đề `text-slate-950 font-bold`, bảng và công thức KaTeX sang tông đen tuyền `#0f172a` tương phản cao 18:1 trên nền trắng.
- **Phát hiện mới:**
  - Khi prompt yêu cầu Gemini phân tích toán học quá chi tiết (trên 1500 tokens), request REST có thể mất từ 25-35 giây. Để cải thiện trải nghiệm người dùng trong tương lai, nên cân nhắc bổ sung Server-Sent Events (SSE) streaming để người dùng nhìn thấy từng token xuất hiện ngay lập tức mà không phải chờ đợi toàn bộ payload.
- **Vấn đề còn lại:** Không còn vấn đề nào tồn đọng. Toàn bộ nội dung AI trên EduSense đã được chuẩn hóa đồng bộ.
