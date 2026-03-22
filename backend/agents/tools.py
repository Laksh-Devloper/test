"""
LangChain custom tools for the tenant-application chat agent.
Each tool handles a specific aspect of the form-filling workflow.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from typing import Any

from langchain_core.tools import tool
from pydantic import ValidationError

from models.tenant import (
    ChildInfo,
    EmploymentInfo,
    EmploymentType,
    FinancialInfo,
    MaritalStatus,
    PersonalInfo,
    Reference,
)


# ── In-memory application state (per session) ──────────────────────────────────
# This dict is managed by the chat_agent module; tools access it via closure.

_current_app_data: dict[str, Any] = {}


def get_app_data() -> dict[str, Any]:
    return _current_app_data


def set_app_data(data: dict[str, Any]) -> None:
    global _current_app_data
    _current_app_data = data


def reset_app_data() -> None:
    global _current_app_data
    _current_app_data = {
        "personal_info": {},
        "employment_info": {},
        "children": [],
        "financial_info": {},
        "references": [],
        "completed_sections": [],
    }


# ── Tools ───────────────────────────────────────────────────────────────────────

@tool
def validate_and_store_personal_info(
    full_name: str,
    date_of_birth: str,
    ssn_last_four: str,
    phone: str,
    email: str,
    current_address: str,
    marital_status: str = "single",
) -> str:
    """Validate and store the applicant's personal information.
    Call this once you have collected ALL personal info fields from the user.
    date_of_birth must be in YYYY-MM-DD format.
    marital_status must be one of: single, married, divorced, widowed, separated.
    Returns success message or validation errors."""
    try:
        info = PersonalInfo(
            full_name=full_name,
            date_of_birth=date.fromisoformat(date_of_birth),
            ssn_last_four=ssn_last_four,
            phone=phone,
            email=email,
            current_address=current_address,
            marital_status=MaritalStatus(marital_status.lower()),
        )
        _current_app_data["personal_info"] = info.model_dump(mode="json")
        if "personal_info" not in _current_app_data["completed_sections"]:
            _current_app_data["completed_sections"].append("personal_info")
        return f"✅ Personal info saved successfully for {info.full_name}."
    except (ValidationError, ValueError) as e:
        return f"❌ Validation error: {e}"


@tool
def validate_and_store_employment_info(
    employment_type: str,
    monthly_income: float,
    employer_name: str = "",
    job_title: str = "",
    years_employed: int = 0,
    employer_phone: str = "",
    employer_address: str = "",
) -> str:
    """Validate and store the applicant's employment information.
    employment_type must be one of: employed, self_employed, business_owner, retired, unemployed, student.
    monthly_income is the gross monthly income in USD.
    Returns success message or validation errors."""
    try:
        info = EmploymentInfo(
            employment_type=EmploymentType(employment_type.lower()),
            employer_name=employer_name or None,
            job_title=job_title or None,
            monthly_income=Decimal(str(monthly_income)),
            years_employed=years_employed if years_employed > 0 else None,
            employer_phone=employer_phone or None,
            employer_address=employer_address or None,
        )
        _current_app_data["employment_info"] = info.model_dump(mode="json")
        if "employment_info" not in _current_app_data["completed_sections"]:
            _current_app_data["completed_sections"].append("employment_info")
        return f"✅ Employment info saved: {info.employment_type.value} at {info.employer_name or 'N/A'}."
    except (ValidationError, ValueError) as e:
        return f"❌ Validation error: {e}"


@tool
def validate_and_store_child_info(
    child_full_name: str,
    child_dob: str,
    guardian_name: str,
    relationship: str = "parent",
) -> str:
    """Validate and store information for one child/dependent.
    child_dob must be in YYYY-MM-DD format.
    Call this for EACH child that will be living in the unit.
    Returns success message or validation errors."""
    try:
        info = ChildInfo(
            child_full_name=child_full_name,
            child_dob=date.fromisoformat(child_dob),
            guardian_name=guardian_name,
            relationship=relationship,
        )
        _current_app_data["children"].append(info.model_dump(mode="json"))
        if "children" not in _current_app_data["completed_sections"]:
            _current_app_data["completed_sections"].append("children")
        return f"✅ Child info saved for {info.child_full_name}."
    except (ValidationError, ValueError) as e:
        return f"❌ Validation error: {e}"


@tool
def validate_and_store_financial_info(
    monthly_rent_budget: float,
    has_bankruptcy: bool = False,
    has_eviction: bool = False,
    credit_score_range: str = "",
    additional_income: float = 0,
    additional_income_source: str = "",
) -> str:
    """Validate and store the applicant's financial information.
    monthly_rent_budget is the max monthly rent they can afford in USD.
    Returns success message or validation errors."""
    try:
        info = FinancialInfo(
            monthly_rent_budget=Decimal(str(monthly_rent_budget)),
            has_bankruptcy=has_bankruptcy,
            has_eviction=has_eviction,
            credit_score_range=credit_score_range or None,
            additional_income=Decimal(str(additional_income)) if additional_income > 0 else None,
            additional_income_source=additional_income_source or None,
        )
        _current_app_data["financial_info"] = info.model_dump(mode="json")
        if "financial_info" not in _current_app_data["completed_sections"]:
            _current_app_data["completed_sections"].append("financial_info")
        return f"✅ Financial info saved. Rent budget: ${info.monthly_rent_budget}/month."
    except (ValidationError, ValueError) as e:
        return f"❌ Validation error: {e}"


@tool
def validate_and_store_reference(
    name: str,
    relationship: str,
    phone: str,
    email: str = "",
) -> str:
    """Validate and store one reference (landlord, employer, or personal).
    Call this for EACH reference the applicant provides.
    Returns success message or validation errors."""
    try:
        ref = Reference(
            name=name,
            relationship=relationship,
            phone=phone,
            email=email or None,
        )
        _current_app_data["references"].append(ref.model_dump(mode="json"))
        if "references" not in _current_app_data["completed_sections"]:
            _current_app_data["completed_sections"].append("references")
        return f"✅ Reference saved: {ref.name} ({ref.relationship})."
    except (ValidationError, ValueError) as e:
        return f"❌ Validation error: {e}"


@tool
def get_application_progress() -> str:
    """Check which sections of the application are complete and which still need info.
    Returns a summary of progress."""
    all_sections = ["personal_info", "employment_info", "children", "financial_info", "references"]
    completed = _current_app_data.get("completed_sections", [])
    remaining = [s for s in all_sections if s not in completed]

    lines = ["📋 Application Progress:"]
    for s in all_sections:
        status = "✅" if s in completed else "⬜"
        lines.append(f"  {status} {s.replace('_', ' ').title()}")

    if remaining:
        lines.append(f"\nNext section to collect: {remaining[0].replace('_', ' ').title()}")
    else:
        lines.append("\n🎉 All sections complete! Ready for document upload.")

    return "\n".join(lines)


ALL_TOOLS = [
    validate_and_store_personal_info,
    validate_and_store_employment_info,
    validate_and_store_child_info,
    validate_and_store_financial_info,
    validate_and_store_reference,
    get_application_progress,
]
