from fastapi.testclient import TestClient


def test_coding_problem_generation_and_sandbox_execution(client: TestClient, registered_user):
    headers = registered_user["headers"]

    prob_resp = client.post(
        "/api/coding/problem",
        headers=headers,
        params={"language": "python", "difficulty": "Easy", "job_role": "Python Developer"},
    )
    assert prob_resp.status_code == 201, prob_resp.text
    problem = prob_resp.json()
    problem_id = problem["id"]

    # Submit the valid starter solution
    submit_ok = client.post(
        "/api/coding/submit",
        headers=headers,
        json={
            "problem_id": problem_id,
            "language": "python",
            "source_code": problem["starter_code"],
        },
    )
    assert submit_ok.status_code == 200, submit_ok.text
    res_ok = submit_ok.json()
    assert res_ok["all_passed"] is True
    assert res_ok["passed_cases"] == res_ok["total_cases"]
    assert res_ok["ai_feedback"]["time_complexity"]

    # Submit an incorrect solution
    submit_bad = client.post(
        "/api/coding/submit",
        headers=headers,
        json={
            "problem_id": problem_id,
            "language": "python",
            "source_code": "print('999 999')\n",
        },
    )
    assert submit_bad.status_code == 200
    assert submit_bad.json()["all_passed"] is False
