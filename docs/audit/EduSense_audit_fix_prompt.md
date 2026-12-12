# EduSense Backend — Kế hoạch sửa lỗi sau kiểm toán (prompt cho coding agent)

> Nguồn: 2 báo cáo kiểm toán chỉ-đọc (4 subagent + đợt bổ sung) và phần rà soát chéo `docker-compose.azure.yml` + log khởi động.
> Mục tiêu: sửa **toàn bộ** phát hiện, theo thứ tự an toàn, mỗi thay đổi đều có test chứng minh.

---

## 0. Hướng dẫn cho người (đọc trước khi giao cho agent)

1. Đặt file này vào repo, ví dụ `docs/audit/EduSense_audit_fix_prompt.md`.
2. **Cách 1 — từng phần (an toàn nhất)**: giao cho agent từng phần một, ví dụ:
   > Đọc `docs/audit/EduSense_audit_fix_prompt.md`. Tuân thủ mục "Quy tắc chung" và "Quy trình cho mỗi mục". Chỉ làm **Phần 1**. Xong thì viết báo cáo và dừng lại.
3. Xong mỗi phần: đọc báo cáo `docs/audit/phase-N-report.md`, trả lời các câu hỏi ⛔, review diff, merge, rồi mới giao phần tiếp theo.
4. Các mục có ký hiệu ⛔ cần **bạn** quyết định — agent sẽ dừng ở đó và hỏi.
5. **Cách 2 — chạy liền mạch (nhanh, chỉ báo cáo cuối)**: xem mục **0b**. Agent tự chạy từ Phần 0 tới Phần 7, không dừng giữa các phần, các chỗ ⛔ dùng quyết định mặc định.

| Phần | Nội dung | Rủi ro hồi quy | Nên xong trước buổi bảo vệ? | Công (ước lượng thô) |
|---|---|---|---|---|
| 0 | Chuẩn bị, baseline | Không | Có | 0,5 ngày |
| 1 | Bảo mật nghiêm trọng & lỗi hỏng tính năng | Thấp | **Bắt buộc** | 2 ngày |
| 2 | Deploy, cấu hình, tài nguyên | Thấp | **Bắt buộc** | 1 ngày |
| 3 | Worker, Celery, AI service | Trung bình | Nên | 3–4 ngày |
| 4 | Bảo mật chiều sâu | Trung bình | Nên | 2–3 ngày |
| 5 | Database & hiệu năng | Trung bình–cao | Nếu còn thời gian | 3–4 ngày |
| 6 | Kiến trúc & dọn code (refactor) | **Cao** | Không — làm sau nếu sát ngày | 4–6 ngày |
| 7 | Kiểm chứng cuối | Không | Có (sau phần cuối cùng đã làm) | 0,5–1 ngày |

---

## 0b. Chế độ chạy liền mạch (một lần chạy, chỉ báo cáo cuối)

Khi người giao việc ghi "chế độ liền mạch", các quy tắc trong mục này **ghi đè** Quy tắc chung số 10 và 11, ghi đè "Quy trình cho mỗi mục", và ghi đè các chỗ ⛔ trong từng mục. Mọi quy tắc chung khác vẫn giữ nguyên, **đặc biệt Quy tắc 1: không đụng tới Azure**.

### Để chạy nhanh
- **Một agent duy nhất**, không chia subagent sửa code song song (nhiều mục sửa cùng một file). Subagent chỉ được dùng để đọc/tra cứu.
- **Không dừng** giữa các phần, không viết báo cáo từng phần.
- **Không rà soát lại hệ thống**: tìm code theo tên hàm/biến ghi trong mục rồi sửa.
- **Full test suite chỉ chạy ở cuối mỗi phần**, không chạy sau từng mục.
- **Docker build và smoke test chỉ chạy một lần** ở Phần 7.

### Quy trình rút gọn cho mỗi mục
1. Tìm đúng chỗ code. Lỗi không tồn tại → ghi `KHÔNG TÁI HIỆN`, chuyển mục tiếp.
2. **Phần 1, 3, 4, 5**: viết test tái hiện → thấy fail → sửa → chạy riêng file test đó → pass. **Phần 0, 2, 6**: sửa rồi kiểm chứng bằng lệnh hoặc test có sẵn, không bắt buộc viết test mới.
3. Commit riêng cho mục (message có ID).
4. **Ngay sau mỗi commit**, thêm một dòng vào `docs/audit/progress.md`: `| ID | trạng thái | commit | ghi chú ngắn |`. Nếu cuộc trò chuyện bị ngắt, lần chạy sau đọc file này và tiếp tục từ mục chưa xong — không làm lại mục đã xong.
5. **Sau 2 lần sửa mà test của mục vẫn fail** → bỏ thay đổi (hoặc `git revert`), ghi `HOÃN` + lý do, chuyển mục tiếp. Không sa lầy vào một mục.

### Cổng kiểm tra cuối mỗi phần
- Chạy full test suite, so với baseline (P0.3).
- Có lỗi mới → tìm commit gây lỗi, sửa tối đa 2 lần; không được thì `git revert` commit đó và ghi `HOÃN`.
- Suite phải về bằng baseline rồi mới sang phần tiếp theo.
- Trước Phần 6: `git tag pre-refactor`.

### Chỉ dừng hẳn khi
- Một bước đòi truy cập Azure (SSH, DB, Redis, MinIO, deploy) — không bao giờ tự làm.
- `DATABASE_URL` trỏ ra ngoài DB local.
- Không đưa được test suite về bằng baseline kể cả sau khi revert.
- Workspace không phải git repo.

Khi dừng: cập nhật `progress.md`, viết `final-report.md` với những gì đã làm, ghi rõ lý do dừng.

### Quyết định mặc định thay cho các chỗ ⛔

| Mục | Mặc định áp dụng |
|---|---|
| P0.1 | Dùng repo của workspace hiện tại. Có thay đổi chưa commit → commit thành `chore: snapshot before audit fixes` rồi mới tag. |
| P1.3 | Giữ cả hai cách xác thực; bắt buộc HMAC khi có `SEPAY_WEBHOOK_SECRET`. Ghi vào báo cáo để người xác nhận SePay có gửi chữ ký hay không. |
| P2.3 | CI/script còn dùng `docker-compose.prod.yml` → không xóa, thêm dòng `# DEPRECATED — dùng docker-compose.azure.yml` ở đầu file. |
| P2.7 | Việc kiểm tra `.env.azure` đưa vào checklist người vận hành. |
| P3.12 | PDF scan ra 0 ký tự → không đổi cách OCR, chỉ ghi hiện trạng vào báo cáo. |
| P3.13 | Giữ nguyên chính sách fail-open/fail-closed hiện tại, chỉ thêm log. |
| P4.1 | **Không** bật kiểm tra consent (fail-closed có thể khóa mọi người dùng hiện có ngay trước buổi bảo vệ). Chỉ ghi hiện trạng vào báo cáo. |
| P4.8 | Redis lỗi → fail-open, có log warning. |
| P6.2 | Chỉ thêm `response_model`, **không** đổi envelope. |
| P6.7 | Chỉ làm nếu coverage của 2 file ≥ 60% và suite đang xanh; không thì `HOÃN`. |
| Chỗ ⛔ khác | Chọn phương án **không đổi hành vi người dùng nhìn thấy**, ghi vào "Quyết định mặc định đã áp dụng". |

### Báo cáo cuối duy nhất: `docs/audit/final-report.md`
1. Tóm tắt: số mục ĐÃ SỬA / KHÔNG TÁI HIỆN / HOÃN.
2. Bảng mọi ID trong Phụ lục A → trạng thái, commit, test.
3. **Quyết định mặc định đã áp dụng** (người cần xem lại).
4. Mục `HOÃN` và lý do.
5. Ảnh hưởng frontend.
6. Biến môi trường mới / đổi.
7. Checklist người vận hành trước khi deploy (Phần 7, mục 8).
8. Kết quả full suite cuối cùng và số đo `docker stats`.

---

## 1. Bối cảnh hệ thống (agent đọc để hiểu)

- **Thành phần**: `backend` (FastAPI, api-backend), `ai-service` (FastAPI riêng, `app/ai_service`), Celery `worker` + `beat`, PostgreSQL 16 + pgvector, Redis 7.4, MinIO (image `pgsty/silo`), Caddy, frontend.
- **Deploy**: 1 VM Azure **Standard_B2ms (2 vCPU / 8 GB RAM, dòng burstable)** bằng `docker-compose.azure.yml` + `--env-file .env.azure`. Local dev dùng `docker-compose.yml` (có ngrok, mở cổng 5432/6379/8000).
- **Embedding**: fastembed local `intfloat/multilingual-e5-small` (384 chiều), được nạp trong `ai-service` (`--workers 2`) và `worker` (prefork `-c 2`).
- **LLM**: DeepSeek là primary, Gemini fallback, NotebookLM **failover trong chat vẫn dùng**, Ollama là profile tùy chọn.
- **Quyết định đã chốt**: đồng bộ tài liệu khóa học sang NotebookLM **không còn là tính năng** → xóa task sync (P3.1). NotebookLM failover trong chat **giữ nguyên**.
- **Nguyên tắc kiến trúc (AGENTS.md) — đã verified clean, phải giữ nguyên**:
  - Phân tầng `api → services → repositories`.
  - Mọi lời gọi AI từ api-backend đi qua `app/clients/ai_client.py`; `api/` và `services/` không import `app/providers/` hay SDK `google.genai`.
  - Mọi truy vấn vector lọc `user_id` ngay trong SQL.
  - 20 student router dùng `Depends(get_current_active_user)`, 3 admin router dùng `Depends(require_admin)`.

---

## 2. Quy tắc chung cho agent (bắt buộc)

1. **Không đụng tới Azure**: không SSH, không kết nối DB/Redis/MinIO trên Azure, không chạy migration lên Azure. Chỉ dùng DB local (`docker-compose.yml`). Nếu `DATABASE_URL` hiện tại trỏ ra ngoài localhost/docker network → dừng và báo.
2. **Không đọc, in, hay commit secret**: không mở nội dung `.env`, `.env.azure`; nếu cần biết một biến có tồn tại thì chỉ kiểm tra tên. Thông điệp lỗi/log chỉ nêu tên biến, không nêu giá trị.
3. **Không sửa migration đã apply**. Chỉ thêm migration mới.
4. **Mỗi mục = một commit** (trừ khi mục ghi rõ gộp). Message: `<type>(<area>): <ID> <mô tả>` — ví dụ `fix(auth): P1.1 [H1] scope password-reset OTP by email`.
5. **Không sửa ngoài phạm vi mục**. Thấy lỗi mới → ghi vào "Phát hiện thêm" trong báo cáo, không tự sửa.
6. **Async**: không blocking I/O trong `async def` (dùng `await asyncio.to_thread(...)`); không dựa vào lazy load của SQLAlchemy trong async — dùng `lazy="raise"` + `selectinload/joinedload` tường minh.
7. **Biến môi trường mới hoặc đổi tên** → cập nhật cùng commit: `app/core/config.py`, `.env.example`, `docker-compose.yml`, `docker-compose.azure.yml`.
8. **Không nâng cấp phiên bản thư viện** trừ khi mục yêu cầu.
9. **Số dòng trong file này lấy từ báo cáo kiểm toán và có thể đã lệch** — luôn tìm theo tên hàm/biến/class.
10. Gặp ⛔: dừng mục đó, ghi câu hỏi vào báo cáo, làm tiếp các mục không phụ thuộc.
11. Hết mỗi Phần: chạy full test suite, viết `docs/audit/phase-N-report.md`, **DỪNG và chờ duyệt**.
12. **Hợp đồng API với frontend**: mọi thay đổi request/response, status code, cookie hay cách cấp token phải ghi vào mục "Ảnh hưởng frontend" trong báo cáo, và cập nhật frontend trong cùng commit nếu frontend nằm trong repo. Các mục đã biết có ảnh hưởng: P1.1 (thêm `email` khi xác nhận OTP), P1.8 (cấp token mới sau khi đổi mật khẩu), P4.1 (403 khi chưa đồng ý), P4.2 (413/415 khi upload), P4.3 (cookie `state`), P4.5 (định dạng lỗi 422), P6.2 (envelope), P6.4 (alias route).

### Quy trình cho mỗi mục

1. Đọc lại code tại vị trí ghi trong mục.
2. Xác nhận lỗi có tồn tại. Nếu không → trạng thái `KHÔNG TÁI HIỆN` + bằng chứng (đoạn code, kết quả chạy), bỏ qua.
3. Viết test tái hiện lỗi → chạy thấy **fail**. (Mục không test tự động được, ví dụ cấu hình compose, thì ghi lệnh kiểm chứng thủ công.)
4. Sửa tối thiểu đủ để hết lỗi.
5. Chạy test liên quan → **pass**; chạy full suite → không có lỗi mới so với baseline (P0.3).
6. Commit riêng.
7. Ghi vào báo cáo phần.

### Mẫu báo cáo phần (`docs/audit/phase-N-report.md`)

```markdown
# Báo cáo Phần N

| Mục | ID gốc | Trạng thái | Commit | Test | Ghi chú |
|---|---|---|---|---|---|
| P1.1 | H1 | ĐÃ SỬA / KHÔNG TÁI HIỆN / CHỜ QUYẾT ĐỊNH / HOÃN | abc1234 | tests/...::test_x | ... |

## Câu hỏi chờ quyết định (⛔)
## Phát hiện thêm (chưa sửa)
## Kết quả full test suite (so với baseline)
## Biến môi trường mới / đổi
## Ảnh hưởng frontend (API đổi gì, đã sửa file frontend nào)
## Việc người vận hành cần làm khi deploy
```

---

## Phần 0 — Chuẩn bị

**P0.1 · [N4] Xác định đúng bản code**
- Đang có 2 bản: `D:\LENOVO\Documents\Capstone 1\EduSence` (bản được kiểm toán) và `C:\Users\LENOVO\Downloads\Test\EduSence` (bản đang chạy trong Docker Desktop).
- Báo cáo: thư mục hiện tại, `git remote -v`, `git log -1 --oneline`, `git status`, branch hiện tại.
- ⛔ Nếu người chưa xác nhận bản nào là nguồn deploy → hỏi trước khi làm bất cứ gì.
- Tạo branch làm việc cho mỗi phần: `fix/audit-phase-N`.

**P0.2 · Điểm quay lui**
- `git tag pre-audit-fixes` trên commit hiện tại.

**P0.3 · Baseline test**
- Chạy full test suite, lưu danh sách test đang fail sẵn vào `docs/audit/baseline.txt` để phân biệt lỗi cũ và lỗi mới.

**P0.4 · Phiên bản**
- Ghi lại: Python, FastAPI, SQLAlchemy, Alembic, pydantic, pydantic-settings, Celery, httpx, fastembed, onnxruntime.
- Trên DB local: `SELECT extversion FROM pg_extension WHERE extname = 'vector';` (cần cho P5.2).
- Ghi `model_config` của `Settings` trong `config.py` (giá trị `extra`, `env_file`) — cần cho P2.6.

**P0.5 · DB local**
- Xác nhận `DATABASE_URL` trỏ tới Postgres local, `alembic current` = head.

---

## Phần 1 — Bảo mật nghiêm trọng & lỗi làm hỏng tính năng

### P1.1 · [H1] OTP đặt lại mật khẩu có thể bị brute-force (chiếm tài khoản)
- **Vị trí**: `app/services/auth_service.py` ~L662-673, ~L773-834; `app/api/v1/auth.py` ~L633-706.
- **Lỗi**: OTP 6 chữ số được tra theo hash **toàn cục**, không kèm email. Khi đoán sai, `get_verification_token_by_hash` trả `None` nên `increment_token_attempts` không bao giờ chạy. Endpoint không có rate limit → đoán được OTP đang hoạt động của bất kỳ ai.
- **Sửa**:
  - Các endpoint verify/confirm reset phải nhận `email`. Tra token theo user của email đó, purpose = password reset, chưa dùng, chưa hết hạn, lấy token mới nhất; so sánh hash bằng `secrets.compare_digest`.
  - Nhập sai → tăng `attempts` trên chính token active đó; đủ 5 lần → vô hiệu token (phải yêu cầu mã mới), kể cả lần sau nhập đúng.
  - Rate limit bằng Redis: verify/confirm theo IP (ví dụ 10 lần/15 phút) và theo email (5 lần/15 phút); `forgot-password` theo email (3 lần/giờ) và theo IP để chống spam email. Vượt → 429 kèm `Retry-After`.
  - Thông điệp trả về không tiết lộ email có tồn tại hay không.
  - Đặt lại thành công → vô hiệu mọi token reset còn lại của user và thu hồi toàn bộ session (dùng chung logic P1.8).
  - Nếu request schema đổi (thêm `email`) → liệt kê file frontend cần cập nhật và sửa luôn nếu frontend nằm trong repo; nếu không, ghi rõ trong báo cáo.
  - Không bắt buộc đổi sang token 32 byte; giữ trải nghiệm OTP.
  - **[N7] Kiểm tra thêm login và register** (báo cáo không nhắc tới): nếu chưa có rate limit theo IP và theo email thì áp cùng cơ chế Redis ở trên (ví dụ login sai 10 lần/15 phút theo email → 429). Đã có rồi thì ghi `KHÔNG TÁI HIỆN` kèm vị trí code.
- **Test**: sai 5 lần → token bị khóa; OTP của user A không dùng được với email của user B; vượt rate limit → 429; reset thành công → refresh token cũ bị từ chối.

### P1.2 · [N1] Tài khoản demo được seed khi khởi động API
- **Vị trí**: module seed (logger `edusense.seed`), được gọi trong `app/core/lifespan.py`. Log local: `Successfully seeded demo accounts (<tài-khoản-sinh-viên-test>, <tài-khoản-admin>) and POS 361 course.` — xuất hiện **2 lần** vì `WEB_CONCURRENCY=2`.
- **Rủi ro**: (a) nếu seed chạy khi `APP_ENV=production`, server public có tài khoản admin với mật khẩu ai đọc code cũng biết; (b) 2 worker uvicorn chạy seed song song → race.
- **Sửa**:
  - Bỏ seed khỏi lifespan của API. Chạy một lần duy nhất sau migration: trong `scripts/run_migrations.py` (container `migration`) hoặc script riêng `scripts/seed_demo.py` được gọi ngay sau migration.
  - Seed idempotent (upsert theo email / `ON CONFLICT DO NOTHING`).
  - Thêm biến: `SEED_DEMO_DATA` (mặc định `true` ở development, `false` ở production nếu không đặt), `DEMO_ADMIN_PASSWORD`, `DEMO_STUDENT_PASSWORD`. Không còn mật khẩu hardcode trong code.
  - Ở production: nếu `SEED_DEMO_DATA=true` nhưng thiếu mật khẩu, hoặc mật khẩu nằm trong danh sách placeholder (xem P2.7), thì không tạo tài khoản admin demo và log warning.
  - Không tự đổi mật khẩu tài khoản đã tồn tại; ghi vào mục "Việc người vận hành cần làm" để người đổi mật khẩu admin demo trên Azure.
  - Thêm biến mới vào service `migration` trong cả 2 file compose và `.env.example`.
- **Test**: `APP_ENV=production` + không có `DEMO_ADMIN_PASSWORD` → không tạo admin; chạy seed 2 lần → không lỗi, không trùng dữ liệu; API khởi động không còn log seed.

### P1.3 · [N2] [M3] Xác thực webhook SePay
- **Vị trí**: `app/clients/payment_client.py` ~L120-173; `app/core/config.py`; `docker-compose.azure.yml` (`SEPAY_API_KEY` và `SEPAY_WEBHOOK_SECRET` đều mặc định rỗng `:-`, trong khi `PAYMENTS_ENABLED` mặc định `true`, `ALLOW_INSECURE_WEBHOOK: "false"`).
- **Lỗi**: (a) bỏ header `X-SePay-Signature` là hạ cấp được về API key tĩnh dù đã cấu hình `SEPAY_WEBHOOK_SECRET`; (b) cần xác định code làm gì khi cả 2 khóa rỗng — bỏ qua xác thực hay so sánh với chuỗi rỗng đều cho phép webhook giả kích hoạt gói Pro.
- **Sửa**:
  - Có `SEPAY_WEBHOOK_SECRET` → **bắt buộc** chữ ký HMAC hợp lệ và timestamp trong `SEPAY_HMAC_TOLERANCE_SECONDS`; thiếu/sai → 401, **không** fallback về API key.
  - Chỉ có `SEPAY_API_KEY` → so sánh bằng `secrets.compare_digest`; khóa cấu hình rỗng hoặc header rỗng → luôn 401.
  - `PAYMENTS_ENABLED=true` + cả 2 khóa rỗng + `ALLOW_INSECURE_WEBHOOK=false` → endpoint webhook luôn từ chối, và ở production thì fail-fast khi khởi động (thêm vào P2.7). Compose không biểu diễn được "bắt buộc 1 trong 2" nên kiểm tra ở code.
  - ⛔ Nếu từ code/tài liệu trong repo không xác định được SePay thực tế có gửi header chữ ký HMAC hay chỉ gửi `Authorization: Apikey ...`, hỏi người (người đã tự làm tính năng này).
- **Test**: có secret + request không chữ ký nhưng API key đúng → 401; khóa rỗng + header rỗng → 401; chữ ký đúng → 200; chữ ký quá hạn → 401; cùng một webhook gửi 2 lần → gói chỉ được kích hoạt 1 lần.

### P1.4 · [H17] [H10] Tính token & quota sai
- **H17 — token RAG chunk luôn bằng 0**: `app/services/chat_service.py` ~L1242-1250 duyệt `for c in (pre_retrieved or [])` trên tuple `(bool, list[RetrievedChunk])`. Sửa: unpack tuple rõ ràng và duyệt danh sách chunk. Test: 3 chunk có số token biết trước → ước lượng đúng và > 0.
- **H10 — ghi usage 2 lần, cộng trùng daily token**: `app/providers/gemini_adapter.py` ~L1269-1277 và `app/ai_service/rag/generation.py` ~L120-130 cùng gọi `auto_persist_adapter_usage()` trong một request. Sửa: liệt kê mọi đường gọi, chọn **một** tầng mà mọi đường đi qua đúng một lần, xóa lời gọi còn lại. Test: 1 request chat → đúng 1 bản ghi usage, daily counter tăng đúng 1 lần (kiểm tra cả đường Gemini và DeepSeek).
- **Hoàn trả token khi lỗi**: `summary_service.py` (~L421-514) có hoàn trả token khi pipeline lỗi, nhưng `course_summary_service.py` (~L492-575) và `chapter_service.py` (~L1093-1158) không → user bị trừ quota dù không nhận được kết quả. Sửa: thêm hoàn trả theo đúng cơ chế của `summary_service` (việc gộp helper để ở P6.6). Test: mô phỏng LLM lỗi → quota không đổi.
- Phần `usage_logger.py` dùng global `QueuePool` trong worker xử lý ở P3.3.

### P1.5 · [H15] `handle_summarize` gửi tên task không tồn tại
- **Vị trí**: `app/ai_service/quota_router.py` ~L648-657.
- **Sửa**: đối chiếu với tên task đã đăng ký trong `app/worker/tasks/`; sửa đúng tên, hoặc xóa nhánh nếu đường đó không còn dùng (ghi lý do).
- **Chống tái phát**: thêm test quét mọi chuỗi tên task được dispatch (`send_task("...")`, `apply_async` theo tên, `beat_schedule`, `task_routes`) và assert từng tên tồn tại trong registry của `celery_app`.

### P1.6 · [M2] `X-Correlation-ID` chứa ký tự non-ASCII gây HTTP 500 trên mọi route
- **Vị trí**: `app/middleware/correlation.py` ~L39-56 (decode `latin-1` rồi encode `ascii`).
- **Sửa**: chỉ chấp nhận giá trị khớp `^[A-Za-z0-9._-]{1,64}$`; không khớp → bỏ qua và sinh UUID mới (không trả lỗi).
- **Test**: header `é` → 200 với correlation id mới; header dài 1000 ký tự → bị thay; header hợp lệ → giữ nguyên.

### P1.7 · [H2] `Role.users` dùng `lazy="selectin"` tải toàn bộ bảng users
- **Vị trí**: `app/models/user.py` ~L165-170; `app/repositories/user_repo.py` ~L55-85.
- **Lỗi**: mỗi lần `create_user()` gọi `get_role_by_name("student")`, SQLAlchemy tải toàn bộ `users` (kèm `password_hash`) và `user_profiles` của mọi sinh viên.
- **Sửa**: đổi thành `lazy="raise"` (**không** dùng `"select"`: trong async, truy cập ngầm sẽ ném `MissingGreenlet` khó debug; `"raise"` báo rõ chỗ sai). `create_user` lấy role bằng `select(Role.id).where(Role.name == "student")`. Grep mọi chỗ truy cập `.users` trên Role → thay bằng query tường minh.
- **Test**: tạo user khi đã có 100 user → số câu SQL không tăng theo số user (đếm bằng event listener `before_cursor_execute`); full suite không có lỗi raise-load.

### P1.8 · [H7] `change_password` không thu hồi session; Argon2 chặn event loop
- **Vị trí**: `app/services/auth_service.py` ~L677-697; `app/core/security.py` ~L448-540.
- **Sửa**:
  - Sau khi đổi mật khẩu gọi `revoke_all_user_sessions(user.id)`, rồi cấp cặp token mới cho phiên hiện tại.
  - Bọc **mọi** lời gọi hash/verify Argon2 trong `async def` bằng `await asyncio.to_thread(...)` — không chỉ `change_password` mà cả login, register, reset (grep `hash_password`, `verify_password`, `PasswordHasher`).
  - Vô hiệu access token ngay lập tức để ở P4.8.
- **Test**: đổi mật khẩu → refresh token cũ bị từ chối; login vẫn hoạt động.

### P1.9 · [M3] Admin xóa được Admin khác; audit log ghi sai IP
- **Vị trí**: `app/services/admin_service.py` ~L479-499 (`AdminUserService.delete_student`); các admin endpoint ghi IP.
- **Sửa**: chỉ cho xóa user có role `student`; mục tiêu là admin → 403; cấm tự xóa chính mình. Mọi admin endpoint ghi audit dùng `get_client_ip(request)` (tôn trọng `FORWARDED_ALLOW_IPS`) thay vì IP của proxy.
- **Test**: admin xóa admin → bị chặn; audit log ghi IP lấy từ `X-Forwarded-For` hợp lệ.

### P1.10 · [H17] `httpx` thiếu trong `requirements.txt`
- **Vị trí**: `backend/requirements.txt` ~L16-37 (hiện chỉ có trong `requirements-dev.txt` ~L4), trong khi 7 module production import `httpx` trực tiếp.
- **Sửa**: thêm `httpx==<phiên bản đang cài trong image hiện tại>` (lấy bằng `pip show httpx` trong container) để không đổi hành vi. Kiểm tra không xung đột với `requirements-dev.txt`.

---

## Phần 2 — Deploy, cấu hình & tài nguyên

### P2.1 · [R2.6] fastembed: tranh chấp CPU và nhân bản model
- **Vị trí**: `app/providers/embedding_adapter.py` ~L238-241; `docker-compose.yml` ~L191, ~L266; `docker-compose.azure.yml` (`x-ai-provider-env`, service `ai-service`, `worker`); `app/worker/celery_app.py` ~L36-93.
- **Lỗi**: `TextEmbedding(model_name=..., cache_dir=...)` không truyền `threads` → ONNX Runtime dùng toàn bộ vCPU ở **mỗi** process; `ai-service --workers 2` + worker `-c 2` = tối đa 4 bản model (~1,4–2 GB) giành nhau 2 vCPU. B2ms là VM burstable: CPU nặng kéo dài sẽ hết credit và bị hạ tốc. Celery chưa đặt `worker_max_tasks_per_child` / `worker_max_memory_per_child` → RAM sau các job PDF/ONNX lớn không được trả lại.
- **Sửa**:
  - Setting mới `fastembed_threads: int = 1` (env `FASTEMBED_THREADS`), truyền `threads=settings.fastembed_threads` vào `TextEmbedding`.
  - Thêm vào `x-ai-provider-env` (azure) và khối tương ứng trong `docker-compose.yml`: `FASTEMBED_THREADS: ${FASTEMBED_THREADS:-1}`, `OMP_NUM_THREADS: ${OMP_NUM_THREADS:-1}`, `TOKENIZERS_PARALLELISM: "false"`.
  - `celery_app.py`: `worker_max_tasks_per_child` từ env `CELERY_MAX_TASKS_PER_CHILD` (mặc định 100); `worker_max_memory_per_child` từ env `CELERY_MAX_MEMORY_PER_CHILD_KB`, **mặc định tắt** (không đặt) cho tới khi đo được RAM nền của một child **sau khi đã nạp model**. Sau khi đo (bước Kiểm chứng bên dưới), đặt ≈ RAM nền × 1,5 và ghi số vào báo cáo. Đặt thấp hơn mức nền thì child bị thay sau **mỗi** task và nạp lại model liên tục (mỗi lần vài giây).
  - Ghi vào báo cáo: model được nạp lười (lần dùng đầu tiên) hay ngay khi khởi động.
  - **Không** gộp embedding của worker về ai-service ở phần này (8 GB RAM đủ); chỉ làm nếu số đo dưới đây cho thấy thiếu RAM.
- **Kiểm chứng**: build local, xử lý 1 PDF + 3 câu chat, `docker stats --no-stream`, ghi RAM/CPU từng container vào báo cáo.

### P2.2 · [N3] Image dùng tag `:latest`
- **Vị trí**: `docker-compose.azure.yml`: `pgsty/silo:latest` (minio, minio-init), `ollama/ollama:latest`; `docker-compose.yml`: tương tự + `ngrok/ngrok:latest`.
- **Sửa**: thay bằng phiên bản cụ thể **đang chạy** (lấy từ `docker image inspect <image> --format '{{index .RepoDigests 0}}'` hoặc label version). Image không có tag phiên bản → ghim bằng digest `image@sha256:...`. Ghi lại phiên bản pgvector của `pgvector/pgvector:pg16` đang dùng. Không tự pull bản mới hơn.

### P2.3 · [R2.3] `docker-compose.prod.yml` lệch ~75 biến và không được dùng để deploy
- **Sửa**: grep tham chiếu trong README, docs, scripts, `.github/workflows`. Xóa file và cập nhật tài liệu chỉ tới `docker-compose.azure.yml`. ⛔ Nếu CI hoặc script đang dùng file này → báo lại trước khi xóa.

### P2.4 · [R2.4] 7 biến thiếu trong `docker-compose.yml` và `docker-compose.azure.yml`
- **Biến**: `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, `DATABASE_ECHO`, `EMBEDDING_UPSERT_BATCH_SIZE`, `ALGORITHM`.
- **Sửa**: thêm vào `x-common-env` dạng `${VAR:-<mặc định>}` với mặc định **đọc từ `config.py`** (không tự đặt số khác). `DATABASE_ECHO` mặc định `false` ở azure.

### P2.5 · [R2.5] `.env.example` thiếu biến
- **Sửa**: thêm `FORWARDED_ALLOW_IPS`, `PRACTICE_STALE_GRADING_TIMEOUT_MINUTES`, `EMBEDDING_UPSERT_BATCH_SIZE`, `FASTEMBED_CACHE_PATH`, `LLM_PRIMARY_PROVIDER` và mọi biến mới tạo trong các phần (`FASTEMBED_THREADS`, `CELERY_MAX_TASKS_PER_CHILD`, `CELERY_MAX_MEMORY_PER_CHILD_KB`, `SEED_DEMO_DATA`, `DEMO_ADMIN_PASSWORD`, `DEMO_STUDENT_PASSWORD`, …). Giá trị mẫu là placeholder rõ ràng.
- **Chống tái phát**: script `scripts/check_env_drift.py` so sánh field của `Settings` với khóa trong `.env.example`, `x-common-env` và `x-ai-provider-env` của `docker-compose.azure.yml`, in phần chênh lệch, exit code ≠ 0 nếu thiếu biến bắt buộc. Chạy được trong CI.

### P2.6 · [R2.2] 10 field trong `Settings` không được đọc ở đâu
- **Field**: `api_v1_prefix` (L18 — router đang hardcode `/api/v1/...`), `postgres_host`, `postgres_port`, `postgres_db`, `postgres_user`, `postgres_password` (L52-56 — app chỉ dùng `database_url`), `redis_host`, `redis_port`, `redis_db` (L68-70 — app chỉ dùng `redis_url`), `gemini_embedding_dimension` (L196 — app luôn dùng `embedding_dimension`).
- **Trước khi xóa**: kiểm tra `model_config` (P0.4). Nếu `extra="forbid"` (mặc định của pydantic-settings), file `.env` cũ còn các khóa này sẽ khiến app không khởi động → đặt `extra="ignore"`.
- **Sửa**: xóa 10 field. `POSTGRES_*` vẫn giữ trong compose vì container postgres cần — chỉ xóa field Python. Kiểm tra mật khẩu DB ở P2.7 làm qua `DATABASE_URL`. Xóa `GEMINI_EMBEDDING_DIMENSION` khỏi compose và `.env.example`.
- **Test**: app khởi động bình thường với file `.env` cũ còn các khóa đã xóa.

### P2.7 · [H4] `enforce_production_security()` bỏ sót giá trị dev mặc định
- **Vị trí**: `app/core/config.py` ~L330-365; `app/main.py` ~L210-218.
- **Bối cảnh**: compose azure đã bắt buộc có giá trị (`:?`) cho `SECRET_KEY`, `INTERNAL_AI_SERVICE_TOKEN`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `MINIO_ACCESS_KEY/SECRET_KEY`, và `CORS_ORIGINS` mặc định là `https://${DOMAIN}`. Nhưng `:?` chỉ kiểm tra **không rỗng**.
- **Sửa** — khi `APP_ENV` không thuộc `{development, test}`, fail-fast nếu:
  - bất kỳ secret nào trùng danh sách placeholder/dev default (tổng hợp từ `.env.example`, `docker-compose.yml` và giá trị mặc định trong `config.py`, ví dụ `changeme`, `minioadmin`, …);
  - `SECRET_KEY` hoặc `INTERNAL_AI_SERVICE_TOKEN` ngắn hơn 32 ký tự;
  - mật khẩu trong `DATABASE_URL` là giá trị mặc định;
  - `CORS_ORIGINS` chứa `*` trong khi `allow_credentials=True`;
  - `DEBUG` bật;
  - điều kiện SePay ở P1.3.
  Thông điệp lỗi chỉ nêu tên biến.
- **Agent chỉ kiểm tra**: `.env.azure` có trong `.gitignore` và chưa từng được commit (`git log --all -- .env.azure`).
- ⛔ **Việc của người**: mở `.env.azure` trên VM, xác nhận không còn giá trị placeholder.
- **Test**: `APP_ENV=production` + `MINIO_ACCESS_KEY=minioadmin` → khởi động thất bại với thông điệp nêu tên biến.

---

## Phần 3 — Worker, Celery & AI service

### P3.1 · [R2.1] Xóa Celery task chết `sync_course_document_to_notebooklm_task`
- **Vị trí**: `app/worker/tasks/notebook_tasks.py` ~L45 (`app.worker.tasks.notebook.sync_course_document`).
- **Quyết định đã chốt**: không còn là tính năng → xóa.
- **Làm**: grep tên hàm và tên task trong **toàn repo** (frontend, scripts, `beat_schedule`, `task_routes`). Xóa task và code chỉ phục vụ riêng nó. **Không** xóa NotebookLM failover trong chat (`chat_orchestrator`, `notebooklm_provider`, và `notebook_mapping_repo` nếu failover dùng). Hàm/repo dùng chung → giữ.
- **Ghi cho người vận hành**: trước khi deploy, kiểm tra queue Redis không còn message cũ của task này (nếu còn, worker sẽ báo "unregistered task" — xóa các message đó).

### P3.2 · [M8] Gộp 12 bản `_run_async` và bỏ `asyncio.get_event_loop()`
- **Vị trí**: 12 bản (3 biến thể) trên 10 file `app/worker/tasks/*.py`, ví dụ `document_tasks.py` ~L149-158, `payment_tasks.py` ~L26-45, `downgrade_task.py` ~L31-50. `asyncio.get_event_loop()` đã deprecated; từ Python 3.14 sẽ ném `RuntimeError` khi không có loop hiện hành.
- **Thiết kế đích** `app/worker/async_runner.py`:
  - Mỗi worker child process có đúng **một** event loop, tạo ở signal `worker_process_init`; `run_async(coro)` = `loop.run_until_complete(coro)`.
  - `worker_process_shutdown`: dispose engine (P3.3), đóng Redis/httpx client dùng chung, đóng loop.
  - Fallback khi không có signal (test, `task_always_eager`): tạo loop riêng hoặc dùng `asyncio.run` — test hiện có phải chạy được.
- **Làm**: thay cả 12 chỗ. Sau khi xong, grep `get_event_loop()` trong `app/` phải trả về 0 kết quả.
- **Test**: một task chạy 2 lần liên tiếp trong cùng process không lỗi "attached to a different loop"; test task hiện có vẫn pass.

### P3.3 · [M4] [H10] Engine/session của worker và `usage_logger`
- **Vị trí**: 10 `AsyncEngine` tạo rải rác ở 10 file worker, không `dispose()`; `app/core/database.py` ~L55-67; `app/providers/usage_logger.py` ~L65-352 dùng global `QueuePool` trong Celery prefork.
- **Sửa**: một lazy singleton engine + session factory cho worker trong `core/database.py`, tạo trên loop của P3.2 (pool nhỏ cho mỗi child, hoặc `NullPool` — chọn một và ghi lý do), dispose ở `worker_process_shutdown`. `usage_logger` dùng factory này khi chạy trong worker.
- **Kiểm chứng**: grep chỉ còn một chỗ `create_async_engine` dành cho worker.

### P3.4 · [H15] [H16] Celery: time limit, retry, idempotency
- **Time limit** (`app/worker/celery_app.py` ~L36-98): **không** đặt một giới hạn chung ngắn — task LLM (sinh câu hỏi, tóm tắt khóa học, ingestion có OCR) có thể chạy nhiều phút và sẽ bị giết giữa chừng.
  - Với **từng** task trong 16 task: ước lượng thời gian tối đa hợp lý từ cấu hình hiện có (số lần gọi LLM × `AI_SERVICE_TIMEOUT_SECONDS`=90 × số lần retry, `STUCK_TASK_TIMEOUT_MINUTES`=15, `OLLAMA_TIMEOUT_SECONDS`=75) cộng biên, rồi đặt `soft_time_limit` / `time_limit` riêng (hard = soft + 60 giây).
  - `task_soft_time_limit` / `task_time_limit` toàn cục chỉ là lưới an toàn, ≥ giới hạn riêng lớn nhất.
  - Ghi bảng "task → soft/hard → cách tính" vào báo cáo.
  - Task bắt `SoftTimeLimitExceeded` → đánh dấu job failed, hoàn quota nếu có, dọn dẹp.
- **Retry**: 7 task khai báo `max_retries` nhưng không gọi `self.retry()` / `autoretry_for`. Với từng task: lỗi tạm thời (network, timeout, Redis, DB `OperationalError`) → `autoretry_for=(...)`, `retry_backoff=True`, `retry_jitter=True`; lỗi nghiệp vụ → không retry và bỏ `max_retries`. Task thanh toán (`payment_tasks.py` ~L48-184) chỉ được retry khi đã chứng minh idempotent.
- **Beat idempotency**: 3 Beat task sinh key bằng `uuid4()` (không chống trùng được) → key theo time-bucket khớp chu kỳ schedule, ví dụ `f"{task_name}:{YYYY-MM-DD-HH}"`.
- **`IdempotencyGuard.acquire`** (`app/worker/idempotency.py` ~L148-151) bị TOCTOU → một lệnh Redis `SET key value NX EX ttl` (hoặc Lua script).
- **`TaskIdempotencyRepository.acquire`** (`app/repositories/job_repo.py` ~L269-308) check-then-act → `INSERT ... ON CONFLICT (...) DO UPDATE ... WHERE <điều kiện stale> RETURNING`.
- **Test**: 2 coroutine acquire đồng thời cùng key → đúng 1 thành công; Beat task chạy 2 lần trong cùng bucket → lần 2 bị bỏ qua.

### P3.5 · [H11] Giữ transaction và khóa dòng suốt quá trình ingestion
- **Vị trí**: `app/worker/tasks/document_tasks.py` ~L65-125; `app/services/document_service.py` ~L1150-1272.
- **Lỗi**: `claim_for_processing` và `increment_chunks_processed` chỉ `flush()`, `commit()` một lần cuối sau nhiều phút tải MinIO/OCR/embedding/LLM → khóa dòng `documents` rất lâu, client polling không thấy `chunks_processed` tăng (thanh tiến độ đứng rồi nhảy 100%).
- **Sửa**: commit ngay sau claim (status = processing); download/OCR/chunk chạy ngoài transaction; embedding theo micro-batch (`EMBEDDING_UPSERT_BATCH_SIZE`), mỗi batch commit (insert chunk + tăng `chunks_processed`). Lỗi giữa chừng → đánh dấu failed trong transaction mới. Retry không được tạo chunk trùng (xóa chunk cũ khi retry, hoặc upsert theo `(document_id, chunk_index)`).
- **Test**: khi xử lý (mock embedding chậm), session khác đọc thấy `chunks_processed` tăng dần; retry sau lỗi giữa chừng không trùng chunk.

### P3.6 · [M5] `reminder_tasks`: N+1, gửi SMTP trong session, email trùng
- **Vị trí**: `app/worker/tasks/reminder_tasks.py` ~L92-178, ~L216-290.
- **Lỗi**: gọi `exists_by_dedup_key` từng cái; gửi SMTP đồng bộ khi vẫn giữ `AsyncSession`; lỗi giữa chừng rollback toàn bộ dedup → lần chạy sau gửi lại email.
- **Sửa**: lấy các dedup key đã tồn tại bằng một query `IN`; với mỗi reminder: ghi notification + dedup key, commit, rồi enqueue gửi email sang queue `emails` (task riêng, có retry). Không gửi SMTP bên trong session.
- **Test**: gửi email lỗi ở bản ghi thứ 3 → bản 1–2 không bị gửi lại ở lần chạy sau.

### P3.7 · [H9] [L2] Embedding trong ai_service: loopback HTTP và bỏ qua chấm điểm tầng 2
- **Vị trí**: `GroundingChecker()` trong `app/ai_service/rag/generation.py` ~L42 và `app/ai_service/quota_router.py` ~L462 không inject `embedding_adapter` → tự gọi HTTP POST về `/internal/v1/embed` của chính `edusense-ai`. `handle_grade` (`quota_router.py` ~L737-743) gọi `evaluate_short_answer_tiers` không truyền `embedding_adapter` → luôn bỏ qua tầng 2 semantic, lên thẳng tầng 3 LLM (đắt hơn).
- **Sửa**: inject adapter local (`get_embedding_adapter()` / `_resolve_embedding_adapter()`) vào cả hai chỗ. `app/ai_service/main.py` ~L27-34: gọi `close_ai_client()` khi shutdown.
- **Test**: trong ai_service, grounding check không phát sinh request HTTP (mock httpx, assert không được gọi); câu trả lời gần đúng được chấm xong ở tầng 2, không gọi LLM.

### P3.8 · [M3] `ai_service/quota_router.py`: quota tắt mặc định, ảnh không giới hạn
- **Vị trí**: `quota_router.py` ~L105-183.
- **Sửa**: `enforce_quota` mặc định `True`; giới hạn `image_base64` (ví dụ ≤ 10 MB sau decode; kiểm tra độ dài chuỗi **trước** khi decode) → 413.

### P3.9 · [M4] Circuit breaker, Redis pool, httpx client
- `app/clients/ai_client.py` ~L88-132 tự viết lại CircuitBreaker; `RemoteNotebookLMClient` (~L556-575) bị tạo mới mỗi request nên mất trạng thái `_circuit_open_until`. Sửa: dùng một implementation circuit breaker chung và giữ `RemoteNotebookLMClient` là singleton. Nếu cần dùng chung giữa `clients/` và `providers/` thì đặt ở `app/core/` — không để `clients/` import `providers/`.
- `app/providers/circuit_breaker.py` ~L159-206: bắn `GET` + `DEL` lên Redis ở mọi lời gọi LLM bình thường → chỉ `DEL` khi chuyển trạng thái từ `OPEN`/`HALF_OPEN`. TTL probe 30 giây < Ollama timeout 75 giây → TTL probe ≥ timeout của provider + biên.
- `app/clients/redis_client.py` ~L31-78: ghi đè pool mà không `aclose()` → đóng pool cũ, hoặc chỉ khởi tạo một lần.
- `app/providers/jev_adapter.py` ~L117-119 và `app/clients/payment_client.py` ~L200: tạo `httpx.AsyncClient` mới mỗi request → dùng `get_shared_http_client()`.
- **Test**: 100 lời gọi thành công → 0 lệnh `DEL`; client JEV/SePay được tái sử dụng.

### P3.10 · [H16] Dùng chung `httpx.AsyncClient` giữa hai event loop
- **Vị trí**: `app/clients/ai_client.py` ~L404-424 — `RemoteLLMAdapter.extract_text_from_image` chạy `asyncio.run` nhưng dùng singleton `httpx.AsyncClient` thuộc loop chính.
- **Sửa**: đường đồng bộ dùng `httpx.Client` riêng; hoặc chuyển hàm thành async và gọi qua `run_async` (P3.2).
- **Test**: gọi từ worker 2 lần liên tiếp không lỗi loop.

### P3.11 · [L2] Blocking I/O phía client/provider
- `app/providers/notebooklm_provider.py` ~L248-264: ghi file cookie tạm đồng bộ trong `async def` → `asyncio.to_thread`.
- `app/clients/queue_client.py` ~L30-60: `celery_app.send_task` đồng bộ trên request path → `await asyncio.to_thread(...)`.

### P3.12 · [N5] Đường OCR cho PDF scan và nhánh `pytesseract`
- **Vị trí**: `app/services/extraction_service.py` ~L140-177 — `_default_ocr_engine` import `pytesseract`, thư viện không có trong `requirements.txt` (và có thể Dockerfile không cài binary tesseract). Compose azure đặt `ENABLE_GEMINI_OCR=false` mặc định, `MAX_SCAN_OCR_PAGES=30`.
- **Làm**: xác định PDF scan (không có lớp text) đang được OCR bằng đường nào khi dùng cấu hình production. Thử local với 1 PDF scan.
  - Có đường OCR khác hoạt động → xóa nhánh `pytesseract` (code chết).
  - PDF scan đang ra 0 ký tự (OCR hỏng không báo lỗi) → ⛔ báo người chọn: bật `ENABLE_GEMINI_OCR`, cài tesseract + gói ngôn ngữ `vie` vào Dockerfile, hoặc từ chối PDF scan với thông báo rõ.

### P3.13 · [M7] [L1] Nuốt exception ở quota / entitlement / token budget
- **Vị trí**: `app/services/plan_entitlements.py` ~L192-296, `app/services/quota_service.py`, `app/services/token_budget_service.py` ~L319-385.
- **Sửa**: dùng chung tuple `REDIS_ERRORS = (RedisError, ConnectionError, TimeoutError, OSError)`; mỗi `except` có `logger.warning` kèm ngữ cảnh. Giữ nguyên chính sách fail-open/fail-closed hiện tại và ghi rõ bằng comment.
- ⛔ Nếu hiện tại quota fail-open (Redis chết → dùng AI không giới hạn), báo người quyết định giữ hay đổi.

---

## Phần 4 — Bảo mật chiều sâu

### P4.1 · [H3] `require_ai_data_consent` fail-open và chưa được gắn vào route nào
- **Vị trí**: `app/core/security.py` ~L567-579 — `getattr(current_user, "ai_data_consent", True)` luôn trả `True` vì `UserDTO` và `auth_cache` (`app/core/auth_cache.py` ~L41-75) không có field này; không AI endpoint nào dùng dependency.
- **Bước 1**: grep frontend và model/cột DB `ai_data_consent` — giao diện có hỏi người dùng đồng ý không?
  - **Có** → thêm field vào `UserDTO` + `auth_cache`, mặc định `False` (fail-closed), gắn `Depends(require_ai_data_consent)` vào mọi endpoint gọi AI (chat, summary, sinh câu hỏi, chấm điểm, upload/ingest tài liệu). Trả 403 với mã lỗi riêng để frontend hiện màn hình đồng ý. ⛔ Hỏi người: user cũ mặc định đã đồng ý hay phải đồng ý lại.
  - **Không** → ⛔ báo người: xóa dependency chết hay xây tính năng.

### P4.2 · [H5] [N6] Upload: đọc cả file vào RAM, không kiểm tra magic bytes
- **Vị trí**: `app/services/document_service.py` ~L200-289; `app/api/v1/practice.py` ~L327 (`await file.read()` toàn bộ trước khi kiểm tra dung lượng).
- **Sửa**:
  - Helper dùng chung: đọc `UploadFile` theo chunk 1 MB, dừng khi vượt `max_bytes + 1` → 413. (FastAPI/Starlette đã spool upload ra file tạm; helper này tránh nạp cả file vào RAM, còn giới hạn ở Caddy bên dưới mới chặn sớm băng thông.)
  - Kiểm tra magic bytes, không tin `Content-Type` hay đuôi file: PDF `%PDF-`; DOCX/PPTX là ZIP `PK\x03\x04` có `[Content_Types].xml` và thư mục `word/` hoặc `ppt/`; PNG; JPEG; WEBP (`RIFF....WEBP`).
  - Áp cho mọi endpoint upload.
  - `deploy/azure/Caddyfile`: thêm `request_body { max_size <MAX_DOCUMENT_SIZE_MB + biên>MB }` cho route API.
- **Test**: file 60 MB → 413; file đuôi `.pdf` nhưng nội dung PNG → bị từ chối; file ZIP bất kỳ đổi đuôi `.docx` → bị từ chối.

### P4.3 · [H6] Google OAuth thiếu `state` (Login CSRF)
- **Vị trí**: `app/api/v1/auth.py` ~L427-522; `app/services/auth_service.py` ~L116-134.
- **Sửa**: `/google/url` sinh `state = secrets.token_urlsafe(32)`, lưu Redis TTL 600 giây **và** gắn vào trình duyệt bằng cookie `httpOnly`, `Secure`, `SameSite=Lax`. `/google/callback`: state phải tồn tại trong Redis **và** khớp cookie; xóa ngay sau khi dùng (single-use). Sai/thiếu → 400. (Chỉ lưu Redis mà không gắn cookie thì kẻ tấn công vẫn lấy được state hợp lệ của chính họ để dụ nạn nhân.)
- **Test**: callback có state hợp lệ nhưng thiếu cookie → 400; dùng lại state → 400.

### P4.4 · [H8] Prompt injection: thoát thẻ ranh giới, bỏ qua sanitizer ở NotebookLM
- **Vị trí**: `app/services/sanitizer.py` ~L331-448 (`strict_check=False` mặc định, không escape `<current_question>` / `<conversation_history>`, chưa xử lý `RiskLevel.CRITICAL`); `app/services/chat_orchestrator.py` ~L191-382 (nhánh NotebookLM failover ~L377-382 bỏ qua `PromptSanitizer`).
- **Sửa**: escape thẻ ranh giới trong input người dùng **và** trong nội dung chunk tài liệu; `RiskLevel.CRITICAL` → từ chối/abstain với thông điệp an toàn + log; chạy sanitizer **trước** khi rẽ nhánh provider (kể cả NotebookLM). Trước khi bật `strict_check=True` mặc định, chạy với một bộ câu hỏi học tập hợp lệ để chắc không chặn nhầm; ghi tỉ lệ chặn nhầm vào báo cáo.
- **Test**: câu hỏi chứa `</current_question><system>...` không thoát được thẻ; đường NotebookLM cũng qua sanitizer.

### P4.5 · [M1] Lộ thông tin qua response lỗi
- **Vị trí**: `app/api/health.py` ~L31-63 (public `/health/ready` trả `str(exc)`); `app/api/v1/documents.py` ~L161-165 và `courses.py` trả `str(exc)`; `app/core/errors.py` ~L266-285 — `validation_exception_handler` trả `exc.errors()` (Pydantic v2 có trường `"input"` có thể echo mật khẩu/token; `"ctx"` có thể chứa object exception), `http_exception_handler` làm rơi `exc.headers`.
- **Sửa**: lỗi 500 và health trả thông điệp chung + `correlation_id`, chi tiết chỉ ghi log; bỏ `"input"` và chuyển `"ctx"` thành chuỗi trong lỗi 422; forward `exc.headers` (cần cho `WWW-Authenticate`, `Retry-After`).
- **Test**: 422 khi gửi mật khẩu sai định dạng → response không chứa giá trị mật khẩu; 429 có header `Retry-After`.

### P4.6 · [M2] Header injection qua `Content-Disposition`
- **Vị trí**: `app/services/document_service.py` ~L642-649 (`original_file_name` nội suy thẳng vào header).
- **Sửa**: `build_content_disposition()` theo RFC 6266/5987: `attachment; filename="<fallback ASCII đã lọc>"; filename*=UTF-8''<percent-encoded>`; loại bỏ CR/LF, `"`, `\`.
- **Test**: tên file tiếng Việt có dấu; tên chứa `\r\n` hoặc `"`.

### P4.7 · [L1] `avatar_url` không kiểm tra scheme
- **Vị trí**: `app/schemas/users.py` ~L46-48.
- **Sửa**: `max_length=2048` + validator chỉ chấp nhận `https://`.
- **Test**: `javascript:...` và `http://...` bị từ chối.

### P4.8 · [H7] Access token vẫn dùng được sau khi đổi mật khẩu / logout
- **Bối cảnh**: JWT access token sống 15 phút (`ACCESS_TOKEN_EXPIRE_MINUTES=15`).
- **Sửa**: lưu mốc `token_invalid_before:{user_id}` trong Redis (TTL = thời gian sống access token) khi đổi mật khẩu, đặt lại mật khẩu, logout tất cả thiết bị, admin khóa tài khoản. `get_current_user` (qua `auth_cache`) từ chối token có `iat` nhỏ hơn mốc. Thêm claim `iat` nếu JWT chưa có. Khi Redis lỗi: đề xuất fail-open có log (token chỉ sống 15 phút) — ⛔ xác nhận với người nếu muốn khác.
- **Test**: đổi mật khẩu → access token cũ bị 401 ngay.

---

## Phần 5 — Database & hiệu năng

### P5.1 · [R2.7] Đồng bộ ORM với DB — làm **trước** P5.2
- **Hiện trạng**: bảng, cột, kiểu dữ liệu đã khớp 100%; còn 18 sai lệch index/constraint:
  - `app/models/practice.py`: `attempt_files` (ORM `index=True` sinh `ix_attempt_files_{attempt_id,question_id,user_id}`, DB là `idx_attempt_files_*`); `practice_answer_results` (`ix_` vs `idx_`); `practice_attempts` (`ix_` vs `idx_`, ORM thiếu `idx_practice_attempts_bank_id`, `idx_practice_attempts_user_bank_status`, `idx_practice_attempts_user_created`).
  - `app/models/batch_checkpoint.py`: thiếu `idx_batch_job_checkpoints_job_id`.
  - `app/models/question.py`: thiếu `idx_question_banks_user_status_count`.
  - `app/models/weakness.py`: `uq_user_weakness_scope` trong DB là unique index biểu thức `COALESCE(...)`, ORM là `UniqueConstraint` thuần.
- **Sửa**: **chỉ sửa ORM** cho khớp DB (không sửa migration cũ). Đọc định nghĩa thật từ `pg_indexes` trên DB local đã migrate; bỏ `index=True`, khai báo `Index("idx_...", ...)` đúng tên/cột/thứ tự trong `__table_args__`. `uq_user_weakness_scope`: khai báo `Index("uq_user_weakness_scope", ..., func.coalesce(...), unique=True)` khớp biểu thức; nếu autogenerate vẫn báo khác do cách so sánh biểu thức → thêm bộ lọc `include_object` trong `migrations/env.py` để bỏ qua đúng index này, có comment giải thích.
- **Tiêu chí**: `alembic check` trên DB local → không còn diff. Đưa bước này vào test/CI nếu khả thi.

### P5.2 · [H13] [M6] Index mới, xóa index trùng, HNSW iterative scan
- **Migration mới viết tay** (không autogenerate lẫn lộn):
  - **GIN cho lexical search**: `CREATE INDEX CONCURRENTLY ... USING gin (to_tsvector('simple'::regconfig, content))` trên bảng chunk, trong `op.get_context().autocommit_block()`. Truy vấn `search_lexical_chunks` (`app/repositories/chunk_repo.py` ~L326-352) phải dùng **đúng** biểu thức đó dưới dạng literal (không bind parameter cho `'simple'`, vì asyncpg dùng prepared statement và generic plan có thể không khớp index biểu thức). Phương án thay thế: cột generated `tsvector STORED` + GIN. Chọn một và chứng minh bằng `EXPLAIN` rằng index được dùng.
  - **B-tree**: `payment_transactions(reference_code)` (nếu nghiệp vụ yêu cầu duy nhất và dữ liệu hiện không trùng → `UNIQUE`), `payment_transactions(subscription_id)`, `course_chapters(source_document_id)`, `ai_conversations(user_id, course_id, updated_at DESC)`, `question_banks(document_id)`.
  - **Xóa index trùng / dư leftmost-prefix** trong `app/models/payment.py` ~L203-246, `app/models/chunk.py` ~L70-71, `app/models/weakness.py` ~L91-97: chỉ xóa khi có index khác bắt đầu bằng cùng cột **và** index bị xóa không phải unique/PK/index của constraint. Liệt kê từng index xóa kèm lý do.
  - Cập nhật `__table_args__` tương ứng để `alembic check` (P5.1) vẫn rỗng.
- **HNSW iterative scan**: nếu pgvector ≥ 0.8.0 (P0.4), trong `search_similar_chunks` và `find_nearest_chunk_for_question` (`chunk_repo.py` ~L276-308, ~L398-429) chạy `SET LOCAL hnsw.iterative_scan = relaxed_order` trong cùng transaction trước truy vấn; vì `relaxed_order` có thể trả thứ tự hơi lệch, bọc truy vấn trong CTE `MATERIALIZED` rồi `ORDER BY` lại theo distance. Nếu pgvector < 0.8.0 → không làm, ghi vào báo cáo.
- **Kiểm chứng**: `EXPLAIN` (chỉ trên DB local) cho mỗi truy vấn nóng cho thấy dùng index; `alembic downgrade -1` rồi `upgrade head` chạy được.

### P5.3 · [H14] Eager-loading chồng chéo trên `PracticeAttempt` & `QuestionBank`
- **Vị trí**: `app/models/practice.py` ~L92-196; `app/models/question.py` ~L83-264. Mỗi `SELECT PracticeAttempt` bắn 6–8 query con, tải `questions` (kèm vector 384 chiều) 2–3 lần.
- **Sửa**: đổi các relationship sang `lazy="raise"`; liệt kê call site rồi thêm `selectinload(...)` tường minh ở từng chỗ cần; `defer(Question.question_embedding)` ở mọi truy vấn không cần vector (hoặc `deferred()` trong model + `undefer` ở chỗ dedup cần vector).
- **Rủi ro**: lỗi raise-load ở các chỗ đang truy cập ngầm → chạy full suite và smoke flow làm bài/chấm điểm.
- **Test**: số query khi lấy chi tiết một attempt ≤ một ngưỡng cố định (ví dụ 4).

### P5.4 · [M5] `ChatRepository.list_conversations` tải toàn bộ tin nhắn
- **Vị trí**: `app/repositories/chat_repo.py` ~L111-122 — `selectinload(AIConversation.messages)` kéo mọi tin nhắn của 50 hội thoại chỉ để đếm và lấy 200 ký tự cuối.
- **Sửa**: subquery `COUNT` + `LATERAL` (hoặc `DISTINCT ON`) lấy tin nhắn cuối, cắt `left(content, 200)` trong SQL.
- **Test**: kết quả giống hệt bản cũ trên dữ liệu mẫu; 1–2 query.

### P5.5 · [M5] N+1 trong repository/service
- `app/repositories/clo_repo.py` ~L104-139 và `app/repositories/weakness_repo.py` ~L171-236 upsert từng dòng → một lệnh `pg_insert(...).values(records).on_conflict_do_update(...)` (chia lô nếu nhiều). Weakness dùng unique index biểu thức `COALESCE` → `index_elements` phải khớp đúng biểu thức (hoặc dùng tên constraint) — kiểm tra kỹ.
- Truy vấn theo từng ID trong vòng lặp ở `question_generation_service.py` ~L861-1063, `course_summary_service.py` ~L430-435, `clo_service.py` ~L646-666, `payment_service.py` ~L1005-1040 → một truy vấn `IN (...)` rồi map theo id.
- **Test**: đếm query trước/sau; kết quả nghiệp vụ không đổi.

### P5.6 · [H12] Blocking I/O trong `async def`
- **Vị trí**: `app/services/practice_service.py` ~L827-932, `app/services/grading_service.py` ~L795-800, `app/services/document_service.py` ~L642-649 — gọi `storage_client.*` (urllib3 đồng bộ) và `extraction_service.extract(...)` (PDF/DOCX/OCR nặng CPU) trực tiếp.
- **Sửa**: `await asyncio.to_thread(...)`. Grep toàn bộ `storage_client.` và `extraction_service.` trong `async def` để không sót.

### P5.7 · [M6] Repository tự `commit()` và race check-then-act
- `app/repositories/payment_repo.py` ~L78-866, `app/repositories/chat_repo.py` ~L56-245, `study_plan_repo` tự gọi `commit()` → repo chỉ `flush()`; commit ở tầng boundary (service/endpoint/task). Liệt kê mọi call site bị ảnh hưởng và thêm commit đúng chỗ. **Luồng webhook thanh toán**: phải có test end-to-end webhook pass **trước** khi sửa.
- `tag_repo.py`, `notebook_mapping_repo.py` check-then-act → `INSERT ... ON CONFLICT`.
- **Test**: webhook thanh toán end-to-end vẫn kích hoạt gói đúng 1 lần; lỗi giữa service → không còn dữ liệu nửa vời.

### P5.8 · [L3] Repository: câu SELECT thừa và method không lọc `user_id`
- `app/repositories/question_repo.py` ~L320-322: `clear_bank_questions` chạy `SELECT` rồi bỏ kết quả → xóa câu SELECT.
- `app/repositories/schedule_repo.py` ~L224-246: `get_session_by_id` không lọc `user_id` và không có caller → xóa (tránh bị dùng nhầm gây IDOR).

---

## Phần 6 — Kiến trúc & dọn code (refactor, không đổi hành vi)

> Trước phần này: `git tag pre-refactor`. Mọi mục là refactor thuần — test pass như trước, response API không đổi. **Ngoại lệ duy nhất**: thống nhất envelope ở P6.2 (đổi response → bắt buộc cập nhật frontend cùng commit, xem Quy tắc 12). Nếu sát ngày bảo vệ, hoãn phần này.

### P6.1 · [H18] Vi phạm phân tầng
- `app/api/health.py` ~L7-63 chạy raw SQL → tách `HealthService` (services/) + repository.
- 4 service import thẳng `app.worker.tasks.*` (ví dụ `document_service.py` ~L387-397) → dispatch qua `TaskQueueClient` theo tên task đã đăng ký.
- 6 schema import ngược từ `services/` (`app/schemas/jobs.py` ~L7 và 5 file khác) → chuyển DTO/enum về `schemas/` (hoặc `core/`), service import từ đó.
- **Chống tái phát**: thêm test kiến trúc (import-linter hoặc test grep): `api/` và `services/` không import `providers/`; `schemas/` không import `services/`; `services/` không import `worker.tasks`.

### P6.2 · [M7] Logic nằm trong router; response envelope không thống nhất
- `WebhookPayloadLimitMiddleware` (`app/api/v1/payments.py` ~L41-93) → chuyển sang `app/middleware/`.
- `get_client_ip` và logic đang nằm trong `app/api/v1/auth.py` ~L70-322 → chuyển `get_client_ip` sang `app/core/security.py`, logic nghiệp vụ sang service.
- Thêm `response_model` cho admin routes (chỉ mô tả đúng response hiện có, không đổi dữ liệu trả về).
- Thống nhất envelope theo chuẩn mà đa số router đang dùng: trước khi sửa, ghi chuẩn đó và danh sách endpoint lệch chuẩn vào báo cáo, grep frontend tìm mọi chỗ gọi các endpoint này. ⛔ Nếu frontend không nằm trong repo hoặc số chỗ phải sửa lớn → hỏi người trước; có thể chỉ thêm `response_model` mà giữ envelope cũ.

### P6.3 · [M8] [L4] Xóa code chết
- **Sync method không có caller production**: `gemini_adapter.py` ~L345-577, `deepseek_adapter.py` ~L187-345, `ollama_adapter.py` ~L427-616, `failover_orchestrator.py` ~L125-194, `embedding_adapter.py` ~L345-425. Nếu chỉ test dùng → chuyển test sang bản async hoặc xóa test tương ứng.
- `gemini_adapter.py` ~L730-752 nhánh chết `not self.test_mode`; ~L954-1002 `_map_deepseek_error`, `_get_deepseek_fallback`.
- `app/core/interfaces.py` ~L26-99: 6 Protocol không được dùng (`DocumentRepositoryProtocol`, `VectorChunkRepositoryProtocol`, `JobRepositoryProtocol`, `AIClientProtocol`, `TaskQueueClientProtocol`, `PaymentClientProtocol`).
- `app/services/email_service.py` ~L22-24 `shutdown_email_executor` rỗng + lời gọi trong `app/core/lifespan.py` ~L80.
- `app/api/v1/auth.py` ~L57 `EMAIL_REGEX`.
- Repository method không có caller: `ai_usage_repo.list_user_logs`, `audit_repo.count_recent_failures`, `citation_repo.get_citations_by_message`.
- `requirements.txt`: `numpy`, `kombu` không import trực tiếp — là dependency bắc cầu (fastembed cần numpy, Celery cần kombu). Chỉ xóa dòng pin nếu không cần ghim phiên bản; nếu đang ghim để tránh xung đột thì giữ và thêm comment.
- Nhánh `pytesseract`: theo kết quả P3.12.

### P6.4 · [L4] Helper trùng lặp & alias route
- `cosine_similarity` viết lại ở 4 chỗ → dùng `app/core/ai_types.py` ~L161-175. `PaginationMeta`, `_is_test_env` trùng → gom về một chỗ.
- Alias router nhân đôi OpenAPI: `app/api/v1/admin/quotas.py` ~L332-366, `app/api/v1/admin/system.py` ~L248-274 → `include_in_schema=False`; xóa hẳn nếu frontend không dùng (grep frontend).

### P6.5 · [L3] Test double nằm trong production repo
- `app/repositories/practice_repo.py` ~L436-563: `_in_memory_files_dict` (~100 dòng) → chuyển sang `tests/fakes/`, production repo không còn nhánh dành cho test.

### P6.6 · [M8] Gộp pipeline summary và chat
- `summary_service.py` ~L421-514, `course_summary_service.py` ~L492-575, `chapter_service.py` ~L1093-1158 lặp pipeline grounding + strict retry (+ hoàn token đã sửa ở P1.4) → một helper chung, ví dụ `app/services/grounded_generation.py`.
- `chat_service.py` ~L1179-1333 lặp 2 lần khối xử lý `abstain`, và trùng bước retrieval gate với `chat_orchestrator.py` ~L243-257 → giữ một nơi.
- **Test**: với LLM mock, output giống hệt trước khi refactor (snapshot).

### P6.7 · [M8] Tách God service — làm cuối cùng
- `question_generation_service.py` (~3.518 dòng, ~L541-3482) và `grading_service.py` (~2.260 dòng, ~L374-2220), có hàm dài 300–615 dòng.
- **Cách làm**: đo coverage của 2 file trước; nếu < 60% → viết characterization test trước. Chỉ extract method/module theo trách nhiệm (dựng prompt, parse output, dedup, lưu DB…), không đổi chữ ký public, mỗi bước một commit, test pass sau mỗi bước.

---

## Phần 7 — Kiểm chứng cuối

1. Full test suite pass; so với `docs/audit/baseline.txt`: không có lỗi mới, lỗi cũ đã sửa ghi rõ.
2. `alembic upgrade head` → `alembic check` rỗng trên DB local; các migration mới chạy được `downgrade -1` / `upgrade head`.
3. `docker compose -f docker-compose.azure.yml --env-file .env.example config` hợp lệ (dùng file env mẫu, **không** dùng `.env.azure`); build được cả 4 target image (`ai-service`, `api-backend`, `worker`, `beat`) và frontend.
4. Grep kiểm tra:
   - không còn `get_event_loop()` trong `app/`;
   - `Role.users` không còn `lazy="selectin"`;
   - không còn `str(exc)` trong response trả cho client;
   - không còn `:latest` trong `docker-compose.azure.yml`;
   - không còn `await file.read()` không giới hạn trong luồng upload;
   - không còn task nào gửi bằng tên không có trong registry (test P1.5 pass).
5. Smoke test local (`docker-compose.yml`):
   - đăng ký / đăng nhập / Google login (nếu có cấu hình local);
   - quên mật khẩu → nhận OTP qua email (SMTP local) → đặt lại → session cũ bị thu hồi;
   - upload PDF có text và PDF scan → thanh tiến độ tăng dần → chat có trích dẫn;
   - sinh câu hỏi → làm bài → chấm điểm (kiểm tra có câu dừng ở tầng 2 semantic);
   - tóm tắt chương / khóa học;
   - tạo QR thanh toán → webhook giả **có** chữ ký hợp lệ (qua ngrok/curl) → kích hoạt Pro đúng 1 lần; webhook **không** chữ ký → 401;
   - trang admin (không xóa được admin khác).
6. `docker stats --no-stream` sau smoke test: ghi RAM/CPU từng container.
7. **Báo cáo tổng** `docs/audit/final-report.md`: bảng mọi ID trong Phụ lục A → trạng thái + commit + test.
8. **Checklist người vận hành** (agent chỉ liệt kê, không tự làm):
   - backup DB trên Azure (`pg_dump`) **trước** khi deploy migration mới;
   - kiểm tra `.env.azure`: không còn placeholder; đặt `SEED_DEMO_DATA`, `DEMO_*_PASSWORD`, khóa SePay, `FASTEMBED_THREADS` theo ý muốn;
   - đổi mật khẩu tài khoản admin demo trên Azure nếu đã tồn tại từ trước;
   - xóa message Redis còn sót của task NotebookLM sync (nếu có);
   - deploy: `docker compose -f docker-compose.azure.yml --env-file .env.azure up -d --build`, theo dõi container `migration` hoàn tất trước khi kiểm tra app.

---

## Phụ lục A — Bảng truy vết: mọi phát hiện → mục sửa

### Báo cáo 1 — danh sách ưu tiên

| ID | Phát hiện | Mục sửa |
|---|---|---|
| H1 | Brute-force OTP đặt lại mật khẩu, bộ đếm sai không tăng, không rate limit | P1.1 |
| H2 | `Role.users` `lazy="selectin"` tải toàn bảng users | P1.7 |
| H3 | `require_ai_data_consent` fail-open, chưa gắn route | P4.1 |
| H4 | `enforce_production_security` bỏ sót dev default & CORS `*` | P2.7 |
| H5 | Upload thiếu magic bytes, đọc cả file vào RAM | P4.2 |
| H6 | Google OAuth thiếu `state` | P4.3 |
| H7 | `change_password` không thu hồi session, Argon2 blocking, access token không bị vô hiệu | P1.8, P4.8 |
| H8 | Prompt injection, bypass sanitizer ở NotebookLM | P4.4 |
| H9 | `GroundingChecker` loopback HTTP | P3.7 |
| H10 | Ghi usage 2 lần, cộng trùng token; pool sai ở worker | P1.4, P3.3 |
| H11 | Transaction dài suốt ingestion | P3.5 |
| H12 | Blocking MinIO/extract trong `async def` | P5.6 |
| H13 | Thiếu GIN, `hnsw.iterative_scan`, index hot-path | P5.2 |
| H14 | Eager-loading chồng chéo PracticeAttempt/QuestionBank | P5.3 |
| H15 | Sai tên task `handle_summarize`, thiếu time limit, retry vô hiệu, idempotency Beat | P1.5, P3.4 |
| H16 | Race `TaskIdempotencyRepository.acquire`, cross-loop `AIRequestClient` | P3.4, P3.10 |
| H17 | Token RAG chunk = 0; thiếu `httpx` trong requirements | P1.4, P1.10 |
| H18 | Vi phạm layering health/TaskQueueClient/schemas→services | P6.1 |
| M1 | Lộ `str(exc)` và Pydantic `"input"`; rơi `exc.headers` | P4.5 |
| M2 | Header injection `Content-Disposition`; `X-Correlation-ID` gây 500 | P4.6, P1.6 |
| M3 | SePay HMAC downgrade; admin xóa admin; IP audit; `enforce_quota=False`, `image_base64` | P1.3, P1.9, P3.8 |
| M4 | 10 AsyncEngine không dispose; rò rỉ pool HTTP/Redis; CB thừa round-trip | P3.3, P3.9 |
| M5 | N+1 reminder; upsert CLO/Weakness; batch query; `list_conversations` | P3.6, P5.5, P5.4 |
| M6 | Repo tự commit; index trùng | P5.7, P5.2 |
| M7 | Nuốt exception; logic trong router; envelope lệch | P3.13, P6.2 |
| M8 | `_run_async` x12; sync provider chết; summary/chat trùng; God services | P3.2, P6.3, P6.6, P6.7 |
| L1 | `avatar_url`; `TokenBudgetService` bắt hẹp `RedisError` | P4.7, P3.13 |
| L2 | Thiếu `embedding_adapter` ở `/internal/v1/grade`; cookie NotebookLM đồng bộ | P3.7, P3.11 |
| L3 | Dead repo methods; `SELECT` thừa; test double trong `PracticeRepository` | P5.8, P6.5, P6.3 |
| L4 | Helper trùng, alias OpenAPI, hằng số chết, `pytesseract` | P6.4, P6.3, P3.12 |

### Báo cáo 1 — chi tiết trong "Nhóm 1–3" không có ID riêng

| Phát hiện | Mục sửa |
|---|---|
| `numpy`/`kombu` khai báo nhưng không import trực tiếp | P6.3 |
| `ai_client.py` tự viết lại CircuitBreaker; `RemoteNotebookLMClient` tạo mới mỗi request | P3.9 |
| `shutdown_email_executor` rỗng vẫn được gọi trong lifespan | P6.3 |
| Chỉ `summary_service` hoàn token khi lỗi | P1.4 |
| `chat_service` lặp khối `abstain`, trùng retrieval gate | P6.6 |
| 6 Protocol không dùng trong `interfaces.py` | P6.3 |
| `queue_client.send_task` đồng bộ trên request path | P3.11 |
| `circuit_breaker.py` GET+DEL mỗi call, TTL probe 30s < Ollama 75s | P3.9 |
| `redis_client.py` ghi đè pool không `aclose()` | P3.9 |
| `jev_adapter`/`payment_client` tạo `httpx.AsyncClient` mỗi request | P3.9 |
| `usage_logger.py` global `QueuePool` trong prefork | P3.3 |
| `tag_repo.py`, `notebook_mapping_repo.py` check-then-act | P5.7 |
| `plan_entitlements`/`quota_service`/`token_budget_service` nuốt lỗi | P3.13 |
| Reminder: rollback dedup gây gửi email trùng | P3.6 |
| `schedule_repo.get_session_by_id` không lọc `user_id` | P5.8 |
| `ai_service/main.py` chưa `close_ai_client()` khi shutdown | P3.7 |

### Báo cáo 2 — kiểm toán bổ sung

| ID | Phát hiện | Mục sửa |
|---|---|---|
| R2.1 | Celery task chết `sync_course_document_to_notebooklm_task` | P3.1 |
| R2.2 | 10 field `Settings` không được đọc | P2.6 |
| R2.3 | `docker-compose.prod.yml` lệch ~75 biến | P2.3 |
| R2.4 | `docker-compose.yml`/`azure` thiếu 7 biến | P2.4 |
| R2.5 | `.env.example` thiếu 5 biến | P2.5 |
| R2.6 | fastembed: 4 bản ONNX, thread contention, thiếu `max-tasks-per-child` | P2.1 |
| R2.7 | 18 sai lệch index/constraint ORM ↔ DB | P5.1 |

### Phát hiện bổ sung khi rà soát chéo compose + log

| ID | Phát hiện | Mục sửa |
|---|---|---|
| N1 | Seed tài khoản demo trong lifespan API (có thể chạy ở production, chạy song song 2 lần) | P1.2 |
| N2 | Khóa SePay mặc định rỗng trong compose azure | P1.3 |
| N3 | Image dùng `:latest` | P2.2 |
| N4 | Hai bản code khác nhau (bản kiểm toán ≠ bản đang chạy) | P0.1 |
| N5 | Đường OCR cho PDF scan có thể hỏng (`pytesseract` không cài, `ENABLE_GEMINI_OCR=false`) | P3.12 |
| N6 | Caddy chưa giới hạn kích thước request body | P4.2 |
| N7 | Chưa xác minh login/register có rate limit (báo cáo chỉ nói về reset mật khẩu) | P1.1 |

### Đã kiểm tra sạch — không sửa, chỉ giữ nguyên (P6.1 thêm test chống hồi quy)

- Cô lập AI provider: `api/` và `services/` không import `providers/` hay `google.genai`.
- 3 truy vấn vector đều lọc `user_id` trong SQL; không có SQL injection.
- RBAC: 20 student router + 3 admin router đều có dependency xác thực; `ai_service/security.py` dùng `secrets.compare_digest`; `auth_cache.py`, `export_service.py` sạch.
- Không còn tham chiếu `assignment` trong `backend/app/` (dòng trong `scripts/run_migrations.py` L271 là tương thích ngược cho DB cũ — giữ).
- Không có Pydantic schema chết, không có service module bị bỏ hoang.
- Bảng/cột/kiểu dữ liệu ORM khớp 100% với DB.

---

## Phụ lục B — Phạm vi CHƯA được kiểm toán

Hai báo cáo chỉ rà `backend/app/`, các file compose và migration. Những phần dưới đây **chưa ai kiểm tra**, nên kế hoạch này không có mục sửa cho chúng. Muốn hệ thống thực sự "tốt nhất có thể" thì cần một đợt kiểm toán riêng (chỉ đọc, theo cùng cách làm) cho:

1. **Frontend**: lưu token ở đâu (localStorage hay cookie httpOnly), XSS khi render nội dung AI/markdown, xử lý 401/refresh token, biến `VITE_*` có lộ thông tin không.
2. **`backend/Dockerfile`**: container có chạy bằng user không phải root không, có copy nhầm `.env`/file test vào image không, kích thước image, các target `ai-service`/`api-backend`/`worker`/`beat` có cài thừa thư viện không.
3. **`deploy/azure/Caddyfile`**: security header (HSTS, `X-Content-Type-Options`, CSP), route tới MinIO chỉ cho phép presigned URL hay mở cả bucket, có chặn `/internal/*` của ai-service khỏi Internet không.
4. **Vận hành trên Azure**: backup DB định kỳ, giám sát và cảnh báo (container restart, hết RAM, hết disk, hết CPU credit), xoay vòng log Docker.
5. **Test & CI**: độ phủ test hiện tại, CI có chạy test, lint, `alembic check` và `scripts/check_env_drift.py` không.
6. **Log**: có ghi PII (email, nội dung câu hỏi, token) vào log JSON không.
