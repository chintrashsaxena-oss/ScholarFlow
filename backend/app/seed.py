"""Seed initial ScholarFlow users, reusable profiles, schemes, and sample lifecycle records."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from .models import (
    Application,
    AuditLog,
    Grievance,
    Notification,
    Payment,
    Scheme,
    StudentProfile,
    User,
)
from .security import hash_password
from .workflow import evaluate_profile_eligibility


def seed_demo_data(db: Session) -> None:
    """Populate demo users, schemes, and sample applications if the database is empty."""
    if db.query(User).count() > 0:
        return

    demo_pw = hash_password("demo1234")

    student1 = User(
        email="student@scholarflow.in",
        full_name="Divyansh Soni",
        password_hash=demo_pw,
        role="student",
        institution="SR Group of Institutions",
        department="Computer Science",
    )
    student2 = User(
        email="ananya@scholarflow.in",
        full_name="Ananya Verma",
        password_hash=demo_pw,
        role="student",
        institution="SR Group of Institutions",
        department="Information Technology",
    )
    verifier = User(
        email="verifier@scholarflow.in",
        full_name="Dr. R.K. Mishra",
        password_hash=demo_pw,
        role="institute_verifier",
        institution="SR Group of Institutions",
        department="Scholarship Cell",
    )
    approver = User(
        email="approver@scholarflow.in",
        full_name="Dr. KG Sharma",
        password_hash=demo_pw,
        role="department_approver",
        institution="AKTU Regional Directorate",
        department="Computer Science",
    )
    admin = User(
        email="admin@scholarflow.in",
        full_name="Priya Nair",
        password_hash=demo_pw,
        role="admin",
        institution="ScholarFlow Platform Ops",
        department="Administration",
    )

    db.add_all([student1, student2, verifier, approver, admin])
    db.flush()

    profile1 = StudentProfile(
        user_id=student1.id,
        roll_number="2201450100012",
        phone="9876543210",
        institution="SR Group of Institutions",
        course="B.Tech CSE",
        semester="7",
        category="General",
        annual_income=240000,
        academic_percentage=84.5,
        bank_account_last4="4821",
        bank_ifsc="SBIN0001245",
        id_document_ref="AKTU-2201450100012",
    )
    profile2 = StudentProfile(
        user_id=student2.id,
        roll_number="2201450130041",
        phone="9811223344",
        institution="SR Group of Institutions",
        course="B.Tech IT",
        semester="5",
        category="OBC",
        annual_income=180000,
        academic_percentage=88.2,
        bank_account_last4="9034",
        bank_ifsc="HDFC0000812",
        id_document_ref="AKTU-2201450130041",
    )
    db.add_all([profile1, profile2])

    scheme1 = Scheme(
        code="SF-MCM-2026",
        title="Merit-cum-Means Technical Scholarship",
        provider_name="SR Group of Institutions",
        provider_type="Institution",
        category="Merit-cum-Means",
        description="Annual tuition fee support for undergraduate engineering students demonstrating strong academic standing and financial need.",
        award_amount=35000,
        max_income=450000,
        min_percentage=75.0,
        eligible_categories_json=json.dumps(["All"]),
        required_documents_json=json.dumps(
            ["Income Certificate", "Academic Marksheet", "Institute ID Card", "Bank Passbook"]
        ),
        deadline="2026-12-31",
        is_active=True,
        version=1,
    )
    scheme2 = Scheme(
        code="SF-CSR-STEM",
        title="FutureTech CSR Innovation Grant",
        provider_name="FutureTech Foundation",
        provider_type="CSR",
        category="STEM & Innovation",
        description="Corporate social responsibility grant supporting final-year STEM students building applied software or engineering projects.",
        award_amount=50000,
        max_income=600000,
        min_percentage=70.0,
        eligible_categories_json=json.dumps(["All"]),
        required_documents_json=json.dumps(
            ["Academic Marksheet", "Institute ID Card", "Bank Passbook"]
        ),
        deadline="2026-12-20",
        is_active=True,
        version=1,
    )
    scheme3 = Scheme(
        code="SF-NGO-EQUITY",
        title="VidyaSetu Post-Matric Equity Fellowship",
        provider_name="VidyaSetu Education Trust",
        provider_type="Foundation",
        category="Need-Based",
        description="Living and hostel stipend for students from economically modest households pursuing technical degrees.",
        award_amount=25000,
        max_income=250000,
        min_percentage=60.0,
        eligible_categories_json=json.dumps(["OBC", "SC", "ST", "EWS"]),
        required_documents_json=json.dumps(
            ["Income Certificate", "Category Certificate", "Academic Marksheet", "Bank Passbook"]
        ),
        deadline="2027-01-15",
        is_active=True,
        version=1,
    )
    scheme4 = Scheme(
        code="SF-DEPT-EXL",
        title="Academic Excellence Fee Waiver",
        provider_name="AKTU Regional Directorate",
        provider_type="Government-Linked",
        category="Merit",
        description="Merit waiver recognizing top 10% semester performers across affiliated technical departments.",
        award_amount=40000,
        max_income=800000,
        min_percentage=85.0,
        eligible_categories_json=json.dumps(["All"]),
        required_documents_json=json.dumps(["Academic Marksheet", "Institute ID Card"]),
        deadline="2027-02-01",
        is_active=True,
        version=1,
    )

    db.add_all([scheme1, scheme2, scheme3, scheme4])
    db.flush()

    # Sample Application 1: Disbursed end-to-end showcase for Ananya
    precheck2 = evaluate_profile_eligibility(
        profile2,
        scheme3,
        ["Income Certificate", "Category Certificate", "Academic Marksheet", "Bank Passbook"],
    )
    app1 = Application(
        reference_no="SF-2026-A104F2",
        student_id=student2.id,
        scheme_id=scheme3.id,
        status="disbursed",
        statement_of_purpose="Seeking hostel and lab support for my 5th semester IT coursework.",
        submitted_snapshot_json=json.dumps(
            {
                "full_name": student2.full_name,
                "roll_number": profile2.roll_number,
                "institution": profile2.institution,
                "course": profile2.course,
                "semester": profile2.semester,
                "category": profile2.category,
                "annual_income": profile2.annual_income,
                "academic_percentage": profile2.academic_percentage,
                "bank_account_last4": profile2.bank_account_last4,
                "bank_ifsc": profile2.bank_ifsc,
            }
        ),
        precheck_results_json=json.dumps(precheck2),
        has_eligibility_flag=not precheck2["eligible"],
        institute_remarks="Original income and category certificates verified against institute records.",
        department_remarks="Approved for full fellowship disbursement.",
    )
    db.add(app1)
    db.flush()

    db.add_all(
        [
            AuditLog(
                application_id=app1.id,
                actor_id=student2.id,
                actor_name=student2.full_name,
                actor_role="student",
                action="Application Submitted",
                from_status="",
                to_status="submitted",
                note="Submitted using reusable student profile.",
            ),
            AuditLog(
                application_id=app1.id,
                actor_id=verifier.id,
                actor_name=verifier.full_name,
                actor_role="institute_verifier",
                action="Institute Verified",
                from_status="submitted",
                to_status="institute_verified",
                note="All checklist items verified.",
            ),
            AuditLog(
                application_id=app1.id,
                actor_id=approver.id,
                actor_name=approver.full_name,
                actor_role="department_approver",
                action="Approved & Sanctioned",
                from_status="institute_verified",
                to_status="sanctioned",
                note="Sanctioned ₹25,000 under VidyaSetu Equity Fellowship.",
            ),
            AuditLog(
                application_id=app1.id,
                actor_id=admin.id,
                actor_name=admin.full_name,
                actor_role="admin",
                action="Payment Disbursed",
                from_status="sanctioned",
                to_status="disbursed",
                note="Batch BATCH-2026-01 reconciled with UTR.",
            ),
        ]
    )

    db.add(
        Payment(
            application_id=app1.id,
            reference_no=app1.reference_no,
            student_id=student2.id,
            scheme_id=scheme3.id,
            sanctioned_amount=25000,
            batch_code="BATCH-2026-01",
            utr_number="UTR2026110499821",
            status="disbursed",
            remarks="Credited to HDFC ****9034",
        )
    )

    # Sample Application 2: Submitted and awaiting Institute Verification for Divyansh
    precheck1 = evaluate_profile_eligibility(
        profile1,
        scheme1,
        ["Income Certificate", "Academic Marksheet"],
    )
    app2 = Application(
        reference_no="SF-2026-D702B9",
        student_id=student1.id,
        scheme_id=scheme1.id,
        status="submitted",
        statement_of_purpose="Applying for Merit-cum-Means tuition assistance for B.Tech 7th semester.",
        submitted_snapshot_json=json.dumps(
            {
                "full_name": student1.full_name,
                "roll_number": profile1.roll_number,
                "institution": profile1.institution,
                "course": profile1.course,
                "semester": profile1.semester,
                "category": profile1.category,
                "annual_income": profile1.annual_income,
                "academic_percentage": profile1.academic_percentage,
                "bank_account_last4": profile1.bank_account_last4,
                "bank_ifsc": profile1.bank_ifsc,
            }
        ),
        precheck_results_json=json.dumps(precheck1),
        has_eligibility_flag=not precheck1["eligible"],
    )
    db.add(app2)
    db.flush()

    db.add(
        AuditLog(
            application_id=app2.id,
            actor_id=student1.id,
            actor_name=student1.full_name,
            actor_role="student",
            action="Application Submitted",
            from_status="",
            to_status="submitted",
            note="Initial submission; pre-check flagged missing Institute ID Card & Bank Passbook.",
        )
    )

    # Sample Application 3: Institute Verified and awaiting Department Approval
    precheck3 = evaluate_profile_eligibility(
        profile1,
        scheme2,
        ["Academic Marksheet", "Institute ID Card", "Bank Passbook"],
    )
    app3 = Application(
        reference_no="SF-2026-C309E4",
        student_id=student1.id,
        scheme_id=scheme2.id,
        status="institute_verified",
        statement_of_purpose="Building ScholarFlow digital scholarship workflow platform for final-year capstone.",
        submitted_snapshot_json=json.dumps(
            {
                "full_name": student1.full_name,
                "roll_number": profile1.roll_number,
                "institution": profile1.institution,
                "course": profile1.course,
                "semester": profile1.semester,
                "category": profile1.category,
                "annual_income": profile1.annual_income,
                "academic_percentage": profile1.academic_percentage,
                "bank_account_last4": profile1.bank_account_last4,
                "bank_ifsc": profile1.bank_ifsc,
            }
        ),
        precheck_results_json=json.dumps(precheck3),
        has_eligibility_flag=not precheck3["eligible"],
        institute_remarks="Academic record and project enrollment verified by Scholarship Cell.",
    )
    db.add(app3)
    db.flush()

    db.add_all(
        [
            AuditLog(
                application_id=app3.id,
                actor_id=student1.id,
                actor_name=student1.full_name,
                actor_role="student",
                action="Application Submitted",
                from_status="",
                to_status="submitted",
                note="Submitted with reusable profile.",
            ),
            AuditLog(
                application_id=app3.id,
                actor_id=verifier.id,
                actor_name=verifier.full_name,
                actor_role="institute_verifier",
                action="Institute Verified",
                from_status="submitted",
                to_status="institute_verified",
                note="Forwarded to Department Approver.",
            ),
        ]
    )

    db.add_all(
        [
            Notification(
                user_id=student1.id,
                title="Institute Verification Complete",
                message="Your application SF-2026-C309E4 (FutureTech CSR Innovation Grant) has been verified by SR Group of Institutions and routed to Department Approval.",
                level="success",
            ),
            Notification(
                user_id=student1.id,
                title="Pre-Check Reminder",
                message="Application SF-2026-D702B9 is missing optional uploads (Institute ID Card, Bank Passbook). Upload them anytime before verification.",
                level="warning",
            ),
        ]
    )

    db.add(
        Grievance(
            ticket_no="GRV-2026-101",
            student_id=student1.id,
            application_id=app2.id,
            subject="Clarification on Bank Passbook upload format",
            category="Document Query",
            description="Can I upload a PDF e-statement of my SBI passbook front page?",
            status="in_review",
            resolution_note="Yes, PDF or PNG/JPG showing account holder name and IFSC is accepted.",
        )
    )

    db.commit()
