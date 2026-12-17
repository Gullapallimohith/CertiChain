from tests.conftest import auth_headers, login_and_get_token


def _register_institution(client, code: str, email: str, reg_no: str, name: str):
    resp = client.post(
        "/api/auth/register-institution",
        json={
            "institution_name": name,
            "institution_code": code,
            "registration_number": reg_no,
            "institution_type": "University",
            "country": "India",
            "official_domain": f"{code.lower()}.edu",
            "rep_full_name": f"Registrar {code}",
            "rep_designation": "Registrar",
            "rep_email": email,
            "rep_phone": "+91 9876543210",
            "password": "Password123",
            "accreditation_disclaimer_accepted": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_role_based_access_restrictions(client, super_admin_user):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Student One",
            "email": "student1@edu.in",
            "password": "Password123",
            "role": "STUDENT",
        },
    )
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Employer One",
            "email": "employer1@corp.com",
            "password": "Password123",
            "role": "EMPLOYER",
        },
    )
    _register_institution(client, "INSTA", "rep@insta.edu", "REG-A-01", "Institute Alpha")

    student_token = login_and_get_token(client, "student1@edu.in", "Password123")
    employer_token = login_and_get_token(client, "employer1@corp.com", "Password123")
    inst_token = login_and_get_token(client, "rep@insta.edu", "Password123")
    admin_token = login_and_get_token(client, super_admin_user.email, "AdminPass123")

    # Non-admins cannot hit admin endpoints
    assert client.get("/api/admin/institutions", headers=auth_headers(student_token)).status_code == 403
    assert client.get("/api/admin/institutions", headers=auth_headers(employer_token)).status_code == 403
    assert client.get("/api/admin/institutions", headers=auth_headers(inst_token)).status_code == 403
    assert client.get("/api/admin/institutions", headers=auth_headers(admin_token)).status_code == 200

    # Employers cannot access private student list or certificates list
    assert client.get("/api/students", headers=auth_headers(employer_token)).status_code == 403
    assert client.get("/api/certificates", headers=auth_headers(employer_token)).status_code == 403

    # Students cannot create students
    assert (
        client.post(
            "/api/students",
            headers=auth_headers(student_token),
            json={
                "registration_number": "S-001",
                "full_name": "Student One",
                "email": "student1@edu.in",
                "department": "CSE",
                "program": "B.Tech",
            },
        ).status_code
        == 403
    )


def test_institution_data_isolation(client):
    inst_a = _register_institution(client, "ALPHA", "rep@alpha.edu", "REG-ALPHA", "Alpha University")
    inst_b = _register_institution(client, "BETA", "rep@beta.edu", "REG-BETA", "Beta University")

    token_a = login_and_get_token(client, "rep@alpha.edu", "Password123")
    token_b = login_and_get_token(client, "rep@beta.edu", "Password123")

    # Institution A creates a student
    create_stu = client.post(
        "/api/students",
        headers=auth_headers(token_a),
        json={
            "registration_number": "ALPHA-001",
            "full_name": "Alice Alpha",
            "email": "alice@alpha.edu",
            "department": "CSE",
            "program": "B.Tech",
        },
    )
    assert create_stu.status_code == 201
    student_a_id = create_stu.json()["id"]

    # Institution B cannot see Institution A's student list or fetch student A by ID
    list_b = client.get("/api/students", headers=auth_headers(token_b))
    assert list_b.status_code == 200
    assert list_b.json() == []

    cross_fetch = client.get(f"/api/students/{student_a_id}", headers=auth_headers(token_b))
    assert cross_fetch.status_code == 403

    # Institution B cannot read Institution A's profile
    cross_inst = client.get(f"/api/institutions/{inst_a['institution_id']}", headers=auth_headers(token_b))
    assert cross_inst.status_code == 403

    # Institution B CAN read its own profile
    own_inst = client.get(f"/api/institutions/{inst_b['institution_id']}", headers=auth_headers(token_b))
    assert own_inst.status_code == 200
