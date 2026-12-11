# Báo cáo Chẩn đoán Tiêu thụ Token & Đề xuất Tối ưu (Chỉ đọc)

- **Ngày lập**: `2026-12-12` (GMT+7)
- **Baseline mã nguồn**: nhánh `main` (`26f7a9d`), model chính `deepseek-flash`
- **Phạm vi**: Chỉ đọc code, schema PostgreSQL local (`edusense_db`), kết quả đánh giá 23 câu trên localhost (`eval_w2_docx.json`, `eval_w2_pdf.json`) và `tiktoken` (`cl100k_base`) trong container `edusense-backend`. **Không sửa code, không đụng Production, không commit code.**

---

## 0. Bối cảnh cấu hình, Bảng giá & Hạn mức thực tế

### 0.1 Bảng giá model (`MODEL_PRICING_TABLE` — `backend/app/core/ai_types.py:515-566`)
- **`deepseek-flash`** (model chính):
  - Input (cache miss): **`$0,30 / 1M tokens`**
  - Cache-hit input: **`$0,006 / 1M tokens`**
  - Output: **`$1,20 / 1M tokens`**
- **Lưu ý cấu hình mặc định**: [config.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/core/config.py#L267) đang đặt `DEEPSEEK_MODEL = "deepseek-chat"` (bảng giá cũ `$0,27 / $1,10` và `cache_hit_input_cost_per_million = None`). Chỉ dùng giá `deepseek-flash` khi biến môi trường `DEEPSEEK_MODEL=deepseek-flash` (hoặc alias `deepseek-v4-flash`).

### 0.2 Hạn mức `quota_policies` hiện tại (đối chiếu cả Local & Production)
| Nguồn dữ liệu | Gói `free` (`request/ngày` · `token/ngày`) | Gói `pro` (`99.000đ/tháng`) | Ngưỡng cảnh báo |
|---|---:|---:|---:|
| **PostgreSQL Local (`quota_policies`, seed migration `0018`)** | `50` req · `15.000` tok | `300` req · `80.000` tok | `80%` |
| **Production (snapshot đọc qua `/api/v1/admin/ai/quotas` ở `docs/qa/smoke-test-prod-2026-12-11.md`)** | `20` req · `20.000` tok | `300` req · `300.000` tok | `80%` |

### 0.3 Quy đổi thực đo `cl100k_base` ↔ DeepSeek tokenizer
- Trên giáo trình tiếng Việt `POS361_Bai_giang_TTHCM.docx` (`432` chunks sau đợt 2, trung bình `377,5` `cl100k` tok/chunk), bộ 23 câu Turn 1 ghi nhận trung bình `3.057,5` `cl100k_base` tokens tương ứng `2.824,3` DeepSeek `prompt_tokens` → **tỉ lệ quy đổi `DeepSeek / cl100k_base ≈ 0,924`**.

---

## 1. Chẩn đoán từng luồng & Các lỗi code phát hiện

### 1a. Syllabus Extraction (`syllabus_extraction` & `clo_extract`)

Hệ thống hiện có **2 đường chạy** bóc tách đề cương:

1. **Path A — Worker tự động sau khi upload (`feature="syllabus_extraction"`)**:
   - **Đường chạy**: [document_tasks.py:103-135](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/worker/tasks/document_tasks.py#L103-L135) (`ingest_document_task`) → [chapter_service.py:563-571, 606-656](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chapter_service.py#L606-L656) (`_process_syllabus_document`).
   - **Lỗi #1 — Không cắt ngân sách & không lọc nội dung đầu vào**:
     - `chapter_service.py:606` lấy thẳng `chunks[:25]` mà **không gọi `fit_contexts_to_token_budget`** (dù đã import tại [chapter_service.py:54-55](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chapter_service.py#L54-L55)) và không có bất kỳ cơ chế lọc theo đề mục CLO/chương nào. `PromptSanitizer` chỉ giới hạn từng chunk ở mức `10.000` ký tự ([sanitizer.py:82, 414](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/sanitizer.py#L82)).
     - Trước đợt 2 (~`950` tok/chunk), 25 chunks = ~`23.750` `cl100k` tok (~`21.613` DeepSeek tok) — **gửi 100% toàn bộ văn bản đề cương** bất kể dài hay ngắn. Sau đợt 2 (`425` tok/chunk), `chunks[:25]` vẫn gửi tối đa **`~10.625` `cl100k` tok** nội dung thô.
   - **System prompt + JSON Schema cồng kềnh (`1.018` `cl100k` tok cố định)**:
     - `system_base` ([chapter_service.py:609-620](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chapter_service.py#L609-L620)) = `2.455 chars / 744 cl100k tok` — nhúng thừa cả **`AI_OUTPUT_FORMAT_INSTRUCTIONS`** ([prompts.py:16-36](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/core/prompts.py#L16-L36), `357` tok về bảng GFM, LaTeX, code block, trích dẫn RAG!) lẫn `AI_JSON_FORMAT_INSTRUCTIONS` ([prompts.py:50-57](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/core/prompts.py#L50-L57), `112` tok).
     - `PromptSanitizer.build_isolated_prompt` cộng thêm `SECURITY_DEFENSE_INSTRUCTION` (`75` tok) + thẻ bọc XML (`46` tok).
     - `DeepSeekAdapter._build_structured_system_prompt` ([deepseek_adapter.py:158-169, 263](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/providers/deepseek_adapter.py#L158-L169)) ghép thêm `ExtractedSyllabusCLOs.model_json_schema()` (`612 chars / 187 cl100k tok`) → `system_instruction` đạt **`1.018` `cl100k` tok** trước văn bản đề cương.
   - **Số lần gọi & Trừ quota**: Mỗi lần upload đề cương gọi **1 lượt LLM** (`chapter_service.py:628-632`), **không** gọi `check_and_reserve_daily_tokens` và **không** check `quota_service` (`quota_service=None` ở `document_tasks.py:114`), nhưng dòng `638-643` gọi `_log_usage(..., feature="syllabus_extraction")` → `AIUsageLogger.log_ai_call` → `record_daily_tokens()` ([usage_logger.py:272-273](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/providers/usage_logger.py#L272-L273)) **trừ thẳng toàn bộ `~21,6k` (cũ) / `~11k` (mới) token vào `edusense:token_budget:{user_id}:{date}`**, làm cháy sạch quota ngày của người dùng Free chỉ sau 1 lần upload tài liệu.

2. **Path B — API bóc tách lại thủ công (`POST /api/v1/courses/{course_id}/clos/extract`, `feature="clo_extract"`)**:
   - **Đường chạy**: [clos.py:129-155](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/api/v1/clos.py#L129-L155) → [clo_service.py:418-553](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/clo_service.py#L418-L553).
   - Có gọi `fit_contexts_to_token_budget(raw_texts, feature="clo_extract")` (`4000 - 450 = 3.550` tok) và check/reserve cả request lẫn daily token (`clo_service.py:488-500`), nhưng `system_base` (`383` tok) + `SECURITY_DEFENSE` (`75` tok) + `_ExtractedCLOResponse` schema (`157` tok + directive = `175` tok, ghép ở `quota_router.py:288-299, 627-629`) + XML wrapper (`48` tok) = **`681` tok > `450`**, nên tổng input tối đa thực tế lên tới **`~4.231` `cl100k` tok** (> `MAX_INPUT_TOKENS_CLO_EXTRACT = 4000`).

---

### 1b. RAG QA sau đợt 2

- **Đường chạy thực tế**: `POST /api/v1/chat/conversations/{id}/messages` ([chat.py:317-389](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/api/v1/chat.py#L317-L389)) → `ChatService._send_rag_message` ([chat_service.py:1168-1498](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_service.py#L1168-L1498)) → `PrimaryRAGProvider._build_prompt_with_history` ([chat_orchestrator.py:220-328](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_orchestrator.py#L220-L328)) → `RemoteLLMAdapter.agenerate_text` ([ai_client.py:301-336](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/clients/ai_client.py#L301-L336)) → `POST /internal/v1/generate` ([quota_router.py:558-660](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/ai_service/quota_router.py#L558-L660)) → `DeepSeekAdapter.agenerate_text`. *(Lưu ý: `ai_service/rag/prompt_builder.py` thuộc nhánh `POST /internal/v1/rag/answer`, hiện không được `ChatService` sử dụng.)*

#### Phân rã token thực đo (Turn 1 trên `POS361_Bai_giang_TTHCM.docx`, 432 chunks, `cl100k_base`)
| Thành phần input | `file:line` | Độ dài đo (`cl100k_base`) | Tỉ trọng |
|---|---|---:|---:|
| **`system_instruction`** | `chat_service.py:307-321` + `sanitizer.py:73-79` | **`1.008` tok** | **33,0%** |
| — Core tutor + `[OUT_OF_SCOPE]` rules | `chat_service.py:308-318` | `398` tok | — |
| — `EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION` | `prompts.py:38-44` | `178` tok | — |
| — `AI_OUTPUT_FORMAT_INSTRUCTIONS` _(lặp quy tắc trích dẫn)_ | `prompts.py:16-36` | `357` tok | — |
| — `SECURITY_DEFENSE_INSTRUCTION` | `sanitizer.py:73-79` | `75` tok | — |
| _(Tùy chọn nếu chọn Chương)_ Scope prompt | `chat_service.py:1212-1231` | _(+`~85` tok)_ | — |
| **5 chunks ngữ cảnh (`top_k = 5`)** | `retrieval_service.py:78-91, 116` | **`2.005,5` tok** | **65,6%** |
| — Nội dung `5 × 377,5` tok (`mean` DOCX đợt 2) | `chunking_service.py:22` | `1.887,5` tok | — |
| — Header `[Document: ..., Slide/Trang X]` (`5 × 22,0`) + `\n\n` | `retrieval_service.py:78-91` | `110,0 + 8` tok | — |
| **`user_query` + thẻ XML (`<untrusted_student_context>`, `<user_query>`)** | `sanitizer.py:464-482` | **`~44` tok** | **1,4%** |
| **Tổng Turn 1 (không lịch sử)** | — | **`3.057,5` `cl100k` tok** | **100%** |
| **Quy đổi thực tế DeepSeek `prompt_tokens`** | `eval_w2_docx.json` (`23` câu) | **`2.824,3` tok** (`2.698–2.958`) | — |

#### Thành phần `chat_history` (khi hội thoại từ lượt thứ 2 trở đi)
- `ChatService._load_recent_turns(..., max_turns=5)` ([chat_service.py:770-801, 1184-1188](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_service.py#L770-L801)) lấy tối đa **`10` tin nhắn** (`5` cặp hỏi–đáp), cắt mỗi tin ở `400` ký tự ([chat_orchestrator.py:114-126](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_orchestrator.py#L114-L126)) → tối đa **`~1.859` `cl100k` tok**, cộng thêm **`+195` tok** đoạn guard `[OUT_OF_SCOPE]` lặp lại ở `chat_orchestrator.py:280-286` và ~`16` tok XML tags.
- **Có trừ vào `MAX_INPUT_TOKENS_CHAT = 4000`** (`chat_orchestrator.py:87, 288-290`), nhưng có **2 bất cập**: (1) `history` không có trần token riêng mà để `sanitize_user_input(history_block)` cắt tại `4.000` ký tự từ cuối chuỗi (`sanitizer.py:81, 382`) — có nguy cơ xén mất lượt chat gần nhất khi dài; (2) `est_rag_tokens` đặt chỗ Redis ([chat_service.py:1276-1284](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_service.py#L1276-L1284)) bỏ sót `history`, chunk headers và XML fences.
- **CLOs**: Không được nạp vào RAG QA.
- **Vệ sinh code thừa**: `RetrievalService.retrieve_context` format `formatted_context` tại [retrieval_service.py:295-296](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/retrieval_service.py#L295-L296) nhưng `PrimaryRAGProvider` bỏ qua và format lại; ở lượt Turn 1 (không history), `sanitize_document_context` bị chạy 2 lần (`chat_orchestrator.py:248` và `sanitizer.py:471`).

#### Cơ chế Ngưỡng Abstain trước LLM (`RAG_CHAT_ABSTAIN_THRESHOLD = 0.35`)
- **Nơi kiểm tra & công thức điểm**: `evaluate_rag_retrieval_gate(chunks)` ([confidence_service.py:59-83](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/confidence_service.py#L59-L83)) lấy **trung bình cộng `similarity_score` của Top-3 chunks** (`chat_service.py:1249-1267`):
  - `< 0.35` → `"abstain"` (không gọi LLM); `< 0.50` → `"caution"`; `>= 0.50` → `"answer"`.
- **Vì sao câu ngoài môn (`sin(x)`, `Newton`, `QuickSort`) vẫn lọt qua cổng tiền-LLM và tốn `~2.700–3.570` token gọi DeepSeek chỉ để trả `[OUT_OF_SCOPE]` (`7` output tokens)?**
  1. **Lỗi đảo ngưỡng (Dead Code)**: `PrimaryRAGProvider.retrieve_for_query` ([chat_orchestrator.py:212-217](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_orchestrator.py#L212-L217)) gọi `retrieve_context` với mặc định **`min_similarity = 0.50`** ([retrieval_service.py:117](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/retrieval_service.py#L117)). Cả SQL (`chunk_repo.py:528-529`) lẫn Python (`retrieval_service.py:209`) đã lọc bỏ mọi chunk `< 0.50`, và chunk lexical thuần cũng bị đặt sàn `max(0.50, lex)` (`retrieval_service.py:246`). Do đó **chỉ cần có `>= 1` chunk là `retrieval_score` luôn `>= 0.50`** — hai nhánh `< 0.35` và `< 0.50` ở `confidence_service.py:79-83` hoàn toàn **vô tác dụng** trên tập kết quả khác rỗng!
  2. **Thang đo cosine của `intfloat/multilingual-e5-small` bị nén cao**: Như chính [grounding_checker.py:517-521](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/grounding_checker.py#L517-L521) đã ghi chú, các cặp không liên quan trên `multilingual-e5` vẫn có cosine `~0.72–0.78+`. Thực đo trên `eval_w2_docx.json`: `3` câu OOS đạt `pre_retrieval_score = 0.8041–0.8182`, trong khi `20` câu trong môn đạt `0.8490–0.9149` (chưa tính môn khác hoặc câu hỏi ngắn tiếng Việt/Anh). Mọi câu OOS đều đi thẳng vào DeepSeek với `gate = "answer"` và chỉ được chặn ở tầng hậu-LLM bằng token `[OUT_OF_SCOPE]`.
  3. **Nhiễu tiền tố chương**: Khi có `chapter_id`, [chat_service.py:1232-1235](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chat_service.py#L1232-L1235) nối `[Chương X: Title]` vào câu truy vấn trước khi retrieve, đẩy điểm similarity của câu ngoài môn lên cao hơn nữa (dù `DocumentChunkRepository.search_similar_chunks` đã hỗ trợ lọc `chapter_id` trực tiếp bằng SQL ở `chunk_repo.py:469, 523-524`).

---

### 1c. Tóm tắt / Sinh câu hỏi / Chấm tự luận — Vì sao vượt `MAX_INPUT_TOKENS_*`? (Xác nhận 5 lỗi code thật)

**Lỗi gốc xuyên suốt cả 3 nhóm tính năng:** Không hề tồn tại `enforce_input_token_limit` hay lớp kiểm soát tổng token đầu vào trước khi gọi Cloud LLM (chỉ riêng `OllamaAdapter` nén prompt về `2000` tại [ollama_adapter.py:139-198](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/providers/ollama_adapter.py#L139-L198)). Trong `QuestionGenerationService` và `GradingService`, `get_feature_token_budget()` ([token_budget_service.py:107-138](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/token_budget_service.py#L107-L138)) chỉ được gọi để đọc `.max_output_tokens` phục vụ trừ quota ngày trên Redis, **bỏ qua hoàn toàn `.max_input_tokens`**.

| Luồng | Config (`MAX_INPUT_*`) | Thực đo (Prod / Local) | Nguyên nhân gốc rễ (kèm `file:line`) |
|---|---:|---:|---|
| **Tóm tắt chương** | `6.000` | **`6.332`** | **1) Overhead thực gấp `3,5×` mức dự trữ `450`**: `fit_contexts_to_token_budget` ([token_budget_service.py:146,150](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/token_budget_service.py#L146-L150)) chỉ trừ `450` tok → nhồi `5.550` tok chunks. Thực tế `system_instruction` + `AI_OUTPUT_FORMAT` (`357`) + `AI_JSON_FORMAT` (`112`) + `SECURITY_DEFENSE` (`75`) + `GeneratedChapterContent` schema (`294+18` ghép tại `quota_router.py:288-299,627-629`) + wrapper (`109`) = **`1.565` `cl100k` tok** → tổng `7.115` `cl100k` ≈ `6.332–6.550` DeepSeek tok.<br>**2) Ghép `clo_block` ngoài ngân sách**: [chapter_service.py:1058](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/chapter_service.py#L1058) nối `clo_block` **sau khi** `fit_contexts_to_token_budget` đã dùng hết `5.550` tok.<br>**3) Retry cộng dồn**: nếu `grounding_score < 0.6`, `run_grounded_generation` ([grounded_generation.py:119-127](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/grounded_generation.py#L119-L127)) gọi lại LLM lần 2 và cộng dồn vào cùng 1 dòng log. |
| **Tóm tắt môn** | `6.000` | **`6.464`** (local max `6.729`) | Giống Tóm tắt chương (`5.550` tok chunks + `clo_context` ghép sau tại [course_summary_service.py:455](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/course_summary_service.py#L455)), cộng thêm **`GeneratedCourseSummary` schema (`408` tok)** + wrapper (`116`) → cố định **`1.686` `cl100k` tok** (`+121` tok so với tóm tắt chương, khớp sát mức chênh `6.464 - 6.332 = +132` trên Prod). Ngoài ra `BatchSummaryService` bước Reduce ([batch_summary_service.py:292-304](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/batch_summary_service.py#L292-L304)) **không có giới hạn token nào**. |
| **Sinh câu hỏi** (`course` / `custom` / `doc`) | `4.000` | **`5.238`** (Prod)<br>**`9.145–14.199`** (Local) | **1) Vượt ngay từ Pass 1 (`~5.200–7.500+` tok)**: [question_generation_service.py:1957, 2440](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/question_generation_service.py#L1957) cấp `3.550` tok cho chunks (`4000 - 450`), rồi cộng thêm ngoài ngân sách: system prompt (`1.111–1.237` tok) + **`GeneratedQuestionSet` schema (`711` tok)** + `objective_instructions` (`:662-708`) + `clo_context` (`:2052, 2472`) + `avoid_existing_block` (`:1984-2011`, tới 30 câu cũ ~`900–1.400` tok).<br>**2) Bỏ sót hoàn toàn cap** ở `generate_questions_from_document` (`:1326-1400`) và `_regenerate_deficit_questions` (`:1509-1595`).<br>**3) Cộng dồn 2–3 passes trong `LLMUsageAccumulator`**: bù thiếu câu (`:2612-2626` 1 pass ở course; `:2171-2188` tới 2 passes ở custom) chỉ gọi `log_ai_call` 1 lần ở cuối (`:2294, 2681`) → `2–3 × ~5k ≈ 9.145–14.199` tok.<br>**4) Ghi usage trước khi validate JSON** ([deepseek_adapter.py:274-275](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/providers/deepseek_adapter.py#L274-L275), [gemini_adapter.py:826](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/providers/gemini_adapter.py#L826)): nếu failover do lỗi schema sẽ bị tính **2×** vào `LLMUsageAccumulator`. |
| **Chấm tự luận** (`grading`) | `3.000` | **`6.244`** (Prod) | **1) Bỏ qua hoàn toàn `MAX_INPUT_TOKENS_GRADING`**: `grading_service.py` **không import/gọi** `fit_contexts_to_token_budget`; `:805-815` chỉ đọc `max_output_tokens`.<br>**2) Nhồi tới 4 RAG chunks + file không giới hạn token**: `_retrieve_scoped_chunks` ([grading_service.py:535-592](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/grading_service.py#L535-L592)) lấy `source_chunk` + `top_k=3` với **`min_similarity = 0.0`** (`~1.700–3.000+` tok) + `ref_context` (`400–800` tok) + system prompt & `EssayGradingResult` schema (`948 + 416 = 1.364` tok) + bài làm + tới `3` file (chỉ cắt `4.000` *ký tự* ở `sanitizer.py:81`) → **1 lượt đã ~`4.500–6.700+` tok** (hoặc failover JSON ghi 2×: `~3.122 × 2 = 6.244`).<br>**3) Rò rỉ usage khi `tier4_degraded`**: nếu câu N fallback tại [grading_service.py:974-994](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/grading_service.py#L974-L994) không gọi `consume_last_llm_usage()`, token của câu N bị dồn sang câu `N+1`. |

*(Ghi chú thêm: `tokenizer` mặc định trong `count_tokens()` và `truncate_text_to_tokens()` tại [ai_types.py:192-217](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/core/ai_types.py#L192-L217) đang hardcode `cl100k_base` trong khi `prompt_tokens` thật tính bằng tokenizer của DeepSeek/Gemini.)*

---

### 1d. Hệ thống Quota & Hạn mức ngày (`TokenBudgetService`, `AIQuotaService`, `quota_policies`)

Hệ thống chạy **2 bộ đếm Redis song song** (cả hai đều fail-closed khi Redis mất kết nối):
1. **Hạn mức lượt/ngày (`AIQuotaService`, [quota_service.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/quota_service.py#L306-L540))**: `quota:ai:{user_id}:{YYYY-MM-DD}` và `quota:ai:{feature}:{user_id}:{YYYY-MM-DD}` (TTL `172800s`).
2. **Hạn mức token/ngày dùng chung (`TokenBudgetService`, [token_budget_service.py](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/token_budget_service.py#L61-L433))**: 1 key duy nhất **`edusense:token_budget:{user_id}:{YYYY-MM-DD}`** ([ai_types.py:255-258](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/core/ai_types.py#L255-L258)).

#### Bản đồ trừ quota & token theo từng tác vụ
| Tác vụ | Chặn lượt (`quota:ai:*`) | Chặn/đặt chỗ token trước LLM (`check_and_reserve`) | Trừ hậu kiểm vào `edusense:token_budget` (`log_ai_call`) |
|---|---|---|---|
| **Chat / RAG QA** (`chat_service.py:653,694,723,1271,1285,1394`) | Có | Có | Có (`reconcile_actual_tokens`) |
| **CLO Extract / Auto-Map API** (`clo_service.py:490,500,522,598,605,626`) | Có | Có | Có |
| **Syllabus Extraction (Worker)** (`document_tasks.py:111-130`, `chapter_service.py:628-643`) | **Không** (`quota_service=None`) | **Không** | **CÓ — trừ chung trực tiếp** qua `record_daily_tokens()` (`usage_logger.py:272-273`) |
| **Textbook TOC Split (Worker)** (`chapter_service.py:877-896`) | **Không** | **Không** | **CÓ — trừ chung** qua `record_daily_tokens()` |
| **Chapter / Course / Doc Summary** (`chapter_service.py:1099`, `course_summary_service.py:524`, `summary_service.py:306,343`, `batch_summary_service.py:239,308`) | Có | Có | Có |
| **Question Gen (course / custom)** (`question_generation_service.py:2068,2076,2487,2516`) | Có | Có | Có |
| **Question Gen (from document)** (`question_generation_service.py:1391,1495`) | Có | **Không** (thiếu pre-flight) | **CÓ — trừ chung** qua `record_daily_tokens()` |
| **Grading (sync/async)** (`grading_service.py:812,819,825,314`) | Có (1/attempt) | Có (từng câu LLM) | Có |
| **Study Plan** (`study_plan_service.py:314,323,465`) | Có | Có | Có |
| **Gemini Image OCR** (`extraction_service.py:134`, `ai_client.py:443`) | Không (`enforce_quota=False`) | Không | Không |

**Lệch cấu hình & precedence:**
- `TokenBudgetService` ([plan_entitlements.py:164-244](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/plan_entitlements.py#L164-L244)): ưu tiên `PostgreSQL quota_policies.token_limit_per_day` (cache Redis 60s) rồi mới fallback về `DAILY_USER_TOKEN_BUDGET` (`15000`) / `PRO_DAILY_TOKEN_BUDGET` (`80000`) trong `.env` → chỉnh `.env` không có tác dụng khi DB đã có giá trị non-NULL.
- `AIQuotaService` ([quota_service.py:240-250, 352, 428](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/services/quota_service.py#L240-L250)) khi kiểm tra `feature="question_gen"` lại đọc `settings.free_daily_question_gen_limit` (`5`) / `pro_daily_question_gen_limit` (`50`) từ `.env`, bỏ qua `system_settings['plan_entitlements'].question_gen_limit_per_day` (trong khi API giao diện tại `subscription_service.py:261` đọc từ `system_settings`).

#### Cấu trúc bảng `quota_policies` (`backend/app/models/quota.py:30-89`) & `system_settings`
- **`quota_policies`** gồm đúng **8 cột**: `id` (UUID PK), `plan_id` (UUID FK→`subscription_plans.id` UNIQUE), `request_limit_per_day` (Integer NOT NULL), `token_limit_per_day` (BigInteger NULLABLE), `warning_threshold_percent` (SmallInteger NOT NULL, default `80`), `updated_by` (UUID FK→`users.id`), `created_at` (timestamptz), `updated_at` (timestamptz).
- **`system_settings`** ([audit.py:105-130](file:///d:/LENOVO/Documents/Capstone%201/EduSence/backend/app/models/audit.py#L105-L130)) chứa dòng `key = 'plan_entitlements'` với `value_json` (`JSONB`) lưu `max_file_mb`, `max_pages`, `max_courses`, `question_gen_limit_per_day`, `features` cho từng gói `free`/`pro`.

---

## 2. Đề xuất tối ưu (CHƯA triển khai)

### 2.1 Tối ưu RAG QA (giữ nguyên `20/20` câu Đúng trên DOCX của bộ 23 câu)
- **Phát hiện thực đo từ `eval_w2_docx.json`**: Thứ hạng cao nhất của chunk đáp án trên 20 câu Đúng là: `#1` (`13` câu), `#2` (`2` câu), `#3` (`2` câu), **`#4` (`Q01` — `c8`)**, **`#5` (`Q12` "ham muốn tột bậc" — `c365`)**, lân cận `#1` (`Q20`).
  - → **BẮT BUỘC giữ `top_k = 5`**: nếu giảm `top_k < 5`, câu `Q12` và/hoặc `Q01` sẽ rớt ngay khỏi ngữ cảnh.
- **Đề xuất giữ `top_k = 5`, cắt hoàn toàn phần thừa quanh ngữ cảnh**:
  1. **Gọn hóa `RAG_SYSTEM_INSTRUCTION` (`1.008` → `~350` `cl100k` tok)**: bỏ `AI_OUTPUT_FORMAT_INSTRUCTIONS` (`357` tok lặp trích dẫn và quy tắc dài dòng), rút gọn `EDUSENSE_AUDIENCE_AND_TONE_INSTRUCTION` (`178` tok) + giữ nguyên quy tắc `[OUT_OF_SCOPE]` và `[1], [2]` trong 1 block súc tích + giữ `SECURITY_DEFENSE_INSTRUCTION` (`75` tok) → **tiết kiệm `~658` `cl100k` ≈ `~608` DeepSeek tok/lượt**.
  2. **Rút gọn header chunk (`110` → `~35` `cl100k` tok)**: đổi `[Document: POS361_Bai_giang_TTHCM.docx, Slide/Trang 1]` (`22` tok × 5) thành `[1] (p.1):` (`7` tok × 5) kèm 1 dòng ánh xạ `[1]=Tên tài liệu` → **tiết kiệm `~75` `cl100k` ≈ `~69` DeepSeek tok/lượt**, đồng thời khớp trực tiếp chỉ số `[1]..[5]` với `GroundingChecker`.
  3. **Giới hạn ngân sách `chat_history` (`max_turns: 5 → 2–3`, `max_chars: 400 → 250`, cắt theo token từ tin cũ nhất) & bỏ 195-tok history guard lặp lại**: giữ tối đa `~350–450` tok lịch sử thay vì tối đa `~1.859 + 195 = 2.054` tok → **tiết kiệm `~500–1.400` tok/lượt ở hội thoại nhiều lượt** và đảm bảo history không bao giờ ép rớt chunk #4–#5.
  4. **Sửa lỗi kỹ thuật gate tiền-LLM (không nâng ngưỡng cosine đơn thuần)**: đồng bộ `min_similarity` với `rag_chat_abstain_threshold` (khử dead-code) và **không** nối `[Chương X: Title]` vào query trước khi retrieve (dùng bộ lọc SQL `chapter_id` sẵn có). **Không** đẩy ngưỡng cosine-only lên vùng `0,82–0,84` vì câu ngắn/thuật ngữ chuyên ngành ở môn khác có thể đứng ở `0,82–0,84` và bị từ chối sai; chỉ thử nghiệm pre-filter 2 điều kiện cực chặt (`max_sim < 0,78` **VÀ** `lexical_overlap == 0`) nếu benchmark đa môn xác nhận `0` false-abstain.
- **Số token tối thiểu ước tính giữ `20/20` DOCX**: Turn 1 giảm từ `3.057,5` `cl100k` (`2.824,3` DeepSeek tok) xuống **`~2.330` `cl100k` ≈ `~2.150` DeepSeek `prompt_tokens`** (**tiết kiệm `~670` DeepSeek tok / `-23,8%`** trên mỗi lượt Turn 1; **`-30% đến -45%`** trên hội thoại dài). Muốn hạ sâu hơn nữa (ví dụ xuống `< 1.700` tok với `top_k = 3`) phải có bước rerank đưa `Q01` (`#4`) và `Q12` (`#5`) lên Top-3 trước khi cắt — xếp vào hạng mục tùy chọn rủi ro cao hơn.
- **Cách kiểm chứng**: chạy `python scripts/eval_rag_retrieval.py --run-llm` trên cả `DOCX` và `PDF`; điều kiện pass: `DOCX = 20/20 Đúng`, `0` câu Sai, `3/3` câu OOS từ chối đúng, độ trễ truy xuất `< 300 ms`.

### 2.2 Áp dụng đúng `MAX_INPUT_TOKENS_*` cho Tóm tắt / Sinh câu hỏi / Chấm bài
- **Giải pháp kỹ thuật**:
  1. Xây helper tập trung `fit_prompt_to_budget(system_instruction, schema_json, user_query, required_blocks, optional_contexts, max_input_tokens)` tính tổng token thực của mọi thành phần cố định **cộng cả `clo_context`, `avoid_existing_block` và JSON schema** trước khi nhồi chunks/context vào phần dư, kèm chốt chặn cứng (`hard ceiling`) trước khi gửi tới provider/AI service.
  2. Tách `AI_OUTPUT_FORMAT_INSTRUCTIONS` (`357` tok Markdown/GFM/LaTeX) ra khỏi tất cả các prompt trả JSON (`ChapterSummary`, `CourseSummary`, `QuestionGen`, `Grading`, `Syllabus`), giữ lại đúng `AI_JSON_FORMAT_INSTRUCTIONS` (`112` tok hoặc rút ngắn `~50` tok).
  3. Bổ sung budget còn thiếu ở: `generate_questions_from_document`, `_regenerate_deficit_questions` (giới hạn `avoid_existing_block` ở mức `<= 400` tok), `BatchSummaryService` bước Reduce (`<= MAX_INPUT_TOKENS_SUMMARY`), và `GradingService` (giới hạn RAG tham chiếu `top_k=2` với `min_similarity >= 0.78`, dành `~900` tok cho bài làm + file đính kèm, `~700` tok cho RAG + `ref_context` để toàn bộ prompt nằm gọn `<= 2.800–3.000` tok).
  4. Chỉ gọi `record_last_llm_usage()` **sau khi** validation JSON thành công (hoặc cộng riêng metric `failed_validation_tokens`, không nhân đôi `prompt_tokens` khi failover), và luôn `consume_last_llm_usage()` trước khi fallback `tier4_degraded` ở `grading_service.py:974-994`.
- **Tiết kiệm & rủi ro**:
  - Tóm tắt chương/môn: `6.332–6.464 → <= 5.200–5.800` tok (**`-10% đến -19%`**, hết vượt trần `6.000`).
  - Sinh câu hỏi: `5.238–14.199 → <= 3.800` tok/lượt gọi LLM (**`-27% đến -60%`**).
  - Chấm tự luận: `6.244 → <= 2.800–3.000` tok/lượt (**`-52% đến -55%`**).
  - *Rủi ro*: nếu file bài làm hoặc tài liệu quá dài bị cắt bớt ngoài trần, cần giữ ưu tiên `câu hỏi + đáp án chuẩn + phần đầu/cuối bài làm` và dùng `BatchSummaryService` Map-Reduce khi tóm tắt tài liệu dài.
- **Cách kiểm chứng**: unit test khẳng định `count_tokens(full_prompt_incl_schema) <= MAX_INPUT_TOKENS_*` cho cả 3 nhóm, test failover schema-validation không nhân đôi `prompt_tokens`, và chạy E2E 1 lượt tóm tắt chương + tóm tắt môn + sinh đề tự luận + chấm tự luận trên localhost kiểm tra `ai_usage_logs.prompt_tokens <= config`.

### 2.3 Tối ưu Syllabus Extraction (`< 5.000` token/lượt)
- **Giải pháp kỹ thuật**:
  1. Trước khi gọi LLM ở `_process_syllabus_document` (`chapter_service.py:606`), chạy bộ tiền lọc theo từ khóa/heading đề cương: ưu tiên giữ các đoạn/trang chứa mục tiêu học phần, chuẩn đầu ra (`CLO`, `PLO`, `CĐR`, `Outcome`, `Objective`), nội dung chi tiết/chương/bài (`Chương`, `Bài`, `Module`, `Week`, `Session`, `Topic`, `Nội dung`), và hình thức đánh giá/lịch thi; loại bỏ bảng rubric lặp, nội quy trường, danh mục tài liệu tham khảo dài, ma trận ánh xạ quá khổ.
  2. Áp dụng `fit_prompt_to_budget` với trần `4.500` tok (bao gồm system + schema), loại bỏ `AI_OUTPUT_FORMAT_INSTRUCTIONS` (`357` tok) khỏi `chapter_service.py:609-620`, rút `system_instruction + schema` từ `1.018` xuống **`~450` `cl100k` tok**.
- **Tiết kiệm & rủi ro**: giảm từ `21.613` tok (trước đợt 2) hoặc `~11.600` tok (sau đợt 2) xuống **`~2.500–4.500` tok/lượt** (**`-79% đến -88%`** so với `21,6k`; **`-60% đến -75%`** so với hiện tại). *Rủi ro*: đề cương viết không chuẩn heading có thể bị lọc nhầm nếu từ khóa hẹp → luôn fallback lấy `chunks[:8]` đầu + cuối đề cương nếu bộ lọc giữ ít hơn `1.000` tok.
- **Cách kiểm chứng**: chạy bộ test **tối thiểu 3 đề cương khác định dạng** (PDF có bảng biểu, DOCX đề cương chi tiết tiếng Việt, PDF/DOCX tiếng Anh hoặc đề cương > 15 trang), xác nhận `prompt_tokens < 5.000` ở cả 3 file và tỷ lệ trích đúng CLO / tên chương đạt tương đương bản full-text.

### 2.4 Tách Quota theo loại tác vụ, định cỡ Free/Pro (`99.000đ/tháng`) & Phân tích chi phí

#### Kiến trúc tách hạn mức & Câu hỏi migration
- **Cơ chế tách**: Tách tác vụ nền `syllabus_extraction` (và `chapter_toc_split`) ra khỏi key ngày `edusense:token_budget:{user_id}:{date}`, chuyển sang đếm theo **lượt / tháng**: `quota:ai:syllabus:{user_id}:{YYYY-MM}` (TTL `35` ngày) và check trước ở API upload/re-extract (trả mã lỗi rõ hoặc giữ tài liệu `uploaded/embedded` không chạy LLM CLO khi hết lượt tháng). Tác vụ nền tách riêng không gọi `record_daily_tokens()` vào `edusense:token_budget`.
- **Có cần Alembic migration không?**
  - **KHÔNG cần DDL migration (không sửa cột bảng)** nếu lưu các trường mới như `syllabus_extractions_per_month` (và đồng bộ `question_gen_limit_per_day`) vào dòng `key = 'plan_entitlements'` (`JSONB`) trong bảng **`system_settings`** đã có sẵn (chỉ cần 1 data migration hoặc script cập nhật JSONB + mở rộng dataclass `PlanEntitlements` + đọc thống nhất ở `AIQuotaService`).
  - Chỉ cần DDL migration nếu muốn thêm cột cứng trực tiếp lên bảng `quota_policies`.

#### Tính chi phí tối đa / người / tháng với `deepseek-flash` (doanh thu Pro = `99.000đ/tháng`)
> Quy đổi tham khảo: **`25.500 VND / USD`** (`99.000đ ≈ $3,8824`). Giá `deepseek-flash`: `$0,30 / 1M input`, `$0,006 / 1M cache_hit_input`, `$1,20 / 1M output`. Giả định phân bổ thực tế thông thường của hệ thống RAG/học tập là **`85% input / 15% output`** (và thêm kịch bản nặng output `75% / 25%`, kịch bản có `40%` prompt cache hit, cùng **trần toán học tuyệt đối 100% output** `$1,20/1M`).

| Phương án hạn mức | Tổng token tối đa / tháng *(30 ngày)* | Chi phí `85/15` (không cache) | Chi phí `75/25` (không cache) | Chi phí `85/15` (`40%` cache hit) | Trần tuyệt đối (`100%` output) | Tỷ lệ chi phí / `99.000đ` (`85/15` no-cache) |
|---|---:|---:|---:|---:|---:|---:|
| **Local/Seed Free (`15k/ngày`)** | `0,450M` | `$0,196` (**`4.992đ`**) | `$0,236` (`6.024đ`) | `$0,151` (`3.845đ`) | `$0,540` (`13.770đ`) | — |
| **Prod hiện tại Free (`20k/ngày`)** | `0,600M` | `$0,261` (**`6.656đ`**) | `$0,315` (`8.032đ`) | `$0,201` (`5.126đ`) | `$0,720` (`18.360đ`) | — |
| **Đề xuất Free (`25k/ngày` + `3` syllabus/tháng @5k)** | `0,765M` | `$0,333` (**`8.486đ`**) | `$0,402` (`10.241đ`) | `$0,256` (`6.536đ`) | `$0,918` (`23.409đ`) | — |
| **Local/Seed Pro (`80k/ngày`)** | `2,400M` | `$1,044` (**`26.622đ`**) | `$1,260` (`32.130đ`) | `$0,804` (`20.504đ`) | `$2,880` (`73.440đ`) | **`26,9%`** *(lãi tốt)* |
| **Đề xuất Pro A (`120k/ngày` + `15` syllabus/tháng @5k)** | `3,675M` | `$1,599` (**`40.765đ`**) | `$1,929` (`49.199đ`) | `$1,231` (`31.397đ`) | `$4,410` (`112.455đ`) | **`41,2%`** *(biên ≥ 58%)* |
| **Đề xuất Pro B (`150k/ngày` + `15` syllabus/tháng @5k)** | `4,575M` | `$1,990` (**`50.748đ`**) | `$2,402` (`61.248đ`) | `$1,533` (`39.087đ`) | `$5,490` (`139.995đ`) | **`51,3%`** *(biên ≥ 48%)* |
| **Prod hiện tại Pro (`300k/ngày`)** | `9,000M` | `$3,915` (**`99.832đ`**) | `$4,725` (`120.487đ`) | `$3,015` (`76.892đ`) | `$10,800` (`275.400đ`) | **`100,8%` — LỖ VỐN** |

**Kết luận bài toán kinh tế:**
- Mức **`300.000` tokens/ngày** trên Production hiện tại khiến **1 người dùng Pro dùng hết hạn mức gây lỗ ngay trên tiền API LLM** (`99.832đ`–`120.487đ` > `99.000đ` doanh thu, chưa tính thuế, phí thanh toán SePay và hạ tầng Azure VM/Storage).
- **Bộ thông số khuyến nghị cân bằng trải nghiệm & biên lợi nhuận (`Pro = 99.000đ/tháng`)**:
  - **Gói Free**: `25.000` tokens/ngày · `30` request/ngày · `5` lượt `question_gen`/ngày · **`3` lượt `syllabus_extraction`/tháng** (tách khỏi token ngày). Đủ ~`8–10` lượt chat RAG (sau tối ưu ~`2,2k–2,6k`/lượt) hoặc `2` tóm tắt + `1` sinh đề mỗi ngày mà không bị syllabus làm nghẽn; chi phí tối đa chỉ `~8.486đ`/user/tháng.
  - **Gói Pro (Phương án A — an toàn biên cao)**: **`120.000` tokens/ngày** · `200` request/ngày · `30` lượt `question_gen`/ngày · **`15` lượt `syllabus_extraction`/tháng**. Chi phí tối đa ở kịch bản phổ biến `85/15` là **`~40.765đ`/tháng (`41,2%` doanh thu)** — dư biên cho VM, thuế và phí cổng thanh toán, đồng thời đáp ứng ~`40–50` lượt RAG hoặc `10` bộ sinh đề + `10` lần tóm tắt + `20` lượt chat mỗi ngày. *(Nếu muốn nới trải nghiệm tối đa và kỳ vọng tỷ lệ active/cache tốt hơn, chọn **Phương án B: `150.000` tokens/ngày**, chi phí trần `~50.748đ` = `51,3%` doanh thu).*

---

## 3. Bảng xếp hạng đề xuất theo (Tiết kiệm / Rủi ro) & Thứ tự triển khai

| Thứ tự / Ưu tiên | Hạng mục | Tiết kiệm ước tính | Rủi ro chất lượng | Tỉ lệ Tiết kiệm / Rủi ro | Kiểm chứng bắt buộc |
|---|---|---:|---|---|---|
| **1 (`P0`)** | **Fix cứng `MAX_INPUT_TOKENS_*` (`fit_prompt_to_budget` + bỏ `AI_OUTPUT_FORMAT_INSTRUCTIONS` khỏi các luồng JSON + sửa double-count failover & `tier4_degraded` grading)** | Tóm tắt `-10..19%`, Sinh đề `-27..60%`, Chấm bài `-52..55%` | **Rất thấp** (chỉ cắt phần thừa & sửa bug đếm/vượt trần) | **Rất cao** | Unit test trần token incl. schema + test failover + E2E log DB |
| **2 (`P0`)** | **Tối ưu Syllabus Extraction (`heading filter + cap < 5.000 tok`) & tách quota syllabus sang lượt/tháng (không trừ daily token budget)** | `-60% đến -88%` token syllabus (`~21,6k → < 5k`) | **Thấp** (có fallback khi thiếu heading) | **Rất cao** | Benchmark trên ≥ 3 đề cương khác định dạng (`< 5.000` tok, giữ CLO/chương) |
| **3 (`P1`)** | **Gọn hóa RAG prompt + header + cửa sổ `chat_history` (giữ nguyên `top_k = 5`, sửa dead-code `min_similarity` & bỏ `[Chương X]` khỏi query retrieve)** | `-23,8%` Turn 1 (`2.824 → ~2.150` tok); `-30..45%` multi-turn | **Thấp** (không hạ `top_k`, không tăng ngưỡng abstain) | **Cao** | `eval_rag_retrieval.py --run-llm` đạt **`20/20` DOCX Đúng**, `0` Sai, `3/3` OOS |
| **4 (`P1`)** | **Cập nhật bộ thông số `quota_policies` + `plan_entitlements` (đồng bộ `question_gen` từ `system_settings`, hạ Pro `300k → 120k–150k/ngày`)** | Chặn kịch bản lỗ `100,8%–121,7%` doanh thu Pro | **Rất thấp** (chỉ chỉnh policy qua JSONB + Redis TTL) | **Cao** | Unit test `AIQuotaService` + kiểm tra `/admin/ai/quotas` & tính tiền |
| **5 (`P2`, tùy chọn sau)** | **Pre-filter 2 tín hiệu cho OOS (`max_sim < 0,78` & `lex == 0`) / reranker nhẹ để kiểm chứng giảm `top_k = 5 → 3`** | Tiết kiệm thêm `~100%` trên OOS và `~700` tok/lượt QA | **Trung bình–Cao** (nguy cơ từ chối nhầm hoặc rớt `Q01`/`Q12`) | **Trung bình** | Bắt buộc benchmark đa môn (≥ 2 môn mới) + giữ `20/20` DOCX |

---

**Trạng thái hiện tại (trước triển khai):** Đã hoàn tất chẩn đoán và chốt phương án triển khai mục `1`, `2 (phần a)`, `3`, `4 (Phương án A)`.

---

## 4. Kết quả triển khai và đo kiểm Trước/Sau trên Localhost

Triển khai trên nhánh `fix/token-optimization` (tách từ `main` `26f7a9d`), kiểm chứng trên stack Docker localhost (`deepseek-flash` qua `edusense-ai`, PostgreSQL + pgvector, Redis). **Chưa deploy và chưa tác động lên Production/Azure.**

### 4.1. Danh sách hạng mục và commit đã thực hiện

| Hạng mục | Commit | Nội dung chính |
| :--- | :--- | :--- |
| **1a (P0)** | `ba9e0a0` | Bổ sung `fit_prompt_to_budget` + `schema_prompt_tokens` + `enforce_hard_input_token_ceiling` tính đủ thành phần cố định và chốt trần cứng trước provider cho tóm tắt chương/môn, BatchSummary Map/Reduce, sinh câu hỏi, chấm tự luận, `clo_extract`; bỏ `AI_OUTPUT_FORMAT_INSTRUCTIONS` khỏi các luồng trả JSON. |
| **1b (P0)** | `1618243` | Chỉ ghi usage sau khi JSON schema validate thành công (`DeepSeekAdapter`, `GeminiAdapter`), tránh tính 2 lần khi failover; xả usage rò rỉ tại `GradingService` `tier4_degraded`. |
| **1c (P0)** | `ef9e229` | Đổi giá trị mặc định `DEEPSEEK_MODEL` sang `deepseek-flash` trong `config.py`, `.env.example`, `docker-compose.yml`, `docker-compose.azure.yml`. |
| **2a (P0)** | `3038e55` | Đặt trần `4.500` token (gồm schema `ExtractedSyllabusCLOs`) và bỏ `AI_OUTPUT_FORMAT_INSTRUCTIONS` cho `syllabus_extraction`; loại trừ `syllabus_extraction` và `chapter_toc_split` khỏi trừ hạn mức ngày `edusense:token_budget` (vẫn ghi `ai_usage_logs`). |
| **3 (P1)** | `d4c9f11` | Rút gọn `RAG_SYSTEM_INSTRUCTION` (`933 → 260–280` tok, giữ nguyên quy tắc `[1]`/`[2]`, `[OUT_OF_SCOPE]`, LaTeX `$...$`/`$$...$$`, bảng GFM, xưng hô `"bạn"`); thêm `format_compact_rag_blocks`; giới hạn `chat_history` tối đa 3 lượt & cắt theo token (`<= 450` tok, bỏ tin cũ nhất trước); đồng bộ `min_similarity = rag_chat_abstain_threshold` (`0.35`); lọc `chapter_id` qua SQL thay vì ghép `"[Chương X]"` vào query. |
| **4 (P1)** | `9bd520e` | Đồng bộ `AIQuotaService` (`question_gen`) đọc từ `system_settings['plan_entitlements']` thay vì `.env`; bổ sung script idempotent `backend/scripts/update_quota_policies.py` cho **Phương án A** (`Free: 25.000 tok / 30 req / 5 qgen`; `Pro: 120.000 tok / 200 req / 30 qgen`). |

### 4.2. Bảng đối chiếu `prompt_tokens` Trước / Sau trên Localhost

Đo bằng giá trị `prompt_tokens` thực tế trả về từ provider (`ai_usage_logs`) trên dữ liệu thật `POS361_Bai_giang_TTHCM.docx` (và đề cương tổng hợp lớn hơn `10k` token cho `syllabus_extraction`, bài tự luận `> 1.500` từ cho `grading`):

| Luồng AI | Trần cấu hình | Trước (`prompt_tokens`) | Sau (`prompt_tokens`) | Chênh lệch | Ghi chú kiểm chứng |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **RAG QA — Lượt 1 (POS361)** | `4.000` | `2.826` | `2.236` | **`-20,9%`** (`-590`) | Trung bình 23 câu `eval_rag_retrieval.py`: **`2.243,3`** tok |
| **RAG QA — Lượt 4 (POS361)** | `4.000` | `3.200` | `2.746` | **`-14,2%`** (`-454`) | Giữ tối đa 3 lượt `chat_history` + cắt token |
| **Tóm tắt chương (`chapter_summary`)** | `6.000` | `6.321` *(vượt trần)* | `5.251` | **`-16,9%`** | Tuân thủ chặt `<= 6.000` (`calls = 1`) |
| **Tóm tắt môn học (`course_summary`)** | `6.000` | `5.922` *(cận trần)* | `3.966` | **`-33,0%`** | Bỏ boilerplate Markdown khỏi JSON prompt |
| **Sinh câu hỏi (`question_generation_custom`)** | `4.000` | `4.060` *(vượt trần, Gemini fallback)* | `3.622` | **`-10,8%`** | Chạy `deepseek-flash`, tuân thủ `<= 4.000` |
| **Chấm tự luận (`grading`, bài dài >1.500 từ)** | `3.000` | `2.670` *(bài ngắn)* / `6.244` *(prod)* | `2.717` | Đạt trần cứng | Bài dài thực tế vẫn bị chặn chặt `<= 3.000` |
| **Trích xuất đề cương (`syllabus_extraction`)** | `4.500` | `9.535` *(local)* / `21.613` *(prod)* | `3.987` | **`-58,2%`** | `ai_usage_logs` ghi `4.271` total tok; **Redis `edusense:token_budget` tăng `0`** (`38.411 → 38.411`) |

### 4.3. Kiểm chứng chất lượng RAG, LaTeX và Phương án A trên Localhost

1. **Bộ đánh giá 23 câu RAG (`eval_rag_retrieval.py --run-llm --min-similarity 0.35`, `POS361_Bai_giang_TTHCM.docx`):**
   - **Kết quả:** **`20/20` câu trong môn Đúng**, **`0` câu Sai**, **`0` từ chối nhầm**, **`3/3` câu ngoài môn (OOS) từ chối đúng (`abstain`)**.
   - **Hiệu năng truy xuất:** `recall@5 = 19/20 (95%)`, độ trễ truy xuất trung vị `176,59 ms`, `p95 = 230,84 ms`, `max = 242,36 ms` (`< 300 ms`), `avg_prompt_tokens = 2.243,3`.
2. **Kiểm thử 3 câu công thức kỹ thuật LaTeX (tài liệu DOCX thử nghiệm tạm rồi xóa sạch):**
   - Cả **3/3 câu** (phương trình bậc hai, Định lý Bayes, Entropy Shannon) đều trả lời đúng nội dung kèm trích dẫn `[1]` và sử dụng chuẩn `$...$` / `$$...$$`, **`0` lỗi `\(...\)` / `\[...\]`**.
3. **Phương án A trên localhost (`docker exec edusense-worker python scripts/update_quota_policies.py --dry-run` → `--apply`):**
   - Đã cập nhật thành công trên PostgreSQL localhost:
     - `free`: `request_limit_per_day = 30`, `token_limit_per_day = 25.000`, `question_gen_limit_per_day = 5`.
     - `pro`: `request_limit_per_day = 200`, `token_limit_per_day = 120.000`, `question_gen_limit_per_day = 30`.
   - **Lưu ý Production:** Script Phương án A mới chạy thử trên localhost; **chưa chạy và chưa deploy lên Production/Azure** (chờ phê duyệt deploy riêng).
