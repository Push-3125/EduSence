# EduSense — Compression & Rate Limit Progress Log

Branch: `feat/compression-ratelimit` (from `main` at `de348ba`)

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| Branch | DONE | Tạo nhánh `feat/compression-ratelimit` từ `main` (`de348ba`) |
| A1 | DONE | Đo baseline production (15 GET chỉ-đọc): index.html, JS, CSS, KaTeX `.ttf` (phát hiện `.ttf` bị serve `application/octet-stream` nên chưa nén!), `/health` |
| A2 | DONE | Đo baseline localhost: 10 API endpoint + 5 static asset + benchmark 50 lần `question_banks_list` (726 KB, level 9 avg 165.15 ms vs raw 141.17 ms); xác nhận PDF bị nén thừa |
| A3 | DONE | Kiểm toán 6 endpoint polling ở frontend (chu kỳ 2s–5s) và mô phỏng phiên người dùng bình thường (35 req/phiên, 0 lỗi 429; đỉnh ước lượng general ~35 req/phút, AI ~3, heavy_io ~3) |
| B1 | DONE | `SelectiveGZipMiddleware` (`compresslevel=5`, bỏ qua PDF/DOCX/ZIP/ảnh/video/audio/SSE/pre-encoded), cờ `ENABLE_APP_GZIP` (local `true`, Azure `false`), 12/12 test PASS, `check_env_drift.py` PASS |
| B2 | DONE | Xác nhận `deploy/azure/Caddyfile` đặt `encode zstd gzip` ở cấp site block `{$DOMAIN}` nên tự động áp dụng cho cả `/api/*`, `/health`, `/health/ready` và frontend SPA sau khi backend tắt nén — không cần sửa Caddyfile |
| B3 | DONE | Cập nhật `frontend/nginx.conf` và `frontend/nginx.tls.conf`: `gzip_comp_level 5`, bổ sung `font/ttf` (kèm MIME type `.ttf -> font/ttf`) và `application/wasm`; `nginx -t` PASS |
| C1 | DONE | Tạo `app/services/rate_limit_service.py` dùng Lua nguyên tử (`INCR` + `PEXPIRE`, tiền tố `edusense:rl:{policy}:{subject}:{window}`), fail-open khi Redis lỗi; 3/3 test (gồm Redis thật) + ruff + mypy PASS |
| C2 | DONE | Chuyển auth rate limit trong `app/api/v1/auth.py` sang dùng `RateLimitService` (Lua nguyên tử, luôn có TTL, giữ nguyên ngưỡng); 33/33 auth + rate limit test + ruff + mypy PASS |
| C3 | DONE | Tạo `app/middleware/rate_limit.py` (4 policy: `general`=300, `anon_ip`=600, `ai_burst` Free=12/Pro=30, `heavy_io`=20; miễn trừ OPTIONS/health/webhook/6 polling; công tắc `RATE_LIMIT_ENFORCE`, fail-open, header `X-RateLimit-*` + `Retry-After` + log `rate_limit_blocked`/`rate_limit_would_block`), cập nhật env & `check_env_drift.py` PASS |
| C5 | DONE | Thêm `backend/tests/test_rate_limit_middleware.py` kiểm chứng toàn bộ ngưỡng, header, miễn trừ, Free/Pro `ai_burst`, TTL, fail-open, `RATE_LIMIT_ENFORCE=false`, không gắn vào `ai-service` (11/11 PASS) |
| C4 | DONE | Cập nhật `httpClient.ts`, `downloadBlob.ts`, `queryClient.ts`, `App.vue`: tắt auto-retry khi gặp 429, đọc `Retry-After` và hiển thị toast tiếng Việt thân thiện; `npm run lint`, `npm test`, `npm run build` PASS |
| D1 | DONE | Đo sau sửa (localhost): JSON 726 KB giảm CPU gzip từ 38.65 ms (lvl 9) -> 19.09 ms (lvl 5, -50.6% CPU); PDF không còn bị nén thừa; Nginx JS -70.0% (-23.3 KB thêm), CSS -80.6% (-4.35 KB thêm), `.ttf` giảm 45.5% (63.6 KB -> 34.7 KB) |
| D2 | DONE | Lặp lại phiên người dùng bình thường (35 req/phiên): 0 lỗi 429 |
| D3 | DONE | Thử nghiệm công bằng tài nguyên 60s (`heavy_io` PDF export spam vs Client B): khi bật `RATE_LIMIT_ENFORCE=true`, Client A bị chặn 3,453/3,493 req (98.9%), độ trễ Client B giảm p50 48.42 -> 25.03 ms (-48.3%), p95 107.25 -> 46.88 ms (-56.3%) |
| D4 | DONE | Tạo và chạy `scripts/demo_rate_limit.py`: 30 req vào `heavy_io` export -> 20 × 200 + 10 × 429 kèm đủ `X-RateLimit-*` & `Retry-After` |
| E | DONE | Full pytest trong Linux Python 3.12 + PostgreSQL + Redis thật (`REQUIRE_POSTGRES_TESTS=1`): **1321 passed, 2 skipped, 0 failed**; `ruff check .`, `mypy` (208 files, 0 lỗi), `workflow.py validate --ci`, `check_env_drift.py`, frontend (`type-check`, `lint`, `test`, `build`), `docker-compose.azure.yml config -q` đều PASS |
| F | DONE | Hoàn tất báo cáo nộp giảng viên tại `docs/performance/compression-ratelimit-report.md` |
