"""
Document service – handles file uploads and AI-powered data extraction.
Uses Google Gemini Vision to analyze document images and extract structured data.
"""

from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from models.tenant import DocType, Document

load_dotenv()

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")


def _ensure_upload_dir() -> Path:
    p = Path(UPLOAD_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


async def save_uploaded_file(file_bytes: bytes, original_filename: str) -> str:
    """Save an uploaded file and return the server-side path."""
    upload_dir = _ensure_upload_dir()
    ext = Path(original_filename).suffix or ".jpg"
    filename = f"{uuid.uuid4()}{ext}"
    path = upload_dir / filename
    path.write_bytes(file_bytes)
    return str(path)


def _encode_image(file_path: str) -> str:
    """Base64-encode an image file for the vision API."""
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def _get_mime_type(file_path: str) -> str:
    """Guess the MIME type from file extension."""
    ext = Path(file_path).suffix.lower()
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
        ".pdf": "application/pdf",
    }
    return mime_map.get(ext, "image/jpeg")


# ── Extraction prompts per document type ────────────────────────────────────────

EXTRACTION_PROMPTS: dict[DocType, str] = {
    DocType.PAY_STUB: """Analyze this pay stub image and extract the following fields as JSON:
{
    "employee_name": "full name of the employee",
    "employer_name": "name of the employer / company",
    "pay_period": "pay period dates",
    "gross_pay": "gross pay amount",
    "net_pay": "net pay amount",
    "pay_frequency": "weekly/biweekly/monthly"
}
Return ONLY valid JSON, no extra text.""",

    DocType.BIRTH_CERTIFICATE: """Analyze this birth certificate image and extract the following fields as JSON:
{
    "child_name": "full name of the child",
    "date_of_birth": "child's date of birth",
    "guardian_name": "name of the parent/guardian listed",
    "second_guardian_name": "name of the second parent/guardian if present",
    "place_of_birth": "city/state of birth"
}
Return ONLY valid JSON, no extra text.""",

    DocType.DRIVERS_LICENSE: """Analyze this ID / driver's license image and extract the following fields as JSON:
{
    "full_name": "full legal name on the ID",
    "date_of_birth": "date of birth",
    "address": "address on the ID",
    "id_number": "license or ID number",
    "expiration_date": "expiration date"
}
Return ONLY valid JSON, no extra text.""",

    DocType.EMPLOYMENT_LETTER: """Analyze this employment letter / verification image and extract the following fields as JSON:
{
    "employee_name": "name of the employee",
    "employer_name": "name of the employer / company",
    "position": "job title / position",
    "start_date": "employment start date",
    "salary": "stated salary or compensation"
}
Return ONLY valid JSON, no extra text.""",
}

DEFAULT_PROMPT = """Analyze this document image and extract all relevant information as a JSON object.
Return ONLY valid JSON, no extra text."""


async def extract_document_data(file_path: str, doc_type: DocType) -> dict[str, Any]:
    """
    Send the document image to Gemini Vision and extract structured data.
    Returns a dict of extracted fields.
    """
    llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL, temperature=0, max_output_tokens=1024)
    b64_image = _encode_image(file_path)
    mime_type = _get_mime_type(file_path)
    prompt = EXTRACTION_PROMPTS.get(doc_type, DEFAULT_PROMPT)

    message = HumanMessage(
        content=[
            {"type": "text", "text": prompt},
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{b64_image}"},
            },
        ]
    )

    response = await llm.ainvoke([message])
    raw = response.content.strip()

    # Strip markdown code fences if the model wraps the JSON
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
        if raw.endswith("```"):
            raw = raw[:-3]
        raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw_response": raw, "error": "Failed to parse structured data"}


def create_document_record(file_path: str, doc_type: DocType, original_filename: str,
                           extracted_data: dict) -> Document:
    """Create a Document model instance."""
    return Document(
        doc_type=doc_type,
        file_path=file_path,
        original_filename=original_filename,
        extracted_data=extracted_data,
        verified=False,
    )
