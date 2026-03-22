/**
 * form.js – Traditional Form Mode
 * Handles multi-step form navigation, client-side validation,
 * section submission, document upload, and inline AI verification.
 */

let formSessionId = null;
let currentStep = 1;
const totalSteps = 6;
let childCount = 0;
let refCount = 0;
let formSelectedDocType = 'pay_stub';
let formUploadedDocs = [];

// ── Initialize ──────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', async () => {
    try {
        const data = await apiPost('/form/start', {});
        formSessionId = data.session_id;
        setSessionId(formSessionId);
        setSessionMode('form');
        showToast('Form session started', 'success');
    } catch (err) {
        showToast('Could not connect to server: ' + err.message, 'error');
    }

    // Setup doc upload drag-drop for step 6 is no longer needed 
    // because we use specific file upload buttons now.
});

// ── Step Navigation ─────────────────────────────────────────────────────────

function toggleEmploymentFields() {
    const empType = document.getElementById('employment_type').value;
    const requiresEmployer = ['employed', 'self_employed', 'business_owner'].includes(empType);
    
    document.querySelectorAll('.conditional-emp').forEach(el => {
        el.style.display = requiresEmployer ? 'block' : 'none';
        
        // Also toggle required attribute for employer_name just to be strict if we needed it,
        // but it wasn't required before, so we just clear values if hidden.
        if (!requiresEmployer) {
            const input = el.querySelector('input');
            if (input) input.value = '';
        }
    });
}

function goToStep(step) {
    document.querySelectorAll('.form-section').forEach(s => s.classList.remove('active'));
    document.querySelectorAll('.step').forEach(s => {
        s.classList.remove('active');
    });

    document.getElementById(`section-${step}`).classList.add('active');

    document.querySelectorAll('.step').forEach(s => {
        const stepNum = parseInt(s.dataset.step);
        if (stepNum < step) {
            s.classList.add('complete');
        } else if (stepNum === step) {
            s.classList.add('active');
        }
    });

    currentStep = step;
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function nextStep(fromStep) {
    // Step 6 is documents — no form validation needed
    if (fromStep === 6) return;

    const success = await submitSection(fromStep);
    if (success && fromStep < totalSteps) {
        goToStep(fromStep + 1);
    }
}

function prevStep(fromStep) {
    if (fromStep > 1) {
        goToStep(fromStep - 1);
    }
}

// ── Section Submission ──────────────────────────────────────────────────────

async function submitSection(step) {
    if (!formSessionId) {
        showToast('No active session', 'error');
        return false;
    }

    let section = '';
    let data = {};
    clearErrors();

    try {
        switch (step) {
            case 1:
                section = 'personal_info';
                data = {
                    full_name: val('full_name'),
                    date_of_birth: val('date_of_birth'),
                    ssn_last_four: val('ssn_last_four'),
                    phone: val('phone'),
                    email: val('email'),
                    current_address: val('current_address'),
                    marital_status: val('marital_status'),
                };
                if (!data.full_name) return showFieldError('full_name', 'Name is required');
                if (!data.date_of_birth) return showFieldError('date_of_birth', 'Date of birth is required');
                if (!data.ssn_last_four || data.ssn_last_four.length !== 4) return showFieldError('ssn_last_four', 'Must be exactly 4 digits');
                if (!data.phone) return showFieldError('phone', 'Phone is required');
                if (!data.email) return showFieldError('email', 'Email is required');
                if (!data.current_address) return showFieldError('current_address', 'Address is required');
                break;

            case 2:
                section = 'employment_info';
                data = {
                    employment_type: val('employment_type'),
                    employer_name: val('employer_name') || null,
                    job_title: val('job_title') || null,
                    monthly_income: parseFloat(val('monthly_income')) || 0,
                    years_employed: parseInt(val('years_employed')) || null,
                    employer_phone: val('employer_phone') || null,
                    employer_address: val('employer_address') || null,
                };
                if (!data.employment_type) return showFieldError('employment_type', 'Select employment type');
                if (!data.monthly_income || data.monthly_income <= 0) return showFieldError('monthly_income', 'Income must be greater than 0');
                break;

            case 3:
                section = 'children';
                const children = [];
                document.querySelectorAll('.child-entry').forEach((entry, idx) => {
                    children.push({
                        child_full_name: entry.querySelector('.child-name').value,
                        child_dob: entry.querySelector('.child-dob').value,
                        guardian_name: entry.querySelector('.child-guardian').value,
                        relationship: entry.querySelector('.child-relationship').value || 'parent',
                    });
                });
                data = { children };
                break;

            case 4:
                section = 'financial_info';
                data = {
                    monthly_rent_budget: parseFloat(val('monthly_rent_budget')) || 0,
                    has_bankruptcy: val('has_bankruptcy') === 'true',
                    has_eviction: val('has_eviction') === 'true',
                    credit_score_range: val('credit_score_range') || null,
                    additional_income: parseFloat(val('additional_income')) || null,
                    additional_income_source: val('additional_income_source') || null,
                };
                if (!data.monthly_rent_budget || data.monthly_rent_budget <= 0) return showFieldError('monthly_rent_budget', 'Rent budget is required');
                break;

            case 5:
                section = 'references';
                const refs = [];
                document.querySelectorAll('.reference-entry').forEach((entry) => {
                    refs.push({
                        name: entry.querySelector('.ref-name').value,
                        relationship: entry.querySelector('.ref-relationship').value,
                        phone: entry.querySelector('.ref-phone').value,
                        email: entry.querySelector('.ref-email').value || null,
                    });
                });
                data = { references: refs };
                if (refs.length === 0) {
                    showToast('Please add at least one reference', 'error');
                    return false;
                }
                break;
        }

        const result = await apiPost('/form/submit', {
            session_id: formSessionId,
            section: section,
            data: data,
        });

        if (result.success) {
            showToast(`${section.replace(/_/g, ' ')} saved!`, 'success');
            const stepEl = document.querySelector(`.step[data-step="${step}"]`);
            if (stepEl) stepEl.classList.add('complete');
            return true;
        } else {
            result.errors.forEach(err => showToast(err, 'error', 6000));
            return false;
        }

    } catch (err) {
        showToast('Error: ' + err.message, 'error');
        return false;
    }
}

// ── Final Submit ────────────────────────────────────────────────────────────

async function submitForm() {
    if (formUploadedDocs.length === 0) {
        showToast('Please upload at least one document for verification', 'error');
        return;
    }
    showToast('🎉 Application submitted successfully!', 'success');
    document.getElementById('submitFormBtn').disabled = true;
    document.getElementById('submitFormBtn').innerHTML = '✅ Submitted';
}

// ── Dynamic Children ────────────────────────────────────────────────────────

function addChild() {
    childCount++;
    const list = document.getElementById('childrenList');
    const entry = document.createElement('div');
    entry.className = 'child-entry';
    entry.innerHTML = `
        <div class="child-header">
            <h4>Child #${childCount}</h4>
            <button class="btn-remove-child" onclick="this.closest('.child-entry').remove()" title="Remove">✕</button>
        </div>
        <div class="form-grid">
            <div class="form-group">
                <label>Child's Full Name <span class="required">*</span></label>
                <input type="text" class="form-control child-name" placeholder="Child's full name" required>
            </div>
            <div class="form-group">
                <label>Date of Birth <span class="required">*</span></label>
                <input type="date" class="form-control child-dob" required>
            </div>
            <div class="form-group">
                <label>Guardian Name on Birth Certificate <span class="required">*</span></label>
                <input type="text" class="form-control child-guardian" placeholder="Parent/guardian name">
            </div>
            <div class="form-group">
                <label>Relationship</label>
                <select class="form-control child-relationship">
                    <option value="parent">Parent</option>
                    <option value="guardian">Legal Guardian</option>
                    <option value="other">Other</option>
                </select>
            </div>
        </div>
    `;
    list.appendChild(entry);
}

// ── Dynamic References ──────────────────────────────────────────────────────

function addReference() {
    refCount++;
    const list = document.getElementById('referencesList');
    const entry = document.createElement('div');
    entry.className = 'reference-entry';
    entry.innerHTML = `
        <div class="ref-header">
            <h4>Reference #${refCount}</h4>
            <button class="btn-remove-ref" onclick="this.closest('.reference-entry').remove()" title="Remove">✕</button>
        </div>
        <div class="form-grid">
            <div class="form-group">
                <label>Full Name <span class="required">*</span></label>
                <input type="text" class="form-control ref-name" placeholder="Reference's full name" required>
            </div>
            <div class="form-group">
                <label>Relationship <span class="required">*</span></label>
                <select class="form-control ref-relationship">
                    <option value="landlord">Previous Landlord</option>
                    <option value="employer">Employer</option>
                    <option value="personal">Personal</option>
                </select>
            </div>
            <div class="form-group">
                <label>Phone <span class="required">*</span></label>
                <input type="tel" class="form-control ref-phone" placeholder="(555) 123-4567" required>
            </div>
            <div class="form-group">
                <label>Email</label>
                <input type="email" class="form-control ref-email" placeholder="reference@email.com">
            </div>
        </div>
    `;
    list.appendChild(entry);
}

// ══════════════════════════════════════════════════════════════════════════════
// STEP 6: DOCUMENT UPLOAD & AI VERIFICATION (inline in form)
// ══════════════════════════════════════════════════════════════════════════════

function triggerSpecificUpload(docType) {
    if (!formSessionId) {
        showToast('No active session. Please make sure you started the form.', 'error');
        return;
    }
    
    const input = document.getElementById('specificFileInput');
    if (!input) return;
    
    input.onchange = null;
    input.value = '';
    
    input.onchange = (e) => {
        if (e.target.files.length > 0) {
            uploadSpecificDoc(docType, e.target.files[0]);
        }
    };
    
    input.click();
}

async function uploadSpecificDoc(docType, file) {
    document.getElementById('formUploadProgress').style.display = 'block';

    const formData = new FormData();
    formData.append('session_id', formSessionId);
    formData.append('doc_type', docType);
    formData.append('file', file);

    try {
        const result = await apiUpload('/documents/upload', formData);

        showToast(`${formatDocType(docType)} uploaded & analyzed!`, 'success');
        formUploadedDocs.push({
            doc_id: result.doc_id,
            doc_type: result.doc_type,
            filename: file.name,
            extracted_data: result.extracted_data,
        });

        // Visually mark the specific row as uploaded
        const row = document.getElementById(`row_${docType}`);
        if (row) {
            row.classList.add('uploaded');
            row.querySelector('.btn').textContent = 'Uploaded ✓';
            row.querySelector('.btn').classList.replace('btn-secondary', 'btn-success');
        }

        renderFormDocList();

        // Show validation results immediately
        if (result.validation) {
            displayFormValidation(result.validation);
        }

    } catch (err) {
        showToast('Upload failed: ' + err.message, 'error', 6000);
        
        // Show retry button
        const row = document.getElementById(`row_${docType}`);
        if (row) {
            row.classList.remove('uploaded');
            const btn = row.querySelector('.btn');
            btn.textContent = 'Retry Upload ↻';
            btn.className = 'btn btn-warning'; // Change class entirely to a warning color if added
        }
    } finally {
        document.getElementById('formUploadProgress').style.display = 'none';
    }
}

function renderFormDocList() {
    const list = document.getElementById('formDocList');
    const noMsg = document.getElementById('formNoDocsMsg');

    if (formUploadedDocs.length === 0) {
        noMsg.style.display = 'block';
        return;
    }

    noMsg.style.display = 'none';
    list.innerHTML = '';

    formUploadedDocs.forEach(doc => {
        const item = document.createElement('div');
        item.className = 'doc-item';

        const extractedKeys = Object.keys(doc.extracted_data || {}).filter(k => k !== 'error' && k !== 'raw_response');
        const extractedPreview = extractedKeys.slice(0, 3).map(k => {
            const v = doc.extracted_data[k];
            return `<strong>${k.replace(/_/g, ' ')}:</strong> ${escapeHtml(String(v))}`;
        }).join(' · ');

        const icons = { 'pay_stub': '💰', 'birth_certificate': '📜', 'drivers_license': '🪪', 'employment_letter': '📋', 'bank_statement': '🏦', 'tax_return': '📊' };
        item.innerHTML = `
            <div class="doc-icon">${icons[doc.doc_type] || '📄'}</div>
            <div class="doc-info">
                <div class="doc-name">${escapeHtml(doc.filename)}</div>
                <div class="doc-status">${formatDocType(doc.doc_type)}</div>
                ${extractedPreview ? `<div style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">${extractedPreview}</div>` : ''}
            </div>
        `;
        list.appendChild(item);
    });
}

function displayFormValidation(report) {
    const container = document.getElementById('formValidationResults');
    const cards = document.getElementById('formValidationCards');
    container.style.display = 'block';

    if (!report.results || report.results.length === 0) {
        cards.innerHTML = `
            <div class="validation-card">
                <div class="validation-header">
                    <div class="validation-icon fail">ℹ️</div>
                    <div>
                        <div class="validation-title">No Checks Applicable</div>
                        <div class="validation-subtitle">This document type didn't match any fields in your application to verify against.</div>
                    </div>
                </div>
            </div>
        `;
        return;
    }

    const summaryIcon = report.all_passed ? '✅' : '⚠️';
    const summaryTitle = report.all_passed ? 'All Checks Passed!' : 'Discrepancies Found';
    const summaryClass = report.all_passed ? 'pass' : 'fail';

    let html = `
        <div class="validation-card">
            <div class="validation-header">
                <div class="validation-icon ${summaryClass}">${summaryIcon}</div>
                <div>
                    <div class="validation-title">${summaryTitle}</div>
                    <div class="validation-subtitle">${report.results.length} verification check(s) — comparing your form data against uploaded documents</div>
                </div>
            </div>
            <div class="check-list">
    `;

    report.results.forEach(result => {
        const status = result.passed ? '✅' : '❌';
        const checkLabel = result.check_name
            .replace(/_/g, ' ')
            .replace(/\b\w/g, l => l.toUpperCase());

        html += `
            <div class="check-item">
                <div class="check-status">${status}</div>
                <div>
                    <div class="check-name">${escapeHtml(checkLabel)}</div>
                    <div class="check-detail">${escapeHtml(result.message)}</div>
                    ${!result.passed ? `
                        <div class="check-detail" style="color: var(--accent-orange); margin-top: 4px;">
                            Form value: "${escapeHtml(result.expected_value || 'N/A')}"<br>
                            Document value: "${escapeHtml(result.found_value || 'N/A')}"
                        </div>
                    ` : ''}
                </div>
            </div>
        `;
    });

    html += '</div></div>';
    cards.innerHTML = html;

    // Check if mandatory docs are uploaded AND all verification passed
    const hasID = formUploadedDocs.some(d => d.doc_type === 'drivers_license');
    const hasIncome = formUploadedDocs.some(d => d.doc_type === 'pay_stub');
    const isVerified = report.all_passed;

    const btn = document.getElementById('submitFormBtn');
    const helper = document.getElementById('submitFormHelper');
    
    if (btn && helper) {
        if (hasID && hasIncome && isVerified) {
            btn.disabled = false;
            helper.textContent = '✅ All required documents verified! You may now submit.';
            helper.style.color = 'var(--accent-green)';
        } else if (!hasID || !hasIncome) {
            btn.disabled = true;
            helper.textContent = 'Please upload your ID and Proof of Income to enable submission.';
            helper.style.color = 'var(--text-muted)';
        } else {
            btn.disabled = true;
            helper.textContent = '⚠️ Please correct the discrepancies above before submitting.';
            helper.style.color = 'var(--accent-orange)';
        }
    }
}

// ── Form Helper Chatbot ─────────────────────────────────────────────────────

function toggleHelperChat() {
    const w = document.getElementById('helperWindow');
    if (w.style.display === 'none') {
        w.style.display = 'flex';
        document.getElementById('helperInput').focus();
    } else {
        w.style.display = 'none';
    }
}

async function sendHelperMessage() {
    const input = document.getElementById('helperInput');
    const msg = input.value.trim();
    if (!msg) return;

    // Show user message
    const msgsContainer = document.getElementById('helperMessages');
    const uMsg = document.createElement('div');
    uMsg.className = 'message user';
    uMsg.textContent = msg;
    msgsContainer.appendChild(uMsg);
    
    input.value = '';
    msgsContainer.scrollTop = msgsContainer.scrollHeight;

    // Show typing block
    const loading = document.createElement('div');
    loading.className = 'message assistant';
    loading.innerHTML = '<span style="color: var(--text-muted); font-size: 13px;">Thinking...</span>';
    msgsContainer.appendChild(loading);
    msgsContainer.scrollTop = msgsContainer.scrollHeight;

    try {
        const result = await apiPost('/form/help', { question: msg });
        loading.innerHTML = '<strong>AI Assistant</strong><br>' + escapeHtml(result.answer).replace(/\n/g, '<br>').replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    } catch (err) {
        loading.innerHTML = '<span style="color: var(--accent-red);">Failed to reach assistant.</span>';
    }
    
    msgsContainer.scrollTop = msgsContainer.scrollHeight;
}

// Add enter key support
document.addEventListener('DOMContentLoaded', () => {
    const helperInput = document.getElementById('helperInput');
    if (helperInput) {
        helperInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                e.preventDefault();
                sendHelperMessage();
            }
        });
    }
    
    // Setup doc upload is no longer needed 
    // because we use specific file upload buttons now.
});

// ── Utilities ───────────────────────────────────────────────────────────────

function val(id) {
    const el = document.getElementById(id);
    return el ? el.value.trim() : '';
}

function showFieldError(fieldId, message) {
    const group = document.getElementById(fieldId)?.closest('.form-group');
    if (group) {
        group.classList.add('has-error');
        const errEl = document.getElementById(`err-${fieldId}`);
        if (errEl) {
            errEl.textContent = message;
            errEl.style.display = 'block';
        }
        document.getElementById(fieldId)?.classList.add('error');
    }
    showToast(message, 'error');
    return false;
}

function clearErrors() {
    document.querySelectorAll('.form-group.has-error').forEach(g => g.classList.remove('has-error'));
    document.querySelectorAll('.error-message').forEach(e => { e.style.display = 'none'; });
    document.querySelectorAll('.form-control.error').forEach(c => c.classList.remove('error'));
}
