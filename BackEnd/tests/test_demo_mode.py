"""DEMO_MODE: the public demo stays usable for the next visitor whatever the previous one did."""

import pytest

from app import seed
from app.core.config import settings
from app.core.demo import DEMO_LOGIN_EMAILS
from tests.conftest import API, EMP_PASSWORD

PDF = b"%PDF-1.4\n%test document\n"


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", True)


def _refused(r):
    assert r.status_code == 403, r.text
    assert r.json()["error"]["code"] == "demo_mode"


def test_demo_logins_match_the_seed():
    assert {seed.ADMIN_EMAIL, seed.HR_EMAIL, "rahul.verma@example.com"} == DEMO_LOGIN_EMAILS
    assert any(p[2] == "rahul.verma" for p in seed.PEOPLE)


def test_passwords_cannot_be_changed_or_reset(client, make_employee, admin_headers, demo):
    emp, headers = make_employee()
    _refused(client.post(f"{API}/auth/change-password", headers=headers,
                         json={"current_password": EMP_PASSWORD, "new_password": "Better-Pass9"}))
    _refused(client.post(f"{API}/auth/forgot-password", json={"email": emp["email"]}))
    _refused(client.post(f"{API}/auth/reset-password", json={"token": "x" * 40, "new_password": "Better-Pass9"}))
    _refused(client.post(f"{API}/employees/{emp['id']}/send-password-reset", headers=admin_headers))
    # the old password still works
    r = client.post(f"{API}/auth/login", json={"email": emp["email"], "password": EMP_PASSWORD})
    assert r.status_code == 200


def test_admin_configuration_is_read_only(client, admin_headers, make_employee, demo):
    emp, _ = make_employee()
    _refused(client.post(f"{API}/roles", headers=admin_headers, json={"name": "Hijacked", "permissions": []}))
    _refused(client.put(f"{API}/users/{emp['user_id']}/role", headers=admin_headers, json={"role_id": 1}))
    _refused(client.put(f"{API}/settings", headers=admin_headers, json={"values": {"company_name": "Defaced"}}))
    template = client.get(f"{API}/email-templates", headers=admin_headers).json()[0]
    _refused(client.put(f"{API}/email-templates/{template['id']}", headers=admin_headers,
                        json={"subject": "Defaced", "body_html": "<p>Defaced body</p>"}))
    # reading still works
    assert client.get(f"{API}/roles", headers=admin_headers).status_code == 200


def test_uploads_are_disabled(client, admin_headers, make_employee, demo):
    emp, emp_h = make_employee()
    file = {"file": ("id.pdf", PDF, "application/pdf")}
    _refused(client.post(f"{API}/employees/{emp['id']}/documents", headers=admin_headers,
                         data={"document_type": "ID Proof"}, files=file))
    _refused(client.post(f"{API}/me/documents", headers=emp_h, data={"document_type": "ID Proof"}, files=file))


def test_demo_logins_cannot_be_deactivated_or_renamed(client, admin_headers, make_employee, demo):
    demo_emp, _ = make_employee(email="hr@example.com")
    other, _ = make_employee()
    _refused(client.post(f"{API}/employees/{demo_emp['id']}/deactivate", headers=admin_headers, json={"reason": "Prank"}))
    upd = {k: demo_emp[k] for k in ["first_name", "last_name", "date_of_joining"]}
    _refused(client.put(f"{API}/employees/{demo_emp['id']}", headers=admin_headers, json=upd | {"email": "x@example.com"}))
    # other edits, and other employees, are still fine
    ok = client.put(f"{API}/employees/{demo_emp['id']}", headers=admin_headers,
                    json=upd | {"email": demo_emp["email"], "phone": "+91 9876543210"})
    assert ok.status_code == 200, ok.text
    r = client.post(f"{API}/employees/{other['id']}/deactivate", headers=admin_headers, json={"reason": "Resigned"})
    assert r.status_code == 200, r.text


def test_shared_accounts_cannot_be_locked(client, make_employee, demo):
    emp, _ = make_employee()
    for _ in range(settings.MAX_FAILED_LOGINS + 2):
        r = client.post(f"{API}/auth/login", json={"email": emp["email"], "password": "Wrong-pass1"})
        assert r.json()["error"]["code"] == "invalid_credentials"
    r = client.post(f"{API}/auth/login", json={"email": emp["email"], "password": EMP_PASSWORD})
    assert r.status_code == 200, r.text


def test_no_real_email_in_demo(monkeypatch, demo):
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    assert settings.smtp_enabled is False


def test_everything_allowed_when_demo_mode_is_off(client, make_employee):
    assert settings.DEMO_MODE is False
    emp, headers = make_employee()
    r = client.post(f"{API}/auth/change-password", headers=headers,
                    json={"current_password": EMP_PASSWORD, "new_password": "Better-Pass9"})
    assert r.status_code == 200
