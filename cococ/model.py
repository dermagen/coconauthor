"""Abstract model of a Code of Conduct specification, and elaboration from syntax.

The model is the *single source of truth*.  Every generated document, every
check, and every proof certificate is a function of a ``Spec`` value.

Elaboration turns the uniform statement tree from ``syntax.py`` into typed
objects, resolves every cross-reference, and reports well-formedness errors
(code ``E``).  Semantic invariants are checked separately in ``check.py``.
"""
from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import asdict, dataclass, field, is_dataclass

from .diag import WAIVABLE, Diagnostic
from .syntax import CocoSyntaxError, Duration, Stmt, Tok, parse

LANGUAGE_VERSION = "0.1"


# --------------------------------------------------------------------------- expressions
# Guard language for prescription rules:
#   expr := disj ;  disj := conj ('or' conj)* ;  conj := un ('and' un)*
#   un := 'not' un | '(' expr ')' | 'severity' OP NUMBER | FACTOR | 'true'

@dataclass(frozen=True)
class Expr:
    op: str                  # cmp | flag | not | and | or | true
    args: tuple = ()

    def eval(self, sev: int, flags: dict[str, bool]) -> bool:
        o, a = self.op, self.args
        if o == "true":
            return True
        if o == "flag":
            return flags[a[0]]
        if o == "cmp":
            _, rel, n = a
            return {">=": sev >= n, ">": sev > n, "<=": sev <= n, "<": sev < n,
                    "==": sev == n, "!=": sev != n}[rel]
        if o == "not":
            return not a[0].eval(sev, flags)
        if o == "and":
            return a[0].eval(sev, flags) and a[1].eval(sev, flags)
        if o == "or":
            return a[0].eval(sev, flags) or a[1].eval(sev, flags)
        raise ValueError(o)

    def is_positive(self) -> bool:
        """Syntactically upward-closed: no negation, severity only bounded below.
        Positive guards make the max-of-rules prescription monotone *by construction*
        (theorem `positive_rules_monotone` in docs/FORMAL_BASIS.md)."""
        o, a = self.op, self.args
        if o in ("true", "flag"):
            return True
        if o == "cmp":
            return a[1] in (">=", ">")
        if o == "not":
            return False
        return all(x.is_positive() for x in a)

    def factors(self) -> set[str]:
        if self.op == "flag":
            return {self.args[0]}
        if self.op in ("not", "and", "or"):
            return set().union(*(x.factors() for x in self.args))
        return set()

    def __str__(self) -> str:
        o, a = self.op, self.args
        if o == "true":
            return "true"
        if o == "flag":
            return a[0].replace("involves:", "involves ")
        if o == "cmp":
            return f"severity {a[1]} {a[2]}"
        if o == "not":
            return f"not {a[0]}"
        return f"({a[0]} {o} {a[1]})"


class _ExprParser:
    """Guards of prescription rules (severity + factors) and of jurisdiction
    routes (case facts + ``involves BODY``, no severity)."""

    def __init__(self, toks: list[Tok], factors: set[str], bodies: set[str] | None = None,
                 severity: bool = True, what: str = "factor"):
        self.toks, self.i, self.factors = toks, 0, factors
        self.bodies, self.severity, self.what = bodies, severity, what

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def take(self):
        t = self.peek()
        if t is None:
            raise CocoSyntaxError("incomplete condition", self.toks[-1].line if self.toks else 0)
        self.i += 1
        return t

    def is_kw(self, kw):
        t = self.peek()
        return t is not None and t.kind == "IDENT" and t.value == kw

    def parse(self) -> Expr:
        e = self.disj()
        if self.peek() is not None:
            raise CocoSyntaxError(f"unexpected {self.peek()!r} in condition", self.peek().line)
        return e

    def disj(self):
        e = self.conj()
        while self.is_kw("or"):
            self.take()
            e = Expr("or", (e, self.conj()))
        return e

    def conj(self):
        e = self.un()
        while self.is_kw("and"):
            self.take()
            e = Expr("and", (e, self.un()))
        return e

    def un(self):
        t = self.take()
        if t.kind == "IDENT" and t.value == "not":
            return Expr("not", (self.un(),))
        if t.kind == "LPAREN":
            e = self.disj()
            r = self.take()
            if r.kind != "RPAREN":
                raise CocoSyntaxError("expected ')'", r.line)
            return e
        if t.kind == "IDENT" and t.value == "true":
            return Expr("true")
        if t.kind == "IDENT" and t.value == "severity" and self.severity:
            op, n = self.take(), self.take()
            if op.kind != "OP" or n.kind != "NUMBER":
                raise CocoSyntaxError("expected 'severity <op> <number>'", t.line)
            return Expr("cmp", ("severity", op.value, n.value))
        if t.kind == "IDENT" and t.value == "involves" and self.bodies is not None:
            b = self.take()
            if b.kind != "IDENT" or b.value not in self.bodies:
                raise CocoSyntaxError(f"'involves' needs a declared body, got {b.value!r}", t.line)
            return Expr("flag", (f"involves:{b.value}",))
        if t.kind == "IDENT":
            if t.value not in self.factors:
                raise CocoSyntaxError(f"unknown {self.what} '{t.value}' in condition", t.line)
            return Expr("flag", (t.value,))
        raise CocoSyntaxError(f"unexpected {t!r} in condition", t.line)


# --------------------------------------------------------------------------- model

@dataclass
class Project:
    id: str
    name: str
    version: str = "0.0.0"
    effective: str = ""
    contact: str = ""
    lineage: str = ""
    url: str = ""
    profile: str = "basic"     # basic | gold  (gold: gold-standard lints are errors)
    # Akoma Ntoso identification.  "xx" is an ISO 3166 user-assigned code, the
    # right default for a community that belongs to no national jurisdiction.
    country: str = "xx"
    language: str = "eng"      # ISO 639-2 alpha-3, as AKN's FRBRlanguage expects
    note: str = ""             # shown at the top of every generated document
    sources: list[str] = field(default_factory=list)   # documents the spec was modelled from


@dataclass
class Value:
    id: str
    title: str
    text: str
    line: int = 0


@dataclass
class Factor:
    id: str
    text: str
    implies: list[str] = field(default_factory=list)   # e.g. kicked implies warned
    # neutral: a circumstance that must never change the response, in either
    # direction (e.g. "the contribution was produced with an AI tool": neither
    # an excuse nor an extra penalty).  Checked as invariant I14.
    neutral: bool = False
    line: int = 0


@dataclass
class Actor:
    """A kind of participant.  People and organisations are *accountable*; an
    automated agent is not, and must be *answerable* through someone who is
    (its operator).  Checked as invariant I13."""
    id: str
    title: str
    accountable: bool = False
    answerable: str | None = None        # the actor kind that answers for this one
    text: str = ""
    line: int = 0


@dataclass
class Fact:
    """A yes/no fact about a *case* used to decide jurisdiction
    (e.g. multi_project, at_event, legal_risk)."""
    id: str
    text: str
    line: int = 0


@dataclass
class Route:
    cond: Expr
    body: str
    line: int = 0


@dataclass
class Jurisdiction:
    routes: list[Route] = field(default_factory=list)   # first match wins
    default: str | None = None
    line: int = 0


@dataclass
class AppealEdge:
    """Decisions of ``frm`` may be appealed to ``to`` (within ``window``)."""
    frm: str
    to: str
    window: Duration | None = None
    grounds: str = ""
    line: int = 0


@dataclass
class Federation:
    """This spec takes part in a larger one (e.g. Kubernetes within CNCF).

    ``as_body`` is the parent's body this whole spec plays (CNCF's "project
    responders"); ``maps`` pair this spec's facts and bodies with the parent's;
    ``assumes`` fix parent facts that always hold in this spec's context."""
    name: str
    path: str
    as_body: str | None = None
    maps: list[tuple[str, str, int]] = field(default_factory=list)      # (child id, parent id, line)
    assumes: list[tuple[str, bool, int]] = field(default_factory=list)  # (parent fact, value, line)
    line: int = 0


@dataclass
class Waiver:
    """A documented, accepted completeness gap: the diagnostic ``code`` (for
    ``subject``, or for everything if None) is reported as *waived* and listed
    in the generated documents as a known gap."""
    code: str
    subject: str | None
    reason: str
    line: int = 0


@dataclass
class Role:
    id: str
    title: str
    line: int = 0


@dataclass
class Body:
    id: str
    title: str
    members: int = 0
    quorum: int | None = None            # None: not stated by the source
    alternates: int = 0                  # standing alternates who can replace recused members
    drawn_from: list[str] = field(default_factory=list)
    escalates_to: str | None = None
    external: bool = False               # outside this community (e.g. foundation legal, HR, police)
    decision: str = ""                   # consensus | majority | two_thirds | unanimous | ...
    appointed_by: str | None = None
    term: Duration | None = None
    max_per_employer: int | None = None
    text: str = ""
    line: int = 0


@dataclass
class Scope:
    id: str
    text: str
    kind: str = "other"        # online | event | representation | private | other
    covered: bool = True
    line: int = 0


@dataclass
class Behavior:
    id: str
    polarity: str              # encouraged | restricted
    text: str
    severity: int | None = None
    tags: list[str] = field(default_factory=list)
    min_tier: str | None = None
    examples: list[str] = field(default_factory=list)
    line: int = 0


@dataclass
class Tier:
    id: str
    rank: int
    title: str
    action: str = ""
    repair: str = ""
    reintegration: str = ""
    duration_days: int | None = None     # None: not time-limited / not applicable
    permanent: bool = False
    appeal_body: str | None = None
    appeal_window: Duration | None = None
    appeal_none: bool = False
    decided_by: str | None = None        # a body, or "handler" (whichever body has jurisdiction)
    consult: str | None = None           # body that must be consulted before this response
    agent_action: str = ""               # what this response means for an automated agent's account
    line: int = 0

    @property
    def punitive(self) -> bool:
        """A tier is punitive if it restricts participation (rank above the floor tier)."""
        return self.rank > 0


@dataclass
class Rule:
    cond: Expr
    tier: str
    line: int = 0


@dataclass
class Prescription:
    base: str | None = None
    decided_by: str | None = None
    rules: list[Rule] = field(default_factory=list)
    line: int = 0


@dataclass
class Constraint:
    kind: str                  # within | after | not_before
    ref: str
    days: int = 0
    duration: Duration | None = None
    source: str = ""                     # document stating this commitment (`per "..."`)
    line: int = 0

    def __str__(self) -> str:
        if self.kind == "within":
            return f"within {self.duration} of {self.ref}" + (f" (per {self.source})" if self.source else "")
        if self.kind == "after":
            return f"after {self.ref}"
        return f"not before {self.duration} after {self.ref}"


@dataclass
class Step:
    id: str
    title: str
    actor: str | None = None
    constraints: list[Constraint] = field(default_factory=list)
    line: int = 0


@dataclass
class Process:
    id: str
    title: str
    owner: str | None = None
    steps: list[Step] = field(default_factory=list)
    line: int = 0

    def step(self, sid: str) -> Step | None:
        return next((s for s in self.steps if s.id == sid), None)


@dataclass
class Channel:
    id: str
    title: str
    address: str = ""
    handled_by: str | None = None
    process: str | None = None
    confidential: bool = False
    anonymous: bool = False
    line: int = 0


@dataclass
class Clause:
    id: str
    title: str
    text: str
    tags: list[str] = field(default_factory=list)
    docs: list[str] = field(default_factory=list)
    line: int = 0


@dataclass
class Transparency:
    cadence: str = ""
    publisher: str | None = None
    anonymized: bool = False
    contents: list[str] = field(default_factory=list)
    line: int = 0


@dataclass
class Spec:
    project: Project
    pledge: str = ""
    values: list[Value] = field(default_factory=list)
    sev_lo: int = 1
    sev_hi: int = 4
    sev_labels: dict[int, str] = field(default_factory=dict)
    factors: list[Factor] = field(default_factory=list)
    roles: list[Role] = field(default_factory=list)
    bodies: list[Body] = field(default_factory=list)
    scopes: list[Scope] = field(default_factory=list)
    behaviors: list[Behavior] = field(default_factory=list)
    tiers: list[Tier] = field(default_factory=list)
    prescription: Prescription = field(default_factory=Prescription)
    processes: list[Process] = field(default_factory=list)
    channels: list[Channel] = field(default_factory=list)
    clauses: list[Clause] = field(default_factory=list)
    transparency: Transparency | None = None
    facts: list[Fact] = field(default_factory=list)
    jurisdiction: Jurisdiction | None = None
    appeals: list[AppealEdge] = field(default_factory=list)
    waivers: list[Waiver] = field(default_factory=list)
    federations: list[Federation] = field(default_factory=list)
    actors: list[Actor] = field(default_factory=list)
    source_sha256: str = ""

    def accountable_for(self, aid: str) -> str | None:
        """Follow `answerable` links to the accountable actor (None on a dead end or cycle)."""
        seen = set()
        a = self.get("actors", aid)
        while a is not None and a.id not in seen:
            if a.accountable:
                return a.id
            seen.add(a.id)
            a = self.get("actors", a.answerable) if a.answerable else None
        return None

    # ---- lookups
    def get(self, coll: str, key: str):
        return next((x for x in getattr(self, coll) if x.id == key), None)

    def tier(self, tid: str) -> Tier:
        return self.get("tiers", tid)

    def body(self, bid: str) -> Body:
        return self.get("bodies", bid)

    def tiers_by_rank(self) -> list[Tier]:
        return sorted(self.tiers, key=lambda t: t.rank)

    def tier_of_rank(self, r: int) -> Tier:
        return next(t for t in self.tiers if t.rank == r)

    @property
    def factor_ids(self) -> list[str]:
        return [f.id for f in self.factors]

    # ---- the computable core
    def valuations(self):
        """Factor valuations consistent with the declared implications."""
        fids = self.factor_ids
        imps = [(f.id, g) for f in self.factors for g in f.implies]
        for bits in itertools.product((False, True), repeat=len(fids)):
            fl = dict(zip(fids, bits))
            if all(not fl[a] or fl[b] for a, b in imps):
                yield fl

    def incidents(self):
        """The finite incident space: severity x consistent factor valuations."""
        vals = list(self.valuations())
        for sev in range(self.sev_lo, self.sev_hi + 1):
            for fl in vals:
                yield sev, dict(fl)

    # ---- jurisdiction
    @property
    def case_vars(self) -> list[str]:
        """Variables describing a case: declared facts plus `involves:B` for every body."""
        return [f.id for f in self.facts] + [f"involves:{b.id}" for b in self.bodies]

    def cases(self):
        vs = self.case_vars
        for bits in itertools.product((False, True), repeat=len(vs)):
            yield dict(zip(vs, bits))

    def route(self, case: dict[str, bool]) -> tuple[str | None, Route | None]:
        """Body with jurisdiction over a case: first matching route, else the default."""
        j = self.jurisdiction
        if j is None:
            return None, None
        for r in j.routes:
            if r.cond.eval(0, case):
                return r.body, r
        return j.default, None

    def handlers(self) -> list[str]:
        """Every body that can end up handling a case."""
        if self.jurisdiction is None:
            return []
        out = []
        for c in self.cases():
            b, _ = self.route(c)
            if b and b not in out:
                out.append(b)
        return out

    def implicit_deciders(self) -> list[str]:
        """Without a jurisdiction block: the bodies that decide some tier, in declaration order."""
        named = {t.decided_by or self.prescription.decided_by for t in self.tiers}
        return [b.id for b in self.bodies if b.id in named]

    def deciders(self, t: "Tier") -> list[str]:
        d = t.decided_by or self.prescription.decided_by
        if d == "handler":
            return self.handlers()
        return [d] if d else []

    def appeal_of(self, t: "Tier", decider: str) -> tuple[str, Duration | None] | None:
        """Where a decision of ``decider`` imposing ``t`` can be appealed."""
        if t.appeal_none:
            return None
        if t.appeal_body:
            return t.appeal_body, t.appeal_window
        e = next((e for e in self.appeals if e.frm == decider), None)
        return (e.to, e.window) if e else None

    def prescribe(self, sev: int, flags: dict[str, bool]) -> tuple[int, list[Rule]]:
        """Prescribed tier rank = max(base, ranks of every rule whose guard holds).
        Max-semantics makes the result independent of rule order."""
        base = self.tier(self.prescription.base).rank if self.prescription.base else 0
        fired = [r for r in self.prescription.rules if r.cond.eval(sev, flags)]
        rank = max([base] + [self.tier(r.tier).rank for r in fired])
        return rank, fired

    # ---- canonical form
    def canonical_json(self) -> str:
        """Canonical JSON of the model (source line numbers removed): the IR
        exchanged with other tools, and the input of ``model_hash``."""
        def strip(o):
            if isinstance(o, dict):
                return {k: strip(v) for k, v in o.items() if k not in ("line", "source_sha256")}
            if isinstance(o, list):
                return [strip(v) for v in o]
            return o

        d = _to_plain(self)
        return json.dumps(strip(d), sort_keys=True, ensure_ascii=False, indent=1)

    def model_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


def _to_plain(o):
    if isinstance(o, Expr):
        return str(o)
    if isinstance(o, Duration):
        return {"amount": o.amount, "unit": o.unit, "days": o.days}
    if is_dataclass(o):
        return {k: _to_plain(getattr(o, k)) for k in o.__dataclass_fields__}
    if isinstance(o, list):
        return [_to_plain(x) for x in o]
    if isinstance(o, dict):
        return {str(k): _to_plain(v) for k, v in o.items()}
    return o


def text_hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:12]


# --------------------------------------------------------------------------- elaboration

class _Elab:
    def __init__(self):
        self.diags: list[Diagnostic] = []

    def err(self, msg, line, **kw):
        self.diags.append(Diagnostic("E", "error", msg, line, **kw))

    # Attribute parsing for declaration arguments:
    #   flags   : bare identifiers that set a boolean / choose an enum value
    #   keyed   : identifier followed by exactly one value token or list
    #   strings : remaining string literals, in order
    def attrs(self, st: Stmt, args, flags=(), keyed=(), nstrings=1):
        out = {"_flags": set(), "_strings": []}
        i = 0
        while i < len(args):
            a = args[i]
            if isinstance(a, list):
                self.err(f"unexpected list in '{st.head}'", st.line)
            elif a.kind == "STRING":
                out["_strings"].append(a.value)
            elif a.kind == "IDENT" and a.value in keyed:
                if i + 1 >= len(args):
                    self.err(f"'{a.value}' needs a value", a.line)
                else:
                    out[a.value] = args[i + 1]
                    i += 1
            elif a.kind == "IDENT" and a.value in flags:
                out["_flags"].add(a.value)
            else:
                v = a.value if not isinstance(a, list) else a
                self.err(f"unexpected '{v}' in '{st.head}'", a.line)
            i += 1
        if len(out["_strings"]) > nstrings:
            self.err(f"too many strings in '{st.head}'", st.line)
        return out

    @staticmethod
    def ident(st: Stmt, k=0):
        if len(st.args) > k and isinstance(st.args[k], Tok) and st.args[k].kind == "IDENT":
            return st.args[k].value
        return None

    def need_id(self, st: Stmt) -> str:
        i = self.ident(st)
        if i is None:
            self.err(f"'{st.head}' needs an identifier", st.line)
            return f"_anon{st.line}"
        return i

    def val(self, tok, kinds, what, line):
        if isinstance(tok, list) or tok is None or tok.kind not in kinds:
            self.err(f"expected {what}", line)
            return None
        return tok.value

    def idlist(self, tok, line) -> list[str]:
        if isinstance(tok, list):
            return [t.value for t in tok if t.kind == "IDENT"]
        if isinstance(tok, Tok) and tok.kind == "IDENT":
            return [tok.value]
        self.err("expected an identifier or [list]", line)
        return []

    # Number of arguments each nested attribute statement takes.  Checked
    # centrally so that a forgotten ';' (`members 3 quorum 2` on one line)
    # is an error instead of silently dropping `quorum 2`.
    ARITY = {
        "version": 1, "contact": 1, "lineage": 1, "url": 1, "effective": 1, "profile": 1,
        "country": 1, "language": 1,
        "members": 1, "quorum": 1, "drawn_from": 1, "escalates_to": 1, "text": 1,
        "action": 1, "repair": 1, "reintegration": 1, "duration": 1, "appeal": (1, 3),
        "decided_by": 1, "base": 1, "address": 1, "handled_by": 1, "process": 1,
        "confidential": 0, "anonymous": 0, "owner": 1, "cadence": 1, "publisher": 1,
        "anonymized": 0, "contents": 1, "example": 1, "within": (3, 5), "after": 1,
        "not_before": (3, 5), "level": 2, "note": 1, "source": 1, "alternates": 1, "external": 0,
        "decision": 1, "appointed_by": 1, "term": 1, "max_per_employer": 1, "consult": 1,
        "default": 1, "as": 1, "map": 3, "assume": (1, 2),
        "answerable": 1, "accountable": 0, "agent_action": 1,
    }

    def check_arity(self, children: list[Stmt]):
        for c in children:
            want = self.ARITY.get(c.head)
            if want is not None:
                ok = len(c.args) in want if isinstance(want, tuple) else len(c.args) == want
                if not ok:
                    self.err(f"'{c.head}' takes {' or '.join(map(str, want)) if isinstance(want, tuple) else want} "
                             f"argument(s), got {len(c.args)} (missing ';' or newline?)", c.line)
            self.check_arity(c.children)

    def single_string(self, st: Stmt) -> str:
        strs = [a.value for a in st.args if isinstance(a, Tok) and a.kind == "STRING"]
        if len(strs) != 1:
            self.err(f"'{st.head}' expects one string", st.line)
            return ""
        return strs[0]

    # ------------------------------------------------------------ top level
    def run(self, stmts: list[Stmt]) -> Spec | None:
        projects = [s for s in stmts if s.head == "project"]
        if len(projects) != 1:
            self.err("exactly one 'project' declaration is required", projects[1].line if projects[1:] else 1)
            return None
        for st in stmts:
            self.check_arity(st.children)
        spec = Spec(project=self.project(projects[0]))
        handlers = {
            "coco": self.coco, "project": lambda sp, st: None, "pledge": self.pledge,
            "value": self.value, "severity": self.severity, "factor": self.factor,
            "role": self.role, "body": self.body, "scope": self.scope,
            "behavior": self.behavior, "tier": self.tier, "prescribe": self.prescribe,
            "process": self.process, "channel": self.channel, "clause": self.clause,
            "transparency": self.transparency, "fact": self.fact, "jurisdiction": self.jurisdiction,
            "appeal": self.appeal_edge, "waive": self.waive, "federation": self.federation,
            "actor": self.actor,
        }
        # Pass 1: declarations that others refer to by name (factors before rules).
        order = ["coco", "severity", "factor", "fact", "role", "body", "tier"]
        for st in sorted(stmts, key=lambda s: (order.index(s.head) if s.head in order else len(order))):
            h = handlers.get(st.head)
            if h is None:
                self.err(f"unknown declaration '{st.head}'", st.line)
                continue
            h(spec, st)
        self.unique(spec)
        self.resolve(spec)
        return spec

    def coco(self, spec, st):
        v = st.args[0].value if st.args else None
        if str(v) not in (LANGUAGE_VERSION, "0"):
            self.err(f"unsupported language version {v!r} (this compiler: {LANGUAGE_VERSION})", st.line)

    def project(self, st: Stmt) -> Project:
        pid = self.need_id(st)
        a = self.attrs(st, st.args[1:])
        p = Project(pid, a["_strings"][0] if a["_strings"] else pid)
        for c in st.children:
            v = c.args[0] if c.args else None
            if c.head in ("version", "contact", "lineage", "url"):
                setattr(p, c.head, self.val(v, ("STRING",), f"a string after '{c.head}'", c.line) or "")
            elif c.head in ("country", "language"):
                s = self.val(v, ("STRING",), f"a string after '{c.head}'", c.line) or ""
                want = 2 if c.head == "country" else 3
                if not (len(s) == want and s.isalpha() and s.islower()):
                    self.err(f"'{c.head}' must be {want} lowercase letters "
                             f"({'ISO 3166-1 alpha-2' if want == 2 else 'ISO 639-2 alpha-3'})", c.line)
                else:
                    setattr(p, c.head, s)
            elif c.head == "effective":
                p.effective = self.val(v, ("DATE",), "a date YYYY-MM-DD", c.line) or ""
            elif c.head == "profile":
                p.profile = self.val(v, ("IDENT",), "'basic' or 'gold'", c.line) or "basic"
                if p.profile not in ("basic", "gold"):
                    self.err("profile must be 'basic' or 'gold'", c.line)
            elif c.head == "note":
                p.note = self.single_string(c)
            elif c.head == "source":
                p.sources.append(self.single_string(c))
            else:
                self.err(f"unknown project attribute '{c.head}'", c.line)
        return p

    def pledge(self, spec, st):
        spec.pledge = self.single_string(st)

    def value(self, spec, st):
        vid = self.need_id(st)
        a = self.attrs(st, st.args[1:], nstrings=2)
        s = a["_strings"] + ["", ""]
        spec.values.append(Value(vid, s[0], s[1], st.line))

    def severity(self, spec, st):
        rng = self.val(st.args[0] if st.args else None, ("RANGE",), "a range like 1..4", st.line)
        if rng:
            spec.sev_lo, spec.sev_hi = rng
            if spec.sev_lo > spec.sev_hi:
                self.err("empty severity range", st.line)
        for c in st.children:
            if c.head != "level" or len(c.args) != 2:
                self.err("expected 'level <n> \"label\"'", c.line)
                continue
            spec.sev_labels[c.args[0].value] = c.args[1].value

    def factor(self, spec, st):
        fid = self.need_id(st)
        if fid in ("severity", "and", "or", "not", "true"):
            self.err(f"'{fid}' is reserved and cannot name a factor", st.line)
        a = self.attrs(st, st.args[1:], flags=("neutral",), keyed=("implies",))
        f = Factor(fid, (a["_strings"] or [""])[0], line=st.line, neutral="neutral" in a["_flags"])
        if "implies" in a:
            f.implies = self.idlist(a["implies"], st.line)
        if f.neutral and f.implies:
            self.err(f"neutral factor '{fid}' cannot imply other factors", st.line)
        spec.factors.append(f)

    def actor(self, spec, st):
        # actor ID "Title" [accountable] { answerable ACTOR; accountable; text "..." }
        aid = self.need_id(st)
        a = self.attrs(st, st.args[1:], flags=("accountable",))
        ac = Actor(aid, (a["_strings"] or [aid])[0], accountable="accountable" in a["_flags"], line=st.line)
        for c in st.children:
            if c.head == "answerable":
                ac.answerable = self.ident(c)
            elif c.head == "accountable":
                ac.accountable = True
            elif c.head == "text":
                ac.text = self.single_string(c)
            else:
                self.err(f"unknown actor attribute '{c.head}'", c.line)
        if ac.accountable and ac.answerable:
            self.err(f"actor '{aid}' is accountable itself and cannot also be answerable through another", st.line)
        spec.actors.append(ac)

    def fact(self, spec, st):
        fid = self.need_id(st)
        if fid in ("involves", "and", "or", "not", "true"):
            self.err(f"'{fid}' is reserved and cannot name a fact", st.line)
        a = self.attrs(st, st.args[1:])
        spec.facts.append(Fact(fid, (a["_strings"] or [""])[0], st.line))

    def jurisdiction(self, spec, st):
        j = Jurisdiction(line=st.line)
        facts = {f.id for f in spec.facts}
        bodies = {b.id for b in spec.bodies}
        for c in st.children:
            if c.head == "default":
                j.default = self.ident(c)
            elif c.head == "route":
                toks = [t for t in c.args if isinstance(t, Tok)]
                arrows = [i for i, t in enumerate(toks) if t.kind == "ARROW"]
                if (not toks or toks[0].value != "when" or len(arrows) != 1 or arrows[0] != len(toks) - 2
                        or toks[-1].kind != "IDENT"):
                    self.err("expected 'route when <condition> => <body>'", c.line)
                    continue
                try:
                    cond = _ExprParser(toks[1: arrows[0]], facts, bodies, severity=False, what="fact").parse()
                except CocoSyntaxError as e:
                    self.err(e.msg, c.line)
                    continue
                j.routes.append(Route(cond, toks[-1].value, c.line))
            else:
                self.err(f"unknown jurisdiction statement '{c.head}'", c.line)
        if spec.jurisdiction is not None:
            self.err("only one 'jurisdiction' block is allowed", st.line)
        spec.jurisdiction = j
        if len(spec.case_vars) > 16:
            self.err(f"jurisdiction ranges over {len(spec.case_vars)} case variables (facts + bodies); "
                     "at most 16 are supported", st.line)

    def appeal_edge(self, spec, st):
        # appeal from BODY to BODY [within DUR] ["grounds"]
        ar = [a for a in st.args if isinstance(a, Tok)]
        strs = [a.value for a in ar if a.kind == "STRING"]
        ar = [a for a in ar if a.kind != "STRING"]
        ok = (len(ar) in (4, 6) and ar[0].value == "from" and ar[2].value == "to"
              and (len(ar) == 4 or (ar[4].value == "within" and ar[5].kind == "DURATION")))
        if not ok:
            self.err("expected 'appeal from <body> to <body> [within <duration>] [\"grounds\"]'", st.line)
            return
        spec.appeals.append(AppealEdge(ar[1].value, ar[3].value, ar[5].value if len(ar) == 6 else None,
                                       strs[0] if strs else "", st.line))

    def federation(self, spec, st):
        # federation NAME "path/to/parent.coco" { as BODY; map X => Y; assume [not] FACT }
        name = self.need_id(st)
        strs = [a.value for a in st.args[1:] if isinstance(a, Tok) and a.kind == "STRING"]
        if len(strs) != 1:
            self.err("expected 'federation <name> \"<parent spec path>\" { ... }'", st.line)
            return
        fed = Federation(name, strs[0], line=st.line)
        declared_as = False
        for c in st.children:
            ar = c.args
            if c.head == "as":
                declared_as = True
                v = self.ident(c)
                fed.as_body = None if v == "none" else v   # 'as none': the parent's documents do not name this spec
            elif c.head == "map":
                if len(ar) == 3 and ar[0].kind == "IDENT" and ar[1].kind == "ARROW" and ar[2].kind == "IDENT":
                    fed.maps.append((ar[0].value, ar[2].value, c.line))
                else:
                    self.err("expected 'map <this spec's fact or body> => <parent's fact or body>'", c.line)
            elif c.head == "assume":
                if len(ar) == 1 and ar[0].kind == "IDENT":
                    fed.assumes.append((ar[0].value, True, c.line))
                elif len(ar) == 2 and ar[0].value == "not" and ar[1].kind == "IDENT":
                    fed.assumes.append((ar[1].value, False, c.line))
                else:
                    self.err("expected 'assume [not] <parent fact>'", c.line)
            else:
                self.err(f"unknown federation statement '{c.head}'", c.line)
        if not declared_as:
            self.err("a federation needs 'as <parent body>' (the body this spec plays in the parent) "
                     "or 'as none' (the parent's documents do not name it)", st.line)
        spec.federations.append(fed)

    def waive(self, spec, st):
        # waive CODE [for SUBJECT] "reason"
        ar = [a for a in st.args if isinstance(a, Tok)]
        strs = [a.value for a in ar if a.kind == "STRING"]
        ids = [a.value for a in ar if a.kind == "IDENT"]
        if len(strs) != 1 or not ids or (len(ids) not in (1, 3)) or (len(ids) == 3 and ids[1] != "for"):
            self.err("expected 'waive <code> [for <subject>] \"reason\"'", st.line)
            return
        spec.waivers.append(Waiver(ids[0], ids[2] if len(ids) == 3 else None, strs[0], st.line))

    def role(self, spec, st):
        rid = self.need_id(st)
        a = self.attrs(st, st.args[1:])
        spec.roles.append(Role(rid, (a["_strings"] or [rid])[0], st.line))

    def body(self, spec, st):
        bid = self.need_id(st)
        a = self.attrs(st, st.args[1:])
        b = Body(bid, (a["_strings"] or [bid])[0], line=st.line)
        for c in st.children:
            v = c.args[0] if c.args else None
            if c.head in ("members", "quorum", "alternates", "max_per_employer"):
                setattr(b, c.head, self.val(v, ("NUMBER",), "a number", c.line) or 0)
            elif c.head == "drawn_from":
                b.drawn_from = self.idlist(v, c.line)
            elif c.head in ("escalates_to", "appointed_by"):
                setattr(b, c.head, self.val(v, ("IDENT",), "a body identifier", c.line))
            elif c.head == "external":
                b.external = True
            elif c.head == "decision":
                b.decision = self.val(v, ("IDENT",), "a decision rule (consensus, majority, two_thirds, unanimous)",
                                      c.line) or ""
            elif c.head == "term":
                b.term = self.val(v, ("DURATION",), "a duration (e.g. 2y)", c.line)
            elif c.head == "text":
                b.text = self.single_string(c)
            else:
                self.err(f"unknown body attribute '{c.head}'", c.line)
        spec.bodies.append(b)

    def scope(self, spec, st):
        sid = self.need_id(st)
        kinds = ("online", "event", "representation", "private", "other")
        a = self.attrs(st, st.args[1:], flags=("covered", "excluded") + kinds)
        f = a["_flags"]
        if "covered" in f and "excluded" in f:
            self.err("a scope cannot be both covered and excluded", st.line)
        kind = next((k for k in kinds if k in f), "other")
        spec.scopes.append(Scope(sid, (a["_strings"] or [""])[0], kind, "excluded" not in f, st.line))

    def behavior(self, spec, st):
        bid = self.need_id(st)
        a = self.attrs(st, st.args[1:], flags=("encouraged", "restricted"),
                       keyed=("severity", "tags", "min_tier"))
        f = a["_flags"]
        if len(f) != 1:
            self.err(f"behavior '{bid}' must be exactly one of encouraged | restricted", st.line)
        b = Behavior(bid, next(iter(f), "restricted"), (a["_strings"] or [""])[0], line=st.line)
        if "severity" in a:
            b.severity = self.val(a["severity"], ("NUMBER",), "a severity number", st.line)
        if "tags" in a:
            b.tags = self.idlist(a["tags"], st.line)
        if "min_tier" in a:
            b.min_tier = self.val(a["min_tier"], ("IDENT",), "a tier identifier", st.line)
        for c in st.children:
            if c.head == "example":
                b.examples.append(self.single_string(c))
            else:
                self.err(f"unknown behavior attribute '{c.head}'", c.line)
        spec.behaviors.append(b)

    def tier(self, spec, st):
        tid = self.need_id(st)
        a = self.attrs(st, st.args[1:], keyed=("rank",))
        rank = self.val(a.get("rank"), ("NUMBER",), f"'rank <n>' on tier '{tid}'", st.line)
        t = Tier(tid, rank if rank is not None else -1, (a["_strings"] or [tid])[0], line=st.line)
        for c in st.children:
            v = c.args[0] if c.args else None
            if c.head in ("action", "repair", "reintegration"):
                setattr(t, c.head, self.single_string(c))
            elif c.head == "duration":
                if isinstance(v, Tok) and v.kind == "IDENT" and v.value == "permanent":
                    t.permanent = True
                else:
                    d = self.val(v, ("DURATION",), "a duration (e.g. 30d) or 'permanent'", c.line)
                    t.duration_days = d.days if d else None
            elif c.head == "appeal":
                if isinstance(v, Tok) and v.kind == "IDENT" and v.value == "none":
                    t.appeal_none = True
                else:
                    t.appeal_body = self.val(v, ("IDENT",), "a body identifier or 'none'", c.line)
                    rest = c.args[1:]
                    if len(rest) == 2 and rest[0].kind == "IDENT" and rest[0].value == "within":
                        t.appeal_window = self.val(rest[1], ("DURATION",), "a duration", c.line)
                    elif rest:
                        self.err("expected 'appeal <body> within <duration>'", c.line)
            elif c.head == "decided_by":
                t.decided_by = self.val(v, ("IDENT",), "a body identifier or 'handler'", c.line)
            elif c.head == "consult":
                t.consult = self.val(v, ("IDENT",), "a body identifier", c.line)
            elif c.head == "agent_action":
                t.agent_action = self.single_string(c)
            else:
                self.err(f"unknown tier attribute '{c.head}'", c.line)
        spec.tiers.append(t)

    def prescribe(self, spec, st):
        p = spec.prescription
        p.line = st.line
        fids = {f.id for f in spec.factors}
        for c in st.children:
            if c.head == "base":
                p.base = self.ident(c)
            elif c.head == "decided_by":
                p.decided_by = self.ident(c)
            elif c.head == "when":
                toks = [t for t in c.args if isinstance(t, Tok)]
                arrows = [i for i, t in enumerate(toks) if t.kind == "ARROW"]
                if len(arrows) != 1 or arrows[0] != len(toks) - 2 or toks[-1].kind != "IDENT":
                    self.err("expected 'when <condition> => <tier>'", c.line)
                    continue
                try:
                    cond = _ExprParser(toks[: arrows[0]], fids).parse()
                except CocoSyntaxError as e:
                    self.err(e.msg, c.line)
                    continue
                p.rules.append(Rule(cond, toks[-1].value, c.line))
            else:
                self.err(f"unknown prescribe statement '{c.head}'", c.line)

    def process(self, spec, st):
        pid = self.need_id(st)
        a = self.attrs(st, st.args[1:])
        pr = Process(pid, (a["_strings"] or [pid])[0], line=st.line)
        for c in st.children:
            if c.head == "owner":
                pr.owner = self.ident(c)
            elif c.head == "step":
                sid = self.need_id(c)
                sa = self.attrs(c, c.args[1:], keyed=("by",))
                step = Step(sid, (sa["_strings"] or [sid])[0], line=c.line)
                if "by" in sa:
                    step.actor = self.val(sa["by"], ("IDENT",), "a body or role", c.line)
                for k in c.children:
                    step.constraints.extend(self.constraint(k))
                pr.steps.append(step)
            else:
                self.err(f"unknown process statement '{c.head}'", c.line)
        spec.processes.append(pr)

    def constraint(self, k: Stmt) -> list[Constraint]:
        ar = k.args
        try:
            src = ""
            if len(ar) == 5:  # ... per "document that states it"
                assert ar[3].kind == "IDENT" and ar[3].value == "per" and ar[4].kind == "STRING"
                src, ar = ar[4].value, ar[:3]
            if k.head == "within":   # within 3d of received
                assert len(ar) == 3 and ar[0].kind == "DURATION" and ar[1].value == "of" and ar[2].kind == "IDENT"
                d = ar[0].value
                if d.unit == "h" and d.amount % 24:
                    self.err("hour durations must be whole days (multiples of 24h)", k.line)
                return [Constraint("within", ar[2].value, d.days, d, src, k.line)]
            if k.head == "after":    # after acknowledged
                assert len(ar) == 1 and ar[0].kind == "IDENT"
                return [Constraint("after", ar[0].value, 0, None, "", k.line)]
            if k.head == "not_before":  # not_before 7d after decided
                assert len(ar) == 3 and ar[0].kind == "DURATION" and ar[1].value == "after" and ar[2].kind == "IDENT"
                return [Constraint("not_before", ar[2].value, ar[0].value.days_min, ar[0].value, src, k.line)]
        except (AssertionError, AttributeError):
            pass
        self.err("expected 'within <dur> of <step> [per \"doc\"]', 'after <step>' or "
                 "'not_before <dur> after <step> [per \"doc\"]'", k.line)
        return []

    def channel(self, spec, st):
        cid = self.need_id(st)
        a = self.attrs(st, st.args[1:])
        ch = Channel(cid, (a["_strings"] or [cid])[0], line=st.line)
        for c in st.children:
            v = c.args[0] if c.args else None
            if c.head == "address":
                ch.address = self.val(v, ("STRING",), "a string", c.line) or ""
            elif c.head in ("handled_by", "process"):
                setattr(ch, c.head, self.val(v, ("IDENT",), "an identifier", c.line))
            elif c.head in ("confidential", "anonymous"):
                setattr(ch, c.head, True)
            else:
                self.err(f"unknown channel attribute '{c.head}'", c.line)
        spec.channels.append(ch)

    def clause(self, spec, st):
        cid = self.need_id(st)
        a = self.attrs(st, st.args[1:], keyed=("tags", "in"), nstrings=2)
        s = a["_strings"]
        if len(s) != 2:
            self.err(f"clause '{cid}' needs a title and a text", st.line)
            s = (s + [cid, ""])[:2]
        cl = Clause(cid, s[0], s[1], line=st.line)
        if "tags" in a:
            cl.tags = self.idlist(a["tags"], st.line)
        cl.docs = self.idlist(a["in"], st.line) if "in" in a else ["code"]
        spec.clauses.append(cl)

    def transparency(self, spec, st):
        tr = Transparency(line=st.line)
        for c in st.children:
            v = c.args[0] if c.args else None
            if c.head == "cadence":
                tr.cadence = self.val(v, ("IDENT",), "a cadence (annual, semiannual, quarterly)", c.line) or ""
            elif c.head == "publisher":
                tr.publisher = self.val(v, ("IDENT",), "a body identifier", c.line)
            elif c.head == "anonymized":
                tr.anonymized = True
            elif c.head == "contents":
                tr.contents = [t.value for t in (v or []) if t.kind == "STRING"]
            else:
                self.err(f"unknown transparency attribute '{c.head}'", c.line)
        spec.transparency = tr

    # ------------------------------------------------------------ name resolution
    def unique(self, spec: Spec):
        seen: dict[str, tuple[str, int]] = {}
        for coll in ("factors", "facts", "roles", "bodies", "scopes", "behaviors", "tiers",
                     "processes", "channels", "clauses", "values", "actors"):
            for x in getattr(spec, coll):
                key = f"{coll}:{x.id}"
                if key in seen:
                    self.err(f"duplicate {coll[:-1] if not coll.endswith('ies') else coll[:-3] + 'y'} '{x.id}' "
                             f"(first declared on line {seen[key][1]})", x.line, related=[seen[key][1]])
                else:
                    seen[key] = (coll, x.line)
        for p in spec.processes:
            ids = set()
            for s in p.steps:
                if s.id in ids:
                    self.err(f"duplicate step '{s.id}' in process '{p.id}'", s.line)
                ids.add(s.id)

    def resolve(self, spec: Spec):
        def need(coll, key, line, what):
            if key is not None and spec.get(coll, key) is None:
                self.err(f"unknown {what} '{key}'", line)

        for b in spec.bodies:
            for r in b.drawn_from:
                need("roles", r, b.line, "role")
            need("bodies", b.escalates_to, b.line, "body")
        for b in spec.behaviors:
            need("tiers", b.min_tier, b.line, "tier")
        for t in spec.tiers:
            need("bodies", t.appeal_body, t.line, "body")
            if t.decided_by != "handler":
                need("bodies", t.decided_by, t.line, "body")
            need("bodies", t.consult, t.line, "body")
        p = spec.prescription
        need("tiers", p.base, p.line, "tier")
        if p.decided_by != "handler":
            need("bodies", p.decided_by, p.line, "body")
        uses_handler = p.decided_by == "handler" or any(t.decided_by == "handler" for t in spec.tiers)
        if uses_handler and spec.jurisdiction is None:
            self.err("'decided_by handler' needs a 'jurisdiction' block", p.line)
        for f in spec.factors:
            for g in f.implies:
                need("factors", g, f.line, "factor")
                gf = spec.get("factors", g)
                if gf is not None and gf.neutral:
                    self.err(f"factor '{f.id}' cannot imply the neutral factor '{g}'", f.line)
        for ac in spec.actors:
            need("actors", ac.answerable, ac.line, "actor")
        for b in spec.bodies:
            need("bodies", b.appointed_by, b.line, "body")
        for e in spec.appeals:
            need("bodies", e.frm, e.line, "body")
            need("bodies", e.to, e.line, "body")
        if spec.jurisdiction:
            need("bodies", spec.jurisdiction.default, spec.jurisdiction.line, "body")
            for r in spec.jurisdiction.routes:
                need("bodies", r.body, r.line, "body")
        for fed in spec.federations:
            for a, _, line in fed.maps:
                if spec.get("bodies", a) is None and spec.get("facts", a) is None:
                    self.err(f"federation '{fed.name}': '{a}' is neither a body nor a fact of this spec", line)
        for w in spec.waivers:
            if w.code not in WAIVABLE:
                self.err(f"'{w.code}' cannot be waived: only completeness gaps ({', '.join(sorted(WAIVABLE))}) "
                         "can be; contradictions must be fixed", w.line)
        for r in p.rules:
            need("tiers", r.tier, r.line, "tier")
        for pr in spec.processes:
            need("bodies", pr.owner, pr.line, "body")
            ids = {s.id for s in pr.steps}
            for s in pr.steps:
                if s.actor and spec.get("bodies", s.actor) is None and spec.get("roles", s.actor) is None:
                    self.err(f"unknown body or role '{s.actor}'", s.line)
                for c in s.constraints:
                    if c.ref not in ids:
                        self.err(f"unknown step '{c.ref}' in process '{pr.id}'", c.line)
        for ch in spec.channels:
            need("bodies", ch.handled_by, ch.line, "body")
            need("processes", ch.process, ch.line, "process")
        if spec.transparency:
            need("bodies", spec.transparency.publisher, spec.transparency.line, "body")


def load(src: str) -> tuple[Spec | None, list[Diagnostic]]:
    """Parse and elaborate a Coconauthor source text."""
    try:
        stmts = parse(src)
    except CocoSyntaxError as e:
        return None, [Diagnostic("E", "error", e.msg, e.line)]
    el = _Elab()
    spec = el.run(stmts)
    if spec is not None:
        spec.source_sha256 = hashlib.sha256(src.encode()).hexdigest()
    return spec, el.diags


def load_file(path: str) -> tuple[Spec | None, list[Diagnostic]]:
    with open(path, encoding="utf-8") as f:
        return load(f.read())
