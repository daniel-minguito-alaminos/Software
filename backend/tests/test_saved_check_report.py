import pytest

from test_member_permissions import sign_in, team  # noqa: F401 - shared organisation fixture


@pytest.mark.parametrize("role, expected", [
    ("review_user", 200), ("org_admin", 200), ("request_user", 403),
    ("super_admin", 403), ("outsider", 404), (None, 401),
])
def test_saved_report_uses_the_same_access_rules_as_details(client, team, role, expected):
    if role:
        sign_in(client, team[role])
    check_id = team["own_check"].id
    response = client.get(f"/partner-checks/{check_id}/report?language=de")

    assert response.status_code == expected
    if expected == 200:
        assert response.content.startswith(b"%PDF-")
        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"] == f'attachment; filename="partner-check-{check_id}.pdf"'
        assert response.headers["cache-control"] == "private, no-store"
