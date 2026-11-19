import requests
import time

base_url = "http://localhost:8000"
auth_res = requests.post(f"{base_url}/api/v1/auth/login", json={"email": "student@edusense.vn", "password": "Secret123!"})
token = auth_res.json()["data"]["access_token"]
headers = {"Authorization": f"Bearer {token}"}

print("1. Gửi request sinh lộ trình AI bất đồng bộ...")
t0 = time.time()
gen_res = requests.post(f"{base_url}/api/v1/study-plans/generate", json={
    "name": "Lộ trình ôn thi Tư tưởng Hồ Chí Minh - Full Verify",
    "start_date": "2026-11-12",
    "end_date": "2026-11-20",
    "target_goals": "Nắm chắc 6 chương cốt lõi"
}, headers=headers)
elapsed = time.time() - t0
print(f"Status: {gen_res.status_code} trong {elapsed:.2f}s")
assert gen_res.status_code == 202, f"Expected 202, got {gen_res.status_code}"
data = gen_res.json()["data"]
job_id = data["job_id"]
print(f"Job ID: {job_id}")

print("2. Bắt đầu polling job status qua GET /api/v1/jobs/{job_id}...")
for i in range(50):
    time.sleep(2)
    job_res = requests.get(f"{base_url}/api/v1/jobs/{job_id}", headers=headers)
    jdata = job_res.json()["data"]
    status = jdata["status"]
    progress = jdata.get("progress_percent", 0)
    print(f"[{i+1}] Job status: {status} ({progress}%)")
    if status in ("completed", "succeeded"):
        print("SUCCESS! Kế hoạch đã hoàn thành 100%!")
        payload = jdata.get("result_payload", {})
        print("Result Payload:", payload)
        plan_id = payload.get("plan_id")
        plan_res = requests.get(f"{base_url}/api/v1/study-plans/{plan_id}", headers=headers)
        plan_data = plan_res.json()["data"]
        items = plan_data.get("items", [])
        print(f"Verified Plan in DB: id={plan_data.get('id')}, name={plan_data.get('name')}, items_count={len(items)}")
        for idx, it in enumerate(items[:3]):
            print(f"  - Chặng {idx+1}: {it.get('title')} ({it.get('duration_minutes')} phút)")
        break
    elif status == "failed":
        print("FAILED:", jdata.get("error_message"))
        raise RuntimeError(f"Job failed: {jdata.get('error_message')}")
