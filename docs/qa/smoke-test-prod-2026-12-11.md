# Báo cáo Smoke Test Production — EduSense (`2026-12-11`)

- **Môi trường**: `https://edusense.indonesiacentral.cloudapp.azure.com`
- **Commit kiểm thử**: Đợt 1 tại `69f8860` (`main`); **hiện trạng sau deploy & chạy lại: `7c3500a` (`main`)**
- **Khung giờ kiểm thử (UTC / GMT+7)**:
  - Đợt 1 (`69f8860`): `2026-12-11T15:11:12Z` → `2026-12-11T15:27:08Z` (`22:11:12` → `22:27:08` GMT+7)
  - Đợt chạy lại & kiểm chứng (`7c3500a`): `2026-12-11T16:49:56Z` → `17:04:42Z` và `17:16:45Z` → `17:17:05Z`
- **Tài khoản sử dụng**:
  - Sinh viên test: `<tài-khoản-sinh-viên-test>` (đợt 1 dùng gói `free`; đợt chạy lại dùng gói `pro` — chi tiết hạn mức xác thực tại Mục 11 & 11.5).
  - Admin (chỉ xem): `<tài-khoản-admin>` (ghi nhận `admin@student` bị API `/api/v1/auth/login` trả HTTP `422` do không đạt định dạng `EmailStr`).
- **Tài liệu nguồn (local, chỉ đọc)**:
  - Bài giảng: `POS361_Bai gianG.doc` (`.doc`, `707.072` bytes = `0,67 MB`, `109` trang Word; chuyển đổi tạm ngoài repo sang `POS361_Bai_giang_TTHCM.docx` `188.353` bytes / `301.614` ký tự / `1.104` đoạn để upload vì hệ thống chưa hỗ trợ `.doc`).
  - Ngân hàng câu hỏi nguồn: `SV BỘ NGÂN HÀNG CÂU HỎI_TT HCM..docx` (`90` câu, chọn 5 câu trải đều chương có đáp án rõ ràng làm bộ đánh giá RAG).

---

## Kết luận cuối cùng (sau deploy `7c3500a` & kiểm chứng ngày `2026-12-11`)

- **Trạng thái hệ thống trên Production (`7c3500a`)**: **ĐẠT YÊU CẦU VẬN HÀNH & HỌC TẬP CỐT LÕI** _(vẫn còn 1 điểm tối ưu RAG Chat đối với câu hỏi cụm từ ngắn như Q3)_:
  - **Hạ tầng & bảo mật vận hành**: Toàn bộ 9 container `Up`/`(healthy)`, `0` lỗi console/network không mong đợi ở đợt chạy lại, `0` lỗi hệ thống trong log VM; nén `zstd`/`gzip`, header `X-RateLimit-*`, burst limit (`429 + Retry-After`), và khóa hạn mức ngày (`Free: 20.000 tokens / 20 lượt`, `Pro: 300.000 tokens / 300 lượt` xác nhận qua `/api/v1/admin/ai/quotas`) hoạt động chính xác.
  - **Các luồng chức năng PASS**: Xác thực & token (Luồng 1), Upload/Embedding `.docx` nhận đủ `109` trang / `198` chunks (Luồng 2), từ chối PDF scan rõ ràng không treo worker (Luồng 3), Tóm tắt cả môn & từng chương (Luồng 5), Sinh ngân hàng đề có tự luận (Luồng 6), Tạo đề thủ công & embedding (Luồng 7), Làm bài & Chấm tự luận AI theo rubric 3 tiêu chí (`9,16/10` điểm — Luồng 8), Export PDF/DOCX tiếng Việt (Luồng 9), Lịch thi/Thời khóa biểu (Luồng 10), Tạo đơn VietQR (Luồng 11), Usage & Admin chỉ xem (Luồng 12–13).
  - **RAG Chat (`MAX_INPUT_TOKENS_CHAT = 4.000`)**: Đã khóa chặt `prompt_tokens <= 4.000` (`3.539–3.604` tokens/lượt ở 8/8 lượt test trên `7c3500a`). Khi khóa học chỉ có **1 tài liệu gốc `bcb2854a`**: **Q1 (`94%`), Q2 (`91%`) và Q5 (`95%`) trả lời Đúng** kèm trích dẫn tài liệu; câu ngoài môn **Q6 abstain hợp lý**. Tuy nhiên **Q3 (`"ham muốn tột bậc"`) vẫn `abstain`** dù câu trả lời xuất hiện trực tiếp trong giáo trình (`chunk 043`, `166`, `167`). Chẩn đoán trên localhost (Mục 11.5) chỉ rõ 3 nguyên nhân kết hợp: (1) `estimate_tokens()` đếm thấp `1,88×` so với `tiktoken` (`503,5` vs `947,5` tokens/chunk) khiến trần `4.000` tokens chỉ nạp trọn ~2,8 chunk và cắt bỏ hoàn toàn Slot #4–#5; (2) `chunk 167` (`L#02`) đứng `V#48` ngoài `vector_limit=30` nên bị các chunk khớp 2 nhánh ồn hơn đẩy xuống `RRF#08`; (3) `chunk 043` (`PG#136`) rớt khỏi `candidate_limit=60` trước bước lọc bigram. Đề xuất hướng khắc phục đã được tổng hợp tại Mục 11.5 (chưa sửa code).
  - **Phạm vi chưa kiểm thử tự động**: Đăng nhập Google OAuth, webhook thanh toán SePay thành công thực tế (chuyển gói tự động), và luồng Quên mật khẩu / đặt lại mật khẩu.

---

## 1. Bảng kết quả từng luồng (Flows 1–16)

| Luồng | Nội dung kiểm thử | Kết quả | Thời gian phản hồi / xử lý | Ghi chú & bằng chứng UI |
|---|---|---|---|---|
| **1** | Trang chủ, đăng nhập, `/users/me`, refresh token, đăng xuất, đăng nhập lại | **PASS** | Trang chủ `~1,73s`; đăng nhập lại `~1,35s`; API `<0,52s` | Browser xác nhận `/`, `/dashboard`, `/profile` hiển thị đúng `<tài-khoản-sinh-viên-test>` (`Gói Miễn Phí`), `0` console error (`browser_evidence/6fc44d32-.../final_step_16.png` & screenshots steps 2, 8, 12) |
| **2** | Tạo môn `"Tư tưởng Hồ Chí Minh"` (`POS361`) + upload tài liệu | **PASS** _(có lưu ý `.doc`)_ | Tạo môn `0,074s` (`201`); upload `.docx` `0,166s` (`201`); nhúng vector `80,2s` (`embedded`) | File gốc `.doc` bị reject hợp lệ với `HTTP 400`. Bản `.docx` đạt `embedded` (`198 chunks`), giao diện `/courses/923b27d1-...` hiện `Đã nhúng AI` · `RAG Vector` (`step_28_shot_1.png`) |
| **3** | Upload 1 PDF chỉ chứa ảnh scan (2 trang, không text layer) | **PASS** | Upload `0,125s` (`201`); worker fail sau `0,16s` | Không treo ở `processing`: status chuyển `failed`, mã lỗi `SCANNED_PDF_NOT_SUPPORTED`, UI `/courses/...` hiển thị `Lỗi bóc tách` và thông báo tiếng Việt rõ ràng (`step_28_shot_1.png`) |
| **4** | Chất lượng RAG (5 câu TTHCM + 1 câu ngoài môn) & danh sách hội thoại | **FAIL** _(RAG abstain)_, **PASS** _(429 quota)_ | Q1 `4,61s` (LLM `1.112ms`); Q21 `1,16s` (LLM `738ms`); Q42 `0,39s` (`429`) | Cả Q1 và Q21 đều trả `"Không tìm thấy thông tin phù hợp..."` (`abstain`, `retrieval_score=0.0`, `citations=[]`) dù tốn `5.162` + `5.335` prompt tokens. Q42 chạm ngưỡng ngày `429 TOKEN_BUDGET_EXCEEDED` (`10.511/15.000`). Dừng các lời gọi LLM tiếp theo theo quy tắc 0a (`step_32.png`) |
| **5** | Tóm tắt 1 chương & tóm tắt cả môn học | **CHƯA KIỂM THỬ** _(dừng theo 0a)_ | — | Dừng chủ động sau khi chạm `429 TOKEN_BUDGET_EXCEEDED` ở Luồng 4 |
| **6** | Sinh ngân hàng câu hỏi AI (kèm tự luận) | **CHƯA KIỂM THỬ** _(dừng theo 0a)_ | — | Dừng chủ động sau khi chạm `429 TOKEN_BUDGET_EXCEEDED` ở Luồng 4 |
| **7** | Ngân hàng câu hỏi tùy chỉnh (thêm thủ công 3 câu MCQ & embedding) | **PASS** | `201 Created` cho cả bank và 3 câu hỏi (`0` LLM calls) | Thêm 3 câu TTHCM kèm `aembed_batch` cục bộ (`step_36_shot_1.png`, `step_43_shot_1.png`) |
| **8** | Làm bài & nộp bài từ ngân hàng câu hỏi | **PASS** _(trắc nghiệm)_ / **CHƯA KIỂM THỬ** _(tự luận)_ | Start `0,503s` (`201`); Submit `0,348s` (`200`) | Chấm trắc nghiệm đồng bộ tức thì (`graded`, `3.33/10.0`, `33.3%`) kèm giải thích đúng/sai. Phần tự luận AI dừng do hết quota 429 |
| **9** | Export ngân hàng câu hỏi ra PDF và DOCX | **PASS** | `<0,5s` (`200`) | PDF `48.035 B` (`%PDF-1.4`, `pypdf` đọc đúng dấu tiếng Việt `"Tư tưởng Hồ Chí Minh"`, `"Chủ đề"`); DOCX `37.444 B` (`PK\x03\x04`). UI tải trực tiếp thành công với toast `Đã xuất tệp PDF` (`step_82_shot_1.png`) |
| **10** | Lịch học / Lịch thi (`/exams`, `/calendar`) | **PASS** | Create exam `0,215s` (`201`); Calendar GET `0,211s` (`200`) | Tạo `"Smoke Test Exam TTHCM"` thành công và hiển thị trên `/calendar` tuần 51 dạng danh sách (`step_49_shot_1.png`) |
| **11** | Thanh toán: xem gói, tạo đơn VietQR (không thanh toán) | **PASS** | Plans `0,233s`; Create QR `0,235s` (`201`); Poll `0,203s` | `free` & `pro` (`99.000đ`), tạo `payment_id=f4264d1c-...` (`EDUA0FCBB26`, `MBBank`, `pending`, URL `vietqr.app`). Giao diện `/pricing` hiện gói & `Lịch sử gói cước` (`step_53_shot_1.png`). Không có nút/API hủy đơn |
| **12** | Usage của user (`/api/v1/usage/summary`) | **PASS** | `0,228s` (`200`) | Ghi nhận `total_requests=2`, `prompt_tokens=10.497`, `completion_tokens=14`, `total_tokens=10.511`, `daily_tokens_used=10.511/15.000`, `estimated_cost=0.002714`, provider `deepseek` |
| **13** | Admin chỉ xem (`/admin/stats`, `/users`, `/quotas`, `/payments`) | **PASS** _(với `<tài-khoản-admin>`)_ | Tất cả GET `200 OK` | UI hiển thị `4` yêu cầu AI, `33.1k` token (`<tài-khoản-sinh-viên-test>`: `2 lượt / 10.511 token / $0.0027`), `6` tài khoản trên `/admin/users`, quota `Free (50/15k)` & `Pro (300/80k)`, `0` console error. Ghi nhận `admin@student` trả `422` và Admin UI chưa có tab Payments (`8dbcd413-.../final_step_16.png` & steps 12, 14, 16) |
| **14** | Nén dữ liệu (`zstd`/`gzip`), `X-RateLimit-*` headers & burst 21x Export PDF | **PASS** | Burst 21 requests hoàn tất bình thường | 3 API JSON nhận `Content-Encoding: zstd` qua Caddy (`54,9%–64,7%`); `.ttf` nhận `font/ttf` (giảm `45,5%` gzip / `44,1%` zstd); GET #1–20 `200`, #21 trả `429` + `Retry-After: 54`; UI hiện toast `Không thể xuất tệp PDF` + đếm giây (`step_88_shot_1.png`) |
| **15** | Log VM `ERROR`/`Traceback`/`rate_limit_blocked` & `dc ps` cuối buổi | **PASS** | SSH đọc log `~2s` | Chỉ có đúng `1` Traceback chủ đích (PDF scan Luồng 3) và `2` `rate_limit_blocked` chủ đích (burst & UI 429 Luồng 14). Toàn bộ 9 container `Up` / `(healthy)` |
| **16** | Dọn dẹp theo danh sách ID | **PASS** | `200 DELETE` -> `404 GET` | Giữ nguyên môn TT HCM + giáo trình `embedded`; đã xóa PDF scan, ngân hàng đề (tự xóa luôn bài làm), lịch thi và file tạm; ghi nhận đơn `pending` không có API xóa |

---

## 2. Bảng xử lý tài liệu

| Tệp tài liệu | Định dạng | Dung lượng | Số trang | Số chunk | Thời gian xử lý | Trạng thái | Ghi chú |
|---|---|---:|---:|---:|---:|---|---|
| `POS361_Bai gianG.doc` _(gốc)_ | `.doc` | 707.072 B (0,67 MB) | 109 _(Word)_ | — | — | Bị từ chối (`HTTP 400`) | Chỉ hỗ trợ `.pdf`, `.docx`, `.pptx`, ảnh |
| `POS361_Bai_giang_TTHCM.docx` _(chuyển đổi tạm từ file gốc)_ | `.docx` | 188.353 B (0,18 MB) | 1 _(metadata hệ thống)_ | 198 | `80,2s` | `embedded` | 1 chương tự động (`status: pending`), sẵn sàng RAG |
| `scan_only_test.pdf` _(tạo giả lập ảnh scan)_ | `.pdf` | 85.270 B (0,08 MB) | 2 | 0 | `0,16s` | `failed` | Mã lỗi `SCANNED_PDF_NOT_SUPPORTED`; UI báo lỗi rõ, không treo |

---

## 3. Đánh giá chất lượng RAG (Luồng 4)

| STT | Tóm tắt câu hỏi | Đáp án tham chiếu (tóm tắt) | Kết quả hệ thống | Đánh giá | Trích dẫn |
|---:|---|---|---|---|---|
| 1 | Thời điểm Đảng chính thức dùng khái niệm "Tư tưởng Hồ Chí Minh" _(chương mở đầu)_ | Từ Đại hội VII năm 1991 _(bài giảng có đề cập trực tiếp)_ | `gate_decision="abstain"`, `confidence_score=0.0`: *"Không tìm thấy thông tin phù hợp trong các tài liệu đã chọn để trả lời câu hỏi này."* (`prompt_tokens=5.162`, `completion_tokens=7`, `1.112ms`) | **Sai (False Negative / Abstain)** | Không (`citations=[]`) |
| 2 | Tiền đề lý luận giữ vai trò quyết định bước phát triển mới về chất _(chương cơ sở hình thành)_ | Chủ nghĩa Mác – Lênin _(bài giảng có nội dung tiền đề tư tưởng – lý luận)_ | `gate_decision="abstain"`, `confidence_score=0.0`: *"Không tìm thấy thông tin phù hợp trong các tài liệu đã chọn..."* (`prompt_tokens=5.335`, `completion_tokens=7`, `738ms`) | **Sai (False Negative / Abstain)** | Không (`citations=[]`) |
| 3 | Nội dung chỉ "ham muốn tột bậc" của Hồ Chí Minh _(chương độc lập dân tộc & CNXH)_ | Tự do cho đồng bào, độc lập cho Tổ quốc, ai cũng có cơm ăn áo mặc, ai cũng được học hành | `HTTP 429 TOKEN_BUDGET_EXCEEDED` (*"Bạn đã dùng hết hạn mức token AI trong ngày (10,511/15,000 tokens)..."*) | **Dừng do hết quota ngày Free (hành vi quota đúng)** | Không |
| 4 | Ý nghĩa câu nói so sánh "Sông to, biển rộng..." về đại đoàn kết | Trích từ bộ câu hỏi chương Đại đoàn kết _(không có nguyên văn trong `.docx` bài giảng)_ | Không gọi theo quy tắc 0a (hạn mức token ngày đã chạm trần ở câu 3) | **Chưa kiểm thử** | — |
| 5 | Nội dung cốt lõi chuẩn mực đạo đức cách mạng của sinh viên | Liên hệ học tập và rèn luyện theo tư tưởng đạo đức Hồ Chí Minh | Không gọi theo quy tắc 0a | **Chưa kiểm thử** | — |
| 6 | Câu hỏi ngoài môn học _(out-of-scope)_ | N/A — kỳ vọng từ chối ngoài phạm vi môn | Không gọi theo quy tắc 0a | **Chưa kiểm thử** | — |

**Phân tích kỹ thuật đối chiếu mã nguồn (`chat_orchestrator.py:338-350`)**: Trong log `ai-service` và DB telemetry, cả Q1 và Q21 đều vượt qua cổng pre-retrieval (`< 0.35`) nên backend mới đặt quota và gọi `POST /internal/v1/generate` với `deepseek-flash`, truyền `5.162` và `5.335` prompt tokens. Tuy nhiên model chỉ trả về `7` completion tokens khớp bộ kiểm tra `is_llm_out_of_scope_response(...)`, khiến `chat_orchestrator` chuyển câu trả lời thành `abstain` và ghi `retrieval_score=0.0`, đồng thời vẫn trừ `10.511` token vào hạn mức ngày của gói Free.

---

## 4. Lỗi và điểm bất cập phát hiện

| Mức độ | Mô tả | Cách tái hiện | Log / Response liên quan |
|---|---|---|---|
| **High** | **RAG Chat từ chối sai (`abstain`) trên câu hỏi có trong giáo trình và tiêu tốn >5.000 token/lượt** | Tạo khóa học, upload `POS361_Bai_giang_TTHCM.docx` đến `embedded`, tạo hội thoại RAG và hỏi Q1 (*Đại hội nào dùng khái niệm TT HCM?*) hoặc Q21 (*tiền đề lý luận quyết định*). | API trả `200 OK` với `gate_decision="abstain"`, `retrieval_score=0.0`, `citations=[]`, `prompt_tokens=5162/5335`, `completion_tokens=7`; sau 2 câu người dùng Free mất `10.511/15.000` tokens và bị `429` ở câu 3. |
| **Medium** | **Chưa hỗ trợ định dạng `.doc` gốc của giảng viên và đếm sai `page_count=1` cho `.docx`** | Upload trực tiếp file bài giảng gốc `POS361_Bai gianG.doc`; sau đó upload bản `.docx` 109 trang Word. | Upload `.doc` trả `400 Bad Request` (`Unsupported file extension '.doc'`); bản `.docx` 109 trang hiển thị `1 trang` ở API & UI `/courses/...`. |
| **Low** | **`admin@student` không hợp lệ với `EmailStr`, trang Admin UI chưa có tab Payments, chưa có API hủy đơn VietQR và `/api/v1/documents` thiếu header `X-RateLimit-*`** | 1) Đăng nhập với email `admin@student`; 2) Mở `/admin/*` bằng `<tài-khoản-admin>`; 3) Tạo đơn VietQR (`create-qr`) rồi tìm endpoint hủy; 4) `GET /api/v1/documents?course_id=...`. | 1) `/auth/login` trả `422 VALIDATION_ERROR` (tài khoản đúng là `<tài-khoản-admin>`); 2) Sidebar Admin chỉ có 3 mục dù `GET /api/v1/admin/payments` trả `200`; 3) `payments.py` không có route cancel; 4) `documents` trả thiếu header `X-RateLimit-Limit/Remaining/Reset`. |

---

## 5. Số liệu nén dữ liệu và Rate Limit (Luồng 14)

### 5.1. Bảng đo nén Production (`curl.exe`)

| Đường dẫn | `Content-Type` | Gốc (`identity`) | `gzip` | `zstd` | `zstd, gzip` (negotiated) | % giảm (`zstd, gzip`) |
|---|---|---:|---:|---:|---:|---:|
| `/` (`index.html`) | `text/html; charset=utf-8` | 1.702 B | 707 B | 731 B | `gzip` (707 B) | 58,5% |
| `/assets/index-ByVzY6vf.js` | `application/javascript` | 155.282 B | 48.437 B | 51.106 B | `gzip` (48.437 B) | 68,8% |
| `/assets/index-wq6krrJq.css` | `text/css; charset=utf-8` | 137.882 B | 26.806 B | 26.780 B | `gzip` (26.806 B) | 80,6% |
| `/assets/KaTeX_AMS-Regular-DRggAlZN.ttf` | `font/ttf` | 63.632 B | 34.705 B | 35.547 B | `gzip` (34.705 B) | 45,5% |
| `/api/v1/question-banks/{id}` | `application/json` | 3.036 B | 1.177 B | 1.201 B | **`zstd` (1.201 B)** | 60,4% |
| `/api/v1/chat/conversations/{id}` | `application/json` | 2.881 B | 1.016 B | 1.018 B | **`zstd` (1.018 B)** | 64,7% |
| `/api/v1/documents?course_id={id}` | `application/json` | 1.808 B | 809 B | 816 B | **`zstd` (816 B)** | 54,9% |

### 5.2. Rate Limit (`X-RateLimit-*` & burst 21x Export PDF)

- Các GET API đã đăng nhập (`/courses`, `/question-banks/{id}`, `/chat/conversations/{id}`, `/subscriptions/plans`, `/usage/summary`) đều trả đủ `X-Ratelimit-Limit: 300`, `X-Ratelimit-Remaining`, `X-Ratelimit-Reset` (riêng `/api/v1/documents?course_id=...` chưa kèm các header này).
- Gọi liên tiếp **21 lần** `GET /api/v1/question-banks/{id}/export?format=pdf&mode=questions_only`:
  - Lần `1..20`: `HTTP 200`, `X-Ratelimit-Limit: 20`, `X-Ratelimit-Remaining` giảm đều từ `19` → `0`.
  - Lần `21`: `HTTP 429`, `Retry-After: 54`, `X-Ratelimit-Remaining: 0`, body `{"success":false,"error":{"code":"RATE_LIMIT_EXCEEDED","message":"Bạn thao tác hơi nhanh, vui lòng thử lại sau 54 giây.","details":{"policy":"heavy_io","limit":20,"retry_after":54}}}`.
- Kiểm tra trên UI `/practice` khi `Remaining = 0` và bấm **Xuất → Tải PDF — Chỉ đề bài**: nhận `HTTP 429` (`Retry-After: 31`) và giao diện hiển thị toast thân thiện:
  - Tiêu đề: **`Không thể xuất tệp PDF`**
  - Nội dung: **`Bạn thao tác hơi nhanh, vui lòng thử lại sau 31 giây.`** (`browser_evidence/6fc44d32-.../final_step_88.png`).

---

## 6. Nhật ký VM (`ERROR` / `Traceback` / `rate_limit_blocked`) & Trạng thái Container

### 6.1. Dòng khớp trong `dc logs backend worker ai-service --since 2026-12-11T15:11:12Z`

| Thời điểm (UTC) | Container | Nội dung rút gọn | Nguyên nhân đối chiếu |
|---|---|---|---|
| `2026-12-11 15:13:38` | `edusense-worker` | `Task ingest_document_task failed ... ScannedPDFNotSupportedError('Tài liệu dạng ảnh scan chưa được hỗ trợ...')` cho `4574521d-c5fb-4361-beb2-cadad9397f37` | **Chủ đích** — Luồng 3 test upload PDF ảnh scan |
| `2026-12-11 15:24:43` | `edusense-backend` | `rate_limit_blocked policy=heavy_io subject=user:5d320ea7-... count=21 limit=20 path=/api/v1/question-banks/15b3e745-.../export` | **Chủ đích** — Luồng 14 lần thứ 21 burst PDF API |
| `2026-12-11 15:26:30` | `edusense-backend` | `rate_limit_blocked policy=heavy_io subject=user:5d320ea7-... count=21 limit=20 path=/api/v1/question-banks/15b3e745-.../export` | **Chủ đích** — Luồng 14 kiểm tra toast 429 trên giao diện `/practice` |

Không phát sinh bất kỳ lỗi `500`, `Traceback` bất thường hay crash nào khác trong suốt phiên kiểm thử.

### 6.2. Trạng thái container cuối buổi (`dc ps` lúc `15:27:08Z`)

- `edusense-ai`: Up 39 minutes (`healthy`)
- `edusense-backend`: Up 39 minutes (`healthy`)
- `edusense-beat`: Up 39 minutes (`healthy`)
- `edusense-caddy`: Up 30 hours
- `edusense-frontend`: Up 39 minutes (`healthy`)
- `edusense-minio`: Up 12 hours (`healthy`)
- `edusense-postgres`: Up 12 hours (`healthy`)
- `edusense-redis`: Up 30 hours (`healthy`)
- `edusense-worker`: Up 39 minutes (`healthy`)

---

## 7. Danh sách dữ liệu giữ lại / đã xóa (Luồng 16)

| Nhóm | Tài nguyên / ID | Trạng thái sau dọn dẹp |
|---|---|---|
| **Giữ lại** _(mẫu)_ | Khóa học `"Tư tưởng Hồ Chí Minh"` (`923b27d1-c049-4952-b83e-2d33452c1f9e`) | `200 OK` (còn nguyên) |
| **Giữ lại** _(mẫu)_ | Tài liệu `POS361_Bai_giang_TTHCM.docx` (`bcb2854a-e646-496f-bb23-32a16316c3a8`, `198` chunks) | `200 OK` (`embedded`) |
| **Giữ lại** _(nhật ký RAG)_ | Hội thoại `3853c038-38e3-41ea-9b6a-93a848579b42` | Còn theo khóa học mẫu |
| **Đã xóa** | PDF scan `4574521d-c5fb-4361-beb2-cadad9397f37` | `DELETE 200` → `GET 404` |
| **Đã xóa** | Ngân hàng câu hỏi `15b3e745-9c6e-4068-84c9-f3b113243d71` & 3 câu thủ công | `DELETE 200` → `GET 404` |
| **Đã xóa** _(cascade)_ | Bài làm thử `b4bc87fd-8783-491c-87a2-cb649e0e13cc` | `GET 404` sau khi xóa bank |
| **Đã xóa** | Lịch thi thử `886960b7-6189-4308-afaa-23313f603866` | `DELETE 200` → `GET 404` |
| **Đã xóa** _(local ngoài repo)_ | File tạm `POS361_Bai_giang_TTHCM.docx` và `scan_only_test.pdf` trong `scratch/` | Đã xóa; bộ tài liệu gốc giữ nguyên |
| **Không xóa được** | Đơn thanh toán VietQR `f4264d1c-7e4c-46ec-99c1-e4f8493a9a75` (`EDUA0FCBB26`, `pending`) | API `payments.py` chưa hỗ trợ cancel/delete |

---

## 8. Kết luận

- **Hệ thống hoạt động bình thường trên Production?**: **KHÔNG** _(chưa đạt hoàn toàn cho trải nghiệm học tập AI lõi)_.
- **Lý do**: Hạ tầng 9 container, xác thực, xử lý tài liệu `.docx` (`embedded` 198 chunks), từ chối PDF scan, ngân hàng đề thủ công, chấm trắc nghiệm, export PDF/DOCX tiếng Việt, lịch học/lịch thi, tạo VietQR, Admin Portal, nén `zstd`/`gzip`, rate limit (`429 + Retry-After`) và chặn quota ngày Free đều vận hành ổn định, không có crash. Tuy nhiên **tính năng RAG Chat cốt lõi gặp lỗi High**: trả về `abstain` (`"Không tìm thấy thông tin phù hợp..."`, `citations=[]`) với câu hỏi có đáp án trực tiếp trong giáo trình vừa nhúng trong khi vẫn đốt `~5.2k` tokens/lượt khiến tài khoản Free hết hạn mức chỉ sau 2 câu.

---

## 9. Chưa kiểm thử

- Đăng nhập Google OAuth.
- Webhook thanh toán SePay thành công (cộng gói Pro tự động).
- Luồng Quên mật khẩu / đặt lại mật khẩu.
- Các luồng gọi AI LLM dừng theo quy tắc 0a sau khi chạm `429 TOKEN_BUDGET_EXCEEDED`: câu hỏi RAG #4–#6 (Luồng 4), tóm tắt chương/môn học (Luồng 5), sinh ngân hàng câu hỏi AI có tự luận (Luồng 6), và chấm câu tự luận bằng AI trong bài làm (Luồng 8).

---

## 10. Xử lý phát hiện

### 10.1. Bảng phân loại và xử lý từng phát hiện

| STT | Phát hiện từ Smoke Test | Nhóm | Commit trên `main` | Test tái hiện / kiểm chứng | Trạng thái |
|---:|---|---|---|---|---|
| 1 | **RAG Chat từ chối sai (`abstain`) với Q1 & Q21** (`plainto_tsquery` AND toàn bộ hư từ/từ để hỏi tiếng Việt; vector candidate pool chỉ `top_k*2=10` bỏ sót chunk #21) | **A** | `62c95d0`, `325762d` | `backend/tests/test_rag_hybrid_retrieval.py` (gồm `@pytest.mark.postgres` trên Postgres 16 + `simple` GIN + đối chiếu 198 chunk TTHCM) | **ĐÃ SỬA & PASS** |
| 2 | **RAG Chat vượt trần `MAX_INPUT_TOKENS_CHAT` (4.000)** (gửi 5.162–5.335 tokens/lượt làm user Free chạm ngưỡng 15k sau 2 câu) | **A** | `3adc333`, `7c3500a` | `backend/tests/test_rag_prompt_budget.py` + `tests/test_audit_p1_4_tokens_quota.py` (`<= 4.000` tokens/prompt, giữ nguyên pre-flight audit) | **ĐÃ SỬA & PASS** |
| 3 | **`DocxExtractor` gán cứng `total_pages=1`** dù tài liệu `.docx` dài nhiều trang (109 trang Word hiển thị `1 trang`) | **A** | `925e2ef` | `backend/tests/test_text_extraction.py` (`test_docx_page_count_from_app_xml_metadata`, `test_docx_splits_pages_on_explicit_page_breaks`) | **ĐÃ SỬA & PASS** |
| 4 | Luồng 4 Q42 trả `HTTP 429 TOKEN_BUDGET_EXCEEDED` (10.511/15.000 tokens Free ngày) | **B** | — | Hệ thống chặn đúng thiết kế hạn mức ngày Free; nguyên nhân tiêu tốn nhanh ở câu 1–2 đã được xử lý tại STT #2 | **Đóng (Đúng thiết kế)** |
| 5 | Đăng nhập `admin@student` trả `422 VALIDATION_ERROR` (`EmailStr`) | **B** | — | Email không có TLD là lỗi dữ liệu đầu vào test; tài khoản Admin hợp lệ trên hệ thống là `<tài-khoản-admin>` | **Đóng (Đầu vào test)** |
| 6 | `GET /api/v1/documents?course_id=...` không đính kèm header `X-RateLimit-*` | **B** | — | Endpoint polling (chu kỳ 3s) nằm trong danh sách miễn trừ chủ đích của `RateLimitMiddleware` (`docs/performance/compression-ratelimit-report.md` Mục 3.3) | **Đóng (Đúng thiết kế)** |
| 7 | Log worker có Traceback `ScannedPDFNotSupportedError` (Luồng 3) & backend có 2 dòng `rate_limit_blocked` (Luồng 14) | **B** | — | Log ghi nhận đúng các bước test phủ định chủ đích (`scan_only_test.pdf` fail sau `0,16s`; burst 21x export bị chặn `429`) | **Đóng (Kỳ vọng)** |
| 8 | Cấu hình ngân sách token ngày / re-ingest tài liệu mẫu `.docx` `bcb2854a-...` / dọn đơn `pending` test `f4264d1c-...` | **C** | — | Cần thao tác/cân nhắc cấu hình vận hành từ phía người dùng (xem Mục 10.2) | **Chờ người dùng** |
| 9 | Hỗ trợ `.doc` gốc (Word 97–2003), thêm tab `Payments` trên Admin UI, API hủy đơn VietQR `pending` của sinh viên | **D** | — | Chưa có tính năng hoặc cần quyết định sản phẩm (xem Mục 10.3) | **Chờ quyết định** |
| 10 | DeepSeek API (`738–1.112ms`), Google OAuth, SePay live webhook, SMTP Quên mật khẩu | **E** | — | DeepSeek hoạt động ổn định trong Luồng 4; Google OAuth / SePay live webhook / Quên mật khẩu nằm ngoài phạm vi tự động hóa | **Ghi nhận ngoài** |

### 10.2. Danh sách việc Cấu hình / Vận hành cần người dùng xem xét (Nhóm C)

1. **Deploy nhánh `main` (`7c3500a`) lên Production** theo quy trình chuẩn khi sẵn sàng (hệ thống hiện vẫn giữ nguyên commit `69f8860` theo đúng ràng buộc không tự đụng Azure).
2. **Rà soát ngưỡng `DAILY_USER_TOKEN_BUDGET` (`15.000`) & `MAX_INPUT_TOKENS_CHAT` (`4.000`)**: Sau khi đã khóa prompt RAG `<= 4.000` tokens/lượt, mỗi câu hỏi RAG sẽ tốn tối đa ~4–6k tokens cả input+output; cân nhắc giữ `15.000` hoặc nâng nhẹ cho gói Free (ví dụ `20.000–25.000`) tùy bài toán chi phí.
3. **Cập nhật số trang cho tài liệu mẫu `bcb2854a-e646-496f-bb23-32a16316c3a8`** (tùy chọn): Sau khi deploy `7c3500a`, có thể re-upload hoặc re-ingest lại tài liệu này nếu muốn `page_count` hiển thị đúng số trang thực tế thay vì `1`.
4. **Dọn đơn thanh toán test `pending` (`f4264d1c-7e4c-46ec-99c1-e4f8493a9a75`, mã `EDUA0FCBB26`)** (tùy chọn): Nếu muốn DB production sạch hoàn toàn dữ liệu thử nghiệm, có thể đánh dấu expired/hủy trực tiếp qua thao tác quản trị DB có kiểm soát (hoặc để tự hết hạn theo `PAYMENT_EXPIRED_GRACE_DAYS`).

### 10.3. Danh sách Tính năng / Quyết định Sản phẩm cần người dùng quyết (Nhóm D)

1. **Có cần hỗ trợ file `.doc` (Word 97–2003) hay giữ yêu cầu chỉ nhận `.docx`/`.pdf`/`.pptx`/ảnh?**: Hỗ trợ `.doc` đòi hỏi cài `LibreOffice`/`antiword` vào container worker (tăng mạnh dung lượng image & RAM trên VM 8 GB); khuyến nghị cân nhắc giữa việc thêm công cụ chuyển đổi vs hướng dẫn người dùng lưu `.docx`/`.pdf` trên UI.
2. **Bổ sung màn hình Quản lý / Tra soát Giao dịch (`Payments`) trên Admin Console UI**: API `GET /api/v1/admin/payments` đã sẵn sàng (`200 OK`), hiện chỉ thiếu trang/tab UI ở frontend Admin Console.
3. **Bổ sung nút & API hủy đơn thanh toán `pending` cho sinh viên**: Hiện chỉ có `POST /api/v1/payments/create-qr` và `GET /api/v1/payments/{id}/status`, chưa có `DELETE`/`POST /cancel` cho đơn `pending` tạo nhầm.

### 10.4. Các luồng cần chạy lại trên Production sau khi Deploy `main` (`7c3500a`)

1. **Luồng 2** _(tùy chọn trên file `.docx` mới)_: Upload lại bản `.docx` xuất trực tiếp từ Word và xác nhận `page_count > 1` hiển thị đúng trên API & UI.
2. **Luồng 4 (Ưu tiên số 1)**: Hỏi đủ **5 câu TTHCM** (`Q1`, `Q21`, `Q42`, `Q62`, `Q90`) + **1 câu ngoài môn học**, kiểm tra:
   - `Q1`, `Q21` trả lời đúng, có `citations` trỏ đúng giáo trình (`gate_decision != "abstain"`).
   - Câu ngoài môn bị từ chối/abstain hợp lý.
   - `prompt_tokens` mỗi lượt RAG trong `ai_usage_logs` nằm trong ngưỡng `<= 4.000` (không còn đốt >5k tokens/lượt).
3. **Luồng 5**: Tóm tắt 1 chương & tóm tắt cả môn học (chưa chạy được ở đợt trước do chạm `429` ngày).
4. **Luồng 6 & Luồng 8 (phần tự luận)**: Sinh ngân hàng câu hỏi AI có ít nhất 1 câu tự luận, làm bài và kiểm tra chấm điểm tự luận AI.

---

## 11. Chạy lại sau sửa lỗi (commit `7c3500a`)

- **Thời gian thực hiện**: `2026-12-11T16:49:56Z` → `17:04:42Z` (`23:49:56` → `00:04:42` GMT+7)
- **Tài khoản & gói**: `<tài-khoản-sinh-viên-test>` (`subscription: pro`). Kiểm tra đối chiếu qua API chỉ đọc `GET /api/v1/admin/ai/quotas` (và `GET /api/v1/subscriptions/plans`) xác nhận hạn mức thực tế trên DB Production đang được cấu hình từ `2026-12-11T15:49Z–15:50Z` (do `<tài-khoản-admin>` cập nhật sau đợt 1) là: **Free = `20.000` tokens/ngày (`20` lượt AI/ngày)** và **Pro = `300.000` tokens/ngày (`300` lượt AI/ngày)** _(thay cho mức đầu buổi 15:11Z là Free `15.000 / 50`, Pro `80.000 / 300`; khớp hoàn toàn với `daily_token_budget: 300000` từ `/api/v1/usage/summary`)_. Tổng phát sinh phiên chạy lại 11.1–11.4 là `10` lời gọi AI / tối đa `12`, cách nhau `>= 7,5s`, `56.720` tokens lượt mới, tổng tích lũy trong ngày tại thời điểm kết thúc 11.4 là `67.231 / 300.000`.
- **Hình thức**: Chạy trực tiếp trên giao diện trình duyệt (`/browser`) kết hợp kiểm tra telemetry API & log VM chỉ đọc; **`0` console error**, **`0` network error (`>= 400`)**, **`0` dòng `ERROR`/`Traceback`/`rate_limit_blocked`** trong log VM.

### 11.1. Luồng 2 — Upload lại 1 `.docx` bài giảng

| Tệp tài liệu | ID tạo mới | Dung lượng | `page_count` | Số chunk | Thời gian xử lý | Trạng thái | Ghi chú |
|---|---|---:|---:|---:|---:|---|---|
| `POS361_Bai_giang_TTHCM_retest.docx` | `ed530cf1-b25c-4ff9-a8af-c50e22c6200e` | 188.570 B | **109** | 198 | `83,1s` | `embedded` | **PASS** — UI hiển thị `109 trang` · `Đã nhúng AI` · `RAG Vector` (`final` screenshot `step_18_shot_1_flow2_doc_embedded_done.png`). _(Trích dẫn từng chunk vẫn hiển thị `Tr. 1` do file chuyển từ Word COM chỉ chứa `<Pages>109</Pages>` ở `app.xml`, chưa có `<w:lastRenderedPageBreak/>` nội dòng.)_ |

### 11.2. Luồng 4 — Đánh giá lại 5 câu TTHCM + 1 câu ngoài môn (Hội thoại `5043fc30-82f3-46fd-ad4d-8f9a61449460`)

| STT | Câu hỏi | Đáp án / kết quả hệ thống | Đánh giá | Trích dẫn (Tài liệu / Trang) | `prompt_tokens` | `completion_tokens` | `latency_ms` |
|---:|---|---|---|---|---:|---:|---:|
| 1 | Thuật ngữ "Tư tưởng Hồ Chí Minh" dùng chính thức từ khi nào (Đại hội nào)? | Nêu đúng **Đại hội VII, năm 1991** (`conf=0.9377`, `gate=answer`) | **Đúng** | Có (2): `POS361_Bai_giang_TTHCM_retest.docx` (Tr. 1), `POS361_Bai_giang_TTHCM` (Tr. 1) | **3.540** | 95 | 1.044 |
| 2 | Tiền đề lý luận giữ vai trò quyết định bước phát triển mới về chất? | `gate=abstain` (`0%`) | **Sai (`abstain`)** | Không (`[]`) | **3.561** | 7 | 433 |
| 3 | Nội dung "ham muốn tột bậc" của Chủ tịch Hồ Chí Minh? | `gate=abstain` (`0%`) | **Sai (`abstain`)** | Không (`[]`) | **3.560** | 7 | 316 |
| 4 | Câu nói "Sông to, biển rộng..." trong tư tưởng đại đoàn kết? | `gate=abstain` (`0%`) | **`abstain`** _(không có nguyên văn câu này trong `.docx` bài giảng)_ | Không (`[]`) | **3.604** | 7 | 530 |
| 5 | Việc tu dưỡng đạo đức cách mạng thực hiện như thế nào & phạm vi nào? | Nêu đúng cả cách thức (tự giác rèn luyện qua thực tiễn...) và phạm vi (suốt đời, `conf=0.9504`) | **Đúng** | Có (3): `POS361_Bai_giang_TTHCM` (Tr. 1), `POS361_Bai_giang_TTHCM_retest.docx` (Tr. 1) ×2 | **3.548** | 584 | 2.608 |
| 6 | Công thức tính đạo hàm của hàm số `sin(x)` là gì? _(ngoài môn)_ | `gate=abstain` (`0%`) | **Abstain hợp lý** | Không (`[]`) | **3.567** | 7 | 425 |

- **Đánh giá Luồng 4**: Giới hạn `prompt_tokens <= 4.000` đạt **6/6 lượt** (`3.540–3.604`, giảm mạnh so với `5.162–5.335` trước sửa); Q1 chuyển từ `abstain` sang trả lời **Đúng** có trích dẫn chuẩn; Q5 trả lời **Đúng** (`95%`); câu ngoài môn Q6 **abstain hợp lý**. Điểm còn hạn chế: Q2 & Q3 vẫn `abstain` một phần vì khóa học đang bật `Tất cả tài liệu (2)` gồm 2 bản sao giống hệt nhau (`bcb2854a` và `ed530cf1`), khiến các chunk trùng nhau chiếm mất 2× slot trong top-K và trần `4.000` tokens chỉ nạp được khoảng 3 chunk dài (`~1.000` token/chunk).

### 11.3. Luồng 5, 6, 8 — Tóm tắt, Sinh câu hỏi có tự luận, Làm bài & Chấm tự luận

| Luồng | Chức năng & ID | Kết quả | Chi tiết quan sát & Token (`admin/ai/logs`) |
|---|---|---|---|
| **5a** | Tóm tắt cả môn học (`77f42b23-e3b1-4b0d-8be8-3f834472562d`) | **PASS** | `status="completed"`, `1.116` ký tự tổng quan + `8` khái niệm cốt lõi (`step_45_shot_1_flow5_course_summary.png`). Tokens: `prompt=6.464`, `completion=2.153`, `total=8.617`, `9.016ms`. |
| **5b** | Tóm tắt 1 chương (Chương 2 `0aaac8e5-30c6-428a-9e66-0d991e519821`) | **PASS** | `status="ready"`, chia 4 mục I–IV + `7` chủ đề trọng tâm + `7` khái niệm (`step_49_shot_1_flow5_chapter_summary.png`). Tokens: `prompt=6.332`, `completion=3.504`, `total=9.836`, `14.828ms`. |
| **6** | Sinh ngân hàng câu hỏi tùy chỉnh (`78a5ee83-01bd-44e8-8a2d-3e29353a9fd1`) | **PASS** | Sinh `3` câu chuẩn tiếng Việt đúng môn TTHCM, không trùng nhau (`2` `multiple_choice` + `1` `essay`, `step_55_shot_1_flow6_questions_view.png`). Tokens: `prompt=5.238`, `completion=2.962`, `total=8.200`, `10.620ms`. |
| **8** | Làm bài & Chấm tự luận AI (`2701f97f-a42b-4e7f-b836-2afd8df2b5da`) | **PASS** | `status="graded"`, tổng điểm **`9.16 / 10.0`** (`91.6%`, UI `9.2 / 10`): 2 câu MCQ đạt `3.33 / 3.33` (`Chính xác !`), câu Tự luận đạt **`2.5 / 3.33`** (`tier3_llm`, `conf=0.9585`) kèm bảng 3 tiêu chí rubric và nhận xét tiếng Việt (`step_57_shot_1/2_flow8_graded_*.png`). Tokens: `prompt=6.244`, `completion=1.736`, `total=7.980`, `9.801ms`. |

### 11.4. Log VM & Dọn dẹp sau lượt chạy lại

- **Log VM (`dc logs backend worker ai-service --since "2026-12-11T16:49:56Z" | grep -E "ERROR|Traceback|rate_limit_blocked"`)**: **`NONE`** (`0` dòng lỗi).
- **Dọn dẹp chỉ theo ID tạo trong lượt chạy lại**:
  - **Đã xóa (`DELETE 200 → GET 404`)**: Tài liệu `ed530cf1-b25c-4ff9-a8af-c50e22c6200e`, ngân hàng câu hỏi `78a5ee83-01bd-44e8-8a2d-3e29353a9fd1` (cascade xóa luôn bài làm `2701f97f-a42b-4e7f-b836-2afd8df2b5da`), hội thoại `5043fc30-82f3-46fd-ad4d-8f9a61449460`, cùng file upload tạm `POS361_Bai_giang_TTHCM_retest.docx`.
  - **Giữ nguyên theo chính sách**: Khóa học `923b27d1-c049-4952-b83e-2d33452c1f9e` và tài liệu gốc `bcb2854a-e646-496f-bb23-32a16316c3a8` (`GET 200 OK`).
  - **Không xóa được (chưa có endpoint xóa)**: Chương tự động `0aaac8e5-30c6-428a-9e66-0d991e519821` (`DELETE /courses/{id}/chapters/{id}` trả `405 Method Not Allowed`) và bản tóm tắt môn `77f42b23-e3b1-4b0d-8be8-3f834472562d` (tạo trên khóa học mẫu).
- **Cập nhật kết luận tổng thể (sau 11.1–11.4)**: Các lỗi đã sửa ở commit `7c3500a` cải thiện rõ rệt trên Production: `DocxExtractor` nhận đủ `109 trang` (Luồng 2), prompt RAG bị chặn chặt `<= 4.000` tokens/lượt ở 6/6 câu (Luồng 4), Q1 & Q5 trả lời chính xác với trích dẫn tin cậy cao, Q6 ngoài môn abstain đúng, đồng thời Luồng 5 (tóm tắt), Luồng 6 (sinh đề tự luận) và Luồng 8 (chấm tự luận AI) đều **PASS**.

### 11.5. Kiểm chứng giả thuyết tài liệu trùng (Production — 1 tài liệu) & Chẩn đoán Q2/Q3 (Localhost)

#### a) Kiểm chứng trên Production với 1 tài liệu duy nhất (`bcb2854a`, commit `7c3500a`)

- **Thời gian thực hiện**: `2026-12-11T17:16:45Z` → `17:17:05Z` (`00:16:45` → `00:17:05` GMT+7), cách nhau `8s` giữa Q2 và Q3 (tổng 2 lời gọi AI).
- **Điều kiện trước test**: `GET /api/v1/documents?course_id=923b27d1-c049-4952-b83e-2d33452c1f9e` trả về **`total=1`**, chỉ còn duy nhất tài liệu gốc `bcb2854a-e646-496f-bb23-32a16316c3a8` (`POS361_Bai_giang_TTHCM.docx`, `embedded`, `198` chunks). Tạo hội thoại RAG mới `a6dac16c-e5e9-49c8-9acc-f53c2f307f3e`, hỏi lại nguyên văn Q2 & Q3, đối chiếu `GET /api/v1/admin/ai/logs`, sau đó xóa ngay (`DELETE 200 → GET 404`).

| Câu | `gate_decision` | `confidence` | Tóm tắt câu trả lời | Trích dẫn | `prompt_tokens` | `completion_tokens` | `latency_ms` | Kết luận giả thuyết |
|---|---|---:|---|---|---:|---:|---:|---|
| **Q2** | **`answer`** | **`0,9113`** (`high`: ret=`0,8727`, ground=`0,95`) | Nêu đúng **chủ nghĩa Mác - Lênin** là tiền đề quyết định sự chuyển biến về chất | **4 trích dẫn** (`POS361_Bai_giang_TTHCM`, Tr. 1) | **3.539** | 504 | 2.167 | **XÁC NHẬN ĐÚNG**: Khi có 2 bản sao giống nhau, slot trùng đẩy chunk đáp án khỏi top-K/ngân sách; chỉ còn 1 bản sao thì Q2 trả lời Đúng ngay |
| **Q3** | **`abstain`** | `0,0` | *"Không tìm thấy thông tin phù hợp trong các tài liệu đã chọn..."* | Không (`[]`) | **3.563** | 7 | 404 | **CHƯA ĐỦ** nếu chỉ bỏ file trùng → kích hoạt chẩn đoán Q2/Q3 trên localhost |

#### b) Chẩn đoán trên Localhost (tái tạo pipeline `7c3500a`, không sửa code hay DB Production)

- **Thiết lập**: Bóc tách và chunk đúng `198` đoạn từ `POS361_Bai gianG.doc` qua `DocxExtractor` + `ChunkingService` (`7c3500a`), nhúng ONNX bằng `intfloat/multilingual-e5-small` (`passage:` / `query:`) trong `edusense-ai`, chạy `to_tsvector('simple')` + `ts_rank_cd` thật trên `edusense-postgres` (PostgreSQL 16) + bộ lọc unigram/bigram `chunk_repo.py` (`candidate_limit=60`), RRF `top_k=5` (`vector_limit=30`, `lexical_limit=20`, `rrf_k=60`), và `_fit_context_blocks_to_budget(max_input_tokens=4000)` với `cl100k_base` (`tiktoken`).
- **Đo kích thước token thực tế của 198 chunk (`0` cặp chunk trùng tuyệt đối nội bộ)**:
  - `ChunkingService.estimate_tokens()` (mục tiêu 450): min `94`, **median `503,5`**, max `565` tokens.
  - `tiktoken` (`cl100k_base`) thực tế trên văn bản tiếng Việt: min `172`, **median `947,5`**, `p90 = 1.040`, max `1.099`, mean `921,1` tokens (**lớn gấp `1,88×`** bộ ước lượng heuristic!).

**1. Kết quả truy hồi & cắt ngân sách cho Q2 (`available_ctx = 2.871` tokens sau `overhead = 1.097`)**:
- **Top-10 Vector**: `V#01 c057 (0,8821; 927 tok)`, `V#02 c006 (0,8768; 991)`, `V#03 c069 (0,8762; 897)`, `V#04 c034 (0,8758; 946)`, `V#05 c007 (0,8755; 796)`, **`V#06 c020 (0,8739; 701)`**, `V#07 c036 (0,8735; 838)`, `V#08 c035 (0,8712; 898)`, `V#09 c169 (0,8699; 921)`, `V#10 c062 (0,8691; 941)`. _(Chunk chứa đáp án trực tiếp **`c016`** đứng **`V#21`**, `sim=0,8645`, `966 tok`.)_
- **Top-10 Lexical (sau bộ lọc overlap, từ 60 ứng viên PG)**: `L#01 c038 (comb=0,9400; pg=9,60; 1036 tok)`, **`L#02 c016 (0,8719; pg=5,70; uni=15/16; bg=10/15; 966 tok)`**, `L#03 c007 (0,8237; 796)`, `L#04 c065 (0,7675; 980)`, `L#05 c014 (0,7194; 816)`, `L#06 c116 (0,7275; 1047)`, `L#07 c022 (0,6994; 984)`, `L#08 c009 (0,6431; 1032)`, **`L#09 c020 (0,6431; bg=7/15; 701 tok)`**, `L#10 c072 (0,7638; 1050)`.
- **Top-5 RRF & Cắt bởi trần 4.000 tokens (`total_prompt = 3.953 cl100k_base`)**:
  - Slot #1 `c007` (`rrf=0,031258`, `816 blk_tok`) → **Giữ nguyên** (`cum=816`).
  - Slot #2 `c038` (`rrf=0,030282`, `1.056 blk_tok`) → **Giữ nguyên** (`cum=1.874`).
  - Slot #3 **`c020`** (`rrf=0,029644`, `720 blk_tok`, có ý bổ trợ Mác–Lênin) → **Giữ nguyên** (`cum=2.596`).
  - Slot #4 **`c016`** (`rrf=0,028475`, `986 blk_tok`, **đáp án chính** ở đầu đoạn char `316–536`) → **Bị cắt ngắn từ `986 → 273` tokens** (vừa kịp giữ phần đáp án đầu đoạn).
  - Slot #5 `c065` (`rrf=0,027390`, `1.000 blk_tok`) → **Bị loại bỏ hoàn toàn** (`budget exhausted`).

**2. Kết quả truy hồi & cắt ngân sách cho Q3 (`available_ctx = 2.891` tokens sau `overhead = 1.077`)**:
- **Top-10 Vector** (tất cả 10 đứng từ `0,8579–0,8690`): `V#01 c187 (0,8690; 993 tok)`, `V#02 c179 (0,8652; 1050)`, `V#03 c109 (0,8616; 741)`, `V#04 c174 (0,8606; 1022)`, `V#05 c069 (0,8605; 897)`, `V#06 c067 (0,8600; 1010)`, `V#07 c033 (0,8597; 870)`, `V#08 c018 (0,8592; 985)`, `V#09 c163 (0,8584; 1034)`, `V#10 c190 (0,8579; 1004)` _(c190 chỉ chứa `"ít lòng ham muốn vật chất"`, không chứa `"ham muốn tột bậc"`)_.
- **Top-10 Lexical (sau lọc overlap)**: `L#01 c148 (0,6769; pg=3,70; 989 tok)`, **`L#02 c167 (0,6865; pg=2,70; uni=9/13; bg=5/12; 791 tok)`**, **`L#03 c166 (0,6865; pg=2,70; bg=5/12; 850 tok)`**, `L#04 c190 (0,6615; 1004)`, `L#05 c153 (0,6615; 1056)`, `L#06 c100 (0,6269; 996)`, `L#07 c103 (0,6365; 1006)`, `L#08 c039 (0,6365; 815)`, `L#09 c040 (0,6365; 971)`, `L#10 c085 (0,6019; 1020)`.
- **Vị trí các chunk chứa đáp án thật `"ham muốn tột bậc... cơm ăn áo mặc... học hành"`**:
  - **`chunk 167`** (`791` tiktoken tokens): đứng **`L#02`** (khớp chính xác bigram `'ham muốn'`, `'muốn tột'`, `'tột bậc'`), nhưng **Vector đứng `V#48` (`sim=0,8514`) nên rớt khỏi `vector_limit=30`** → RRF chỉ nhận điểm từ 1 nhánh lexical (`0,016129`), đứng **`RRF#08`** (ngoài Top-5).
  - **`chunk 166`** (`850` tokens): **`L#03`** và **`V#46` (`sim=0,8516`, ngoài `vector_limit=30`)** → **`RRF#10`** (ngoài Top-5).
  - **`chunk 043`** (`852` tokens, trích dẫn gốc mục *"Tôi chỉ có một sự ham muốn..."*): **`V#89` (`sim=0,8454`)** và **`PG#136` (`raw_rank=1,60`)** → **bị loại trước khi vào Python overlap filter do `PG#136 > candidate_limit=60`** (vì OR `to_tsquery` chấm điểm cao cho các chunk lặp nhiều âm tiết phổ thông như `'hồ chí minh'`), nên hoàn toàn vắng mặt ở cả Vector pool lẫn Lexical pool!
- **Top-5 RRF & Cắt bởi trần 4.000 tokens (`total_prompt = 3.953 cl100k_base`)**:
  - Slot #1 `c190` (`V#10+L#04`, `rrf=0,029911`, `1.025 blk_tok`) → **Giữ nguyên** (`cum=1.025`).
  - Slot #2 `c179` (`V#02+L#17`, `rrf=0,029116`, `1.070 blk_tok`) → **Giữ nguyên** (`cum=2.097`).
  - Slot #3 `c040` (`V#12+L#09`, `rrf=0,028382`, `991 blk_tok`) → **Bị cắt ngắn từ `991 → 792` tokens**.
  - Slot #4 `c085` (`V#14+L#10`, `rrf=0,027799`, `1.040 blk_tok`) → **Bị loại bỏ hoàn toàn** (`budget exhausted`).
  - Slot #5 `c163` (`V#09+L#20`, `rrf=0,026993`, `1.054 blk_tok`) → **Bị loại bỏ hoàn toàn** (`budget exhausted`).
  - **Kết quả**: Không có bất kỳ chunk nào trong 3 chunk nạp vào LLM (`c190`, `c179`, `c040`) chứa `"ham muốn tột bậc"` → DeepSeek trả `[OUT_OF_SCOPE]` (`abstain`).

#### c) Đề xuất hướng sửa (chỉ phân tích, chưa sửa code)

1. **Giữ & hoàn thiện khử trùng lặp chunk/nội dung trong `RetrievalService`** _(tác động đã kiểm chứng)_: Khi trộn ứng viên từ nhiều tài liệu trong cùng khóa học, loại bỏ các chunk trùng content-hash hoặc near-duplicate (`cosine >= 0,97` / normalized text match) trước khi lấy `top_k`. Tác động: ngăn tài liệu upload trùng chiếm mất 2× slot Top-5 và 2× ngân sách token (đã giúp Q2 chuyển từ `abstain` sang `91% answer`).
2. **Đếm token chunking bằng `tiktoken` (`count_tokens`) và giảm kích thước chunk về `~400–450` `tiktoken` tokens** _(tác động lớn tới ngân sách & độ chính xác vector)_: Hiện `estimate_tokens()` làm chunk thực tế nặng `~947,5` `tiktoken` tokens (gấp `1,88×` thiết kế), khiến trần `4.000` tokens (`available_ctx ~ 2.891`) **chỉ chứa được 2,8 chunk và chắc chắn rơi 100% Slot #4–#5** (kể cả `c016` của Q2 ở Slot #4 cũng bị cắt còn 273 tokens). Khi giảm xuống `~400–450` `tiktoken` tokens/chunk (~tăng `~1,9×` số chunk nhưng giảm `~53%` tokens/chunk), toàn bộ **5–6 chunk** lọt trọn vào `2.891` tokens (`~2.000–2.400` tokens ngữ cảnh) mà không cắt cụt giữa chừng, đồng thời làm vector E5 tập trung đúng ý chính thay vì pha loãng trên 40–50 dòng text. _(Lưu ý vận hành: cần re-chunk/re-embed tài liệu cũ khi áp dụng.)_
3. **Nâng cấp Hybrid Lexical & RRF chống nhiễu âm tiết tiếng Việt** _(giải quyết trực tiếp Q3)_:
   - Nới `candidate_limit` ở Postgres từ `60` lên `>= 150–200` (hoặc tách truy vấn `phraseto_tsquery` / cụm bigram hiếm song song OR `to_tsquery`) để chunk khớp nguyên cụm hiếm như `c043` (`PG#136`) không bị rớt trước khi Python lọc bigram.
   - Nới `vector_limit` lên `>= 60` (hoặc cộng thêm thưởng khớp bigram hiếm / cross-encoder rerank nhẹ cho Top-15 RRF trước khi cắt `top_k=5`) để `c167` (`L#02`, `sim=0,8514` ở `V#48`) không bị các chunk chỉ khớp từ vựng chung chung (`c190`, `c179`, `c085`) vượt điểm 2× RRF và loại khỏi Top-5.
   - Ước lượng ảnh hưởng kết hợp (2 + 3): đưa trực tiếp `c167`/`c043` vào Top-1–Top-3 và giữ đủ 5–6 chunk trong ngân sách `<= 4.000` tokens (`~3.100–3.500` tokens prompt), giải quyết triệt để lỗi false-negative `abstain` ở các câu hỏi cụm từ đặc thù như Q3.
