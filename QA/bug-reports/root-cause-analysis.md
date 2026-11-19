# BÁO CÁO PHÂN TÍCH NGUYÊN NHÂN GỐC (ROOT CAUSE ANALYSIS)

**Giai đoạn:** Phase 1 – Điều tra độc lập (Read-Only Investigation)  
**Thời gian thực hiện:** 2026-11-11  
**Phạm vi:** 5 lỗi được ghi nhận từ Browser QA trong `QA/bug-reports/browser-qa-report.md`.

---

## 1. BUG #4: Đăng nhập Demo Accounts bị 401 Unauthorized (Auth / Seed)

### A. Triệu chứng & Bằng chứng tái hiện
- **URL:** `http://localhost:5173/login`
- Bấm nút "Người muốn học" (điền `student@edusense.vn` / `Secret123!`) hoặc "Quản trị viên" (`admin@edusense.vn` / `Secret123!`), bấm Đăng nhập.
- Kết quả: Thông báo lỗi "Vui lòng kiểm tra lại email hoặc mật khẩu.", HTTP Network trả về `POST /api/v1/auth/login` (hoặc `/auth/jwt/login`) `401 Unauthorized`.

### B. Phân tích mã nguồn & Cơ sở dữ liệu
1. **Kiểm tra Database PostgreSQL (`users` & `user_roles`):**
   - Query: `SELECT id, email, is_active FROM users WHERE email IN ('student@edusense.vn', 'admin@edusense.vn');` ➔ **0 rows!**
   - Query: `SELECT id, email, is_active FROM users WHERE email LIKE '%@edusense%';` ➔ Tìm thấy:
     - `student@edusense.edu.vn` (id: `da1963c8-2c65-479e-a1f7-ef91b7e99d3b`)
     - `admin@edusense.edu.vn` (id: `9321240c-1096-467d-9f13-aa6356ff4540`)
   - **Lệch domain email:** Frontend điền `@edusense.vn` trong khi database chỉ lưu `@edusense.edu.vn`.
2. **Kiểm tra mật khẩu trong Database:**
   - Chạy kiểm chứng mật khẩu với `verify_password('Secret123!', user.password_hash)` qua Argon2id trong Backend:
     - `admin@edusense.edu.vn`: `False`
     - `student@edusense.edu.vn`: `False`
   - Cả 2 tài khoản demo trong database đều không có mật khẩu là `Secret123!`.
3. **Mối quan hệ với dữ liệu mẫu POS 361:**
   - Khóa học `POS 361` (Tư tưởng Hồ Chí Minh) hiện thuộc sở hữu của `delete2183@gmail.com` (user_id: `f3c7fa4c-a91c-449c-8cce-f797e3ac6421`).
   - Để `student@edusense.vn` (hoặc `student@edusense.edu.vn`) có sẵn khóa học POS 361 và dữ liệu mẫu, cần gán hoặc sao chép khóa học mẫu sang tài khoản demo này.

### C. Nguyên nhân gốc đã xác nhận (Root Cause)
1. Frontend `frontend/src/features/auth/LoginPage.tsx` (dòng 240, 248) điền email `@edusense.vn` thay vì `@edusense.edu.vn` (hoặc DB thiếu user `@edusense.vn`).
2. Mật khẩu hash trong DB của demo users không khớp với mật khẩu `Secret123!`.
3. Thiếu script seed tự động, idempotent khi khởi động môi trường development.

---

## 2. BUG #1: Lỗi tạo hội thoại AI Chat RAG bị 422 Unprocessable Entity (Chat / RAG)

### A. Triệu chứng & Bằng chứng tái hiện
- **URL:** `http://localhost:5173/chat` hoặc từ nút "Hỏi đáp AI môn này" tại trang chi tiết môn học.
- Bấm tạo hội thoại hoặc gửi tin nhắn đầu tiên khi đang chọn một môn học.
- Kết quả: Toast hiển thị "Lỗi tạo hội thoại".
- **Network Evidence:** `POST /api/v1/chat/conversations` trả về **`HTTP 422 Unprocessable Entity`**.
- Body: `{"detail":[{"type":"string_pattern_mismatch","loc":["body","conversation_type"],"msg":"String should match pattern '^(general|rag)$'","input":"course_qa"}]}`.

### B. Phân tích mã nguồn
1. **Frontend (`frontend/src/features/chat/ChatPage.tsx`):**
   - Dòng 116:
     ```ts
     const newConv = await createConvMutation.mutateAsync({
       title: 'Hội thoại học tập mới',
       course_id: selectedCourseId !== 'all' ? selectedCourseId : null,
       conversation_type: 'course_qa', // <-- HARDCODED LỖI
     });
     ```
   - Dòng 175:
     ```ts
     const newConv = await createConvMutation.mutateAsync({
       title: text.slice(0, 40),
       course_id: selectedCourseId !== 'all' ? selectedCourseId : null,
       conversation_type: 'course_qa', // <-- HARDCODED LỖI
     });
     ```
2. **Backend Contract (`backend/app/api/v1/chat.py`):**
   - Dòng 60-64:
     ```python
     conversation_type: str = Field(
         default="general",
         pattern="^(general|rag)$",
         description="Type of conversation ('general' or 'rag')",
     )
     ```
3. **Database Constraint PostgreSQL (`ai_conversations`):**
   - `CONSTRAINT ck_ai_conversations_type CHECK (conversation_type::text = ANY (ARRAY['general'::character varying, 'rag'::character varying]::text[]))`

### C. Nguyên nhân gốc đã xác nhận (Root Cause)
Frontend hardcode chuỗi `'course_qa'` cho `conversation_type` khi tạo cuộc trò chuyện gắn với môn học. Backend Pydantic schema và Database Check Constraint chỉ chấp nhận enum `'general'` hoặc `'rag'`. Theo kiến trúc RAG của EduSense: khi có `course_id`, `conversation_type` phải là `'rag'`, khi không có `course_id`, `conversation_type` là `'general'`.

---

## 3. BUG #2: Lỗi sinh đề thi trắc nghiệm AI bị 422 Unprocessable Entity (Practice / Quiz)

### A. Triệu chứng & Bằng chứng tái hiện
- **URL:** `http://localhost:5173/practice`
- Vào modal "Tạo đề mới" -> chọn "Từ môn học" -> chọn mẫu đề (Chapter Quiz / Midterm Exam / Final Exam) -> bấm "Bắt đầu sinh đề".
- Kết quả: Toast hiển thị "Lỗi sinh đề thi".
- **Network Evidence:** `POST /api/v1/courses/{course_id}/question-banks/generate` trả về **`HTTP 422 Unprocessable Entity`**.
- Body: `{"detail":[{"type":"string_pattern_mismatch","loc":["body","preset"],"msg":"String should match pattern '^(chapter_review|midterm|final)$'","input":"chapter_quiz"}]}`.

### B. Phân tích mã nguồn
1. **Frontend (`frontend/src/features/practice/PracticePage.tsx`):**
   - Dòng 52: `const [preset, setPreset] = useState<string>('chapter_quiz');`
   - Dòng 606-608:
     ```tsx
     <option value="chapter_quiz">Bài tập theo chương (Chapter Quiz)</option>
     <option value="midterm_exam">Đề ôn tập Giữa kỳ (Midterm Exam)</option>
     <option value="final_exam">Đề thi Cuối kỳ (Final Exam)</option>
     ```
   - Dòng 166: Gửi thẳng `preset` (`"chapter_quiz"`, `"midterm_exam"`, `"final_exam"`) vào payload request.
2. **Backend Contract (`backend/app/api/v1/question_banks.py`):**
   - Dòng 68-72:
     ```python
     preset: str = Field(
         default="midterm",
         pattern="^(chapter_review|midterm|final)$",
         description="Exam preset: 'chapter_review', 'midterm', or 'final'",
     )
     ```

### C. Nguyên nhân gốc đã xác nhận (Root Cause)
Frontend sử dụng các mã định danh UI (`chapter_quiz`, `midterm_exam`, `final_exam`) và gửi trực tiếp sang API thay vì map với các giá trị được Backend hỗ trợ (`chapter_review`, `midterm`, `final`).

---

## 4. BUG #5: Nút "Tải tài liệu lên" ở Header trang Chi tiết môn học không phản hồi (Course Detail)

### A. Triệu chứng & Bằng chứng tái hiện
- **URL:** `http://localhost:5173/courses/{course_id}`
- Tại tab "Tổng quan" (Summary) hoặc các tab khác, bấm nút "Tải tài liệu lên" (góc trên bên phải cạnh tabs).
- Kết quả: Không có phản hồi trực quan nào trên giao diện (đặc biệt trong các môi trường automation/headless hoặc khi người dùng đang ở tab không phải materials).

### B. Phân tích mã nguồn
1. **Frontend (`frontend/src/features/courses/CourseDetailPage.tsx`):**
   - Dòng 382-391:
     ```tsx
     <Button
       variant="outline"
       size="sm"
       isLoading={uploadDocMutation.isPending}
       leftIcon={<Upload className="w-4 h-4 text-[#7C3AED]" />}
       onClick={() => fileInputRef.current?.click()}
       className="..."
     >
       Tải tài liệu lên
     </Button>
     ```
   - Dòng 294-300: Thẻ `<input ref={fileInputRef} type="file" className="hidden" onChange={handleFileChange} />`.
2. **Vấn đề trải nghiệm người dùng (UX):**
   - Nút ở Header nằm độc lập ngoài các tab. Khi người dùng click, nếu đang ở tab `summary`, `assignments` hoặc `exams`, giao diện không chuyển tab `materials`. Nếu file đang upload hoặc có lỗi, người dùng không nhìn thấy danh sách tài liệu hoặc khu vực kéo thả tài liệu.
   - Khi trigger native file dialog trong automation, browser subagent không tương tác được trực tiếp với file dialog hệ thống nếu không có dropzone hiển thị rõ ràng hoặc active tab tương ứng.

### C. Nguyên nhân gốc đã xác nhận (Root Cause)
Sự kiện `onClick` của nút Header chỉ gọi đơn thuần `fileInputRef.current?.click()` mà không đồng bộ chuyển active tab sang `'materials'`, khiến người dùng bị mất ngữ cảnh hiển thị tài liệu môn học.

---

## 5. BUG #3: Tạo lộ trình học AI bị 504 Gateway Time-out và Silent UI Failure (Study Plans)

### A. Triệu chứng & Bằng chứng tái hiện
- **URL:** `http://localhost:5173/study-plans`
- Mở modal "Tạo kế hoạch AI", nhập tên, ngày bắt đầu, ngày kết thúc, mục tiêu -> Bấm "Tạo lộ trình AI ngay".
- Kết quả: Request HTTP bị treo kéo dài > 30s-60s và kết thúc bằng `504 Gateway Time-out`. Modal vẫn mở, nút bấm bị vô hiệu hóa mãi mãi, không có toast lỗi xuất hiện.

### B. Phân tích mã nguồn & Điểm chậm (Bottleneck Analysis)
1. **Xử lý đồng bộ trong HTTP Request (`backend/app/api/v1/study_plans.py` & `study_plan_service.py`):**
   - Endpoint `POST /api/v1/study-plans/generate` là request HTTP đồng bộ.
   - Trong `generate_ai_study_plan()`:
     - Bước 2: Query toàn bộ lịch học và lịch thi từ CalendarService (`get_aggregated_calendar`).
     - Bước 3: Build prompt context và sanitize.
     - Bước 4: Gọi LLM qua `self.gemini_adapter.agenerate_structured(..., response_schema=GeneratedPlanOutput)`.
   - LLM generation cho một kế hoạch học tập chi tiết (gồm 10-20 chặng học phân bổ theo ngày và giờ) mất từ 15-45 giây tùy vào độ phức tạp và độ trễ mạng quốc tế của Google API.
2. **Cơ chế Retry dồn dập trong `gemini_adapter.py`:**
   - Trong `gemini_adapter.py`, khi model chính gặp sự cố transient hoặc rate limit, nó retry 3 lần với exponential backoff. Nếu vẫn lỗi, nó tiếp tục lặp qua `_DEV_FALLBACK_MODELS` (mỗi model lại retry 3 lần).
   - Tổng thời gian tích lũy vượt quá 60 giây, khiến HTTP client / Nginx reverse proxy cắt ngang kết nối với mã `504 Gateway Time-out`.
3. **Frontend Silent Failure (`frontend/src/features/studyPlans/StudyPlansPage.tsx`):**
   - Trong `handleGeneratePlan`: Khi `generateMutation.mutate` gặp lỗi 504, `onError` chỉ gọi `addToast` nhưng không đóng modal hoặc modal không có `finally` để mở khóa form.
   - Hơn nữa, khi Nginx trả về 504 HTML (không phải JSON), `httpClient.ts` parse JSON trả về `null`, gây ra unhandled error message không cụ thể.

### C. Nguyên nhân gốc đã xác nhận (Root Cause)
1. **Kiến trúc đồng bộ sai quy tắc Invariant 9**: Tác vụ sinh lộ trình AI bằng LLM là tác vụ nặng/dài, nhưng lại được thực thi đồng bộ trong HTTP request thay vì đẩy vào Celery Worker nền thông qua hạ tầng `BackgroundJob` (`/api/v1/jobs/{job_id}`).
2. **Frontend thiếu Error Boundary & Lifecycle Handling**: Modal không giải phóng trạng thái khi bị lỗi mạng/timeout, và thiếu cơ chế Polling nhận diện kết quả khi tác vụ chạy nền.

---

## 6. Kết luận & Chiến lược khắc phục

| Bug | Mức độ | Phương án sửa đổi | File bị ảnh hưởng |
| :--- | :---: | :--- | :--- |
| **Bug #4** | Medium | Tạo script seed tự động chạy idempotent: tạo/cập nhật `student@edusense.vn`, `student@edusense.edu.vn`, `admin@edusense.vn`, `admin@edusense.edu.vn` với mật khẩu Argon2id `Secret123!`; sao chép/gán môn POS 361 sang tài khoản demo. | `backend/app/core/lifespan.py`, `backend/app/db/seed.py`, `frontend/src/features/auth/LoginPage.tsx` |
| **Bug #1** | Critical | Gom constant enum conversation type (`'general' \| 'rag'`); tự động chọn `'rag'` khi có `course_id`, `'general'` khi chat tự do. | `frontend/src/features/chat/ChatPage.tsx`, `frontend/src/types/chat.ts` |
| **Bug #2** | High | Tạo mapper thống nhất giữa UI preset và Backend preset: `chapter_quiz` ➔ `chapter_review`, `midterm_exam` ➔ `midterm`, `final_exam` ➔ `final`. | `frontend/src/features/practice/PracticePage.tsx`, `frontend/src/types/practice.ts` |
| **Bug #5** | Low | Nối sự kiện nút "Tải tài liệu lên" ở header: chuyển sang tab `'materials'` và kích hoạt file picker / modal upload. | `frontend/src/features/courses/CourseDetailPage.tsx` |
| **Bug #3** | High | Chuyển `POST /api/v1/study-plans/generate` sang async Background Job qua Celery (trả về 202 Accepted + `job_id`); Frontend polling `/api/v1/jobs/{job_id}` và bọc `finally` hiển thị lỗi / giải phóng loading state. | `backend/app/worker/tasks/plan_tasks.py`, `backend/app/api/v1/study_plans.py`, `frontend/src/features/studyPlans/StudyPlansPage.tsx`, `frontend/src/features/studyPlans/hooks.ts` |
