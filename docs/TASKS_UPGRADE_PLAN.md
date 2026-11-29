# Kế hoạch & Danh sách Task Triển khai Chi tiết — EduSense (`feature/yc-upgrade-clean`)

**Nguồn hợp nhất:**
1. [Yêu cầu bổ sung.docx](file:///d:/capcap/EduSence/docs/Y%C3%AAu%20c%E1%BA%A7u%20b%E1%BB%95%20sung.docx) (14 mục phản hồi mới kèm 7 ảnh chụp màn hình: `BS-01` → `BS-14`).
2. [edusense_upgrade_spec.md](file:///d:/capcap/EduSence/docs/edusense_upgrade_spec.md) (YC 1–13 & Ràng buộc UI/UX Mục 3 — đã sao lưu nguyên trạng vào [edusense_upgrade_vs_origin_main.zip](file:///d:/capcap/EduSence/edusense_upgrade_vs_origin_main.zip)).
3. Báo cáo kiểm toán `audit_report.md` (48 phát hiện `#1`–`#48` & 3 file test backend bị hỏng) và `integration_plan.md`.
4. Mã nguồn gốc trên nhánh `origin/main` (`69bf4fc`, đang tách thành nhánh mới `feature/yc-upgrade-clean`).

> [!IMPORTANT]
> **Nguyên tắc Bắt buộc xuyên suốt (Hạn chế tối đa sửa code cũ của `origin/main`):**
> - **Additive-First (Ưu tiên viết file mới):** Khoảng 80–85% tính năng mới đặt trong các module/service/router/component Vue **mới hoàn toàn**; file gốc của `main` chỉ thêm các điểm móc nối (hook) ngắn gọn để tránh sinh lỗi dây chuyền.
> - **Cắt bỏ ~1.750 dòng mã chết:** Không mang `CourseSummarySession` (migration `0016`, `0018` và ~1.750 dòng thừa) từ nhánh cũ sang.
> - **An toàn Git:** Chỉ làm việc và commit nhỏ trên nhánh **`feature/yc-upgrade-clean`**, **tuyệt đối không sửa và không push lên `main`**.

---

## 1. Bảng Đối chiếu 14 Mục trong `docs/Yêu cầu bổ sung.docx`

| Mã | Yêu cầu từ `Yêu cầu bổ sung.docx` | Tiêu chí Nghiệm thu | Trạng thái / Ghi chú |
| :--- | :--- | :--- | :--- |
| **BS-01** | Đóng gói code yêu cầu mới thành file zip, quay về `main` bổ sung gọn, hạn chế sửa code cũ, không push `main` | Zip toàn vẹn; nhánh mới tách sạch từ `origin/main` | **ĐÃ XONG** (`edusense_upgrade_vs_origin_main.zip`, nhánh `feature/yc-upgrade-clean`) |
| **BS-02** | Admin thống kê lượng token người dùng bị lệch so với thực tế → tính chi phí sai | `ai_usage_logs` ghi đúng `prompt_tokens`, `completion_tokens`, `total_tokens`, `model_name`, `estimated_cost` thực từ provider (Ollama = `$0`) | **Đã tìm ra 4 nguyên nhân gốc** (gắn `T-H03`, `T-H04`) |
| **BS-03** | Bỏ phần **Lịch thi** trong tab chi tiết môn học (`image1.png`) | Tab `Lịch thi` không còn trên `CourseDetailPage.vue`; giữ nguyên trang `/exams` riêng | **ĐÃ CHỐT (QĐ #3)** — đưa vào `T-H11` |
| **BS-04** | Bỏ 2 nút **Thêm CLO** và **Tải Đề cương** trên banner cảnh báo thiếu CLO (`image1.png`) + bỏ luôn link **Bổ sung CLO** ở banner Trang Chương (`image4.png`) | Cả 2 banner chỉ hiện text cảnh báo, không lặp nút | **ĐÃ CHỐT (QĐ #5)** — đưa vào `T-H11`, `T-M04` |
| **BS-05** | Đồng bộ số đếm bài tập hiển thị trên tab `Bài tập` (`image2.png`) | Badge trên tab `Bài tập` hiện đúng tổng số bài tập thực có (vd `6` thay vì `0`) | Đưa vào `T-H11` |
| **BS-06** | Xóa nút `Sinh đề luyện tập AI`; đổi `Bài thi Giữa kỳ` → **`Bài ôn tập`** (bỏ điều kiện mở khóa, chứa đề sinh từ *Luyện đề & Kiểm tra AI*); đổi `Bài thi Cuối kỳ` → **`Bài tập tổng kết`** (mở khi tóm tắt xong **toàn bộ các chương cho đến chương cuối** + làm xong **bài tập chương cuối**) | Đúng tên, đúng nguồn dữ liệu, đúng điều kiện mở khóa cả FE & BE + hiện Modal gợi ý 1 lần | **ĐÃ CHỐT (QĐ #1)** — đưa vào `T-H09`, `T-H11` |
| **BS-07** | Bỏ triệt để tính năng **Đồ án môn học**, rà soát FE + BE, xóa file backend & tạo migration `DROP TABLE` an toàn (`image2.png`) | Không còn UI/route/menu/API/code/bảng DB Đồ án; Progress/Calendar/Dashboard/Reminder chạy không lỗi | **ĐÃ CHỐT (QĐ #2)** — đưa vào `T-H06` |
| **BS-08** | Click thông báo đã chấm xong bị 404; rà soát **toàn bộ** thông báo dẫn đúng trang tương ứng; `payment_review` trỏ tạm `/admin/stats` | Mọi thông báo click đều vào đúng trang, 0 trang 404 | **ĐÃ CHỐT (QĐ #4)** — đưa vào `T-H05` |
| **BS-09** | **Kho tài liệu** (`/documents`) chỉ chứa tài liệu môn học đã tạo, **bỏ tính năng tải lên** tại đây (`image3.png`) | `/documents` chỉ còn tìm kiếm, lọc, xem, quản lý tài liệu theo môn; không có dropzone upload | Đưa vào `T-M05` |
| **BS-10** | Trên trang Chương (`image4.png`): khi bấm **`Làm bài ngay`**, hệ thống ghi nhận đã dùng bài tập đó và đổi nút thành **`Tạo bài tập mới`** | Chưa có bài → `Tạo bài tập`; vừa tạo → `Làm bài ngay`; đã bấm làm bài / có attempt → `Tạo bài tập mới` | Đưa vào `T-M04` (đồng bộ với YC 11 không khóa cứng) |
| **BS-11** | Nhấn phím `Tab` chỉ nhảy sang ô text tiếp theo, không dừng ở nút ẩn/hiện mật khẩu | Các nút mắt ẩn/hiện mật khẩu có `tabindex="-1"` | Đưa vào `T-L01` |
| **BS-12** | Đổi font chữ hệ thống sang **`Inter`**, tinh chỉnh khoảng cách chữ/dòng/khoảng trắng hợp lý & co giãn theo kích thước màn hình | Font `Inter` (hỗ trợ đầy đủ tiếng Việt), typography fluid theo viewport (mobile/laptop/desktop) | **ĐÃ CHỐT (QĐ #6)** — đưa vào `T-L02` |
| **BS-13** | **Tổng quan kiến thức** ngắn gọn lại giống NotebookLM (`image5.png`) | 1 đoạn cô đọng (4–6 câu, in đậm ý chính) thay vì văn bản dài nhiều chương | Đưa vào `T-M06` |
| **BS-14** | (13) Thẻ chương (`image6.png`): nhãn `Đã tóm tắt` cố định góc trên sát phải, không đè chữ, **chỉ hiện tên chương không có mô tả ngắn bên dưới**. (14) Làm nhạt màu nền **riêng các ô tóm tắt/thẻ khái niệm tím** trong `image7.png`, **giữ nguyên màu nền toàn trang** | Thẻ chương gọn 1 tiêu đề + badge góc trên phải; ô nội dung & thẻ khái niệm dịu hơn, nền toàn trang giữ nguyên | **ĐÃ CHỐT (QĐ #6)** — đưa vào `T-M06`, `T-L02` |
| **BS-15** | **Giữ logic phân chương & tóm tắt của `origin/main`** (giáo trình tự tách chương theo mục lục; bài giảng 1 file = 1 chương; đề cương trích CLO không ghi đè chương; thiếu đề cương chạy `content_driven`) | Bảo toàn 4 quy tắc phân chương `origin/main` lúc upload (tạo khung `Chưa tóm tắt`), chỉ gọi AI tóm tắt chi tiết khi người dùng bấm | **ĐÃ CHỐT (QĐ #8 — Phương án A)** — đưa vào `T-H08` |

---

## 2. Kết quả Rà soát Toàn bộ Thông báo Backend vs Vue Router (Báo cáo riêng cho BS-08)

| # | Loại thông báo (`notification_type`) | Nguồn phát sinh | `target_url` hiện tại trên `main` | Trang đích trên Frontend? | Kết luận & Hành động |
| :-: | :--- | :--- | :--- | :---: | :--- |
| 1 | `practice_graded` | [grading_service.py:396](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L396) | `/practice/{attempt_id}` | **KHÔNG (404)** | **LỖI:** Route thật là `/practice/:bankId/attempt?attempt_id={attempt_id}` → sửa `target_url` + thêm route redirect dự phòng cho thông báo cũ. |
| 2 | `practice_grading_failed` | [grading_service.py:419](file:///d:/capcap/EduSence/backend/app/services/grading_service.py#L419) | `/practice/{attempt_id}` | **KHÔNG (404)** | **LỖI:** Sửa giống `practice_graded`. |
| 3 | `exam_reminder` | [reminder_tasks.py:293](file:///d:/capcap/EduSence/backend/app/worker/tasks/reminder_tasks.py#L293) | `/exams/{exam.id}` | **KHÔNG (404)** | **LỖI:** Chỉ có `/exams`, chưa có `/exams/:id` → đổi thành `/exams`. |
| 4 | `payment_review` (Admin) | [payment_repo.py:855](file:///d:/capcap/EduSence/backend/app/repositories/payment_repo.py#L855) | `/admin/payments` | **CHƯA CÓ TRANG (404)** | **ĐÃ CHỐT (QĐ #4):** Đổi `target_url` sang `/admin/stats`. |
| 5 | `deadline_reminder` | [reminder_tasks.py:171](file:///d:/capcap/EduSence/backend/app/worker/tasks/reminder_tasks.py#L171) | `/assignments/{id}` | **KHÔNG (404)** | Thuộc tính năng Đồ án đang bỏ ở `BS-07` → tắt cron này. |
| 6 | `assignment_ai_graded` | [assignment_service.py:764](file:///d:/capcap/EduSence/backend/app/services/assignment_service.py#L764) | `/assignments` | Sẽ bỏ ở `BS-07` | Tắt cùng `BS-07`. |
| 7 | `quota_warning` | [notification_service.py:250](file:///d:/capcap/EduSence/backend/app/services/notification_service.py#L250) | `/settings` | **CÓ** | Đã đúng; nên nâng lên `/settings?tab=usage` khi có tab Usage YC 3. |
| 8 | `system` (Hết hạn Pro) | [downgrade_task.py:120](file:///d:/capcap/EduSence/backend/app/worker/tasks/downgrade_task.py#L120) | `None` (không link) | Có `/pricing` | Bổ sung `target_url="/pricing"`. |
| 9 | `system` (Tổng hợp đề chuẩn) | [question_tasks.py:195](file:///d:/capcap/EduSence/backend/app/worker/tasks/question_tasks.py#L195) | `None` (không link) | Có `/courses/:id` | Bổ sung `target_url=f"/courses/{course_id}?tab=practice"`. |
| 10 | `notebooklm_session_expired` (Admin) | [chat_service.py:771](file:///d:/capcap/EduSence/backend/app/services/chat_service.py#L771) | `None` (không link) | Có `/admin/stats` | Bổ sung `target_url="/admin/stats"`. |

---

## 3. Danh sách Task Chi tiết Theo Mức độ Ưu tiên

Ký hiệu mức độ chạm code gốc `origin/main`:
- 🟢 **Thêm mới (0 chạm `main`)**
- 🟡 **Sửa rất ít (`main` chỉ móc 5–30 dòng)**
- 🟠 **Sửa vừa (phải cập nhật logic lõi đang chạy trên `main`)**

---

### MỨC ĐỘ CAO (HIGH — Bảo mật, Chặn Crash, Sửa Lỗi Lõi, Nền tảng YC & Yêu cầu Bổ sung Trọng tâm)

#### `T-H01` — Migration DB Gộp Sạch (`0015`) & Cấu hình Biến Môi trường + Bảo mật Cơ sở
- **Nguồn:** YC 1–13, Audit `#6`, `#13`, `#15`, `#23`, `#32`, `#36`, `#44`
- **Phụ thuộc:** Không (nền tảng cho toàn bộ task sau)
- **Mức chạm code `main`:** 🟡 Rất ít
- **File thêm mới:** `backend/migrations/versions/0015_edusense_yc1_13_upgrade.py` (gộp gọn từ `0015`+`0017`, bỏ hoàn toàn `0016`/`0018` thừa; có `downgrade()` an toàn, `DROP INDEX → ALTER vector(384) USING NULL → CREATE INDEX`, thêm `course_clos`, `chapter_clo_mappings`, `batch_job_checkpoints`, `user_weakness_profiles` + partial unique index, `final_exam_prompted_at`, `accepted_synonyms`, `clo_ids`, `confidence_*`, `provider_used`, `fallback_reason`).
- **File gốc móc nối:** `.env.example`, `docker-compose.yml` (thêm `MAX_OUTPUT_TOKENS_*`, `OLLAMA_*`), `backend/Dockerfile` (`fonts-dejavu-core`, `libgomp1`), `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/main.py` (`expose_headers=["Content-Disposition"]`), `backend/app/core/errors.py` (handler HTTP 202 `AllAIProvidersUnavailableError` + HTTP 503 `TokenBudgetUnavailableError`), `backend/app/repositories/chunk_repo.py` (**thêm `DocumentChunk.embedding.is_not(None)` chặn crash 500 `#6`**), `frontend/src/lib/renderAIMarkdown.ts` (**6 dòng chặn XSS `javascript:`/`data:` `#13`**).
- **Cách kiểm chứng:** `alembic upgrade head` → `alembic downgrade -1` → `alembic upgrade head`; test unit `aiMarkdown.test.ts` chặn `[x](javascript:alert(1))`; test `chunk_repo` với embedding `NULL`.
- **Rủi ro:** DB Docker hiện có trên máy có thể đang ở bản `0018` từ nhánh cũ → cần kiểm tra `alembic_version` trước khi chạy migration (không xóa volume DB nếu chưa có xác nhận).

#### `T-H02` — Tầng Dense Embedding 384d (`intfloat/multilingual-e5-small`) & Startup Check Thực
- **Nguồn:** YC 6, 7, Audit `#23`
- **Phụ thuộc:** `T-H01`
- **Mức chạm code `main`:** 🟡 Rất ít
- **File thêm mới:** Không (hoặc helper tách gọn `dense_embedding_loader.py` giữ `embedding_adapter.py` gọn).
- **File gốc móc nối:** `backend/app/providers/embedding_adapter.py` (hỗ trợ `local_dense` + `fastembed` 384d, tự gắn `"query: "`/`"passage: "`, khóa `threading.Lock()` tránh race condition cold-start, hàm `verify_db_vector_dimension` kiểm tra cả `model_dim == db_dim`), `backend/app/core/lifespan.py` (gọi startup check), `backend/app/worker/tasks/document_tasks.py` (`reembed_missing_vectors_task`).
- **Cách kiểm chứng:** Unit test E5 prefix + thread-safety cold-start + startup fail-fast khi lệch chiều + 10 cặp câu tiếng Việt.
- **Rủi ro:** Tải model ONNX lần đầu cần volume cache `fastembed_cache`.

#### `T-H03` — Sửa Lệch Thống kê Token & Chi phí Admin + Ngân sách Token 2 Cấp Fail-Closed (`BS-02` + `YC 3`)
- **Nguồn:** `BS-02` (Admin lệch token/chi phí), YC 3, Audit `#4`, `#5`, `#21`, `#37`, `#39`
- **Phụ thuộc:** `T-H01`
- **Mức chạm code `main`:** 🟡 Ít
- **File thêm mới:** `backend/app/services/token_budget_service.py` (`tiktoken`, ngân sách 2 cấp fail-closed khi Redis sập, `reconcile_actual_tokens` chống tính đúp, cache có `user_id`/`course_id`, bộ tiền lọc `prefilter_document_pages`), `backend/app/services/usage_service.py`, `backend/app/api/v1/usage.py`.
- **File gốc móc nối:**
  - `backend/app/providers/usage_logger.py` & `ai_usage_repo.py`: **Sửa nguyên nhân gốc của `BS-02`**: luôn ưu tiên token thật từ provider (`captured_usage`) thay vì ước lượng `.split()`, tính `effective_model_name` *trước* `calculate_cost()` (Ollama = `$0.00`), tự đồng bộ `total_tokens = prompt_tokens + completion_tokens` để không bao giờ bị nuốt/rớt bản ghi `ValueError`, bỏ cộng đúp Redis.
  - Móc kiểm tra ngân sách token + truyền `max_output_tokens` + xóa `.split()`/`[:60]` qua 1 helper chung cho mọi service gọi AI (Chat, Summary, Course Summary, Question Gen, Grading, CLO, Study Plan) và các Celery worker.
- **Cách kiểm chứng:** So sánh tổng `prompt_tokens`/`completion_tokens`/`estimated_cost` giữa `GET /api/v1/usage/summary` (user) và `GET /api/v1/admin/ai/analytics` + `/top-users` (admin) khớp 100% với usage trả về từ mock provider (DeepSeek, Gemini, Ollama `$0`); test Redis down trả 503 fail-closed.
- **Rủi ro:** Cần đảm bảo mọi lời gọi structured/text của DeepSeek/Gemini/Ollama đều ghi `record_last_llm_usage`.

#### `T-H04` — Kiến trúc AI Failover 3 Tầng, Local Ollama & Circuit Breaker Dùng Chung (`YC 12, 13`)
- **Nguồn:** YC 12, 13, Audit `#3`, `#15`, `#16`, `#24`, `#42`
- **Phụ thuộc:** `T-H03`
- **Mức chạm code `main`:** 🟡 Ít (tách logic điều phối ra file mới để ít đụng `gemini_adapter.py`)
- **File thêm mới:** `backend/app/providers/ollama_adapter.py` (timeout 60–90s, rút gọn prompt luôn giữ `</untrusted_student_context>` & `<user_query>` `#24`, Redis semaphore giới hạn 1–2 request toàn cụm `#3`), `backend/app/providers/failover_orchestrator.py` (điều phối DeepSeek → Gemini → Ollama → Tier 4).
- **File gốc móc nối:** `backend/app/providers/circuit_breaker.py` (khóa probe đơn `HALF_OPEN` + đồng bộ Redis `#16`), `backend/app/providers/gemini_adapter.py` (cache singleton `_ollama_adapter`/`_deepseek_adapter`, đặt `HttpOptions.timeout`, xóa dòng log raw LLM output `#15`, móc sang `failover_orchestrator`), `backend/app/providers/deepseek_adapter.py` (tận dụng shared HTTP client).
- **Cách kiểm chứng:** Test failover 3 tầng, test 10 request đồng thời vào Ollama chỉ chạy tối đa 2 (không tạo mới adapter), test 5 request đồng thời lúc `HALF_OPEN` chỉ 1 probe lọt qua, test vượt token budget đẩy thẳng Ollama với `fallback_reason="budget_exceeded"`.
- **Rủi ro:** Đụng `gemini_adapter.py` dễ làm vỡ mock test cũ → giữ nguyên chữ ký hàm public (`agenerate_text`, `agenerate_structured`, `agenerate_chat`).

#### `T-H05` — Sửa Lỗi 404 Thông báo & Rà soát Toàn bộ `target_url` (`BS-08`) `[Song song]`
- **Nguồn:** `BS-08` (mục 7)
- **Phụ thuộc:** `T-H01` (độc lập với các task AI)
- **Mức chạm code `main`:** 🟡 Rất ít
- **File gốc móc nối:**
  - `backend/app/services/grading_service.py`: truyền `bank_id` vào `_send_graded_notification` & `_send_failed_notification` để ghi `target_url=f"/practice/{bank_id}/attempt?attempt_id={attempt_id}"`.
  - `backend/app/worker/tasks/reminder_tasks.py`: sửa `exam_reminder` từ `/exams/{exam.id}` → `/exams`.
  - `backend/app/worker/tasks/downgrade_task.py` (`target_url="/pricing"`), `question_tasks.py` (`target_url=f"/courses/{course_id}?tab=practice"`), `chat_service.py` (`target_url="/admin/stats"`), `notification_service.py` (`/settings?tab=usage`), `payment_repo.py` (theo chốt **Câu hỏi #4**).
  - `frontend/src/router/index.ts` & `frontend/src/features/notifications/NotificationsPage.vue`: thêm route tương thích ngược `/practice/:attemptId` (gọi `getAttempt(attemptId)` lấy `bank_id` rồi redirect sang `/practice/:bankId/attempt?attempt_id=:attemptId`) để **cả các thông báo cũ đang lưu trong DB cũng không bị 404**!
- **Cách kiểm chứng:** Click tất cả loại thông báo (mới & cũ `/practice/<uuid>`) → mở đúng trang bài tập đã chấm / trang tương ứng, 0 lần 404.
- **Rủi ro:** Rất thấp.

#### `T-H06` — Xóa Triệt để & An toàn Tính năng Đồ án Môn học + Migration `DROP TABLE` (`BS-07`, QĐ #2) `[Song song]`
- **Nguồn:** `BS-07` (mục 6), QĐ #2 (đã có sự đồng ý chính thức của người dùng cho thao tác `DROP TABLE` theo `AGENTS.md` §6), Audit `#28`
- **Phụ thuộc:** `T-H01`
- **Mức chạm code `main`:** 🟠 Vừa (gỡ sạch phụ thuộc ở 18 file BE + 12 file FE)
- **Phạm vi xóa & cập nhật an toàn (không có FK ngoài nào trỏ vào `assignments` ngoại trừ `assignment_files`):**
  - **Database Migration (`0016_drop_assignments_tables.py` hoặc gộp trong `0015`):** `DROP TABLE IF EXISTS assignment_files;` → `DROP TABLE IF EXISTS assignments;` kèm `downgrade()` khôi phục đầy đủ cấu trúc bảng + index + constraint. Giữ giá trị `'assignments'` trong `ck_notifications_category` để không phá vỡ thông báo lịch sử cũ trong DB.
  - **Backend — Xóa file:** `backend/app/api/v1/assignments.py`, `backend/app/services/assignment_service.py`, `backend/app/repositories/assignment_repo.py`, `backend/app/worker/tasks/assignment_tasks.py`, và các file test riêng của assignments.
  - **Backend — Gỡ liên kết an toàn:** `main.py` (bỏ `assignments.router`), `celery_app.py` & `worker/tasks/__init__.py` (bỏ task/cron nhắc hạn đồ án), `reminder_tasks.py` (bỏ job `send_assignment_deadline_reminders`), `progress_service.py` & `progress_repo.py` (tính tiến độ dựa trên `study_items` / chương học, không truy vấn bảng `assignments`, giữ `assignments_total=0, assignments_completed=0` nếu cần tương thích schema), `calendar_service.py` & `api/v1/calendar.py` (bỏ nguồn event `assignment`), `plan_tasks.py` & `question_tasks.py` (gỡ import/truy vấn `Assignment`).
  - **Frontend — Xóa & gỡ liên kết:** Xóa `frontend/src/features/assignments/`, `frontend/src/api/assignments.ts`, `frontend/src/types/assignments.ts`; gỡ route `/assignments` (`router/index.ts`), menu Đồ án (`LearnerLayout.vue`), section `Việc cần làm (Nhiệm vụ & Bài tập học phần)` (`CourseDetailPage.vue`), filter/widget Đồ án (`CalendarPage.vue`, `DashboardPage.vue`, `SettingsPage.vue`, `breadcrumbUtils.ts`, `mocks/data.ts`, `mocks/handlers.ts`).
- **Cách kiểm chứng:** `alembic upgrade head` & `alembic downgrade -1`; `vue-tsc`, `vite build`; kiểm tra Trang chủ, Khóa học, Chi tiết môn, Lịch học, Lộ trình học, Cài đặt — 0 lỗi 404/500/ImportError, không còn dấu vết "Đồ án"/"Bài tập lớn".
- **Rủi ro:** `progress_service.py` phải xử lý đúng trường hợp `study_items_total == 0` để không chia cho 0 sau khi bỏ `assignments`.

#### `T-H07` — Sửa Lỗi Chat Mất Tin #51+, Grounding Dense Embedding, Chấm 3 Tầng & Confidence (`YC 6, 7, 8`)
- **Nguồn:** YC 6, 7, 8, Audit `#7`, `#14`, `#17`, `#18`, `#19`, `#20`, `#25`, `#47`
- **Phụ thuộc:** `T-H02`, `T-H04`
- **Mức chạm code `main`:** 🟡 Ít (tách helper mới)
- **File thêm mới:** `backend/app/services/confidence_service.py` (`decision == "caution" → level = "low"`, tính confidence thực cho cả 4 luồng), `backend/app/services/semantic_grading_helper.py` (Tầng 1 từ đồng nghĩa + Tầng 2 cosine có chặn phủ định tiếng Việt có dấu & **không dấu** `#19` + `pending_regrade`).
- **File gốc móc nối:**
  - `backend/app/repositories/chat_repo.py`: sửa `ORDER BY created_at DESC LIMIT` rồi đảo ngược (`#17`).
  - `backend/app/services/grounding_checker.py`: thay `compute_ngram_overlap` bằng Dense Embedding, siết Pattern C không bắt nhầm `[mid]`/`[CLO1]` (`#20`).
  - `backend/app/providers/chat_provider.py` & `response_normalizer.py`: cổng `< 0.35` abstain, `0.35–0.49` ghép cảnh báo *sau* `GroundingChecker` (`#18`), `asyncio.to_thread` cho fallback matching (`#23`).
  - `backend/app/services/chat_service.py`: thêm `PromptSanitizer` cho General Chat (`#14`), đặt chỗ quota sau cổng `< 0.35` (`#25`), Tier 4 trả đoạn trích Vector DB + citations.
  - `backend/app/services/grading_service.py`, `practice_service.py`, `practice_tasks.py`, `idempotency.py`: nối `semantic_grading_helper`, khóa `user_id` trong `_build_question_rationale` (`#7`), sửa trừ đúp quota + bật stale-grading recovery (`#25`), cho `"pending_regrade"` giải phóng lock ở `idempotency.py` (`#47`).
- **Cách kiểm chứng:** Test chat >50 tin gửi đúng tin #51, test phủ định không dấu đẩy lên Tầng 3, test `[mid]` không bị báo hallucinated, test RAG `< 0.35` không gọi LLM & không trừ quota, test `0.35–0.49` trả `confidence_level="low"`, test Tier 4 `pending_regrade` + regrade.
- **Rủi ro:** 3 test cũ (`test_grounding_checker.py`, `test_short_answer_grading.py`, `test_jev_grading.py`) cần cập nhật đồng bộ ngay trong task này.

#### `T-H08` — Tóm tắt Theo Tiến độ, Chỉnh sửa Trực tiếp, Map-Reduce Checkpoint, CLO & Bảo toàn Logic Phân chương `origin/main` (`YC 1, 2, 4, 5` + `BS-15`)
- **Nguồn:** YC 1, 2, 4, 5, QĐ #8 (`BS-15`), Audit `#1`, `#2`, `#14`, `#26`, `#30`, `#38`, `#39`, `#40`
- **Phụ thuộc:** `T-H02`, `T-H03`, `T-H04`, `T-H07` (QĐ #8 Phương án A đã chốt)
- **Mức chạm code `main`:** 🟡 Ít (bỏ `CourseSummarySession`, giữ nguyên 4 quy tắc phân chương gốc trong `chapter_service.py`)
- **Bảo toàn 100% logic phân chương của `origin/main` (`chapter_service.py`) + Thời điểm tóm tắt theo Phương án A (QĐ #8):**
  1. File `textbook` (giáo trình) → AI đọc mục lục/heading (`_extract_textbook_toc`, fallback regex) tách thành nhiều chương (`source_mode="textbook_toc"`, kèm `start_page..end_page`, `start_chunk_index..end_chunk_index`).
  2. File `lecture` (bài giảng từng buổi) → 1 file = 1 chương độc lập (`source_mode="lecture_1to1"`).
  3. File `syllabus` (đề cương) → trích CLO, đặt `has_syllabus=True`, `reference_mode="syllabus"`, không xóa chương đã có.
  4. Không có `syllabus` → chạy `reference_mode="content_driven"` tổng hợp trực tiếp từ bài giảng/giáo trình.
  5. **Phương án A (chốt):** Lúc upload chỉ chạy 4 quy tắc trên để **dựng sẵn khung danh sách chương ở trạng thái `Chưa tóm tắt` (`status="pending"`, 0 token tóm tắt nội dung)** — tắt cơ chế tự gọi AI tóm tắt hàng loạt trong `document_tasks.py`. Sinh viên học chương nào mới bấm **"Tóm tắt"** chương đó (`chapter_current`, `chapter_cluster`, hoặc `document_outline`).
- **File thêm mới:** `backend/app/repositories/clo_repo.py`, `backend/app/services/clo_service.py` (sanitize CLO chống prompt injection `#14`, không nuốt `QuotaError` `#39`), `backend/app/api/v1/clos.py`, `backend/app/repositories/batch_checkpoint_repo.py` (commit từng lô `#1`), `backend/app/services/batch_summary_service.py`.
- **File gốc móc nối:**
  - `backend/app/worker/tasks/document_tasks.py`: giữ nguyên gọi phân chương/trích CLO lúc upload, **chỉ bỏ bước tự động gọi AI tóm tắt chi tiết hàng loạt** để các chương khởi tạo ở `Chưa tóm tắt` (Phương án A).
  - `backend/app/worker/tasks/summary_tasks.py`: nối `BatchSummaryService` vào tóm tắt tài liệu lớn (`#1`) và sửa `status="queued"` chống crash retry (`#2`).
  - `backend/app/services/document_service.py` & `extraction_service.py` & `chunking_service.py`: kiểm tra 50MB + 500 trang *trước khi* lưu MinIO (`#26`), đọc `MAX_DOCUMENT_PAGES`, xử lý `scan_warning`, nối `prefilter_document_pages`.
  - `backend/app/services/summary_service.py`, `course_summary_service.py`, `chapter_service.py`, `api/v1/summaries.py`, `api/v1/courses.py`: 3 chế độ (`chapter_current`, `chapter_cluster`, `document_outline`), bỏ `full_document`, `PATCH` sửa trực tiếp + cập nhật `is_edited=True`, cảnh báo 409 khi tóm tắt lại chương đã sửa tay, truyền đúng `has_summary` (`#30`), chuyển lock Redis khỏi router sang service (`#38`), log confidence thực (`#18`), thêm `POST /courses/{id}/final-exam-prompt/ack`.
- **Cách kiểm chứng:** Upload chỉ giáo trình → tự tách khung chương theo mục lục ở trạng thái `Chưa tóm tắt` (0 token tóm tắt chi tiết); upload nhiều slide → 1 file = 1 khung chương `Chưa tóm tắt`; bấm "Tóm tắt" chương → đổi sang `Đã tóm tắt`; sửa inline chương → `chapter_cluster` & sinh đề đọc bản đã sửa; bấm tóm tắt lại gặp 409 nếu chưa `confirm_overwrite=True`; Map-Reduce fail ở lô `k` retry tiếp từ lô `k`; upload PDF >500 trang bị chặn trước khi lưu MinIO.
- **Rủi ro:** Không mang mã `CourseSummarySession` nên `course_summary_service.py` giữ gọn ~700–850 dòng thay vì 2.315 dòng.

#### `T-H09` — Sinh bài tập Không khóa cứng, Lọc trùng Embedding, Khóa Chéo Tenant & Điều kiện "Bài tập tổng kết" (`YC 11` + `BS-06`, QĐ #1 & #7)
- **Nguồn:** YC 11, `BS-06`, QĐ #1 & #7, Audit `#7`, `#8`, `#21`, `#22`, `#41`, `#46`
- **Phụ thuộc:** `T-H07`, `T-H08`
- **Mức chạm code `main`:** 🟡 Ít
- **File gốc móc nối:**
  - `backend/app/repositories/question_repo.py`: dùng `Vector(settings.embedding_dimension)`, khóa `user_id` trong `query_global_pool` (QĐ #7 / Audit `#7`), bật `hnsw.iterative_scan` hoặc lọc cosine theo môn (`#41`).
  - `backend/app/services/question_generation_service.py` & `api/v1/question_banks.py`: đổi mặc định `allow_duplicate=True` (**không xóa đề cũ & lịch sử điểm `#8`**), bỏ qua pool nếu chương `is_edited=True` (`#22`), lọc trùng `>= 0.88` không nhân bản câu cũ mất CLO/synonyms (`#22`), trần tối đa số câu/request (`<= 30`, `#21`), hỗ trợ chế độ `weakness_70_30` (70% yếu + 30% củng cố), ghi confidence + token thật.
  - `backend/app/services/practice_service.py`: **Gỡ hoàn toàn điều kiện khóa cho `midterm` ("Bài ôn tập")**; đổi điều kiện mở khóa `final` ("Bài tập tổng kết") đúng theo QĐ #1: **bắt buộc tóm tắt xong TOÀN BỘ các chương (`completed_chapters == total_chapters > 0`, từ chương 1 đến chương cuối) VÀ đã hoàn thành bài tập chương cuối cùng** (có ít nhất 1 lượt làm ở trạng thái `graded`/`submitted`/`pending_regrade`).
- **Cách kiểm chứng:** Sinh 3 đề liên tiếp cùng 1 chương → giữ nguyên đủ 3 đề + lịch sử điểm cũ, câu hỏi mới không trùng `>= 0.88`; `midterm`/`custom` mở ngay không bị 403; `final` chỉ mở và hiện Modal gợi ý 1 lần khi đã tóm tắt đủ 100% các chương + làm xong bài tập chương cuối.

#### `T-H10` — Xuất PDF & DOCX Chuẩn Tiếng Việt, Công thức & Bảng (`YC 10`) `[Song song]`
- **Nguồn:** YC 10, Audit `#10`, `#27`, `#42`
- **Phụ thuộc:** `T-H01`
- **Mức chạm code `main`:** 🟡 Rất ít
- **File thêm mới:** `backend/app/services/export_service.py` (hỗ trợ **cả PDF và DOCX**, gọi `pdfmetrics.registerFontFamily("EduSenseUnicode", ...)` sửa lỗi chữ đậm `<b>`, bù cột + `colWidths` cho bảng PDF, dùng `_append_docx_rich` cho mọi mục, xóa ký tự điều khiển XML `[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]`, chạy qua `asyncio.to_thread`, gấp dấu tên file UTF-8).
- **File gốc móc nối:** `backend/app/api/v1/question_banks.py` (`GET /question-banks/{id}/export?format=pdf|docx&mode=questions_only|with_answers` — **mở cả `pdf` và `docx`**), `backend/app/api/v1/practice.py` (`GET /practice/attempts/{id}/export?format=pdf|docx` + làm sạch header `Content-Disposition` ở `download_attempt_file` `#27`).
- **Cách kiểm chứng:** Test xuất cả 2 định dạng PDF & DOCX cho đủ 2 chế độ + bản xem lại bài làm chứa tiếng Việt, công thức toán, bảng thiếu cột, và ký tự `\x0c` → mở file sạch đẹp không lỗi 500; test IDOR khác user trả 404.

#### `T-H11` — Cải tổ Trang Chi tiết Môn học Theo Đúng UI/UX Mục 3 & `BS-03, BS-04, BS-05, BS-06` (Tách Component Mới)
- **Nguồn:** Mục 3.1–3.3, `BS-03`, `BS-04`, `BS-05`, `BS-06`, Audit `#11`, `#12`, `#30`, `#45`
- **Phụ thuộc:** `T-H06`, `T-H08`, `T-H09`
- **Mức chạm code `main`:** 🟡 Ít trên `CourseDetailPage.vue` (tách phần lớn UI mới sang 3 component độc lập!)
- **File thêm mới (Frontend):**
  - `frontend/src/features/courses/components/InlineSummaryEditor.vue` (YC 1 + xác nhận ghi đè YC 4).
  - `frontend/src/features/courses/components/CourseCLOPanel.vue` (YC 5 CRUD + trích xuất Syllabus + badge `[CLOx]`).
  - `frontend/src/features/courses/components/FinalExamPromptModal.vue` (Mục 3.3 gợi ý 1 lần tạo Bài tập tổng kết).
- **File gốc móc nối (`CourseDetailPage.vue`):**
  - `BS-03`: **Bỏ tab `Lịch thi`** trong chi tiết môn học.
  - `BS-04`: **Bỏ 2 nút `Thêm CLO` và `Tải Đề cương`** trên banner cảnh báo thiếu CLO (chỉ giữ nội dung cảnh báo).
  - `BS-05`: **Đồng bộ số đếm trên tab `Bài tập`** = tổng đúng số bài tập AI hiện có (theo chương + bài ôn tập + bài tập tổng kết).
  - `BS-06`: **Xóa nút `Sinh đề luyện tập AI`**; đổi `Bài thi Giữa kỳ` → **`Bài ôn tập`** (không khóa, hiển thị toàn bộ đề sinh từ *Luyện đề & Kiểm tra AI* `custom`/`midterm`); đổi `Bài thi Cuối kỳ` → **`Bài tập tổng kết`** (mở khóa khi đã tóm tắt xong **toàn bộ các chương cho đến chương cuối** & **làm xong bài tập chương cuối** theo QĐ #1); EmptyState dẫn sang 2 điểm vào chuẩn.
  - Sửa bug polling 3s vô tận ở `useCourseDocuments`, sửa nút "Tải về" giả, sửa `"5 câu"` fallback, reset đủ ref khi chuyển môn.
- **Cách kiểm chứng:** Kiểm tra đúng giao diện như ảnh `image1.png` & `image2.png` sau sửa, `vue-tsc` + `vite build` xanh.

---

### MỨC ĐỘ TRUNG BÌNH (MEDIUM — Cá nhân hóa YC 9, Hoàn thiện UI/UX YC & Yêu cầu Bổ sung `BS-09, 10, 13, 14`)

#### `T-M01` — Cá nhân hóa Phần yếu, Suy giảm Theo Lượt, Ôn bù 70/30 & Đẩy lên Đầu Study Plan (`YC 9`)
- **Nguồn:** YC 9, Audit `#9`, `#34`, `#35`, `#36`
- **Phụ thuộc:** `T-H01`, `T-H07`, `T-H09`
- **Mức chạm code `main`:** 🟡 Rất ít
- **File thêm mới:** `backend/app/repositories/weakness_repo.py` (lọc `user_id` đầy đủ), `backend/app/services/weakness_service.py` (suy giảm theo **lượt làm bài** `#35`, gắn yếu `< 60%` & `>= 3` câu, gỡ yếu `>= 75%` có số câu tối thiểu, đẩy lên đầu kế hoạch `status="active"` `#34`).
- **File gốc móc nối:** `backend/app/services/grading_service.py` & `practice_tasks.py` (tự gọi `WeaknessService` sau khi chấm xong `#9`), `backend/app/api/v1/progress.py` (thêm `/weaknesses` & `/weaknesses/{course_id}/sync-study-plan`).
- **Cách kiểm chứng:** Nộp bài `< 60%` (≥3 câu) → tự đánh dấu yếu + đẩy lên đầu Study Plan; làm lại đạt `66%` vẫn giữ yếu; làm lại đạt `>= 75%` tự gỡ nhãn yếu.

#### `T-M02` — Giao diện Làm bài (`PracticeAttemptPage`), Luyện đề (`PracticePage`) & Export PDF/DOCX (`YC 9, 10, 12`)
- **Nguồn:** YC 9, 10, 12, Audit `#29`, `#32`, `#45`
- **Phụ thuộc:** `T-H09`, `T-H10`, `T-M01`
- **Mức chạm code `main`:** 🟡 Ít (tách component mới)
- **File thêm mới (Frontend):**
  - `frontend/src/api/downloadBlob.ts` (có tự refresh JWT khi 401, đọc lỗi chi tiết từ server, trì hoãn `revokeObjectURL`).
  - `frontend/src/features/practice/draftStorage.ts` (khóa theo `attempt.user_id`, tự dọn nháp >7 ngày).
  - `frontend/src/features/practice/components/ExportButtons.vue` (chọn xuất **PDF** hoặc **DOCX**, đủ 2 chế độ + bản xem lại).
  - `frontend/src/features/practice/components/WeaknessRemediationCard.vue` (dùng chung cho Dashboard, Kết quả làm bài & Study Plan — điều hướng sang `/practice?course_id=...&mode=weakness_70_30...`).
- **File gốc móc nối:**
  - `PracticeAttemptPage.vue`: sửa hoàn chỉnh trạng thái `pending_regrade` (`#29` — khóa input, hiện điểm TN/TLN, hiện nút Chấm lại, ẩn nút Nộp bài), hiện badge `[CLOx]` + độ tin cậy, gắn `<ExportButtons>` và `<WeaknessRemediationCard>`.
  - `PracticePage.vue`: hỗ trợ query `?mode=weakness_70_30` & `?preset=final`, gắn `<ExportButtons>`, chặn nhập số thập phân (`#45`), gắn lại tên gọi `"Bài ôn tập"` / `"Bài tập tổng kết"`.
  - `DashboardPage.vue` & `StudyPlansPage.vue`: gắn `<WeaknessRemediationCard>` (đồng bộ phần yếu cho mọi môn, không chỉ môn đầu tiên `#45`).
- **Cách kiểm chứng:** Unit test `draftStorage.test.ts`; test nộp bài rơi vào `pending_regrade`; test tải PDF/DOCX khi token vừa hết hạn.

#### `T-M03` — Giao diện Chat Độ tin cậy, Cảnh báo Vùng Thấp & Tier 4 Degraded (`YC 8, 12`) `[Song song]`
- **Nguồn:** YC 8, 12, Audit `#31`, `#45`
- **Phụ thuộc:** `T-H07`
- **Mức chạm code `main`:** 🟡 Rất ít
- **File gốc móc nối:** `frontend/src/types/chat.ts`, `frontend/src/features/chat/ChatPage.vue` (badge xanh/vàng/đỏ, banner cảnh báo đỏ nổi bật khi `gate_decision === 'caution'`, render degraded message bằng `<FormattedMessage>` và **giữ nguyên `CitationChipsSection`** `#31`).
- **Cách kiểm chứng:** Kiểm tra trực quan 3 mức độ tin cậy + RAG abstain + Tier 4 degraded có trích dẫn.

#### `T-M04` — Trang Chi tiết Chương: Nút `Làm bài ngay` → `Tạo bài tập mới` & Inline Editor (`BS-10` + `YC 1, 11`) `[Song song]`
- **Nguồn:** `BS-10` (mục 9, `image4.png`), YC 1, YC 11, Mục 3.1, Audit `#30`
- **Phụ thuộc:** `T-H08`, `T-H09`, `T-H11`
- **Mức chạm code `main`:** 🟡 Ít
- **File thêm mới:** `frontend/src/features/courses/ChapterQuizConfigModal.vue`, `frontend/src/features/courses/chapterQuizHelpers.ts`.
- **File gốc móc nối:** `frontend/src/features/courses/ChapterDetailPage.vue`:
  - `BS-04` (QĐ #5): **Bỏ luôn link `Bổ sung CLO`** trên banner cảnh báo thiếu CLO ở trang Chi tiết Chương (chỉ giữ thông điệp cảnh báo).
  - Gắn `<InlineSummaryEditor>` (Lưu/Hủy + cảnh báo ghi đè khi tóm tắt lại).
  - Logic nút bài tập đúng theo `BS-10` & Mục 3.1:
    1. Chương chưa tóm tắt xong (`status !== 'completed'`) → **ẩn hoàn toàn**.
    2. Đã tóm tắt xong, chưa có bài tập → hiện **`Tạo bài tập`**.
    3. Vừa tạo bài tập xong (chưa bấm làm) → hiện **`Làm bài ngay`**.
    4. Khi người dùng click **`Làm bài ngay`** → hệ thống ghi nhận (tạo attempt / đánh dấu đã bắt đầu) và khi quay lại (hoặc đã có attempt cho bài đó) nút chuyển sang **`Tạo bài tập mới`** để tạo đề tiếp không giới hạn!
- **Cách kiểm chứng:** Unit test `chapterQuizHelpers.test.ts` phủ đủ 4 trạng thái chuyển nút; kiểm tra thủ công flow Tạo → Làm bài ngay → Quay lại thấy `Tạo bài tập mới`.

#### `T-M05` — Kho Tài liệu Chỉ Xem/Quản lý — Bỏ Tính năng Tải lên (`BS-09`) `[Song song]`
- **Nguồn:** `BS-09` (mục 8, `image3.png`)
- **Phụ thuộc:** Không
- **Mức chạm code `main`:** 🟡 Rất ít
- **File gốc móc nối:** `frontend/src/features/documents/DocumentsPage.vue` (xóa khối chọn "Phân loại tài liệu khi tải lên" và khung kéo-thả upload; giữ nguyên thanh tìm kiếm, bộ lọc theo môn/loại/trạng thái/định dạng, danh sách tài liệu gom nhóm theo môn học và nút `Vào khóa học >` để tải tài liệu trong từng môn).
- **Cách kiểm chứng:** Mở `/documents` → không còn khu vực tải file lên, lọc/tìm kiếm/xem tài liệu hoạt động bình thường.

#### `T-M06` — Cải tổ Bố cục Tab Tóm tắt Môn học (`YC 4` 3 Chế độ Phạm vi + CLO Lên Trên), Rút gọn Tổng quan NotebookLM (`BS-13`) & Làm Gọn Thẻ Chương (`BS-14` mục 13) `[Song song]`
- **Nguồn:** YC 4 (3 chế độ phạm vi), `BS-13` (mục 12, `image5.png`), `BS-14` (mục 13, `image6.png`), Audit `#40`
- **Phụ thuộc:** `T-H08`, `T-H11`
- **Mức chạm code `main`:** 🟡 Ít (tập trung ở `CourseDetailPage.vue` tab Tóm tắt + `course_summary_service.py`)
- **File gốc móc nối:**
  - **Bố cục tab `Tóm tắt môn học (AI)` trên `CourseDetailPage.vue`:**
    1. **Đưa khối `Chuẩn đầu ra môn học (CLO)` (`CourseCLOPanel`) lên đầu tab** — hiển thị ngay bên dưới thanh chọn tab chính (`Tóm tắt môn học (AI) / Tài liệu học tập / Bài tập`) ở **cả 2 trạng thái** (chưa tóm tắt và đã tóm tắt).
    2. **Trạng thái chưa nhấn `Tạo tóm tắt` (`!isCompleted`):** Thứ tự từ trên xuống: `CourseCLOPanel` → Ô `Chưa có tóm tắt tổng quan môn học` (nút `Tạo tóm tắt`) → `Cấu trúc các chương trọng tâm (N)`.
    3. **Trạng thái sau khi đã nhấn `Tạo tóm tắt` (`isCompleted`):** Thứ tự từ trên xuống: `CourseCLOPanel` → **Thanh ngang 3 tab chế độ phạm vi `YC 4`** ngay bên dưới CLO:
       - **Tab 1 — `Tổng quan khung tài liệu` (`document_outline`):** Tổng quan rút gọn 4–6 câu kiểu NotebookLM (`BS-13`, có `InlineSummaryEditor`), danh sách `Cấu trúc các chương trọng tâm` (thẻ gọn theo `BS-14`) và cột `Khái niệm cốt lõi`.
       - **Tab 2 — `Tóm tắt chương hiện tại` (`chapter_current`):** Chọn nhanh 1 chương để xem trạng thái / bấm tóm tắt chương đó ngay (gọi `POST /courses/{id}/chapters/{ch_id}/summarize`) hoặc sửa inline, kèm link mở trang chi tiết chương (tuân thủ Mục 3.2: không đặt nút tạo bài tập trực tiếp trên `CourseDetailPage`).
       - **Tab 3 — `Tổng hợp cụm chương đã học` (`chapter_cluster`):** Checklist tích chọn các chương đã học/đã tóm tắt → gọi `POST /courses/{id}/summary` với `summary_scope_mode: "chapter_cluster"` + `chapter_ids` (tái sử dụng bản tóm tắt chương sẵn có & bản đã sửa tay, 0 lần đọc raw PDF).
  - **Backend (`backend/app/services/course_summary_service.py`):**
    - Chỉnh prompt `document_outline` xuất **1 đoạn tổng quan súc tích 4–6 câu, in đậm các khái niệm cốt lõi** giống phong cách NotebookLM (`BS-13`, `image5.png`).
    - Bảo vệ `course_summaries.overview` của `document_outline` (Audit `#40`): khi chạy `chapter_cluster`, **không ghi đè mất** bản `document_outline` đang lưu ở Tab 1 (trả về kết quả cụm chương riêng / cache theo khóa `(user_id, course_id)`).
  - **Thẻ chương gọn (`BS-14`, `image6.png`):** Đặt badge trạng thái (`Đã tóm tắt` / `Chờ tóm tắt` / `Đã chỉnh sửa`) cố định **góc trên sát phải** bằng layout flex/grid có khoảng cách rõ để tiêu đề không bao giờ đè lên badge; **xóa bỏ đoạn mô tả ngắn bên dưới** — chỉ hiển thị tiêu đề chương (và làm sạch mã tiền tố thừa nếu trùng tên file).
- **Cách kiểm chứng:** Kiểm tra đúng thứ tự bố cục trước & sau khi bấm `Tạo tóm tắt`, test chạy đủ cả 3 tab chế độ `YC 4` (chuyển qua lại không mất nội dung Tab 1), và đối chiếu trực quan với `image5.png` & `image6.png` trên desktop/mobile.

#### `T-M07` — Bảng Thống kê Token & Chi phí Cho Người dùng trên Cài đặt (`YC 3`) `[Song song]`
- **Nguồn:** YC 3, Audit `#45`
- **Phụ thuộc:** `T-H03`
- **Mức chạm code `main`:** 🟡 Rất ít
- **File thêm mới:** `frontend/src/api/usage.ts`, `frontend/src/features/settings/components/TokenUsagePanel.vue` (lazy-load chỉ gọi `GET /api/v1/usage/summary` khi người dùng bấm sang tab Sử dụng AI, có đầy đủ loading/error/retry state).
- **File gốc móc nối:** `frontend/src/features/settings/SettingsPage.vue` (thêm 1 tab + gắn `<TokenUsagePanel>`).
- **Cách kiểm chứng:** Mở `/settings` (tab Bảo mật) → không gọi API usage; chuyển sang tab Sử dụng AI → hiển thị đúng token/ngày, bảng theo tính năng & provider.

#### `T-M08` — Tối ưu Hiệu năng & Truy vấn N+1 Trên Backend
- **Nguồn:** Audit `#43`
- **Phụ thuộc:** `T-H07`, `T-H08`
- **Mức chạm code `main`:** 🟡 Ít
- **File gốc móc nối:** `chat_repo.py` (`list_conversations` dùng SQL COUNT + preview thay vì load 100% tin nhắn), `practice_repo.py` (`SELECT DISTINCT question_bank_id`), `summary_service.py` (gom batch `clo_repo.list_by_ids`), `course_summary_service.py` (giới hạn chunk SQL cho `document_outline`).
- **Cách kiểm chứng:** Kiểm tra số query & bộ nhớ không tăng tuyến tính theo lịch sử tin nhắn/lượt thi.

---

### MỨC ĐỘ THẤP (LOW — Trải nghiệm Bàn phím, Font/Co giãn, Màu sắc & Hoàn thiện Test)

#### `T-L01` — Sửa Thứ tự Phím `Tab` Bỏ qua Nút Ẩn/Hiện Mật khẩu (`BS-11`) `[Song song]`
- **Nguồn:** `BS-11` (mục 10)
- **Phụ thuộc:** Không
- **Mức chạm code `main`:** 🟡 Rất ít (chỉ thêm `tabindex="-1"`)
- **File gốc móc nối:** `frontend/src/features/auth/LoginPage.vue:185`, `RegisterPage.vue:281,304`, `ResetPasswordPage.vue` & `SettingsPage.vue` (kiểm tra mọi nút toggle bên trong ô nhập liệu).
- **Cách kiểm chứng:** Ở trang Đăng nhập & Đăng ký, nhấn `Tab` từ ô Email → nhảy thẳng ô Mật khẩu → Xác nhận mật khẩu → nút Submit, không dừng ở icon con mắt.

#### `T-L02` — Đổi Font Chữ `Inter` Co giãn Theo Thiết bị (`BS-12`) & Làm Nhạt Nền Thẻ Tím (`BS-14` mục 14, QĐ #6) `[Song song]`
- **Nguồn:** `BS-12` (mục 11), `BS-14` (mục 14, `image7.png`), QĐ #6, Audit `#45` (token màu Dark Mode)
- **Phụ thuộc:** Không
- **Mức chạm code `main`:** 🟡 Rất ít (chủ yếu ở 2 file CSS/HTML gốc)
- **File gốc móc nối:**
  - `frontend/index.html`: tải Google Font **`Inter`** (weights `400;500;600;700`, subset tiếng Việt đầy đủ) thay cho `Be Vietnam Pro` (giữ `JetBrains Mono` cho code).
  - `frontend/src/index.css`: đổi `--font-sans` & `--font-display` sang `'Inter', system-ui, -apple-system, sans-serif`; tinh chỉnh `letter-spacing`, `line-height`, `word-spacing` cân đối cho tiếng Việt; thêm fluid root sizing `html { font-size: clamp(14px, 0.35vw + 13px, 16px); }` để chữ & bố cục `rem` co giãn hợp lý trên mọi màn hình (mobile/laptop/desktop).
  - **Làm nhạt đúng vùng nền theo `image7.png` (QĐ #6):** **Giữ nguyên** màu nền toàn trang (`--background: #F9F8FD`), chỉ làm nhạt màu nền tím của ô nội dung `"Khái niệm & Định nghĩa cốt lõi"` và các thẻ khái niệm bên phải (`"Tổng chi phí chất lượng (COQ)"`, ...) — vd `--primary-container` / `--tertiary-container` từ `#EDE8FD` / `#F6F3FF` xuống `#F6F4FF` / `#FAF9FF` kèm viền dịu, dễ đọc hơn.
- **Cách kiểm chứng:** Kiểm tra trên 3 kích thước màn hình (390px mobile, 1280px laptop, 1920px desktop) + đối chiếu trực tiếp với `image7.png` ở cả Light & Dark mode.

#### `T-L03` — Sửa Lỗi Vặt UI & Script Chạy Test Windows (`Audit #48`) `[Song song]`
- **Nguồn:** Audit `#48`
- **Phụ thuộc:** `T-M02`
- **Mức chạm code `main`:** 🟡 Rất ít
- **Nội dung:** Sửa `Câu 010` → `padStart(2, '0')` (`PracticeAttemptPage.vue`), spinner theo từng hàng `startingBankId` (`PracticePage.vue`), xóa UUID fallback cứng (`ExamsPage.vue`), chuẩn hóa trailing slash ở `saveAttemptDraftKeepalive` (`api/practice.ts`), sửa `npm test` trong `frontend/package.json` chạy được trên Windows PowerShell.

#### `T-L04` — Bộ Kiểm thử Tự động Toàn diện & Xác nhận Không Hồi quy
- **Nguồn:** YC 1–13 §6, Audit Mục 4
- **Phụ thuộc:** Hoàn thành các đợt trên
- **Nội dung:**
  - Sửa 3 file test backend cũ (`test_grounding_checker.py`, `test_short_answer_grading.py`, `test_jev_grading.py`).
  - Bổ sung test tích hợp mới cho: Admin vs User token/cost (`BS-02`), notification redirect (`BS-08`), PDF + DOCX export (`YC 10`), Map-Reduce checkpoint commit (`YC 2`), Ollama concurrency & CB half-open (`YC 12–13`), chat >50 tin (`#17`), phủ định không dấu (`#19`), nút `Làm bài ngay → Tạo bài tập mới` (`BS-10`), XSS Markdown (`#13`).
  - Chạy xác nhận đầy đủ Frontend (`npm run lint`, `npm test`, `npm run build`) và Backend (`pytest`, `ruff`, `mypy`, `alembic`).

---

## 4. Tổng hợp 8 Quyết định Đã Chốt Chính thức (Ready to Implement)

1. **QĐ #1 — Điều kiện mở "Bài tập tổng kết":** Bắt buộc tóm tắt xong **toàn bộ các chương từ đầu đến chương cuối cùng** (`completed_chapters == total_chapters > 0`) **VÀ đã làm xong bài tập chương cuối cùng** (có ít nhất 1 lượt ở trạng thái `submitted` / `graded` / `pending_regrade`) → mở khóa "Bài tập tổng kết" và hiện Modal gợi ý tạo 1 lần duy nhất (`final_exam_prompted_at`).
2. **QĐ #2 — Xóa triệt để tính năng "Đồ án môn học":** Xóa toàn bộ UI, route `/assignments`, menu, API router `/api/v1/assignments`, cron nhắc hạn, gỡ khỏi Progress/Calendar, xóa các file backend liên quan **và tạo Alembic migration `DROP TABLE assignment_files, assignments`** (có `downgrade()` khôi phục bảng).
3. **QĐ #3 — Bỏ tab "Lịch thi":** Chỉ bỏ tab `Lịch thi` bên trong trang Chi tiết môn học (`CourseDetailPage.vue`); giữ nguyên trang `/exams` riêng.
4. **QĐ #4 — Thông báo Admin `/admin/payments`:** Đổi `target_url` của `payment_review` sang `/admin/stats`.
5. **QĐ #5 — Banner thiếu CLO:** Bỏ 2 nút `Thêm CLO` + `Tải Đề cương` trên `CourseDetailPage.vue` **và** bỏ luôn link `Bổ sung CLO` trên `ChapterDetailPage.vue`.
6. **QĐ #6 — Font chữ & Màu nền:** Đổi sang font **`Inter`** kèm tinh chỉnh `letter-spacing`, `line-height`, khoảng trắng & cỡ chữ co giãn theo màn hình (`clamp(...)`). **Giữ nguyên màu nền toàn trang**, chỉ làm nhạt màu nền tím của ô tóm tắt `"Khái niệm & Định nghĩa cốt lõi"` và các thẻ khái niệm bên phải (`image7.png`).
7. **QĐ #7 — `query_global_pool`:** Khóa chặt theo `user_id` (không chia sẻ câu hỏi chéo giữa các sinh viên).
8. **QĐ #8 — Logic Phân chương & Tóm tắt (`Phương án A — ĐÃ CHỐT`):**
   - **Giữ nguyên 100% 4 quy tắc phân chương của `origin/main`:**
     1. Giáo trình (`textbook`): AI đọc mục lục/heading (`_extract_textbook_toc`, fallback regex) tách thành nhiều chương (`source_mode = "textbook_toc"`, lưu `start_page..end_page`, `start_chunk_index..end_chunk_index`).
     2. Bài giảng (`lecture`): 1 file bài giảng = 1 chương độc lập (`source_mode = "lecture_1to1"`).
     3. Đề cương (`syllabus`): trích xuất CLO, bật `has_syllabus = True`, `reference_mode = "syllabus"`, không xóa/ghi đè chương đã có.
     4. Chưa có đề cương: chạy chế độ `reference_mode = "content_driven"`.
   - **Thời điểm gọi AI tóm tắt (Phương án A):** Lúc upload chỉ chạy 4 quy tắc phân chương trên để dựng sẵn khung danh sách chương ở trạng thái **`Chưa tóm tắt`** (`status = "pending"`, 0 token tóm tắt nội dung). Sinh viên học tới chương nào bấm **"Tóm tắt"** chương đó (`chapter_current`, `chapter_cluster`, hoặc tổng quan ngắn `document_outline`).
