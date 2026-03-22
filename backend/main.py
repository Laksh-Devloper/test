"""
FastAPI backend for the Hybrid Tenant Application System.
Serves both the AI chat agent and the traditional form submission endpoints,
plus document upload with AI extraction and cross-field validation.
"""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from agents.chat_agent import ChatAgent
from models.tenant import (
    ChildInfo,
    DocType,
    EmploymentInfo,
    FinancialInfo,
    PersonalInfo,
    Reference,
    TenantApplication,
)
from services import storage_service, validation_service
from services.document_service import (
    create_document_record,
    extract_document_data,
    save_uploaded_file,
)

load_dotenv()

app = FastAPI(title="Tenant Application System", version="1.0.0")

# CORS – allow the frontend (served separately or via file://)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve frontend static files
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


# ── In-memory session store ────────────────────────────────────────────────────
# Maps session_id → ChatAgent (for AI chat mode)
# Maps session_id → TenantApplication (for form mode)

_chat_sessions: dict[str, ChatAgent] = {}
_form_sessions: dict[str, TenantApplication] = {}

def get_tenant_app(session_id: str) -> Optional[TenantApplication]:
    """Retrieve application from memory, or fallback to SQLite DB."""
    app_data = _form_sessions.get(session_id)
    if app_data:
        return app_data
    # Fallback to local db if memory was cleared (e.g. during dev reload)
    db_app = storage_service.load_application(session_id)
    if db_app:
        _form_sessions[session_id] = db_app
        return db_app
    return None


# ── Request / Response schemas ──────────────────────────────────────────────────

class ChatStartResponse(BaseModel):
    session_id: str
    message: str


class ChatMessageRequest(BaseModel):
    session_id: str
    message: str


class ChatMessageResponse(BaseModel):
    reply: str
    progress: dict[str, Any] = {}


class FormSubmitRequest(BaseModel):
    session_id: str
    section: str  # "personal_info" | "employment_info" | "children" | "financial_info" | "references"
    data: dict[str, Any]


class FormSubmitResponse(BaseModel):
    success: bool
    message: str
    errors: list[str] = []


class FormHelpRequest(BaseModel):
    question: str


class FormHelpResponse(BaseModel):
    answer: str


class ValidationReportResponse(BaseModel):
    all_passed: bool
    results: list[dict[str, Any]]


# ══════════════════════════════════════════════════════════════════════════════
# CHAT ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/chat/start", response_model=ChatStartResponse)
async def chat_start():
    """Start a new AI chat session."""
    session_id = str(uuid.uuid4())
    agent = ChatAgent(session_id=session_id)
    _chat_sessions[session_id] = agent

    # Also create a backing TenantApplication for this session
    _form_sessions[session_id] = TenantApplication(application_id=session_id, mode="chat")

    # Send the first greeting
    greeting = await agent.process_message(
        "Hi, I'd like to start my rental application."
    )

    return ChatStartResponse(session_id=session_id, message=greeting)


@app.post("/api/chat/message", response_model=ChatMessageResponse)
async def chat_message(req: ChatMessageRequest):
    """Send a message to the AI chat agent and get a reply."""
    agent = _chat_sessions.get(req.session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Chat session not found")

    reply = await agent.process_message(req.message)
    progress = agent.get_collected_data()

    # Sync collected data to the TenantApplication
    _sync_chat_data_to_app(req.session_id, progress)

    return ChatMessageResponse(reply=reply, progress=progress)


@app.get("/api/chat/history/{session_id}")
async def chat_history(session_id: str):
    """Retrieve the chat message history for display."""
    agent = _chat_sessions.get(session_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return agent.get_history_for_display()


def _sync_chat_data_to_app(session_id: str, chat_data: dict[str, Any]) -> None:
    """Sync the in-memory chat agent data into the TenantApplication model."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        return

    try:
        if chat_data.get("personal_info"):
            tenant_app.personal_info = PersonalInfo(**chat_data["personal_info"])
    except (ValidationError, Exception):
        pass

    try:
        if chat_data.get("employment_info"):
            tenant_app.employment_info = EmploymentInfo(**chat_data["employment_info"])
    except (ValidationError, Exception):
        pass

    try:
        if chat_data.get("children"):
            tenant_app.children = [ChildInfo(**c) for c in chat_data["children"]]
    except (ValidationError, Exception):
        pass

    try:
        if chat_data.get("financial_info"):
            tenant_app.financial_info = FinancialInfo(**chat_data["financial_info"])
    except (ValidationError, Exception):
        pass

    try:
        if chat_data.get("references"):
            tenant_app.references = [Reference(**r) for r in chat_data["references"]]
    except (ValidationError, Exception):
        pass


# ══════════════════════════════════════════════════════════════════════════════
# FORM ENDPOINTS (Traditional mode)
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/form/start")
async def form_start():
    """Start a new form-mode session."""
    session_id = str(uuid.uuid4())
    _form_sessions[session_id] = TenantApplication(application_id=session_id, mode="form")
    return {"session_id": session_id}


@app.post("/api/form/submit", response_model=FormSubmitResponse)
async def form_submit(req: FormSubmitRequest):
    """Submit one section of the traditional form."""
    tenant_app = get_tenant_app(req.session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Form session not found")

    errors: list[str] = []

    try:
        if req.section == "personal_info":
            tenant_app.personal_info = PersonalInfo(**req.data)
        elif req.section == "employment_info":
            tenant_app.employment_info = EmploymentInfo(**req.data)
        elif req.section == "children":
            children_list = req.data.get("children", [])
            tenant_app.children = [ChildInfo(**c) for c in children_list]
        elif req.section == "financial_info":
            tenant_app.financial_info = FinancialInfo(**req.data)
        elif req.section == "references":
            refs_list = req.data.get("references", [])
            tenant_app.references = [Reference(**r) for r in refs_list]
        else:
            raise HTTPException(status_code=400, detail=f"Unknown section: {req.section}")
    except ValidationError as e:
        for err in e.errors():
            field = " → ".join(str(x) for x in err["loc"])
            errors.append(f"{field}: {err['msg']}")
        return FormSubmitResponse(success=False, message="Validation failed", errors=errors)

    # Persist
    storage_service.save_application(tenant_app)

    return FormSubmitResponse(success=True, message=f"Section '{req.section}' saved successfully.")


@app.get("/api/form/data/{session_id}")
async def form_get_data(session_id: str):
    """Retrieve current form data for a session."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Form session not found")
    return tenant_app.model_dump(mode="json")


@app.post("/api/form/help", response_model=FormHelpResponse)
async def form_help(req: FormHelpRequest):
    """Provide helpful localized AI answers for traditional form inputs."""
    from langchain_google_genai import ChatGoogleGenerativeAI
    from langchain_core.messages import SystemMessage, HumanMessage
    import os
    
    llm = ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
        temperature=0.3
    )
    
    system_prompt = (
        "You are a helpful assistant for a tenant application system. "
        "The user is filling out a traditional multi-step form and has a question "
        "about what to fill in a specific field, or how to provide certain information. "
        "Keep your answer concise, friendly, and practical. Formatting with markdown is allowed. "
        "Do not ask follow-up questions."
    )
    
    try:
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=req.question)
        ])
        return FormHelpResponse(answer=response.content)
    except Exception as e:
        return FormHelpResponse(answer=f"Sorry, I am having trouble connecting to the AI. {e}")


# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENT ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/documents/upload")
async def upload_document(
    session_id: str = Form(...),
    doc_type: str = Form(...),
    file: UploadFile = File(...),
):
    """Upload a document and extract data using AI Vision."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Session not found")

    # Validate doc_type
    try:
        dtype = DocType(doc_type)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid doc_type: {doc_type}. Use one of: {[e.value for e in DocType]}")

    # Save the file
    file_bytes = await file.read()
    file_path = await save_uploaded_file(file_bytes, file.filename or "document.jpg")

    # Extract data using AI
    extracted = await extract_document_data(file_path, dtype)

    # Ensure the extraction actually yielded useable data
    data_keys = [k for k in extracted.keys() if k not in ("error", "raw_response")]
    is_empty = all(extracted.get(k) is None or str(extracted.get(k)).strip().lower() in ("null", "n/a", "") for k in data_keys)
    
    if is_empty or "error" in extracted:
        raise HTTPException(
            status_code=400, 
            detail="Document extraction failed. The image was unreadable, blurry, or incorrect. Please re-upload a clear image of your document."
        )

    # Create document record
    doc_record = create_document_record(
        file_path=file_path,
        doc_type=dtype,
        original_filename=file.filename or "document",
        extracted_data=extracted,
    )

    tenant_app.documents.append(doc_record)

    # Auto-run cross-field validation after every upload
    report = validation_service.validate_application(tenant_app)
    tenant_app.validation_report = report
    storage_service.save_application(tenant_app)

    return {
        "doc_id": doc_record.doc_id,
        "doc_type": dtype.value,
        "extracted_data": extracted,
        "validation": report.model_dump(),
        "message": "Document uploaded and analyzed successfully.",
    }


@app.get("/api/documents/{session_id}")
async def get_documents(session_id: str):
    """List all uploaded documents for a session."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Session not found")
    return [doc.model_dump(mode="json") for doc in tenant_app.documents]


# ══════════════════════════════════════════════════════════════════════════════
# VALIDATION ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/api/validation/run/{session_id}")
async def run_validation(session_id: str):
    """Run cross-field validation between form data and uploaded documents."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Session not found")

    if not tenant_app.documents:
        raise HTTPException(status_code=400, detail="No documents uploaded yet")

    report = validation_service.validate_application(tenant_app)
    tenant_app.validation_report = report
    storage_service.save_application(tenant_app)

    return report.model_dump()


@app.get("/api/validation/report/{session_id}")
async def get_validation_report(session_id: str):
    """Get the latest validation report."""
    tenant_app = get_tenant_app(session_id)
    if not tenant_app:
        raise HTTPException(status_code=404, detail="Session not found")
    if not tenant_app.validation_report:
        return {"message": "No validation has been run yet."}
    return tenant_app.validation_report.model_dump()


# ══════════════════════════════════════════════════════════════════════════════
# HEALTH
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "1.0.0"}
