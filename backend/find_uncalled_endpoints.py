import json
import re
from pathlib import Path

# Load swagger.json
with open("docs/swagger.json", "r", encoding="utf-8") as f:
    spec = json.load(f)

be_endpoints = {}
for path, methods in spec.get("paths", {}).items():
    for method, op in methods.items():
        if method.lower() in ("get", "post", "put", "patch", "delete"):
            be_endpoints[(method.upper(), path)] = {
                "operationId": op.get("operationId", ""),
                "summary": op.get("summary", ""),
                "description": op.get("description", ""),
            }

# Read all features files (.tsx, .ts)
features_code = ""
for f in Path("frontend/src/features").glob("**/*"):
    if f.is_file() and not f.name.endswith(".test.ts"):
        features_code += "\n" + f.read_text(encoding="utf-8")

for f in Path("frontend/src/components").glob("**/*"):
    if f.is_file() and not f.name.endswith(".test.ts"):
        features_code += "\n" + f.read_text(encoding="utf-8")

# Also read stores/
for f in Path("frontend/src/stores").glob("**/*"):
    if f.is_file():
        features_code += "\n" + f.read_text(encoding="utf-8")

# Parse each function in frontend/src/api/*.ts, find its exported name and endpoint
api_exports = {}
for ts in Path("frontend/src/api").glob("*.ts"):
    if ts.name.endswith(".test.ts") or ts.name in ("httpClient.ts", "tokenStorage.ts", "index.ts"):
        continue
    c = ts.read_text(encoding="utf-8")
    for m in re.finditer(r"""export\s+async\s+function\s+([a-zA-Z0-9_]+)\s*\([^)]*\)[^{]*\{[\s\S]*?request(?:Data|DataWithMeta|Envelope)\s*(?:<[^>]*>)?\s*\(\s*[`"']([^`"'\s\?]+)['"`](?:,\s*\{[\s\S]*?method:\s*['"](GET|POST|PUT|PATCH|DELETE)['"])?""", c):
        fn_name = m.group(1)
        url = m.group(2)
        method = (m.group(3) or "GET").upper()
        api_exports[fn_name] = (method, url, ts.name)

print(f"Total exported API functions: {len(api_exports)}")

# Check which API functions are NOT used in features/components/stores
unused_fns = []
for fn, (meth, url, file) in api_exports.items():
    # Search for fn_name as identifier in features_code
    if not re.search(r"\b" + fn + r"\b", features_code):
        unused_fns.append((fn, meth, url, file))

print(f"\nUnused API functions in UI: {len(unused_fns)}")
for fn, meth, url, file in sorted(unused_fns):
    print(f"- {fn} [{meth} {url}] (in {file})")
