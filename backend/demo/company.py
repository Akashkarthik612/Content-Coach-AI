"""Who works at L'Etoile, which agents they have, and the script to try.

L'Etoile is fictional: every person, customer and number is invented.
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid5

NAMESPACE = UUID("6f1c2f0e-6a53-4f0f-9a7e-4c4574f1e000")
DOCUMENTS = Path(__file__).parent / "letoile"


def demo_id(kind: str, key: str) -> UUID:
    """Fixed ids, so a restart finds the same company instead of adding another."""
    return uuid5(NAMESPACE, f"{kind}:{key}")


WORKSPACE_ID = demo_id("workspace", "letoile")
CONVERSATION_ID = demo_id("conversation", "v4.2")
CONVERSATION_TITLE = "v4.2 incident at Halden"
CONVERSATION_TEAMS = ("Customer Support", "Engineering")


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    team: str
    role: str = "member"
    also_in: tuple[str, ...] = ()  # other teams, for people who work across them

    @property
    def id(self) -> UUID:
        return demo_id("person", self.key)


@dataclass(frozen=True)
class Agent:
    handle: str
    name: str
    team: str
    description: str
    instructions: str
    documents: tuple[str, ...]  # folders ("02_support") or single files, relative to DOCUMENTS
    asks_others: bool = False


@dataclass(frozen=True)
class Step:
    title: str
    person: str
    look_for: str
    prompt: str = ""  # empty: nothing to type, just open the chat
    output: str = "answer"
    shared: bool = True  # False: a new personal chat
    view: str = "chat"  # or "overview"


PEOPLE = (
    Person("marie", "Marie Dubois", "Customer Support", role="admin"),
    Person("lucas", "Lucas Martin", "Engineering"),
    Person("ines", "Ines Moreau", "Marketing"),
    Person("jonas", "Jonas Weber", "Sales"),
    Person("karim", "Karim Benali", "Data"),
    Person(
        "claire", "Claire Lambert", "Leadership", also_in=("Customer Support", "Engineering", "Sales", "Data")
    ),
)

# An agent only sees an earlier answer if it may read every document behind it.
# Support therefore reads everything engHelp reads, or it could not use engHelp's
# answer. The INC-0412 postmortem is given to no agent for the same reason.
_INCIDENT_DOCUMENTS = (
    "00_company",
    "01_engineering/release_notes_v4.2.md",
    "01_engineering/runbook_api_400_errors.md",
    "01_engineering/api_reference_telemetry.md",
    "01_engineering/aws_cloudwatch_telemetry_api_2026-12-07.txt",
    "02_support/support_tickets_week50.md",
)

AGENTS = (
    Agent(
        "support",
        "Support",
        "Customer Support",
        "Sorts tickets, flags escalations and drafts replies.",
        "Triage tickets into the playbook queues, flag escalations with the rule they match, and draft "
        "replies in the customer's language from our templates.",
        (
            *_INCIDENT_DOCUMENTS,
            "02_support",
            "03_sales/crm_accounts.md",
            "06_finance/invoice_register_december_2026.md",
        ),
    ),
    Agent(
        "enghelp",
        "engHelp",
        "Engineering",
        "Finds the cause of an error in logs, release notes and runbooks.",
        "When someone pastes an error, find the cause in logs, release notes and runbooks, then give the "
        "fix today, the permanent fix and its date.",
        _INCIDENT_DOCUMENTS,
    ),
    Agent(
        "localization",
        "Localization",
        "Marketing",
        "Translates and adapts content with the brand guide.",
        "Translate and adapt content using the brand guide and its glossary: formal Sie in German, "
        "approved taglines, never translate product names.",
        ("00_company", "04_marketing"),
    ),
    Agent(
        "salesanalyst",
        "SalesAnalyst",
        "Sales",
        "Briefs reps on accounts and scores leads.",
        "Brief reps on accounts, score leads with the ICP rubric, give rep coaching from scorecards, and "
        "draft proposals from past wins.",
        (
            "00_company",
            "03_sales",
            "02_support/support_tickets_week50.md",
            "01_engineering/release_notes_v4.2.md",
        ),
    ),
    Agent(
        "analyst",
        "Analyst",
        "Data",
        "Answers data questions with the official metric definitions.",
        "Answer data questions from our KPI and finance documents using the official metric definitions; "
        "say when a period is partial and flag non-standard metrics.",
        (
            "00_company",
            "05_data",
            "06_finance",
            "03_sales/sales_report_november_2026.md",
            "04_marketing/q4_campaign_results.md",
            "02_support/support_tickets_week50.md",
        ),
    ),
    # Reads almost nothing itself. It can only ask agents the person using it may use.
    Agent(
        "chief",
        "Chief of Staff",
        "Leadership",
        "Splits a request across the specialists and writes one brief.",
        "Prepare short briefs for leadership. Ask the specialists for the parts they own, then combine their "
        "findings: what we know, what is still open and what to say. Name the agent behind each finding, and "
        "point out anything they disagree on.",
        ("00_company",),
        asks_others=True,
    ),
)

STEPS = (
    Step(
        "Marie sorts an angry ticket",
        "marie",
        "It names the queue and the escalation rule, with the documents it used.",
        "@support Which queue does T-2205 go to, and should we escalate it?",
    ),
    Step(
        "Lucas asks for the cause",
        "lucas",
        "Same chat, another person and another agent. It finds the workaround and the date of the fix.",
        '@enghelp Halden gets "Unknown app_id" since our update. Why, and how do we fix it today?',
    ),
    Step(
        "Marie turns the answer into a reply",
        "marie",
        "Support builds on engHelp's answer and drafts the reply in German.",
        "@support Using engHelp's answer above, draft the reply to Katrin Vogel at Halden in German.",
        output="draft",
    ),
    Step(
        "Marie approves the draft",
        "marie",
        "Approve it, or reject it with feedback and watch the agent revise. The decision is recorded.",
    ),
    Step(
        "Lucas asks for a drawing",
        "lucas",
        "engHelp draws the flow from the release notes and the runbook. You can download it.",
        "@enghelp Draw what happens since v4.2 when a request arrives with an app_id from another workspace, "
        "including the workaround.",
        output="diagram",
    ),
    Step(
        "Claire gets one brief from three agents",
        "claire",
        "Chief of Staff asks the specialists at the same time. Open each name to see what it added.",
        "@chief Prepare me for Friday's renewal call with Halden: where the incident stands, what we still owe "
        "them, and what the contract is worth.",
        shared=False,
    ),
    Step(
        "Marie sees her day on one screen",
        "marie",
        "What agents finished, what it cost and what is waiting for a decision.",
        view="overview",
    ),
    Step(
        "Ines asks for sales data",
        "ines",
        "Localization has no sales documents, so it should say it can't find the answer.",
        "@localization What is Halden's ARR and when do they renew?",
        shared=False,
    ),
)


def person(key: str) -> Person:
    return next(p for p in PEOPLE if p.key == key)


def document_paths() -> list[Path]:
    return sorted(p for p in DOCUMENTS.rglob("*") if p.is_file())


def external_id(path: Path) -> str:
    return path.relative_to(DOCUMENTS).as_posix()


def may_read(agent: Agent, document: str) -> bool:
    return any(document == entry or document.startswith(f"{entry}/") for entry in agent.documents)
