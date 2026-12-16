import pytest

from models import PartnerCheckReview
from test_member_permissions import sign_in, team  # noqa: F401 - shared organisation fixture


def test_reviewer_can_save_edit_and_clear_review_without_changing_evidence(client, session, team):
    check_id = team["own_check"].id
    sign_in(client, team["review_user"])
    base = f"/partner-checks/{check_id}"
    original = client.get(base).json()
    assert client.get(f"{base}/review").json() == {"internal_reference": None, "note": None, "updated_at": None}

    saved = client.put(f"{base}/review", json={
        "internal_reference": " PROJ-42 ",
        "note": "Verifică licența înainte de semnare.",
    })
    assert saved.status_code == 200
    assert saved.json()["internal_reference"] == "PROJ-42"
    assert saved.json()["note"] == "Verifică licența înainte de semnare."
    assert saved.json()["updated_at"]
    assert client.get(f"{base}/review").json() == saved.json()
    assert client.get(base).json() == original

    sign_in(client, team["org_admin"])
    edited = client.put(f"{base}/review", json={"internal_reference": "PROJ-43", "note": " "})
    assert edited.status_code == 200
    assert edited.json()["internal_reference"] == "PROJ-43"
    assert edited.json()["note"] is None
    row = session.get(PartnerCheckReview, check_id)
    assert row.updated_by_user_id == team["org_admin"].id
    assert client.get(base).json() == original

    assert client.post("/partner-checks/delete", json={"ids": [check_id]}).status_code == 204
    assert session.get(PartnerCheckReview, check_id) is None
    assert client.get(f"{base}/review").status_code == 404


@pytest.mark.parametrize("role, expected", [
    ("request_user", 403), ("super_admin", 403), ("outsider", 404), (None, 401),
])
def test_review_data_is_protected(client, team, role, expected):
    if role:
        sign_in(client, team[role])
    path = f"/partner-checks/{team['own_check'].id}/review"
    assert client.get(path).status_code == expected
    assert client.put(path, json={"internal_reference": "PROJECT", "note": "Cannot write."}).status_code == expected


def test_reviews_enforce_length_and_reject_evidence_fields(client, session, team):
    sign_in(client, team["review_user"])
    check_id = team["own_check"].id
    path = f"/partner-checks/{check_id}/review"
    assert client.put(path, json={"note": "x" * 2001}).status_code == 422
    assert client.put(path, json={"internal_reference": "x" * 121}).status_code == 422
    assert client.put(path, json={"overall_result": "no_findings"}).status_code == 422
    assert session.get(PartnerCheckReview, check_id) is None
