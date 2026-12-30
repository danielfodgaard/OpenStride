"""Did a change to the plan do what it was meant to? Each approved change says what it should lead to and when to look;
here is what was measured the day it was approved, what is measured now, and the verdict once there is one.

Both sides are computed now, by the same code, from the record as it stood on each day.
"""
from datetime import date, datetime

from app import clock, metrics, plan, workspace
from app.models import Outcome, Proposal


def approved_on(proposal: Proposal) -> date:
    return datetime.fromisoformat(proposal.decided_at).astimezone().date()


def waiting(today: date | None = None, due: bool = False) -> list[Proposal]:
    """Approved changes without a verdict, the soonest first; `due` keeps those whose day has come."""
    today = today or clock.today()
    found = [p for p in plan.proposals("approved") if p.expected and p.outcome is None and (not due or p.expected.check_on <= today)]
    return sorted(found, key=lambda p: p.expected.check_on)


def view(proposal: Proposal, today: date, checks: dict[date, dict]) -> dict:
    """`checks` keeps the checks of a day already computed."""
    found = {
        "proposal": proposal.id, "change": proposal.rationale, "approved": approved_on(proposal).isoformat(), "expected": proposal.expected.result,
        "check_on": proposal.expected.check_on.isoformat(), "due": proposal.expected.check_on <= today, "measure": proposal.expected.measure or None,
    }
    if proposal.expected.measure:
        for label, day in (("then", min(approved_on(proposal), today)), ("now", today)):
            if day not in checks:
                checks[day] = {c["check"]: c["text"] for c in metrics.compute(day)["summary"]["checks"]}
            found[label] = checks[day][proposal.expected.measure]
    return found


def views(today: date | None = None, due: bool = False) -> list[dict]:
    today, checks = today or clock.today(), {}
    return [view(p, today, checks) for p in waiting(today, due)]


def text(found: list[dict]) -> str:
    lines = []
    for v in found:
        lines.append(f"- {v['proposal']}, approved {v['approved']}: {v['change']}\n  Expected: {v['expected']} (check on {v['check_on']})")
        if v["measure"]:
            lines.append(f"  {v['measure']} the day it was approved: {v['then']}\n  {v['measure']} now: {v['now']}")
    return "\n".join(lines)


def record(proposal_id: str, verdict: str = "", note: str = "", later: str = "") -> Proposal:
    """The verdict on a change, or a later day to look again."""
    with workspace.lock():
        proposal = plan.load_proposal(proposal_id)
        if proposal.status != "approved" or proposal.expected is None:
            raise plan.PlanError("Only an approved change with an expected result has an outcome. `openstride plan checks` lists them.")
        if bool(verdict) == bool(later):
            raise plan.PlanError("Give --verdict met, partly, missed or unclear, or --later with a new day to check.")
        if not note.strip():
            raise plan.PlanError("Say in --note what it rests on: the numbers, and what else could explain them.")
        if later:
            try:
                day = date.fromisoformat(later)
            except ValueError:
                raise plan.PlanError("--later is a day, YYYY-MM-DD.") from None
            if day <= clock.today():
                raise plan.PlanError("The new day to check must be after today.")
            proposal.expected.check_on = day
            message = f"Proposal {proposal.id}: checked again on {day}"
        else:
            if verdict not in ("met", "partly", "missed", "unclear"):
                raise plan.PlanError("The verdict is met, partly, missed or unclear.")
            proposal.outcome = Outcome(verdict=verdict, note=note.strip(), at=workspace.now_iso())
            message = f"Proposal {proposal.id}: {verdict}"
        plan.save_proposal(proposal)
        workspace.commit_protected(message, ["proposals"])
        return proposal
