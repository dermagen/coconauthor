"""Optional Z3 (SMT) backend: an independent second implementation of the
decidable invariants, used as an N-version cross-check of ``check.py``.

It encodes the prescription function and the deadline clauses symbolically
(linear integer arithmetic) and uses tracked assertions so that, when the
deadlines conflict, the unsat core names exactly the clauses involved --
the "ContractCheck" style of consistency diagnosis.
"""
from __future__ import annotations

from .diag import Diagnostic
from .model import Expr, Spec

try:
    import z3  # type: ignore
except ImportError:  # pragma: no cover - optional dependency
    z3 = None


def available() -> bool:
    return z3 is not None


def _zexpr(e: Expr, sev, fl):
    o, a = e.op, e.args
    if o == "true":
        return z3.BoolVal(True)
    if o == "flag":
        return fl[a[0]]
    if o == "cmp":
        n = a[2]
        return {">=": sev >= n, ">": sev > n, "<=": sev <= n, "<": sev < n,
                "==": sev == n, "!=": sev != n}[a[1]]
    if o == "not":
        return z3.Not(_zexpr(a[0], sev, fl))
    f = z3.And if o == "and" else z3.Or
    return f(_zexpr(a[0], sev, fl), _zexpr(a[1], sev, fl))


def _zrank(sp: Spec, sev, fl):
    r = z3.IntVal(sp.tier(sp.prescription.base).rank)
    for rule in sp.prescription.rules:
        rk = sp.tier(rule.tier).rank
        r = z3.If(z3.And(_zexpr(rule.cond, sev, fl), r < rk), z3.IntVal(rk), r)
    return r


def check_monotone(sp: Spec) -> list[Diagnostic]:
    s = z3.Solver()
    s1, s2 = z3.Ints("s1 s2")
    f1 = {f: z3.Bool(f"{f}_1") for f in sp.factor_ids}
    f2 = {f: z3.Bool(f"{f}_2") for f in sp.factor_ids}
    s.add(sp.sev_lo <= s1, s1 <= s2, s2 <= sp.sev_hi)
    for f in sp.factor_ids:
        s.add(z3.Implies(f1[f], f2[f]))
    for f in sp.factors:            # both incidents must be consistent valuations
        for g in f.implies:
            s.add(z3.Implies(f1[f.id], f1[g]), z3.Implies(f2[f.id], f2[g]))
    s.add(_zrank(sp, s1, f1) > _zrank(sp, s2, f2))
    if s.check() == z3.sat:
        m = s.model()
        lesser = {"severity": m.eval(s1).as_long(), **{f: z3.is_true(m.eval(f1[f], True)) for f in f1}}
        greater = {"severity": m.eval(s2).as_long(), **{f: z3.is_true(m.eval(f2[f], True)) for f in f2}}
        return [Diagnostic("I3", "error", f"[z3] ladder not monotone: {lesser} is prescribed more than {greater}",
                           sp.prescription.line, witness={"lesser": lesser, "greater": greater})]
    return []


def check_timing(sp: Spec) -> list[Diagnostic]:
    out = []
    for p in sp.processes:
        if not p.steps:
            continue
        s = z3.Solver()
        s.set(unsat_core=True)
        t = {st.id: z3.Int(f"t_{st.id}") for st in p.steps}
        root = p.steps[0].id
        s.add(t[root] == 0)
        for st in p.steps[1:]:
            s.add(t[st.id] >= t[root])
        labels = {}
        for st in p.steps:
            for i, c in enumerate(st.constraints):
                lab = z3.Bool(f"L{c.line}_{st.id}_{i}")
                labels[str(lab)] = (c, st)
                if c.kind == "within":
                    fml = z3.And(t[st.id] - t[c.ref] <= c.days, t[st.id] >= t[c.ref])
                elif c.kind == "after":
                    fml = t[st.id] >= t[c.ref]
                else:
                    fml = t[st.id] - t[c.ref] >= c.days
                s.assert_and_track(fml, lab)
        if s.check() == z3.unsat:
            core = [labels[str(x)] for x in s.unsat_core()]
            lines = sorted(c.line for c, _ in core)
            out.append(Diagnostic("I8", "error", f"[z3] deadlines in process '{p.id}' conflict; unsat core: "
                                  + "; ".join(f"{st.id} {c}" for c, st in core),
                                  lines[0] if lines else p.line, related=lines))
    return out


def check_coverage(sp: Spec) -> list[Diagnostic]:
    out = []
    nofl = {f: z3.BoolVal(False) for f in sp.factor_ids}
    for b in sp.behaviors:
        if b.polarity == "restricted" and b.min_tier and b.severity is not None:
            s = z3.Solver()
            s.add(_zrank(sp, z3.IntVal(b.severity), nofl) < sp.tier(b.min_tier).rank)
            if s.check() == z3.sat:
                out.append(Diagnostic("I2", "error", f"[z3] '{b.id}' is prescribed below its floor '{b.min_tier}'",
                                      b.line))
    return out


def cross_check(sp: Spec) -> list[Diagnostic]:
    if z3 is None:
        raise RuntimeError("z3 is not installed (pip install z3-solver, or: bash setup.sh --z3)")
    return check_monotone(sp) + check_timing(sp) + check_coverage(sp)
