# DEVIATIONS — Độ lệch so với Tài liệu Bàn giao (`docs/handoff/`)

Tài liệu này ghi nhận mọi điểm điều chỉnh hoặc độ lệch giữa thực tế triển khai trên nhánh `refactor/frontend-modern-saas` và bộ tài liệu bàn giao trong `docs/handoff/00_PROJECT_CONTEXT.md` → `08_AUTONOMY_RULES.md`.

---

## 1. Tổng quan đối chiếu

| Hạng mục trong `docs/handoff/` | Trạng thái thực thi | Ghi chú |
|---|---|---|
| **ADR-01**: Giữ nguyên Vue 3.5 + TypeScript 5.9 + `<script setup lang="ts">` | Tuân thủ 100% | Không dùng `any`, toàn bộ component mới và cũ pass `vue-tsc --build`. |
| **ADR-02**: Pinia + Composable (`useAsync`, `useCourses` có session cache) | Tuân thủ 100% | Đã bổ sung `cachedCourses`, `inFlightPromise` và `invalidateCourses()` trong `src/composables/useCourses.ts`. |
| **ADR-03**: Typed `fetch` client + `AbortController` + `timeoutMs` + chuẩn hóa lỗi 422/5xx | Tuân thủ 100% | `DEFAULT_TIMEOUT_MS = 15_000`, `AI_TIMEOUT_MS = 60_000`, `extractFieldErrors()` và dịch thông báo lỗi sang tiếng Việt. |
| **ADR-04**: Auth resilience (`restoreSession`), RBAC case-insensitive, cross-tab `storage` sync | Tuân thủ 100% | Chỉ xóa token khi `401`/`403`; giữ token khi lỗi mạng/5xx; đồng bộ đăng xuất đa tab. |
| **ADR-05**: Bảo toàn `src/views/*.vue` (tuân thủ Strict No-Delete Rule) và tách sub-components sang `src/features/<domain>/` | Tuân thủ 100% | Không xóa bất kỳ file nào trong repo; tạo 19 file mới trong `src/features/**` và `src/views/**/__tests__/`. |
| **ADR-06**: Design tokens trong `src/assets/main.css` (zero hex trong `*.vue` / `*.ts`) | Tuân thủ 100% | Đã thêm `--color-warning`, `--color-info`, `.card-flat`, `.btn-sm`, `.btn-lg`, `.btn-icon-sm`, `.chip-warning`, `.chip-info`. |
| **ADR-07**: Unit & Component tests bằng Vitest + `@vue/test-utils` | Tuân thủ 100% | Tăng từ 82 tests (10 files) lên **96 tests (14 files)**; toàn bộ pass. |
| **ADR-08**: Thực thi tuần tự từ `WP-0` đến `WP-7` với atomic commits | Tuân thủ 100% | Mỗi Work Package được kiểm thử và commit độc lập trên nhánh `refactor/frontend-modern-saas`. |

---

## 2. Chi tiết các điều chỉnh nhỏ trong quá trình thực thi

### DEV-01 — Kiểu prop `subscription` trong `DashboardBottomPanels.vue`
- **Bối cảnh:** Khi tách `DashboardBottomPanels.vue` từ `DashboardView.vue` ở `WP-4`, ban đầu định nghĩa prop `subscription: Schemas['UserSubscriptionResponse']`.
- **Thực tế trong `src/api/schema.ts`:** Schema tự sinh từ OpenAPI đặt tên DTO là `SubscriptionData` (không phải `UserSubscriptionResponse`).
- **Xử lý:** Định nghĩa kiểu cấu trúc tường minh (`{ plan_code: string; plan_name: string; is_active: boolean; ends_at?: string | null }`) khớp chính xác với `Schemas['SubscriptionData']` để component vừa độc lập vừa pass `vue-tsc --build`.

### DEV-02 — Sử dụng script `npm.cmd` trên Windows PowerShell
- **Bối cảnh:** Tài liệu `AGENTS.md` và `06_REFACTOR_PLAN.md` ghi lệnh `npm run ...`.
- **Thực tế môi trường:** Windows PowerShell chặn thực thi `npm.ps1` do `ExecutionPolicy`.
- **Xử lý:** Sử dụng `npm.cmd run ...` cho mọi bước kiểm tra (`lint:check`, `lint:eslint-check`, `type-check`, `test:unit`, `build`). Bản chất công cụ chạy bên dưới hoàn toàn giống nhau.

### DEV-03 — Không có sai lệch về API Contract
- Đã đối chiếu trực tiếp `frontend/src/api/schema.ts` với `app.openapi()` của FastAPI backend: khớp **100%** (82 paths, 184 schemas). Không phát hiện bất kỳ sai lệch nào giữa `03_API_CONTRACT_MAP.md` và mã nguồn backend thực tế.
