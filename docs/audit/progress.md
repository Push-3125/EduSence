# EduSense Audit Fix Progress (Chế độ liền mạch)

| ID | Trạng thái | Commit | Ghi chú ngắn |
|---|---|---|---|
| P0.1 | ĐÃ SỬA | 8cc316c | Snapshot uncommitted changes (`chore: snapshot before audit fixes`), xác nhận workspace `D:\LENOVO\Documents\Capstone 1\EduSence`, tạo branch `fix/audit-phase-1` |
| P0.2 | ĐÃ SỬA | 8cc316c | Gắn tag quay lui `pre-audit-fixes` tại `8cc316c` |
| P0.4 | ĐÃ SỬA | 8cc316c | Python 3.14.2, FastAPI 0.162.0, SQLAlchemy 2.0.54, Alembic 1.20.1, pydantic 2.13.5, pydantic-settings 2.15.0, Celery 5.6.3, httpx 0.28.1, onnxruntime 1.30.0; pgvector=0.8.7; `Settings.model_config`: `extra='ignore'`, `env_file=('.env', '../.env', 'backend/.env')` |
| P0.5 | ĐÃ SỬA | 8cc316c | `DATABASE_URL` trỏ `localhost:5432/edusense_db` (local); `alembic_version` = `0021_add_doc_embedding_meta` (= head) |
| P0.3 | ĐÃ SỬA | pending | Baseline full suite: `1143 passed, 2 failed, 11 skipped` (2 fail sẵn: `tests/test_export_pdf_and_docx.py`), lưu tại `docs/audit/baseline.txt` |
