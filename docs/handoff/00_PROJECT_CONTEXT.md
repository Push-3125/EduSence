# 00 — Bối cảnh dự án (Project Context)

> Người viết: Senior Frontend Architect (phân tích ngày 03/11/2026). Người thực thi: Argon.
> Quy ước: **[XM]** = sự thật đã xác minh (có bằng chứng), **[SL]** = suy luận, **[CXM]** = CHƯA XÁC MINH.
> Mọi đường dẫn tính từ gốc repo.

## 1. Sản phẩm

EduSense là hệ thống hỗ trợ **tự học** cho sinh viên đại học, có AI (Google Gemini): quản lý môn học/bài tập/lịch thi/lịch học, tài liệu học tập (upload → ingest → embedding pgvector), tóm tắt tài liệu, chat RAG theo tài liệu, sinh câu hỏi ôn tập, luyện tập và **chấm tự luận bằng AI**, kế hoạch học tập AI, thông báo, gói Free/Pro (thanh toán VietQR/SePay ở chế độ mock), trang quản trị. Không phải hệ thống quản lý đào tạo/điểm danh. (`AGENTS.md` §1)

Vai trò người dùng: `student`, `admin` (backend `require_admin` so sánh `role.lower() != "admin"` — `backend/app/api/v1/admin/users.py:29-38`) **[XM]**.

## 2. Tech stack thực tế

### Frontend (`frontend/`) — **[XM]** (đọc `frontend/package.json` + `node_modules/*/package.json`)

| Hạng mục | Thực tế | Ghi chú |
|---|---|---|
| Framework | Vue **3.5.44**, 100% `<script setup lang="ts">` | Không có Options API |
| Ngôn ngữ | TypeScript **6.0.3**, `vue-tsc --build` | Đã strict qua `@vue/tsconfig` |
| Build tool | Vite **8.3.5** + `@vitejs/plugin-vue` + `vite-plugin-vue-devtools` | Alias `@` → `src` |
| Router | vue-router **5.4.0**, history mode, lazy routes | `frontend/src/router/index.ts` |
| State | Pinia **4.1.0** (3 store: `auth`, `appearance`, `notifications`) | Setup-store style |
| HTTP | `fetch` tự viết, typed theo OpenAPI | `frontend/src/api/client.ts` |
| API types | Sinh tự động từ OpenAPI: `frontend/scripts/generate-api-types.mjs` → `frontend/src/api/schema.ts` | Không dùng openapi-typescript |
| CSS | Tailwind CSS **4.3.3** (`@tailwindcss/vite`), token trong `@theme` | `frontend/src/assets/main.css` |
| UI library | **Không có**. 17 component tự viết trong `frontend/src/components/common/` | Icon: Material Symbols qua Google Fonts CDN |
| Form/validation | Không thư viện; HTML5 + hàm thuần (`utils/password.ts`, `utils/documents.ts`) | Không có Zod |
| Test | Vitest **4.1.12** + @vue/test-utils **2.5.1** + jsdom | Không có Playwright, không có coverage provider |
| Lint/format | ESLint 10 + oxlint + Prettier | ⚠ script `lint` chạy `--fix` (ghi file) |
| Node | `^22.18.0 \|\| >=24.12.0` | |
| Env | `VITE_API_BASE_URL` (mặc định `http://localhost:8000`) | `frontend/.env.example` |

### Backend (`backend/`) — **[XM]**

FastAPI, layering `routers (app/api/v1) → services → repositories`, PostgreSQL 16 + pgvector, Redis, Celery worker, MinIO, Gemini qua `app/providers/gemini_adapter.py`. Auth: JWT Bearer (HS, PyJWT) + Argon2id; access token 15 phút, refresh token 7 ngày (`backend/app/core/config.py:23-24`). 117 operation (115 nghiệp vụ + 2 health) — xem `03_API_CONTRACT.md`.

## 3. Trạng thái Git (tại thời điểm phân tích) — **[XM]**

- Nhánh hiện tại: `frontend-v2`, tracking `origin/frontend-v2`, **working tree sạch** (`git status --porcelain` rỗng).
- 8 commit gần nhất (mới → cũ): `117b32e docs(frontend): rewrite README…`, `39f9110 feat(frontend): rebuild all screens on the Figma layouts`, `d407062`, `e9ccce9`, `bac34f2 feat(frontend): add design tokens…`, `4f006ee feat(frontend): add typed API client, auth store and route guards`, `bb002a5 Merge PR #4 optimize/backend`, `35b9729`.
- Nhánh `frontend-v2` **chưa merge vào `main`** (theo `frontend/README.md`). Không được push thẳng `main` (`AGENTS.md` §13).

## 4. Cách chạy / build / test

Toàn bộ chạy trên Windows PowerShell. ⚠ Máy này chặn `npm.ps1` (ExecutionPolicy) → dùng **`npm.cmd`** thay cho `npm`. Không dùng `&&`.

```powershell
# Backend + hạ tầng (từ gốc repo)
docker compose up -d

# Frontend (từ frontend/)
npm.cmd ci
npm.cmd run dev                     # http://localhost:5173
npm.cmd run test:unit -- --run      # unit test
npm.cmd run type-check              # vue-tsc --build
npm.cmd run build                   # type-check + vite build
npm.cmd run lint                    # ⚠ có --fix: CHỈ chạy khi chấp nhận file bị sửa
node scripts/generate-api-types.mjs # sinh lại schema.ts (backend phải chạy ở :8000)

# Backend (từ backend/) — Argon KHÔNG được sửa backend, chỉ chạy để đối chiếu
pytest -v ; ruff check . ; mypy .
```

### Kết quả baseline do tôi chạy (03/11/2026) — **[XM]**

| Lệnh | Kết quả |
|---|---|
| `npm.cmd run test:unit -- --run` | **10 file, 82/82 test pass** |
| `npm.cmd run type-check` | exit 0, không lỗi |
| `npm.cmd run lint` | **Không chạy** (có `--fix`, vi phạm ràng buộc không sửa source) |
| `npm.cmd run build` | **Không chạy** (tránh sinh `dist/`); type-check đã pass |
| Sinh OpenAPI từ `app.main:app` trong bộ nhớ rồi chạy bản sao generator → so với `schema.ts` | **Khớp 100%** (chỉ khác 1 dòng comment `/* eslint-disable */` đã bị xóa tay ở dòng 2) |
| Gọi API thật (runtime) | **Không thực hiện** — mọi trạng thái "VERIFIED" trong bộ tài liệu này là xác minh **tĩnh** (OpenAPI + đọc code router/service) |

## 5. Tài liệu & quy tắc liên quan Argon phải đọc

- `AGENTS.md` (quy tắc dự án, ưu tiên cao nhất sau yêu cầu trực tiếp của chủ dự án).
- `frontend/README.md` (trạng thái frontend-v2, danh sách lệch Figma, lỗi backend đã biết).
- `docs/DESIGN.md` (token thiết kế cũ — xem xung đột ở `07_RISKS_AND_BACKEND_ISSUES.md` R-01).
- `workflow/decisions.json`: `DECISION-PO-01` (Google OAuth) = **APPROVED**; `DECISION-PO-02` = **APPROVED ở chế độ mock payment** (50.000 VND/30 ngày, webhook SePay giả lập ở dev/test).
- Bộ tài liệu này: `01` → `08`.
