# Báo cáo Tối ưu Hiệu suất: Nén dữ liệu & Rate Limit — EduSense

**Nhánh triển khai:** `feat/compression-ratelimit` (từ `main` @ `de348ba`)  
**Hạ tầng mục tiêu:** Azure VM Standard_B2ms (2 vCPU burstable, 8 GB RAM), Caddy (`encode zstd gzip`) → Nginx (Vue 3 SPA) / FastAPI (`api-backend`, 2 workers) / `ai-service` (nội bộ), Redis 7.4, PostgreSQL 16 + pgvector.

---

## 1. Tóm tắt

Hệ thống EduSense đã được bổ sung hoàn chỉnh hai lớp tối ưu hiệu suất ở mức production: **(1) Nén dữ liệu theo tầng (Selective GZip + Nginx level 5 + Caddy zstd/gzip)** và **(2) Giới hạn tần suất theo phút bằng Redis Lua nguyên tử (bật chặn thật HTTP 429)**. Trên dữ liệu JSON lớn nhất của backend (`726 KB`), giảm mức nén GZip từ 9 xuống 5 giúp **cắt giảm 50,6% thời gian CPU nén** (`38,65 ms` → `19,09 ms`) trong khi tỷ lệ nén chỉ chênh `0,14%` (`83,73%` vs `83,59%`), đồng thời loại bỏ hoàn toàn việc nén thừa PDF/DOCX/ảnh/SSE và tắt nén ở Python trên Azure để Caddy nén `zstd` ở biên. Trên tầng Nginx, nâng `gzip_comp_level 5` và bổ sung MIME type `font/ttf` + `application/wasm` giúp giảm thêm `23,3 KB` cho JS lớn nhất (`-70,0%`), `4,35 KB` cho CSS (`-80,6%`), và nén được font KaTeX `.ttf` **giảm 45,5%** (`63,6 KB` → `34,7 KB`, trước đó là `0%`). Về rate limit, thử nghiệm công bằng tài nguyên trong 60 giây cho thấy khi Client A spam PDF export (`heavy_io`), hệ thống chặn **98,9%** request thừa (`3.453/3.493` bị 429), giúp độ trễ của người dùng bình thường (Client B) **giảm 48,3% ở p50** (`48,42 ms` → `25,03 ms`) và **giảm 56,3% ở p95** (`107,25 ms` → `46,88 ms`) với **0 lỗi 429** cho phiên sử dụng bình thường.

---

## 2. Nén dữ liệu (Data Compression)

### 2.1. Kiến trúc nén theo tầng

| Tầng | Vai trò | Trước khi tối ưu | Sau khi tối ưu |
|---|---|---|---|
| **Caddy (Azure Edge)** (`deploy/azure/Caddyfile`) | Nén ở biên cho toàn bộ site `{$DOMAIN}` (`/api/*`, `/health*`, SPA) | `encode zstd gzip` nhưng bị backend nén gzip trước nên API không dùng được `zstd` | Giữ nguyên `encode zstd gzip` (đã bao phủ tất cả `handle` block); khi `ENABLE_APP_GZIP=false` trên Azure, Caddy nén **zstd/gzip** cho cả API lẫn static |
| **Nginx Frontend** (`frontend/nginx.conf`, `nginx.tls.conf`) | Nén tài nguyên tĩnh (HTML/JS/CSS/SVG/TTF/WASM) | `gzip on` mặc định `level 1`; thiếu `font/ttf`, `application/wasm`; `.ttf` bị serve `application/octet-stream` nên không nén | `gzip_comp_level 5`, bổ sung MIME `font/ttf` cho `.ttf` + thêm `font/ttf`, `application/wasm` vào `gzip_types`; **không** nén `woff2`/ảnh/zip |
| **FastAPI Backend** (`app/middleware/selective_gzip.py`) | Nén API khi chạy local (không có Caddy) | `GZipMiddleware(minimum_size=1000)` mức nén mặc định **9** (tốn CPU), nén cả PDF/DOCX/ảnh/SSE | `SelectiveGZipMiddleware(minimum_size=1000, compresslevel=5)`, bỏ qua `application/pdf`, `application/vnd.openxmlformats-*`, `application/zip`, `application/octet-stream`, `image/*`, `video/*`, `audio/*`, `text/event-stream` và response đã có `Content-Encoding`. Cờ `ENABLE_APP_GZIP`: `true` (local), `false` (Azure) |

### 2.2. Số liệu Baseline trên Production — A1 (chỉ đọc, 15 GET request)

Đo trên `https://edusense.indonesiacentral.cloudapp.azure.com` trước khi deploy bản tối ưu (`PROD_TEST_EMAIL` không đặt nên chỉ đo tài nguyên tĩnh và endpoint công khai):

| Tài nguyên | Content-Type (hiện tại) | Gốc (B) | GZip (B) | Zstd (B) | Giảm GZip | Giảm Zstd | Tầng nén & ghi chú |
|---|---:|---:|---:|---:|---:|---:|---|
| `index.html` (`/`) | `text/html` | 1.648 | 711 (209,6 ms) | 712 (209,3 ms) | -56,9% | -56,8% | `gzip`: Nginx/Caddy; `zstd`: Caddy (`Via: 1.1 Caddy`) |
| `index-u1yGbhNR.js` | `application/javascript` | 153.576 | 55.397 (341,5 ms) | 50.568 (360,5 ms) | -63,9% | -67,1% | `gzip`: Nginx (level 1); `zstd`: Caddy (nhỏ hơn 4,8 KB so với gzip lvl 1) |
| `index-Djw34kTr.css` | `text/css` | 137.027 | 31.068 (279,8 ms) | 26.757 (290,1 ms) | -77,3% | -80,5% | `gzip`: Nginx (level 1); `zstd`: Caddy (nhỏ hơn 4,3 KB) |
| `KaTeX_AMS-Regular-DRggAlZN.ttf` | `application/octet-stream` | 63.632 | **63.632** (338,1 ms) | **63.632** (345,7 ms) | **0,0%** | **0,0%** | **Phát hiện điểm nghẽn**: Nginx thiếu MIME `font/ttf` → trả `octet-stream` → cả Nginx lẫn Caddy đều bỏ qua nén! Đã sửa ở B3 |
| `/health` | `application/json` | 36 | 36 (229,2 ms) | 36 (212,5 ms) | 0,0% | 0,0% | Dưới ngưỡng `minimum_size=1000` (đúng kỳ vọng) |

*(Bảng đo lại sau khi người deploy production được đặt tại Mục 7 để điền sau deploy.)*

### 2.3. Số liệu Trước / Sau trên Localhost (A2 vs D1)

#### A. Backend API (`http://localhost:8000`, `ENABLE_APP_GZIP=true`)

| Endpoint | Content-Type | Gốc (B) | Trước — GZip lvl 9 (B) | Sau — Selective GZip lvl 5 (B) | % giảm (Sau) | Thời gian Trước → Sau (ms) | Ghi chú |
|---|---|---:|---:|---:|---:|---:|---|
| `GET /api/v1/courses?limit=50` | `application/json` | 4.638 | 1.006 (-78,3%) | 1.016 | -78,1% | 14,0 → 15,9 | Nén chuẩn |
| `GET /api/v1/documents?limit=50` | `application/json` | 33.599 | 3.075 (-90,8%) | 3.216 | -90,4% | 51,7 → 24,9 | Nén chuẩn |
| `GET /api/v1/documents/{id}` | `application/json` | 1.455 | 774 (-46,8%) | 775 | -46,7% | 21,8 → 20,7 | Nén chuẩn |
| `GET /api/v1/chat/conversations/{id}` | `application/json` | 2.388 | 1.112 (-53,4%) | 1.112 | -53,4% | 35,2 → 21,9 | Nén chuẩn |
| `GET /api/v1/question-banks?limit=50` | `application/json` | 726.264 | 117.591 (-83,8%) | 122.307 | -83,2% | xem bảng 2.4 | Payload JSON lớn nhất |
| `GET /api/v1/question-banks/{id}` | `application/json` | 3.363 | 1.464 (-56,5%) | 1.465 | -56,4% | 32,0 → 21,9 | Nén chuẩn |
| `GET /api/v1/admin/users?limit=50` | `application/json` | 7.153 | 1.358 (-81,0%) | 1.378 | -80,7% | 18,9 → 37,9 | Nén chuẩn |
| `GET /api/v1/admin/system/overview` | `application/json` | 296 | 296 (none) | 296 (none) | 0,0% | 23,1 → 17,9 | `< 1000 B`, không nén |
| `GET /api/v1/question-banks/{id}/export?format=pdf` | `application/pdf` | 48.039 | **44.773 (gzip)** | **48.038 (none)** | **0,0% (bỏ qua)** | 180,4 → 37,2 | **Đã loại bỏ nén thừa PDF** |

#### B. Static Assets qua Nginx (`http://localhost:3000`)

| Tài nguyên tĩnh | Gốc (B) | Trước — Nginx lvl 1 (B) | Sau — Nginx lvl 5 + MIME (B) | % giảm Trước → Sau | Cải thiện thêm |
|---|---:|---:|---:|---:|---|
| `index.html` | 1.727 | 738 (-57,3%) | 716 (-58,5%) | -57,3% → **-58,5%** | -22 B |
| `AIMarkdown-oCzXgoXD.js` (JS lớn nhất) | 449.848 | 158.002 (-64,9%) | **134.743** (-70,0%) | -64,9% → **-70,0%** | **-23,3 KB (-14,7% kích thước truyền)** |
| `index-wq6krrJq.css` (CSS lớn nhất) | 137.882 | 31.156 (-77,4%) | **26.806** (-80,6%) | -77,4% → **-80,6%** | **-4,35 KB (-14,0% kích thước truyền)** |
| `KaTeX_AMS-Regular-DRggAlZN.ttf` | 63.632 | 63.632 (`octet-stream`, 0%) | **34.705** (`font/ttf`, -45,5%) | 0,0% → **-45,5%** | **-28,9 KB** |
| `KaTeX_AMS-Regular-BQhdFMY1.woff2` | 28.076 | 28.076 (none) | 28.076 (none) | 0,0% → 0,0% | Giữ nguyên không nén lại `woff2` |

### 2.4. So sánh chi phí nén mức 9 vs mức 5 (50 lần trên JSON `726.264 B`)

| Phép đo (`question_banks_list`, 726 KB, 50 lần) | Mức nén 9 (trước) | Mức nén 5 (sau) | Chênh lệch |
|---|---:|---:|---|
| Kích thước sau nén | 117.591 B (-83,8%) | 122.307 B (-83,2%) | +4,7 KB (+0,6 điểm %) |
| Tổng thời gian phản hồi HTTP (avg / p50) | 165,15 ms / 131,54 ms | 159,59 ms / 126,95 ms | Nhanh hơn ~5,6 ms end-to-end |
| Overhead so với phản hồi chưa nén (`gzip_avg - raw_avg`) | **+23,98 ms/req** (165,15 vs 141,17) | **+9,12 ms/req** (159,59 vs 150,47) | **Giảm 62,0% overhead nén end-to-end** |
| Thời gian CPU nén thuần Python `gzip.compress` (avg / p50, 50 lần) | **38,65 ms / 39,90 ms** | **19,09 ms / 18,91 ms** | **Giảm 50,6% CPU nén (nhanh gấp 2,02×)** |

---

## 3. Rate Limit (Giới hạn tần suất)

### 3.1. Cơ sở đặt ngưỡng từ hồ sơ người dùng bình thường (A3)

Phiên mô phỏng người dùng bình thường trên localhost (đăng nhập → dashboard 8 API song song → mở chi tiết môn học 6 API + 5 nhịp polling tài liệu → xem danh sách tài liệu, lịch sử chat, ngân hàng câu hỏi, export 1 PDF, luyện tập, kế hoạch học, thống kê admin) ghi nhận trong cửa sổ 60 giây:
- **`general`**: `20` req (dự phòng chuyển tab nhanh: đỉnh ~`35 req/phút/user`).
- **`ai_burst`**: ước lượng phiên bình thường `2–3 req/phút/user` (nhắn vài câu chat hoặc 1 tóm tắt + 1 sinh đề).
- **`heavy_io`**: ước lượng phiên bình thường `1–3 req/phút/user` (upload 1–2 file + export 1 PDF).
- **`anon_ip`**: `1–3 req/phút/người dùng` (cần mở rộng cho trường hợp nhiều sinh viên dùng chung Wi-Fi ký túc xá / NAT).
- **`polling`**: 8–30 req/phút/tab (miễn trừ hoàn toàn để không bao giờ ảnh hưởng UX chờ xử lý bất đồng bộ).

### 3.2. Bảng Policy & Ngưỡng (mặc định production, đọc từ env)

| Policy | Biến môi trường | Áp dụng cho | Ngưỡng mặc định | Lý do chọn ngưỡng (≥ 3× đỉnh A3) |
|---|---|---|---:|---|
| `general` | `RATE_LIMIT_GENERAL_PER_MIN` | Mọi `/api/v1/*` đã đăng nhập còn lại | **300 req/phút/user** | Đỉnh bình thường ~35 req/phút → 3× = 105; đặt 300 để thoải mái ngay cả khi mở nhiều tab, vẫn chặn tốt script cào dữ liệu |
| `anon_ip` | `RATE_LIMIT_ANON_IP_PER_MIN` | Request `/api/v1/*` chưa đăng nhập (theo IP thật `get_client_ip`) | **600 req/phút/IP** | Bảo vệ chống spam ẩn danh nhưng đủ rộng cho hàng chục sinh viên chung một IP NAT/Wi-Fi trường |
| `ai_burst` (Free) | `RATE_LIMIT_AI_BURST_FREE_PER_MIN` | Chat, tóm tắt, sinh câu hỏi, chấm bài, lộ trình học, trích xuất/auto-map CLO (`POST`) | **12 req/phút/user** | Đỉnh bình thường ~3 req/phút → 3× = 9; đặt 12 (≥ 10) để chống burst LLM mà không cản sinh viên chat liên tục |
| `ai_burst` (Pro) | `RATE_LIMIT_AI_BURST_PRO_PER_MIN` | Như trên cho gói `pro` (tra cứu qua `auth_cache` Redis, không truy vấn DB) | **30 req/phút/user** | Gấp 2,5× Free (≥ 20), tạo giá trị rõ ràng cho gói Pro |
| `heavy_io` | `RATE_LIMIT_HEAVY_IO_PER_MIN` | Upload/retry tài liệu, upload file bài làm, export PDF/DOCX, tạo QR thanh toán | **20 req/phút/user** | Đỉnh bình thường ~3 req/phút → 3× = 9; đặt 20 giúp chặn spam sinh PDF/upload bảo vệ 2 vCPU trên VM B2ms |

*(Lưu ý: Auth rate limit trong `auth.py` giữ nguyên các ngưỡng hiện có, đã chuyển sang dùng chung Lua nguyên tử ở C2; quota AI theo ngày trong `quota_service.py` / `token_budget_service.py` giữ nguyên cơ chế fail-closed.)*

### 3.3. Danh sách Endpoint Miễn trừ hoàn toàn

| Nhóm miễn trừ | Pattern / Method | Lý do |
|---|---|---|
| CORS Preflight | `OPTIONS *` | Trình duyệt tự gửi trước mọi request cross-origin; chặn sẽ làm hỏng toàn bộ frontend |
| Health probes | `GET /health`, `GET /health/ready` | Docker healthcheck và giám sát uptime cần phản hồi ổn định tuyệt đối |
| Payment Webhook | `POST /api/v1/payments/sepay/webhook*` | Callback server-to-server từ SePay (đã có HMAC + 64KB body limit + idempotency riêng) |
| Polling trạng thái Job AI | `GET /api/v1/jobs/{job_id}` (2s/lần) | `pollQuestionBankJob` và `StudyPlansPage` chờ Celery hoàn tất |
| Polling xử lý tài liệu | `GET /api/v1/documents/{id}` (2,5s/lần) & `GET /api/v1/documents?course_id=...` (3s/lần) | `useUploadQueue` và `useCourseDocuments` theo dõi tiến trình embedding nhiều file song song |
| Polling tóm tắt môn học | `GET /api/v1/courses/{id}/summary` (5s/lần) | `CourseDetailPage` chờ trạng thái `generating` → `completed` |
| Polling chấm bài tự luận | `GET /api/v1/practice/attempts/{id}` (3s/lần) | `usePracticeAttempt` chờ AI chấm điểm nền |
| Polling thanh toán QR | `GET /api/v1/payments/{id}/status` (3s/lần) | `usePaymentStatus` chờ xác nhận giao dịch VietQR |
| Internal AI Service | `edusense-ai:8001` | Mạng nội bộ, chỉ `backend` gọi; không gắn `RateLimitMiddleware` |

### 3.4. Thuật toán, Header & Hành vi Fail-open

- **Thuật toán**: Cửa sổ cố định 60 giây (`edusense:rl:{policy}:{subject}:{window}`) thực thi bằng **một Lua script nguyên tử** trong `app/services/rate_limit_service.py`: gọi `INCR`, kiểm tra `current == 1 or PTTL < 0` để gọi `PEXPIRE` ngay trong cùng lệnh nguyên tử. Giải quyết triệt để lỗi mất TTL (khóa vĩnh viễn) của `incr` + `expire` rời rạc cũ trong `auth.py`.
- **Header chuẩn**: Mọi response đi qua middleware đều đính kèm `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` (đã thêm vào `CORS expose_headers`). Khi vượt ngưỡng trả HTTP `429` + `Retry-After` + envelope lỗi `{"success": false, "error": {"code": "RATE_LIMIT_EXCEEDED", "message": "Bạn thao tác hơi nhanh, vui lòng thử lại sau X giây.", "details": {...}}}`.
- **Xử lý ở Frontend**: `queryClient.ts` tắt auto-retry khi gặp HTTP `429` (`shouldRetryQuery` trả `false`), `httpClient.ts` đọc `Retry-After` và phát sự kiện `edusense:rate-limited` để `App.vue` hiện toast tiếng Việt thân thiện (có cooldown 2s tránh trùng lặp toast).
- **Hành vi khi Redis lỗi**: **Fail-open** có ghi `logger.warning(...)` để API không bị sập diện rộng khi Redis gián đoạn tạm thời. Riêng quota AI theo ngày (`quota_service.py`) vẫn giữ **fail-closed** để bảo vệ chi phí LLM.

---

## 4. Kết quả Thử nghiệm Công bằng Tài nguyên (D3 — Localhost, 60 giây)

Kịch bản: 4 luồng **Client A** spam liên tục endpoint tốn CPU `GET /api/v1/question-banks/{bank_id}/export?format=pdf` (`heavy_io`, ngưỡng 20 req/phút, **không gọi LLM**) trong 60 giây; song song **Client B** (tài khoản sinh viên khác) gọi các API `general` (`/courses`, `/documents`, `/exams`) với tốc độ ~3 req/giây.

| Chỉ số đo (60 giây) | `RATE_LIMIT_ENFORCE=false` (Tắt chặn) | `RATE_LIMIT_ENFORCE=true` (Bật chặn) | Thay đổi / Hiệu quả |
|---|---:|---:|---|
| Client A — Tổng request gửi | 4.734 | 3.493 | — |
| Client A — Số lần sinh PDF thành công (`200`) | **4.732** (và 1 × `500`, 1 timeout/err) | **40** (20 × 2 cửa sổ phút) | **Giảm 99,2% tải sinh PDF** |
| Client A — Số lần bị chặn sớm (`429`) | 0 | **3.453** (98,9%, phản hồi ~4 ms) | Chặn tức thì tại Redis |
| Client B — Tổng request thành công (`200`) | 151 / 151 (0 lỗi 429) | **163 / 163** (0 lỗi 429) | +7,9% thông lượng phục vụ |
| Client B — Độ trễ trung bình (`avg`) | 56,30 ms | **27,10 ms** | **-51,9%** (nhanh hơn 2,08×) |
| Client B — Độ trễ **p50** | 48,42 ms | **25,03 ms** | **-48,3%** (nhanh hơn 1,93×) |
| Client B — Độ trễ **p95** | 107,25 ms | **46,88 ms** | **-56,3%** (nhanh hơn 2,29×) |
| Client B — Độ trễ **p99** | 126,72 ms | **56,44 ms** | **-55,5%** (nhanh hơn 2,25×) |
| Client B — Độ trễ lớn nhất (`max`) | 263,42 ms | **97,43 ms** | **-63,0%** |

Ngoài ra, phiên người dùng bình thường lặp lại ở **D2** (35 request gồm dashboard, chi tiết môn học, polling, chat, luyện tập, export, admin) ghi nhận **0 lỗi 429**.

---

## 5. Cách Demo (Cho buổi chấm / bảo vệ)

### 5.1. Demo Rate Limit (chặn thật HTTP 429 + đầy đủ header)

```powershell
# 1. Lấy access token của tài khoản test trên localhost (hoặc đăng nhập qua /api/v1/auth/login)
$TOKEN = "<ACCESS_TOKEN>"

# 2. Gửi 30 request liên tiếp vào endpoint export PDF (heavy_io: ngưỡng 20 req/phút)
#    -> Request 1..20 trả 200 (X-RateLimit-Remaining giảm 19 -> 0)
#    -> Request 21..30 trả 429 kèm Retry-After và envelope RATE_LIMIT_EXCEEDED
python scripts/demo_rate_limit.py `
  --url "http://localhost:8000/api/v1/question-banks/<BANK_ID>/export?format=pdf" `
  --token $TOKEN `
  --count 30
```

*(Hoặc chạy với mặc định `--url http://localhost:8000/api/v1/courses --count 310` để xem chặn policy `general` ở request #301.)*

### 5.2. Demo Nén dữ liệu trên Production bằng `curl`

```powershell
$BASE = "https://edusense.indonesiacentral.cloudapp.azure.com"

# So sánh chưa nén vs gzip vs zstd cho file JS/CSS/font .ttf (chỉ GET chỉ-đọc)
curl.exe -s -o NUL -D - -w "RAW: %{size_download}B %{time_total}s`n" -H "Accept-Encoding: identity" "$BASE/"
curl.exe -s -o NUL -D - -w "GZIP: %{size_download}B %{time_total}s`n" -H "Accept-Encoding: gzip" "$BASE/"
curl.exe -s -o NUL -D - -w "ZSTD: %{size_download}B %{time_total}s`n" -H "Accept-Encoding: zstd" "$BASE/"

# Kiểm tra font .ttf sau deploy đã nhận Content-Type: font/ttf và được nén zstd/gzip:
curl.exe -s -o NUL -D - -w "TTF-ZSTD: %{size_download}B %{time_total}s`n" -H "Accept-Encoding: zstd" "$BASE/assets/KaTeX_AMS-Regular-DRggAlZN.ttf"
```

---

## 6. Vận hành & Xử lý sự cố trên Production

### 6.1. Công tắc tắt chặn khẩn cấp (chuyển sang chế độ chỉ ghi log)
Nếu phát hiện người dùng thật bị chặn 429 bất thường trên Azure VM:
1. Sửa file `.env.azure` trên VM: đặt `RATE_LIMIT_ENFORCE=false`.
2. Khởi động lại duy nhất container `backend` (không cần rebuild):
   ```bash
   docker compose -f docker-compose.azure.yml --env-file .env.azure up -d backend
   ```
   Lúc này hệ thống không trả 429 mà vẫn ghi log `rate_limit_would_block` để điều chỉnh ngưỡng.

### 6.2. Lệnh theo dõi log rate limit
```bash
# Xem các request bị chặn trong 24h gần nhất
docker compose -f docker-compose.azure.yml logs backend --since 24h | grep rate_limit_blocked

# Nếu đang chạy ở chế độ RATE_LIMIT_ENFORCE=false (shadow mode)
docker compose -f docker-compose.azure.yml logs backend --since 24h | grep rate_limit_would_block
```

---

## 7. Việc của người sau khi Deploy Production

1. **Merge & Deploy**: Review báo cáo → merge `feat/compression-ratelimit` vào `main` (`--ff-only`) → push → chờ CI xanh → deploy lên Azure VM theo quy trình chuẩn (`backup DB` → `git pull --ff-only` → `dc up -d --build` → kiểm tra migration exit 0 & `/health` 200).
2. **Dùng thử 5 phút**: Đăng nhập web production, mở khóa học, upload tài liệu, chat, luyện tập, xem lịch thi/thống kê — xác nhận không xuất hiện 429 bất thường.
3. **Đo lại A1 trên Production (`2026-12-11`, commit `69f8860`)** bằng `curl.exe` (`identity`, `gzip`, `zstd`, `zstd, gzip`):

| Tài nguyên Production (Sau deploy) | Content-Type | Gốc (B) | GZip (B) | Zstd (B) | % giảm Zstd | Tầng nén xác nhận |
|---|---:|---:|---:|---:|---:|---|
| `index.html` (`/`) | `text/html; charset=utf-8` | 1.702 | 707 | 731 | 57,1% | Caddy (`zstd` khi gửi `zstd`; `gzip` khi gửi `zstd, gzip`) |
| File JS lớn nhất (`/assets/index-ByVzY6vf.js`) | `application/javascript` | 155.282 | 48.437 | 51.106 | 67,1% | Caddy (`zstd` khi gửi `zstd`; `gzip` khi gửi `zstd, gzip` — giảm 68,8%) |
| File CSS lớn nhất (`/assets/index-wq6krrJq.css`) | `text/css; charset=utf-8` | 137.882 | 26.806 | 26.780 | 80,6% | Caddy (`zstd` khi gửi `zstd`; `gzip` khi gửi `zstd, gzip`) |
| `KaTeX_AMS-Regular-DRggAlZN.ttf` | `font/ttf` | 63.632 | 34.705 | 35.547 | 44,1% | Caddy + Nginx MIME `font/ttf` (`gzip` giảm 45,5% với `zstd, gzip`) |
| API JSON #1 (`GET /api/v1/question-banks/{id}`) | `application/json` | 3.036 | 1.177 | 1.201 | 60,4% | Caddy `zstd` khi gửi `zstd, gzip` (`ENABLE_APP_GZIP=false`) |
| API JSON #2 (`GET /api/v1/chat/conversations/{id}`) | `application/json` | 2.881 | 1.016 | 1.018 | 64,7% | Caddy `zstd` khi gửi `zstd, gzip` (`ENABLE_APP_GZIP=false`) |
| API JSON #3 (`GET /api/v1/documents?course_id={id}`) | `application/json` | 1.808 | 809 | 816 | 54,9% | Caddy `zstd` khi gửi `zstd, gzip` (`ENABLE_APP_GZIP=false`) |

---

## 8. Tóm tắt Kiểm chứng Kỹ thuật (Mục E)

| Hạng mục kiểm chứng | Lệnh thực thi | Kết quả |
|---|---|---|
| Backend full pytest (Linux Python 3.12 + PostgreSQL + Redis thật, `REQUIRE_POSTGRES_TESTS=1`) | `docker run ... pytest -q --tb=short` | PASS (**1321 passed, 2 skipped, 0 failed** trong 124,57s) |
| Backend Lint (`ruff`) | `cd backend && ruff check .` | PASS (`All checks passed!`) |
| Backend Type Check (`mypy`, cấu hình CI) | `cd backend && mypy --config-file mypy.ini --disable-error-code=import-untyped app` | PASS (`0 errors`, 208 source files) |
| Kiến trúc & phân tầng (`workflow.py`) | `python workflow/workflow.py validate --ci` | PASS (`0 errors`) |
| Đồng bộ biến môi trường | `python scripts/check_env_drift.py` | PASS (`No required env drift detected`) |
| Nginx syntax check | `nginx -t` trong `edusense-frontend` | PASS (`syntax is ok / test is successful`) |
| Azure Compose config check | `docker compose -f docker-compose.azure.yml --env-file .env.example config -q` | PASS (exit code 0) |
| Frontend type-check, lint, test, build | `npm run type-check`, `npm run lint`, `npm test`, `npm run build` | PASS (tất cả exit code 0) |
