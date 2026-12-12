# Báo cáo Smoke Test Production — EduSense (`2026-12-12`)

- **Môi trường**: `https://edusense.indonesiacentral.cloudapp.azure.com`
- **Khung giờ kiểm thử**: Bắt đầu `2026-12-12T16:26:22+07:00` (`09:26:22Z`) → Kết thúc `2026-12-12T16:42:00+07:00` (`09:42:00Z`)
- **Tài khoản sử dụng**:
  - Sinh viên test: `student@edusense.vn` (Gói `Free`: `30` req/ngày, `25.000` tokens/ngày)
  - Admin (chỉ xem): `admin@edusense.vn`
- **Tài liệu nguồn (local, chỉ đọc)**:
  - Thư mục bài giảng (`D:\LENOVO\Documents\TieuLuan_TTHCM\tai_lieu_bai_giang`): `POS361_Bai gianG.doc` (`.doc`, `0,67 MB`).
  - Ngân hàng câu hỏi nguồn (`D:\LENOVO\Documents\TieuLuan_TTHCM`): `SV BỘ NGÂN HÀNG CÂU HỎI_TT HCM..docx` (`.docx`, `0,06 MB`, `90` câu trắc nghiệm có đáp án gạch chân + câu tự luận; chọn 5 câu trải đều chương làm bộ đánh giá RAG).

---

## Kết luận

- **Hệ thống hoạt động bình thường**: **CÓ** _(các luồng cốt lõi sau deploy hoạt động ổn định, kiểm soát quota ngày và rate limit hoạt động chính xác; có 1 điểm lưu ý về câu hỏi RAG Q3 abstain và luồng tóm tắt chương rơi vào fallback khi chạm trần quota ngày `19.164/25.000` tokens)_.
- **Chưa kiểm thử**: Đăng nhập Google OAuth, webhook thanh toán SePay thành công thực tế, và luồng Quên mật khẩu.

---

## 1. Bảng kết quả từng luồng (Flows 1–16)

| Luồng | Nội dung kiểm thử | Kết quả | Thời gian phản hồi / xử lý | Ghi chú & ảnh chụp |
|---|---|---|---|---|
| **1** | Trang chủ, đăng nhập, `/users/me`, refresh token, đăng xuất, đăng nhập lại | **PASS** | Đăng nhập lại `623ms`; API `/auth/refresh` & `/users/me` `200 OK` | Tab mới `/` và `/login` tải `200 OK`; `refresh_token` cấp mới `access_token` hợp lệ. *(Ghi nhận tab cũ từ phiên trước có redirect sang `localhost:3000/login?redirect=/settings` đã bị chặn theo policy trình duyệt.)* Ảnh: `step_10.png`, `step_14.png`, `step_18.png` |
| **2** | Môn học `"Tư tưởng Hồ Chí Minh"` (`923b27d1-...`) & tài liệu bài giảng | **PASS** | — | Môn học & tài liệu `POS361_Bai_giang_TTHCM.docx` (`bcb2854a-...`) đã ở trạng thái `embedded` (`Đã nhúng AI`), `3` trang, `432/432` chunks |
| **3** | Upload PDF chỉ chứa ảnh scan (`scan_only_test.pdf`, 2 trang) | **PASS** | Upload `1.604ms` (`201`); worker fail sau `~1,43s` | `status="failed"`, `is_scanned_pdf=true`, `processing_error_code="SCANNED_PDF_NOT_SUPPORTED"`, UI hiện `Lỗi bóc tách` rõ ràng, không treo ở `processing`. Ảnh: `step_36_shot_1.png` |
| **4** | Chất lượng RAG (5 câu TT HCM + 1 câu ngoài môn) & danh sách hội thoại | **PASS** _(4/5 đúng, 1 abstain ngoài môn, 1 abstain trong môn)_ | `1.561ms` – `12.073ms` (`0` lỗi `429`) | Q1, Q2, Q4, Q5 trả lời đúng kèm trích dẫn (`90–94%`); Q6 ngoài môn abstain hợp lý (`0%`); Q3 abstain (`0%`). Hội thoại `937a9dd9-...` hiện đúng đầu danh sách. Ảnh: `step_42.png`, `step_47.png`, `step_49.png` |
| **5** | Tóm tắt 1 chương & tóm tắt cả môn học | **PARTIAL / DEGRADED** | `POST .../summarize` `426ms` (`200`) | Tóm tắt cả môn có sẵn, đúng nội dung TT HCM. Tóm tắt Chương 1 (`7b2fd521-...`) rơi vào fallback `"tóm tắt AI tạm gián đoạn"` do chạm trần quota ngày `19.164/25.000` (xác nhận qua `/admin/ai/logs`). Ảnh: `step_51.png`, `step_55.png` |
| **6** | Sinh ngân hàng câu hỏi AI (kèm câu tự luận) | **CHẶN QUOTA 429 (Đúng quy tắc 0a)** | `491ms` (`HTTP 429`) | Trả `429`: *"Bạn đã dùng hết hạn mức token AI trong ngày (19,164/25,000 tokens)..."*; UI hiện modal nâng cấp rõ ràng. Dừng các bước gọi AI tiếp theo theo quy tắc 0a. Ảnh: `step_77.png` |
| **7** | Ngân hàng câu hỏi tùy chỉnh (kiểm tra import / thêm thủ công 3 câu) | **PASS (API)** / **NO UI** | `201 Created` (`0` LLM calls) | Giao diện chưa có nút Import / Tạo bộ đề thủ công (chỉ có sinh bằng AI). Qua API `POST /question-banks` + `POST .../questions` tạo thành công bank `eb2a3cf0-...` và 3 câu MCQ TT HCM. Ảnh UI: `step_81.png`, `step_83.png` |
| **8** | Làm bài & nộp bài từ ngân hàng câu hỏi (bước 7) | **PASS** _(trắc nghiệm)_ | Start `201`, Submit `200` | Bắt đầu lượt làm `ca4c204c-...` và nộp 3 câu MCQ → `status: "graded"`, `max_score: 10.0`. Tự luận AI dừng theo quy tắc 0a do hết quota ngày |
| **9** | Export ngân hàng câu hỏi ra PDF và DOCX | **PASS** | `< 0,5s` (`200`) | PDF `47.435 B` (`%PDF-1.4`), `pypdf` đọc đúng dấu tiếng Việt `"Tư tưởng Hồ Chí Minh"`; DOCX `37.387 B` (`PK\x03\x04`) |
| **10** | Lịch học / Lịch thi (`/exams`, `/calendar`, `/study-plans`) | **PASS** | `POST /exams` `501ms` (`201`); `/study-plans` `571ms` | Tạo `"Smoke Test Exam TTHCM"` (`49f087d1-...`), hiển thị đúng trên `/exams` và `/calendar` Tuần 51 (`20/12/2026`). Ảnh: `step_89.png`, `step_93.png`, `step_104_shot_1_study_plans.png` |
| **11** | Thanh toán: xem gói, tạo đơn VietQR (không thanh toán) | **PASS** | `POST /payments/create-qr` `457ms` (`201`) | Hiển thị gói Free & Pro (`99.000 VNĐ`); tạo đơn `f4264d1c-...` (`EDUA0FCBB26`, MBBank), ảnh QR `196x196` render và poll `200` (`pending`). Không có nút/API hủy đơn. Ảnh: `step_95.png`, `step_100.png` |
| **12** | Usage của user (`/settings?tab=usage`) | **PASS** | `728ms` (`200`) | Hôm nay: `19.164 / 25.000` tokens (`77%`, còn `5.836`); 30 ngày: `25` lượt / `107.968` tokens (`$0.04`). Ảnh: `step_104.png` |
| **13** | Admin chỉ xem (`admin@edusense.vn`) | **PASS** _(thiếu tab UI Payments)_ | Tất cả GET `200 OK` | Xem `/admin/users` (6 học viên), `/admin/stats` (khớp `19.164` tokens hôm nay của `student@edusense.vn`), `/admin/quotas` (`Free 30/25k`, `Pro 200/120k`). `/admin/payments` redirect về `/admin/stats`. Ảnh: `step_118_shot_1_admin_users.png`, `step_118_shot_2_admin_stats.png`, `step_120_shot_1_admin_quotas.png` |
| **14** | Nén (`zstd, gzip`), `X-RateLimit-*` & burst 21x Export PDF | **PASS** | Burst 19 lần chạm `429` | API JSON ≥1 KB trả `Content-Encoding: zstd` (giảm `31,0%–40,9%`); header `X-RateLimit-Limit: 300` đầy đủ; lần gọi `heavy_io` #21 trong phút (#19 của vòng burst) trả **`429` + `Retry-After: 58`** |
| **15** | Log VM `dc logs` & `dc ps` | **CHƯA TRUY CẬP VM** | — | Máy local không cấu hình SSH key tới Azure VM nên không chạy được `dc logs`/`dc ps`; đã đối chiếu lỗi AI qua `/admin/ai/logs` |
| **16** | Dọn dẹp theo danh sách ID | **PASS** | `200 DELETE` → `404 GET` | Đã xóa PDF scan (`46397dbe-...`), bank thủ công (`eb2a3cf0-...`, kéo theo attempt `ca4c204c-...`), lịch thi (`49f087d1-...`). Giữ nguyên môn TT HCM + giáo trình gốc |

---

## 2. Bảng xử lý tài liệu

| Tệp tài liệu | Định dạng | Dung lượng | Số trang | Số chunk | Thời gian xử lý | Trạng thái | Ghi chú |
|---|---|---:|---:|---:|---:|---|---|
| `POS361_Bai gianG.doc` _(nguồn local)_ | `.doc` | 707.072 B (0,67 MB) | — | — | — | Chưa hỗ trợ trực tiếp | Bản chuyển đổi `.docx` (`POS361_Bai_giang_TTHCM.docx`, `bcb2854a-...`) đã `embedded` sẵn trên Prod (`3` trang, `432` chunks) |
| `scan_only_test.pdf` _(tạo giả lập ảnh scan)_ | `.pdf` | 48.045 B | 2 | 0 | `~1,43s` | `failed` | Mã lỗi `SCANNED_PDF_NOT_SUPPORTED`; UI báo lỗi rõ ràng, không treo |

---

## 3. Bảng đánh giá chất lượng RAG (Luồng 4)

| STT | Tóm tắt câu hỏi | Đáp án tham chiếu (tóm tắt) | Kết quả hệ thống | Đánh giá | Trích dẫn |
|---:|---|---|---|---|---|
| 1 | Thời điểm Đảng chính thức sử dụng thuật ngữ "Tư tưởng Hồ Chí Minh" | Từ năm 1991 (Đại hội VII) | Trả lời đúng Đại hội VII năm 1991, nền tảng và kim chỉ nam hành động (`2.525` tokens) | **Đúng** | `[1] POS361_Bai_giang_TTHCM · Tr. 1` (`94%`) |
| 2 | Ưu điểm lớn nhất của học thuyết Khổng Tử theo Hồ Chí Minh | Sự tu dưỡng đạo đức cá nhân | Trả lời đúng tu dưỡng đạo đức cá nhân (`3.179` tokens, `1.670ms`) | **Đúng** | `[1] POS361_Bai_giang_TTHCM · Tr. 1` (`94%`) |
| 3 | Yếu tố quy định vai trò lãnh đạo của giai cấp công nhân | Địa vị kinh tế, chính trị, xã hội khách quan | `abstain` — *"Không tìm thấy thông tin phù hợp trong các tài liệu đã chọn..."* (`3.861` tokens, `8.421ms`) | **Sai (Abstain)** | Không (`0%`) |
| 4 | Lực lượng có quyền lực cao nhất trong xã hội | Nhân dân Việt Nam | Trả lời đúng là nhân dân / dân, mọi quyền lực thuộc về nhân dân (`3.334` tokens, `3.349ms`) | **Đúng** | `[1], [2] POS361_Bai_giang_TTHCM · Tr. 1` (`90%`) |
| 5 | Các căn bệnh trong bộ máy nhà nước gọi là "giặc nội xâm" | Tham ô, lãng phí, quan liêu | Trả lời đúng tham ô, lãng phí, quan liêu (`3.414` tokens, `4.133ms`) | **Đúng** | `[1], [2], [3] POS361_Bai_giang_TTHCM · Tr. 1` (`94%`) |
| 6 | _(Ngoài môn)_ Thuật toán Dijkstra trên đồ thị có trọng số âm | Ngoài phạm vi môn TT HCM (kỳ vọng từ chối) | `abstain` hợp lý (`2.851` tokens, `833ms`) | **Đúng (Abstain hợp lý)** | Không (`0%`) |

---

## 4. Lỗi phát hiện

| Mức độ | Mô tả | Cách tái hiện | Log / Response |
|---|---|---|---|
| **Medium** | **RAG Q3 abstain dù thuộc nội dung môn; Tóm tắt chương 1 chạm trần quota ngày rơi vào fallback nhưng vẫn gắn badge `Đã tóm tắt`** | 1) Hỏi Q3 trong `/chat` với tài liệu `POS361_Bai_giang_TTHCM.docx`; 2) Bấm `Tóm tắt chương này` khi đã dùng `19.164/25.000` tokens | 1) Q3 trả `abstain` (`0%`); 2) `/admin/ai/logs` ghi `chapter_summary` lỗi `"Daily token budget exceeded (19164/25000) for free plan."`, UI vẫn hiện `Đã tóm tắt` với nội dung fallback |
| **Low** | **Không đồng nhất thông số gói Pro giữa thông báo 429 và `/pricing`; thiếu UI tạo đề thủ công/import và tab `/admin/payments`** | 1) Chạm 429 trên `/practice` rồi so với `/pricing`; 2) Tìm chức năng tạo/import bộ đề thủ công trên `/question-bank` & `/practice`; 3) Truy cập `/admin/payments` | 1) 429 báo `80.000 tokens / 300 lượt`, `/pricing` ghi `120.000 tokens / 200 lượt`; 2) Chỉ có UI sinh đề AI; 3) `/admin/payments` redirect về `/admin/stats` |

---

## 5. Số liệu nén và Rate Limit (Luồng 14)

- **Nén dữ liệu (`Accept-Encoding: zstd, gzip` vs `identity`)**:
  - `GET /api/v1/documents?course_id=923b27d1-...&limit=50`: `937 B` → **`554 B`** (`Content-Encoding: zstd`, giảm **`40,9%`**).
  - `GET /api/v1/courses?limit=50`: `632 B` → **`436 B`** (`Content-Encoding: zstd`, giảm **`31,0%`**).
  - `GET /api/v1/question-banks?limit=50`: `116 B` → `116 B` (không nén vì `< 1.000 B`, đúng ngưỡng `minimum_size`).
- **Rate Limit**:
  - `X-RateLimit-Limit: 300`, `X-RateLimit-Remaining: 299 → 297`, `X-RateLimit-Reset: 1797067761` trên `/courses`, `/question-banks`, `/usage/summary`.
  - Burst Export PDF (`heavy_io = 20/phút`, sau 2 lượt export ở Luồng 9): 18 lần tiếp theo `200 OK` (`Remaining: 17 → 0`), lần thứ 19 (= #21 trong cửa sổ 60s) trả **`HTTP 429`**, `Retry-After: 58`, `code: "RATE_LIMIT_EXCEEDED"`.

---

## 6. Dữ liệu đã giữ lại / đã xóa

- **Giữ lại**: Môn học `Tư tưởng Hồ Chí Minh` (`923b27d1-c049-4952-b83e-2d33452c1f9e`) và tài liệu bài giảng `POS361_Bai_giang_TTHCM.docx` (`bcb2854a-e646-496f-bb23-32a16316c3a8`).
- **Đã xóa (`DELETE=200`, `GET=404`)**:
  - PDF scan thử nghiệm: `46397dbe-d91d-4d33-b561-91239e788b59`
  - Ngân hàng câu hỏi thủ công: `eb2a3cf0-ed5f-4c89-b52e-45896db9a7f8` (và lượt làm bài `ca4c204c-4c19-4db5-8e82-af05363247e2` tự xóa theo)
  - Lịch thi thử: `49f087d1-71ef-4bd1-a427-8f5450149a06`
- **Không xóa được (không có API/UI xóa)**: Đơn thanh toán VietQR thử `f4264d1c-7e4c-46ec-99c1-e4f8493a9a75` (`EDUA0FCBB26`, `pending`).
