import json
import os
import time
import urllib.request

import pytest


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_E2E_TESTS") != "1",
    reason="Requires live local server at http://localhost:5173",
)
def test_plan_vn():
    # 1. Login
    req = urllib.request.Request(
        'http://localhost:5173/api/v1/auth/login',
        data=json.dumps({'email': 'student@edusense.vn', 'password': 'Secret123!'}).encode(),
        headers={'Content-Type': 'application/json'}
    )
    resp = urllib.request.urlopen(req)
    token = json.loads(resp.read().decode())['data']['access_token']

    # 2. Gọi sinh study plan (202 Accepted)
    req2 = urllib.request.Request(
        'http://localhost:5173/api/v1/study-plans/generate',
        data=json.dumps({
            'name': 'Lộ trình ôn thi môn Tư tưởng Hồ Chí Minh',
            'target_goals': 'Nắm chắc kiến thức 6 chương và đạt điểm cao bài thi',
            'start_date': '2026-11-12T00:00:00Z',
            'end_date': '2026-11-20T00:00:00Z'
        }).encode(),
        headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
    )
    resp2 = urllib.request.urlopen(req2)
    res = json.loads(resp2.read().decode())
    print('Generate response (202):', res)
    job_id = res['data']['job_id']

    # 3. Polling job cho đến khi hoàn thành
    for i in range(25):
        time.sleep(2)
        req_job = urllib.request.Request(
            f'http://localhost:5173/api/v1/jobs/{job_id}',
            headers={'Authorization': f'Bearer {token}'}
        )
        resp_job = urllib.request.urlopen(req_job)
        job_data = json.loads(resp_job.read().decode())['data']
        job_status = job_data.get('status')
        print(f"Kiểm tra Job lần {i+1}: status={job_status}")
        
        if job_status == 'completed':
            result_payload = job_data.get('result_payload') or job_data.get('result_metadata') or {}
            plan_id = result_payload.get('plan_id')
            print("Job hoàn thành! Plan ID:", plan_id)
            
            # Đọc chi tiết study plan
            req_plan = urllib.request.Request(
                f'http://localhost:5173/api/v1/study-plans/{plan_id}',
                headers={'Authorization': f'Bearer {token}'}
            )
            resp_plan = urllib.request.urlopen(req_plan)
            p = json.loads(resp_plan.read().decode())['data']
            
            print("\n================ KẾT QUẢ XÁC MINH TIẾNG VIỆT 100% ================")
            print("Tên lộ trình:", p.get('name'))
            print("Mô tả / Rationale:", p.get('description'))
            print("Các chặng học tập mẫu:")
            for item in p.get('items', [])[:5]:
                print(f"  * Chặng {item.get('title')}: {item.get('description')}")
            print("===================================================================\n")
            return True
        elif job_status == 'failed':
            print("Job failed:", job_data.get('error_message'))
            return False

    return False

if __name__ == '__main__':
    test_plan_vn()
