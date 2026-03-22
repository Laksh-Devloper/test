"""
Cross-field validation service.
Compares extracted document data against the applicant's form data
to detect mismatches in names, employers, employment type, etc.
"""

from __future__ import annotations

from fuzzywuzzy import fuzz

from models.tenant import (
    DocType,
    EmploymentType,
    TenantApplication,
    ValidationReport,
    ValidationResult,
)


def _fuzzy_match(a: str | None, b: str | None, threshold: int = 80) -> tuple[bool, int]:
    """Return (is_match, score) using token-sort ratio for forgiving name comparison."""
    if not a or not b:
        return False, 0
    score = fuzz.token_sort_ratio(a.lower().strip(), b.lower().strip())
    return score >= threshold, score


def validate_application(app: TenantApplication) -> ValidationReport:
    """
    Run all cross-field checks between the applicant's declared info
    and the data extracted from their uploaded documents.
    """
    results: list[ValidationResult] = []

    for doc in app.documents:
        ed = doc.extracted_data  # shorthand
        if not ed:
            continue

        # ── Pay Stub checks ─────────────────────────────────────────────
        if doc.doc_type == DocType.PAY_STUB:
            # 1. Employee name vs applicant name
            if app.personal_info and ed.get("employee_name"):
                match, score = _fuzzy_match(app.personal_info.full_name, ed["employee_name"])
                results.append(ValidationResult(
                    check_name="paystub_employee_name",
                    passed=match,
                    expected_value=app.personal_info.full_name,
                    found_value=ed["employee_name"],
                    message=f"Name match score: {score}/100"
                    if match else
                    f"Name MISMATCH (score {score}/100): form says '{app.personal_info.full_name}', paystub says '{ed['employee_name']}'",
                ))

            # 2. Employer name match
            if app.employment_info and ed.get("employer_name"):
                match, score = _fuzzy_match(app.employment_info.employer_name, ed["employer_name"])
                results.append(ValidationResult(
                    check_name="paystub_employer_name",
                    passed=match,
                    expected_value=app.employment_info.employer_name or "",
                    found_value=ed["employer_name"],
                    message=f"Employer match score: {score}/100"
                    if match else
                    f"Employer MISMATCH (score {score}/100)",
                ))

            # 3. Employment type consistency
            if app.employment_info and ed.get("employer_name"):
                emp_type = app.employment_info.employment_type
                if emp_type == EmploymentType.SELF_EMPLOYED:
                    # A self-employed person shouldn't have a corporate paystub
                    is_self = _fuzzy_match(
                        app.personal_info.full_name if app.personal_info else "",
                        ed["employer_name"],
                    )[0]
                    results.append(ValidationResult(
                        check_name="employment_type_consistency",
                        passed=is_self,
                        expected_value="Self-employed (employer should be self)",
                        found_value=ed["employer_name"],
                        message="OK: employer appears to be self"
                        if is_self else
                        f"Declared self-employed but paystub employer is '{ed['employer_name']}'",
                    ))
                elif emp_type == EmploymentType.RETIRED:
                    results.append(ValidationResult(
                        check_name="employment_type_consistency",
                        passed=False,
                        expected_value="Retired (should have no paystub)",
                        found_value=ed["employer_name"],
                        message="Declared retired but uploaded a paystub with an employer",
                    ))

        # ── Birth Certificate checks ────────────────────────────────────
        if doc.doc_type == DocType.BIRTH_CERTIFICATE:
            if not app.children:
                results.append(ValidationResult(
                    check_name="birth_cert_no_children",
                    passed=False,
                    expected_value="At least one dependent",
                    found_value="0 dependents declared",
                    message="Uploaded a birth certificate, but no children were listed on the application.",
                ))
            else:
                # 4. Find the best matching child
                if ed.get("child_name"):
                    best_match = False
                    best_score = 0
                    best_child = None
                    
                    for child in app.children:
                        match, score = _fuzzy_match(child.child_full_name, ed["child_name"])
                        if score > best_score:
                            best_score = score
                            best_match = match
                            best_child = child
                            
                    expected_name = best_child.child_full_name if best_child else "Any dependent"
                    
                    results.append(ValidationResult(
                        check_name="birth_cert_child_name",
                        passed=best_match,
                        expected_value=expected_name,
                        found_value=ed["child_name"],
                        message=f"Child name match score: {best_score}/100"
                        if best_match else
                        f"Child name MISMATCH (score {best_score}/100) - did not match any declared dependent.",
                    ))

                # 5. Guardian / parent name match
                if app.personal_info and (ed.get("guardian_name") or ed.get("second_guardian_name")):
                    match1, score1 = _fuzzy_match(app.personal_info.full_name, ed.get("guardian_name", ""))
                    match2, score2 = _fuzzy_match(app.personal_info.full_name, ed.get("second_guardian_name", ""))
                    
                    best_match = match1 or match2
                    best_score = max(score1, score2)
                    
                    found_guardians = " and ".join(filter(None, [ed.get("guardian_name"), ed.get("second_guardian_name")]))
                    
                    results.append(ValidationResult(
                        check_name="birth_cert_guardian_name",
                        passed=best_match,
                        expected_value=app.personal_info.full_name,
                        found_value=found_guardians,
                        message=f"Guardian name match score: {best_score}/100"
                        if best_match else
                        f"Guardian MISMATCH (score {best_score}/100): form applicant '{app.personal_info.full_name}', cert guardian(s) '{found_guardians}'",
                    ))

        # ── ID / Driver's License checks ────────────────────────────────
        if doc.doc_type == DocType.DRIVERS_LICENSE:
            if app.personal_info and ed.get("full_name"):
                match, score = _fuzzy_match(app.personal_info.full_name, ed["full_name"])
                results.append(ValidationResult(
                    check_name="id_name_match",
                    passed=match,
                    expected_value=app.personal_info.full_name,
                    found_value=ed["full_name"],
                    message=f"ID name match score: {score}/100"
                    if match else
                    f"ID name MISMATCH (score {score}/100)",
                ))

        # ── Employment Letter checks ────────────────────────────────────
        if doc.doc_type == DocType.EMPLOYMENT_LETTER:
            if app.personal_info and ed.get("employee_name"):
                match, score = _fuzzy_match(app.personal_info.full_name, ed["employee_name"])
                results.append(ValidationResult(
                    check_name="emp_letter_name",
                    passed=match,
                    expected_value=app.personal_info.full_name,
                    found_value=ed["employee_name"],
                    message=f"Employment letter name match: {score}/100"
                    if match else
                    f"Employment letter name MISMATCH (score {score}/100)",
                ))
            if app.employment_info and ed.get("employer_name"):
                match, score = _fuzzy_match(app.employment_info.employer_name, ed["employer_name"])
                results.append(ValidationResult(
                    check_name="emp_letter_employer",
                    passed=match,
                    expected_value=app.employment_info.employer_name or "",
                    found_value=ed["employer_name"],
                    message=f"Employment letter employer match: {score}/100"
                    if match else
                    f"Employment letter employer MISMATCH (score {score}/100)",
                ))

    all_passed = all(r.passed for r in results) if results else False
    return ValidationReport(all_passed=all_passed, results=results)
