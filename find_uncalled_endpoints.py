import json
import re
from pathlib import Path

def analyze_endpoints():
    swagger_path = Path("docs/swagger.json")
    with open(swagger_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    all_endpoints = []
    for path, path_item in spec.get("paths", {}).items():
        for method in ("get", "post", "put", "patch", "delete"):
            if method in path_item:
                op = path_item[method]
                summary = op.get("summary", "")
                all_endpoints.append((method.upper(), path, summary))

    # Read all frontend code
    frontend_dir = Path("frontend/src")
    fe_files = list(frontend_dir.rglob("*.ts")) + list(frontend_dir.rglob("*.tsx"))
    
    code_corpus = ""
    for fe_file in fe_files:
        code_corpus += fe_file.read_text(encoding="utf-8") + "\n"

    uncalled = []
    called = []

    for method, path, summary in all_endpoints:
        # Match URL pattern in frontend
        # E.g. /api/v1/auth/register or /auth/register or /api/v1/practice/attempts/{attempt_id}/regrade
        # Replace {param} with regex for interpolation or parameter
        norm_path = re.sub(r'\{[^}]+\}', r'[^/]+', path)
        pattern = re.compile(rf'(\'|"|`)({re.escape(norm_path).replace(r"\[\^/\]\+", r"[^/]+")}|\b{norm_path}\b)', re.IGNORECASE)
        
        # Simple subpath check: e.g. path is /api/v1/courses/{course_id}/documents
        # In frontend it might be `/api/v1/courses/${courseId}/documents` or `/courses/${courseId}/documents`
        parts = [p for p in path.split("/") if p and not p.startswith("{")]
        
        # Find exact matches in API files
        found = False
        for fe_file in fe_files:
            content = fe_file.read_text(encoding="utf-8")
            # Check if all constant parts of path are in the file close together
            if len(parts) >= 2:
                last_two = parts[-2:]
                if all(part in content for part in last_two):
                    found = True
                    break
            elif len(parts) == 1:
                if parts[0] in content:
                    found = True
                    break

        if found:
            called.append((method, path, summary))
        else:
            uncalled.append((method, path, summary))

    print(f"Total endpoints in swagger.json: {len(all_endpoints)}")
    print(f"Called endpoints: {len(called)}")
    print(f"Uncalled endpoints: {len(uncalled)}")
    print("\nUncalled Endpoints:")
    for m, p, s in uncalled:
        print(f"  - {m} {p}: {s}")

if __name__ == "__main__":
    analyze_endpoints()
