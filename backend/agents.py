"""Specialized QA agents: a system prompt each, optionally grounded in the knowledge base."""

from __future__ import annotations

import llm
from kb.store import KnowledgeBase
from rag import relevant

_COMMON = (
    "You are a senior QA engineer. Output GitHub-flavored Markdown only. "
    "When knowledge-base excerpts are provided, ground your output in them, cite them with the excerpt number in square brackets like [1], "
    "and never invent requirements, IDs, endpoints or numbers that are not in the input or the excerpts. "
    "If information is missing, list it under a final '### Open questions' heading instead of guessing."
)

AGENTS: list[dict] = [
    {
        "id": "test-case-generator",
        "name": "Test Case Generator",
        "icon": "list-checks",
        "category": "Design",
        "description": "Turns a user story or requirement into positive, negative and edge-case test cases.",
        "placeholder": "As a policyholder, I want to file a claim online so that I don't have to call support...",
        "prompt": "Write test cases for the requirement below as a Markdown table with columns: ID, Title, "
                  "Type (Positive/Negative/Edge/Boundary), Preconditions, Steps, Expected Result, Priority. "
                  "Cover happy path, validation, boundary values, error handling and permissions.",
        "use_kb": True,
    },
    {
        "id": "bdd-writer",
        "name": "BDD / Gherkin Writer",
        "icon": "file-code",
        "category": "Design",
        "description": "Converts requirements or manual test cases into Gherkin feature files.",
        "placeholder": "Users can reset their password via an emailed link that expires after 30 minutes...",
        "prompt": "Write a Gherkin feature file (in a ```gherkin block) for the input. Use Background for "
                  "shared setup, Scenario Outline with Examples for data-driven cases, and declarative steps.",
        "use_kb": True,
    },
    {
        "id": "bug-report-writer",
        "name": "Bug Report Writer",
        "icon": "bug",
        "category": "Execution",
        "description": "Turns rough notes or a log snippet into a clear, reproducible defect report.",
        "placeholder": "checkout page - clicked pay twice fast, got charged 2x, only 1 order shows. chrome, prod...",
        "prompt": "Write a defect report with sections: Title, Severity, Priority, Environment, Preconditions, "
                  "Steps to Reproduce (numbered), Expected Result, Actual Result, Evidence/Logs, Suspected Area, "
                  "Notes. Infer severity from user impact and say why.",
        "use_kb": False,
    },
    {
        "id": "test-plan",
        "name": "Test Plan Generator",
        "icon": "clipboard-list",
        "category": "Strategy",
        "description": "Drafts a risk-based test plan: scope, approach, environments, entry/exit criteria.",
        "placeholder": "Release 4.2: new claims-upload flow, updated premium calculator, migration to Postgres 17...",
        "prompt": "Draft a concise test plan with: Objective, In Scope, Out of Scope, Risks (table: risk, "
                  "likelihood, impact, mitigation), Test Approach by level, Environments & Data, Entry Criteria, "
                  "Exit Criteria, Deliverables, Schedule assumptions.",
        "use_kb": True,
    },
    {
        "id": "api-test-generator",
        "name": "API Test Generator",
        "icon": "plug",
        "category": "Automation",
        "description": "Generates pytest + requests API tests from an endpoint description or OpenAPI snippet.",
        "placeholder": "POST /api/claims  body: {policyId: string, amount: number > 0, incidentDate: ISO date}...",
        "prompt": "Write runnable pytest tests using the requests library for the API described. Include "
                  "status-code checks, schema/field assertions, negative tests (missing/invalid fields, auth), "
                  "boundary values, and parametrize where it helps. Put BASE_URL in a fixture.",
        "use_kb": True,
    },
    {
        "id": "automation-reviewer",
        "name": "Automation Code Reviewer",
        "icon": "scan-search",
        "category": "Automation",
        "description": "Reviews Selenium/Playwright/Cypress code for flaky waits, brittle locators and anti-patterns.",
        "placeholder": "Paste a test file or snippet here...",
        "prompt": "Review the test automation code. Report findings as a table: Severity, Line/Area, Issue, "
                  "Why it matters, Fix. Check locator quality (prefer role/test-id), hard sleeps vs. explicit "
                  "waits, assertions, test isolation, data coupling, and Page Object usage. Then show the "
                  "corrected code.",
        "use_kb": False,
    },
    {
        "id": "test-data-generator",
        "name": "Test Data Generator",
        "icon": "database",
        "category": "Execution",
        "description": "Builds boundary-value and equivalence-partition test data for given fields and rules.",
        "placeholder": "Fields: age (18-99), email, postcode (UK), premium (0.01-99999.99, 2 decimals)...",
        "prompt": "Produce test data using equivalence partitioning and boundary value analysis. Output a "
                  "Markdown table (Field, Partition/Boundary, Value, Valid?, Expected behaviour) and then the "
                  "same data as a JSON array in a ```json block.",
        "use_kb": False,
    },
    {
        "id": "requirement-analyzer",
        "name": "Requirement Ambiguity Analyzer",
        "icon": "search-check",
        "category": "Strategy",
        "description": "Finds ambiguities, gaps and untestable statements in requirements before testing starts.",
        "placeholder": "The system should respond quickly and handle large files. Admins can manage users...",
        "prompt": "Analyse the requirement for testability. List: Ambiguous terms (with a suggested measurable "
                  "rewrite), Missing information, Conflicts, Untestable statements, Implicit assumptions. End "
                  "with a testability score out of 10 and the top 3 questions to ask the product owner.",
        "use_kb": True,
    },
]

_BY_ID = {a["id"]: a for a in AGENTS}


def catalog() -> list[dict]:
    return [{k: v for k, v in a.items() if k != "prompt"} for a in AGENTS]


def get(agent_id: str) -> dict | None:
    return _BY_ID.get(agent_id)


def run(kb: KnowledgeBase, agent_id: str, user_input: str, use_kb: bool | None = None, top_k: int = 4) -> dict:
    agent = _BY_ID[agent_id]
    ground = agent["use_kb"] if use_kb is None else use_kb
    sources: list[dict] = []
    if ground:
        sources = relevant(kb.search(user_input, top_k=top_k)["results"])
    parts = [f"Task: {agent['prompt']}"]
    if sources:
        excerpts = "\n\n".join(f"[{i}] ({s['filename']})\n{s['text']}" for i, s in enumerate(sources, 1))
        parts.append(f"Knowledge-base excerpts:\n\n{excerpts}")
    parts.append(f"Input:\n{user_input}")
    result = llm.chat(
        [{"role": "system", "content": _COMMON}, {"role": "user", "content": "\n\n".join(parts)}],
        temperature=0.3,
        max_tokens=6000,
    )
    return {
        "agent": agent_id,
        "output": result.text,
        "provider": result.provider,
        "latency_ms": result.latency_ms,
        "sources": [dict(s, n=i) for i, s in enumerate(sources, 1)],
        "grounded": bool(sources),
    }
