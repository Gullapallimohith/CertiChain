from sqlalchemy import text


def test_database_connection_and_health_endpoint(client, db_session):
    val = db_session.execute(text("SELECT 1")).scalar_one()
    assert val == 1

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"
    assert health.json()["database"] == "connected"


def test_invalid_request_validation(client):
    # Weak password rejected
    weak_pw = client.post(
        "/api/auth/register",
        json={
            "full_name": "Weak Pass User",
            "email": "weak@student.edu",
            "password": "short",
            "role": "STUDENT",
        },
    )
    assert weak_pw.status_code == 422

    # Self-registration as SUPER_ADMIN rejected
    admin_reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Fake Admin",
            "email": "fakeadmin@certichain.org",
            "password": "Password123",
            "role": "SUPER_ADMIN",
        },
    )
    assert admin_reg.status_code == 422

    # Institution registration without disclaimer acceptance rejected
    no_disclaimer = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": "No Disclaimer College",
            "institution_code": "NDC",
            "registration_number": "REG-NDC-01",
            "institution_type": "College",
            "official_domain": "ndc.edu",
            "rep_full_name": "Rep Name",
            "rep_designation": "Dean",
            "rep_email": "rep@ndc.edu",
            "rep_phone": "+91 9876543210",
            "password": "Password123",
            "accreditation_disclaimer_accepted": False,
        },
    )
    assert no_disclaimer.status_code == 422
