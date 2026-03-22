/**
 * app.js – Shared utilities for the Tenant Application frontend.
 * Handles API communication, toast notifications, and session management.
 */

const API_BASE = 'http://localhost:8000/api';

// ── Session Management ──────────────────────────────────────────────────────

function getSessionId() {
    return localStorage.getItem('tenant_session_id');
}

function setSessionId(id) {
    localStorage.setItem('tenant_session_id', id);
}

function getSessionMode() {
    return localStorage.getItem('tenant_session_mode') || '';
}

function setSessionMode(mode) {
    localStorage.setItem('tenant_session_mode', mode);
}

function clearSession() {
    localStorage.removeItem('tenant_session_id');
    localStorage.removeItem('tenant_session_mode');
}

// ── API Helpers ─────────────────────────────────────────────────────────────

async function apiGet(path) {
    const res = await fetch(`${API_BASE}${path}`);
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Request failed');
    }
    return res.json();
}

async function apiPost(path, body) {
    const res = await fetch(`${API_BASE}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Request failed');
    }
    return res.json();
}

async function apiUpload(path, formData) {
    const res = await fetch(`${API_BASE}${path}`, {
        method: 'POST',
        body: formData,
    });
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || 'Upload failed');
    }
    return res.json();
}

// ── Toast Notifications ─────────────────────────────────────────────────────

function showToast(message, type = 'info', duration = 4000) {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;

    const icons = { success: '✅', error: '❌', info: 'ℹ️' };
    toast.innerHTML = `<span>${icons[type] || ''}</span> ${message}`;

    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100px)';
        toast.style.transition = 'all 0.3s ease';
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

// ── Utility ─────────────────────────────────────────────────────────────────

function formatDocType(type) {
    const map = {
        'pay_stub': '💰 Pay Stub',
        'birth_certificate': '📜 Birth Certificate',
        'drivers_license': '🪪 ID / License',
        'employment_letter': '📋 Employment Letter',
        'bank_statement': '🏦 Bank Statement',
        'tax_return': '📊 Tax Return',
        'other': '📄 Other',
    };
    return map[type] || type;
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
