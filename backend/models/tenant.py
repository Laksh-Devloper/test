"""
Pydantic data models for the Tenant Application system.
Covers: PersonalInfo, EmploymentInfo, ChildInfo, FinancialInfo,
        Reference, Document, ValidationResult, and the full TenantApplication.
"""

from __future__ import annotations

import re
import uuid
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


# ── Enums ───────────────────────────────────────────────────────────────────────

class EmploymentType(str, Enum):
    EMPLOYED = "employed"
    SELF_EMPLOYED = "self_employed"
    BUSINESS_OWNER = "business_owner"
    RETIRED = "retired"
    UNEMPLOYED = "unemployed"
    STUDENT = "student"


class DocType(str, Enum):
    PAY_STUB = "pay_stub"
    BIRTH_CERTIFICATE = "birth_certificate"
    DRIVERS_LICENSE = "drivers_license"
    EMPLOYMENT_LETTER = "employment_letter"
    TAX_RETURN = "tax_return"
    BANK_STATEMENT = "bank_statement"
    OTHER = "other"


class MaritalStatus(str, Enum):
    SINGLE = "single"
    MARRIED = "married"
    DIVORCED = "divorced"
    WIDOWED = "widowed"
    SEPARATED = "separated"


# ── Sub-models ──────────────────────────────────────────────────────────────────

class PersonalInfo(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120, description="Full legal name")
    date_of_birth: date = Field(..., description="Date of birth (YYYY-MM-DD)")
    ssn_last_four: str = Field(..., min_length=4, max_length=4, description="Last 4 digits of SSN")
    phone: str = Field(..., description="Phone number")
    email: str = Field(..., description="Email address")
    current_address: str = Field(..., min_length=5, description="Current mailing address")
    marital_status: MaritalStatus = Field(default=MaritalStatus.SINGLE)

    @field_validator("ssn_last_four")
    @classmethod
    def validate_ssn(cls, v: str) -> str:
        if not v.isdigit() or len(v) != 4:
            raise ValueError("SSN last four must be exactly 4 digits")
        return v

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) < 10 or len(digits) > 11:
            raise ValueError("Phone must contain 10-11 digits")
        return v

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        pattern = r"^[\w\.\+\-]+@[\w\-]+\.[a-zA-Z]{2,}$"
        if not re.match(pattern, v):
            raise ValueError("Invalid email format")
        return v

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: date) -> date:
        from datetime import date as d
        age = (d.today() - v).days // 365
        if age < 18:
            raise ValueError("Applicant must be at least 18 years old")
        if age > 120:
            raise ValueError("Invalid date of birth")
        return v


class EmploymentInfo(BaseModel):
    employment_type: EmploymentType = Field(..., description="Type of employment")
    employer_name: Optional[str] = Field(None, description="Employer / business name")
    job_title: Optional[str] = Field(None, description="Job title / position")
    monthly_income: Decimal = Field(..., gt=0, description="Monthly gross income in USD")
    years_employed: Optional[int] = Field(None, ge=0, description="Years at current employer")
    employer_phone: Optional[str] = Field(None, description="Employer contact phone")
    employer_address: Optional[str] = Field(None, description="Employer address")

    @model_validator(mode="after")
    def check_employer_required(self) -> "EmploymentInfo":
        if self.employment_type in (EmploymentType.EMPLOYED,) and not self.employer_name:
            raise ValueError("Employer name is required for employed applicants")
        return self


class ChildInfo(BaseModel):
    child_full_name: str = Field(..., min_length=2, max_length=120, description="Child's full name")
    child_dob: date = Field(..., description="Child's date of birth")
    guardian_name: str = Field(..., min_length=2, description="Guardian / parent name on birth certificate")
    relationship: str = Field(default="parent", description="Relationship to child")

    @field_validator("child_dob")
    @classmethod
    def validate_child_dob(cls, v: date) -> date:
        from datetime import date as d
        age = (d.today() - v).days // 365
        if age < 0:
            raise ValueError("Child date of birth cannot be in the future")
        if age > 25:
            raise ValueError("Child/dependent age seems too high (>25)")
        return v


class FinancialInfo(BaseModel):
    monthly_rent_budget: Decimal = Field(..., gt=0, description="Monthly rent budget in USD")
    has_bankruptcy: bool = Field(default=False, description="Filed for bankruptcy?")
    has_eviction: bool = Field(default=False, description="Ever been evicted?")
    credit_score_range: Optional[str] = Field(None, description="Self-reported credit range")
    additional_income: Optional[Decimal] = Field(None, ge=0, description="Additional monthly income")
    additional_income_source: Optional[str] = Field(None, description="Source of additional income")


class Reference(BaseModel):
    name: str = Field(..., min_length=2, description="Reference full name")
    relationship: str = Field(..., description="Relationship (landlord, employer, personal)")
    phone: str = Field(..., description="Reference phone")
    email: Optional[str] = Field(None, description="Reference email")


class Document(BaseModel):
    doc_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    doc_type: DocType = Field(..., description="Type of document")
    file_path: str = Field(..., description="Server-side file path")
    original_filename: str = Field(default="", description="Original uploaded filename")
    extracted_data: dict[str, Any] = Field(default_factory=dict, description="AI-extracted fields")
    verified: bool = Field(default=False, description="Whether cross-validation passed")


# ── Validation report ───────────────────────────────────────────────────────────

class ValidationResult(BaseModel):
    check_name: str = Field(..., description="Name of the check, e.g. 'employer_name_match'")
    passed: bool = Field(..., description="Whether this check passed")
    expected_value: Optional[str] = Field(None)
    found_value: Optional[str] = Field(None)
    message: str = Field(default="", description="Human-readable explanation")


class ValidationReport(BaseModel):
    all_passed: bool = Field(default=False)
    results: list[ValidationResult] = Field(default_factory=list)


# ── Top-level application model ────────────────────────────────────────────────

class TenantApplication(BaseModel):
    application_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    personal_info: Optional[PersonalInfo] = None
    employment_info: Optional[EmploymentInfo] = None
    children: list[ChildInfo] = Field(default_factory=list)
    financial_info: Optional[FinancialInfo] = None
    references: list[Reference] = Field(default_factory=list)
    documents: list[Document] = Field(default_factory=list)
    validation_report: Optional[ValidationReport] = None
    mode: str = Field(default="chat", description="'chat' or 'form'")
    status: str = Field(default="in_progress", description="in_progress | pending_docs | complete")
