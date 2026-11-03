# 04 — Quyết định kiến trúc (Architecture Decision Records)

> Nguyên tắc xuyên suốt: **Ưu tiên giữ hạ tầng đang ổn định, không viết lại vô cớ.** Tuân thủ `AGENTS.md` §2 ("Do not replace or add to this stack without explicit approval").

---

## ADR-01: TypeScript & Vue 3 Composition API (`<script setup lang="ts">`)

- **Lựa chọn:** Giữ nguyên **TypeScript 6.0 + Vue 3.5 `<script setup lang="ts">`** với strict typing hiện tại (`@vue/tsconfig`).
- **Lý do:** Toàn bộ 100% codebase hiện tại đã là `<script setup lang="ts">`, `vue-tsc --build` pass 0 lỗi, và `apiRequest` đã suy kiểu tự động từ `schema.ts`.
- **Phương án đã loại:**
  - *Quay về JavaScript hoặc cho phép `any`*: Phá vỡ an toàn kiểu dữ liệu với OpenAPI schema và vi phạm quy tắc dự án.
  - *Options API / Class Component*: Đã lỗi thời trong hệ sinh thái Vue 3, tốn boilerplate.
- **Rủi ro & giảm thiểu:** Lỗi type phát sinh khi tách component/composable → chạy `npm.cmd run type-check` sau mỗi Work Package.

---

## ADR-02: Quản lý State (Pinia vs TanStack Query)

- **Lựa chọn:** **Giữ Pinia 4.1**, **KHÔNG thêm TanStack Query (`@tanstack/vue-query`)**. Thay vào đó, nâng cấp nhẹ composable `useAsync` hiện có và thêm Pinia store `catalog` (hoặc cache biến phạm vi) cho danh mục dùng chung (`courses`, `tags`).
- **Lý do:**
  1. `AGENTS.md` §2 cấm thêm thư viện vào stack khi chưa có phê duyệt rõ ràng.
  2. Ứng dụng hiện chỉ có 3 dependency runtime (`vue`, `vue-router`, `pinia`), rất gọn nhẹ.
  3. `useAsync` (23 dòng) đã giải quyết tốt bài toán "latest-run-wins", loading/error state. Chỉ cần bổ sung: hỗ trợ `AbortSignal`, truyền tham số, và hàm `mutate/reset`.
  4. Dữ liệu bị gọi trùng nhiều nhất giữa các màn hình là danh sách môn học (`useCourses()`) → chỉ cần thêm `invalidation/cache` đơn giản trong store hoặc composable mà không cần cả một query engine.
- **Phương án đã loại:**
  - *Thêm `@tanstack/vue-query`*: Dù mạnh về cache/SWR, nhưng đòi hỏi cài thêm dependency (vi phạm ràng buộc stack) và phải viết lại toàn bộ ~40 điểm gọi `useAsync` trên 24 view mà lợi ích thực tế không tương xứng.
  - *Đưa toàn bộ dữ liệu màn hình vào Pinia*: Làm phình store, giữ dữ liệu cũ không cần thiết trong bộ nhớ.
- **Rủi ro & giảm thiểu:** Đổi trang liên tục có thể fetch lại danh sách → chấp nhận được với lưu lượng sinh viên cá nhân; riêng `courses` được cache theo phiên và chỉ invalidate khi CRUD môn học.

---

## ADR-03: HTTP Client, Chuẩn hóa lỗi, Timeout & Cancel

- **Lựa chọn:** **Giữ `apiRequest` tự viết trên `fetch`** (`src/api/client.ts`), mở rộng backward-compatible:
  1. **Timeout & Cancel:** Thêm tùy chọn `signal?: AbortSignal` và `timeoutMs?: number` vào `apiRequest`. Mặc định: **15.000 ms** cho request thường; **60.000 ms** cho các endpoint AI đồng bộ (`/chat/conversations/{id}/messages`, `/question-banks/generate`, `/study-plans/generate`, `/practice/attempts/{id}/submit`). Khi timeout, ném `ApiError(0, 'TIMEOUT_ERROR', 'Yêu cầu quá thời gian chờ. Vui lòng thử lại.')`; khi bị hủy chủ động (đổi trang/gõ tìm kiếm mới), ném `ApiError(0, 'ABORTED', ...)` và `useAsync` bỏ qua không hiển thị lỗi.
  2. **Chuẩn hóa lỗi:** Vì backend trả `code: "HTTP_<status>"` cho hầu hết `HTTPException`, frontend phân loại lỗi theo:
     - `error.code === 'VALIDATION_ERROR'` (422 Pydantic): trích xuất mảng `details: [{ loc, msg, type }]` qua helper `extractFieldErrors(error)` để gắn lỗi vào đúng trường form (nếu khớp tên field), đồng thời có thông báo tổng quát tiếng Việt.
     - `error.status === 422` nhưng `code === 'HTTP_422'` (lỗi nghiệp vụ): ánh xạ các mẫu thông báo tiếng Anh phổ biến của backend sang tiếng Việt an toàn, fallback về câu tiếng Việt chuẩn.
     - `error.status === 429`: giữ nguyên logic đọc `retryAfter` (từ body `error.retry_after` hoặc header `Retry-After`).
     - `error.status >= 500`: luôn hiển thị thông báo tiếng Việt chung, **tuyệt đối không** hiển thị `error.message` gốc (vì `chat.py:480` có thể lộ chuỗi exception của Gemini).
- **Lý do:** Giữ nguyên 100% chữ ký hàm `apiRequest(path, method, options)` đang có mặt ở ~120 nơi, không phải cài Axios/ofetch.
- **Phương án đã loại:**
  - *Chuyển sang Axios hoặc ofetch*: Thêm dependency không cần thiết, mất cơ chế suy kiểu chặt với `schema.ts`.
- **Rủi ro & giảm thiểu:** Timeout quá ngắn làm đứt các yêu cầu AI đang chấm tự luận hoặc sinh đề → bắt buộc áp dụng mức 60s cho nhóm endpoint AI.

---

## ADR-04: Chiến lược Auth, Refresh Token, Session hết hạn, Route Guard & RBAC

- **Lựa chọn:** Giữ kiến trúc token hiện tại (access token trong RAM, refresh token trong `localStorage`/`sessionStorage` tùy `remember`) nhưng **sửa 4 lỗ hổng vận hành**:
  1. **`restoreSession()` phân biệt lỗi:** Chỉ xóa phiên (`clearSession()`) khi `/api/v1/auth/me` (sau khi đã thử refresh) trả về **401 hoặc 403**. Nếu gặp lỗi mạng (`status === 0`) hoặc lỗi máy chủ (`status >= 500`), giữ nguyên refresh token và hiển thị trạng thái mất kết nối kèm nút "Thử lại" thay vì đá người dùng về `/login`.
  2. **Thông báo khi phiên hết hạn:** Trong `setSessionExpiredHandler` (`main.ts`), đẩy một toast `"Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."` và điều hướng về `{ name: 'login', query: { redirect: currentRoute.fullPath } }` (tránh loop nếu đang ở trang guest).
  3. **Đồng bộ đa tab:** Lắng nghe sự kiện `window.addEventListener('storage', ...)` trên khóa `edusense.refresh_token`; nếu tab khác xóa token (logout), tab hiện tại gọi `clearSession()` và chuyển về `/login`.
  4. **RBAC:** Sửa `isAdmin` trong `stores/auth.ts` thành `user.value?.role?.toLowerCase() === 'admin'` để khớp chính xác với `require_admin` ở backend (`admin/users.py:33`). Giữ nguyên nguyên tắc: route guard chỉ phục vụ UX điều hướng, backend là nơi quyết định quyền thực sự.
- **Lý do:** Không được sửa backend để chuyển sang HttpOnly cookie trong phạm vi công việc này; do đó gia cố tối đa cơ chế Bearer hiện có.
- **Phương án đã loại:**
  - *Lưu access token vào `localStorage`*: Tăng bề mặt tấn công XSS mà không giải quyết vấn đề gì vì đã có luồng silent refresh khi tải trang.
  - *Chuyển sang HttpOnly Cookie*: Đòi hỏi sửa backend (`auth.py`, CORS), nằm ngoài phạm vi chỉ sửa frontend (đã ghi nhận vào `07_RISKS_AND_BACKEND_ISSUES.md`).
- **Rủi ro & giảm thiểu:** Nguy cơ XSS đọc được refresh token trong Web Storage → cấm tuyệt đối `v-html` với dữ liệu ngoài, giữ CSP/escaping mặc định của Vue.

---

## ADR-05: Cấu trúc thư mục mục tiêu (Hybrid Feature-based) & Quy tắc đặt tên

- **Lựa chọn:** Chuyển từ cấu trúc phẳng sang **Hybrid Feature-based** nhưng **giữ nguyên các đường dẫn cốt lõi đang ổn định** (`@/api/*`, `@/stores/*`, `@/router/*`, `@/layouts/*`, `@/components/common/*`, `@/utils/*`):

```text
frontend/src/
├── api/                  # GIỮ NGUYÊN: client.ts, tokens.ts, schema.ts (generated)
├── assets/               # GIỮ NGUYÊN: main.css (design tokens & base classes)
├── components/
│   └── common/           # Primitives dùng chung toàn cục (Button, ModalDialog, AsyncState, DataTable...)
├── composables/          # Composables hạ tầng dùng chung (useAsync, useToast, useConfirmAction, useJobPolling)
├── features/             # MỚI: Gom toàn bộ logic domain, sub-components, api wrappers theo nghiệp vụ
│   ├── auth/             # components/, composables/, auth.api.ts
│   ├── dashboard/        # components/, composables/
│   ├── academic/         # courses, assignments, exams, calendar, schedules (components/, composables/)
│   ├── documents/        # upload, tags, list, status polling (components/, composables/)
│   ├── summaries/        # generator, viewer, N+1 loader (components/, composables/)
│   ├── chat/             # message list, composer, scope picker, history (components/, composables/)
│   ├── assessment/       # question banks, practice attempt, rubric breakdown (components/, composables/)
│   ├── plans/            # PlanItemRow, week/course views, AI generator (components/, composables/)
│   ├── settings/         # profile, quota/payment polling, security, notifications, appearance
│   └── admin/            # users table/modals, stats/telemetry/quotas
├── layouts/              # GIỮ NGUYÊN: AppLayout.vue, AuthLayout.vue
├── router/               # GIỮ NGUYÊN: index.ts, guards.ts
├── stores/               # GIỮ NGUYÊN: auth.ts, appearance.ts, notifications.ts (+ courses cache)
├── utils/                # Hàm thuần không phụ thuộc Vue (format.ts, labels.ts, csv.ts, download.ts...)
└── views/                # MỎNG (< 180 dòng): chỉ lắp ghép layout + feature components, giữ nguyên đường dẫn cho router
```

- **Quy tắc đặt tên:**
  - Component Vue: `PascalCase.vue` (tối thiểu 2 từ, ví dụ `ChatComposer.vue`, `RubricBreakdown.vue`).
  - Composable: `use<Domain><Action>.ts` (`camelCase`, ví dụ `useDocumentPolling.ts`, `usePaymentQr.ts`).
  - Hàm/type/util: `camelCase.ts`.
  - Test: đặt cạnh mã nguồn trong `__tests__/<name>.spec.ts`.
- **Lý do:** Giữ `views/` làm điểm vào của `router/index.ts` giúp không phải sửa bảng route và tránh xung đột git lớn, trong khi vẫn rút toàn bộ phần "béo" (300–470 dòng/view) xuống `features/<domain>/`.
- **Phương án đã loại:**
  - *Xóa hẳn `views/`, dời toàn bộ route sang `features/*/pages/`*: Tạo git diff khổng lồ trên mọi file cùng lúc, dễ gãy lazy-import trong router mà không mang lại giá trị runtime.
- **Rủi ro & giảm thiểu:** Import vòng giữa `features/` → áp dụng quy tắc: `features/<A>` **không được** import từ `features/<B>`; cái gì dùng từ 2 feature trở lên phải đưa lên `components/common/`, `composables/` hoặc `utils/`.

---

## ADR-06: Styling & UI Components

- **Lựa chọn:** **Giữ Tailwind CSS v4 (`@tailwindcss/vite`) + hệ thống CSS custom properties trong `src/assets/main.css` + bộ component tự viết trong `src/components/common/`** (mở rộng các biến thể size/variant để xóa bỏ việc lạm dụng `!important` như `!p-5`, `!min-h-9`).
- **Lý do:**
  1. Codebase đã tuân thủ 100% không hard-code mã màu hex trong `*.vue`.
  2. `AppearanceView` đang hoạt động tốt nhờ cơ chế gán `data-theme="dark"`, `data-accent`, `data-contrast`, `--app-font-scale` trên `:root` (`src/stores/appearance.ts`).
  3. Không cài thêm thư viện UI ngoài (PrimeVue, Radix, HeadlessUI, shadcn-vue) theo đúng ràng buộc stack của `AGENTS.md`.
- **Phương án đã loại:**
  - *Cài thêm thư viện UI bên thứ ba*: Vi phạm `AGENTS.md` §2, làm nặng bundle và xung đột với hệ thống theme/accent/contrast tùy chỉnh sẵn có.
- **Rủi ro & giảm thiểu:** Phải tự đảm bảo a11y cho modal/dropdown → tiếp tục dùng phần tử HTML5 ngữ nghĩa (`<dialog>`, `<details>`, `<fieldset>`, `aria-*`) đã có sẵn trong `ModalDialog.vue` và `RowMenu.vue`.

---

## ADR-07: Chiến lược Kiểm thử (Testing) & Mức Coverage tối thiểu

- **Lựa chọn:**
  1. **Unit & Component Test:** Giữ **Vitest + `@vue/test-utils` + `jsdom`**. Không bắt buộc cài thêm thư viện mới nếu chưa được duyệt; nếu được phép cài devDependency, chỉ thêm `@vitest/coverage-v8` để đo coverage.
  2. **Mức kiểm thử bắt buộc (Definition of Done cho Argon):**
     - Giữ toàn bộ **82/82 test hiện có** luôn xanh.
     - Mọi logic trong `src/api/`, `src/router/`, `src/stores/`, `src/utils/`, `src/composables/` phải có unit test (mục tiêu **≥ 85% line coverage** cho các thư mục này).
     - Bổ sung **component/integration test với `@vue/test-utils`** (mock `fetch`) cho tối thiểu **8 luồng trọng yếu** đang thiếu test:
       1. `ChatView` (gửi tin nhắn, xử lý lỗi 429/500, không hiểu nhầm 404 là rỗng ngữ cảnh, hiển thị disclaimer).
       2. `DocumentsView` (validate upload, lọc, polling khi có tài liệu `pending/processing`).
       3. `SummariesView` (tạo tóm tắt async, poll job, mở đúng `result_payload.summary_id`).
       4. `QuestionsView` & `PracticeView` (nộp bài, hiển thị kết quả và `rubric_breakdown`).
       5. `PlansView` (tạo kế hoạch, accept/complete/reopen item).
       6. `QuotaView` (tạo QR, poll trạng thái thanh toán, dừng poll khi unmount).
       7. `AdminUsersView` (lọc, khóa/mở tài khoản có lý do, đổi gói).
       8. `auth.restoreSession()` (phân biệt 401/403 với lỗi mạng/500).
  3. **Lệnh kiểm tra chỉ đọc:** Thêm script `"lint:check": "oxlint . && eslint ."` (hoặc chạy riêng từng lệnh trong PowerShell) không có `--fix` để dùng trong bước verify.
- **Lý do:** Playwright chưa có trong `node_modules` và backend hiện bị chặn ở khâu ingest tài liệu nên E2E toàn trình cho AI chưa thể chạy thật; đầu tư vào integration test ở tầng component với mock `fetch` sát schema thực tế mang lại độ tin cậy cao nhất ngay lúc này.
- **Phương án đã loại:**
  - *Cài Playwright ngay trong lúc refactor*: Vi phạm quy tắc không tự ý thêm dependency khi chưa xin phép và không giải quyết được việc worker backend chưa chạy ingest.

---

## ADR-08: Chiến lược Migrate an toàn (Incremental Strangler)

- **Lựa chọn:** Thực thi theo **8 Work Package (WP-0 → WP-7)** độc lập, tuần tự (chi tiết trong `06_REFACTOR_PLAN.md`). Sau **mỗi** Work Package:
  1. `npm.cmd run type-check` phải exit `0`.
  2. `npm.cmd run test:unit -- --run` phải pass 100%.
  3. `npm.cmd run build-only` phải thành công.
  4. Không có file mồ côi hay route bị gãy.
- **Thứ tự ưu tiên:**
  1. **WP-0 / WP-1 (Nền tảng):** Gia cố `api/client.ts` (timeout, abort, chuẩn hóa lỗi 422/5xx), `stores/auth.ts` (`restoreSession`, `isAdmin`, cross-tab logout) — không phá vỡ chữ ký hàm cũ.
  2. **WP-2 (Design System & Primitives):** Tinh chỉnh token `main.css` và các component trong `components/common/` (thêm prop `size`, `padding`, `variant` để bỏ dần `!important`) — giữ tương thích ngược với các class hiện tại.
  3. **WP-3 (Sửa các Mismatch M1–M7 & AI Workspace):** Sửa lỗi logic nghiêm trọng ở `ChatView`, `SummariesView`, `PracticeView`, `DocumentsView` đồng thời tách thành feature module.
  4. **WP-4 → WP-6 (Tách các View còn lại):** Nhóm Học tập (`academic`, `plans`, `dashboard`), Nhóm Cài đặt (`settings`), Nhóm Quản trị (`admin`).
  5. **WP-7 (Dọn dẹp & Kiểm định cuối):** Thu gọn khối "Chưa khả dụng", hoàn thiện bộ test hồi quy, đối chiếu toàn bộ `02_FEATURE_INVENTORY.md`.
- **Lý do:** Đảm bảo ứng dụng luôn chạy được sau mỗi bước; nếu dừng ở bất kỳ WP nào thì phần đã làm vẫn hoàn chỉnh và an toàn để merge.
