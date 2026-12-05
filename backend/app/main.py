"""ScholarFlow FastAPI backend serving REST API and static frontend assets."""

from __future__ import annotations

import csv
import io
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, joinedload

from .config import CORS_ORIGINS, FRONTEND_DIR, UPLOAD_DIR
from .database import SessionLocal, get_db, init_db
from .models import (
    Application,
    AuditLog,
    Document,
    Grievance,
    Notification,
    Payment,
    Scheme,
    StudentProfile,
    User,
)
from .schemas import (
    ApplicationCreate,
    ApplicationResubmit,
    AuthResponse,
    DecideAction,
    GrievanceCreate,
    GrievanceUpdate,
    LoginRequest,
    PaymentUpdate,
    ProfileOut,
    ProfileUpdate,
    RegisterRequest,
    SchemeCreate,
    SchemeOut,
    SchemeUpdate,
    UserOut,
    VerifyAction,
)
from .security import (
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
    require_roles,
    verify_password,
)
from .seed import seed_demo_data
from .workflow import (
    detect_duplicate_application,
    evaluate_profile_eligibility,
    generate_reference_no,
    notify_user,
    record_audit,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQL schema and seed starter demo records on startup."""
    init_db()
    with SessionLocal() as db:
        seed_demo_data(db)
    yield


app = FastAPI(
    title="ScholarFlow API",
    description="Digital Scholarship Distribution & Approval Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _serialize_scheme(scheme: Scheme, profile: StudentProfile | None = None) -> dict:
    match = evaluate_profile_eligibility(profile, scheme, uploaded_doc_types=None) if profile else None
    return SchemeOut(
        id=scheme.id,
        code=scheme.code,
        title=scheme.title,
        provider_name=scheme.provider_name,
        provider_type=scheme.provider_type,
        category=scheme.category,
        description=scheme.description,
        award_amount=scheme.award_amount,
        max_income=scheme.max_income,
        min_percentage=scheme.min_percentage,
        eligible_categories=json.loads(scheme.eligible_categories_json or '["All"]'),
        required_documents=json.loads(scheme.required_documents_json or "[]"),
        deadline=scheme.deadline,
        is_active=scheme.is_active,
        version=scheme.version,
        eligibility_match=match,
    ).model_dump()


def _serialize_application(app_obj: Application) -> dict:
    return {
        "id": app_obj.id,
        "reference_no": app_obj.reference_no,
        "student_id": app_obj.student_id,
        "student_name": app_obj.student.full_name if app_obj.student else "",
        "student_email": app_obj.student.email if app_obj.student else "",
        "scheme_id": app_obj.scheme_id,
        "scheme_title": app_obj.scheme.title if app_obj.scheme else "",
        "scheme_code": app_obj.scheme.code if app_obj.scheme else "",
        "award_amount": app_obj.scheme.award_amount if app_obj.scheme else 0,
        "required_documents": json.loads(app_obj.scheme.required_documents_json or "[]")
        if app_obj.scheme
        else [],
        "status": app_obj.status,
        "statement_of_purpose": app_obj.statement_of_purpose,
        "submitted_snapshot": json.loads(app_obj.submitted_snapshot_json or "{}"),
        "precheck_results": json.loads(app_obj.precheck_results_json or "{}"),
        "has_eligibility_flag": app_obj.has_eligibility_flag,
        "has_duplicate_flag": app_obj.has_duplicate_flag,
        "institute_remarks": app_obj.institute_remarks,
        "department_remarks": app_obj.department_remarks,
        "rejection_reason": app_obj.rejection_reason,
        "submitted_at": app_obj.submitted_at.isoformat(),
        "updated_at": app_obj.updated_at.isoformat(),
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "original_filename": d.original_filename,
                "mime_type": d.mime_type,
                "size_bytes": d.size_bytes,
                "verified_status": d.verified_status,
                "uploaded_at": d.uploaded_at.isoformat(),
            }
            for d in app_obj.documents
        ],
        "audit_logs": [
            {
                "id": a.id,
                "actor_name": a.actor_name,
                "actor_role": a.actor_role,
                "action": a.action,
                "from_status": a.from_status,
                "to_status": a.to_status,
                "note": a.note,
                "created_at": a.created_at.isoformat(),
            }
            for a in app_obj.audit_logs
        ],
        "payment": {
            "id": app_obj.payment.id,
            "sanctioned_amount": app_obj.payment.sanctioned_amount,
            "batch_code": app_obj.payment.batch_code,
            "utr_number": app_obj.payment.utr_number,
            "status": app_obj.payment.status,
            "remarks": app_obj.payment.remarks,
            "updated_at": app_obj.payment.updated_at.isoformat(),
        }
        if app_obj.payment
        else None,
    }


def _build_profile_snapshot(user: User, profile: StudentProfile | None) -> dict:
    return {
        "full_name": user.full_name,
        "email": user.email,
        "roll_number": profile.roll_number if profile else "",
        "phone": profile.phone if profile else "",
        "institution": profile.institution if profile and profile.institution else user.institution,
        "course": profile.course if profile else "",
        "semester": profile.semester if profile else "",
        "category": profile.category if profile else "General",
        "annual_income": profile.annual_income if profile else 0.0,
        "academic_percentage": profile.academic_percentage if profile else 0.0,
        "bank_account_last4": profile.bank_account_last4 if profile else "",
        "bank_ifsc": profile.bank_ifsc if profile else "",
        "id_document_ref": profile.id_document_ref if profile else "",
    }


@app.get("/api/health")
def health_check():
    """Health check endpoint for Render and monitoring."""
    return {"status": "ok", "service": "ScholarFlow API"}


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register_student(payload: RegisterRequest, db: Session = Depends(get_db)):
    """Register a new student account and initialize an empty reusable profile."""
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="student",
        institution=payload.institution.strip(),
        department=payload.department.strip(),
    )
    db.add(user)
    db.flush()
    db.add(StudentProfile(user_id=user.id, institution=user.institution))
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Authenticate any user role and return a bearer token."""
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    token = create_access_token(user)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's identity."""
    return UserOut.model_validate(current_user)


# ---------------------------------------------------------------------------
# Reusable Student Profile
# ---------------------------------------------------------------------------
@app.get("/api/profile", response_model=ProfileOut)
def get_profile(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Fetch or lazily create the current user's reusable student profile."""
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        profile = StudentProfile(user_id=current_user.id, institution=current_user.institution)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return ProfileOut.model_validate(profile)


@app.put("/api/profile", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(require_roles("student", "admin")),
    db: Session = Depends(get_db),
):
    """Save reusable identity, academic, income, and bank details once."""
    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    if not profile:
        profile = StudentProfile(user_id=current_user.id)
        db.add(profile)

    for field, value in payload.model_dump().items():
        setattr(profile, field, value.strip() if isinstance(value, str) else value)

    db.commit()
    db.refresh(profile)
    return ProfileOut.model_validate(profile)


# ---------------------------------------------------------------------------
# Scholarship Schemes (Discovery & Configuration)
# ---------------------------------------------------------------------------
@app.get("/api/schemes")
def list_schemes(
    include_inactive: bool = False,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """List scholarship schemes, enriched with live eligibility check for logged-in students."""
    query = db.query(Scheme)
    if not include_inactive or not current_user or current_user.role == "student":
        query = query.filter(Scheme.is_active.is_(True))
    schemes = query.order_by(Scheme.id.asc()).all()

    profile = None
    if current_user and current_user.role == "student":
        profile = (
            db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
        )
    return [_serialize_scheme(s, profile) for s in schemes]


@app.post("/api/schemes", status_code=status.HTTP_201_CREATED)
def create_scheme(
    payload: SchemeCreate,
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Admin: configure a new scholarship scheme with eligibility & document rules."""
    code = payload.code.strip().upper()
    if db.query(Scheme).filter(Scheme.code == code).first():
        raise HTTPException(status_code=400, detail=f"Scheme code '{code}' already exists")

    scheme = Scheme(
        code=code,
        title=payload.title.strip(),
        provider_name=payload.provider_name.strip(),
        provider_type=payload.provider_type.strip(),
        category=payload.category.strip(),
        description=payload.description.strip(),
        award_amount=payload.award_amount,
        max_income=payload.max_income,
        min_percentage=payload.min_percentage,
        eligible_categories_json=json.dumps(payload.eligible_categories),
        required_documents_json=json.dumps(payload.required_documents),
        deadline=payload.deadline.strip(),
        is_active=payload.is_active,
        version=1,
    )
    db.add(scheme)
    db.commit()
    db.refresh(scheme)
    return _serialize_scheme(scheme)


@app.put("/api/schemes/{scheme_id}")
def update_scheme(
    scheme_id: int,
    payload: SchemeUpdate,
    _admin: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """Admin: update a scheme and increment its rule version."""
    scheme = db.get(Scheme, scheme_id)
    if not scheme:
        raise HTTPException(status_code=404, detail="Scheme not found")

    data = payload.model_dump(exclude_unset=True)
    if "eligible_categories" in data:
        scheme.eligible_categories_json = json.dumps(data.pop("eligible_categories"))
    if "required_documents" in data:
        scheme.required_documents_json = json.dumps(data.pop("required_documents"))

    for key, val in data.items():
        setattr(scheme, key, val.strip() if isinstance(val, str) else val)

    scheme.version += 1
    db.commit()
    db.refresh(scheme)
    return _serialize_scheme(scheme)


# ---------------------------------------------------------------------------
# Applications & Document Uploads
# ---------------------------------------------------------------------------
@app.get("/api/applications")
def list_applications(
    status_filter: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List applications scoped by role: students see own; officers/admins see queues."""
    query = db.query(Application).options(
        joinedload(Application.student),
        joinedload(Application.scheme),
        joinedload(Application.documents),
        joinedload(Application.audit_logs),
        joinedload(Application.payment),
    )
    if current_user.role == "student":
        query = query.filter(Application.student_id == current_user.id)
    if status_filter:
        query = query.filter(Application.status == status_filter)

    apps = query.order_by(Application.updated_at.desc()).all()
    return [_serialize_application(a) for a in apps]


@app.get("/api/applications/{app_id}")
def get_application(
    app_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch a single application with full audit timeline, documents, and payment state."""
    app_obj = (
        db.query(Application)
        .options(
            joinedload(Application.student),
            joinedload(Application.scheme),
            joinedload(Application.documents),
            joinedload(Application.audit_logs),
            joinedload(Application.payment),
        )
        .filter(Application.id == app_id)
        .first()
    )
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found")
    if current_user.role == "student" and app_obj.student_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")
    return _serialize_application(app_obj)


@app.post("/api/applications", status_code=status.HTTP_201_CREATED)
def submit_application(
    payload: ApplicationCreate,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    """Submit a scholarship application using the student's reusable profile."""
    scheme = db.get(Scheme, payload.scheme_id)
    if not scheme or not scheme.is_active:
        raise HTTPException(status_code=404, detail="Active scholarship scheme not found")

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    snapshot = _build_profile_snapshot(current_user, profile)
    precheck = evaluate_profile_eligibility(profile, scheme, uploaded_doc_types=[])
    is_dup, dup_msg = detect_duplicate_application(
        db, current_user.id, scheme.id, snapshot["roll_number"]
    )
    if is_dup:
        precheck["warnings"].append(dup_msg)

    ref_no = generate_reference_no("SF")
    app_obj = Application(
        reference_no=ref_no,
        student_id=current_user.id,
        scheme_id=scheme.id,
        status="submitted",
        statement_of_purpose=payload.statement_of_purpose.strip(),
        submitted_snapshot_json=json.dumps(snapshot),
        precheck_results_json=json.dumps(precheck),
        has_eligibility_flag=not precheck["eligible"],
        has_duplicate_flag=is_dup,
    )
    db.add(app_obj)
    db.flush()

    note = "Submitted via reusable profile."
    if is_dup:
        note += f" Flagged: {dup_msg}"
    record_audit(db, app_obj, current_user, "Application Submitted", "", "submitted", note)
    notify_user(
        db,
        current_user.id,
        "Application Submitted",
        f"Your application {ref_no} for {scheme.title} is submitted and queued for Institute Verification.",
        "info",
    )
    db.commit()
    return get_application(app_obj.id, current_user, db)


@app.post("/api/applications/{app_id}/resubmit")
def resubmit_application(
    app_id: int,
    payload: ApplicationResubmit,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    """Resubmit an application after addressing correction requests."""
    app_obj = db.get(Application, app_id)
    if not app_obj or app_obj.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Application not found")
    if app_obj.status != "correction_requested":
        raise HTTPException(
            status_code=400, detail="Only applications in 'correction_requested' can be resubmitted"
        )

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    scheme = db.get(Scheme, app_obj.scheme_id)
    uploaded_types = [d.doc_type for d in app_obj.documents]
    precheck = evaluate_profile_eligibility(profile, scheme, uploaded_doc_types=uploaded_types)
    snapshot = _build_profile_snapshot(current_user, profile)

    if payload.statement_of_purpose.strip():
        app_obj.statement_of_purpose = payload.statement_of_purpose.strip()
    app_obj.submitted_snapshot_json = json.dumps(snapshot)
    app_obj.precheck_results_json = json.dumps(precheck)
    app_obj.has_eligibility_flag = not precheck["eligible"]
    prev_status = app_obj.status
    app_obj.status = "submitted"

    record_audit(
        db,
        app_obj,
        current_user,
        "Corrections Resubmitted",
        prev_status,
        "submitted",
        "Student updated details/documents and resubmitted for verification.",
    )
    notify_user(
        db,
        current_user.id,
        "Corrections Resubmitted",
        f"Application {app_obj.reference_no} has been resubmitted for Institute Verification.",
        "info",
    )
    db.commit()
    return get_application(app_obj.id, current_user, db)


@app.post("/api/applications/{app_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    app_id: int,
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    """Upload a supporting document (PDF/JPG/PNG/TXT) to an application and refresh pre-checks."""
    app_obj = db.get(Application, app_id)
    if not app_obj or app_obj.student_id != current_user.id:
        raise HTTPException(status_code=404, detail="Application not found")

    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File exceeds 5 MB limit")

    safe_ext = Path(file.filename or "document.pdf").suffix[:10]
    stored_name = f"app_{app_id}_{secrets.token_hex(6)}{safe_ext}"
    dest = UPLOAD_DIR / stored_name
    dest.write_bytes(content)

    doc = Document(
        application_id=app_id,
        student_id=current_user.id,
        doc_type=doc_type.strip(),
        original_filename=file.filename or stored_name,
        stored_filename=stored_name,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(content),
        verified_status="pending",
    )
    db.add(doc)
    db.flush()

    profile = db.query(StudentProfile).filter(StudentProfile.user_id == current_user.id).first()
    scheme = db.get(Scheme, app_obj.scheme_id)
    uploaded_types = [d.doc_type for d in app_obj.documents]
    precheck = evaluate_profile_eligibility(profile, scheme, uploaded_doc_types=uploaded_types)
    app_obj.precheck_results_json = json.dumps(precheck)
    app_obj.has_eligibility_flag = not precheck["eligible"]

    record_audit(
        db,
        app_obj,
        current_user,
        "Document Uploaded",
        app_obj.status,
        app_obj.status,
        f"Uploaded {doc.doc_type} ({doc.original_filename})",
    )
    db.commit()
    return get_application(app_id, current_user, db)


@app.get("/api/documents/{doc_id}/download")
def download_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Download an uploaded document (owner student or authorized staff)."""
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if current_user.role == "student" and doc.student_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    file_path = UPLOAD_DIR / doc.stored_filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Stored file missing from disk")
    return FileResponse(path=file_path, filename=doc.original_filename, media_type=doc.mime_type)


# ---------------------------------------------------------------------------
# Verification & Approval Workflow
# ---------------------------------------------------------------------------
@app.post("/api/workflow/{app_id}/verify")
def institute_verify_action(
    app_id: int,
    payload: VerifyAction,
    officer: User = Depends(require_roles("institute_verifier", "admin")),
    db: Session = Depends(get_db),
):
    """Institute Verifier action: verify & forward, request correction, or flag."""
    app_obj = db.get(Application, app_id)
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found")
    if app_obj.status not in {"submitted", "eligibility_flagged", "correction_requested"}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot run institute verification when status is '{app_obj.status}'",
        )

    prev = app_obj.status
    if payload.action == "verify":
        app_obj.status = "institute_verified"
        for doc in app_obj.documents:
            doc.verified_status = "verified"
        action_label = "Institute Verified"
        notif_title = "Institute Verification Passed"
        notif_msg = f"Application {app_obj.reference_no} is verified and forwarded for Department Approval."
        level = "success"
    elif payload.action == "request_correction":
        app_obj.status = "correction_requested"
        action_label = "Returned for Correction"
        notif_title = "Correction Requested"
        notif_msg = f"Institute requested corrections for {app_obj.reference_no}: {payload.remarks or 'Please review checklist.'}"
        level = "warning"
    else:
        app_obj.status = "eligibility_flagged"
        app_obj.has_eligibility_flag = True
        action_label = "Flagged for Review"
        notif_title = "Application Flagged"
        notif_msg = f"Application {app_obj.reference_no} flagged by verifier: {payload.remarks}"
        level = "warning"

    app_obj.institute_remarks = payload.remarks.strip()
    record_audit(db, app_obj, officer, action_label, prev, app_obj.status, payload.remarks.strip())
    notify_user(db, app_obj.student_id, notif_title, notif_msg, level)
    db.commit()
    return get_application(app_id, officer, db)


@app.post("/api/workflow/{app_id}/decide")
def department_decision_action(
    app_id: int,
    payload: DecideAction,
    approver: User = Depends(require_roles("department_approver", "admin")),
    db: Session = Depends(get_db),
):
    """Department Approver action: approve & sanction, return for correction, or reject."""
    app_obj = db.get(Application, app_id)
    if not app_obj:
        raise HTTPException(status_code=404, detail="Application not found")
    if app_obj.status not in {"institute_verified", "submitted", "eligibility_flagged"}:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot decide application in status '{app_obj.status}'",
        )

    prev = app_obj.status
    scheme = db.get(Scheme, app_obj.scheme_id)

    if payload.action == "approve_sanction":
        app_obj.status = "sanctioned"
        app_obj.department_remarks = payload.remarks.strip()
        if not app_obj.payment:
            db.add(
                Payment(
                    application_id=app_obj.id,
                    reference_no=app_obj.reference_no,
                    student_id=app_obj.student_id,
                    scheme_id=app_obj.scheme_id,
                    sanctioned_amount=scheme.award_amount if scheme else 0.0,
                    status="sanctioned",
                    remarks="Sanctioned by department approver; awaiting payment batch.",
                )
            )
        record_audit(
            db,
            app_obj,
            approver,
            "Approved & Sanctioned",
            prev,
            "sanctioned",
            payload.remarks.strip() or f"Sanctioned ₹{scheme.award_amount:,.0f}",
        )
        notify_user(
            db,
            app_obj.student_id,
            "Scholarship Sanctioned",
            f"Congratulations! Application {app_obj.reference_no} is sanctioned for ₹{scheme.award_amount:,.0f}.",
            "success",
        )
    elif payload.action == "request_correction":
        app_obj.status = "correction_requested"
        app_obj.department_remarks = payload.remarks.strip()
        record_audit(
            db,
            app_obj,
            approver,
            "Department Returned for Correction",
            prev,
            "correction_requested",
            payload.remarks.strip(),
        )
        notify_user(
            db,
            app_obj.student_id,
            "Department Clarification Requested",
            f"Department requested updates on {app_obj.reference_no}: {payload.remarks}",
            "warning",
        )
    else:
        reason = payload.rejection_reason.strip() or payload.remarks.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="Rejection reason is required")
        app_obj.status = "rejected"
        app_obj.department_remarks = payload.remarks.strip()
        app_obj.rejection_reason = reason
        record_audit(db, app_obj, approver, "Application Rejected", prev, "rejected", reason)
        notify_user(
            db,
            app_obj.student_id,
            "Application Decision Recorded",
            f"Application {app_obj.reference_no} was not approved. Reason: {reason}",
            "danger",
        )

    db.commit()
    return get_application(app_id, approver, db)


# ---------------------------------------------------------------------------
# Payment Tracking & Reconciliation
# ---------------------------------------------------------------------------
@app.get("/api/payments")
def list_payments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List sanctioned and disbursed payment records."""
    query = db.query(Payment).options(joinedload(Payment.student), joinedload(Payment.scheme))
    if current_user.role == "student":
        query = query.filter(Payment.student_id == current_user.id)
    payments = query.order_by(Payment.updated_at.desc()).all()
    return [
        {
            "id": p.id,
            "application_id": p.application_id,
            "reference_no": p.reference_no,
            "student_name": p.student.full_name if p.student else "",
            "scheme_title": p.scheme.title if p.scheme else "",
            "sanctioned_amount": p.sanctioned_amount,
            "batch_code": p.batch_code,
            "utr_number": p.utr_number,
            "status": p.status,
            "remarks": p.remarks,
            "updated_at": p.updated_at.isoformat(),
        }
        for p in payments
    ]


@app.patch("/api/payments/{payment_id}")
def update_payment(
    payment_id: int,
    payload: PaymentUpdate,
    actor: User = Depends(require_roles("department_approver", "admin")),
    db: Session = Depends(get_db),
):
    """Update payment batch code, UTR reference, or mark scholarship disbursed."""
    payment = db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found")

    app_obj = db.get(Application, payment.application_id)
    prev_app_status = app_obj.status if app_obj else ""

    payment.status = payload.status
    if payload.batch_code.strip():
        payment.batch_code = payload.batch_code.strip()
    if payload.utr_number.strip():
        payment.utr_number = payload.utr_number.strip()
    if payload.remarks.strip():
        payment.remarks = payload.remarks.strip()

    if app_obj and payload.status == "disbursed":
        app_obj.status = "disbursed"
        record_audit(
            db,
            app_obj,
            actor,
            "Payment Disbursed",
            prev_app_status,
            "disbursed",
            f"Batch {payment.batch_code or 'N/A'} | UTR {payment.utr_number or 'N/A'}",
        )
        notify_user(
            db,
            app_obj.student_id,
            "Scholarship Disbursed",
            f"₹{payment.sanctioned_amount:,.0f} for {app_obj.reference_no} is disbursed (UTR: {payment.utr_number or 'Recorded'}).",
            "success",
        )
    elif app_obj:
        record_audit(
            db,
            app_obj,
            actor,
            f"Payment Updated ({payload.status})",
            prev_app_status,
            app_obj.status,
            f"Batch {payment.batch_code or 'N/A'} | {payment.remarks}",
        )

    db.commit()
    db.refresh(payment)
    return {
        "id": payment.id,
        "status": payment.status,
        "batch_code": payment.batch_code,
        "utr_number": payment.utr_number,
        "remarks": payment.remarks,
    }


# ---------------------------------------------------------------------------
# Grievances / Help Desk
# ---------------------------------------------------------------------------
@app.get("/api/grievances")
def list_grievances(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List grievance tickets scoped to student or all staff."""
    query = db.query(Grievance).options(joinedload(Grievance.student))
    if current_user.role == "student":
        query = query.filter(Grievance.student_id == current_user.id)
    rows = query.order_by(Grievance.updated_at.desc()).all()
    return [
        {
            "id": g.id,
            "ticket_no": g.ticket_no,
            "student_name": g.student.full_name if g.student else "",
            "application_id": g.application_id,
            "subject": g.subject,
            "category": g.category,
            "description": g.description,
            "status": g.status,
            "resolution_note": g.resolution_note,
            "created_at": g.created_at.isoformat(),
            "updated_at": g.updated_at.isoformat(),
        }
        for g in rows
    ]


@app.post("/api/grievances", status_code=status.HTTP_201_CREATED)
def create_grievance(
    payload: GrievanceCreate,
    current_user: User = Depends(require_roles("student")),
    db: Session = Depends(get_db),
):
    """Create a help-desk or grievance ticket."""
    ticket = Grievance(
        ticket_no=generate_reference_no("GRV"),
        student_id=current_user.id,
        application_id=payload.application_id,
        subject=payload.subject.strip(),
        category=payload.category.strip(),
        description=payload.description.strip(),
        status="open",
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return {
        "id": ticket.id,
        "ticket_no": ticket.ticket_no,
        "status": ticket.status,
        "subject": ticket.subject,
    }


@app.patch("/api/grievances/{grievance_id}")
def update_grievance(
    grievance_id: int,
    payload: GrievanceUpdate,
    _staff: User = Depends(require_roles("institute_verifier", "department_approver", "admin")),
    db: Session = Depends(get_db),
):
    """Update grievance status and resolution note."""
    ticket = db.get(Grievance, grievance_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Grievance ticket not found")

    ticket.status = payload.status
    ticket.resolution_note = payload.resolution_note.strip()
    notify_user(
        db,
        ticket.student_id,
        f"Ticket {ticket.ticket_no} Updated",
        f"Status: {ticket.status}. {ticket.resolution_note}",
        "info",
    )
    db.commit()
    return {"id": ticket.id, "ticket_no": ticket.ticket_no, "status": ticket.status}


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@app.get("/api/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Fetch in-app notifications for the current user."""
    items = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "level": n.level,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in items
    ]


@app.post("/api/notifications/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Mark all notifications read for the current user."""
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({"is_read": True})
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Analytics & Operational Reporting
# ---------------------------------------------------------------------------
@app.get("/api/analytics/overview")
def analytics_overview(
    _user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)
):
    """Return operational metrics: volume by stage, scheme utilization, and disbursement totals."""
    apps = db.query(Application).options(joinedload(Application.scheme)).all()
    payments = db.query(Payment).all()
    schemes = db.query(Scheme).all()

    by_status: dict[str, int] = {}
    by_scheme: dict[str, int] = {}
    for a in apps:
        by_status[a.status] = by_status.get(a.status, 0) + 1
        title = a.scheme.title if a.scheme else "Unknown"
        by_scheme[title] = by_scheme.get(title, 0) + 1

    total_sanctioned = sum(p.sanctioned_amount for p in payments)
    total_disbursed = sum(p.sanctioned_amount for p in payments if p.status == "disbursed")
    open_grievances = db.query(Grievance).filter(Grievance.status != "resolved").count()

    return {
        "total_applications": len(apps),
        "active_schemes": sum(1 for s in schemes if s.is_active),
        "pending_institute": by_status.get("submitted", 0) + by_status.get("eligibility_flagged", 0),
        "pending_department": by_status.get("institute_verified", 0),
        "correction_requested": by_status.get("correction_requested", 0),
        "sanctioned_count": by_status.get("sanctioned", 0) + by_status.get("disbursed", 0),
        "total_sanctioned_amount": total_sanctioned,
        "total_disbursed_amount": total_disbursed,
        "open_grievances": open_grievances,
        "by_status": by_status,
        "by_scheme": by_scheme,
    }


@app.get("/api/reports/applications.csv")
def export_applications_csv(
    _staff: User = Depends(require_roles("institute_verifier", "department_approver", "admin")),
    db: Session = Depends(get_db),
):
    """Export operational report of all scholarship applications as downloadable CSV."""
    apps = (
        db.query(Application)
        .options(
            joinedload(Application.student),
            joinedload(Application.scheme),
            joinedload(Application.payment),
        )
        .order_by(Application.id.asc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Reference No",
            "Student Name",
            "Email",
            "Scheme Code",
            "Scheme Title",
            "Status",
            "Eligibility Flag",
            "Duplicate Flag",
            "Sanctioned Amount",
            "Payment Status",
            "UTR Number",
            "Submitted At",
        ]
    )
    for a in apps:
        writer.writerow(
            [
                a.reference_no,
                a.student.full_name if a.student else "",
                a.student.email if a.student else "",
                a.scheme.code if a.scheme else "",
                a.scheme.title if a.scheme else "",
                a.status,
                "Yes" if a.has_eligibility_flag else "No",
                "Yes" if a.has_duplicate_flag else "No",
                a.payment.sanctioned_amount if a.payment else 0,
                a.payment.status if a.payment else "N/A",
                a.payment.utr_number if a.payment else "",
                a.submitted_at.isoformat(),
            ]
        )

    buffer.seek(0)
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=scholarflow_applications_report.csv"},
    )


# ---------------------------------------------------------------------------
# Static Frontend Serving (for local dev & single-service Render deployment)
# ---------------------------------------------------------------------------
if FRONTEND_DIR.exists():
    css_dir = FRONTEND_DIR / "css"
    js_dir = FRONTEND_DIR / "js"
    if css_dir.exists():
        app.mount("/css", StaticFiles(directory=str(css_dir)), name="css")
    if js_dir.exists():
        app.mount("/js", StaticFiles(directory=str(js_dir)), name="js")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    """Serve frontend index.html or config.js for non-API routes."""
    if full_path.startswith("api/"):
        return JSONResponse(status_code=404, content={"detail": "API endpoint not found"})
    if full_path == "config.js" and (FRONTEND_DIR / "config.js").exists():
        return FileResponse(FRONTEND_DIR / "config.js", media_type="application/javascript")
    index_file = FRONTEND_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "ScholarFlow API running. Frontend files not mounted."}
