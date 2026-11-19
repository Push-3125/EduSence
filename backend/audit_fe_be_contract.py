import json
import re
from pathlib import Path

# Load swagger.json
swagger_file = Path("docs/swagger.json")
with open(swagger_file, "r", encoding="utf-8") as f:
    spec = json.load(f)

backend_endpoints = set()
for path, methods in spec.get("paths", {}).items():
    for method in methods.keys():
        if method.lower() in ("get", "post", "put", "patch", "delete"):
            backend_endpoints.add((method.upper(), path))

print(f"Total Backend Endpoints in Swagger: {len(backend_endpoints)}")

# Scan frontend API files
api_dir = Path("frontend/src/api")
fe_calls = []

# Regex to match requestData/requestDataWithMeta/requestEnvelope/raw fetch
# e.g.: requestData<...>(`/api/v1/...`, { method: 'POST' })
# or httpClient.request(...)
url_pattern = re.compile(r"""(?:requestData|requestDataWithMeta|requestEnvelope)\s*(?:<[^>]+>)?\s*\(\s*[`"']([^`"']+)['"`]\s*(?:,\s*\{([^}]+)\})?""", re.DOTALL)

for ts_file in api_dir.glob("*.ts"):
    if ts_file.name.endswith(".test.ts"):
        continue
    content = ts_file.read_text(encoding="utf-8")
    
    # Also find template literals with variables e.g. `/api/v1/courses/${course_id}`
    # Replace ${...} with {...} to match swagger format
    matches = re.finditer(r"""(?:requestData|requestDataWithMeta|requestEnvelope)\s*(?:<[^>]*>)?\s*\(\s*[`"']([^`"']+)['"`](?:,\s*\{([^}]+)\})?""", content)
    for m in matches:
        raw_url = m.group(1)
        options = m.group(2) or ""
        
        # Extract method, default to GET
        method = "GET"
        method_match = re.search(r"""method:\s*['"](GET|POST|PUT|PATCH|DELETE)['"]""", options, re.IGNORECASE)
        if method_match:
            method = method_match.group(1).upper()
            
        # Normalize url: replace ${xyz} with {xyz}
        normalized_url = re.sub(r"""\$\{[^}]+\}""", "{param}", raw_url)
        fe_calls.append({
            "file": ts_file.name,
            "raw_url": raw_url,
            "method": method,
            "normalized_url": normalized_url,
        })

print(f"Total Frontend API Calls identified: {len(fe_calls)}")

# Match each frontend call against backend endpoints
matched = []
unmatched = []

def url_matches(fe_norm, be_path):
    # Convert be_path {param_name} to regex
    be_regex = "^" + re.sub(r"\{[^}]+\}", r"[^/]+", be_path) + "$"
    # Convert fe_norm {param} to test against be_path
    fe_test = re.sub(r"\{param\}", "dummy_param", fe_norm)
    # Remove query string if in url
    fe_test = fe_test.split("?")[0]
    return bool(re.match(be_regex, fe_test))

for call in fe_calls:
    found = False
    for be_method, be_path in backend_endpoints:
        if call["method"] == be_method and url_matches(call["normalized_url"], be_path):
            found = True
            matched.append((call, be_method, be_path))
            break
    if not found:
        unmatched.append(call)

print(f"\n--- MATCHED CALLS: {len(matched)} ---")
print(f"--- UNMATCHED CALLS: {len(unmatched)} ---")
if unmatched:
    for u in unmatched:
        print(f"UNMATCHED: [{u['method']}] {u['raw_url']} (in {u['file']})")
else:
    print("ALL FRONTEND API CALLS MATCH BACKEND ENDPOINTS!")
