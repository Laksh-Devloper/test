/**
 * chat.js – AI Agent Chat Mode
 * Handles the chat session, sending messages, displaying responses,
 * and updating the progress sidebar.
 */

let chatSessionId = null;
let isWaiting = false;

const chatMessages = document.getElementById('chatMessages');
const chatInput = document.getElementById('chatInput');
const sendBtn = document.getElementById('sendBtn');

// ── Initialize ──────────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    startChatSession();

    // Send on Enter
    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    sendBtn.addEventListener('click', sendMessage);

    // Chat document upload
    const chatFileInput = document.getElementById('chatFileInput');
    if (chatFileInput) {
        chatFileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                uploadChatDoc(e.target.files[0]);
                chatFileInput.value = ''; // reset
            }
        });
    }
});

async function startChatSession() {
    addMessage('assistant', '🔄 Starting your AI-assisted application...');
    setInputEnabled(false);

    try {
        const data = await apiPost('/chat/start', {});
        chatSessionId = data.session_id;
        setSessionId(chatSessionId);
        setSessionMode('chat');

        // Clear the loading message and show the greeting
        chatMessages.innerHTML = '';
        addMessage('assistant', data.message);
        setInputEnabled(true);
        chatInput.focus();
    } catch (err) {
        chatMessages.innerHTML = '';
        addMessage('assistant', `❌ Failed to start chat session. Please make sure the backend server is running.\n\nError: ${err.message}`);
        showToast('Could not connect to server', 'error');
    }
}

// ── Send Message ────────────────────────────────────────────────────────────

async function sendMessage() {
    const text = chatInput.value.trim();
    if (!text || isWaiting || !chatSessionId) return;

    addMessage('user', text);
    chatInput.value = '';
    setInputEnabled(false);
    showTypingIndicator();

    try {
        const data = await apiPost('/chat/message', {
            session_id: chatSessionId,
            message: text,
        });

        hideTypingIndicator();
        addMessage('assistant', data.reply);

        // Update progress sidebar
        if (data.progress && data.progress.completed_sections) {
            updateProgress(data.progress.completed_sections);
        }

        setInputEnabled(true);
        chatInput.focus();
    } catch (err) {
        hideTypingIndicator();
        addMessage('assistant', `⚠️ Something went wrong: ${err.message}`);
        setInputEnabled(true);
        showToast('Failed to get response', 'error');
    }
}

// ── UI Helpers ──────────────────────────────────────────────────────────────

function addMessage(role, content) {
    const div = document.createElement('div');
    div.className = `message ${role}`;

    const label = document.createElement('div');
    label.className = 'message-label';
    label.textContent = role === 'user' ? 'You' : 'AI Assistant';

    const body = document.createElement('div');
    // Support basic markdown-like formatting
    body.innerHTML = formatMessageContent(content);

    div.appendChild(label);
    div.appendChild(body);
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function formatMessageContent(text) {
    // Basic formatting: bold, line breaks
    return escapeHtml(text)
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>');
}

function showTypingIndicator() {
    isWaiting = true;
    const indicator = document.createElement('div');
    indicator.className = 'typing-indicator';
    indicator.id = 'typingIndicator';
    indicator.innerHTML = '<span></span><span></span><span></span>';
    chatMessages.appendChild(indicator);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function hideTypingIndicator() {
    isWaiting = false;
    const indicator = document.getElementById('typingIndicator');
    if (indicator) indicator.remove();
}

function setInputEnabled(enabled) {
    chatInput.disabled = !enabled;
    sendBtn.disabled = !enabled;
    if (enabled) {
        chatInput.classList.remove('disabled');
    } else {
        chatInput.classList.add('disabled');
    }
}

// ── Progress Sidebar ────────────────────────────────────────────────────────

const sectionIds = ['personal_info', 'employment_info', 'children', 'financial_info', 'references'];
const sectionDomIds = ['prog-personal', 'prog-employment', 'prog-children', 'prog-financial', 'prog-references'];

function updateProgress(completedSections) {
    let foundActive = false;

    sectionDomIds.forEach((domId, idx) => {
        const item = document.getElementById(domId);
        const dot = item.querySelector('.progress-dot');
        const sectionKey = sectionIds[idx];

        dot.classList.remove('complete', 'active');
        item.classList.remove('complete');

        if (completedSections.includes(sectionKey)) {
            dot.classList.add('complete');
            item.classList.add('complete');
        } else if (!foundActive) {
            dot.classList.add('active');
            foundActive = true;
        }
    });

    // Check if all done — enable documents
    if (sectionIds.every(s => completedSections.includes(s))) {
        const docDot = document.querySelector('#prog-documents .progress-dot');
        docDot.classList.add('active');
        addMessage('assistant', '🎉 All information collected! You can now attach your documents using the 📎 icon below for instant verification.');
    }
}

// ── Document Upload ─────────────────────────────────────────────────────────

async function uploadChatDoc(file) {
    if (!chatSessionId) return;
    
    document.getElementById('chatDocTypeSelector').style.display = 'none';
    const docType = document.getElementById('chatDocType').value;
    
    addMessage('user', `📎 Uploaded document: **${file.name}**`);
    showTypingIndicator();
    
    const formData = new FormData();
    formData.append('session_id', chatSessionId);
    formData.append('doc_type', docType);
    formData.append('file', file);
    
    try {
        const result = await apiUpload('/documents/upload', formData);
        hideTypingIndicator();
        
        let reply = `✅ I've analyzed your **${formatDocType(result.doc_type)}**.\n\n`;
        
        // Show validation results
        if (result.validation && result.validation.results && result.validation.results.length > 0) {
            reply += "### 🔍 Verification Results:\n";
            result.validation.results.forEach(res => {
                const icon = res.passed ? '✅' : '❌';
                const name = res.check_name.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
                reply += `${icon} **${name}**: ${res.message}\n`;
                if (!res.passed) {
                    reply += `   *Expected: "${res.expected_value || 'N/A'}" — Found: "${res.found_value || 'N/A'}"*\n`;
                }
            });
            
            if (result.validation.all_passed) {
                reply += "\n🎉 **All checks passed!** The document perfectly matches your application.";
            } else {
                reply += "\n⚠️ **Some discrepancies found.** Please review the mismatched information.";
            }
        } else {
            reply += "I couldn't find any specific fields in this document to cross-check against your application data yet. Make sure you've filled out the related sections first!";
        }
        
        addMessage('assistant', reply);
        
        // Update documents progress
        const docProg = document.querySelector('#prog-documents .progress-dot');
        if (docProg) {
            docProg.classList.add('active');
            document.getElementById('prog-documents').classList.add('active');
        }
        
    } catch (err) {
        hideTypingIndicator();
        addMessage('assistant', `❌ Failed to process document: ${err.message}`);
    }
}
