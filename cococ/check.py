"""Invariant checker (the reference decision procedure).

Every invariant ranges over *finite* domains (behaviors, tiers, bodies,
severity levels x factor valuations, case-fact valuations) or is a system of
difference constraints, so each one is decided exactly here, with no solver
dependency.  When an invariant fails, the diagnostic carries a concrete
*witness* (counterexample); when it holds, ``lean.py`` re-states the claim
with the witnesses a proof assistant needs to re-verify it independently.

Invariant catalogue (see docs/FORMAL_BASIS.md for the formal statements):

  I1  classification is a partition: no behavior both encouraged and restricted
  I2  coverage: every assessed restricted behavior is on the severity scale and
      is prescribed at least its declared floor tier (min_tier)
  I3  ladder monotonicity: a worse incident never receives a lighter sanction
  I4  appeal completeness: for every punitive tier and every body that can
      decide it, there is an appeal, within a stated window, to another body
      (independent of it: disjoint roles)
  I5  bodies are well-formed: 1 <= quorum <= members, and quorum survives one
      recusal (members + alternates - 1 >= quorum)  [conflict-of-interest robustness]
  I6  escalation and appointment are acyclic (jurisdiction is a strict order)
  I7  scope closure: if online spaces or events are covered, official
      representation is covered too
  I8  timing consistency: each process's deadlines are jointly satisfiable;
      every step is bounded relative to the first step; documents that state
      the same deadline agree
  I9  reporting channels are complete: handler, process, confidentiality
  I10 ladder well-ordering: ranks distinct, durations non-decreasing with rank,
      permanent only at the top, every tier reachable by some incident
  I11 capture resistance: no single employer can supply a quorum
  I12 jurisdiction: every case has exactly one handling body, and no body
      handles a case that involves its own members
  I13 accountability: every kind of actor (e.g. an AI agent) answers, through
      a finite chain, to an accountable person or organisation
  I14 non-exculpation: a neutral factor (e.g. "made with an AI tool") never
      changes the prescribed response, in either direction
  I15 agent responses: when agents are recognised, every punitive response
      says what it means for an agent's account
  G*  gold-standard lints (warnings; errors under `profile gold`); G9: the code
      does not address automated agents or AI tools

Codes in ``diag.WAIVABLE`` report incompleteness and may be waived by the
spec (``waive CODE [for SUBJECT] "reason"``); contradictions cannot.
"""
from __future__ import annotations

from dataclasses import dataclass

from .diag import WAIVABLE, Diagnostic
from .model import Spec


@dataclass
class TimingResult:
    feasible: bool
    schedule: dict[str, int]          # a witness schedule (days after the first step)
    upper: dict[str, int | None]      # latest permitted time of each step (None = unbounded)
    lower: dict[str, int]             # earliest permitted time of each step
    conflict: list                    # constraints forming a negative cycle (if infeasible)


# --------------------------------------------------------------------------- timing calculus

def timing_edges(proc):
    """Difference constraints  t[v] - t[u] <= w  as edges (u, v, w, origin)."""
    edges = []
    for s in proc.steps:
        for c in s.constraints:
            if c.kind == "within":
                edges.append((c.ref, s.id, c.days, c, f"{s.id} {c}"))
                edges.append((s.id, c.ref, 0, c, f"{s.id} at or after {c.ref}"))
            elif c.kind == "after":
                edges.append((s.id, c.ref, 0, c, f"{s.id} {c}"))
            elif c.kind == "not_before":
                edges.append((s.id, c.ref, -c.days, c, f"{s.id} {c}"))
    # every step happens at or after the first step (the process is anchored at it)
    if proc.steps:
        root = proc.steps[0].id
        for s in proc.steps[1:]:
            edges.append((s.id, root, 0, None, f"{s.id} at or after {root}"))
    return edges


def solve_timing(proc) -> TimingResult:
    nodes = [s.id for s in proc.steps]
    edges = timing_edges(proc)
    # Bellman-Ford from a virtual source with 0-edges to every node.
    dist = {n: 0 for n in nodes}
    pred: dict[str, tuple] = {}
    updated = None
    for _ in range(len(nodes)):
        updated = None
        for (u, v, w, c, txt) in edges:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                pred[v] = (u, v, w, c, txt)
                updated = v
        if updated is None:
            break
    if updated is not None:
        # walk predecessors n times to land on the cycle, then collect it
        x = updated
        for _ in range(len(nodes)):
            x = pred[x][0]
        cyc, y = [], x
        while True:
            e = pred[y]
            cyc.append(e)
            y = e[0]
            if y == x:
                break
        cyc.reverse()
        return TimingResult(False, {}, {}, {}, cyc)
    root = nodes[0] if nodes else None
    sched = {n: dist[n] - dist[root] for n in nodes} if root else {}

    # Tightest bounds relative to the root: upper(v) = shortest path root->v,
    # lower(v) = -shortest path v->root.
    def sp(src):
        d = {n: None for n in nodes}
        d[src] = 0
        for _ in range(len(nodes)):
            ch = False
            for (u, v, w, c, txt) in edges:
                if d[u] is not None and (d[v] is None or d[u] + w < d[v]):
                    d[v] = d[u] + w
                    ch = True
            if not ch:
                break
        return d

    up = sp(root) if root else {}
    lower = {}
    for n in nodes:
        dn = sp(n)
        lower[n] = -dn[root] if dn[root] is not None else 0
    return TimingResult(True, sched, up, lower, [])


# --------------------------------------------------------------------------- checks

class Checker:
    def __init__(self, spec: Spec):
        self.spec = spec
        self.diags: list[Diagnostic] = []
        self.gold = spec.project.profile == "gold"

    def error(self, code, msg, line=None, **kw):
        self.diags.append(Diagnostic(code, "error", msg, line, **kw))

    def warn(self, code, msg, line=None, **kw):
        self.diags.append(Diagnostic(code, "warning", msg, line, **kw))

    def lint(self, code, msg, line=None, **kw):
        self.diags.append(Diagnostic(code, "error" if self.gold else "warning", msg, line, **kw))

    def run(self) -> list[Diagnostic]:
        for f in (self.i10_ladder, self.i1_partition, self.i2_coverage, self.i3_monotone,
                  self.i4_appeals, self.i5_bodies, self.i6_escalation, self.i7_scope,
                  self.i8_timing, self.i9_channels, self.i11_capture, self.i12_jurisdiction,
                  self.i13_accountability, self.i14_neutral, self.i15_agent_responses,
                  self.gold_lints):
            f()
        self.apply_waivers()
        return self.diags

    # ---------------------------------------------------------------- AI and automated agents
    def i13_accountability(self):
        """Every kind of actor answers, through a finite chain, to an accountable
        actor (a person or organisation).  Cycles are contradictions (I6);
        dead ends are gaps (I13)."""
        sp = self.spec
        for a in sp.actors:
            if a.accountable:
                continue
            seen, x = [], a
            while x is not None and not x.accountable and x.id not in seen:
                seen.append(x.id)
                x = sp.get("actors", x.answerable) if x.answerable else None
            if x is not None and not x.accountable:
                cyc = seen[seen.index(x.id):] + [x.id]
                self.error("I6", "answerability cycle: " + " -> ".join(cyc) + " (no one is accountable)", a.line,
                           related=[sp.get("actors", i).line for i in cyc])
            elif x is None:
                self.error("I13", f"actor '{a.id}' is not accountable and no accountable actor answers for it "
                                  f"(chain: {' -> '.join(seen)})", a.line, subject=a.id)

    def i14_neutral(self):
        """A neutral factor never changes the prescribed response, in either direction."""
        sp = self.spec
        if not sp.prescription.base:
            return
        for f in sp.factors:
            if not f.neutral:
                continue
            for sev, fl in sp.incidents():
                if fl[f.id]:
                    continue
                r0, _ = sp.prescribe(sev, fl)
                r1, fired = sp.prescribe(sev, {**fl, f.id: True})
                if r0 != r1:
                    on = [k for k, v in fl.items() if v]
                    culprits = [r for r in sp.prescription.rules if f.id in r.cond.factors()]
                    self.error("I14", f"neutral factor '{f.id}' changes the response: severity {sev}"
                                      f"{', ' + ', '.join(on) if on else ''} gets '{sp.tier_of_rank(r0).id}' without it "
                                      f"but '{sp.tier_of_rank(r1).id}' with it", culprits[0].line if culprits else f.line,
                               related=[r.line for r in culprits],
                               witness={"severity": sev, "factors": on, "without": sp.tier_of_rank(r0).id,
                                        "with": sp.tier_of_rank(r1).id})
                    break

    def i15_agent_responses(self):
        """When the code recognises automated agents, every response above the
        floor says what it means for an agent's account (block, revoke, ...);
        the response itself always reaches the accountable actor."""
        sp = self.spec
        agents = [a for a in sp.actors if not a.accountable]
        if not agents:
            return
        for t in sp.tiers_by_rank():
            if t.punitive and not t.agent_action:
                self.error("I15", f"tier '{t.id}' does not say what it means for an automated agent "
                                  f"({', '.join(a.id for a in agents)}): add 'agent_action \"...\"'", t.line,
                           subject=t.id)

    def apply_waivers(self):
        used = set()
        for d in self.diags:
            if d.code not in WAIVABLE or d.level not in ("error", "warning"):
                continue
            for i, w in enumerate(self.spec.waivers):
                if w.code == d.code and (w.subject is None or w.subject == d.subject):
                    d.level, d.waiver = "waived", w.reason
                    used.add(i)
                    break
        for i, w in enumerate(self.spec.waivers):
            if i not in used:
                self.warn("W", f"waiver of {w.code}" + (f" for '{w.subject}'" if w.subject else "")
                          + " matches no diagnostic: remove it", w.line)

    # I10 first: other checks assume a sane ladder
    def i10_ladder(self):
        sp = self.spec
        if not sp.tiers:
            self.error("I10", "the sanction ladder has no tiers")
            return
        ranks = {}
        for t in sp.tiers:
            if t.rank in ranks:
                self.error("I10", f"tiers '{ranks[t.rank].id}' and '{t.id}' share rank {t.rank}",
                           t.line, related=[ranks[t.rank].line])
            ranks[t.rank] = t
        lad = sp.tiers_by_rank()
        if lad[0].rank != 0:
            self.warn("I10", f"lowest tier '{lad[0].id}' has rank {lad[0].rank}; ranks should start at 0", lad[0].line)
        for a, b in zip(lad, lad[1:]):
            if a.permanent and not b.permanent:
                self.error("I10", f"tier '{a.id}' is permanent but the more severe tier '{b.id}' is not",
                           b.line, related=[a.line])
            if a.duration_days is not None and b.duration_days is not None and a.duration_days > b.duration_days:
                self.error("I10", f"ladder durations decrease: '{a.id}' lasts {a.duration_days}d "
                                  f"but more severe '{b.id}' lasts {b.duration_days}d",
                           b.line, related=[a.line],
                           witness={"lighter": a.id, "heavier": b.id})
        if not sp.prescription.base:
            self.error("I10", "the prescription has no 'base' tier", sp.prescription.line)
            return
        if not any(True for _ in sp.valuations()):
            self.error("I10", "the factor implications admit no incident at all")
            return
        reached = {sp.prescribe(s, f)[0] for s, f in sp.incidents()}
        for t in lad:
            if t.rank not in reached:
                self.warn("I10", f"tier '{t.id}' is unreachable: no incident is prescribed it", t.line,
                          subject=t.id)

    def i1_partition(self):
        seen = {}
        for b in self.spec.behaviors:
            if b.id in seen and seen[b.id].polarity != b.polarity:
                self.error("I1", f"behavior '{b.id}' is declared both {seen[b.id].polarity} and {b.polarity}",
                           b.line, related=[seen[b.id].line])
            seen.setdefault(b.id, b)
        enc = [b for b in self.spec.behaviors if b.polarity == "encouraged"]
        for b in enc:
            if b.severity is not None or b.min_tier:
                self.error("I1", f"encouraged behavior '{b.id}' carries a severity/min_tier", b.line)

    def i2_coverage(self):
        sp = self.spec
        if not sp.prescription.base:
            return
        no_flags = {f: False for f in sp.factor_ids}
        for b in sp.behaviors:
            if b.polarity != "restricted":
                continue
            if b.severity is None:
                # assessed case by case: nothing to check, unless a floor is promised
                if b.min_tier:
                    self.error("I2", f"'{b.id}' promises a floor tier but has no severity to apply it at", b.line)
                continue
            if not (sp.sev_lo <= b.severity <= sp.sev_hi):
                self.error("I2", f"severity {b.severity} of '{b.id}' is outside the scale "
                                 f"{sp.sev_lo}..{sp.sev_hi}", b.line)
                continue
            if b.min_tier:
                got, _ = sp.prescribe(b.severity, no_flags)
                need = sp.tier(b.min_tier).rank
                if got < need:
                    self.error("I2", f"'{b.id}' (severity {b.severity}) must be met with at least "
                                     f"'{b.min_tier}', but a first, non-aggravated occurrence is prescribed "
                                     f"'{sp.tier_of_rank(got).id}'", b.line,
                               witness={"behavior": b.id, "severity": b.severity, "prescribed": sp.tier_of_rank(got).id})
        if not any(b.polarity == "restricted" for b in sp.behaviors):
            self.error("I2", "no restricted behaviors are declared")

    def i3_monotone(self):
        """Without factor implications the incident space is a product of chains,
        and monotonicity along covering pairs suffices (raise severity by one, or
        switch one factor on).  With implications the consistent valuations form
        a sublattice that is not a product, so every comparable pair is checked."""
        sp = self.spec
        if not sp.prescription.base or any(sp.tier(r.tier) is None for r in sp.prescription.rules):
            return
        incs = list(sp.incidents())
        has_imp = any(f.implies for f in sp.factors)

        def leq(a, b):
            return a[0] <= b[0] and all(not a[1][f] or b[1][f] for f in sp.factor_ids)

        def why(a, b):
            parts = []
            if b[0] > a[0]:
                parts.append(f"severity {a[0]}->{b[0]}")
            parts += [f"'{f}' becomes true" for f in sp.factor_ids if b[1][f] and not a[1][f]]
            return ", ".join(parts)

        pairs = []
        if has_imp:
            pairs = [(a, b) for a in incs for b in incs if a is not b and leq(a, b)]
        else:
            for sev, flags in incs:
                if sev < sp.sev_hi:
                    pairs.append(((sev, flags), (sev + 1, flags)))
                for f in sp.factor_ids:
                    if not flags[f]:
                        pairs.append(((sev, flags), (sev, {**flags, f: True})))
        for (s0, f0), (s1, f1) in pairs:
            r0, fired0 = sp.prescribe(s0, f0)
            r1, _ = sp.prescribe(s1, f1)
            if r1 < r0:
                lost = [r for r in fired0 if not r.cond.eval(s1, f1) and sp.tier(r.tier).rank > r1]
                self.error("I3", f"ladder not monotone: incident (severity {s0}, "
                                 f"{_fl(f0)}) gets '{sp.tier_of_rank(r0).id}' but the worse incident "
                                 f"({why((s0, f0), (s1, f1))}) gets only '{sp.tier_of_rank(r1).id}'",
                           lost[0].line if lost else sp.prescription.line,
                           related=[r.line for r in lost],
                           witness={"lesser": {"severity": s0, **f0},
                                    "greater": {"severity": s1, **f1},
                                    "tiers": [sp.tier_of_rank(r0).id, sp.tier_of_rank(r1).id]})
                return  # one counterexample is enough
        if not all(r.cond.is_positive() for r in sp.prescription.rules):
            neg = [r for r in sp.prescription.rules if not r.cond.is_positive()]
            self.diags.append(Diagnostic("I3", "info",
                                         "ladder is monotone, but only semantically: guards on lines "
                                         + ", ".join(str(r.line) for r in neg)
                                         + " are not positive, so monotonicity is not guaranteed by construction",
                                         neg[0].line))

    def i4_appeals(self):
        sp = self.spec
        for t in sp.tiers_by_rank():
            deciders = sp.deciders(t)
            if not deciders:
                self.error("I4", f"tier '{t.id}' has no deciding body (set 'decided_by')", t.line, subject=t.id)
                continue
            if not t.punitive:
                continue
            if t.appeal_none:
                self.error("I4", f"punitive tier '{t.id}' (rank {t.rank}) has no appeal path", t.line, subject=t.id)
                continue
            for d in deciders:
                if sp.body(d) and sp.body(d).external:
                    continue  # an external body's decisions follow its own appeal rules
                ap = sp.appeal_of(t, d)
                who = f" decided by '{d}'" if len(deciders) > 1 else ""
                if ap is None:
                    self.error("I4", f"'{t.id}'{who} has no appeal path (declare 'appeal <body> within <dur>' "
                                     f"on the tier or 'appeal from {d} to <body>')", t.line, subject=t.id)
                    continue
                to, window = ap
                if to == d:
                    self.error("I4", f"appeals from '{t.id}'{who} go to the deciding body '{d}' itself",
                               t.line, subject=t.id)
                    continue
                if window is None:
                    self.error("I4", f"appeal from '{t.id}'{who} to '{to}' has no filing window", t.line,
                               subject=t.id)
                a, db = sp.body(to), sp.body(d)
                shared = set(a.drawn_from) & set(db.drawn_from) if a and db else set()
                if shared:
                    self.lint("I4", f"appeal body '{a.id}' is not independent of '{db.id}': both draw on "
                                    f"role(s) {', '.join(sorted(shared))}", t.line, related=[a.line, db.line],
                              subject=t.id)

    def i5_bodies(self):
        for b in self.spec.bodies:
            if b.external:
                continue
            if b.members < 1:
                self.error("I5", f"body '{b.id}' has no members", b.line, subject=b.id)
            elif b.quorum is None:
                self.error("I5", f"body '{b.id}' states no quorum", b.line, subject=b.id)
            elif not (1 <= b.quorum <= b.members):
                self.error("I5", f"body '{b.id}': quorum {b.quorum} must be in 1..{b.members}", b.line, subject=b.id)
            elif b.members + b.alternates - 1 < b.quorum:
                self.error("I5", f"body '{b.id}' cannot reach quorum ({b.quorum}) if one of its "
                                 f"{b.members} members recuses for a conflict of interest"
                                 + (f" (counting {b.alternates} alternates)" if b.alternates else ""), b.line,
                           witness={"members": b.members, "alternates": b.alternates, "quorum": b.quorum},
                           subject=b.id)
            if not b.drawn_from:
                self.warn("I5", f"body '{b.id}' does not say which roles it is drawn from", b.line, subject=b.id)

    def i6_escalation(self):
        """Escalation cycles are contradictions (a case could bounce forever);
        appointment cycles are legitimate co-optation, reported under I11."""
        sp = self.spec
        for attr, what in (("escalates_to", "escalation"), ("appointed_by", "appointment")):
            for b in sp.bodies:
                seen, x = [], b
                while x is not None and getattr(x, attr):
                    if x.id in seen:
                        break
                    seen.append(x.id)
                    x = sp.body(getattr(x, attr))
                if x is not None and x.id in seen:
                    cyc = seen[seen.index(x.id):] + [x.id]
                    if attr == "escalates_to":
                        self.error("I6", f"{what} cycle: " + " -> ".join(cyc), b.line,
                                   related=[sp.body(i).line for i in cyc])
                    else:
                        self.warn("I11", "self-perpetuating appointment: " + " -> ".join(cyc), b.line,
                                  related=[sp.body(i).line for i in cyc], subject=b.id)
                    break

    def i7_scope(self):
        sc = self.spec.scopes
        if not any(s.covered for s in sc):
            self.error("I7", "no scope is covered: the code applies nowhere")
            return
        needs = [s for s in sc if s.covered and s.kind in ("online", "event")]
        if needs and not any(s.covered and s.kind == "representation" for s in sc):
            self.error("I7", "scope not closed under representation: "
                             f"'{needs[0].id}' is covered but no covered scope of kind 'representation' exists",
                       needs[0].line)

    def i8_timing(self):
        for p in self.spec.processes:
            if not p.steps:
                self.error("I8", f"process '{p.id}' has no steps", p.line)
                continue
            if p.steps[0].constraints:
                self.error("I8", f"the first step '{p.steps[0].id}' of '{p.id}' is the time origin and "
                                 "cannot carry constraints", p.steps[0].line)
            res = solve_timing(p)
            if not res.feasible:
                lines = [e[3].line for e in res.conflict if e[3] is not None]
                total = sum(e[2] for e in res.conflict)
                self.error("I8", f"deadlines in process '{p.id}' contradict each other "
                                 f"(cycle slack {total} days): " + "; ".join(e[4] for e in res.conflict),
                           lines[0] if lines else p.line, related=lines,
                           witness={"cycle": [e[4] for e in res.conflict]})
                continue
            for s in p.steps[1:]:
                if res.upper.get(s.id) is None:
                    self.warn("I8", f"step '{s.id}' of '{p.id}' has no deadline relative to "
                                    f"'{p.steps[0].id}' (no SLA can be stated for it)", s.line, subject=s.id)
                # several documents stating different deadlines for the same step
                within = [c for c in s.constraints if c.kind == "within"]
                by_ref: dict[str, list] = {}
                for c in within:
                    by_ref.setdefault(c.ref, []).append(c)
                for ref, cs in by_ref.items():
                    if len({c.days for c in cs}) > 1:
                        tight = min(cs, key=lambda c: c.days)
                        self.warn("I8", f"the sources disagree on when '{s.id}' must happen after '{ref}': "
                                        + "; ".join(f"{c.duration} per {c.source or 'line ' + str(c.line)}" for c in cs)
                                        + f". Only the strictest ({tight.duration}) binds; the others mislead.",
                                  s.line, related=[c.line for c in cs], subject=s.id)

    def i9_channels(self):
        sp = self.spec
        if not sp.channels:
            self.error("I9", "no reporting channel is declared")
        for c in sp.channels:
            if not c.handled_by:
                self.error("I9", f"channel '{c.id}' has no handling body", c.line, subject=c.id)
            if not c.process:
                self.error("I9", f"channel '{c.id}' is not bound to a process", c.line, subject=c.id)
            if not c.confidential:
                self.lint("I9", f"channel '{c.id}' makes no confidentiality guarantee", c.line, subject=c.id)
            if c.process and c.handled_by:
                p = sp.get("processes", c.process)
                if p and p.owner and p.owner != c.handled_by:
                    self.warn("I9", f"channel '{c.id}' is handled by '{c.handled_by}' but its process "
                                    f"'{p.id}' is owned by '{p.owner}'", c.line, subject=c.id)

    def i11_capture(self):
        for b in self.spec.bodies:
            if b.external or b.quorum is None or b.max_per_employer is None:
                continue
            if b.max_per_employer >= b.quorum:
                self.error("I11", f"body '{b.id}': up to {b.max_per_employer} members may share an employer, "
                                  f"enough to form a quorum of {b.quorum} on their own", b.line, subject=b.id)

    def i12_jurisdiction(self):
        sp = self.spec
        j = sp.jurisdiction
        if j is None:
            # No jurisdiction block: every case goes to the body that decides it,
            # including a case in which that whole body is conflicted.
            for bid in sp.implicit_deciders():
                b = sp.body(bid)
                if b.external:
                    continue
                self.error("I12", f"there is no 'jurisdiction' block, so every case is decided by '{bid}', "
                                  f"including a case that involves it as a whole (declare a 'jurisdiction' block "
                                  f"that routes 'involves {bid}' to another body, or waive I12 for {bid})",
                           b.line, witness={"case": [f"involves:{bid}"], "body": bid}, subject=bid)
            return
        fired, reported = set(), set()
        for case in sp.cases():
            body, rule = sp.route(case)
            if rule is not None:
                fired.add(rule.line)
            on = [k for k, v in case.items() if v]
            if body is None:
                self.error("I12", "a case has no handling body (no route matches and there is no default): "
                                  + (", ".join(on) or "no facts"), j.line, witness={"case": on})
                return
            if case.get(f"involves:{body}") and body not in reported and not sp.body(body).external:
                reported.add(body)
                self.error("I12", f"case [{', '.join(on)}] is routed to '{body}', which is involved in it",
                           rule.line if rule else j.line, witness={"case": on, "body": body}, subject=body)
        for r in j.routes:
            if r.line not in fired:
                self.warn("I12", f"route on line {r.line} never applies: earlier routes catch every case it covers",
                          r.line)

    def gold_lints(self):
        sp = self.spec
        for t in sp.tiers:
            if not t.repair:
                self.lint("G1", f"tier '{t.id}' states no repair action (Contributor Covenant 3.0 "
                                "'Addressing and Repairing Harm')", t.line, subject=t.id)
        tags = {tg for c in sp.clauses for tg in c.tags}
        for tag, code, what in (("anti_retaliation", "G2", "an anti-retaliation clause"),
                                ("false_reports", "G3", "a false/bad-faith report clause"),
                                ("confidentiality", "G4", "a confidentiality clause")):
            if tag not in tags:
                self.lint(code, f"no clause tagged '{tag}': the suite lacks {what}")
        if sp.transparency is None or not sp.transparency.cadence:
            self.lint("G5", "no transparency reporting is declared")
        elif not sp.transparency.anonymized:
            self.lint("G5", "transparency reports are not declared anonymized", sp.transparency.line)
        btags = {t for b in sp.behaviors for t in b.tags}
        if "digital_safety" not in btags:
            self.lint("G6", "no restricted behavior is tagged 'digital_safety' (doxxing, deepfakes, brigading)")
        for p in sp.processes:
            res = solve_timing(p)
            if res.feasible and len(p.steps) > 1:
                first = p.steps[1]
                if res.upper.get(first.id) is None:
                    self.lint("G7", f"process '{p.id}' promises no time for its first response ('{first.id}')",
                              first.line, subject=p.id)
        if not sp.values:
            self.lint("G8", "no values statement ('value' declarations)")
        has_agents = any(not a.accountable for a in sp.actors)
        has_ai_behavior = any("ai" in b.tags for b in sp.behaviors)
        if not (has_agents or has_ai_behavior):
            self.lint("G9", "the code does not address automated agents or AI tools: no 'actor' answerable "
                            "through an accountable one, and no restricted behavior tagged 'ai'")


def _fl(flags: dict[str, bool]) -> str:
    on = [k for k, v in flags.items() if v]
    return "factors: " + (", ".join(on) if on else "none")


def check(spec: Spec) -> list[Diagnostic]:
    return Checker(spec).run()
