from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.config import PLACEHOLDER_SECRETS, Settings, settings
from app.core.database import SessionLocal
from app.models import AuditLog, EmailLog, User
from app.models.enums import AdjustmentKind, EmailStatus, PaymentStatus
from app.routers.auth import login_limiter
from app.services import notification_service as ns
from app.utils.exporters import to_pdf
from app.utils.payslip_pdf import render_payslip
from tests.conftest import API, EMP_PASSWORD, login

COOKIE = settings.REFRESH_COOKIE_NAME


def sign_in(client, email):
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": email, "password": EMP_PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}, r.cookies.get(COOKIE)


def refresh(client, token):
    client.cookies.clear()
    client.cookies.set(COOKIE, token, path=f"{API}/auth")
    return client.post(f"{API}/auth/refresh")


@pytest.mark.parametrize("secret", sorted(PLACEHOLDER_SECRETS))
def test_public_jwt_secret_is_never_used(secret):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, ENVIRONMENT="production", JWT_SECRET_KEY=secret)
    dev = Settings(_env_file=None, ENVIRONMENT="development", JWT_SECRET_KEY=secret)
    assert dev.JWT_SECRET_KEY not in PLACEHOLDER_SECRETS and len(dev.JWT_SECRET_KEY) >= 32


def test_forced_password_change_is_enforced_by_api(client, make_employee):
    emp, headers = make_employee()
    with SessionLocal() as db:
        db.get(User, emp["user_id"]).must_change_password = True
        db.commit()
    for path in ("/me/profile", "/notifications", "/departments", "/payroll/payslips/me"):
        r = client.get(f"{API}{path}", headers=headers)
        assert r.status_code == 403 and r.json()["error"]["code"] == "password_change_required"
    assert client.get(f"{API}/auth/me", headers=headers).status_code == 200
    r = client.post(f"{API}/auth/change-password", headers=headers,
                    json={"current_password": EMP_PASSWORD, "new_password": "Better-Pass9"})
    assert r.status_code == 200
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/me/profile", headers=new).status_code == 200


def test_logout_ends_other_devices_without_a_theft_alarm(client, make_employee):
    emp, _ = make_employee()
    _, other = sign_in(client, emp["email"])
    headers, _ = sign_in(client, emp["email"])
    assert client.post(f"{API}/auth/logout", headers=headers).status_code == 200
    fresh, _ = sign_in(client, emp["email"])
    r = refresh(client, other)
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_refresh_token"
    # the stale device must not kick out the new session
    assert client.get(f"{API}/auth/me", headers=fresh).status_code == 200


def test_x_forwarded_for_cannot_spoof_audit_ip(client):
    client.post(f"{API}/auth/login", json={"email": "spoof@example.com", "password": "x"},
                headers={"X-Forwarded-For": "6.6.6.6"})
    with SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.ip_address == "6.6.6.6").count() == 0


def test_failed_logins_are_rate_limited_per_ip(client):
    body = {"email": "nobody@example.com", "password": "x"}
    codes = [client.post(f"{API}/auth/login", json=body, headers={"X-Forwarded-For": f"1.1.1.{i}"}).status_code
             for i in range(settings.LOGIN_RATE_LIMIT + 1)]
    assert set(codes[:-1]) == {401} and codes[-1] == 429
    r = client.post(f"{API}/auth/login", json=body)
    assert int(r.headers["Retry-After"]) > 0


def test_successful_logins_are_not_rate_limited(client, make_employee, monkeypatch):
    emp, _ = make_employee()
    monkeypatch.setattr(login_limiter, "limit", 2)
    for _ in range(4):
        login(client, emp["email"], EMP_PASSWORD)


def test_reset_requests_are_rate_limited(client):
    codes = [client.post(f"{API}/auth/forgot-password", json={"email": "n@example.com"}).status_code
             for _ in range(settings.RESET_RATE_LIMIT + 1)]
    assert codes[-1] == 429 and codes[-2] == 200


NASTY = "R <b&D"


def test_pdf_report_escapes_markup():
    report = {"title": NASTY, "columns": [{"key": "a", "label": NASTY}], "rows": [{"a": NASTY}],
              "totals": {"a": NASTY}, "filters": {"x": NASTY}}
    assert to_pdf(report, NASTY).startswith(b"%PDF")


def test_payslip_pdf_escapes_markup():
    class Slip(SimpleNamespace):
        def __getattr__(self, _):
            return 0

    slip = Slip(employee_code=NASTY, employee_name=NASTY, department_name=NASTY, designation_title=NASTY,
                bank_name=NASTY, bank_account_masked=NASTY, pan_number=NASTY, date_of_joining=date(2024, 1, 1),
                payroll_run=SimpleNamespace(year=2026, month=1), payment_status=PaymentStatus.PENDING,
                adjustments=[SimpleNamespace(kind=AdjustmentKind.EARNING, label=NASTY, amount=5)])
    assert render_payslip(slip, {"name": NASTY, "address": NASTY}).startswith(b"%PDF")


def test_resending_a_reset_email_issues_a_working_link(client, admin_headers, make_employee, monkeypatch):
    emp, _ = make_employee()
    client.post(f"{API}/auth/forgot-password", json={"email": emp["email"]})
    with SessionLocal() as db:
        log_id = db.query(EmailLog).filter_by(recipient=emp["email"], template_code="password_reset").one().id
    seen = {}
    original = ns.resend

    def spy(db, entry, link=None):
        seen["link"] = link
        return original(db, entry, link)

    monkeypatch.setattr(ns, "resend", spy)
    assert client.post(f"{API}/email-logs/{log_id}/resend", headers=admin_headers).status_code == 200
    token = seen["link"].split("token=")[1]
    r = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "Brand-New1"})
    assert r.status_code == 200
    with SessionLocal() as db:
        assert "token=" not in db.get(EmailLog, log_id).body_html


def test_queued_emails_survive_a_restart_and_send_once(client, monkeypatch):
    with SessionLocal() as db:
        rows = [EmailLog(template_code="t", recipient="q@example.com", subject="s", body_html=b,
                         status=EmailStatus.QUEUED) for b in ("hello", f"go to {ns.REDACTED}")]
        db.add_all(rows)
        db.commit()
        plain, secret = rows[0].id, rows[1].id
    sent = []
    monkeypatch.setattr(ns, "_smtp_send", lambda *a: sent.append(a))
    ns.recover_queued()
    item = ns._queue.get_nowait()
    assert item[0] == plain and ns._queue.empty()
    ns._deliver(item)
    ns._deliver(item)  # a second worker holding the same item must not send again
    assert len(sent) == 1
    with SessionLocal() as db:
        assert db.get(EmailLog, plain).status == EmailStatus.SENT
        assert db.get(EmailLog, secret).status == EmailStatus.FAILED
