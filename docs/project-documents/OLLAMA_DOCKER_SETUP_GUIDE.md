# Hướng dẫn Chạy Local Ollama bằng Docker cho EduSense (YC 12 & YC 13)

Tài liệu này hướng dẫn từng bước cách bật **Local Ollama chạy hoàn toàn trong Docker** (Cách 1 — không cần cài phần mềm Ollama ngoài Windows) để kích hoạt **Tầng 3 Failover** và cơ chế dự phòng khi vượt ngân sách token trong hệ thống EduSense.

---

## 1. Ollama dùng để làm gì trong EduSense?

EduSense áp dụng chuỗi **AI Gateway Failover 3 tầng + Graceful Degradation**:

```text
Tầng 1: Cloud Provider 1 (DeepSeek / Gemini)  [Timeout 20s, Circuit Breaker: 3 lỗi / 3 phút]
   │ (Lỗi mạng, timeout, HTTP 429/5xx, hoặc Circuit Breaker mở)
   ▼
Tầng 2: Cloud Provider 2 (Gemini / DeepSeek)  [Timeout 20s, Circuit Breaker: 3 lỗi / 3 phút]
   │ (Cả 2 Cloud đều lỗi HOẶC vượt trần Token Budget ngày)
   ▼
Tầng 3: Local Ollama (chạy offline trên máy)  [Timeout 75s, tối đa 2 request song song]
   │ (Ollama tắt / timeout / quá tải)
   ▼
Tầng 4: Graceful Degradation (Trả HTTP 200/202, tuyệt đối không HTTP 500)
```

- **Container `edusense-ollama`** đóng vai trò là phần mềm chạy mô hình AI cục bộ (miễn phí token API).
- **Model `qwen2.5:3b`** (~1.9 GB) là tệp "bộ não AI" được tải về **1 lần duy nhất** và lưu bền vững trong Docker volume `edusense_ollamadata`.

---

## 2. Yêu cầu chuẩn bị

- Đã cài và đang mở **Docker Desktop**.
- Còn trống tối thiểu **3 GB** ổ đĩa để lưu image `ollama/ollama` và model `qwen2.5:3b`.
- Mở **PowerShell** tại thư mục gốc dự án (`d:\capcap\EduSence`).

---

## 3. Các bước thực hiện

### Bước 1: Cấu hình file `.env`

Mở file `.env` ở thư mục gốc dự án và đảm bảo các dòng cấu hình Ollama & Circuit Breaker được đặt như sau:

```env
# Local Ollama & Circuit Breaker (YC 12, 13)
OLLAMA_ENABLED=true
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_TIMEOUT_SECONDS=75
OLLAMA_MAX_CONCURRENCY=2
CLOUD_LLM_TIMEOUT_SECONDS=20
CIRCUIT_BREAKER_FAILURE_THRESHOLD=3
CIRCUIT_BREAKER_RECOVERY_SECONDS=180
```

> [!IMPORTANT]
> Vì chạy Ollama **bên trong Docker**, bắt buộc dùng `OLLAMA_BASE_URL=http://ollama:11434` (tên service trong `docker-compose.yml`), **không** dùng `localhost:11434` hay `host.docker.internal:11434`.

---

### Bước 2: Build lại code mới và khởi động kèm container `ollama`

Chạy lệnh sau trong PowerShell:

```powershell
docker compose --profile ollama up -d --build
```

> [!WARNING]
> Cờ `--profile ollama` là cờ toàn cục của `docker compose`, **bắt buộc đặt TRƯỚC từ khóa `up`**.
> - Đúng: `docker compose --profile ollama up -d --build`
> - Sai: `docker compose up -d --build --profile ollama` *(sẽ báo `unknown flag: --profile`)*

Kiểm tra container `edusense-ollama` đã chạy:

```powershell
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```

Bạn sẽ thấy các container đang `Up`: `edusense-backend`, `edusense-worker`, `edusense-frontend`, `edusense-postgres`, `edusense-redis`, `edusense-minio`, và **`edusense-ollama`**.

---

### Bước 3: Tải model `qwen2.5:3b` vào container Ollama (chỉ cần làm 1 lần)

Container `edusense-ollama` lúc mới khởi động chưa có sẵn model AI bên trong. Chạy lệnh sau để tải `qwen2.5:3b`:

```powershell
docker exec -it edusense-ollama ollama pull qwen2.5:3b
```

Chờ thanh tiến trình tải xong đến khi hiện `success`.

*(Tùy chọn: Nếu máy có GPU hoặc RAM dư và muốn chất lượng cao hơn, bạn có thể đổi `OLLAMA_MODEL=qwen2.5:7b` trong `.env`, chạy `docker exec -it edusense-ollama ollama pull qwen2.5:7b`, rồi khởi động lại `backend` và `worker`.)*

---

### Bước 4: Kiểm tra Ollama hoạt động & Backend kết nối thành công

1. **Xem danh sách model đã có trong container Ollama:**
   ```powershell
   docker exec -it edusense-ollama ollama list
   ```
   Phải thấy dòng `qwen2.5:3b`.

2. **Kiểm tra từ bên trong container `edusense-backend` gọi tới `http://ollama:11434`:**
   ```powershell
   docker exec -it edusense-backend python -c "import urllib.request; print(urllib.request.urlopen('http://ollama:11434/api/tags').read().decode())"
   ```
   Nếu trả về JSON chứa `"name":"qwen2.5:3b"` là Backend đã thông mạng hoàn toàn với Ollama.

3. **Test hỏi nhanh trực tiếp model `qwen2.5:3b` (tùy chọn):**
   ```powershell
   docker exec -it edusense-ollama ollama run qwen2.5:3b "Xin chào, giới thiệu ngắn gọn trong 1 câu bằng tiếng Việt."
   ```

---

## 4. Vận hành hằng ngày & Kiểm thử Failover

### Khởi động / Dừng lại những lần sau
Vì model `qwen2.5:3b` đã được lưu trong Docker volume `edusense_ollamadata`, những lần mở máy sau bạn **không cần `ollama pull` lại**, chỉ cần chạy:

```powershell
docker compose --profile ollama up -d
```

> [!CAUTION]
> **Không chạy `docker compose down -v`** nếu không muốn xóa dữ liệu database và xóa luôn volume `edusense_ollamadata` (sẽ phải tải lại ~1.9 GB model). Để dừng an toàn, chỉ dùng `docker compose --profile ollama down`.

### Cách test nhanh cơ chế Failover & Graceful Degradation (YC 12)
1. **Test Tầng 3 (Local Ollama):** Tạm đổi sai `DEEPSEEK_API_KEY` và `GEMINI_API_KEY` trong `.env` (hoặc hạ `DAILY_USER_TOKEN_BUDGET=10`), chạy `docker compose --profile ollama up -d backend worker`, sau đó gửi câu hỏi RAG Chat → hệ thống tự chuyển sang `qwen2.5:3b` và ghi nhận `provider_used="ollama"` trong `ai_usage_logs`.
2. **Test Tầng 4 (Graceful Degradation — không HTTP 500):** Tắt tạm container Ollama:
   ```powershell
   docker stop edusense-ollama
   ```
   Gửi lại câu hỏi RAG Chat / nộp bài tự luận / tóm tắt → hệ thống trả **HTTP 200/202** thân thiện (RAG trả đoạn trích tài liệu gốc từ Vector DB; chấm bài giữ điểm trắc nghiệm/câu ngắn và gắn `pending_regrade` cho tự luận).
3. Bật lại Ollama sau khi test xong:
   ```powershell
   docker start edusense-ollama
   ```

---

## 5. Xử lý lỗi thường gặp

| Triệu chứng / Lỗi | Nguyên nhân | Cách khắc phục |
| :--- | :--- | :--- |
| `unknown flag: --profile` | Đặt `--profile ollama` sau từ khóa `up` | Chạy đúng thứ tự: `docker compose --profile ollama up -d --build` |
| Backend báo không kết nối được Ollama | `.env` vẫn để `OLLAMA_BASE_URL=http://host.docker.internal:11434` hoặc `OLLAMA_ENABLED=false` | Đổi thành `OLLAMA_BASE_URL=http://ollama:11434`, `OLLAMA_ENABLED=true`, rồi chạy `docker compose --profile ollama up -d backend worker` |
| Ollama báo `model 'qwen2.5:3b' not found` (HTTP 404) | Chưa tải model vào container | Chạy `docker exec -it edusense-ollama ollama pull qwen2.5:3b` |
| Trả lời chậm hoặc timeout | Máy chạy CPU yếu hoặc prompt quá dài | Giữ `OLLAMA_MODEL=qwen2.5:3b`, `OLLAMA_MAX_CONCURRENCY=1` hoặc `2`, `OLLAMA_TIMEOUT_SECONDS=90` |
| Trùng cổng `11434` khi `up` | Phần mềm Ollama trên Windows host đang chạy sẵn chiếm cổng `11434` | Tắt app Ollama trên Windows (tray icon → Quit), hoặc thêm `OLLAMA_PORT=11435` trong `.env` |
