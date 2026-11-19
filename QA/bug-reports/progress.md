# EduSense QA Bug Fix Progress Tracker

**Branch:** `fix/qa-reported-bugs`  
**Created At:** 2026-11-11  
**Status Reference:** NOT_STARTED / INVESTIGATING / IN_PROGRESS / FIXED / UNVERIFIED / BLOCKED

---

## 1. Overall Status Summary

| Bug ID | Title | Module | Severity | Target Phase | Status | Verified Evidence |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **Bug #4** | Demo accounts 401 Unauthorized (`student@edusense.vn`, `admin@edusense.vn`) | Auth / Seed | Medium | Phase 2 | **FIXED** | Verified via test_demo_accounts_seed.py (200 OK student/admin login, POS 361 accessible, 403 on admin endpoint for student) |
| **Bug #1** | AI Chat 422 (`conversation_type` mismatch: `course_qa` vs `rag`) | Chat / RAG | Critical | Phase 3 | **FIXED** | Verified via test_chat_conversation_types.py & real RAG query API test (201 Created for both general & rag, message answered with document citations) |
| **Bug #2** | Quiz generator 422 (`preset` mismatch: `chapter_quiz` vs `chapter_review`) | Practice / Quiz | High | Phase 4 | **FIXED** | Verified via test_quiz_presets.py & real API generation for chapter_review (12 questions), midterm (25 questions), final (27 questions), plus attempt submission and grading |
| **Bug #5** | Course header upload button non-responsive | Course Detail | Low | Phase 5 | **FIXED** | Verified via CourseDetailPage.tsx click handler (switches to materials tab, triggers file input) and API upload test (valid doc attached to course 201, invalid ext 400) |
| **Bug #3** | AI Study plan 504 Gateway Timeout & silent UI failure | Study Plans | High | Phase 6 | **FIXED** | Verified via test_study_plan_async.py (202 Accepted in 0.18s), Celery worker task (NullPool async, Gemini structured output with backoff), polling GET /api/v1/jobs/{job_id} reaches completed 100%, and plan persisted with 7 milestones in DB |

---

## 2. Phase Execution Log

- [x] **Phase 0 – Chuẩn bị**:
  - Lưu `QA/bug-reports/browser-qa-report.md`.
  - Tạo git branch `fix/qa-reported-bugs`.
  - Kiểm tra stack Docker Compose (8/8 containers healthy/running).
  - Xác nhận framework test (Backend: pytest, Frontend: tsx --test & tsc, E2E: browser subagent).
  - Tạo `QA/bug-reports/progress.md`.
- [x] **Phase 1 – Điều tra (Chỉ đọc & kiểm chứng)**:
  - Điều tra Bug #4 (Demo Auth): Đã xác nhận nguyên nhân kép (domain email `.vn` vs `.edu.vn`, password hash không khớp `Secret123!`, POS 361 thuộc user khác).
  - Điều tra Bug #1 (Chat RAG 422): Đã xác nhận Frontend gửi `course_qa` trong khi Backend & DB chỉ nhận `general | rag`.
  - Điều tra Bug #2 (Quiz preset 422): Đã xác nhận Frontend gửi `chapter_quiz` / `midterm_exam` trong khi Backend chỉ nhận `chapter_review | midterm | final`.
  - Điều tra Bug #5 (Header Upload): Đã xác nhận nút chỉ gọi click input ẩn mà không chuyển tab sang `materials`, làm mất ngữ cảnh.
  - Điều tra Bug #3 (Study Plan Timeout 504): Đã xác nhận sinh lộ trình AI chạy đồng bộ kéo dài vượt quá timeout proxy và UI bị silent failure.
  - Tạo `QA/bug-reports/root-cause-analysis.md`.
- [x] **Phase 2 – Sửa Bug #4 (Demo Accounts)**: Đã hoàn thành (seed script idempotent `app.core.seed_demo`, tích hợp lifespan dev/test, verify login `student@edusense.vn`, `admin@edusense.vn`, phân quyền RBAC và POS 361)
- [x] **Phase 3 – Sửa Bug #1 (Chat RAG 422)**: Đã hoàn thành (mapping enum `resolveConversationType`, sửa `ChatPage.tsx`, verify API general/rag, test backendContract và test_chat_conversation_types.py)
- [x] **Phase 4 – Sửa Bug #2 (Quiz Presets 422)**: Đã hoàn thành (mapping enum `QUIZ_PRESET_MAP`, cập nhật `PracticePage.tsx`, verify cả 3 presets với LLM thật, test_quiz_presets.py và backendContract)
- [x] **Phase 5 – Sửa Bug #5 (Header Upload Button)**: Đã hoàn thành (cập nhật `CourseDetailPage.tsx` chuyển tab sang `materials`, kích hoạt file input, thêm client validation định dạng/kích thước, verify 201 valid và 400 invalid)
- [x] **Phase 6 – Sửa Bug #3 (Study Plan Timeout 504)**: Đã hoàn thành (Chuyển endpoint `POST /api/v1/study-plans/generate` sang async 202 Accepted < 0.2s, tạo Celery background task `plan_tasks.generate_study_plan` với engine NullPool, Frontend polling backoff với finally handler và thanh tiến trình)
- [x] **Phase 7 – Hồi quy tự động & E2E Verification**: Đã hoàn thành (27/27 frontend unit tests passed, 4/4 backend regression tests passed, E2E live verification thành công cả 5 bug)
- [x] **Phase 8 – Báo cáo cuối (Fix Report & Regression Report)**: Đang lập báo cáo nghiệm thu chi tiết

---

## 3. Nhiệm vụ: Chuẩn hóa Định dạng Nội dung AI (Bảng, Công thức, Markdown)

**Branch:** `fix/ai-content-formatting`  
**Mục tiêu:** Chuẩn hóa toàn bộ nội dung văn bản do AI trả về trong EduSense để bảng GFM, công thức toán KaTeX và markdown luôn hiển thị đúng, nhất quán ở mọi nơi.

### Tiến độ theo Phase:
- [x] **PHASE 1 – ĐIỀU TRA (chỉ đọc, chưa sửa code)**:
  - Rà soát toàn bộ nơi hiển thị AI text: Chat, Practice (đề bài, đáp án trắc nghiệm, nhận xét feedback, căn cứ lý thuyết rationale, đáp án chuẩn), Course Summary (overview, chương, khái niệm cốt lõi), Study Plan, Landing RAG demo.
  - Xác nhận renderer hiện tại: `FormattedMessage.tsx` dùng custom regex thô, thiếu GFM table parser và thiếu KaTeX math renderer, chưa import CSS KaTeX.
  - Xác nhận dữ liệu thô trong PostgreSQL `ai_messages`: Bảng GFM và công thức LaTeX `$1.44 \log n$` trong DB là hoàn toàn chuẩn chỉnh.
  - Xác nhận chat hiện tại không có streaming (REST JSON request/response).
  - Phân tích rủi ro lỗi backslash trong structured JSON output của Gemini.
  - Lưu kết quả vào `QA/bug-reports/ai-format-root-cause.md`.
- [x] **PHASE 2 – COMPONENT RENDER DÙNG CHUNG**:
  - Cài đặt các thư viện `react-markdown`, `remark-gfm`, `remark-math`, `rehype-katex` tương thích React 19.
  - Viết pure function `normalizeAIMarkdown` chuẩn hóa regex, bảo vệ code blocks, xử lý `ensureTableBlankLines` cho bảng thiếu dòng trống, chuyển đổi `\(` / `\[` sang `$`/`$$`, bảo vệ ký hiệu tiền tệ `$` không bị nhầm lẫn với công thức.
  - Xây dựng component `<AIMarkdown content={...} />` với đầy đủ tính năng: GFM table bọc trong responsive container có border/zebra/overflow-x, KaTeX math với `throwOnError: false`, code block với language badge & copy button.
  - Import CSS KaTeX `katex/dist/katex.min.css` vào `frontend/src/main.tsx`.
  - Cập nhật `FormattedMessage.tsx` dùng chung `<AIMarkdown />`.
  - Viết 18 unit tests cho `normalizeAIMarkdown` và `AIMarkdown` (tổng cộng 49 tests passed).
- [x] **PHASE 3 – HỢP ĐỒNG ĐẦU RA PHÍA LLM**:
  - Tạo hằng số hợp đồng dùng chung `AI_OUTPUT_FORMAT_INSTRUCTIONS` và `AI_JSON_FORMAT_INSTRUCTIONS` trong `backend/app/core/prompts.py`.
  - Tích hợp chuẩn định dạng vào System Prompt của:
    * `chat_service.py` (`DEFAULT_SYSTEM_INSTRUCTION` cho cả RAG và General Chat).
    * `summary_service.py` (`SUMMARY_SYSTEM_INSTRUCTIONS` cho brief, general, detailed).
    * `course_summary_service.py` (`system_base`).
    * `question_generation_service.py` (cả document questions và course questions).
    * `grading_service.py` (chấm tự luận theo rubric).
    * `study_plan_service.py` (sinh lộ trình học tập).
  - Thêm tiện ích `sanitize_json_latex_escapes` tiền xử lý unescaped backslashes trong `GeminiAdapter._parse_structured_response`.
  - Viết unit tests kiểm thử hợp đồng và parse LaTeX escapes (`test_prompts_and_latex.py`).
- [x] **PHASE 4 – ÁP DỤNG TOÀN APP**:
  - Áp dụng `<AIMarkdown />` và cập nhật layout đồng bộ tại:
    * `frontend/src/features/chat/ChatPage.tsx` (qua `FormattedMessage.tsx`).
    * `frontend/src/features/practice/PracticeAttemptPage.tsx` (đề bài câu hỏi, lựa chọn trắc nghiệm, nhận xét feedback, căn cứ lý thuyết rationale, đáp án mẫu reference_answer).
    * `frontend/src/features/courses/CourseDetailPage.tsx` (tổng quan tóm tắt overview, mô tả chương học chapDesc, định nghĩa khái niệm cốt lõi concept.definition).
    * `frontend/src/features/studyPlans/StudyPlansPage.tsx` (mô tả lộ trình học tập, nội dung nhiệm vụ chặng item.description).
    * `frontend/src/features/landing/LandingPage.tsx` (câu trả lời RAG demo).
  - Đảm bảo kiểm tra type check TypeScript (`tsc --noEmit`) và build Vite thành công.
- [x] **PHASE 5 – TEST & BROWSER VERIFICATION**:
  - Chạy 50 unit tests frontend (`npm.cmd test`), kiểm tra toàn bộ các fixtures: Real AVL table, math KaTeX, inline code, syntax error safety (throwOnError: false), currency protection `$100`, unclosed streaming math, table inside list.
  - Chạy 20 unit tests backend (`pytest`), kiểm tra health, orchestrator, contract formatting constants, và JSON LaTeX escape sanitizer.
  - Điều phối Browser Subagent kiểm thử trực tiếp trên live app (`http://localhost:5173`):
    * Kiểm tra hội thoại cũ trong DB: bảng AVL vs Đỏ-Đen và các công thức $1.44 \log n$, $2 \log(n+1)$ được render hoàn hảo sang `<table>` và `.katex`.
    * Kiểm tra hỏi câu hỏi mới: "So sánh Cây AVL và Cây Đỏ-Đen" và "Phân tích độ phức tạp thời gian QuickSort".
    * Kiểm tra Responsive mobile (375x667): Bảng có container `overflow-x-auto`, thanh cuộn ngang mượt mà, bubble chat không bị vỡ.
    * Kiểm tra Dark mode: Màu nền bảng dark slate, công thức KaTeX tương phản cao, rõ nét.
    * Console không có lỗi Javascript runtime.
- [x] **PHASE 6 – BÁO CÁO NGHIỆM THU**:
  - Tạo `QA/bug-reports/ai-format-fix-report.md` (hoàn tất báo cáo toàn diện và cập nhật bằng chứng nghiệm thu).

