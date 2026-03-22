/**
 * documents.js – Document Upload & Validation
 * Handles file upload with drag-and-drop, document type selection,
 * AI extraction display, and cross-field validation.
 */

let selectedDocType = 'pay_stub';
let uploadedDocs = [];

// ── Initialize ──────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    const sessionId = getSessionId();
    if (!sessionId) {
        document.getElementById('noSessionWarning').style.display = 'block';
        document.getElementById('uploadSection').style.display = 'none';
        return;
    }

    document.getElementById('noSessionWarning').style.display = 'none';
    document.getElementById('uploadSection').style.display = 'block';

    loadExistingDocs();
});

// ── Drag & Drop ─────────────────────────────────────────────────────────────
// Replaced by specific document uploads in the new checklist UI
function triggerSpecificUploadDoc(docType) {
    const sessionId = getSessionId();
    if (!sessionId) {
        showToast('No active session. Please start the form first.', 'error');
        return;
    }
    
    const input = document.getElementById('specificFileInputDoc');
    if (!input) return;
    
    input.onchange = null;
    input.value = '';
    
    input.onchange = (e) => {
        if (e.target.files.length > 0) {
            uploadSpecificFile(docType, e.target.files[0]);
        }
    };
    
    input.click();
}

// ── Upload File ─────────────────────────────────────────────────────────────

async function uploadSpecificFile(docType, file) {
    const sessionId = getSessionId();
    if (!sessionId) {
        showToast('No active session', 'error');
        return;
    }

    // Show progress
    document.getElementById('uploadProgress').style.display = 'block';

    const formData = new FormData();
    formData.append('session_id', sessionId);
    formData.append('doc_type', docType);
    formData.append('file', file);

    try {
        const result = await apiUpload('/documents/upload', formData);

        showToast(`${formatDocType(docType)} uploaded & analyzed!`, 'success');
        uploadedDocs.push({
            doc_id: result.doc_id,
            doc_type: result.doc_type,
            filename: file.name,
            extracted_data: result.extracted_data,
        });

        const row = document.getElementById(`row_${docType}_doc`);
        if (row) {
            row.classList.add('uploaded');
            row.querySelector('.btn').textContent = 'Uploaded ✓';
            row.querySelector('.btn').classList.replace('btn-secondary', 'btn-success');
        }

        renderDocList();
        document.getElementById('runValidationBtn').disabled = false;

    } catch (err) {
        showToast('Upload failed: ' + err.message, 'error');
    } finally {
        document.getElementById('uploadProgress').style.display = 'none';
    }
}

// ── Load Existing Docs ──────────────────────────────────────────────────────

async function loadExistingDocs() {
    const sessionId = getSessionId();
    if (!sessionId) return;

    try {
        const docs = await apiGet(`/documents/${sessionId}`);
        if (docs.length > 0) {
            uploadedDocs = docs.map(d => ({
                doc_id: d.doc_id,
                doc_type: d.doc_type,
                filename: d.original_filename,
                extracted_data: d.extracted_data,
            }));
            
            // Mark loaded rows visually
            uploadedDocs.forEach(d => {
                const row = document.getElementById(`row_${d.doc_type}_doc`);
                if (row) {
                    row.classList.add('uploaded');
                    row.querySelector('.btn').textContent = 'Uploaded ✓';
                    row.querySelector('.btn').classList.replace('btn-secondary', 'btn-success');
                }
            });
            
            renderDocList();
            document.getElementById('runValidationBtn').disabled = false;
        }
    } catch (err) {
        // silently fail — session might not exist yet
    }
}

// ── Render Document List ────────────────────────────────────────────────────

function renderDocList() {
    const list = document.getElementById('docList');
    const noMsg = document.getElementById('noDocsMsg');

    if (uploadedDocs.length === 0) {
        noMsg.style.display = 'block';
        return;
    }

    noMsg.style.display = 'none';
    list.innerHTML = '';

    uploadedDocs.forEach(doc => {
        const item = document.createElement('div');
        item.className = 'doc-item';

        const extractedKeys = Object.keys(doc.extracted_data || {}).filter(k => k !== 'error' && k !== 'raw_response');
        const extractedPreview = extractedKeys.slice(0, 3).map(k => {
            const v = doc.extracted_data[k];
            return `<strong>${k.replace(/_/g, ' ')}:</strong> ${escapeHtml(String(v))}`;
        }).join(' · ');

        item.innerHTML = `
            <div class="doc-icon">${getDocIcon(doc.doc_type)}</div>
            <div class="doc-info">
                <div class="doc-name">${escapeHtml(doc.filename || doc.doc_type)}</div>
                <div class="doc-status">${formatDocType(doc.doc_type)}</div>
                ${extractedPreview ? `<div style="font-size: 12px; color: var(--text-muted); margin-top: 4px;">${extractedPreview}</div>` : ''}
            </div>
            <button class="btn btn-secondary" style="font-size: 12px; padding: 6px 12px;" onclick="toggleExtracted('${doc.doc_id}')">
                Details
            </button>
        `;

        // Hidden extracted data panel
        const details = document.createElement('div');
        details.id = `extracted-${doc.doc_id}`;
        details.style.display = 'none';
        details.style.marginTop = '8px';
        details.style.padding = '12px';
        details.style.background = 'rgba(255,255,255,0.03)';
        details.style.borderRadius = '8px';
        details.style.fontSize = '13px';
        details.style.color = 'var(--text-secondary)';

        if (doc.extracted_data && !doc.extracted_data.error) {
            details.innerHTML = '<strong>Extracted Data:</strong><br>' +
                Object.entries(doc.extracted_data)
                    .map(([k, v]) => `• <strong>${k.replace(/_/g, ' ')}:</strong> ${escapeHtml(String(v))}`)
                    .join('<br>');
        } else {
            details.innerHTML = `<span style="color: var(--accent-red);">Extraction failed: ${escapeHtml(doc.extracted_data?.raw_response || 'Unknown error')}</span>`;
        }

        list.appendChild(item);
        list.appendChild(details);
    });
}

function toggleExtracted(docId) {
    const el = document.getElementById(`extracted-${docId}`);
    if (el) {
        el.style.display = el.style.display === 'none' ? 'block' : 'none';
    }
}

function getDocIcon(type) {
    const map = {
        'pay_stub': '💰',
        'birth_certificate': '📜',
        'drivers_license': '🪪',
        'employment_letter': '📋',
        'bank_statement': '🏦',
        'tax_return': '📊',
    };
    return map[type] || '📄';
}

// ── Run Validation ──────────────────────────────────────────────────────────

async function runValidation() {
    const sessionId = getSessionId();
    if (!sessionId) return;

    const btn = document.getElementById('runValidationBtn');
    btn.disabled = true;
    btn.innerHTML = '<div class="spinner" style="width:16px;height:16px;"></div> Running...';

    try {
        const report = await apiPost(`/validation/run/${sessionId}`, {});
        displayValidationResults(report);
    } catch (err) {
        showToast('Validation error: ' + err.message, 'error');
    } finally {
        btn.disabled = false;
        btn.innerHTML = '✓ Run Cross-Field Validation';
    }
}

function displayValidationResults(report) {
    const container = document.getElementById('validationResults');
    const cards = document.getElementById('validationCards');
    container.style.display = 'block';

    // Summary card
    const summaryIcon = report.all_passed ? '✅' : '⚠️';
    const summaryTitle = report.all_passed ? 'All Checks Passed!' : 'Some Checks Failed';
    const summaryClass = report.all_passed ? 'pass' : 'fail';

    let html = `
        <div class="validation-card">
            <div class="validation-header">
                <div class="validation-icon ${summaryClass}">${summaryIcon}</div>
                <div>
                    <div class="validation-title">${summaryTitle}</div>
                    <div class="validation-subtitle">${report.results.length} check(s) performed</div>
                </div>
            </div>
            <div class="check-list">
    `;

    report.results.forEach(result => {
        const status = result.passed ? '✅' : '❌';
        html += `
            <div class="check-item">
                <div class="check-status">${status}</div>
                <div>
                    <div class="check-name">${escapeHtml(result.check_name.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()))}</div>
                    <div class="check-detail">${escapeHtml(result.message)}</div>
                    ${!result.passed ? `
                        <div class="check-detail" style="color: var(--accent-orange); margin-top: 4px;">
                            Expected: "${escapeHtml(result.expected_value || 'N/A')}" — Found: "${escapeHtml(result.found_value || 'N/A')}"
                        </div>
                    ` : ''}
                </div>
            </div>
        `;
    });

    html += '</div></div>';

    if (report.results.length === 0) {
        html = `
            <div class="validation-card">
                <div class="validation-header">
                    <div class="validation-icon fail">ℹ️</div>
                    <div>
                        <div class="validation-title">No Checks to Run</div>
                        <div class="validation-subtitle">Make sure you've filled in the application and uploaded matching documents.</div>
                    </div>
                </div>
            </div>
        `;
    }

    cards.innerHTML = html;
    container.scrollIntoView({ behavior: 'smooth' });
}
