"""Rule-based eligibility pre-checks, duplicate detection, and audit/notification helpers."""

from __future__ import annotations

import json
import secrets
from typing import Any

from sqlalchemy.orm import Session

from .models import Application, AuditLog, Notification, Scheme, StudentProfile, User


def generate_reference_no(prefix: str = "SF") -> str:
    """Generate a unique human-readable reference number."""
    return f"{prefix}-2026-{secrets.token_hex(3).upper()}"


def evaluate_profile_eligibility(
    profile: StudentProfile | None,
    scheme: Scheme,
    uploaded_doc_types: list[str] | None = None,
) -> dict[str, Any]:
    """Run non-blocking rule-based eligibility and completeness checks.

    Following ScholarFlow's core principle: automation flags mismatches and missing
    fields for officer review rather than silently rejecting students.
    """
    eligible_cats = json.loads(scheme.eligible_categories_json or '["All"]')
    required_docs = json.loads(scheme.required_documents_json or "[]")
    uploaded_set = {d.strip().lower() for d in (uploaded_doc_types or [])}

    checks: list[dict[str, Any]] = []
    warnings: list[str] = []

    if not profile or not profile.roll_number or not profile.institution:
        checks.append(
            {
                "rule": "Profile Completeness",
                "passed": False,
                "detail": "Roll number and institution must be completed in Student Profile.",
            }
        )
        warnings.append("Incomplete student identity/institution profile")
    else:
        checks.append(
            {
                "rule": "Profile Completeness",
                "passed": True,
                "detail": f"Roll {profile.roll_number} at {profile.institution}",
            }
        )

    if not profile or not profile.bank_account_last4 or not profile.bank_ifsc:
        checks.append(
            {
                "rule": "Bank Details",
                "passed": False,
                "detail": "Bank IFSC and account last-4 digits are needed for disbursement.",
            }
        )
        warnings.append("Bank details missing")
    else:
        checks.append(
            {
                "rule": "Bank Details",
                "passed": True,
                "detail": f"A/C ****{profile.bank_account_last4} ({profile.bank_ifsc})",
            }
        )

    income = profile.annual_income if profile else 0.0
    income_ok = profile is not None and income <= scheme.max_income
    checks.append(
        {
            "rule": "Income Threshold",
            "passed": income_ok,
            "detail": f"Reported ₹{income:,.0f} vs max ₹{scheme.max_income:,.0f}",
        }
    )
    if not income_ok:
        warnings.append("Annual income exceeds scheme limit or profile missing")

    pct = profile.academic_percentage if profile else 0.0
    pct_ok = profile is not None and pct >= scheme.min_percentage
    checks.append(
        {
            "rule": "Academic Merit",
            "passed": pct_ok,
            "detail": f"Score {pct:.1f}% vs min {scheme.min_percentage:.1f}%",
        }
    )
    if not pct_ok:
        warnings.append("Academic percentage below configured threshold")

    cat = profile.category if profile else "General"
    cat_ok = "All" in eligible_cats or cat in eligible_cats
    checks.append(
        {
            "rule": "Category Match",
            "passed": cat_ok,
            "detail": f"Student '{cat}' vs allowed {eligible_cats}",
        }
    )
    if not cat_ok:
        warnings.append("Student category differs from scheme target group")

    missing_docs = [doc for doc in required_docs if doc.strip().lower() not in uploaded_set]
    docs_ok = len(missing_docs) == 0
    if uploaded_doc_types is not None:
        checks.append(
            {
                "rule": "Document Completeness",
                "passed": docs_ok,
                "detail": "All required documents attached"
                if docs_ok
                else f"Missing: {', '.join(missing_docs)}",
            }
        )
        if not docs_ok:
            warnings.append(f"Missing documents: {', '.join(missing_docs)}")

    all_passed = all(c["passed"] for c in checks)
    return {
        "eligible": all_passed,
        "checks": checks,
        "warnings": warnings,
        "missing_documents": missing_docs,
    }


def detect_duplicate_application(
    db: Session, student_id: int, scheme_id: int, roll_number: str, exclude_app_id: int | None = None
) -> tuple[bool, str]:
    """Detect duplicate active applications by user or roll number for the same scheme."""
    query = db.query(Application).filter(
        Application.scheme_id == scheme_id,
        Application.status != "rejected",
    )
    if exclude_app_id is not None:
        query = query.filter(Application.id != exclude_app_id)

    for existing in query.all():
        if existing.student_id == student_id:
            return True, f"Duplicate submission detected against {existing.reference_no}"
        if roll_number:
            try:
                snap = json.loads(existing.submitted_snapshot_json or "{}")
            except json.JSONDecodeError:
                snap = {}
            if snap.get("roll_number") and snap.get("roll_number") == roll_number:
                return (
                    True,
                    f"Same roll number ({roll_number}) already applied in {existing.reference_no}",
                )
    return False, ""


def record_audit(
    db: Session,
    application: Application,
    actor: User | None,
    action: str,
    from_status: str,
    to_status: str,
    note: str = "",
) -> AuditLog:
    """Append an immutable-style audit log record."""
    entry = AuditLog(
        application_id=application.id,
        actor_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else "System Pre-Check",
        actor_role=actor.role if actor else "system",
        action=action,
        from_status=from_status,
        to_status=to_status,
        note=note,
    )
    db.add(entry)
    return entry


def notify_user(
    db: Session, user_id: int, title: str, message: str, level: str = "info"
) -> Notification:
    """Create an in-app notification for a user."""
    notif = Notification(user_id=user_id, title=title, message=message, level=level)
    db.add(notif)
    return notif
