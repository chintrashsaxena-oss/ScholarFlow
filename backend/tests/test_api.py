"""End-to-end API tests for ScholarFlow workflow, RBAC, documents, and reporting."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("db") / "test_scholarflow.db"
    upload_dir = tmp_path_factory.mktemp("uploads")
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["UPLOAD_DIR"] = str(upload_dir)

    from app.main import app  # noqa: E402

    with TestClient(app) as test_client:
        yield test_client


def _login(client: TestClient, email: str, password: str = "demo1234") -> str:
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_health_and_seeded_schemes(client: TestClient):
    from app.config import _normalize_database_url

    assert (
        _normalize_database_url("postgres://user:pw@host/db")
        == "postgresql+psycopg://user:pw@host/db"
    )
    assert (
        _normalize_database_url("postgresql://user:pw@host/db")
        == "postgresql+psycopg://user:pw@host/db"
    )
    assert _normalize_database_url("sqlite:///./scholarflow.db") == "sqlite:///./scholarflow.db"

    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    schemes = client.get("/api/schemes")
    assert schemes.status_code == 200
    assert len(schemes.json()) >= 4


def test_full_scholarship_lifecycle_and_rbac(client: TestClient):
    # 1. Register new student
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "newstudent@scholarflow.in",
            "full_name": "Karan Patel",
            "password": "pass1234",
            "institution": "SR Group of Institutions",
            "department": "Computer Science",
        },
    )
    assert reg.status_code == 201, reg.text
    student_token = reg.json()["access_token"]
    s_headers = {"Authorization": f"Bearer {student_token}"}

    # 2. Save reusable profile
    prof = client.put(
        "/api/profile",
        headers=s_headers,
        json={
            "roll_number": "2201450100099",
            "phone": "9988776655",
            "institution": "SR Group of Institutions",
            "course": "B.Tech CSE",
            "semester": "7",
            "category": "General",
            "annual_income": 200000,
            "academic_percentage": 86.0,
            "bank_account_last4": "1122",
            "bank_ifsc": "SBIN0001245",
            "id_document_ref": "ID-99",
        },
    )
    assert prof.status_code == 200

    # 3. Student cannot create scheme (RBAC)
    forbidden = client.post(
        "/api/schemes",
        headers=s_headers,
        json={
            "code": "HACK-01",
            "title": "Unauthorized",
            "provider_name": "X",
            "description": "X",
            "award_amount": 1000,
            "deadline": "2027-01-01",
        },
    )
    assert forbidden.status_code == 403

    # 4. Submit application to scheme 1
    app_res = client.post(
        "/api/applications",
        headers=s_headers,
        json={"scheme_id": 1, "statement_of_purpose": "Tuition fee support request."},
    )
    assert app_res.status_code == 201, app_res.text
    app_data = app_res.json()
    app_id = app_data["id"]
    assert app_data["status"] == "submitted"
    assert app_data["has_duplicate_flag"] is False

    # 5. Upload document & verify download
    up_res = client.post(
        f"/api/applications/{app_id}/documents",
        headers=s_headers,
        data={"doc_type": "Income Certificate"},
        files={"file": ("income.pdf", b"%PDF-1.4 sample content", "application/pdf")},
    )
    assert up_res.status_code == 201, up_res.text
    assert len(up_res.json()["documents"]) == 1
    doc_id = up_res.json()["documents"][0]["id"]
    dl_res = client.get(f"/api/documents/{doc_id}/download", headers=s_headers)
    assert dl_res.status_code == 200
    assert dl_res.content == b"%PDF-1.4 sample content"

    # Frontend static serving check
    home = client.get("/")
    assert home.status_code == 200
    assert "ScholarFlow" in home.text

    # 6. Institute Verifier returns for correction, student resubmits, verifier approves
    v_token = _login(client, "verifier@scholarflow.in")
    v_headers = {"Authorization": f"Bearer {v_token}"}

    corr = client.post(
        f"/api/workflow/{app_id}/verify",
        headers=v_headers,
        json={"action": "request_correction", "remarks": "Please confirm marksheet."},
    )
    assert corr.status_code == 200
    assert corr.json()["status"] == "correction_requested"

    resub = client.post(
        f"/api/applications/{app_id}/resubmit",
        headers=s_headers,
        json={"statement_of_purpose": "Updated with marksheet confirmation."},
    )
    assert resub.status_code == 200
    assert resub.json()["status"] == "submitted"

    ver = client.post(
        f"/api/workflow/{app_id}/verify",
        headers=v_headers,
        json={"action": "verify", "remarks": "Verified against original documents."},
    )
    assert ver.status_code == 200
    assert ver.json()["status"] == "institute_verified"

    # 7. Department Approver approves & sanctions
    a_token = _login(client, "approver@scholarflow.in")
    a_headers = {"Authorization": f"Bearer {a_token}"}
    dec = client.post(
        f"/api/workflow/{app_id}/decide",
        headers=a_headers,
        json={"action": "approve_sanction", "remarks": "Sanctioned for semester fee."},
    )
    assert dec.status_code == 200
    dec_data = dec.json()
    assert dec_data["status"] == "sanctioned"
    assert dec_data["payment"] is not None
    payment_id = dec_data["payment"]["id"]

    # 8. Admin updates payment batch & UTR to disbursed + exports CSV
    adm_token = _login(client, "admin@scholarflow.in")
    adm_headers = {"Authorization": f"Bearer {adm_token}"}
    pay = client.patch(
        f"/api/payments/{payment_id}",
        headers=adm_headers,
        json={
            "status": "disbursed",
            "batch_code": "BATCH-TEST-01",
            "utr_number": "UTR99887766",
            "remarks": "Disbursed via NEFT",
        },
    )
    assert pay.status_code == 200
    assert pay.json()["status"] == "disbursed"

    csv_res = client.get("/api/reports/applications.csv", headers=adm_headers)
    assert csv_res.status_code == 200
    assert "UTR99887766" in csv_res.text

    # 9. Grievance ticket flow
    grv = client.post(
        "/api/grievances",
        headers=s_headers,
        json={
            "application_id": app_id,
            "subject": "Receipt confirmation",
            "category": "Payment / UTR Issue",
            "description": "Confirming UTR receipt.",
        },
    )
    assert grv.status_code == 201
    grv_id = grv.json()["id"]

    grv_upd = client.patch(
        f"/api/grievances/{grv_id}",
        headers=adm_headers,
        json={"status": "resolved", "resolution_note": "Confirmed UTR99887766 settled."},
    )
    assert grv_upd.status_code == 200
    assert grv_upd.json()["status"] == "resolved"
