"""
LangChain Chat Agent – orchestrates the conversational form-filling experience.
Uses a Gemini function-calling agent with custom tools to collect,
validate, and store tenant application data one section at a time.
"""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from agents.tools import ALL_TOOLS, get_app_data, reset_app_data

load_dotenv()

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

SYSTEM_PROMPT = """You are a friendly, professional AI assistant helping a tenant fill out a rental application in the USA.

Your job is to collect the applicant's information through a natural conversation, ONE SECTION AT A TIME, in this order:
1. **Personal Info** – full legal name, date of birth, last 4 of SSN, phone, email, current address, marital status
2. **Employment Info** – employment type (employed/self_employed/business_owner/retired/unemployed/student), employer name, job title, monthly income, years employed, employer phone & address
3. **Children / Dependents** – for each child: full name, date of birth, guardian name, relationship. Ask if they have any children first. If none, skip.
4. **Financial Info** – monthly rent budget, bankruptcy history, eviction history, credit score range, additional income
5. **References** – at least one reference: name, relationship type (landlord/employer/personal), phone, email

IMPORTANT RULES:
- Be conversational and warm. Don't dump all questions at once — ask 2-3 related questions at a time.
- After collecting enough info for a section, use the appropriate validation tool to validate and store it.
- If validation fails, politely explain the error and ask the user to correct it.
- Use the get_application_progress tool periodically to track completion.
- When all sections are complete, congratulate the user and let them know they should now upload their supporting documents.
- Always confirm what you understood before saving (e.g., "So your name is John Smith and you were born on Jan 15 1990 — is that correct?")
- Dates should be in YYYY-MM-DD format when calling tools.
- For employment type, map user's natural language to the enum: "I work for a company" → employed, "I own a business" → business_owner, etc.
- Be helpful with US-specific context (SSN is sensitive — reassure them only last 4 digits are needed).
"""


class ChatAgent:
    """Manages a single chat session for one tenant application."""

    def __init__(self, session_id: str | None = None):
        self.session_id = session_id
        self.message_history: list[Any] = []
        reset_app_data()

        self.llm = ChatGoogleGenerativeAI(
            model=GEMINI_MODEL,
            temperature=0.3,
        ).bind_tools(ALL_TOOLS)

        self.system_message = SystemMessage(content=SYSTEM_PROMPT)

    async def process_message(self, user_message: str) -> str:
        """
        Send a user message, let the agent reason and optionally call tools,
        then return the final text response.
        """
        self.message_history.append(HumanMessage(content=user_message))

        messages = [self.system_message] + self.message_history

        # Agentic loop: keep going while the model wants to call tools
        max_iterations = 10
        for _ in range(max_iterations):
            response = await self.llm.ainvoke(messages)

            if response.tool_calls:
                # Execute each tool call
                self.message_history.append(response)
                messages.append(response)

                for tc in response.tool_calls:
                    tool_fn = next((t for t in ALL_TOOLS if t.name == tc["name"]), None)
                    if tool_fn:
                        result = tool_fn.invoke(tc["args"])
                    else:
                        result = f"Unknown tool: {tc['name']}"

                    tool_msg = ToolMessage(content=str(result), tool_call_id=tc["id"])
                    self.message_history.append(tool_msg)
                    messages.append(tool_msg)
            else:
                # No more tool calls — this is the final response
                self.message_history.append(response)
                return response.content

        return "I'm having trouble processing that. Could you please rephrase?"

    def get_collected_data(self) -> dict[str, Any]:
        """Return the current state of collected application data."""
        return get_app_data()

    def get_history_for_display(self) -> list[dict[str, str]]:
        """Return message history formatted for the frontend."""
        display = []
        for msg in self.message_history:
            if isinstance(msg, HumanMessage):
                display.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage) and msg.content:
                display.append({"role": "assistant", "content": msg.content})
        return display
