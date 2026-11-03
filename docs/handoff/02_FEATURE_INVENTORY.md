# 02 — Kiểm kê trang & tính năng ("không được mất chức năng")

> Đây là **checklist hồi quy bắt buộc**. Sau mỗi work package, mọi dòng thuộc phạm vi WP đó phải còn hoạt động.
> Nguồn: route (`frontend/src/router/index.ts`), tên hàm trong từng view (grep `function …`), lời gọi `apiRequest` (grep), `frontend/README.md` (bảng Màn hình). **[XM]** trừ khi ghi khác.
> Vai trò: **P** = public/guest, **S** = student đã đăng nhập (mọi user đã đăng nhập, kể cả admin), **A** = admin (route `meta.requiresAdmin`, backend `require_admin`).

## 1. Bảng route

| Route | Name | View | Vai trò | Guard meta |
|---|---|---|---|---|
| `/` | landing | `LandingView.vue` | P | — |
| `/login` | login | `auth/LoginView.vue` | P | `guestOnly` |
| `/register` | register | `auth/RegisterView.vue` | P | `guestOnly` |
| `/forgot-password` | forgot-password | `auth/ForgotPasswordView.vue` | P | — |
| `/auth/google/callback` | google-callback | `auth/GoogleCallbackView.vue` | P | — |
| `/dashboard` | home | `DashboardView.vue` | S | `requiresAuth` (từ layout cha) |
| `/calendar` | calendar | `CalendarView.vue` | S | " |
| `/courses` | courses | `CoursesView.vue` | S | " |
| `/documents` | documents | `DocumentsView.vue` | S | " |
| `/summaries` | summaries | `SummariesView.vue` | S | " |
| `/chat` | chat | `ChatView.vue` | S | " |
| `/plans` | plans | `PlansView.vue` | S | " |
| `/assignments` | assignments | `AssignmentsView.vue` | S | " |
| `/exams` | exams | `ExamsView.vue` | S | " |
| `/questions` | questions | `QuestionsView.vue` | S | " |
| `/practice/:attemptId` | practice | `PracticeView.vue` | S | " |
| `/notifications` | notifications | `NotificationsView.vue` | S | " |
| `/settings` → `/settings/profile` | — | redirect | S | " |
| `/settings/profile` | profile | `settings/ProfileView.vue` | S | " |
| `/settings/quota` | quota | `settings/QuotaView.vue` | S | " |
| `/settings/security` | security | `settings/SecurityView.vue` | S | " |
| `/settings/notifications` | notification-settings | `settings/NotificationSettingsView.vue` | S | " |
| `/settings/appearance` | appearance | `settings/AppearanceView.vue` | S | " |
| `/admin` → `/admin/users` | — | redirect | A | — |
| `/admin/users` | admin-users | `admin/AdminUsersView.vue` | A | `requiresAdmin` |
| `/admin/stats` | admin-stats | `admin/AdminStatsView.vue` | A | `requiresAdmin` |
| `/:pathMatch(.*)*` | — | redirect `/` | — | — |

**Bất biến điều hướng phải giữ:** tên route và path không đổi (có deep-link nội bộ & query `?redirect=`, `?course=`, `?document=`, `?ask=`, `?q=`). Query được đọc ở: `ChatView` (`course`, `document`, `ask`), `DocumentsView` (`q`, `course`), `SummariesView` (`document`), `LoginView` (`redirect`).

## 2. Tính năng theo màn hình

Cột "Hành động" = hàm trong view (bằng chứng). Cột API = endpoint được gọi trong file đó.

### 2.1 Public / Auth

| Màn | Tính năng phải giữ | Hành động (code) | API |
|---|---|---|---|
| Landing | Giới thiệu sản phẩm, CTA đăng nhập/đăng ký, anchor scroll (`scrollBehavior` offset 84) | — | — |
| Login | Đăng nhập email/mật khẩu, "Ghi nhớ đăng nhập" (local vs session storage), đăng nhập Google (state CSRF), redirect an toàn sau login, hiển thị lỗi 401/403/429 (retry_after) | `submit`, `loginWithGoogle` | `POST /auth/login`, `GET /auth/google/url` |
| Register | Đăng ký (họ tên, email, mật khẩu), kiểm tra độ mạnh mật khẩu khớp policy backend | `submit` | `POST /auth/register` |
| Forgot password | Gửi mã đặt lại → nhập mã + mật khẩu mới | `requestCode`, `resetPassword` | `POST /auth/password-reset/request`, `/confirm` |
| Google callback | Kiểm tra `state`, đổi `code` lấy token, lưu phiên, điều hướng | (script) | `POST /auth/google/callback` |

### 2.2 Học tập (S)

| Màn | Tính năng phải giữ | Hành động (code) | API |
|---|---|---|---|
| Dashboard | Lời chào theo tên; sự kiện hôm nay; 3 hạn nộp gần nhất (quá hạn/tuần này/sắp tới) + đánh dấu hoàn thành; môn có rủi ro; thống kê sự kiện theo ngày trong tuần; 2 tài liệu gần nhất; trạng thái gói | `complete`, `courseLabel`, `deadlineChip` | `GET /progress/dashboard`, `/assignments`, `/calendar`, `/documents`, `/subscriptions/current`, `/courses`; `PATCH /assignments/{id}` |
| Calendar | Lưới tuần theo khung giờ + lưới tháng; điều hướng tuần/tháng; thêm lịch học định kỳ; xóa lịch học; cập nhật trạng thái buổi học; cảnh báo trùng lịch; tải trọng giờ/tuần (mốc 40h do UI tự đặt) | `move`, `openForm`, `saveSchedule`, `setSessionStatus`, `isConflict`, `eventsOn/In` | `GET /calendar`, `GET/POST /schedules`, `DELETE /schedules/{id}`, `PATCH /schedules/sessions/{id}` |
| Courses | CRUD môn học; lưu trữ/khôi phục; tiến độ & rủi ro theo môn; tính lại tiến độ; nhóm theo học kỳ; hiển thị lịch học của môn | `openForm`, `save`, `archive`, `restore`, `recalculate`, `confirmDelete` | `GET/POST /courses`, `PATCH/DELETE /courses/{id}`, `POST /courses/{id}/archive`, `GET /progress/courses`, `POST /progress/recalculate`, `GET /schedules` |
| Assignments | CRUD bài tập; nhóm Quá hạn/Tuần này/Sắp tới/Đã xong; lọc; đổi trạng thái; link "hỏi AI" sang chat | `openForm`, `save`, `setStatus`, `confirmDelete`, `aiLink` | `GET/POST /assignments`, `PATCH/DELETE /assignments/{id}` |
| Exams | CRUD lịch thi; chọn ca thi (Ca 1–4, Ca 3–4 do UI tự đặt); đếm ngày tới kỳ thi; gợi ý tài liệu liên quan | `edit`, `save`, `resetForm`, `confirmDelete`, `examDocuments` | `GET/POST /exams`, `PATCH/DELETE /exams/{id}` |
| Plans | Tạo kế hoạch thủ công hoặc bằng AI (đồng bộ); xem theo tuần/theo môn; accept/dismiss/complete/reopen từng item; thao tác hàng loạt; xóa kế hoạch; "hỏi AI" | `openForm`, `savePlan`, `itemAction`, `reopen`, `bulk`, `askAi`, `confirmDelete` | `GET/POST /study-plans`, `POST /study-plans/generate`, `GET/DELETE /study-plans/{id}`, `PATCH /study-plans/{id}/items/{item_id}`, `POST …/accept\|dismiss\|complete`, `POST …/items/bulk` |

### 2.3 Tài liệu & AI (S)

| Màn | Tính năng phải giữ | Hành động (code) | API |
|---|---|---|---|
| Documents | Upload kéo-thả/chọn file (validate đuôi `.pdf .docx .png .jpg .jpeg .webp`, ≤ 20 MB, khác 0 byte) kèm môn học; tìm kiếm debounce 300 ms + phím tắt Ctrl/⌘+K; lọc theo môn (tab); sắp xếp; phân trang 20; tự làm mới khi có tài liệu `pending/processing` (4 s, dừng khi tab ẩn); mở file qua `download_url` (presigned); gắn/bỏ thẻ, xóa thẻ toàn cục; xóa tài liệu; thẻ thống kê (số tài liệu, % sẵn sàng, số chunk, dung lượng) | `upload`, `openFile`, `openTags`, `addTag`, `removeTag`, `deleteTagEverywhere`, `confirmDelete`, `changePage`, `focusSearch` | `POST /documents/upload` (multipart), `GET /documents`, `GET/DELETE /documents/{id}`, `GET/POST /documents/{id}/tags`, `DELETE /documents/{id}/tags/{tag_id}`, `GET /tags`, `DELETE /tags/{id}` |
| Summaries | Chọn tài liệu `embedded` + loại (brief/general/detailed); tạo tóm tắt **async** (`async_mode=true`) + thanh tiến độ từ job polling; danh sách tóm tắt (lọc theo loại, tìm theo tên tài liệu); đọc (parse khối), sao chép, tải `.txt`, xóa | `generate`, `open`, `copy`, `download`, `confirmDelete` | `GET /documents`, `GET/POST /documents/{id}/summaries`, `GET/DELETE /summaries/{id}`, `GET /jobs/{id}` |
| Chat | Danh sách hội thoại (lọc theo `?course`); tạo hội thoại khi gửi tin đầu; gửi tin (Enter gửi, Shift+Enter xuống dòng, chống IME), optimistic message; chọn phạm vi tài liệu (`document_ids`); gợi ý câu hỏi; sao chép câu trả lời; xuất ghi chú `.txt`; đổi tên/xóa hội thoại; trạng thái đang trả lời; retry khi lỗi | `send`, `selectConversation`, `newConversation`, `saveTitle`, `confirmDelete`, `copyMessage`, `exportNotes`, `widenScope`(⚠ sai logic, xem 01-M1) | `GET/POST /chat/conversations`, `GET/PATCH/DELETE /chat/conversations/{id}`, `POST …/{id}/messages`, `GET /documents` |
| Questions | Danh sách ngân hàng câu hỏi + thống kê; sinh câu hỏi AI từ tài liệu (đồng bộ, 1–20 câu); tạo ngân hàng thủ công; thêm/xóa câu hỏi (trắc nghiệm/tự luận); xem chi tiết; bắt đầu luyện tập / tiếp tục lượt dở; điểm cao nhất; xóa ngân hàng | `generate`, `saveBank`, `openDetail`, `addQuestion`, `deleteQuestion`, `practice`, `confirmDelete` | `GET/POST /question-banks`, `POST /question-banks/generate`, `GET/DELETE /question-banks/{id}`, `POST /question-banks/{id}/questions`, `DELETE …/questions/{qid}`, `POST /practice/banks/{id}/attempts`, `GET /practice/attempts`, `GET /practice/banks/{id}/statistics`, `GET /documents` |
| Practice | Làm bài (radio cho trắc nghiệm, textarea cho tự luận); đếm câu chưa trả lời; xác nhận nộp; hiển thị điểm tổng, điểm từng câu, đáp án tham khảo, nhận xét (feedback), rationale; xem lại lượt đã nộp; Zen Focus ẩn sidebar | `submit` | `GET /practice/attempts/{id}`, `GET /question-banks/{id}`, `POST /practice/attempts/{id}/submit` |

### 2.4 Tài khoản (S)

| Màn | Tính năng phải giữ | Hành động | API |
|---|---|---|---|
| Notifications | Danh sách, lọc theo loại, đánh dấu đã đọc/tất cả, mở `target_url`, xóa; badge chưa đọc ở header (làm mới mỗi lần đổi route) | `markRead`, `openItem`, `markAll`, `remove` | `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/mark-all-read`, `DELETE /notifications/{id}`, `GET /notifications/unread-count` |
| Profile | Xem/sửa hồ sơ (họ tên, tên hiển thị, avatar URL, SĐT, trường, ngành, năm học) | `save` | `GET/PATCH /users/profile/me` |
| Quota | Gói hiện tại; nâng cấp Pro bằng QR (polling 5 s trạng thái thanh toán); lịch sử gói; hủy gia hạn; thống kê sử dụng (đếm từ danh sách — xem 01-M5) | `upgrade`, `checkPayment`, `closePayment`, `cancelSubscription` | `GET /subscriptions/current\|history`, `POST /subscriptions/cancel`, `POST /payments/create-qr`, `GET /payments/{id}/status`, `GET /documents`, `/chat/conversations`, `/question-banks`, `/study-plans` |
| Security | Đổi mật khẩu bằng mã gửi email (dùng luồng password-reset); kiểm tra độ mạnh; đăng xuất. Các khối 2FA/thiết bị/xóa tài khoản chỉ hiển thị "Chưa khả dụng" | `sendCode`, `changePassword`, `logout` | `POST /auth/password-reset/request\|confirm`, `POST /auth/logout` |
| Notification settings | Chỉ đọc: kênh, loại nhắc nhở (công tắc disabled), 5 thông báo gần nhất | — | `GET /notifications?limit=5` |
| Appearance | Sáng/tối, màu nhấn (violet/sapphire/emerald/sunset/rose), cỡ chữ, line-height, font, tương phản cao, giảm chuyển động, warm filter, Zen Focus — **lưu localStorage**, áp dụng qua `data-*` trên `<html>` | `save`, `resetDefaults` | — (`stores/appearance.ts`) |

### 2.5 Quản trị (A)

| Màn | Tính năng phải giữ | Hành động | API |
|---|---|---|---|
| Admin Users | Danh sách phân trang (page/page_size), tìm kiếm, lọc gói & trạng thái; xem chi tiết; khóa/mở khóa (bắt buộc lý do); đổi gói (plan_code, số ngày, lý do); xuất CSV; thẻ tổng quan | `resetFilters`, `changePage`, `exportCsv`, `askStatus`, `saveStatus`, `openDetail`, `savePlan` | `GET /admin/users`, `GET /admin/users/{id}`, `PATCH …/status`, `PATCH …/plan`, `GET /admin/ai/quotas`, `GET /admin/system/overview` |
| Admin Stats | Tổng quan hệ thống; lưu trữ (theo MIME/trạng thái, top user); AI analytics theo số ngày (feature/model/status); top user AI; job nền (theo loại/trạng thái, worker_status); nhật ký AI phân trang; sửa hạn mức theo gói; xuất báo cáo | `exportReport`, `saveQuota`, `storageOf` | `GET /admin/system/overview\|storage\|storage/top-users\|jobs`, `GET /admin/ai/analytics\|top-users\|logs\|quotas`, `PATCH /admin/ai/quotas/{plan_code}` |

### 2.6 Hành vi toàn cục (shell)

- Sidebar theo khu vực (student/settings/admin), mục active theo prefix + `also` (`/documents` sáng khi ở `/summaries`; `/chat` sáng khi ở `/questions`, `/practice`).
- Nút vào khu quản trị chỉ hiện khi `auth.isAdmin`.
- Ô tìm kiếm header → `/documents?q=`.
- Drawer mobile, đóng khi đổi route; skip-link; ToastHost (tự ẩn 5 s).
- Khôi phục phiên một lần ở navigation đầu tiên; session hết hạn → về login.
- Appearance áp dụng trước khi mount (`main.ts`).

## 3. Chức năng hiện chỉ là placeholder (không được "làm thật" nếu backend chưa có)

2FA, thiết bị đăng nhập, lịch sử bảo mật, xóa tài khoản (Security); tùy chỉnh kênh/loại thông báo (Notification settings); số lượt AI đã dùng/hạn mức cá nhân (Quota, Dashboard); trích dẫn đoạn văn + số trang (Chat); upload avatar file, mã sinh viên (Profile). Giữ dạng "Chưa khả dụng" nhưng thu gọn theo `05_DESIGN_SPEC.md` §6.
