"""Document generator: renders the model into a suite of documents.

Every sentence that states a fact (a deadline, a quorum, who decides, which
tier follows from which circumstances) is computed from the model, so the
documents cannot disagree with each other or with the checked spec.  Free
prose (pledge, values, clause texts, tier actions) is copied verbatim and
pinned by content hash in ``manifest.json``.

Each document is built once as a ``docir.Doc``; Markdown and Akoma Ntoso
(``akn.py``) are two printings of the same tree.
"""
from __future__ import annotations

import hashlib
import itertools
import json

from . import __version__
from .check import solve_timing
from .docir import OL, P, TABLE, UL, Doc, Item, Section, mark, to_markdown
from .model import Spec, text_hash

DOCS = {
    "code": "CODE_OF_CONDUCT.md",
    "enforcement": "ENFORCEMENT.md",
    "reporting": "REPORTING.md",
    "manual": "WORKING_GROUP_MANUAL.md",
    "transparency": "TRANSPARENCY_REPORT_TEMPLATE.md",
}
AKN_NAMES = {
    "code": "codeOfConduct",
    "enforcement": "enforcement",
    "reporting": "reportingGuide",
    "manual": "workingGroupManual",
    "transparency": "transparencyReportTemplate",
}

# ---- TLC identifiers (eIds of the AKN <references> entries), shared with akn.py
def tlc_body(i): return f"org_{i}"
def tlc_role(i): return f"role_{i}"
def tlc_tier(i): return f"tier_{i}"
def tlc_beh(i): return f"beh_{i}"
def tlc_fac(i): return f"fac_{i}"
def tlc_proc(i): return f"proc_{i}"


# --------------------------------------------------------------------------- inline helpers

def _org(sp: Spec, bid: str | None) -> str:
    return mark("org", tlc_body(bid), sp.body(bid).title) if bid else "—"


def _the_org(sp: Spec, bid: str | None) -> str:
    """'the Conduct Working Group', but 'The Linux Foundation' (no doubled article)."""
    t = sp.body(bid).title if bid else ""
    return _org(sp, bid) if t.lower().startswith("the ") else "the " + _org(sp, bid)


def _tier(t, bold=False) -> str:
    txt = f"**{t.title}**" if bold else t.title
    return mark("concept", tlc_tier(t.id), txt)


# Quantity concepts (TLC eIds qty_* in akn.py): what a number of days *means*.
QTY_CONCEPTS = {
    "deadline": "Latest or earliest day of a procedure step, counted from its start",
    "duration": "Duration of a sanction",
    "window": "Window for filing an appeal",
    "commitment": "Time commitment between two procedure steps",
}


def _qty_days(n: int | None, text: str | None = None, concept: str = "deadline") -> str:
    if n is None:
        return "—"
    return mark("qty", f"qty_{concept}/P{n}D", text or (f"{n} day" + ("s" if n != 1 else "")))


def _dur(d, concept: str = "window") -> str:
    """A Duration as written in the spec (business days kept as business days)."""
    norm = {"d": f"P{d.amount}D", "w": f"P{d.amount}W", "bd": f"P{d.amount}D",
            "h": f"PT{d.amount}H", "y": f"P{d.amount}Y"}[d.unit]
    return mark("qty", f"qty_{concept}/{norm}", str(d))


def _link(key: str, text: str | None = None) -> str:
    return f"[{text or DOCS[key]}]({DOCS[key]})"


def _sev_label(sp: Spec, n: int) -> str:
    return f"{n} ({sp.sev_labels[n]})" if n in sp.sev_labels else str(n)


def _decider(sp: Spec, t) -> str:
    d = t.decided_by or sp.prescription.decided_by
    if d == "handler":
        return "the body with jurisdiction"
    return _org(sp, d)


def _appeal_one(sp: Spec, t, d) -> str:
    if d and sp.body(d) and sp.body(d).external:
        return "under that body's own rules"
    ap = sp.appeal_of(t, d)
    if ap is None:
        return "not appealable"
    to, window = ap
    return f"{_org(sp, to)}" + (f", within {_dur(window)}" if window else ", no time limit stated")


def _appeal(sp: Spec, t) -> str:
    ds = sp.deciders(t)
    if len(ds) <= 1:
        return _appeal_one(sp, t, ds[0] if ds else None)
    return "; ".join(f"from {_the_org(sp, d)}: {_appeal_one(sp, t, d)}" for d in ds)


def _duration(t) -> str:
    if t.permanent:
        return "permanent"
    return _qty_days(t.duration_days, concept="duration") if t.duration_days is not None else "—"


def _first_response_of(sp: Spec, pid: str | None) -> int | None:
    """Latest day of the first step after receipt, in the given process."""
    p = sp.get("processes", pid) if pid else None
    if p is None or len(p.steps) < 2:
        return None
    res = solve_timing(p)
    return res.upper.get(p.steps[1].id) if res.feasible else None


def _clauses(sp: Spec, doc: str) -> list[Section]:
    return [Section(c.title, id=f"clause-{c.id}", refers=f"clause_{c.id}", blocks=[P(c.text)])
            for c in sp.clauses if doc in c.docs]


def _beh_title(b) -> tuple[str, str]:
    if ":" in b.text:
        h, rest = b.text.split(":", 1)
        return h, rest.strip()
    return b.text, ""


# --------------------------------------------------------------------------- documents

def code_of_conduct(sp: Spec) -> Doc:
    d = Doc("code", AKN_NAMES["code"], DOCS["code"], "Code of Conduct")
    S = d.sections
    if sp.pledge:
        S.append(Section("Our Pledge", id="pledge", blocks=[P(sp.pledge)]))
    if sp.values:
        S.append(Section("Our Values", id="values", blocks=[UL(
            Item(f"**{v.title}.** {v.text}".rstrip(), id=f"value-{v.id}") for v in sp.values)]))
    enc = [b for b in sp.behaviors if b.polarity == "encouraged"]
    res = [b for b in sp.behaviors if b.polarity == "restricted"]
    if enc:
        S.append(Section("Encouraged Behaviors", id="encouraged", blocks=[
            P("We expect everyone in our community to:"),
            UL(Item(mark("concept", tlc_beh(b.id), b.text), refers=tlc_beh(b.id)) for b in enc)]))
    if res:
        items = []
        for b in res:
            h, rest = _beh_title(b)
            items.append(Item(f"**{mark('concept', tlc_beh(b.id), h)}**" + (f": {rest}" if rest else ""),
                              id=f"behavior-{b.id}", refers=tlc_beh(b.id),
                              sub=[f"*Example:* {e}" for e in b.examples]))
        S.append(Section("Restricted Behaviors", id="restricted", blocks=[
            P("The following behaviors are not accepted in our community:"), UL(items)]))
    cov = [s for s in sp.scopes if s.covered]
    exc = [s for s in sp.scopes if not s.covered]
    blocks = [P("This Code of Conduct applies:"), UL(Item(s.text, refers=f"scope_{s.id}") for s in cov)]
    if exc:
        blocks += [P("It does not apply to:"), UL(Item(s.text, refers=f"scope_{s.id}") for s in exc)]
    S.append(Section("Scope", id="scope", blocks=blocks))
    items = []
    for c in sp.channels:
        fr = _first_response_of(sp, c.process)
        notes = ([f"first response within {_qty_days(fr)}"] if fr is not None else []) \
            + (["anonymous reports accepted"] if c.anonymous else [])
        items.append(Item(f"**{c.title}**" + (f": {c.address}" if c.address else "")
                          + (f" ({'; '.join(notes)})" if notes else "") + ".", id=f"report-{c.id}"))
    blocks = [P("If you experience or witness behavior that goes against this Code of Conduct, you can report it "
                "through any of these channels:"), UL(items),
              P(f"The full procedure, including deadlines and confidentiality, is in {_link('reporting')}.")]
    S.append(Section("Reporting an Issue", id="reporting", blocks=blocks))
    S.append(Section("Addressing and Repairing Harm", id="repair", blocks=[
        P("When this Code of Conduct is broken, our response aims first at stopping the harm and repairing it, "
          "and is proportionate. The responses, in increasing order, are:"),
        OL(Item(_tier(t, bold=True) + (f" — {t.action.splitlines()[0]}" if t.action else ""), refers=tlc_tier(t.id))
           for t in sp.tiers_by_rank()),
        P(f"How a response is chosen, how it can be appealed, and how people return to the community "
          f"are described in {_link('enforcement')}.")]))
    ai = _agents_section(sp)
    if ai:
        S.append(ai)
    S.extend(_clauses(sp, "code"))
    if sp.project.lineage:
        S.append(Section("Attribution", id="attribution", blocks=[P(
            f"This Code of Conduct is adapted from {sp.project.lineage}. "
            "It is generated from a formal specification checked for internal consistency.")]))
    if sp.project.sources:
        S.append(Section("Sources", id="sources", blocks=[
            P("This specification was modelled from:"), UL(f"[{s}]({s})" if s.startswith("http") else s
                                                          for s in sp.project.sources)]))
    return d


def _agents_section(sp: Spec) -> Section | None:
    """Automated agents and AI tools: who answers for an agent, and which
    circumstances never change a response.  Only checked facts are asserted."""
    agents = [a for a in sp.actors if not a.accountable]
    neutral = [f for f in sp.factors if f.neutral]
    ai_beh = [b for b in sp.behaviors if "ai" in b.tags and b.polarity == "restricted"]
    if not (agents or neutral or ai_beh):
        return None
    bl = []
    if agents:
        its = []
        for a in agents:
            acc = sp.accountable_for(a.id)
            line = f"**{a.title}.** " + (f"{a.text} " if a.text else "")
            if acc and not any(w.code == "I13" and w.subject in (None, a.id) for w in sp.waivers):
                chain, x = [], a
                while x is not None and not x.accountable:
                    x = sp.get("actors", x.answerable)
                    chain.append(x.title.lower() if x else "")
                line += f"It answers through the {' and then the '.join(chain)}, who is accountable for what it does."
            else:
                line += "No accountable actor is stated for it (a documented gap)."
            its.append(line)
        bl += [P("An automated agent, such as an AI coding assistant or a bot, is not a member of the community "
                 "in its own right. Whatever it does here, someone answers for it:"), UL(its),
               P("A response to an agent's behavior is addressed to the person or organisation that answers for "
                 "it; what happens to the agent's own account is stated with each response in "
                 f"{_link('enforcement')}.")]
    if neutral:
        bl += [P("These circumstances never change the response to an incident, in either direction "
                 "(machine-checked):"),
               UL(f"*{f.id.replace('_', ' ')}* — {f.text}" for f in neutral)]
        if agents:
            bl.append(P("Together with the rule above, this means that using an AI tool is neither an excuse nor "
                        "an extra penalty: whoever answers for a contribution is responsible for it as if they "
                        "had made it themselves."))
    if ai_beh:
        bl += [P("Related restricted behaviors:"),
               UL(f"[{_beh_title(b)[0]}](#behavior-{b.id})" for b in ai_beh)]
    return Section("Automated Agents and AI Tools", id="agents", blocks=bl)


def enforcement(sp: Spec) -> Doc:
    d = Doc("enforcement", AKN_NAMES["enforcement"], DOCS["enforcement"], "Enforcement and Repair")
    ladder = Section("The Response Ladder", id="ladder", blocks=[TABLE(
        ["Step", "Response", "Duration", "Decided by", "Appeal"],
        [[str(t.rank + 1), f"[{_tier(t)}](#tier-{t.id})", _duration(t), _decider(sp, t), _appeal(sp, t)]
         for t in sp.tiers_by_rank()])])
    for t in sp.tiers_by_rank():
        bl = []
        if t.action:
            bl.append(P(f"**Response.** {t.action}"))
        if t.duration_days is not None or t.permanent:
            dur = "Permanent" if t.permanent else _qty_days(t.duration_days, f"{t.duration_days} days", "duration")
            bl.append(P(f"**Duration.** {dur}."))
        if t.repair:
            bl.append(P(f"**Repair.** {t.repair}"))
        if t.reintegration:
            bl.append(P(f"**Returning to the community.** {t.reintegration}"))
        if t.consult:
            bl.append(P(f"**Consultation.** Before this response is imposed, {_the_org(sp, t.consult)} "
                        "must be consulted."))
        if t.agent_action:
            bl.append(P(f"**Automated agents.** {t.agent_action}"))
        appeal = _appeal(sp, t)
        bl.append(P("**Appeal.** " + ("This response cannot be appealed." if appeal == "not appealable"
                                      else f"Appeal: {appeal}.")))
        ladder.subs.append(Section(_tier(t), id=f"tier-{t.id}", num=f"{t.rank + 1}.", refers=tlc_tier(t.id), blocks=bl))
    d.sections.append(ladder)

    bl = [P(f"Each incident is assessed on a severity scale from {sp.sev_lo} to {sp.sev_hi}"
            + (":" if sp.sev_labels else "."))]
    if sp.sev_labels:
        bl.append(UL(f"**{n}** — {sp.sev_labels[n]}" for n in range(sp.sev_lo, sp.sev_hi + 1) if n in sp.sev_labels))
    if sp.factors:
        bl += [P("and for these circumstances:"),
               UL(Item(f"**{mark('concept', tlc_fac(f.id), f.id)}** — {f.text}"
                       + (f" (implies {', '.join(f'*{g}*' for g in f.implies)})" if f.implies else "")
                       + (" (*neutral*: it never changes the response)" if f.neutral else ""),
                       refers=tlc_fac(f.id))
                  for f in sp.factors)]
    bl.append(P("The minimum response follows from these rules; the highest applicable response is used:"))
    base = sp.tier(sp.prescription.base)
    bl.append(UL([f"By default: {_tier(base, True)}."] +
                 [Item(f"When {_cond_text(sp, r.cond)}: at least {_tier(sp.tier(r.tier), True)}.", id=f"rule-{r.line}")
                  for r in sp.prescription.rules]))
    neutral = [f.id.replace("_", " ") for f in sp.factors if f.neutral]
    bl.append(P("The complete decision table (derived from the rules above):"
                + (f" *{', '.join(neutral)}* is left out, because it never changes the response (machine-checked)."
                   if neutral else "")))
    bl.append(_decision_table(sp))
    bl.append(P("This mapping is *monotone*: a more severe incident, or one with additional aggravating "
                "circumstances, never results in a lighter response. This property is machine-checked."))
    d.sections.append(Section("How a Response Is Chosen", id="choosing", blocks=bl))

    nofl = {f: False for f in sp.factor_ids}
    rows = []
    for b in sp.behaviors:
        if b.polarity != "restricted":
            continue
        name = f"[{mark('concept', tlc_beh(b.id), _beh_title(b)[0])}]({DOCS['code']}#behavior-{b.id})"
        if b.severity is None:
            rows.append([name, "assessed case by case", "—"])
            continue
        r, _ = sp.prescribe(b.severity, nofl)
        rows.append([name, _sev_label(sp, b.severity), _tier(sp.tier_of_rank(r))])
    d.sections.append(Section("Typical Severity of Restricted Behaviors", id="typical", blocks=[
        TABLE(["Behavior", "Typical severity", "Minimum response"], rows)]))
    d.sections.extend(_clauses(sp, "enforcement"))
    return d


def _cond_text(sp: Spec, e) -> str:
    o, a = e.op, e.args
    if o == "true":
        return "always"
    if o == "flag":
        f = sp.get("factors", a[0])
        return f"*{mark('concept', tlc_fac(a[0]), a[0])}*" + (f" ({f.text.rstrip('.').lower()})" if f and f.text else "")
    if o == "cmp":
        words = {">=": "at least", ">": "above", "<=": "at most", "<": "below", "==": "exactly", "!=": "not"}
        return f"severity is {words[a[1]]} {a[2]}"
    if o == "not":
        return f"not ({_cond_text(sp, a[0])})"
    return f"{_cond_text(sp, a[0])} {o} {_cond_text(sp, a[1])}"


def _decision_table(sp: Spec):
    """The prescription evaluated on every incident.  Neutral factors are left
    out: invariant I14 proves they never change a response, so including them
    would only duplicate rows.  Small tables put circumstances in columns;
    larger ones put them in rows, with one column per severity level."""
    neutral = {f.id for f in sp.factors if f.neutral}
    fids = [f for f in sp.factor_ids if f not in neutral]
    combos, seen = [], set()
    for v in sp.valuations():                       # only consistent combinations
        key = tuple(v[f] for f in fids)
        if key not in seen and not any(v[n] for n in neutral):
            seen.add(key)
            combos.append(key)

    def label(c):
        return " + ".join(f.replace("_", " ") for f, on in zip(fids, c) if on) or "none"

    def cell(s, c):
        fl = {f: False for f in sp.factor_ids}
        fl.update(zip(fids, c))
        return _tier(sp.tier_of_rank(sp.prescribe(s, fl)[0]))

    sevs = range(sp.sev_lo, sp.sev_hi + 1)
    if len(combos) <= 8:
        head = ["Severity"] + [label(c) for c in combos]
        return TABLE(head, [[_sev_label(sp, s)] + [cell(s, c) for c in combos] for s in sevs])
    head = ["Circumstances"] + [f"Severity {s}" for s in sevs]
    return TABLE(head, [[label(c)] + [cell(s, c) for s in sevs] for c in combos])


def reporting(sp: Spec) -> Doc:
    d = Doc("reporting", AKN_NAMES["reporting"], DOCS["reporting"], "Reporting Guide")
    items = []
    for c in sp.channels:
        props = (["confidential"] if c.confidential else []) + (["anonymous reports accepted"] if c.anonymous else [])
        items.append(Item(f"**{c.title}**" + (f": {c.address}" if c.address else "")
                          + f" — handled by {_the_org(sp, c.handled_by)}"
                          + (f" ({', '.join(props)})" if props else "") + ".", id=f"channel-{c.id}"))
    d.sections.append(Section("Where to Report", id="channels", blocks=[UL(items)]))
    for p in sp.processes:
        res = solve_timing(p)
        root = p.steps[0]
        bl = []
        if p.owner:
            bl.append(P(f"This procedure is run by {_the_org(sp, p.owner)}."))
        bl.append(P(f"All times are counted in calendar days from: *{root.title}*."))
        show_lo = any(res.lower.get(s.id, 0) for s in p.steps)
        rows = []
        for s in p.steps:
            who = ""
            if s.actor:
                who = _org(sp, s.actor) if sp.body(s.actor) else mark("role", tlc_role(s.actor), sp.get("roles", s.actor).title)
            up = res.upper.get(s.id)
            row = [s.title, who] + ([_qty_days(res.lower.get(s.id, 0), f"day {res.lower.get(s.id, 0)}")] if show_lo else [])
            row.append(_qty_days(up, f"day {up}") if up is not None else "no fixed deadline")
            rows.append(row)
        bl.append(TABLE(["Step", "Who"] + (["Earliest"] if show_lo else []) + ["Latest"], rows))
        if any(c.duration and c.duration.unit == "bd" for s in p.steps for c in s.constraints):
            bl.append(P("Business days are counted at their longest possible calendar span "
                        "(for example, 3 business days can span 5 calendar days over a weekend)."))
        explicit = [(s, c) for s in p.steps for c in s.constraints if c.kind != "after"]
        if explicit:
            bl.append(P("These times follow from the commitments below:"))
            its = []
            for s, c in explicit:
                ref = p.step(c.ref).title
                if c.kind == "within":
                    its.append(f"*{s.title}* happens within {_dur(c.duration, 'commitment')} of *{ref}*.")
                else:
                    its.append(f"*{s.title}* happens no earlier than {_dur(c.duration, 'commitment')} after *{ref}*.")
            bl.append(UL(its))
        d.sections.append(Section(p.title, id=f"process-{p.id}", refers=tlc_proc(p.id), blocks=bl))
    d.sections.extend(_clauses(sp, "reporting"))
    return d


def manual(sp: Spec) -> Doc:
    d = Doc("manual", AKN_NAMES["manual"], DOCS["manual"], "Working Group Manual")
    bodies = Section("Decision-Making Bodies", id="bodies")
    decision_words = {"consensus": "consensus", "majority": "simple majority", "two_thirds": "two-thirds majority",
                      "unanimous": "unanimity", "consensus_then_majority": "consensus, failing which a majority",
                      "consensus_then_two_thirds": "consensus, failing which a two-thirds majority"}
    for b in sp.bodies:
        roles = ", ".join(mark("role", tlc_role(r), sp.get("roles", r).title) for r in b.drawn_from) or "—"
        bl = [P(b.text)] if b.text else []
        its = []
        if b.external:
            its.append("**External body:** outside this community's own governance.")
        if b.members:
            its.append(f"**Members:** {b.members}" + (f" plus {b.alternates} alternate{'s' if b.alternates != 1 else ''}" if b.alternates else "")
                       + f", drawn from: {roles}.")
        if b.appointed_by:
            its.append(f"**Appointed by:** {_the_org(sp, b.appointed_by)}"
                       + (f", for terms of {b.term}." if b.term else "."))
        elif b.term:
            its.append(f"**Term:** {b.term}.")
        if b.decision:
            its.append(f"**Decisions:** by {decision_words.get(b.decision, b.decision.replace('_', ' '))}.")
        if b.quorum is not None and not b.external:
            q = f"**Quorum:** {b.quorum}."
            if b.members + b.alternates - 1 >= b.quorum:
                q += (f" A member with a conflict of interest in a case recuses; the remaining "
                      f"{b.members + b.alternates - 1} {'members and alternates' if b.alternates else 'members'} "
                      "can still reach quorum.")
            its.append(q)
        elif not b.external:
            its.append("**Quorum:** not stated by the sources.")
        if b.max_per_employer is not None:
            its.append(f"**Independence:** at most {b.max_per_employer} member{'s' if b.max_per_employer != 1 else ''} may share an employer"
                       + (", fewer than a quorum." if b.quorum and b.max_per_employer < b.quorum else "."))
        if b.escalates_to:
            its.append(f"**Escalation:** matters beyond its authority, or concerning its own members, "
                       f"go to {_the_org(sp, b.escalates_to)}.")
        if its:
            bl.append(UL(its))
        bodies.subs.append(Section(_org(sp, b.id), id=f"body-{b.id}", refers=tlc_body(b.id), blocks=bl))
    d.sections.append(bodies)
    if sp.jurisdiction:
        j = sp.jurisdiction
        its = [f"When {_route_text(sp, r.cond)}: {_the_org(sp, r.body)}." for r in j.routes]
        if j.default:
            its.append(f"Otherwise: {_the_org(sp, j.default)}.")
        bl = [P("A case is handled by the first applicable body below:"), OL(its)]
        if sp.facts:
            bl += [P("where:"), UL(f"*{f.id.replace('_', ' ')}* — {f.text}" for f in sp.facts)]
        guarantees = []
        if not _waived(sp, "I12"):
            guarantees.append("every case has exactly one handling body")
        if not any(w.code == "I12" for w in sp.waivers):
            guarantees.append("no body ever handles a case in which it is itself conflicted")
        if guarantees:
            bl.append(P("Machine-checked: " + "; ".join(guarantees) + "."))
        d.sections.append(Section("Jurisdiction", id="jurisdiction", blocks=bl))
    chain = _escalation_chains(sp)
    if chain:
        d.sections.append(Section("Escalation", id="escalation", blocks=[
            P("Escalation always moves upward and never returns to a body already involved (machine-checked):"),
            UL(chain)]))
    rows = [[_tier(t), _decider(sp, t), _appeal(sp, t)] for t in sp.tiers_by_rank()]
    bl = [TABLE(["Response", "Decided by", "Appeal"], rows)]
    if sp.appeals:
        bl.append(P("Appeal paths:"))
        bl.append(UL(f"Decisions of {_the_org(sp, e.frm)} may be appealed to {_the_org(sp, e.to)}"
                     + (f" within {_dur(e.window)}" if e.window else " (no time limit stated)")
                     + (f"; grounds: {e.grounds}" if e.grounds else "") + "." for e in sp.appeals))
    if not any(w.code == "I4" for w in sp.waivers):
        bl.append(P("No appeal is ever heard by the body that made the decision under appeal."))
    d.sections.append(Section("Authority by Response", id="authority", blocks=bl))
    its = []
    for p in sp.processes:
        res = solve_timing(p)
        for s in p.steps[1:]:
            up = res.upper.get(s.id)
            if up is not None:
                its.append(f"{p.title}: *{s.title}* no later than {_qty_days(up, f'day {up}')}.")
    d.sections.append(Section("Response Deadlines", id="deadlines", blocks=[UL(its)] if its else [P("None declared.")]))
    if sp.transparency:
        tr = sp.transparency
        pub = _org(sp, tr.publisher) if tr.publisher else "the working group"
        d.sections.append(Section("Transparency", id="transparency", blocks=[P(
            f"The {pub} publishes {'an anonymized' if tr.anonymized else 'a'} {tr.cadence} transparency report "
            f"following {_link('transparency', 'the report template')}.")]))
    d.sections.extend(_clauses(sp, "manual"))
    if sp.waivers:
        d.sections.append(Section("Known Gaps", id="known-gaps", blocks=[
            P("The following properties are *not* guaranteed. Each is a documented gap in the sources, "
              "recorded in the specification rather than papered over:"),
            UL(f"**{w.code}**" + (f" ({w.subject})" if w.subject else "") + f": {w.reason}" for w in sp.waivers)]))
    return d


def _waived(sp: Spec, code: str, subject: str | None = None) -> bool:
    return any(w.code == code and (w.subject is None or w.subject == subject) for w in sp.waivers)


def _route_text(sp: Spec, e) -> str:
    o, a = e.op, e.args
    if o == "true":
        return "always"
    if o == "flag":
        if a[0].startswith("involves:"):
            return f"{_the_org(sp, a[0][9:])} is itself conflicted (too many of its members are parties or must recuse)"
        return f"*{a[0].replace('_', ' ')}*"
    if o == "not":
        return f"not ({_route_text(sp, a[0])})"
    return f"{_route_text(sp, a[0])} {o} {_route_text(sp, a[1])}"


def _escalation_chains(sp: Spec) -> list[str]:
    starts = [b for b in sp.bodies if b.escalates_to and not any(x.escalates_to == b.id for x in sp.bodies)]
    out = []
    for b in starts:
        names, x = [_org(sp, b.id)], b
        while x.escalates_to:
            x = sp.body(x.escalates_to)
            names.append(_org(sp, x.id))
        out.append(" → ".join(names))
    return out


def transparency(sp: Spec) -> Doc:
    d = Doc("transparency", AKN_NAMES["transparency"], DOCS["transparency"], "Transparency Report Template")
    tr = sp.transparency
    if tr is None:
        d.sections.append(Section("Not Declared", id="none",
                                  blocks=[P("No transparency reporting is declared in the specification.")]))
        return d
    bl = [P(f"*Reporting period:* `<start>` – `<end>` ({tr.cadence}).  *Published by:* "
            f"{_org(sp, tr.publisher) if tr.publisher else '—'}.")]
    if tr.anonymized:
        bl.append(P("All figures are anonymized: no individual can be identified from this report. "
                    "Counts below 3 are reported as \"fewer than 3\"."))
    d.sections.append(Section("About This Report", id="about", blocks=bl))
    d.sections.append(Section("Reports Received", id="received", blocks=[
        TABLE(["Channel", "Reports"], [[c.title, "`<n>`"] for c in sp.channels])]))
    d.sections.append(Section("Responses", id="responses", blocks=[
        TABLE(["Response", "Count", "Appealed", "Overturned on appeal"],
              [[_tier(t), "`<n>`", "`<n>`", "`<n>`"] for t in sp.tiers_by_rank()])]))
    tags = sorted({t for b in sp.behaviors for t in b.tags})
    if tags:
        d.sections.append(Section("Reports by Category", id="categories", blocks=[
            TABLE(["Category", "Count"], [[t.replace("_", " "), "`<n>`"] for t in tags])]))
    rows = []
    for p in sp.processes:
        res = solve_timing(p)
        for s in p.steps[1:]:
            up = res.upper.get(s.id)
            if up is not None:
                rows.append([f"{s.title} by {_qty_days(up, f'day {up}')}", "`<n>`", "`<n>`"])
    d.sections.append(Section("Timeliness", id="timeliness", blocks=[TABLE(["Commitment", "Met", "Missed"], rows)]))
    if tr.contents:
        d.sections.append(Section("Narrative", id="narrative", blocks=[UL(tr.contents)]))
    return d


RENDERERS = {
    "code": code_of_conduct,
    "enforcement": enforcement,
    "reporting": reporting,
    "manual": manual,
    "transparency": transparency,
}


def documents(sp: Spec) -> list[Doc]:
    docs = [fn(sp) for fn in RENDERERS.values()]
    if sp.project.note:
        for d in docs:
            d.sections.insert(0, Section("Notice", id="notice", blocks=[P(f"**{sp.project.note}**")]))
    return docs


def md_header(sp: Spec, title: str) -> list[str]:
    return [
        f"<!-- Generated by cococ {__version__} from the Coconauthor specification of {sp.project.id}. "
        f"model sha256:{sp.model_hash()[:16]}. DO NOT EDIT: change the .coco spec and rebuild. -->",
        "",
        f"# {sp.project.name} — {title}",
        "",
        f"*Version {sp.project.version}" + (f", effective {sp.project.effective}" if sp.project.effective else "") + ".*",
        "",
    ]


def build(sp: Spec, akn: bool = False) -> dict[str, str]:
    """Return {filename: content}: the Markdown suite, model.json, optionally
    the Akoma Ntoso collection (akn.xml), and manifest.json."""
    docs = documents(sp)
    files = {d.filename: to_markdown(d, md_header(sp, d.title)) for d in docs}
    files["model.json"] = sp.canonical_json() + "\n"
    if akn:
        from .akn import emit as emit_akn
        files["akn.xml"] = emit_akn(sp, docs)
    prose = []
    for c in sp.clauses:
        prose.append({"kind": "clause", "id": c.id, "sha": text_hash(c.text), "documents": [DOCS[d] for d in c.docs if d in DOCS]})
    for t in sp.tiers:
        for k in ("action", "repair", "reintegration"):
            if getattr(t, k):
                prose.append({"kind": f"tier.{k}", "id": t.id, "sha": text_hash(getattr(t, k))})
    for b in sp.behaviors:
        prose.append({"kind": "behavior", "id": b.id, "sha": text_hash(b.text)})
    if sp.pledge:
        prose.append({"kind": "pledge", "id": "pledge", "sha": text_hash(sp.pledge)})
    manifest = {
        "generator": f"cococ {__version__}",
        "project": sp.project.id,
        "version": sp.project.version,
        "model_sha256": sp.model_hash(),
        "source_sha256": sp.source_sha256,
        "documents": {name: hashlib.sha256(body.encode()).hexdigest() for name, body in sorted(files.items())},
        "pinned_prose": prose,
    }
    files["manifest.json"] = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    return files
