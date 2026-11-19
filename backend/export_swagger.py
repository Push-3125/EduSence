import json
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.main import app

spec = app.openapi()

docs_dir = backend_dir.parent / "docs"
docs_dir.mkdir(parents=True, exist_ok=True)

openapi_path = docs_dir / "openapi.json"
swagger_path = docs_dir / "swagger.json"

with open(openapi_path, "w", encoding="utf-8") as f:
    json.dump(spec, f, indent=2, ensure_ascii=False)

with open(swagger_path, "w", encoding="utf-8") as f:
    json.dump(spec, f, indent=2, ensure_ascii=False)

print(f"Successfully exported OpenAPI to {openapi_path} and {swagger_path}")
