"""Who works at L'Etoile, which agents they have, and the script to try.

L'Etoile is fictional: every person, customer and number is invented. The data is
AgenticOS's demo company, renamed (Apache-2.0, see README.md in this folder).
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid5

NAMESPACE = UUID("0d9a3c52-7b1e-4c68-8f2d-51e70a5e0001")
DOCUMENTS = Path(__file__).parent / "letoile"
CREDIT_MARK = "\n---\nSource: demo data from AgenticOS"


def demo_id(kind: str, key: str) -> UUID:
    """Fixed ids, so a restart finds the same company instead of adding another."""
    return uuid5(NAMESPACE, f"{kind}:{key}")


WORKSPACE_ID = demo_id("workspace", "letoile")
CONVERSATION_ID = demo_id("conversation", "aster-renewal")
CONVERSATION_TITLE = "Aster renewal"
CONVERSATION_TEAMS = ("Sales", "Finance")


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
    documents: tuple[str, ...]  # folders ("sales") or single files, relative to DOCUMENTS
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


# The names, teams and roles come from AgenticOS. "Leadership" is ours: it holds the two
# agents only the owner should use.
PEOPLE = (
    Person(
        "anna",
        "Anna Reed",
        "Leadership",
        role="admin",
        also_in=("Sales", "Finance", "Operations", "Engineering"),
    ),
    Person("jon", "Jon Lee", "Finance"),
    Person("mia", "Mia Chen", "Sales"),
    Person("maya", "Maya Lewis", "Operations"),
    Person("peter", "Peter Collins", "Engineering"),
)

# An agent only sees an earlier answer if it may read every document behind it.
# Sales Desk therefore reads everything Finance Analyst reads, or it could not
# use Finance's answer in the shared chat.
_FINANCE_DOCUMENTS = (
    "company",
    "finance",
    "sales/price_book.md",
    "sales/sales_pipeline.md",
    "sales/aster_renewal_plan.md",
    "sales/revenue_pulse_december_2026.md",
)

# AgenticOS has two more agents, App Builder and Engineering. They publish apps and
# change code, which Honne can't do, so they are left out instead of faked.
AGENTS = (
    Agent(
        "salesdesk",
        "Sales Desk",
        "Sales",
        "Prepares quotes and proposals for customers like Aster.",
        "You prepare quotes, proposals and customer emails from the price book and the pipeline. Show how "
        "each price is calculated, and say when a discount needs Finance.",
        (*_FINANCE_DOCUMENTS, "sales", "legal/aster_service_agreement.md"),
    ),
    Agent(
        "finance",
        "Finance Analyst",
        "Finance",
        "Matches invoices to payments, flags duplicates and prices quotes.",
        "You check supplier invoices against the payments run, and price customer quotes from the price book. "
        "Flag an exact match as a possible duplicate and never approve a payment yourself.",
        _FINANCE_DOCUMENTS,
    ),
    Agent(
        "legal",
        "Legal",
        "Leadership",
        "Answers contract questions from the signed agreements, quoting the clause.",
        "You answer questions about L'Etoile's customer and supplier contracts. Quote the clause and section "
        "you rely on, and say when an agreement is unsigned or superseded.",
        ("company", "legal"),
    ),
    Agent(
        "operations",
        "Operations",
        "Operations",
        "Reports on the yards: tonnage, pickups and overdue jobs.",
        "You write the morning operations report from the yard, shipment and job documents.",
        ("company", "operations"),
    ),
    Agent(
        "logistics",
        "Logistics",
        "Operations",
        "Finds earlier pickup slots and compares haulage rates.",
        "You answer questions about pickups, deliveries and haulage. Offer the earliest slot that fits, and "
        "say that a person still has to book it.",
        ("company", "operations"),
    ),
    Agent(
        "staffing",
        "Staffing",
        "Operations",
        "Knows the staff roster, shifts and who is free when.",
        "You plan shifts from the staff roster. Name the person, the shift and why they fit.",
        ("company", "people"),
    ),
    Agent(
        "guests",
        "Guest services",
        "Operations",
        "Answers Haven hotel guests: breakfast, rooms and the spa.",
        "You answer Haven's guests from the guest guide and the hotel website. Be brief and friendly.",
        ("guests",),
    ),
    Agent(
        "production",
        "Production",
        "Engineering",
        "Finds the current revision of a drawing or part.",
        "You answer from the drawing index. Always give the revision letter and the date it was released.",
        ("company", "production"),
    ),
    Agent(
        "construction",
        "Construction",
        "Engineering",
        "Tracks site surveys, inspections and what is overdue.",
        "You track L'Etoile's construction jobs and say plainly what is late and why.",
        ("company", "operations/yard_operations_report.md"),
    ),
    # Reads almost nothing itself. It can only ask agents the person using it may use.
    Agent(
        "chief",
        "Chief of Staff",
        "Leadership",
        "Splits a request across the specialists and writes one brief.",
        "You hand work to the right specialists and combine their findings into a short brief: where it "
        "stands, what is still open and what a person has to decide. Name the agent behind each finding, and "
        "point out anything they disagree on.",
        ("company",),
        asks_others=True,
    ),
)

STEPS = (
    Step(
        "Mia prices a discount",
        "mia",
        "It works out $6,480 a month from the price book, and finds that over 5% off needs Finance.",
        "@salesdesk Aster wants 160 seats on the Team plan at 10% off. What would they pay per month, and who "
        "has to agree?",
    ),
    Step(
        "Jon checks the quote",
        "jon",
        "Same chat, another person and another agent. It gives the yearly total and the rules.",
        "@finance Check the Aster quote before it goes out: 160 Team seats at 10% off for 12 months. What is it "
        "per month and per year, and which rules apply?",
    ),
    Step(
        "Mia turns the answer into an email",
        "mia",
        "Sales Desk builds on Finance's answer and drafts the quote.",
        "@salesdesk Using Finance's answer above, draft the quote email to Aster's procurement team for a "
        "12-month term.",
        output="draft",
    ),
    Step(
        "Mia approves the draft",
        "mia",
        "Approve it, or reject it with feedback and watch the agent revise. The decision is recorded.",
    ),
    Step(
        "Jon asks for a drawing",
        "jon",
        "Finance Analyst draws the steps from the invoice guide. You can download the drawing.",
        "@finance Draw how we check a supplier invoice, from the moment it arrives to the decision, including "
        "what happens with a possible duplicate.",
        output="diagram",
    ),
    Step(
        "Anna gets one brief from three agents",
        "anna",
        "Chief of Staff asks the specialists at the same time. Open each name to see what it added.",
        "@chief Prepare Monday's brief on the Aster renewal. Ask Sales Desk about the deal, Finance Analyst "
        "about money and invoices, and Legal about the notice period.",
        shared=False,
    ),
    Step(
        "Anna sees the day on one screen",
        "anna",
        "What agents finished, what it cost and what is waiting for a decision.",
        view="overview",
    ),
    Step(
        "Maya asks for sales data",
        "maya",
        "Operations has no sales documents, so it should say it can't find the answer.",
        "@operations What does Aster pay per month, and what discount did they get?",
        shared=False,
    ),
)


def person(key: str) -> Person:
    return next(p for p in PEOPLE if p.key == key)


def document_paths() -> list[Path]:
    return sorted(p for p in DOCUMENTS.rglob("*") if p.is_file())


def document_text(path: Path) -> str:
    """The document without its licence credit, which would only add noise to search."""
    return path.read_text(encoding="utf-8").split(CREDIT_MARK)[0]


def external_id(path: Path) -> str:
    return path.relative_to(DOCUMENTS).as_posix()


def may_read(agent: Agent, document: str) -> bool:
    return any(document == entry or document.startswith(f"{entry}/") for entry in agent.documents)
