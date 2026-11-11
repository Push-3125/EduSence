# BÁO CÁO NGHIỆM THU SỬA LỖI QA & KIỂM THỬ HỒI QUY (EDUSENSE)

**Dự án:** EduSense — Nền tảng hỗ trợ tự học đại học ứng dụng AI  
**Chi nhánh thực hiện:** `fix/qa-reported-bugs`  
**Ngày báo cáo:** 11/11/2026  
**Vai trò:** Senior Full-Stack Debugging Engineer  
**Trạng thái tổng thể:** **5/5 BUGS FIXED & VERIFIED (100% HOÀN THÀNH)**

---

## I. TỔNG QUAN KẾT QUẢ SỬA LỖI

| Bug ID | Tên lỗi | Module | Mức độ | Trạng thái | Commit | Bằng chứng kiểm chứng |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **Bug #4** | Demo accounts 401 Unauthorized (`student@edusense.vn`, `admin@edusense.vn`) | Auth / Seed | Medium | **FIXED** | `d950934` | Login 200 OK, phân quyền RBAC đúng (admin truy cập quota, student nhận 403), khóa học POS 361 gắn đúng cho student |
| **Bug #1** | AI Chat 422 (`conversation_type: 'course_qa'` vs `^(general\|rag)$`) | Chat / RAG | Critical | **FIXED** | `b4a4d2b` | Tạo hội thoại 201 Created cho cả 2 loại, chat RAG truy xuất tài liệu `POS361_Bai gianG.pdf` và trả về trích dẫn tài liệu |
| **Bug #2** | Sinh đề thi 422 (`preset: 'chapter_quiz'` vs `chapter_review`) | Practice / Quiz | High | **FIXED** | `d0b79d9` | Sinh đề thành công với LLM thật cho cả 3 presets (`chapter_review`: 12 câu, `midterm`: 25 câu, `final`: 27 câu), làm bài và chấm điểm thành công |
| **Bug #5** | Nút "Tải tài liệu lên" ở Header khóa học không phản hồi | Course Detail | Low | **FIXED** | `cba222f` | Nút tự động chuyển tab sang `materials`, mở dialog upload file, bổ sung client validation định dạng và kích thước |
| **Bug #3** | Sinh lộ trình học 504 Gateway Timeout & UI kẹt loading | Study Plans | High | **FIXED** | `8343b86` | Chuyển endpoint sang bất đồng bộ (202 Accepted < 0.2s), xử lý ngầm qua Celery worker với NullPool, UI polling có thanh tiến trình và finally handler |

---

## II. CHI TIẾT ĐIỀU TRA, NGUYÊN NHÂN GỐC VÀ GIẢI PHÁP TỪNG BUG

### 1. Bug #4 – Demo Accounts Trả Về 401 Unauthorized
* **Hiện tượng ban đầu:** Đăng nhập `student@edusense.vn` hoặc `admin@edusense.vn` với mật khẩu `Secret123!` bị từ chối 401 Unauthorized.
* **Nguyên nhân gốc (RCA):**
  1. Script seed ban đầu tạo tài khoản mang đuôi domain `@edusense.edu.vn` thay vì `@edusense.vn`.
  2. Mật khẩu hash trong cơ sở dữ liệu không khớp với chuỗi plaintext `Secret123!` theo thuật toán Argon2id của dự án.
  3. Khóa học mẫu POS 361 (`68237b55-7d23-4df0-ad93-bcf5d5e9bf56`) thuộc quyền sở hữu của một tài khoản kiểm thử khác, dẫn đến vi phạm Tenant Isolation khi student mới đăng nhập.
* **Giải pháp đã thực hiện:**
  - Viết module seed độc lập `backend/app/core/seed_demo.py` có tính idempotent (chạy nhiều lần không trùng lặp, cập nhật đúng mật khẩu nếu tài khoản đã tồn tại).
  - Tích hợp hàm seed vào vòng đời khởi động của ứng dụng (`lifespan.py`), chỉ kích hoạt ở môi trường `development`, `dev`, `test`, `local`.
  - Cập nhật quyền sở hữu khóa học POS 361 và tài liệu môn học cho user `student@edusense.vn`.
* **Xác minh (Evidence):** Chạy `backend/tests/test_demo_accounts_seed.py` PASSED 100%. Xác nhận student đăng nhập thành công, thấy khóa học POS 361, và bị chặn 403 khi gọi endpoint admin.

---

### 2. Bug #1 – Tạo AI Chat Hội Thoại Bị 422 Unprocessable Entity
* **Hiện tượng ban đầu:** Bấm tạo hội thoại AI hoặc "Hỏi đáp AI môn này" trả về lỗi HTTP 422 Unprocessable Entity.
* **Nguyên nhân gốc (RCA):**
  - Frontend gửi payload `{ "conversation_type": "course_qa", "course_id": "..." }`.
  - Backend Pydantic schema `CreateConversationRequest` và PostgreSQL Check Constraint bảng `ai_conversations` định nghĩa nghiêm ngặt: `regex="^(general|rag)$"`. Giá trị `course_qa` không hợp lệ.
* **Giải pháp đã thực hiện:**
  - Định nghĩa kiểu dữ liệu và helper mapping tập trung `resolveConversationType(courseId)` tại `frontend/src/types/chat.ts`: nếu có `course_id` -> map thành `'rag'`; nếu chat tự do -> map thành `'general'`.
  - Loại bỏ hoàn toàn chuỗi hardcode `course_qa` trên toàn bộ Frontend (`ChatPage.tsx`, `handlers.ts`).
  - Giữ nguyên `course_id` và phạm vi tài liệu (document scope) khi chat RAG.
* **Xác minh (Evidence):**
  - Chạy `backend/tests/test_chat_conversation_types.py` PASSED 100%.
  - Chạy `frontend/src/features/backendContract.test.ts` PASSED 100%.
  - Gọi live API: Tạo hội thoại RAG thành công (201 Created), gửi câu hỏi về "Khái niệm tư tưởng Hồ Chí Minh", nhận câu trả lời có trích dẫn từ 208 vector chunks của tài liệu `POS361_Bai gianG.pdf`.

---

### 3. Bug #2 – Sinh Đề Thi Trắc Nghiệm AI Bị 422 Unprocessable Entity
* **Hiện tượng ban đầu:** Bấm sinh đề ôn tập trắc nghiệm nhanh trả về HTTP 422 Unprocessable Entity.
* **Nguyên nhân gốc (RCA):**
  - Frontend gửi preset: `chapter_quiz`, `midterm_exam`, `final_exam`.
  - Backend schema `GenerateQuestionsRequest` quy định: `regex="^(chapter_review|midterm|final)$"`.
* **Giải pháp đã thực hiện:**
  - Xây dựng mapper tập trung `QUIZ_PRESET_MAP` và helper `mapQuizPresetToBackend` trong `frontend/src/types/questionBanks.ts`.
  - Ánh xạ trước khi gửi payload:
    - `chapter_quiz` ➔ `chapter_review`
    - `midterm_exam` ➔ `midterm`
    - `final_exam` ➔ `final`
  - Nhãn hiển thị trên giao diện người dùng vẫn giữ nguyên tiếng Việt trực quan.
* **Xác minh (Evidence):**
  - Chạy `backend/tests/test_quiz_presets.py` PASSED 100%.
  - Sinh đề thực tế với Gemini cho cả 3 presets: `chapter_review` sinh 12 câu, `midterm` sinh 25 câu, `final` sinh 27 câu đều nhận 201 Created và lưu vào DB.
  - Kiểm thử nộp bài và chấm điểm (`POST /api/v1/practice/attempts/{attempt_id}/submit` trả về 200 OK).

---

### 4. Bug #5 – Nút "Tải Tài Liệu Lên" Ở Header Khóa Học Không Phản Hồi
* **Hiện tượng ban đầu:** Người dùng bấm nút "Tải tài liệu lên" ở header `CourseDetailPage.tsx` nhưng giao diện không phản hồi hoặc mất ngữ cảnh khi đang ở tab khác.
* **Nguyên nhân gốc (RCA):** Nút bấm gọi `fileInputRef.current?.click()` trực tiếp, nhưng component input ẩn nằm ở tab khác hoặc không chuyển tab sang `'materials'`, khiến người dùng không thấy phản hồi hay tiến trình tải file.
* **Giải pháp đã thực hiện:**
  - Nâng cấp handler: Tự động chuyển `activeTab` sang `'materials'` ngay lập tức, sau đó kích hoạt dialog chọn file của hệ điều hành.
  - Bổ sung client-side validation kiểm tra đuôi mở rộng (`.pdf`, `.docx`, `.txt`, ảnh) và dung lượng tối đa 20MB.
* **Xác minh (Evidence):** Kiểm thử click ở mọi tab đều chuyển sang tab tài liệu và kích hoạt upload; upload file hợp lệ trả về 201 Created kèm `course_id` chuẩn; upload file không hợp lệ trả về thông báo lỗi 400 Bad Request rõ ràng.

---

### 5. Bug #3 – Sinh Lộ Trình Học AI Bị 504 Gateway Timeout & Treo Loading
* **Hiện tượng ban đầu:** Bấm "Tạo lộ trình AI ngay", request chạy hơn 30s dẫn đến 504 Gateway Time-out trên reverse proxy; modal kẹt ở trạng thái loading và người dùng không thể đóng hay thử lại.
* **Nguyên nhân gốc (RCA):**
  1. Endpoint `POST /api/v1/study-plans/generate` chạy đồng bộ; quá trình tổng hợp lịch học + gọi LLM sinh lộ trình chi tiết bằng structured output schema lớn mất từ 30s - 60s, vượt quá proxy timeout 30s của Nginx.
  2. Frontend không có cơ chế polling nền, không bắt lỗi timeout và thiếu khối `finally`, dẫn đến state `isLoading` không bao giờ được giải phóng.
  3. Trong Celery worker, kết nối database `asyncpg` của SQLAlchemy bị lỗi `Event loop is closed / Future attached to a different loop` do tái sử dụng connection pool giữa các event loop khác nhau trong prefork processes.
* **Giải pháp đã thực hiện:**
  - **Kiến trúc Bất đồng bộ (Celery Background Task):**
    - Tạo Celery task `app.worker.tasks.plan_tasks.generate_study_plan` có decorator `@idempotent_task`.
    - Cấu hình engine riêng cho worker sử dụng `poolclass=NullPool`, triệt tiêu hoàn toàn hiện tượng cross-loop connection contamination trong Celery prefork.
    - Cập nhật endpoint `POST /api/v1/study-plans/generate`: Mặc định trả về ngay **HTTP 202 Accepted** kèm `job_id` trong < 0.2s (vẫn hỗ trợ `sync=true` qua Query parameter cho backward compatibility).
    - Cung cấp timeout 30s và cơ chế fallback tự động cho `GeminiAdapter`.
  - **Frontend Resilient Polling:**
    - Gửi request và nhận ngay `job_id` trong 0.2s.
    - Polling endpoint `GET /api/v1/jobs/{job_id}` mỗi 2s với thanh tiến trình trực quan (`generationProgress` %).
    - Sử dụng khối `finally` để luôn giải phóng trạng thái `isLoading`, bắt mọi lỗi mạng / timeout và hiện toast thông báo chi tiết, cho phép người dùng đóng modal hoặc thử lại bất cứ lúc nào.
* **Xác minh (Evidence):**
  - Chạy `backend/tests/test_study_plan_async.py` PASSED 100% (202 Accepted trong < 0.2s, xử lý polling và validation 422 cho ngày kết thúc < ngày bắt đầu).
  - Chạy script kiểm thử E2E live `backend/tests/verify_live_plan.py`: Nhận 202 trong 0.18s, polling trạng thái từ `running (25%)` sang `completed (100%)`, tạo thành công lộ trình với 7 chặng học tập được cá nhân hóa trong PostgreSQL.

---

## III. PHÁT HIỆN MỚI TRONG QUÁ TRÌNH DEBUGGING

Trong quá trình điều tra và kiểm thử, đã phát hiện và ghi nhận 4 vấn đề kỹ thuật sâu:
1. **Lỗi bóc tách tài liệu khi tải tệp tin không hợp lệ (`startxref not found`):**  
   Khi người dùng tải lên tài liệu PDF bị lỗi cấu trúc (ví dụ file rỗng hoặc tệp tin bị hỏng), worker pypdf ném ra lỗi `PdfReadError: startxref not found`. Hệ thống đã bắt đúng lỗi này và lưu mã lỗi `CORRUPT_FILE` vào database, hiển thị badge đỏ "Lỗi bóc tách" trên UI (đây là hành vi an toàn theo đúng thiết kế, không làm crash hệ thống).
2. **SQLAlchemy Event Loop Contamination trong Celery:**  
   Asyncpg pool mặc định không an toàn khi chạy trong Celery prefork workers nếu worker tái tạo event loop mới. Giải pháp sử dụng `NullPool` cho `worker_session_factory` là giải pháp triệt để và chuẩn mực nhất.
3. **Thiếu ánh xạ Model trong Namespace Celery cô lập:**  
   Bảng `ai_usage_logs` có Foreign Key trỏ tới `ai_messages`. Khi chạy trong worker task độc lập, việc thiếu import `AIMessage` khiến SQLAlchemy registry không nhận diện được quan hệ quan hệ bảng. Đã bổ sung import đầy đủ trong `plan_tasks.py`.
4. **Google Gemini Upstream High Demand Spike (HTTP 503):**  
   Mô hình `gemini-3.8-flash` thỉnh thoảng gặp tình trạng quá tải cục bộ từ upstream Google. Đã cấu hình timeout 30s cho client SDK và kích hoạt cơ chế `_allow_dev_fallback` tự động chuyển đổi sang mô hình dự phòng `gemini-3.1-flash-lite-preview`.

---

## IV. MA TRẬN KIỂM THỬ HỒI QUY (REGRESSION TEST MATRIX)

| Phạm vi kiểm thử | Công cụ | Số lượng bài kiểm thử | Kết quả | Ghi chú |
| :--- | :---: | :---: | :---: | :--- |
| **Frontend Unit & Contract Tests** | Node.js `tsx --test` | 27 tests | **27/27 PASSED** (100%) | Đã kiểm tra: error normalizing, contract chat `rag`, contract quiz presets, deadline urgency, course filtering, practice answers |
| **Frontend Production Build** | Vite v8.3.5 | 1826 modules | **BUILD SUCCESS** (1.04s) | 0 lỗi TypeScript, 0 lỗi cú pháp |
| **Backend Demo Seed Integration** | pytest-asyncio | 1 test suite | **PASSED** | Đăng nhập student/admin, kiểm tra quyền hạn RBAC |
| **Backend Chat Types Integration** | pytest-asyncio | 1 test suite | **PASSED** | Chấp nhận `general` & `rag`, từ chối `course_qa` |
| **Backend Quiz Presets Integration** | pytest-asyncio | 1 test suite | **PASSED** | Chấp nhận `chapter_review`, `midterm`, `final` |
| **Backend Study Plan Async Integration** | pytest-asyncio | 1 test suite | **PASSED** | Trả 202 < 0.2s, polling job status, chặn ngày lỗi 422 |
| **End-to-End Live System Test** | Python requests + Celery | 5 luồng nghiệp vụ | **100% VERIFIED** | Chạy thật trên Docker containers với cơ sở dữ liệu thật và Google Gemini API thật |

---

## V. KẾT LUẬN & BÀN GIAO

Toàn bộ **5/5 lỗi được báo cáo bởi Browser QA** đã được điều tra tường tận, sửa chữa tận gốc tại đúng tầng kiến trúc và kiểm chứng thành công bằng bằng chứng thực nghiệm rõ ràng.

Hệ thống đã sẵn sàng cho bước nghiệm thu cuối cùng.
