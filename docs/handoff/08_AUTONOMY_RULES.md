# 08 — Quy tắc Tự chủ cho Argon (Autonomy Rules)

> Tài liệu này phân định ranh giới rõ ràng giữa những việc **Argon được phép tự quyết định và làm ngay** với những việc **Argon bắt buộc phải dừng lại hoặc ghi nhận** mà không được tự ý thực hiện.

---

## 1. Những tình huống Argon ĐƯỢC TỰ QUYẾT (kèm cách quyết chuẩn)

| # | Tình huống | Quyết định chuẩn (Argon cứ thế thực hiện) |
|---|---|---|
| **A-01** | Một file trong `src/views/*.vue` dài hơn 180 dòng hoặc chứa cả modal, bảng, bộ lọc và logic gọi API. | **Tự động tách** phần sub-component và composable sang `src/features/<domain>/components/` và `src/features/<domain>/composables/`. Giữ file gốc trong `src/views/*.vue` làm vỏ lắp ghép để không phải sửa đường dẫn trong `router/index.ts`. |
| **A-02** | Tên và ranh giới chi tiết của các file con bên trong `src/features/<domain>/`. | Tự đặt tên theo quy ước trong `04_ARCHITECTURE_DECISIONS.md` (ADR-05): component `PascalCase.vue` (≥ 2 từ), composable `use<Name>.ts`. Miễn là không tạo import vòng giữa hai thư mục `features/` khác nhau. |
| **A-03** | Bắt gặp các class ghi đè `!important` của Tailwind như `!p-5`, `!p-4`, `!min-h-9`, `!text-xs`, `!size-8`. | Thay thế bằng các biến thể class chuẩn vừa định nghĩa trong `main.css` (`.btn-sm`, `.btn-icon-sm`, `.card` mặc định `p-5`) hoặc thêm prop `padding`/`size` vào component chung trong `src/components/common/`. |
| **A-04** | Bắt gặp cấu trúc `.card` lồng bên trong một `.card` khác, hoặc có quá nhiều badge/chip trên 1 dòng. | Chuyển khối con bên trong thành khung nền phẳng `rounded-field bg-muted/60 p-3.5` hoặc danh sách chia vạch `divide-y divide-line` (không shadow). Giữ tối đa 2 chip quan trọng nhất trên mỗi dòng. |
| **A-05** | Bắt gặp các khối tính năng "Chưa khả dụng" (do backend chưa có API) chiếm nhiều diện tích trên trang (`SecurityView`, `NotificationSettingsView`, `ProfileView`). | Gom chúng vào một phần tử `<details>` thu gọn ở cuối trang với tiêu đề rõ ràng *"Tính năng đang phát triển (Chưa khả dụng trên máy chủ)"* theo `05_DESIGN_SPEC.md` §4.5. **Tuyệt đối không xóa bỏ hoàn toàn** và **không bịa dữ liệu giả**. |
| **A-06** | Backend trả lỗi 400 / 409 / 422 với chuỗi `message` tiếng Anh trong `ApiError`. | Bổ sung quy tắc ánh xạ sang thông báo tiếng Việt tương ứng trong `src/utils/format.ts` (`errorMessage` / `extractFieldErrors`), kèm unit test trong `src/utils/__tests__/utils.spec.ts`. |
| **A-07** | Cần kiểm tra kiểu của dữ liệu động như `job.result_payload` (`Record<string, unknown> \| null`) hoặc `question.options` (`unknown[] \| null`). | Viết hàm **type guard thuần TypeScript** (dùng `typeof`, `Array.isArray`, `'key' in obj`). **Tuyệt đối không dùng `any` hoặc `as any`.** |
| **A-08** | Lệnh `npm` trong PowerShell bị chặn bởi ExecutionPolicy (`npm.ps1 cannot be loaded`). | Luôn gọi **`npm.cmd`** thay cho `npm`, và chạy từng lệnh riêng biệt (không nối bằng `&&`). |
| **A-09** | Cần viết thêm unit test hoặc component test cho các module vừa tách. | Tự tạo file `*.spec.ts` trong thư mục `__tests__/` cạnh module đó, dùng Vitest + `@vue/test-utils` + mock `globalThis.fetch` giống mẫu có sẵn ở `src/api/__tests__/client.spec.ts` và `src/views/auth/__tests__/LoginView.spec.ts`. |

---

## 2. Những tình huống Argon PHẢI DỪNG LẠI / KHÔNG ĐƯỢC TỰ LÀM

| # | Tình huống | Hành động bắt buộc |
|---|---|---|
| **S-01** | **Xóa bất kỳ file, thư mục, dữ liệu hoặc tài nguyên nào** (kể cả file cũ sau khi đã tách code). | **DỪNG LẠI & XIN PHÉP NGƯỜI DÙNG.** Quy tắc tối cao (`Strict No-Delete Rule` trong Global Rules): tuyệt đối không xóa bất kỳ file nào nếu chưa có xác nhận trực tiếp từ người dùng. Thay vì xóa file cũ, hãy giữ file đó làm re-export hoặc vỏ mỏng. |
| **S-02** | **Sửa bất kỳ file nào trong `backend/`, `migrations/`, `docker-compose.yml`, `.env`.** | **CẤM TUYỆT ĐỐI.** Backend là read-only. Nếu phát hiện thêm lỗi backend ngoài danh sách trong `07_RISKS_AND_BACKEND_ISSUES.md`, chỉ ghi bổ sung vào file `07` và làm workaround phía frontend. |
| **S-03** | **Cài thêm hoặc nâng cấp package trong `frontend/package.json`** (`dependencies` hoặc `devDependencies`). | **CẤM TỰ Ý CHẠY `npm install <pkg>`.** `AGENTS.md` §2 quy định không thêm/thay thế stack khi chưa có phê duyệt rõ ràng. Toàn bộ kế hoạch từ WP-0 đến WP-7 đã được thiết kế để hoàn thành 100% chỉ với các package hiện có trong `node_modules`. |
| **S-04** | **Sửa tay file `frontend/src/api/schema.ts`.** | **CẤM SỬA TAY.** Đây là file sinh tự động từ OpenAPI (`scripts/generate-api-types.mjs`) và hiện đã khớp 100% với backend. |
| **S-05** | **Đổi path hoặc `name` của route trong `frontend/src/router/index.ts`, hoặc bỏ hỗ trợ các query param hiện có (`?redirect`, `?course`, `?document`, `?ask`, `?q`).** | **CẤM THAY ĐỔI.** Các đường dẫn này là hợp đồng điều hướng của ứng dụng (xem `02_FEATURE_INVENTORY.md` §1). |
| **S-06** | **Bịa ra API endpoint mới, giả lập dữ liệu thống kê, hoặc tự trả lời AI ở phía client khi backend lỗi/chưa hỗ trợ.** | **CẤM TUYỆT ĐỐI.** Không được làm giả số liệu để giao diện trông "đẹp" hơn. |
| **S-07** | **Thao tác Git hoặc Docker có tính phá hủy / triển khai:** `git push origin main`, `git push --force`, `git reset --hard`, `docker compose down -v`. | **CẤM TUYỆT ĐỐI** (`AGENTS.md` §6 & §13). Chỉ làm việc trên nhánh `frontend-v2` (hoặc nhánh feature được chỉ định). |
| **S-08** | Một bài test hiện có trong 82 test bị fail sau khi sửa code, hoặc `vue-tsc` báo lỗi kiểu. | **Không được bỏ qua (`it.skip`), không được xóa `expect`, không được dùng `@ts-ignore` / `as any` để vượt qua.** Phải tìm nguyên nhân gốc và sửa đúng hợp đồng kiểu trước khi chuyển sang Work Package tiếp theo. |
