# End-to-End QA Testing Report: EduSense Platform

**Target Environment:** http://localhost:5173  
**Tested Host:** `http://localhost:5173` (All requests internal to frontend & backend API at `/api/v1/`)  
**Test Account Used:** `qa_tester_1@test.com` (Registered during test cycle)  
**Testing Methodology:** Real user emulation, UI/interaction testing, network traffic inspection (XHR/Fetch), console error monitoring, state persistence verification, responsive viewport testing.

---

## 1. Executive Summary

| Category | Metric |
| :--- | :--- |
| **Total Features / Modules Tested** | 12 |
| **Passed Features** | 8 |
| **Failed / Defective Modules** | 4 (due to 4 API schema/timeout bugs) |
| **Partially Blocked** | 1 (Pre-seeded course POS 361 ID `68237b55-7d23-4df0-ad93-bcf5d5e9bf56` owned by student demo account) |
| **Overall Platform Health** | **70% Functional** — Core CRUD (courses, assignments, exams, user profile, themes) works reliably. AI integrations (Chat RAG, Quiz Generation, Study Plan generator) suffer from backend/frontend contract mismatches (422) and gateway timeouts (504). |

---

## 2. Feature Matrix

| Feature / Module | Status | Notes |
| :--- | :---: | :--- |
| **Authentication & Registration** | **PARTIAL** | Registration (`/register`) works (`201 Created`). Pre-filled demo accounts (`student@edusense.vn`, `admin@edusense.vn`) return `401 Unauthorized`. |
| **Dashboard (`/dashboard`)** | **PASS** | Overview metrics, quick actions, course progress bars, urgent tasks, and upcoming exam schedules update dynamically and persist. |
| **Courses Management (`/courses`)** | **PASS** | Course creation dialog works; persistence confirmed; search bar, status filter, and tab switching ("Đang học" / "Đã lưu trữ") function correctly. |
| **Course Detail & Tabs** | **PASS** | Displays course metadata, progress, tabs for "Tổng quan", "Tài liệu học tập", "Bài tập", "Lịch thi". (Minor UI bug: top "Tải tài liệu lên" button does not open upload prompt). |
| **Target Course POS 361 (`68237b55-...`)** | **BLOCKED** | Returns `404 Not Found` for newly registered users because courses are isolated per user; demo account credentials fail auth. |
| **Documents Repository (`/documents`)** | **PASS** | Course-based grouping, filter by course/status, global navbar search redirects to `/documents?q=...` correctly. |
| **AI Assistant / Chat RAG (`/chat`)** | **FAIL** | Course RAG triggers `POST /api/v1/chat/conversations` with `conversation_type='course_qa'`; backend rejects with `422 Unprocessable Entity` (`^(general\|rag)$`). |
| **Practice & AI Quizzes (`/practice`)** | **FAIL** | Course quiz generation sends `preset='chapter_quiz'` or `'midterm_exam'`; backend rejects with `422` (`^(chapter_review\|midterm\|final)$`). |
| **AI Study Plans (`/study-plans`)** | **FAIL** | Study plan generation modal opens, but `POST /api/v1/study-plans/generate` hits `504 Gateway Time-out` (>30s) without displaying an error alert to the user. |
| **Assignments (`/assignments`)** | **PASS** | Assignment creation modal works; status toggle ("Đang làm" -> "Đã hoàn thành") updates metrics and persists. |
| **Exams (`/exams`)** | **PASS** | Exam schedule creation works; exam format, dates, room notes, and status tags persist and sync to the dashboard. |
| **Settings & Profile (`/profile`, `/settings`, `/pricing`)** | **PASS** | Display name update persists; Dark Mode toggle in Appearance settings persists; pricing page displays plans and quota details. |
| **Error Handling & Mobile Viewport** | **PASS** | 404 page properly rendered on invalid routes; responsive mobile viewport (`375x667`) displays responsive hamburger menu and stacked cards. |

---

## 3. Detailed Bug Reports

### Bug #1: Pre-filled Demo Accounts Return 401 Unauthorized
- **Severity:** High
- **URL:** `http://localhost:5173/login`
- **Screenshot Path:** `C:\Users\LENOVO\.gemini\antigravity\brain\2cd1638f-04d1-49c6-aa35-9de8d47441f4\browser_sandbox\screenshots\step_8.png`
- **Steps to Reproduce:**
  1. Go to `http://localhost:5173/login`.
  2. Click the demo quick-login button "Người muốn học" (fills `student@edusense.vn` / `Secret123!`) or "Quản trị viên" (`admin@edusense.vn` / `Secret123!`).
  3. Click "Đăng nhập".
- **Expected Result:** Login succeeds and redirects to `/dashboard`.
- **Actual Result:** Toast error `"Email hoặc mật khẩu không chính xác"`. Network request `POST /api/v1/auth/jwt/login` returns `HTTP 401 Unauthorized`.

---

### Bug #2: AI Chat Creation Fails Due to `conversation_type` Contract Mismatch
- **Severity:** Critical
- **URL:** `http://localhost:5173/chat`
- **Screenshot Path:** `C:\Users\LENOVO\.gemini\antigravity\brain\2cd1638f-04d1-49c6-aa35-9de8d47441f4\browser_sandbox\screenshots\step_83.png`
- **Steps to Reproduce:**
  1. Navigate to course detail or open `/chat`.
  2. Select a course scope (e.g. "POS 361").
  3. Enter a prompt into the chat box and click "Gửi".
- **Expected Result:** Conversation is created and AI streams response using RAG.
- **Actual Result:** UI displays `"Lỗi tạo hội thoại"`.
  - Network Evidence: `POST /api/v1/chat/conversations` returns `HTTP 422 Unprocessable Entity`.
  - Request Payload: `{"title": "Hội thoại POS 361", "conversation_type": "course_qa", "course_id": "..."}`
  - Backend Validation Error: `body.conversation_type: String should match pattern '^(general|rag)$'`.

---

### Bug #3: AI Quiz Generator Fails Due to `preset` Enum Mismatch
- **Severity:** High
- **URL:** `http://localhost:5173/practice`
- **Screenshot Path:** `C:\Users\LENOVO\.gemini\antigravity\brain\2cd1638f-04d1-49c6-aa35-9de8d47441f4\browser_sandbox\screenshots\step_116.png`
- **Steps to Reproduce:**
  1. Navigate to `/practice`.
  2. Click "Tạo đề mới" -> select "Từ môn học".
  3. Select preset "Bài tập theo chương (Chapter Quiz)" or "Đề ôn tập Giữa kỳ (Midterm Exam)".
  4. Click "Bắt đầu sinh đề".
- **Expected Result:** Backend generates practice quiz questions from the course material.
- **Actual Result:** Network request `POST /api/v1/practice/generate-quiz` returns `HTTP 422 Unprocessable Entity`.
  - Frontend sent: `preset: "chapter_quiz"` or `preset: "midterm_exam"`.
  - Backend Validation Error: `body.preset: String should match pattern '^(chapter_review|midterm|final)$'`.

---

### Bug #4: AI Study Plan Generation Times Out (504) with Silent UI Failure
- **Severity:** High
- **URL:** `http://localhost:5173/study-plans`
- **Screenshot Path:** `C:\Users\LENOVO\.gemini\antigravity\brain\2cd1638f-04d1-49c6-aa35-9de8d47441f4\browser_sandbox\screenshots\step_98.png`
- **Steps to Reproduce:**
  1. Navigate to `/study-plans`.
  2. Click "Tạo kế hoạch AI đầu tiên" (or "Tạo kế hoạch mới").
  3. Enter plan name and target goal, then click "Tạo kế hoạch".
- **Expected Result:** Plan is generated within a reasonable SLA or displays a graceful timeout/retry message.
- **Actual Result:** Request `POST /api/v1/study-plans/generate` hangs for >30 seconds and returns `HTTP 504 Gateway Time-out`. The frontend UI remains stuck on the open dialog in disabled loading state without showing any error notification to the user.

---

### Bug #5: Redundant / Non-functional "Tải tài liệu lên" Button on Course Overview
- **Severity:** Low / UI Consistency
- **URL:** `http://localhost:5173/courses/{course_id}`
- **Screenshot Path:** `C:\Users\LENOVO\.gemini\antigravity\brain\2cd1638f-04d1-49c6-aa35-9de8d47441f4\browser_sandbox\screenshots\step_69.png`
- **Steps to Reproduce:**
  1. Open any course detail page.
  2. On the default "Tổng quan" tab, click the top right button "Tải tài liệu lên".
- **Expected Result:** Opens file upload dialog or switches to the "Tài liệu học tập" tab.
- **Actual Result:** No event or modal is triggered. User must manually click tab "Tài liệu học tập" -> "Tải tài liệu lên ngay".
