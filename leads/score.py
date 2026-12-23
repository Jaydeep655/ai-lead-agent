"""A transparent score: fixed points per signal, so every number can be explained."""
import csv
import io
import re

from .sources import Lead

POINTS = {
    "website": {"website down": 70, "no website listed": 55, "social page only": 60, "not mobile ready": 30, "looks outdated": 25,
                "not secure": 20, "weak search setup": 15, "no online booking": 5},
    "booking app": {"no online booking": 60, "website down": 45, "social page only": 40, "no website listed": 35, "not mobile ready": 15,
                    "looks outdated": 5, "not secure": 5, "weak search setup": 5},
}
SIGNALS = list(POINTS["website"])


def score(lead: Lead, service: str) -> Lead:
    lead.reasons = [(s, POINTS[service][s], why) for s, why in lead.signals.items()]
    if lead.reasons:  # being easy to contact only matters when there is something to offer
        if lead.email:
            lead.reasons.append(("email available", 15, "A general business email address is public."))
        if lead.phone:
            lead.reasons.append(("phone available", 10, "A phone number is listed."))
    lead.score = min(100, sum(points for _, points, _ in lead.reasons))
    return lead


def rank(leads: list[Lead], service: str, required: list[str] | None = None, contactable: bool = False) -> list[Lead]:
    picked = [score(lead, service) for lead in leads]
    picked = [x for x in picked if x.score and all(r in x.signals for r in required or [])]
    if contactable:
        picked = [x for x in picked if x.email or x.phone]
    return sorted(picked, key=lambda x: (-x.score, x.name.lower()))


def _cell(value) -> str:
    """Stop a business name such as '=HYPERLINK(...)' running as a formula in Excel. Phone numbers stay as they are."""
    text = str(value)
    return "'" + text if re.match(r"[=@\t\r+-]", text) and not re.fullmatch(r"\+?[\d\s()./-]+", text) else text


def to_csv(leads: list[Lead], drafts: dict[str, str]) -> str:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Name", "Company", "Email", "Phone", "Website", "City", "Tag", "Score", "Notes", "Approved email",
                "Source"])
    for x in leads:
        notes = " ".join(why for _, _, why in x.reasons)
        w.writerow([_cell(v) for v in (x.name, x.name, x.email, x.phone, x.website, x.city, x.category, x.score, notes,
                                       drafts.get(x.id, ""), "AI agent")])
    return out.getvalue()
