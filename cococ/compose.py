"""Cross-spec composition: does a spec agree with the federation(s) above it?

A child spec (e.g. Kubernetes) declares

    federation cncf "cncf.coco" {
      as project                  # the parent's body this whole spec plays ('as none': unknown to the parent)
      map cocc => project         # child body/fact  =>  parent body/fact
      map cncf_cocc => cocc
      map multi_project => multi_project
      assume project_team         # parent fact that always holds for the child's cases
    }

and the parent may itself declare a federation (CNCF within the Linux
Foundation), forming a *chain*.  Two kinds of check are run.

1. Pairwise, on every edge of the chain (child within parent).
   A *joint case* values the child's case variables plus the parent's
   variables that are neither mapped nor assumed (*free*: the child says
   nothing about them, so agreement must hold for both values).  With
   ``a = child.route(k)``, ``b = parent.route(tr(k))`` and the child's answer
   projected into the parent (internal body -> the ``as`` body; mapped
   external body -> its image; otherwise nothing):

     agree       proj(a) = b; or the child keeps the case and the parent
                 claims no handler for it
     forward     the child hands the case to an internal parent body Y, the
                 parent routes it to Z: Y applies the parent's own rules
     F1 keeps    child keeps it by an explicit route; parent assigns it elsewhere
     F2 silent   child keeps it only by its default route; parent assigns it elsewhere
     F1 bounce   child hands it off; parent says the child must keep it
     F1 leaves   child sends it to a body the parent does not know
     F1 misdirect child hands it to an external parent body the parent does not route it to
     F4 unaccepted child hands it to the parent, whose documents name no handler for it
     F3          appeal rights the parent grants against the child's decisions

2. Chain resolution, from the leaf.  Every leaf case is followed through its
   hand-offs: at each level the case (translated into that level's
   vocabulary) is routed; an internal handler resolves it; an external
   handler mapped to the next level hands it up.  A path ends

     resolved    at an internal body of some level (or an external body of the top level)
     C1 bounce   the next level sends it back to the level below
     C2 unaccepted the next level's documents name no handler for it
     C3 escapes  it is handed to an external body the next level does not know

   and every path that does not resolve is a finding.

All checks enumerate every joint case (at most 2^20).
"""
from __future__ import annotations

import itertools
import os
from dataclasses import dataclass, field

from .diag import Diagnostic, has_errors
from .model import Spec, load_file

MAX_JOINT_VARS = 20


# --------------------------------------------------------------------------- bindings

@dataclass
class Binding:
    """One edge child -> parent, with the translation of case variables."""
    child: Spec
    child_path: str
    fed: object
    parent: Spec | None = None
    parent_path: str = ""
    bmap: dict = field(default_factory=dict)    # child body -> parent body
    fmap: dict = field(default_factory=dict)    # parent fact -> [child facts]
    imap: dict = field(default_factory=dict)    # parent involves:B -> [child involves:A]
    fixed: dict = field(default_factory=dict)   # parent fact -> constant
    free: list = field(default_factory=list)    # parent vars left free
    diags: list = field(default_factory=list)

    @property
    def as_body(self):
        return self.fed.as_body

    def translate(self, kc: dict, free_vals: dict) -> dict:
        kp = dict(free_vals)
        kp.update(self.fixed)
        for pv, cs in self.fmap.items():
            kp[pv] = any(kc[c] for c in cs)
        for pv, cs in self.imap.items():
            kp[pv] = any(kc[c] for c in cs)
        return kp

    def proj(self, a):
        b = self.child.body(a) if a else None
        if b is None:
            return None
        if not b.external:
            return self.as_body
        return self.bmap.get(a)


def bind(child: Spec, child_path: str, fed) -> Binding:
    path = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(child_path)), fed.path))
    bd = Binding(child, child_path, fed, parent_path=path)
    err = lambda msg, line=fed.line: bd.diags.append(Diagnostic("F0", "error", msg, line))
    if not os.path.exists(path):
        err(f"federation '{fed.name}': parent spec not found: {path}")
        return bd
    parent, pd = load_file(path)
    if parent is None or has_errors(pd):
        err(f"federation '{fed.name}': parent spec {fed.path} does not elaborate")
        return bd
    bd.parent = parent
    if parent.jurisdiction is None or child.jurisdiction is None:
        err(f"federation '{fed.name}': both specs need a 'jurisdiction' block to be composed")
        return bd
    if fed.as_body is not None and parent.body(fed.as_body) is None:
        err(f"federation '{fed.name}': the parent has no body '{fed.as_body}'")
        return bd
    for a, b, line in fed.maps:
        if child.body(a) is not None:
            if parent.body(b) is None:
                err(f"'{a}' is a body here, but the parent has no body '{b}'", line)
                continue
            bd.bmap[a] = b
            bd.imap.setdefault(f"involves:{b}", []).append(f"involves:{a}")
        else:
            if parent.get("facts", b) is None:
                err(f"'{a}' is a fact here, but the parent has no fact '{b}'", line)
                continue
            bd.fmap.setdefault(b, []).append(a)
    for f, v, line in fed.assumes:
        if parent.get("facts", f) is None:
            err(f"assumed fact '{f}' is not a fact of the parent", line)
        bd.fixed[f] = v
    bd.free = [v for v in parent.case_vars if v not in bd.fmap and v not in bd.imap and v not in bd.fixed]
    return bd


def _popcount_order(nvars: int):
    """All bit-vectors, fewest true bits first, so witnesses are minimal."""
    for k in range(nvars + 1):
        for on in itertools.combinations(range(nvars), k):
            bits = [False] * nvars
            for i in on:
                bits[i] = True
            yield bits


def _case_text(w):
    return ", ".join(x.replace("involves:", "involves ") for x in w) or "no special facts"


# --------------------------------------------------------------------------- pairwise

@dataclass
class Finding:
    """One pairwise disagreement, grouped by the child's route that causes it.
    ``parents`` maps each (parent body | None, parent route line | None) onto a
    minimal witness case (its true joint variables).  The keys are the
    finding's complete *signatures*, which the Lean certificate proves to be
    exactly the disagreements."""
    kind: str
    child_body: str | None
    child_line: int | None
    parents: dict = field(default_factory=dict)
    count: int = 0


@dataclass
class CompositionResult:
    federation: str
    child: Spec
    child_path: str
    parent: Spec | None
    parent_path: str
    binding: Binding | None = None
    diags: list[Diagnostic] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    cases: int = 0
    agree: int = 0
    forward: int = 0
    joint_vars: list = field(default_factory=list)

    # kept for the Lean emitter
    @property
    def free_vars(self): return self.binding.free
    @property
    def fmap(self): return self.binding.fmap
    @property
    def imap(self): return self.binding.imap
    @property
    def fixed(self): return self.binding.fixed
    @property
    def bmap(self): return self.binding.bmap


def classify(bd: Binding, a, ra, b, rb) -> str:
    """The verdict table of the module docstring (mirrored exactly in Lean)."""
    child = bd.child
    if a is None:
        return "agree" if b is None else "silent"
    internal_a = not child.body(a).external
    p = bd.proj(a)
    if b is None:
        if internal_a:
            return "agree"
        return "leaves" if p is None else "unaccepted"
    if p == b:
        return "agree"
    if internal_a:
        return "keeps" if ra is not None else "silent"
    if p is None:
        return "leaves"
    if b == bd.as_body:
        return "bounce"
    if not bd.parent.body(p).external:
        return "forward"
    return "misdirect"


def _compose_edge(bd: Binding) -> CompositionResult:
    child, parent, fed = bd.child, bd.parent, bd.fed
    res = CompositionResult(fed.name, child, bd.child_path, parent, bd.parent_path, bd, list(bd.diags))
    if res.diags:
        return res
    cvars = child.case_vars
    allvars = cvars + [f"{fed.name}.{v}" for v in bd.free]
    res.joint_vars = allvars
    if len(allvars) > MAX_JOINT_VARS:
        res.diags.append(Diagnostic("F0", "error", f"composition ranges over {len(allvars)} joint case variables "
                                    f"(limit {MAX_JOINT_VARS}); map or assume more of the parent's facts", fed.line))
        return res
    seen: dict[tuple, Finding] = {}
    for bits in _popcount_order(len(allvars)):
        kc = dict(zip(cvars, bits[: len(cvars)]))
        kp = bd.translate(kc, dict(zip(bd.free, bits[len(cvars):])))
        a, ra = child.route(kc)
        b, rb = parent.route(kp)
        res.cases += 1
        kind = classify(bd, a, ra, b, rb)
        if kind == "agree":
            res.agree += 1
            continue
        if kind == "forward":
            res.forward += 1
            continue
        key = (kind, a, ra.line if ra else None) + ((b, rb.line if rb else None) if kind == "silent" else ())
        f = seen.setdefault(key, Finding(kind, a, ra.line if ra else None))
        f.count += 1
        sig = (b, rb.line if rb else None)
        if sig not in f.parents:  # first hit is minimal (fewest true variables)
            f.parents[sig] = [v for v, on in zip(allvars, bits) if on]
    res.findings = list(seen.values())

    pname = os.path.basename(bd.parent_path)
    for f in res.findings:
        cl = f"line {f.child_line}" if f.child_line else "its default route"
        by_body: dict = {}
        for (b, ln), w in f.parents.items():   # one example per parent body in the message
            by_body.setdefault(b, (ln, w))
        alts = "; ".join((f"'{b}'" if b else "no body") +
                         (f" ({pname} line {ln})" if ln else f" ({pname}'s default route)" if b else "") +
                         f" e.g. for [{_case_text(w)}]" for b, (ln, w) in by_body.items())
        n = f"{f.count} joint case{'s' if f.count != 1 else ''}"
        k = f.kind
        if k == "keeps":
            msg = f"conflict: this spec keeps such cases at '{f.child_body}' ({cl}), but {fed.name} assigns them to {alts} [{n}]"
        elif k == "silent":
            msg = (f"silent: this spec states no rule, so '{f.child_body}' keeps such cases by default, "
                   f"but {fed.name} requires them to go to {alts} [{n}]")
        elif k == "bounce":
            msg = (f"conflict: this spec hands such cases to '{f.child_body}' ({cl}), but {fed.name} says this "
                   f"spec must keep them: {alts} — the case would be sent back [{n}]")
        elif k == "leaves":
            msg = (f"conflict: this spec sends such cases to '{f.child_body}' ({cl}), a body {fed.name} does not "
                   f"know; {fed.name} assigns them to {alts} [{n}]")
        elif k == "unaccepted":
            msg = (f"unaccepted: this spec hands such cases to '{f.child_body}' ({cl}), but {fed.name}'s documents "
                   f"name no handler for them, e.g. for [{_case_text(next(iter(f.parents.values())))}] [{n}]")
        else:
            msg = f"conflict: this spec hands such cases to '{f.child_body}' ({cl}), but {fed.name} assigns them to {alts} [{n}]"
        code, level = {"silent": ("F2", "warning"), "unaccepted": ("F4", "warning")}.get(k, ("F1", "error"))
        res.diags.append(Diagnostic(code, level, msg, f.child_line or child.jurisdiction.line,
                                    witness={"case": next(iter(f.parents.values())), "kind": k}))
    _appeals(bd, res)
    return res


def _appeals(bd: Binding, res: CompositionResult):
    child, parent, fed = bd.child, bd.parent, bd.fed
    rev = {}
    for a, b in bd.bmap.items():
        rev.setdefault(b, []).append(a)
    for e in parent.appeals:
        if fed.as_body is None or e.frm != fed.as_body:
            continue
        targets = rev.get(e.to, [])
        for t in child.tiers_by_rank():
            if not t.punitive:
                continue
            for d in child.deciders(t):
                if child.body(d).external:
                    continue
                ap = child.appeal_of(t, d)
                grounds = f" ({e.grounds})" if e.grounds else ""
                if ap is None:
                    res.diags.append(Diagnostic(
                        "F3", "warning",
                        f"{fed.name} lets decisions of '{fed.as_body}' be appealed to '{e.to}'{grounds}, but this "
                        f"spec states no appeal for '{t.id}' decided by '{d}'", t.line, subject=t.id))
                elif ap[0] not in targets:
                    res.diags.append(Diagnostic(
                        "F3", "error",
                        f"this spec sends appeals of '{t.id}' to '{ap[0]}', but {fed.name} sends appeals of "
                        f"'{fed.as_body}' decisions to '{e.to}'", t.line, subject=t.id))
                elif e.window and ap[1] and ap[1].days != e.window.days:
                    res.diags.append(Diagnostic(
                        "F3", "error",
                        f"appeal window for '{t.id}' is {ap[1]} here but {e.window} in {fed.name}", t.line,
                        subject=t.id))


# --------------------------------------------------------------------------- chains

@dataclass
class ChainFinding:
    kind: str                 # bounce | unaccepted | escapes
    path: tuple               # ((level, body | None, line | None), ...)
    witness: list
    count: int = 0


@dataclass
class ChainResult:
    """Resolution of every leaf case through a chain of federations."""
    levels: list              # [(spec, path)], leaf first
    bindings: list            # bindings[i]: levels[i] -> levels[i+1]
    joint_vars: list = field(default_factory=list)
    free_by_level: list = field(default_factory=list)   # free vars introduced at level i (i >= 1)
    cases: int = 0
    resolved: dict = field(default_factory=dict)        # (level, body) -> count
    findings: list[ChainFinding] = field(default_factory=list)
    diags: list[Diagnostic] = field(default_factory=list)

    @property
    def names(self):
        return [os.path.basename(p) for _, p in self.levels]


def chains(leaf: Spec, leaf_path: str) -> tuple[list[list[Binding]], list[Diagnostic]]:
    """Every root-ward chain of bindings from the leaf (a spec may declare
    several federations, giving a tree).  Cycles in the declarations are errors."""
    out, diags = [], []

    def walk(spec, path, acc, seen):
        if not spec.federations:
            if acc:
                out.append(acc)
            return
        for fed in spec.federations:
            bd = bind(spec, path, fed)
            if bd.diags:
                diags.extend(bd.diags)
                continue
            if bd.parent_path in seen:
                diags.append(Diagnostic("F0", "error", f"federation cycle: {' -> '.join(os.path.basename(s) for s in seen)}"
                                        f" -> {os.path.basename(bd.parent_path)}", fed.line))
                continue
            walk(bd.parent, bd.parent_path, acc + [bd], seen + [bd.parent_path])

    walk(leaf, leaf_path, [], [os.path.abspath(leaf_path)])
    return out, diags


def resolve_path(chain: list[Binding], cases: list[dict]):
    """Follow one leaf case (given as the case dict at every level) through
    its hand-offs.  Returns (outcome, path).  Mirrored exactly in Lean."""
    specs = [chain[0].child] + [b.parent for b in chain]
    path = []
    h, r = specs[0].route(cases[0])
    if h is None:
        return "unhandled", tuple(path)
    path.append((0, h, r.line if r else None))
    level = 0
    while True:
        sp = specs[level]
        if not sp.body(h).external:
            return "resolved", tuple(path)
        if level == len(chain):
            return "resolved", tuple(path)                    # external body of the top level
        bd = chain[level]
        y = bd.bmap.get(h)
        if y is None:
            return "escapes", tuple(path)
        h2, r2 = specs[level + 1].route(cases[level + 1])
        if h2 is None:
            return "unaccepted", tuple(path + [(level + 1, y, None)])
        path.append((level + 1, h2, r2.line if r2 else None))
        if bd.as_body is not None and h2 == bd.as_body:
            return "bounce", tuple(path)
        level, h = level + 1, h2


def _chain_check(chain: list[Binding]) -> ChainResult:
    leaf = chain[0].child
    res = ChainResult([(leaf, chain[0].child_path)] + [(b.parent, b.parent_path) for b in chain], chain)
    names = res.names
    allvars = list(leaf.case_vars)
    res.free_by_level = [[]]
    for i, bd in enumerate(chain):
        tag = os.path.splitext(names[i + 1])[0]
        res.free_by_level.append(bd.free)
        allvars += [f"{tag}.{v}" for v in bd.free]
    res.joint_vars = allvars
    if len(allvars) > MAX_JOINT_VARS:
        res.diags.append(Diagnostic("F0", "error", f"the chain ranges over {len(allvars)} joint case variables "
                                    f"(limit {MAX_JOINT_VARS})"))
        return res
    seen: dict = {}
    nleaf = len(leaf.case_vars)
    for bits in _popcount_order(len(allvars)):
        cases = [dict(zip(leaf.case_vars, bits[:nleaf]))]
        off = nleaf
        for i, bd in enumerate(chain):
            n = len(bd.free)
            cases.append(bd.translate(cases[-1], dict(zip(bd.free, bits[off: off + n]))))
            off += n
        outcome, path = resolve_path(chain, cases)
        res.cases += 1
        if outcome == "resolved":
            last = path[-1]
            res.resolved[(last[0], last[1])] = res.resolved.get((last[0], last[1]), 0) + 1
            continue
        f = seen.get((outcome, path))
        if f is None:
            f = seen[(outcome, path)] = ChainFinding(outcome, path, [v for v, on in zip(allvars, bits) if on])
        f.count += 1
    res.findings = list(seen.values())

    for f in res.findings:
        steps = " -> ".join(f"{names[l]}:'{b}'" + (f" (line {ln})" if ln else "") for l, b, ln in f.path)
        lvl = f.path[-1][0]
        if f.kind == "unaccepted":
            what = f"{names[lvl]} names no handler for it"
        elif f.kind == "bounce":
            what = f"{names[lvl]} sends it back to {names[lvl - 1]}"
        elif f.kind == "escapes":
            what = f"'{f.path[-1][1]}' is not known to {names[lvl + 1]}"
        else:
            what = "the leaf names no handler"
        code, level = {"bounce": ("C1", "error"), "unaccepted": ("C2", "warning"),
                       "escapes": ("C3", "error")}.get(f.kind, ("C2", "warning"))
        res.diags.append(Diagnostic(
            code, level, f"{f.kind}: a {names[0]} case with [{_case_text(f.witness)}] goes {steps}, but {what} "
                         f"[{f.count} joint case{'s' if f.count != 1 else ''}]",
            f.path[0][2] or leaf.jurisdiction.line, witness={"case": f.witness, "path": list(f.path)}))
    return res


# --------------------------------------------------------------------------- entry points

def compose(child: Spec, child_path: str) -> list[CompositionResult]:
    """Pairwise results for the child's own federations (one level)."""
    return [_compose_edge(bind(child, child_path, fed)) for fed in child.federations]


def compose_all(leaf: Spec, leaf_path: str) -> tuple[list[CompositionResult], list[ChainResult], list[Diagnostic]]:
    """Pairwise results on every edge reachable from the leaf, and chain
    resolution along every chain longer than one edge."""
    cs, diags = chains(leaf, leaf_path)
    edges, done = [], set()
    for chain in cs:
        for bd in chain:
            key = (os.path.abspath(bd.child_path), bd.fed.name)
            if key not in done:
                done.add(key)
                edges.append(_compose_edge(bd))
    chain_results = [_chain_check(c) for c in cs if len(c) > 1]
    if not cs and not diags:
        edges = compose(leaf, leaf_path)    # single edge with errors, reported pairwise
    return edges, chain_results, diags


# --------------------------------------------------------------------------- report

def markdown_report(child: Spec, results: list[CompositionResult], chain_results: list[ChainResult] = ()) -> str:
    L = [f"# Composition report: {child.project.name}", ""]
    if child.project.note:
        L += [f"> {child.project.note}", ""]
    for r in results:
        c = r.child
        pn = r.parent.project.name if r.parent else r.federation
        L += [f"## {c.project.name} within {pn}", ""]
        if r.parent is None or r.binding is None or not r.cases:
            L += [d.message for d in r.diags] + [""]
            continue
        fed = r.binding.fed
        role = (f"plays the role of **{r.parent.body(fed.as_body).title}**" if fed.as_body
                else "is not one of its bodies (its documents do not name it)")
        L += [f"{c.project.name} {role} in {pn}.", "", "| This spec | Parent spec |", "|---|---|"]
        for a, b, _ in fed.maps:
            ta = c.body(a).title if c.body(a) else f"fact *{a}*"
            tb = r.parent.body(b).title if r.parent.body(b) else f"fact *{b}*"
            L.append(f"| {ta} | {tb} |")
        for f, v, _ in fed.assumes:
            L.append(f"| (always, in this spec's cases) | fact *{f}* is {'true' if v else 'false'} |")
        L += ["", f"Joint cases checked: **{r.cases}**: {r.agree} agree, {r.forward} are forwarded under "
                  f"{pn}'s own transfer rules, {r.cases - r.agree - r.forward} disagree.", ""]
        errs = [d for d in r.diags if d.level == "error"]
        warns = [d for d in r.diags if d.level == "warning"]
        L += [f"### Conflicts ({len(errs)})", ""] + ([f"- {d.message}" for d in errs] or ["None."]) + [""]
        L += [f"### Gaps ({len(warns)})", ""] + ([f"- {d.message}" for d in warns] or ["None."]) + [""]
    for cr in chain_results:
        specs = [s for s, _ in cr.levels]
        L += ["## Chain: " + " → ".join(s.project.name for s in specs), "",
              f"Every {specs[0].project.name} case was followed through its hand-offs "
              f"({cr.cases} joint cases, including the facts each higher level adds).", "",
              "| Where the case ends | Joint cases |", "|---|---|"]
        for (lvl, b), n in sorted(cr.resolved.items(), key=lambda x: (x[0][0], -x[1])):
            L.append(f"| {specs[lvl].body(b).title} ({specs[lvl].project.name}) | {n} |")
        for f in cr.findings:
            L.append(f"| **{f.kind}** after {' → '.join(f'{specs[l].project.name}: {b}' for l, b, _ in f.path)} | {f.count} |")
        L += ["", f"### Chain findings ({len(cr.findings)})", ""]
        L += [f"- {d.message}" for d in cr.diags] or ["None."]
        L.append("")
    return "\n".join(L)
