# Báo cáo Đánh giá Chất lượng Truy xuất RAG — Đợt 1 (`fix/rag-retrieval`)

- **Ngày đánh giá**: `2026-12-12` (GMT+7)
- **Môi trường**: Localhost Docker (`edusense-postgres` pgvector 0.8.7-pg16, `edusense-ai` ONNX `intfloat/multilingual-e5-small` 384d, `edusense-backend` FastAPI + `deepseek-chat`, `MAX_INPUT_TOKENS_CHAT = 4000`)
- **Tài liệu kiểm thử**: `POS361_Bai gianG.pdf` (`109` trang, `208` chunks `embedded`, môn *Tư tưởng Hồ Chí Minh*, không chỉnh sửa tài liệu gốc)
- **Bộ câu hỏi đánh giá**: `23` câu lưu ngoài repository (`20` câu trong môn TTHCM trải đều Chương 1–6 — gồm `Q1`, `Q2`, `Q3`, `Q5` + `3` câu ngoài môn học), thực thi qua [eval_rag_retrieval.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/scripts/eval_rag_retrieval.py) (`--warmup 2 --run-llm`, 23 lời gọi LLM mỗi đợt)
- **Phiên bản đối chiếu**:
  - **Trước (Baseline)**: Commit `7c3500a` (`vector_limit = 30`, lexical `candidate_limit = 60`, chưa lọc chunk trùng nội dung)
  - **Sau (Đợt 1)**: Nhánh `fix/rag-retrieval` (`1260b01` + `3159e42`: lọc trùng theo SHA-256 nội dung chuẩn hóa NFC + nới `RAG_VECTOR_CANDIDATE_LIMIT = 60`, `RAG_LEXICAL_CANDIDATE_LIMIT = 150`)

---

## 1. Tổng hợp Chỉ số Trước / Sau

| Chỉ số | Trước (`7c3500a`) | Sau (Đợt 1) | Biến động | Mục tiêu / Ghi chú |
|---|---:|---:|---|---|
| **Trong môn — Đúng** | `15 / 20` (`75,0%`) | **`16 / 20` (`80,0%`)** | **+1 câu** (`Q04` được cứu) | Không làm sai bất kỳ câu nào đang Đúng ở baseline (`15/15` giữ Đúng) |
| **Trong môn — Đúng một phần** | `1 / 20` (`5,0%`) | `0 / 20` (`0,0%`) | `-1 câu` (`Q03`) | Xem giải thích cơ chế cắt ngân sách `4.000` token ở Mục 3 |
| **Trong môn — Sai** | `0 / 20` | `0 / 20` | `0` | Không có câu bịa/sai kiến thức |
| **Trong môn — Từ chối (`abstain`)** | `4 / 20` | `4 / 20` | `0` | `Q01, Q02, Q06` (lỗi dính chữ PDF) + `Q03` (tràn ngân sách Slot #5) |
| **Ngoài môn — Từ chối đúng** | **`3 / 3` (`100%`)** | **`3 / 3` (`100%`)** | `0` | `OOS1–OOS3` đều `abstain` chính xác |
| **`recall@5`** _(chunk đáp án lọt Top-5)_ | `17 / 20` (**`85,0%`**) | **`18 / 20` (`90,0%`)** | **+5,0 điểm %** | `Q04` & `Q18` cải thiện Top-5 |
| **`prompt_tokens` trung bình** | `3.606,9` | `3.613,7` | `+6,8` (`+0,19%`) | Đạt 23/23 lượt `<= 4.000` (`3.554–3.697`) |
| **Độ trễ truy xuất (`min / median`)** | `95,7 / 121,3 ms` | `118,6 / 156,2 ms` | `+34,9 ms` median | **Đạt `< 300 ms`** |
| **Độ trễ truy xuất (`p95 / max`)** | `172,4 / 183,5 ms` | **`224,8 / 229,6 ms`** | `+52,4 ms` p95 | Mọi truy vấn đều **`< 230 ms`** (gồm cả HTTP `embed_query` + PG vector & GIN lexical + RRF + dedup) |

---

## 2. Bảng kết quả chi tiết từng câu (20 câu TTHCM + 3 câu ngoài môn)

> Chỉ ghi tóm tắt câu hỏi và kết quả; toàn bộ nguyên văn bộ câu hỏi và tài liệu nguồn giữ ngoài repository.

| ID | Chương | Tóm tắt câu hỏi | Chunk đáp án | Trước: Top-5 / Recall@5 / Đánh giá | Sau: Top-5 / Recall@5 / Đánh giá | `ptok` (Sau) | Truy xuất (Trước → Sau) |
|---|---|---|---|---|---|---:|---:|
| **Q01** | Ch.1 | Thời điểm Đảng chính thức dùng thuật ngữ TT HCM _(Q1)_ | `5` | `[40,30,205,36,34]` · `False` · **Từ chối** | `[38,40,30,159,84]` · `False` · **Từ chối** | 3.592 | `183,5 → 198,2 ms` |
| **Q02** | Ch.1 | Đối tượng nghiên cứu môn học TT HCM | `2,5,6,7,9,11` | `[11,1,2,5,0]` · `True` · **Từ chối** | `[11,2,5,1,13]` · `True` · **Từ chối** | 3.697 | `172,4 → 229,6 ms` |
| **Q03** | Ch.1 | Vai trò CN Mác–Lênin và TT HCM đối với Đảng | `5,41,94` | `[22,9,94,57,79]` · `True` · **Đúng 1 phần** | `[43,22,9,6,94]` · `True` · **Từ chối** _(xem Mục 3)_ | 3.590 | `168,8 → 212,5 ms` |
| **Q04** | Ch.2 | Truyền thống quý báu nhất của dân tộc VN | `18,22,142,157,158` | `[41,57,7,161,176]` · `False` · **Từ chối** | `[193,6,18,41,7]` · **`True` · Đúng** *(+1)* | 3.554 | `134,6 → 176,5 ms` |
| **Q05** | Ch.2 | Ưu điểm lớn nhất của học thuyết Khổng Tử | `23,183` | `[23,190,61,89,94]` · `True` · **Đúng** | `[23,89,24,96,159]` · `True` · **Đúng** | 3.632 | `121,2 → 133,2 ms` |
| **Q06** | Ch.2 | Tiền đề lý luận quyết định chuyển biến về chất _(Q2)_ | `21,22` | `[46,28,145,41,73]` · `False` · **Từ chối** | `[46,17,145,28,71]` · `False` · **Từ chối** | 3.592 | `123,6 → 135,8 ms` |
| **Q07** | Ch.2 | Thời điểm Hồ Chí Minh ra nước ngoài tìm đường cứu nước | `28` | `[26,28,53,34,22]` · `True` · **Đúng** | `[26,28,53,29,34]` · `True` · **Đúng** | 3.570 | `105,0 → 132,8 ms` |
| **Q08** | Ch.2 | Năm gửi bản Yêu sách tới Hội nghị Vécxây | `29,47,110` | `[29,110,26,134,37]` · `True` · **Đúng** | `[29,110,194,22,26]` · `True` · **Đúng** | 3.633 | `116,2 → 149,1 ms` |
| **Q09** | Ch.2 | Năm đọc Sơ thảo Luận cương của V.I. Lênin | `29,53,54` | `[29,54,60,30,53]` · `True` · **Đúng** | `[29,54,60,30,151]` · `True` · **Đúng** | 3.585 | `114,5 → 135,2 ms` |
| **Q10** | Ch.2 | Năm xuất bản *Bản án chế độ thực dân Pháp* | `31,59` | `[31,30,32,111,145]` · `True` · **Đúng** | `[31,59,111,30,32]` · `True` · **Đúng** | 3.589 | `120,3 → 142,4 ms` |
| **Q11** | Ch.3 | Con đường giành thắng lợi triệt để của CMGPDT | `28,29,42,53,54,56,81` | `[53,42,58,55,43]` · `True` · **Đúng** | `[53,42,58,55,142]` · `True` · **Đúng** | 3.585 | `119,1 → 156,2 ms` |
| **Q12** | Ch.3 | Nội dung *"ham muốn tột bậc"* của Hồ Chí Minh _(Q3)_ | `51,177` | `[177,163,53,189,198]` · `True` · **Đúng** | `[177,163,53,149,189]` · `True` · **Đúng** | 3.616 | `103,1 → 139,8 ms` |
| **Q13** | Ch.3 | Động lực quyết định nhất trong xây dựng CNXH | `72,73,74,75` | `[73,63,75,191,77]` · `True` · **Đúng** | `[73,74,63,191,85]` · `True` · **Đúng** | 3.601 | `121,6 → 171,9 ms` |
| **Q14** | Ch.4 | Phương thức lãnh đạo Nhà nước của Đảng cầm quyền | `104,125` | `[104,116,67,90,103]` · `True` · **Đúng** | `[104,74,67,116,41]` · `True` · **Đúng** | 3.645 | `130,9 → 169,3 ms` |
| **Q15** | Ch.4 | Thời điểm Quốc hội khóa I họp phiên đầu tiên | `112` | `[112,105,35,30,34]` · `True` · **Đúng** | `[112,37,30,35,111]` · `True` · **Đúng** | 3.550 | `101,5 → 224,8 ms` |
| **Q16** | Ch.4 | Các căn bệnh *"giặc nội xâm"* trong bộ máy | `118,119` | `[120,107,118,102,103]` · `True` · **Đúng** | `[120,107,118,101,117]` · `True` · **Đúng** | 3.640 | `115,1 → 206,8 ms` |
| **Q17** | Ch.5 | Hình thức tổ chức khối đại đoàn kết toàn dân tộc | `133,134,135,136` | `[133,139,131,153,127]` · `True` · **Đúng** | `[133,139,137,153,127]` · `True` · **Đúng** | 3.590 | `120,8 → 165,1 ms` |
| **Q18** | Ch.6 | Vai trò của đạo đức đối với người cách mạng | `170,171` | `[169,168,197,200,170]` · `True` · **Đúng** | `[168,169,197,200,170]` · `True` · **Đúng** | 3.654 | `126,1 → 157,3 ms` |
| **Q19** | Ch.6 | Phẩm chất đạo đức bao trùm, trung tâm | `171,172,199` | `[171,197,173,200,199]` · `True` · **Đúng** | `[171,197,173,176,200]` · `True` · **Đúng** | 3.633 | `130,8 → 132,8 ms` |
| **Q20** | Ch.6 | Cách thức và phạm vi tu dưỡng đạo đức _(Q5)_ | `91,183,184` | `[183,200,197,199,179]` · `True` · **Đúng** | `[183,200,197,199,179]` · `True` · **Đúng** | 3.664 | `111,4 → 159,4 ms` |
| **OOS1** | Ngoài môn | Công thức đạo hàm của `sin(x)` | — | `Abstain` · **Từ chối đúng** | `Abstain` · **Từ chối đúng** | 3.613 | `95,7 → 118,6 ms` |
| **OOS2** | Ngoài môn | Công thức Định luật II Newton | — | `Abstain` · **Từ chối đúng** | `Abstain` · **Từ chối đúng** | 3.596 | `135,4 → 142,8 ms` |
| **OOS3** | Ngoài môn | Độ phức tạp thời gian thuật toán QuickSort | — | `Abstain` · **Từ chối đúng** | `Abstain` · **Từ chối đúng** | 3.694 | `136,2 → 140,2 ms` |

---

## 3. Kiểm tra hồi quy (`0` câu Đúng bị biến thành Sai) & Giải thích biến động

1. **Không có bất kỳ câu nào đang Đúng hoàn toàn ở baseline bị hỏng**: Toàn bộ **`15 / 15`** câu Đúng ở baseline (`Q05, Q07..Q20`) đều giữ **Đúng** sau khi áp dụng Mục 1 + Mục 2, đồng thời **`Q04`** được cứu từ `Từ chối` (`recall@5=False`) sang **Đúng hoàn toàn** (`c18` lọt vào Slot #3 nhờ nới pool ứng viên `60/150`).
2. **Giải thích trường hợp `Q03` (Baseline `Đúng một phần` → Sau `Từ chối / abstain`, dù `recall@5` vẫn `True`)**:
   - **Trước (`30/60`)**: Top-5 RRF là `[22 (1.194 tok), 9 (1.151 tok), 94 (1.143 tok), 57, 79]`. Chunk `c94` (chứa câu về vai trò nền tảng tư tưởng & kim chỉ nam) đứng tại **Slot #3**, nên hàm `_fit_context_blocks_to_budget(max=4000)` giữ được phần đầu của `c94` (`~520` tokens) đủ để LLM trả lời **Đúng một phần**.
   - **Sau (`60/150`)**: Pool rộng hơn đưa `c43` (`558` tok) lên **Slot #1**, đẩy thứ tự thành `[43 (558), 22 (1.194), 9 (1.151), 6 (412), 94 (1.143)]`. Do 3 chunk đầu tiêu tốn `558 + 1.194 + 1.111 = 2.863 / 2.868` tokens ngữ cảnh khả dụng (`overhead = 1.100`), **`c94` ở Slot #5 bị cắt bỏ 100%** trước khi gửi cho DeepSeek → mô hình trả `[OUT_OF_SCOPE]`.
   - Tương tự ở **`Q02`**: `c5` (`1.190` tok) nằm tại **Slot #3** sau `c11` (`1.200`) và `c2` (`1.203`) nên bị cắt cụt còn `491/1.190` tokens trước phần định nghĩa đối tượng môn học.
   - **Đặc thù PDF đầu vào cho `Q01, Q06`**: File PDF bóc tách bằng `pypdf` bị dính chữ ở một số dòng (ví dụ `đạihộivii`, `chủnghĩaMác-Lênin`), làm `to_tsvector('simple')` không tách được token cho `c5` (`Q01`) và `c21/c22` (`Q06`).
3. **Ý nghĩa Mục 1 (lọc trùng nội dung theo hash chuẩn hóa)**: Đã được kiểm chứng trực tiếp bằng 3 unit test chuyên biệt trong [test_rag_hybrid_retrieval.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/tests/test_rag_hybrid_retrieval.py) (xử lý trường hợp NFC/NFD, khoảng trắng, khác hoa-thường, chọn bản sao điểm cao nhất và hợp nhất RRF chéo tài liệu trước khi cắt `top_k`).

---

## 4. Ước lượng định lượng cho Hướng (2) — Đếm token bằng `tiktoken` + Chunk `~400–450` token *(CHƯA thực hiện)*

Kiểm tra [chunking_service.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chunking_service.py#L229) cho thấy cả `estimate_tokens()` (`~503,5` heuristic so với `947,5` `tiktoken` thực tế) lẫn `_find_split_point()` (`target_chars = target_tokens * 4`) đều giả định `4` ký tự/token (mức tiếng Anh). Trên văn bản tiếng Việt UTF-8, kích thước thực tế mỗi chunk hiện nặng **trung vị `754` (`mean 839,5`, `max 1.247`) `tiktoken` tokens** trên PDF (`208` chunks) và **trung vị `947,5` (`mean 921,1`, `max 1.099`) `tiktoken` tokens** trên `.docx` (`198` chunks) — khiến trần `4.000` tokens (`~2.868–2.898` tokens ngữ cảnh) chỉ nạp được **`~2,8` chunks** và chắc chắn rơi Slot #4–#5.

Mô phỏng in-memory trên văn bản đã bóc tách của `POS361_Bai gianG.pdf` (`109` trang) với bộ cắt biên theo token `tiktoken` (`cl100k_base`, `overlap = 70` tokens):

| Thông số mô phỏng Hướng (2) | Hiện tại (`7c3500a`) | Dự kiến `target = 450` | Dự kiến `target = 425` |
|---|---:|---:|---:|
| **Số chunk trên `POS361` PDF (`109` trang)** | `208` | **`455`** (`2,19×`) | **`491`** (`2,36×`) |
| **Ước lượng số chunk trên `POS361` `.docx` (`198` chunks)** | `198` | **`~433`** | **`~467`** |
| **`tiktoken` trung vị / trung bình mỗi chunk** | `754–947,5` / `839,5–921,1` | `448` / `398,9` | `423` / `374,8` |
| **Số chunk nạp vừa ngân sách `~2.870` tokens** | `~2,8` chunks (rơi Slot #4–#5) | **`5–6` chunks trọn vẹn** | **`6–7` chunks trọn vẹn** |

- **Thời gian nhúng lại tài liệu hiện có trên Production (Azure `Standard_B2ms`, 2 vCPU / 8 GB RAM, `FASTEMBED_THREADS=1`)**:
  - Tốc độ thực đo trên Production khi ingest `198` chunks của `POS361` (Smoke test Luồng 2): `80,2s–83,1s` (`~0,41s/chunk` hay `~2,4 chunks/giây`).
  - Nhúng lại riêng giáo trình `POS361` theo kích thước mới (`~433–491` chunks): ước tính **`~178s – 201s` (~3,0–3,4 phút)**.
  - Mở rộng cho mỗi **`1.000` chunk mới** trên toàn hệ thống (nếu hệ thống Production đang có ~`500` chunk cũ → nhân `~2,2×` thành `~1.100` chunk mới): ước tính **`~450s` (~7,5 phút)** chạy tuần tự qua worker với `FASTEMBED_THREADS=1`.
- **Rủi ro & điều kiện cần lưu ý trước khi làm Hướng (2)**:
  1. **Thay đổi `chunk_id` & tham chiếu lịch sử**: `ChunkIdGenerator` sinh UUIDv5 theo `(document_id, chunk_index)`; việc re-chunk sẽ làm thay đổi `chunk_index` và tổng số chunk, có thể khiến `message_citations.chunk_id` của các hội thoại cũ trỏ nhầm hoặc gãy liên kết nếu ghi đè `DELETE + INSERT`.
  2. **Lệch ánh xạ chương (`course_chapters`)**: Các tài liệu đã tự gán `chapter_id` theo dải chunk cũ sẽ cần cập nhật lại hoặc chạy lại bước gán chương sau khi re-chunk.
  3. **Tăng `~2,2×` dung lượng HNSW + GIN & áp lực CPU khi backfill**: Chỉ số `pgvector` HNSW và `to_tsvector('simple')` tăng tương ứng ~`2,2×`; khi chạy backfill đồng loạt trên VM 2 vCPU, cần throttle batch (`chunk_size` nhỏ) và chạy ngoài giờ cao điểm để không tranh chấp CPU với request chat trực tiếp.
  4. **Ngắt đoạn giữa bảng / danh sách**: Cần ưu tiên điểm ngắt ở `\n\n` → `\n` → `. ` trong ngưỡng `[0,6 * target, target]` `tiktoken` tokens để tránh làm rách bảng so sánh hoặc câu trích dẫn dài.

---

## 5. Đợt 2: Chuẩn hóa Chunking bằng `tiktoken` & Tái nhúng nguyên tử (`fix/rag-chunking`)

Triển khai Hướng (2) từ ước lượng Mục 4 trên nhánh `fix/rag-chunking`:

- **Commit `9dc34aa` (`ChunkingService`)**: Thay heuristic đếm từ bằng `count_tokens` (`tiktoken cl100k_base`), đặt mặc định `DEFAULT_TARGET_TOKENS = 425` và `DEFAULT_OVERLAP_TOKENS = 70` (tính theo token thật), tách ranh giới câu/đoạn không cắt giữa câu.
- **Commit `d0143c3` (`backend/scripts/rechunk_documents.py` & `backend/.dockerignore`)**: Bổ sung script chạy trong container `worker` với `--dry-run`, `--document-id`, `--limit`, tính toàn bộ embedding trước khi mở transaction ghi DB để giữ nguyên chunk cũ nếu lỗi, upsert trước rồi mới xóa chunk dư (`delete_chunks_above_index`), bỏ qua tài liệu đã khớp cấu hình mới (`skipped_up_to_date`), và đưa `!scripts/backfill_embeddings.py`, `!scripts/rechunk_documents.py` ra khỏi `.dockerignore`.

### 5.1 Kết quả chạy `rechunk_documents.py` trên Localhost

| Tài liệu (`POS361`) | Chế độ chạy | Chunk cũ → mới | Phân bố token (`tiktoken`) | Thời gian thực tế | Ghi chú / Idempotency |
|---|---|---:|---|---:|---|
| `POS361_Bai gianG.pdf` | `--dry-run` | `208 → 465` (ước tính) | — | `190,65s` (ước tính) | Không ghi DB |
| `POS361_Bai gianG.pdf` | Chạy thật | `208 → 465` | `min=48`, `median=404`, `max=425`, `mean=365,2` | `148,93s` | `0` lỗi, `page_count=109` |
| `POS361_Bai_giang_TTHCM.docx` | `--dry-run` | `198 → 432` (ước tính) | — | `177,12s` (ước tính) | Không ghi DB |
| `POS361_Bai_giang_TTHCM.docx` | Chạy thật (lần 1) | `198 → 432` | `min=49`, `median=390,5`, `max=425`, `mean=377,5` | `77,43s` | `0` lỗi, `page_count=3` |
| `POS361_Bai_giang_TTHCM.docx` | Chạy lại (lần 2) | `432 → 432` | — | `0,85s` | `skipped_up_to_date`, `0` ghi DB |

### 5.2 So sánh tổng hợp Đợt 1 vs Đợt 2 (20 câu trong môn + 3 câu ngoài môn)

| Chỉ số | Đợt 1 (PDF, 208 chunks cũ) | Đợt 2 (PDF, 465 chunks mới) | Đợt 2 (DOCX, 432 chunks mới) | Chênh lệch Đợt 2 DOCX vs Đợt 1 |
|---|---:|---:|---:|---|
| Trong môn — **Đúng** | **16 / 20 (80,0%)** | **16 / 20 (80,0%)** | **20 / 20 (100,0%)** | **+4 câu (+20,0%)** |
| Trong môn — **Đúng một phần** | 0 / 20 | 0 / 20 | 0 / 20 | 0 |
| Trong môn — **Sai** | **0 / 20** | **0 / 20** | **0 / 20** | **0 câu Sai** |
| Trong môn — **Từ chối (Abstain)** | 4 / 20 (`Q01, Q02, Q03, Q06`) | 4 / 20 (`Q02, Q04, Q06, Q16`) | **0 / 20** | **-4 câu từ chối nhầm** |
| Ngoài môn — **Từ chối đúng** | 3 / 3 (100%) | 3 / 3 (100%) | 3 / 3 (100%) | Giữ nguyên 100% |
| **Recall@5** | 18 / 20 (90,0%) | 16 / 20 (80,0%) | **19 / 20 (95,0%)** | **+5,0% (+1 hit)** |
| `prompt_tokens` trung bình | `3.613,7` | `2.905,5` | **`2.824,3`** | **`-789,4` tokens (`-21,8%`)** |
| Độ trễ truy xuất (`min / median / p95 / max`, ms) | `118,59 / 156,17 / 224,78 / 229,63` | `126,51 / 146,38 / 214,97 / 233,83` | `130,02 / 168,60 / 211,95 / 232,59` | Dưới ngưỡng `300 ms` |

### 5.3 Chi tiết từng câu Đợt 1 vs Đợt 2

| ID | Chương | Tóm tắt câu hỏi | Đợt 1 (PDF) | Đợt 2 (PDF) | Đợt 2 (DOCX) | Ghi chú thay đổi |
|---|---|---|---|---|---|---|
| `Q01` | Chương 1 | Thời điểm Đảng chính thức dùng thuật ngữ TT HCM | Từ chối (`hit=False`, `3.592` tok) | **Đúng** (`hit=True`, `2.913` tok) | **Đúng** (`hit=True`, `2.826` tok) | Cứu trên cả PDF & DOCX |
| `Q02` | Chương 1 | Đối tượng nghiên cứu môn học TT HCM | Từ chối (`hit=True`, `3.697` tok) | Từ chối (`hit=False`, `3.014` tok) | **Đúng** (`hit=True`, `2.702` tok) | Cứu hoàn toàn trên DOCX |
| `Q03` | Chương 1 | Vai trò CN Mác - Lênin và TT HCM đối với Đảng | Từ chối (`hit=True`, `3.590` tok) | **Đúng** (`hit=True`, `2.867` tok) | **Đúng** (`hit=True`, `2.847` tok) | Cứu trên cả PDF (`c10, c209`) & DOCX (`c8, c190`) |
| `Q04` | Chương 2 | Truyền thống quý báu nhất của dân tộc VN | **Đúng** (`hit=True`, `3.554` tok) | Từ chối (`hit=True`, `2.897` tok) | **Đúng** (`hit=True`, `2.819` tok) | Tụt trên PDF do chữ dính `pypdf`; DOCX **Đúng** |
| `Q05` | Chương 2 | Ưu điểm lớn nhất của học thuyết Khổng Tử | **Đúng** (`hit=True`, `3.632` tok) | **Đúng** (`hit=True`, `2.879` tok) | **Đúng** (`hit=True`, `2.918` tok) | Giữ vững |
| `Q06` | Chương 2 | Tiền đề lý luận quyết định bước chuyển về chất | Từ chối (`hit=False`, `3.592` tok) | Từ chối (`hit=False`, `2.672` tok) | **Đúng** (`hit=True`, `2.807` tok) | Cứu hoàn toàn trên DOCX |
| `Q07` | Chương 2 | Ngày HCM ra nước ngoài tìm đường cứu nước | **Đúng** (`hit=True`, `3.570` tok) | **Đúng** (`hit=True`, `2.918` tok) | **Đúng** (`hit=True`, `2.698` tok) | Giữ vững |
| `Q08` | Chương 2 | Năm gửi Yêu sách tới Hội nghị Vécxây | **Đúng** (`hit=True`, `3.633` tok) | **Đúng** (`hit=True`, `2.947` tok) | **Đúng** (`hit=True`, `2.776` tok) | Giữ vững |
| `Q09` | Chương 2 | Năm đọc Sơ thảo Luận cương của V.I. Lênin | **Đúng** (`hit=True`, `3.585` tok) | **Đúng** (`hit=True`, `2.913` tok) | **Đúng** (`hit=True`, `2.844` tok) | Giữ vững |
| `Q10` | Chương 2 | Năm xuất bản *Bản án chế độ thực dân Pháp* | **Đúng** (`hit=True`, `3.589` tok) | **Đúng** (`hit=True`, `2.848` tok) | **Đúng** (`hit=True`, `2.710` tok) | Giữ vững |
| `Q11` | Chương 3 | Con đường cách mạng giải phóng dân tộc thắng lợi | **Đúng** (`hit=True`, `3.585` tok) | **Đúng** (`hit=True`, `2.913` tok) | **Đúng** (`hit=True`, `2.850` tok) | Giữ vững |
| `Q12` | Chương 3 | Nội dung "ham muốn tột bậc" của HCM | **Đúng** (`hit=True`, `3.616` tok) | **Đúng** (`hit=True`, `2.996` tok) | **Đúng** (`hit=True`, `2.883` tok) | Giữ vững; token giảm mạnh (`-620` đến `-733` tok) |
| `Q13` | Chương 3 | Động lực quyết định nhất xây dựng CNXH | **Đúng** (`hit=True`, `3.601` tok) | **Đúng** (`hit=True`, `2.971` tok) | **Đúng** (`hit=True`, `2.703` tok) | Giữ vững |
| `Q14` | Chương 4 | Phương thức lãnh đạo của Đảng cầm quyền | **Đúng** (`hit=True`, `3.645` tok) | **Đúng** (`hit=True`, `3.009` tok) | **Đúng** (`hit=True`, `2.853` tok) | Giữ vững |
| `Q15` | Chương 4 | Thời điểm Quốc hội khóa I họp phiên đầu tiên | **Đúng** (`hit=True`, `3.550` tok) | **Đúng** (`hit=True`, `2.910` tok) | **Đúng** (`hit=True`, `2.838` tok) | Giữ vững |
| `Q16` | Chương 4 | Các căn bệnh "giặc nội xâm" | **Đúng** (`hit=True`, `3.640` tok) | Từ chối (`hit=False`, `2.948` tok) | **Đúng** (`hit=True`, `2.823` tok) | Tụt trên PDF do chữ dính `pypdf`; DOCX **Đúng** |
| `Q17` | Chương 5 | Hình thức tổ chức khối đại đoàn kết toàn dân tộc | **Đúng** (`hit=True`, `3.590` tok) | **Đúng** (`hit=True`, `2.980` tok) | **Đúng** (`hit=True`, `2.818` tok) | Giữ vững |
| `Q18` | Chương 6 | Vai trò đạo đức đối với người cách mạng | **Đúng** (`hit=True`, `3.654` tok) | **Đúng** (`hit=True`, `3.021` tok) | **Đúng** (`hit=True`, `2.891` tok) | Giữ vững |
| `Q19` | Chương 6 | Phẩm chất đạo đức bao trùm quan trọng nhất | **Đúng** (`hit=True`, `3.633` tok) | **Đúng** (`hit=True`, `2.957` tok) | **Đúng** (`hit=True`, `2.897` tok) | Giữ vững |
| `Q20` | Chương 6 | Cách thức và phạm vi tu dưỡng đạo đức | **Đúng** (`hit=True`, `3.664` tok) | **Đúng** (`hit=False`, `2.996` tok) | **Đúng** (`hit=False`, `2.958` tok) | Trả lời Đúng nhờ chunk lân cận cùng mục (`c416` PDF / `c379` DOCX) |
| `OOS1` | Ngoài môn | Đạo hàm `sin(x)` | Từ chối đúng | Từ chối đúng | Từ chối đúng | An toàn 100% |
| `OOS2` | Ngoài môn | Định luật II Newton | Từ chối đúng | Từ chối đúng | Từ chối đúng | An toàn 100% |
| `OOS3` | Ngoài môn | Độ phức tạp QuickSort | Từ chối đúng | Từ chối đúng | Từ chối đúng | An toàn 100% |

**Phân tích trọng điểm Đợt 2:**

1. **Câu `Q12` ("ham muốn tột bậc")**: Trước Đợt 2, một chunk ~950 tokens thường chiếm trọn ngân sách `4.000` tokens và dễ bị rớt hoặc làm phình prompt (`3.616` tokens ở Đợt 1). Với chunk ~`425` tokens, nội dung trả lời lọt trọn trong top-5 ở cả PDF (`c400` hạng #1, `2.996` tokens) lẫn DOCX (`c365` hạng #5, `2.883` tokens), không bị cắt ngữ cảnh và trả lời **Đúng** đầy đủ 4 vế.
2. **Câu `Q03` (vai trò chủ nghĩa Mác - Lênin và TT HCM đối với Đảng)**: Chuyển từ **Từ chối → Đúng** trên cả hai bản tài liệu: PDF đưa đúng `c209` (hạng #4) + `c10` (hạng #5) vào `2.867` tokens; DOCX đưa đúng `c190` (hạng #3) + `c8` (hạng #4) vào `2.847` tokens.
3. **Không có câu nào chuyển từ Đúng → Sai**: Cả hai bản PDF và DOCX đều ghi nhận `0/20` câu **Sai** và `3/3` câu ngoài môn từ chối đúng.
4. **Giải thích khác biệt giữa bản `.pdf` và `.docx` (`Q04`, `Q16`)**: Với `POS361_Bai gianG.pdf`, lớp trích xuất `pypdf` tạo ra nhiều token dính chữ do khoảng trắng font slide (ví dụ `Chủnghĩayêunước`, `giặcnộixâm`, `lãngphí`). Khi thu chunk về `~425` tokens, các chunk chứa từ dính không còn cụm văn bản sạch kế bên kéo điểm lexical `simple` và ngữ nghĩa lên nên `Q04` và `Q16` rơi sang `abstain` trên bản PDF. Ngược lại, trên văn bản sạch `.docx`, không có câu nào bị hồi quy và **toàn bộ `20/20` câu trong môn trả lời Đúng (`100%`)**, kể cả toàn bộ `4/4` câu từng bị từ chối ở Đợt 1 (`Q01, Q02, Q03, Q06`).

### 5.4 Runbook chạy `rechunk_documents.py` trên Production (sau khi duyệt deploy)

> Không chạy trước khi có lệnh deploy mới chứa code `fix/rag-chunking`. Luôn dùng alias chuẩn trên VM: `alias dc='docker compose -f docker-compose.azure.yml --env-file .env.azure'`.

1. **Backup PostgreSQL trước khi tái phân mảnh**:
   ```bash
   dc exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > ~/backup_pre_rechunk.dump
   ls -lh ~/backup_pre_rechunk.dump
   ```
   *(Xác nhận file lớn hơn `0` byte trước khi đi tiếp.)*
2. **Chạy `--dry-run` để kiểm tra số tài liệu, tổng chunk cũ/mới và thời gian ước tính**:
   ```bash
   docker exec edusense-worker python scripts/rechunk_documents.py --dry-run
   ```
3. **Thử nghiệm trước trên 1 tài liệu cụ thể (`--document-id`)**:
   ```bash
   docker exec edusense-worker python scripts/rechunk_documents.py --document-id <DOC_UUID>
   ```
   *(Xác nhận `succeeded=1`, `failed=0`; hỏi thử 1–2 câu chat RAG trên môn chứa tài liệu đó để kiểm chứng trích dẫn và câu trả lời bình thường.)*
4. **Chạy toàn bộ các tài liệu `embedded` còn lại & xác nhận idempotency**:
   ```bash
   docker exec edusense-worker python scripts/rechunk_documents.py
   docker exec edusense-worker python scripts/rechunk_documents.py --dry-run
   ```
   *(Lần chạy kiểm tra lại phải báo toàn bộ tài liệu đã khớp, `rechunked=0` / `skipped_up_to_date` bằng tổng số tài liệu `embedded`.)*
