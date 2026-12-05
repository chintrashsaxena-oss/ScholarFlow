"""Pydantic schemas for ScholarFlow API requests and responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)
    institution: str = "SR Group of Institutions"
    department: str = "Computer Science"


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    institution: str
    department: str

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileUpdate(BaseModel):
    roll_number: str = ""
    phone: str = ""
    institution: str = ""
    course: str = ""
    semester: str = ""
    category: str = "General"
    annual_income: float = 0.0
    academic_percentage: float = 0.0
    bank_account_last4: str = ""
    bank_ifsc: str = ""
    id_document_ref: str = ""


class ProfileOut(ProfileUpdate):
    id: int
    user_id: int
    updated_at: datetime

    model_config = {"from_attributes": True}


class SchemeCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    title: str = Field(..., min_length=3, max_length=255)
    provider_name: str = Field(..., min_length=2, max_length=255)
    provider_type: str = "Institution"
    category: str = "Merit-cum-Means"
    description: str
    award_amount: float = Field(..., gt=0)
    max_income: float = Field(default=800000.0, ge=0)
    min_percentage: float = Field(default=60.0, ge=0, le=100)
    eligible_categories: list[str] = Field(default_factory=lambda: ["All"])
    required_documents: list[str] = Field(
        default_factory=lambda: [
            "Income Certificate",
            "Academic Marksheet",
            "Institute ID Card",
            "Bank Passbook",
        ]
    )
    deadline: str
    is_active: bool = True


class SchemeUpdate(BaseModel):
    title: str | None = None
    provider_name: str | None = None
    provider_type: str | None = None
    category: str | None = None
    description: str | None = None
    award_amount: float | None = Field(default=None, gt=0)
    max_income: float | None = Field(default=None, ge=0)
    min_percentage: float | None = Field(default=None, ge=0, le=100)
    eligible_categories: list[str] | None = None
    required_documents: list[str] | None = None
    deadline: str | None = None
    is_active: bool | None = None


class SchemeOut(BaseModel):
    id: int
    code: str
    title: str
    provider_name: str
    provider_type: str
    category: str
    description: str
    award_amount: float
    max_income: float
    min_percentage: float
    eligible_categories: list[str]
    required_documents: list[str]
    deadline: str
    is_active: bool
    version: int
    eligibility_match: dict[str, Any] | None = None


class ApplicationCreate(BaseModel):
    scheme_id: int
    statement_of_purpose: str = ""


class ApplicationResubmit(BaseModel):
    statement_of_purpose: str = ""


class VerifyAction(BaseModel):
    action: str = Field(..., pattern="^(verify|request_correction|flag)$")
    remarks: str = ""


class DecideAction(BaseModel):
    action: str = Field(..., pattern="^(approve_sanction|request_correction|reject)$")
    remarks: str = ""
    rejection_reason: str = ""


class PaymentUpdate(BaseModel):
    status: str = Field(..., pattern="^(sanctioned|batch_queued|disbursed|failed)$")
    batch_code: str = ""
    utr_number: str = ""
    remarks: str = ""


class GrievanceCreate(BaseModel):
    application_id: int | None = None
    subject: str = Field(..., min_length=3, max_length=255)
    category: str = "Status Delay"
    description: str = Field(..., min_length=5)


class GrievanceUpdate(BaseModel):
    status: str = Field(..., pattern="^(open|in_review|resolved)$")
    resolution_note: str = ""
