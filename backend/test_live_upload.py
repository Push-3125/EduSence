import asyncio
from app.core.database import async_session_factory
from app.core.security import create_access_token
from app.repositories.user_repo import User
from sqlalchemy import select
import urllib.request
import json
import time

async def main():
    async with async_session_factory() as session:
        result = await session.execute(select(User).limit(1))
        user = result.scalar_one_or_none()
        token = create_access_token(subject=str(user.id), extra_claims={"email": user.email})

    boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
    filename = "sample_avl_slides.pptx"

    with open("/tmp/sample_avl_slides.pptx", "rb") as f:
        file_bytes = f.read()

    body = bytearray()
    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="title"\r\n\r\nBài giảng Cây AVL Slide Mẫu\r\n'.encode("utf-8"))
    body.extend(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: application/vnd.openxmlformats-officedocument.presentationml.presentation\r\n\r\n'.encode("utf-8"))
    body.extend(file_bytes)
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request("http://localhost:8000/api/v1/documents/upload", data=body)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")

    try:
        with urllib.request.urlopen(req) as resp:
            res_data = json.loads(resp.read().decode("utf-8"))
            print("UPLOAD SUCCESS:", res_data["data"]["title"], "ID:", res_data["data"]["id"])
            doc_id = res_data["data"]["id"]
    except Exception as e:
        if hasattr(e, "read"):
            print("UPLOAD FAILED:", e.read().decode("utf-8"))
        else:
            print("UPLOAD ERROR:", e)
        return

    print(f"Polling document status for doc_id={doc_id}...")
    for i in range(20):
        time.sleep(2)
        get_req = urllib.request.Request(f"http://localhost:8000/api/v1/documents/{doc_id}")
        get_req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(get_req) as g_resp:
            g_data = json.loads(g_resp.read().decode("utf-8"))["data"]
            status = g_data["status"]
            total = g_data["total_chunks"]
            processed = g_data["chunks_processed"]
            page_count = g_data["page_count"]
            print(f"[{i+1}] Status: {status}, page_count: {page_count}, chunks: {processed}/{total}")
            if status in ("embedded", "failed"):
                if status == "embedded":
                    print("PPTX DOCUMENT INGESTED AND EMBEDDED SUCCESSFULLY!")
                else:
                    print("PROCESSING FAILED:", g_data.get("processing_error_code"))
                break

if __name__ == "__main__":
    asyncio.run(main())
