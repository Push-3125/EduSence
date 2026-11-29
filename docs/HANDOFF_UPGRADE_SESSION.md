# Tài liệu Bàn giao (Agent Handoff) — Nâng cấp EduSense (`feature/yc-upgrade-clean`)

**Ngày cập nhật:** 30/11/2026 (06:03)  
**Trạng thái:** `DONE` — Đã hoàn thành, kiểm thử & commit **toàn bộ kế hoạch nâng cấp đã chốt** trên nhánh `feature/yc-upgrade-clean`: **100% nhóm HIGH (`T-H01` → `T-H11`) + `T-M01` → `T-M07` (`T-M08` bỏ qua theo yêu cầu user) + 100% nhóm LOW (`T-L01` → `T-L04`)** (**20 commit** phía trước `origin/main` `69bf4fc`, mới nhất `e1a680d`; tuyệt đối không đụng `main`).

---

## 1. Mục tiêu & Ngữ cảnh Dự án (Context & Goals)

- **Mục tiêu tổng thể:** Tích hợp sạch toàn bộ yêu cầu nâng cấp từ [edusense_upgrade_spec.md](file:///d:/capcap/EduSence/docs/edusense_upgrade_spec.md) (`YC 1–13`), 14 phản hồi bổ sung trong [Yêu cầu bổ sung.docx](file:///d:/capcap/EduSence/docs/Y%C3%AAu%20c%E1%BA%A7u%20b%E1%BB%95%20sung.docx) (`BS-01` → `BS-15`) và 48 phát hiện từ [audit_report.md](file:///d:/capcap/EduSence/docs/audit_report.md) lên nền sạch `origin/main` (`69bf4fc`) theo nguyên tắc **Additive-First** (hạn chế tối đa phá cấu trúc `main`).
- **Kế hoạch chuẩn (Source of Truth):** [TASKS_UPGRADE_PLAN.md](file:///d:/capcap/EduSence/docs/TASKS_UPGRADE_PLAN.md) (23 task: `T-H01`–`T-H11`, `T-M01`–`T-M08`, `T-L01`–`T-L04`).
- **Trạng thái Git:**
  - **Nhánh làm việc:** `feature/yc-upgrade-clean` ở commit `e1a680d` (20 commit phía trước `origin/main` `69bf4fc`) + cập nhật kế hoạch chưa commit ở `docs/TASKS_UPGRADE_PLAN.md`.
  - **Ràng buộc tuyệt đối:** **KHÔNG** sửa, **KHÔNG** merge và **KHÔNG** push lên `main`.
  - **Bản sao lưu nhánh cũ:** `d:\capcap\EduSence\edusense_upgrade_vs_origin_main.zip` (gitignored). Tuyệt đối **KHÔNG** mang mã chết `CourseSummarySession` sang.
- **Môi trường Docker & Local (Windows PowerShell 5.1):**
  - 9 container đang chạy khỏe: `edusense-postgres` (PG 16 + pgvector 0.8.7), `edusense-redis`, `edusense-minio`, `edusense-backend` (`http://localhost:8000`, Swagger `http://localhost:8000/docs`), `edusense-worker`, `edusense-beat`, `edusense-frontend` (**`http://localhost:3000`**, KHÔNG phải `5173`), `edusense-ollama` (`qwen2.5:3b`), `edusense-ngrok`.
  - Migration DB hiện tại: **`0017_chapter_pending_status`** (`0015_edusense_yc1_13_upgrade` → `0016_drop_assignments_tables` → `0017_chapter_pending_status`).
  - Volume `edusense_fastembed_cache` đã cache `intfloat/multilingual-e5-small` (384d); volume `edusense_ollamadata` giữ nguyên `qwen2.5:3b`.
  - **Không bao giờ commit `.env`** hay chạy `docker compose down -v`.

---

## 2. Quy tắc & Nhịp Làm việc Bắt buộc với Người dùng

1. **Ngôn ngữ:** 100% **tiếng Việt**, ngắn gọn, link file dùng `file:///` với dấu `/`.
2. **Chế độ Ponytail (`full`):** Giải pháp tối giản nhưng đầy đủ, Additive-First, không hard-code mã màu hex trong component Vue (`AGENTS.md` §2), cuối mỗi phản hồi có 1–2 dòng ghi rõ phần chưa làm/chưa kiểm tra và rủi ro.
3. **Nhịp 4 bước bắt buộc cho từng task:**
   - **Bước 1:** Giải thích ngắn gọn, dễ hiểu task sắp làm → **DỪNG chờ người dùng nhắn `"OK làm T-..."`**.
   - **Bước 2:** Triển khai gọn sạch + viết unit test / self-check.
   - **Bước 3:** Rebuild container Docker cần thiết (`docker compose up -d --build --no-deps ...`), kiểm chứng thực tế (`vue-tsc`, `tsx --test`, `vite build`, HTTP 200, script backend), rồi hướng dẫn người dùng tự test trên **`http://localhost:3000`**.
   - **Bước 4:** Chỉ `git commit` lên `feature/yc-upgrade-clean` **sau khi người dùng xác nhận `"T-... ổn"`**.
4. **Quy tắc Windows PowerShell 5.1:**
   - Không dùng `&&` / `||` hay lệnh Unix (`rm -rf`, `grep`, `sed`).
   - Chạy toàn bộ test frontend: `Set-Location frontend; $files = Get-ChildItem -Path src -Recurse -Filter "*.test.ts" | ForEach-Object { $_.FullName }; npx tsx --test @files`.
   - `docker` và `git add`/`git commit` cần `BypassSandbox: true`; luôn giữ nguyên `toolSummary` khi retry ngoài sandbox.

---

## 3. Các Quyết định Đã Chốt (Không hỏi lại)

1. **QĐ #1 (`BS-06`):** Mở khóa "Bài tập tổng kết" và hiện Modal gợi ý **1 lần duy nhất** (`final_exam_prompted_at`) khi tóm tắt xong 100% chương **VÀ** làm xong bài tập chương cuối (`submitted`/`graded`/`pending_regrade`).
2. **QĐ #2 (`BS-07`):** Đã xóa triệt để "Đồ án môn học" (`/assignments`) ở DB (`0016`), Backend & Frontend.
3. **QĐ #3 (`BS-03`):** Bỏ tab `Lịch thi` trong `CourseDetailPage.vue`; giữ nguyên trang `/exams`.
4. **QĐ #4 (`BS-08`):** Đổi thông báo `payment_review` sang `/admin/stats`.
5. **QĐ #5 (`BS-04`):** Banner thiếu CLO chỉ giữ text thuần (không có nút `Thêm CLO`, `Tải Đề cương` hay link `Bổ sung CLO`).
6. **QĐ #6 (`BS-12, BS-14`):** Đổi font toàn hệ thống sang `Inter` + co giãn `clamp(...)`, giữ nguyên màu nền `--background`, chỉ làm nhạt màu tím của thẻ khái niệm/ô tóm tắt *(sẽ làm ở `T-L02`)*.
7. **QĐ #7 (`YC 6`):** Khóa chặt `query_global_pool` theo `user_id`.
8. **QĐ #8 (`BS-15`, Phương án A):** Upload chỉ dựng khung chương ở trạng thái `pending` (0 token); sinh viên bấm tóm tắt theo nhu cầu từng chương.
9. **Quyết định UX bổ sung từ người dùng (đã áp dụng ở `T-M04` & `T-M06`):**
   - **`ChapterDetailPage` (`T-M04`):** Không tự chuyển trang sau khi tạo đề; không hiện banner xanh `"Đã tạo xong: ..."`; vòng đời **1 nút chính duy nhất**: `Tạo bài tập` → `Làm bài ngay` → (sau khi bấm làm và quay lại) `Tạo bài tập mới` (không kèm nút phụ `Tạo bài tập mới` hay `Tiếp tục làm bài` bên cạnh).
   - **Đặt tên phiên bản bài tập chương (`T-M04`):** Ngắn gọn **`Chương {số}: Phiên bản {N}`** tăng dần cho cả đề mới (DB) và đề cũ (FE `CourseDetailPage` & `PracticePage`).
   - **Bố cục Tab `Tóm tắt môn học (AI)` (`T-M06`):**
     - `CourseCLOPanel` luôn nằm **trên cùng** (ngay dưới thanh tab chính).
     - **Trước khi bấm `Tạo tóm tắt`:** chỉ hiện `CourseCLOPanel` + thẻ `Chưa có tóm tắt tổng quan môn học` (**không hiện** `Cấu trúc các chương trọng tâm`).
     - **Sau khi đã bấm `Tạo tóm tắt`:** hiện `CourseCLOPanel` → **thanh ngang 3 tab `YC 4`** (`Tổng quan khung tài liệu` | `Tóm tắt chương hiện tại` | `Tổng hợp cụm chương đã học`).
     - Tab 1 (`Tổng quan khung tài liệu`): tiêu đề lớn kiểu NotebookLM (`course.name`) + dòng `{N} nguồn · {ngày} thg {tháng}, {năm}` + đoạn tổng quan súc tích 4–6 câu in đậm khái niệm cốt lõi + `Cấu trúc các chương trọng tâm` (thẻ gọn, badge góc trên bên phải, không có `short_description`).
     - Tab 3 (`Tổng hợp cụm chương đã học`): chọn chương bằng **1 dropdown list có nhãn `"Chọn chương"`**.

---

## 4. Tiến độ Hoàn thành & Danh sách Commit

### A. Đã hoàn thành, User xác nhận & Commit trên `feature/yc-upgrade-clean` (20 commit)

| Task | Commit | Tóm tắt nội dung đã xong |
|---|---|---|
| `T-H01` | `2449319` | Migration `0015_edusense_yc1_13_upgrade`, cấu hình YC 1–13, null-vector & XSS guard, CORS `Content-Disposition`. |
| `T-H02` | `232bcf6` | `embedding_adapter.py` `local_dense` (`multilingual-e5-small` 384d, thread-safe, `verify_db_vector_dimension`, reembed task). |
| `T-H03` | `d76a3e4` | `token_budget_service.py` (`tiktoken`, Redis Lua fail-closed 503, chống trừ đúp), `usage_service.py`, `GET /api/v1/usage/summary`, `usage_logger.py`. |
| `T-H04` | `74ab586` | `ollama_adapter.py` (`qwen2.5:3b`), `failover_orchestrator.py`, `circuit_breaker.py` (single-probe `HALF_OPEN` + Redis sync), xóa log raw LLM. |
| `T-H05` | `8b308fc` | Sửa toàn bộ link 404 thông báo (`BS-08`), route redirect FE, hotfix `ai_usage_repo.py` FK imports + `SAVEPOINT`. |
| `T-H06` | `b306664` | Xóa triệt để Đồ án môn học (`BS-07`) ở DB (`0016`), Backend & Frontend. |
| `T-H07` | `6adef8f` | Lịch sử chat #51+, GroundingChecker Dense E5 + siết Pattern C, chấm 3 tầng (chặn phủ định không dấu), cổng độ tin cậy RAG, Tier 4 `pending_regrade`, stale-grading recovery. |
| `T-H08` | `18876d6` | Migration `0017_chapter_pending_status`, CLO module, Map-Reduce checkpoint, chặn PDF >500 trang trước MinIO, Phương án A `pending`, inline edit + 409 guard, 3 scope modes `YC 4`, `final-exam-prompt/ack`. |
| `T-H09` | `f6ea0bb` | `allow_duplicate=True`, hiệu chuẩn dedup E5 content-only + sinh bù, khóa `user_id` trong `query_global_pool`, trần `<= 30` câu, `weakness_70_30`, mở khóa `midterm` & QĐ #1 cho `final`. |
| `T-H10` | `f025f12` | `export_service.py` xuất PDF (DejaVu Unicode + `registerFontFamily`) & DOCX cho bộ đề và bài làm, RFC 5987 filename + sanitize MinIO key. |
| `T-H11` | `6c76f91` | Nâng cấp UI `CourseDetailPage` & `ChapterDetailPage` (`InlineSummaryEditor`, `CourseCLOPanel`, `FinalExamPromptModal`, `BS-03..BS-06`, dừng polling 3s `#43`) + sửa 4 bug thực tế (đủ 14/14 câu với DB stems, `preset_type='chapter_review'`, `current_plan_code` trên `clos.py`). |
| `T-M01` | `095fbae` | `weakness_repo.py` (UPSERT an toàn race) & `weakness_service.py` (suy giảm theo lượt, hysteresis `<60%`/`>=75%`, đẩy đầu Study Plan active `status='accepted'`), nối `grading_service` + `practice_tasks` + `/api/v1/progress/weaknesses`. |
| `T-M02` | `e33d30a` | `downloadBlob.ts` (refresh JWT 401, RFC 5987), `draftStorage.ts` (khóa `user_id`, dọn >7 ngày), `ExportButtons.vue`, `WeaknessRemediationCard.vue`, nâng cấp `PracticeAttemptPage` (`pending_regrade`), `PracticePage` (`weakness_70_30`, `Math.floor`, `startingBankId`), `DashboardPage`, `StudyPlansPage`. |
| `T-M03` | `26fe9de` | Nâng cấp `ChatPage.vue` + `chatPresentationUtils.ts` + `api/chat.ts`: badge độ tin cậy 3 màu semantic, banner đỏ nổi bật cho `caution`/`abstain` (`#45`), render Tier 4 degraded bằng `<FormattedMessage>` và giữ nguyên `<CitationChipsSection>` (`#31`). |
| `T-M04` + `T-M05` | `6c1303b` | `chapterQuizHelpers.ts` + `ChapterQuizConfigModal.vue` (vòng đời 4 trạng thái 1 nút chính duy nhất `Tạo bài tập → Làm bài ngay → Tạo bài tập mới`, đánh số `Chương X: Phiên bản N` ở cả BE & FE, bỏ banner xanh & nút phụ, `BS-04`); `DocumentsPage.vue` chỉ xem/quản lý (`BS-09`, bỏ toàn bộ khu vực upload). |
| `T-M06` | `457d70b` | Tab Tóm tắt môn học: CLO lên trên; chưa tóm tắt chỉ có CLO + thẻ "Chưa có tóm tắt"; sau tóm tắt có 3 tab `YC 4` (dropdown "Chọn chương" ở tab 3); Tab 1 kiểu NotebookLM (tiêu đề + `{N} nguồn · ngày` + đoạn 4–6 câu in đậm khái niệm) + thẻ chương gọn; `chapter_cluster` không ghi đè `document_outline`; truyền `plan_code` ở `course_summary_service.py`. |
| `T-M07` | `d435f7c` | Tab **Sử dụng AI** trong `SettingsPage.vue` (`?tab=usage`, lazy-mount chỉ gọi `GET /api/v1/usage/summary` khi mở tab; tab mặc định vẫn `security`): thanh tiến độ **Token hôm nay** (không dòng mô tả dưới), 3 thẻ (**Lượt gọi**, **Tổng token (30 ngày)**, **Chi phí ước tính**), bảng **Theo tính năng** (bỏ bảng nhà cung cấp AI), trạng thái loading/lỗi (nút "Thử lại")/trống, 0 mã màu hex cứng. |
| `T-M08` | *(Bỏ qua)* | Người dùng xác nhận bỏ qua tối ưu truy vấn backend Audit `#43`, chuyển thẳng sang nhóm LOW. |
| `T-L01` | `95a2a45` | `LoginPage.vue` & `RegisterPage.vue`: thêm `tabindex="-1"` cho toàn bộ nút, checkbox và liên kết ngoài text box (`BS-11`) để phím `Tab` chỉ chuyển giữa các ô nhập liệu. |
| `T-L02` | `e5f3d33` | Font `Inter` + fluid `clamp()` (`BS-12`), làm nhạt nền tím ô tóm tắt/thẻ khái niệm giữ nguyên `--background` (QĐ #6, `BS-14` mục 14, không đụng `docs/DESIGN.md`), nới rộng `--page-max-width: 1680px` với lề `16px` mobile / `72px` laptop và co giãn thanh điều hướng + ô tìm kiếm trên cùng. |
| `T-L03` + `T-L04` | `e1a680d` | Audit `#48` (`ExamsPage` bỏ UUID cứng, `circuit_breaker` `>=`, `npm test` đa nền tảng Windows qua `scripts/run-tests.mjs`), vá 6 lỗi thật từ pytest (`summary_tasks`, `usage_logger`, `quota_service`, `ai_usage_repo`, `question_generation_service`, `practice_service`) và sửa 11 bộ test backend (gỡ `AssignmentRepository` theo `BS-07`, cô lập mock Gemini, pass `254/254`). |

### B. Thay đổi đang chờ / Chưa commit

- Không có code task nào chưa commit.
- **File kế hoạch đang sửa dở (giữ riêng, không gộp vào commit code):** `docs/TASKS_UPGRADE_PLAN.md`.

---

## 5. Kết quả Kiểm chứng Mới nhất

- Frontend: `npm run lint` (`vue-tsc --noEmit`) **PASS**; `npm test` (chạy trực tiếp trên Windows PowerShell) **124/124 PASS**; `vite build` trong Docker **PASS**.
- Backend: chạy `pytest` trong container tạm trên 22 bộ test trọng tâm (toàn bộ YC 1–13, BS-01..BS-15 & các file test đã sửa): **254/254 PASS** (0 lỗi). Toàn bộ 74 file repo trước khi vá lỗi nhỏ đạt **1.037 PASS** (còn ~25 test legacy cũ từ `main` dùng giả định cũ 768d / `allow_duplicate=False` / `midterm` bị khóa / `.env` container).
- Docker containers (`backend`, `worker`, `frontend`) đã rebuild mới nhất & kiểm tra HTTP 200.

---

## 6. Vấn đề Mở & Lưu ý Quan trọng Cho Phiên Tiếp Theo

1. **Bug thật đã chẩn đoán (CHƯA vá — user đã từ chối vá trong `T-M07`, chỉ vá nếu user duyệt lại):**
   - Các chỗ gọi `token_budget_service.check_and_reserve_daily_tokens(...)` ở `question_generation_service.py` (2 chỗ, ~L2240 & ~L2656), `chapter_service.py` (~L1021), `batch_summary_service.py` (~L247, ~L316), `clo_service.py` (~L412, ~L516) và `summary_service.py` (~L399) **quên truyền `plan_code`**, nên tài khoản **`pro`** (`tuanff125325@gmail.com`) bị kẹp ở trần Free `100,000 token/ngày` thay vì Pro `300,000 token/ngày` (`course_summary_service.py` đã vá trong `T-M06`).
   - Hệ quả: khi Redis `edusense:token_budget:356e9478-b7a0-4d29-8073-eddcd8662d18:<ngày>` chạm trần 100,000, sinh bài tập tự đẩy sang Ollama local (`fallback_reason='budget_exceeded'`) dù DeepSeek hoạt động. Thanh hạn mức ở tab "Sử dụng AI" (`T-M07`) tính theo gói đúng (Pro 300,000) nên có thể lệch với hạn mức thực tế các service trên áp dụng.
   - Cách vá nhỏ (~10 dòng): truyền `plan_code=plan_code` ở 5 service trên.
2. **Backend dev tools & 3 file test legacy (`T-L04`):** Container runtime không cài `pytest`/`ruff`/`mypy`; 3 file test cũ (`test_calendar.py`, `test_academic_progress.py`, `test_reminder_scheduler.py`) còn import `AssignmentRepository` cần dọn ở `T-L04`.
3. **`SettingsPage.vue` còn mã màu hex cũ** (có từ trước, Audit `#45`) — chưa viết lại trong `T-M07`; có thể xử lý ở `T-L02`/`T-L03`.
4. **Untracked files TUYỆT ĐỐI không `git add`:** `.agents/rules/ponytail.md`, `.agents/skills/ponytail*/`, `.vscode/`, `docs/HANDOFF_UPGRADE_SESSION.md`, `docs/Yêu cầu bổ sung.docx`, `docs/audit_report.md`, `docs/edusense_upgrade_spec.md`.

---

## 7. Hoàn tất & Mục Tùy chọn Sau này

- Toàn bộ 22/23 task trong kế hoạch đã hoàn tất & commit sạch trên `feature/yc-upgrade-clean` (`T-M08` bỏ qua theo yêu cầu người dùng).
- Các mục tùy chọn nếu người dùng muốn mở rộng sau: vá `plan_code` ở 5 service backend (mục 6.1), cập nhật ~25 test legacy 768d/`main` cũ còn lại, hoặc thực hiện `T-M08` tối ưu N+1. Khi cần merge/PR vào `main` sẽ cần phê duyệt rõ ràng từ người dùng.
