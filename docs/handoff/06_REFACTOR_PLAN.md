# 06 — Kế hoạch Tái cấu trúc theo Work Package (Refactor Plan)

> **Nguyên tắc thực thi cho Argon:**
> - Làm tuần tự từ **WP-0 → WP-7**. Không nhảy cóc.
> - Sau **mỗi** WP, bắt buộc chạy cổng kiểm định (Verification Gate):
>   1. `npm.cmd run type-check` (exit 0)
>   2. `npm.cmd run test:unit -- --run` (100% pass)
>   3. `npm.cmd run build-only` (exit 0)
> - Tuyệt đối không xóa bất kỳ file nào khi chưa có sự chấp thuận của người dùng (Strict No-Delete Rule trong Global Rules). Khi rút code từ `views/*.vue` sang `features/*`, giữ nguyên các file trong `views/*.vue` làm vỏ lắp ghép mỏng.

---

## WP-0: Chuẩn bị скрипт kiểm tra & Baseline (Pre-flight)

- **Mục tiêu:** Có lệnh lint chỉ đọc (không tự sửa file) và xác nhận baseline trước khi chạm vào code.
- **Phạm vi file:**
  - Sửa `frontend/package.json` (thêm script `"lint:check": "oxlint ."` và `"lint:eslint-check": "eslint ."`).
- **Phụ thuộc:** Không.
- **Tiêu chí hoàn thành (DoD):**
  - Chạy được `npm.cmd run lint:check` và `npm.cmd run lint:eslint-check` với exit code 0 mà không làm thay đổi file nào.
- **Cách kiểm thử:** `npm.cmd run type-check`; `npm.cmd run test:unit -- --run`.
- **Rủi ro:** Thấp.

---

## WP-1: Gia cố tầng Core — HTTP Client, Error Normalization, Auth & Session

- **Mục tiêu:** Giải quyết triệt để các vấn đề **H1, H2, H3, H4, S1, S2, S3, S5** trong `01_FRONTEND_AUDIT.md` mà vẫn giữ nguyên chữ ký hàm `apiRequest`.
- **Phạm vi file:**
  - Sửa `frontend/src/api/client.ts`:
    - Thêm hỗ trợ `signal?: AbortSignal` và `timeoutMs?: number` trong `RawOptions` / `RequestOptions`.
    - Áp dụng timeout mặc định `15_000` ms; tự động nâng lên `60_000` ms cho các path AI đồng bộ (`/api/v1/chat/conversations/{conversation_id}/messages`, `/api/v1/question-banks/generate`, `/api/v1/study-plans/generate`, `/api/v1/practice/attempts/{attempt_id}/submit`).
    - Phân biệt `ABORTED` (do người dùng/component hủy) với `TIMEOUT_ERROR` và `NETWORK_ERROR`.
  - Sửa `frontend/src/utils/format.ts`:
    - Bổ sung `extractFieldErrors(error: unknown): Record<string, string>` đọc `ApiError.details` khi `code === 'VALIDATION_ERROR'`.
    - Trong `errorMessage(error)`: ánh xạ các thông báo tiếng Anh phổ biến của backend (400/409/422) sang tiếng Việt thân thiện; đảm bảo mọi lỗi `status >= 500` đều trả về câu tiếng Việt an toàn, không lộ `error.message` gốc.
  - Sửa `frontend/src/composables/useAsync.ts`:
    - Tự động hủy request cũ qua `AbortController` khi `run()` được gọi lại hoặc khi component unmount; bỏ qua không gán `error.value` nếu `caught` là `ApiError` có `code === 'ABORTED'`.
  - Sửa `frontend/src/composables/useJobPolling.ts`:
    - Thêm giới hạn thời gian chờ tối đa (`maxWaitMs = 180_000` ms) để tránh vòng lặp vô tận nếu worker treo.
  - Sửa `frontend/src/stores/auth.ts` & `frontend/src/main.ts`:
    - `isAdmin`: dùng `user.value?.role?.toLowerCase() === 'admin'`.
    - `restoreSession()`: chỉ gọi `clearTokens()` khi lỗi là `ApiError` có `status === 401 || status === 403`. Nếu lỗi mạng/5xx, giữ token và lưu cờ `sessionRestoreError` để UI có thể thử lại.
    - Lắng nghe sự kiện `storage` trên `edusense.refresh_token` để đồng bộ đăng xuất giữa các tab.
    - Trong `setSessionExpiredHandler` (`main.ts`): hiển thị toast thông báo phiên hết hạn trước khi điều hướng về `/login`.
  - Sửa `frontend/src/composables/useCourses.ts`:
    - Thêm bộ nhớ đệm (in-memory cache theo phiên + hàm `invalidateCourses()`) để không gọi lại `GET /api/v1/courses?limit=100` ở mọi màn hình; xóa cache khi logout hoặc khi tạo/sửa/xóa/lưu trữ môn học.
- **Phụ thuộc:** WP-0.
- **Tiêu chí hoàn thành (DoD):**
  - Toàn bộ unit test cũ pass + thêm unit test mới cho: timeout, abort, `extractFieldErrors`, `restoreSession` khi gặp lỗi 500 vs 401, `isAdmin` hoa/thường, cache `useCourses`.
- **Cách kiểm thử:** `npm.cmd run test:unit -- --run` (riêng `client.spec.ts` và `auth.spec.ts`).
- **Rủi ro:** Thay đổi kiểu của `RequestOptions` làm lỗi TS ở các nơi gọi `apiRequest` → đảm bảo `signal` và `timeoutMs` là thuộc tính tùy chọn (`?`) để tương thích ngược 100%.

---

## WP-2: Chuẩn hóa Design Tokens & UI Primitives (Modern SaaS Foundation)

- **Mục tiêu:** Giải quyết **U1, U2, U3** trong Audit; áp dụng `05_DESIGN_SPEC.md`.
- **Phạm vi file:**
  - Sửa `frontend/src/assets/main.css`:
    - Thêm token `--color-warning`, `--color-warning-soft`, `--color-info`, `--color-info-soft` cho cả Light và Dark mode.
    - Tinh chỉnh `--radius-card` (`1rem`), `--radius-field` (`0.625rem`), `--shadow-card`, `--shadow-cta`, thêm viền mảnh `border border-line/80` cho `.card` (padding chuẩn `p-5`).
    - Chuẩn hóa `.btn` (`rounded-field`), thêm `.btn-sm`, `.btn-lg`, `.btn-icon-sm`, `.chip-warning`, `.chip-info`.
  - Sửa các component trong `frontend/src/components/common/`:
    - `ModalDialog.vue`: thêm prop `size?: 'sm' | 'md' | 'lg'`.
    - `AsyncState.vue`: thêm slot `#empty-action`.
    - `PageHeader.vue`, `CardHeader.vue`, `PaginationBar.vue`: tinh chỉnh typography & spacing theo `05_DESIGN_SPEC.md`.
  - Sửa `frontend/src/layouts/AppLayout.vue` & `AuthLayout.vue`:
    - Tinh chỉnh sidebar, header, focus state và khoảng cách container theo chuẩn Modern SaaS.
- **Phụ thuộc:** WP-1.
- **Tiêu chí hoàn thành (DoD):**
  - Không còn bất kỳ mã màu hex nào ngoài `main.css`.
  - Chế độ Dark mode, 5 màu accent, High contrast, Reduced motion, Zen Focus vẫn hoạt động chính xác (`appearance.spec.ts` pass).
- **Cách kiểm thử:** `npm.cmd run type-check`; `npm.cmd run test:unit -- --run`; `npm.cmd run build-only`.
- **Rủi ro:** Thay đổi class `.card` / `.btn` ảnh hưởng diện mạo toàn bộ 24 trang → giữ nguyên tên class cũ, chỉ thêm biến thể mới.

---

## WP-3: Tái cấu trúc Nhóm Tài liệu & AI Workspace + Sửa lỗi Mismatch (M1, M2, M4, M5, M6, M7, M8)

- **Mục tiêu:** Xử lý toàn bộ các lỗi lệch hành vi với backend nghiêm trọng nhất và tách các view AI/Tài liệu béo thành feature module.
- **Phạm vi file:**
  - Tạo mới trong `frontend/src/features/documents/`, `features/summaries/`, `features/chat/`, `features/assessment/` (composables + sub-components).
  - Sửa `frontend/src/views/ChatView.vue` (< 180 dòng):
    - **[Sửa M1]** Xóa bỏ nhánh coi `status === 404` là "không tìm thấy thông tin trong phạm vi tài liệu". Khi 404 (hội thoại không tồn tại/đã xóa ở tab khác), đặt lại `activeId = null` và báo người dùng tạo cuộc trò chuyện mới. Khi câu trả lời trả về là câu từ chối RAG của backend (`model_name === 'edusense-rag-retrieval'`) và người dùng đang lọc hẹp `scope`, hiển thị gợi ý "Mở rộng phạm vi sang toàn bộ tài liệu" ngay dưới tin nhắn đó.
    - **[Sửa M2]** Lưu và hiển thị `disclaimer` trả về từ `SendMessageResponse.data.disclaimer` (fallback về câu mặc định nếu trống).
    - Tích hợp thanh chọn phạm vi tài liệu gọn vào Composer theo `05_DESIGN_SPEC.md` §4.6.
  - Sửa `frontend/src/views/SummariesView.vue` (< 180 dòng):
    - **[Sửa M4]** Khi `jobs.wait(data.id)` hoàn tất, đọc `const summaryId = job.result_payload?.summary_id`; nếu có là chuỗi hợp lệ, gọi `GET /api/v1/summaries/{summary_id}` (hoặc chọn đúng bản có `id === summaryId`) để mở ngay bản vừa tạo thay vì lấy đại bản đầu tiên của tài liệu.
    - **[Sửa M6]** Khi số tài liệu `embedded` > `MAX_DOCUMENTS_SCANNED` (30), hiển thị thông báo rõ: *"Đang hiển thị tóm tắt từ 30 tài liệu gần nhất"* kèm nút *"Tải thêm"* hoặc tự động nạp tóm tắt của `selectedDoc` khi người dùng chọn tài liệu thứ 31+ ở dropdown.
  - Sửa `frontend/src/views/QuestionsView.vue` & `frontend/src/views/PracticeView.vue` (< 180 dòng):
    - **[Sửa M7]** Tạo component `features/assessment/components/RubricBreakdownList.vue` để hiển thị chi tiết `result.rubric_breakdown` (`criterion_name`, `awarded_points / max_points`, `comment`) cho các câu tự luận đã chấm.
  - Sửa `frontend/src/views/DocumentsView.vue` (< 180 dòng):
    - **[Sửa M5 & M8]** Sử dụng `overview.data.value?.total` cho tổng số tài liệu; nếu `total > allDocuments.length`, ghi chú rõ trên thẻ dung lượng/chunk là tính trên 100 tài liệu gần nhất. Khi polling phát hiện có tài liệu chuyển sang `embedded`/`failed`, gọi luôn `overview.run()` để cập nhật thẻ thống kê.
    - Hiển thị cảnh báo rõ ràng cho tài liệu ở trạng thái `pending` lâu (> 30 giây) rằng tiến trình xử lý nền của máy chủ đang bận hoặc chưa kích hoạt (workaround cho lỗi backend ingest).
- **Phụ thuộc:** WP-1, WP-2.
- **Tiêu chí hoàn thành (DoD):**
  - Mỗi view trong 5 file trên < 180 dòng, không mất bất kỳ hàm/tính năng nào trong `02_FEATURE_INVENTORY.md` §2.3.
  - Có component test mới cho `ChatView`, `SummariesView`, `PracticeView`, `DocumentsView`.
- **Cách kiểm thử:** `npm.cmd run test:unit -- --run`; `npm.cmd run type-check`.
- **Rủi ro:** `result_payload` có kiểu `Record<string, unknown> | null` → dùng type guard `typeof job.result_payload?.summary_id === 'string'` (cấm dùng `as any`).

---

## WP-4: Tái cấu trúc Nhóm Học tập (`Dashboard`, `Calendar`, `Courses`, `Assignments`, `Exams`, `Plans`)

- **Mục tiêu:** Tách 6 view học tập lớn (đặc biệt `CalendarView` 466 dòng, `PlansView` 437 dòng, `CoursesView` 339 dòng) vào `src/features/academic/`, `src/features/plans/`, `src/features/dashboard/`.
- **Phạm vi file:**
  - Tạo các sub-component và composable trong `frontend/src/features/academic/` (ví dụ: `WeekTimetableGrid.vue`, `MonthCalendarGrid.vue`, `ScheduleFormModal.vue`, `CourseFormModal.vue`, `AssignmentFormModal.vue`, `ExamFormModal.vue`), `frontend/src/features/plans/` (`PlanGenerateModal.vue`, `PlanWeekBoard.vue`), `frontend/src/features/dashboard/`.
  - Cập nhật `DashboardView.vue`, `CalendarView.vue`, `CoursesView.vue`, `AssignmentsView.vue`, `ExamsView.vue`, `PlansView.vue`.
  - Gọi `invalidateCourses()` sau khi thêm/sửa/xóa/lưu trữ môn học ở `CoursesView.vue`.
  - **[Sửa M5 ở Dashboard]** Khi `assignments.data.total > 100`, hiển thị chú thích nhỏ cạnh bộ đếm.
- **Phụ thuộc:** WP-1, WP-2.
- **Tiêu chí hoàn thành (DoD):**
  - Toàn bộ 6 view < 180 dòng; bỏ hết các class `!p-*`, `!min-h-*` và cấu trúc card lồng card.
  - Bảo toàn 100% tính năng trong `02_FEATURE_INVENTORY.md` §2.2.
  - Thêm test cho `PlansView` (tạo kế hoạch, thao tác item).
- **Cách kiểm thử:** `npm.cmd run test:unit -- --run` (bao gồm `calendar.spec.ts`, `derived.spec.ts`).
- **Rủi ro:** Lệch tính toán lưới lịch tuần/tháng → giữ nguyên các hàm thuần trong `src/utils/calendar.ts`, `src/utils/plans.ts`, `src/utils/exams.ts`, `src/utils/assignments.ts` vì đã có unit test bảo vệ.

---

## WP-5: Tái cấu trúc Nhóm Auth, Thông báo & Cài đặt (`auth/*`, `NotificationsView`, `settings/*`)

- **Mục tiêu:** Áp dụng Progressive Disclosure cho các mục "Chưa khả dụng" (Audit U4), chuẩn hóa hiển thị lỗi validation 422 trên form, và làm sạch `QuotaView`.
- **Phạm vi file:**
  - Tạo `frontend/src/features/auth/` và `frontend/src/features/settings/` (ví dụ: `PaymentQrModal.vue`, `UnavailableFeaturesCollapsible.vue`).
  - Sửa `LoginView.vue`, `RegisterView.vue`, `ForgotPasswordView.vue`, `GoogleCallbackView.vue`: hiển thị lỗi field-level từ `extractFieldErrors` khi backend trả 422.
  - Sửa `SecurityView.vue` & `NotificationSettingsView.vue`: gom các khối tính năng chưa được backend hỗ trợ (2FA, thiết bị, xóa tài khoản, Web Push, SMS...) vào `UnavailableFeaturesCollapsible.vue` (`<details>`) ở cuối trang theo `05_DESIGN_SPEC.md` §4.5.
  - Sửa `QuotaView.vue`:
    - Tách modal thanh toán QR & logic polling sang `PaymentQrModal.vue` / `usePaymentQr.ts`.
    - Bỏ biểu đồ cột giả lập "mật độ 7 ngày" (vốn đếm sai từ `conversations.updated_at`), thay bằng bảng/danh sách thống kê tài nguyên thực tế rõ ràng, có ghi chú khi `total > 100`.
  - Sửa `ProfileView.vue`, `AppearanceView.vue`, `NotificationsView.vue`.
- **Phụ thuộc:** WP-1, WP-2.
- **Tiêu chí hoàn thành (DoD):**
  - Mọi tính năng trong `02_FEATURE_INVENTORY.md` §2.1 & §2.4 hoạt động đầy đủ; `LoginView.spec.ts` và `appearance.spec.ts` pass; thêm test cho `QuotaView` (luồng tạo QR & polling).
- **Cách kiểm thử:** `npm.cmd run test:unit -- --run`; `npm.cmd run type-check`.
- **Rủi ro:** Thấp.

---

## WP-6: Tái cấu trúc Nhóm Quản trị (`AdminUsersView`, `AdminStatsView`) & Landing

- **Mục tiêu:** Tách 2 màn hình quản trị lớn (`AdminStatsView` 334 dòng, `AdminUsersView` 285 dòng) vào `src/features/admin/`, chuẩn hóa bảng dữ liệu & modal.
- **Phạm vi file:**
  - Tạo `frontend/src/features/admin/` (`StudentDetailModal.vue`, `StudentStatusModal.vue`, `StudentPlanModal.vue`, `QuotaPolicyTable.vue`, `TelemetryLogTable.vue`).
  - Sửa `AdminUsersView.vue`, `AdminStatsView.vue` (< 180 dòng).
  - Sửa `LandingView.vue`: tinh chỉnh typography/card theo Modern SaaS; đối với các con số/bảng so sánh chưa kiểm chứng đã nêu trong `README.md:137`, đổi câu chữ sang mô tả tính năng thực tế của hệ thống hoặc ghi chú phạm vi hỗ trợ trung thực.
- **Phụ thuộc:** WP-1, WP-2.
- **Tiêu chí hoàn thành (DoD):**
  - Bảo toàn 100% tính năng quản trị trong `02_FEATURE_INVENTORY.md` §2.5 (tìm kiếm, phân trang, khóa/mở có lý do, đổi gói, sửa quota, xem log, xuất CSV/báo cáo).
  - Thêm component test cho `AdminUsersView`.
- **Cách kiểm thử:** `npm.cmd run test:unit -- --run`; `npm.cmd run type-check`.
- **Rủi ro:** Thấp.

---

## WP-7: Kiểm định tổng thể, Đối chiếu Bàn giao & Đóng gói

- **Mục tiêu:** Đảm bảo không sót bất kỳ yêu cầu nào, toàn bộ cổng kiểm tra xanh tuyệt đối.
- **Phạm vi công việc:**
  1. Rà soát từng dòng của `02_FEATURE_INVENTORY.md` để chắc chắn không mất route, query param hay hành động nào.
  2. Grep kiểm tra kỷ luật code trên `frontend/src/`:
     - Mã màu hex cứng trong `*.vue`, `*.ts`: phải bằng **0**.
     - `: any` hoặc `as any` hoặc `v-html` hoặc `console.log`: phải bằng **0**.
     - Class `!p-`, `!min-h-`, `!text-xs`, `!size-`: giảm về tối thiểu (hoặc bằng **0**).
  3. Chạy trọn bộ lệnh kiểm định:
     - `npm.cmd run lint:check`
     - `npm.cmd run lint:eslint-check`
     - `npm.cmd run type-check`
     - `npm.cmd run test:unit -- --run`
     - `npm.cmd run build`
  4. Cập nhật `frontend/README.md` nếu cấu trúc thư mục (`src/features/`) thay đổi.
- **Phụ thuộc:** WP-0 → WP-6.
- **Tiêu chí hoàn thành (DoD):** Mọi lệnh kiểm tra exit 0, git diff sạch và đúng phạm vi.
