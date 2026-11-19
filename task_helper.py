import re
from pathlib import Path

def find_unused_apis():
    api_dir = Path("frontend/src/api")
    features_dir = Path("frontend/src/features")
    components_dir = Path("frontend/src/components")
    
    # Read all UI code
    ui_code = ""
    for f in list(features_dir.rglob("*.tsx")) + list(features_dir.rglob("*.ts")) + list(components_dir.rglob("*.tsx")) + list(components_dir.rglob("*.ts")):
        if not f.name.endswith(".test.ts"):
            ui_code += f.read_text(encoding="utf-8") + "\n"

    # For each exported function in frontend/src/api/*.ts
    for api_file in api_dir.glob("*.ts"):
        if api_file.name.endswith(".test.ts") or api_file.name == "index.ts":
            continue
        text = api_file.read_text(encoding="utf-8")
        # find exported functions: export async function funcName
        funcs = re.findall(r"export\s+(?:async\s+)?function\s+([a-zA-Z0-9_]+)", text)
        for fn in funcs:
            # Check if fn is called or referenced in ui_code
            # Also check if it's called via namespace like adminApi.fn
            pattern = re.compile(rf"\b{fn}\b")
            matches = pattern.findall(ui_code)
            if not matches:
                # Find endpoint URL associated with this function
                # Extract URL from function body
                fn_body_match = re.search(rf"function\s+{fn}\b[^{{]+\{{(.*?)\n\}}", text, re.DOTALL)
                url = "Unknown"
                method = "GET"
                if fn_body_match:
                    body = fn_body_match.group(1)
                    url_m = re.search(r"['\"`](/(?:api/v1|health)[^'\"`]*)['\"`]", body)
                    if url_m: url = url_m.group(1)
                    method_m = re.search(r"method:\s*['\"`]([A-Z]+)['\"`]", body)
                    if method_m: method = method_m.group(1)
                print(f"API function {fn} in {api_file.name} is NOT used in UI components! -> [{method}] {url}")

if __name__ == "__main__":
    find_unused_apis()
