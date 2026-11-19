# 01 — Audit hiện trạng Frontend

Quy ước: **[XM]** đã xác minh · **[SL]** suy luận · **[CXM]** chưa xác minh. Mức độ: 🔴 cao · 🟠 trung bình · 🟢 thấp.

## 1. Tổng quan cấu trúc — [XM]

```text
frontend/src/
├── main.ts, App.vue
├── api/            client.ts (182 dòng), tokens.ts, schema.ts (generated, 465 dòng)
├── assets/main.css Tailwind v4 @theme + class dùng chung (.btn, .card, .field-input, .chip, .data-table…)
├── components/common/  17 component (AsyncState, ModalDialog, ConfirmDialog, PaginationBar, RowMenu, ToastHost…)
├── composables/    useAsync, useConfirmAction, useCourses, useJobPolling, useToast
├── layouts/        AppLayout.vue (234 dòng), AuthLayout.vue
├── router/         index.ts, guards.ts
├── stores/         auth, appearance, notifications
├── utils/          13 file hàm thuần (format, labels, calendar, plans, exams, csv…)
└── views/          24 view + 1 sub-component (plans/PlanItemRow.vue)
```

Kích thước view (dòng, gồm cả template): CalendarView 466 · PlansView 437 · DocumentsView 445 · ChatView 390 · QuestionsView ~410 · SummariesView 376 · CoursesView 339 · AdminStatsView 334 · AssignmentsView 315 · QuotaView 295 · ExamsView 291 · DashboardView 297 · AdminUsersView 285 · LandingView 250.

## 2. Điểm mạnh (giữ nguyên, không viết lại) — [XM]

1. **API client typed end-to-end**: `apiRequest(path, method, {path, query, body, form})` suy kiểu từ `Paths` sinh từ OpenAPI → sai path/method/body là lỗi type-check (`frontend/src/api/client.ts:162-182`). `schema.ts` hiện **khớp 100%** với backend.
2. **Refresh token single-flight**: `refreshInFlight ??=` tránh nhiều refresh song song (`client.ts:155-160`); chỉ xóa phiên khi refresh trả 401/403, lỗi mạng không đăng xuất (`client.ts:142-149`).
3. **Access token chỉ trong bộ nhớ**, refresh token trong `localStorage` (ghi nhớ) hoặc `sessionStorage` (`frontend/src/api/tokens.ts`).
4. **Chuẩn hóa thông báo lỗi tiếng Việt** theo HTTP status, che lỗi 5xx (`frontend/src/utils/format.ts:97-116`).
5. **Bảo vệ open-redirect** (`utils/navigation.ts`), **CSRF state cho Google OAuth** (`utils/oauth.ts`).
6. **Mỗi màn có loading/empty/error** qua `AsyncState`; `useAsync` chống race "latest run wins" (`composables/useAsync.ts`).
7. **Không có hex trong component** (grep `#[0-9a-f]{6}` trên `*.vue` = 0 kết quả); token nằm ở `main.css`.
8. **A11y nền tảng**: skip-link, `aria-live` ở chat, native `<dialog>`, label cho input, `prefers-reduced-motion`.
9. Không có `any`, `v-html`, `console.*` trong source (grep = 0).
10. Baseline xanh: 82/82 test, type-check sạch.

## 3. Nợ kỹ thuật & điểm yếu (có bằng chứng)

### 3.1 Kiến trúc / tổ chức code

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| A1 | 🟠 | **View "béo"**: mọi lời gọi API, state, logic nghiệp vụ, modal form nằm chung trong 1 SFC 300–470 dòng. Không có tầng `features/<x>/api` hay composable theo domain. | `views/CalendarView.vue`, `views/PlansView.vue`, `views/DocumentsView.vue` |
| A2 | 🟠 | **Gọi `apiRequest` trực tiếp từ view** (≈120 call site). Cùng endpoint được gọi lặp lại ở nhiều view với tham số tự chế (`/documents?status=embedded&limit=100` xuất hiện ở Chat, Summaries, Questions). | grep `apiRequest(` → `ChatView.vue:38`, `SummariesView.vue:38`, `QuestionsView.vue:37` |
| A3 | 🟢 | Thư mục phẳng theo loại file (views/components/utils) thay vì theo feature; `utils/` chứa logic domain (plans, exams, assignments, calendar, summary). | `frontend/src/utils/*` |
| A4 | 🟢 | Pinia gần như chỉ dùng cho auth/appearance/badge — **hợp lý**, không có state lộn xộn. Danh sách khóa học được tải lại ở mỗi view qua `useCourses()` (không cache). | `composables/useCourses.ts` |

### 3.2 HTTP / xử lý lỗi

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| H1 | 🔴 | **Không có timeout, không cancel** (`fetch` không truyền `signal`; grep `AbortController\|signal` = 0). Các endpoint AI đồng bộ (chat, sinh câu hỏi, sinh kế hoạch, nộp bài chấm tự luận) có thể treo UI lâu; rời trang không hủy request. | `client.ts:107-111` |
| H2 | 🟠 | `ApiError.code` gần như vô dụng: backend trả `code = "HTTP_<status>"` cho mọi `HTTPException`, chỉ có `VALIDATION_ERROR`, `RATE_LIMIT_EXCEEDED`, `INTERNAL_SERVER_ERROR` là mã ngữ nghĩa. Frontend phải phân loại theo **status**. | `backend/app/core/errors.py:51-61` |
| H3 | 🟠 | **422 không map về field**: `details` của `VALIDATION_ERROR` (mảng `loc/msg/type` của Pydantic) bị bỏ, người dùng chỉ thấy "Dữ liệu chưa hợp lệ". Với 422 nghiệp vụ (`detail=str(exc)`, tiếng Anh) thì message cũng bị thay bằng câu chung. | `utils/format.ts:103`, `errors.py:63-70` |
| H4 | 🟢 | Lỗi khác ngoài bảng `STATUS_MESSAGES` (400, 409) hiển thị **nguyên văn tiếng Anh** từ backend. | `format.ts:115` |
| H5 | 🟠 | Polling tự viết rải rác: `setInterval` ở `DocumentsView.vue:103-117`, `QuotaView.vue:71-108`; `useJobPolling` không có timeout tổng, không backoff. | các file nêu |

### 3.3 Auth / session

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| S1 | 🟠 | `restoreSession()` nuốt mọi lỗi → nếu `/auth/me` lỗi mạng/5xx khi F5, user bị coi là chưa đăng nhập và bị đẩy về `/login` dù refresh token còn hạn. | `stores/auth.ts:27-35` |
| S2 | 🟢 | `isAdmin` so sánh phân biệt hoa thường (`role === 'admin'`), backend so sánh `role.lower()`. | `stores/auth.ts:13` vs `admin/users.py:33` |
| S3 | 🟢 | Không đồng bộ đăng xuất giữa các tab (không lắng nghe `storage` event). | `api/tokens.ts` |
| S4 | 🟠 | Refresh token trong Web Storage → rủi ro XSS (đã ghi trong README). Chỉ khắc phục được khi backend hỗ trợ cookie HttpOnly. | `tokens.ts:43` |
| S5 | 🟢 | Khi phiên hết hạn, `main.ts` chỉ `router.replace(currentRoute)` để guard đá về login, không có thông báo "phiên đã hết hạn". | `main.ts:17-21` |

### 3.4 Mismatch / logic sai so với backend

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| M1 | 🔴 | **ChatView hiểu sai 404**: coi 404 khi gửi tin là "không tìm thấy thông tin trong phạm vi tài liệu" và đề nghị "Mở rộng phạm vi". Thực tế backend trả 404 **chỉ khi conversation không tồn tại**; khi không có ngữ cảnh RAG, backend trả **200** với tin nhắn fallback. | `ChatView.vue:130,256-263` vs `backend/app/api/v1/chat.py:442-446`, `backend/app/services/chat_service.py:515-526` |
| M2 | 🟠 | ChatView bỏ qua `disclaimer` và `is_ai_generated` backend trả về (`ChatResponseData`), tự hard-code câu "AI có thể sai…". | `ChatView.vue:124,346`; `schema.ts:31` |
| M3 | 🟠 | Khung "Trích dẫn đối chiếu" không có dữ liệu thật — backend lưu citation (`answer_citations`) nhưng **không trả trong `MessageData`**. Frontend đã ghi rõ "chưa khả dụng" (đúng tinh thần không bịa). | `ChatView.vue:276-293`; `chat_service.py:604-617` |
| M4 | 🟠 | SummariesView sau khi job xong chọn "bản tóm tắt đầu tiên của tài liệu" thay vì dùng `result_payload.summary_id` mà worker trả về. | `SummariesView.vue:119` vs `backend/app/worker/tasks/summary_tasks.py:107-112` |
| M5 | 🟠 | **Số liệu tổng hợp tính trên danh sách bị cắt ở 100** (backend `le=100`): Dashboard (assignments), Quota (documents/conversations/banks/plans), Documents (thẻ thống kê, tab theo môn). Khi >100 bản ghi, số liệu **sai mà không báo**. | `DashboardView.vue:24`, `QuotaView.vue:25-28`, `DocumentsView.vue:52-68`; backend `documents.py:303`, `chat.py:303`… |
| M6 | 🟠 | SummariesView quét tối đa 30 tài liệu, mỗi tài liệu 1 request (N+1, tới 30 request song song) vì backend không có endpoint liệt kê tóm tắt theo user. Tóm tắt của tài liệu thứ 31+ **bị ẩn**. | `SummariesView.vue:25,49-59` |
| M7 | 🟠 | PracticeView không hiển thị `rubric_breakdown` (tiêu chí/điểm từng tiêu chí của chấm tự luận — năng lực lõi theo `AGENTS.md` §7). | `PracticeView.vue:92-105`; `schema.ts:8,118` |
| M8 | 🟢 | DocumentsView chỉ tự làm mới khi trang hiện tại có tài liệu `pending/processing`; overview không làm mới. | `DocumentsView.vue:108-116` |

### 3.5 UI/UX & design system

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| U1 | 🟠 | Phong cách hiện tại "card bo 24px + shadow tím + nút pill" ở mọi nơi, nhiều card lồng card, nhiều chip/badge, KPI giả lập (biểu đồ "mật độ" tự tính từ số cuộc trò chuyện). Trái định hướng Modern SaaS. | `main.css:48-52,185-245`; `QuotaView.vue:43-66`, `DashboardView.vue:64-74` |
| U2 | 🟠 | Thiếu token `warning`, `info`; không có typography scale/spacing scale được đặt tên; radius chỉ có `card`/`field`. | `main.css:4-53` |
| U3 | 🟢 | Override bằng `!` (Tailwind important) nhiều nơi (`!p-5`, `!min-h-9`, `!text-xs`) — dấu hiệu primitive thiếu biến thể size. | grep `!p-` / `!min-h` trong views |
| U4 | 🟢 | Màn có nhiều khối "Chưa khả dụng" (Security 7, NotificationSettings 3, Profile 2, Quota 2…): trung thực nhưng chiếm diện tích, gây nhiễu. | grep `Chưa khả dụng` |
| U5 | 🟢 | Font + icon tải từ Google Fonts CDN; offline icon hiển thị thành chữ. | `frontend/index.html` |
| U6 | 🟢 | Landing chứa tuyên bố chưa kiểm chứng ("86%", bảng so sánh đối thủ, "trích dẫn nguồn"). | `frontend/README.md:137` |

### 3.6 Test & công cụ

| # | Mức | Vấn đề | Bằng chứng |
|---|---|---|---|
| T1 | 🟠 | Chỉ 1/24 view có test (`LoginView.spec.ts`); không test luồng chat, upload, practice, payment, admin. | `find *.spec.ts` |
| T2 | 🟠 | Không có E2E chạy lại được; không có coverage provider. | `package.json` |
| T3 | 🟢 | `lint` có `--fix` → không dùng được làm cổng kiểm tra CI "chỉ đọc". | `package.json` scripts |
| T4 | 🟢 | `npm ci` báo 19 lỗ hổng moderate (theo README) **[CXM]** — tôi không chạy `npm audit`. | `frontend/README.md:180` |

## 4. Dependency thừa / thiếu — [XM]

- Không có dependency runtime thừa (chỉ `vue`, `vue-router`, `pinia`).
- `vite-plugin-vue-devtools` bật cả khi build production **[SL]** (plugin thường chỉ hoạt động ở dev; không ảnh hưởng bundle — **[CXM]**).
- Thiếu (cần duyệt trước khi thêm, xem `04`): `@playwright/test`, `@vitest/coverage-v8`.

## 5. Kết luận audit

Frontend-v2 **không cần viết lại**. Nền tảng (Vue 3 + TS + Pinia + Tailwind v4 + typed client) đúng hướng và đang xanh. Việc cần làm là: (1) tách view béo thành feature module, (2) gia cố HTTP/auth, (3) sửa các mismatch M1–M7, (4) chuẩn hóa design system theo Modern SaaS, (5) bổ sung test cho luồng quan trọng.
