"""Akoma Ntoso 3.0 (OASIS LegalDocML) backend.

The suite becomes one ``documentCollection`` whose components are the five
documents, each an AKN ``doc``.  Besides the text, the export carries the
model's semantics in the forms AKN provides:

* ``meta/identification``: FRBR Work / Expression / Manifestation URIs
  (AKN naming convention: ``/akn/{country}/{type}/{date}/{number}``; the
  expression adds ``/{language}@{version}``, components ``/!{name}``).
* ``meta/references``: one TLC entry per model entity: bodies
  (TLCOrganization), roles (TLCRole), tiers, behaviors, factors and clauses
  (TLCConcept), processes (TLCProcess).  Sections, list items and inline
  marks point at them with ``refersTo``.
* inline semantics: ``<organization>``, ``<role>``, ``<concept>``, and
  ``<quantity normalized="P28D">`` for every deadline and duration.
* ``meta/proprietary``: the complete Coconauthor model in the ``urn:cococ:0.1``
  namespace, with the invariants that were checked, so that the XML file
  alone carries both the text and its formal specification.

The output is deterministic (no wall-clock time), so ``cococ verify`` can
detect drift in ``akn.xml`` too.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from . import __version__
from .check import solve_timing
from .docir import Block, Doc, Section, MARK_RE
from .model import Spec, text_hash
from .render import AKN_NAMES, DOCS, QTY_CONCEPTS, tlc_beh, tlc_body, tlc_fac, tlc_proc, tlc_role, tlc_tier

AKN = "http://docs.oasis-open.org/legaldocml/ns/akn/3.0"
COCO = "urn:cococ:0.1"
ET.register_namespace("", AKN)
ET.register_namespace("coco", COCO)


def A(tag: str) -> str:
    return f"{{{AKN}}}{tag}"


def C(tag: str) -> str:
    return f"{{{COCO}}}{tag}"


def sub(parent, tag, text=None, **attrs):
    el = ET.SubElement(parent, A(tag), {k.rstrip("_"): str(v) for k, v in attrs.items() if v is not None})
    if text is not None:
        el.text = text
    return el


class AknError(Exception):
    pass


# --------------------------------------------------------------------------- identification

class Uris:
    def __init__(self, sp: Spec):
        p = sp.project
        if not p.effective:
            raise AknError("Akoma Ntoso export needs the project's 'effective' date (FRBRdate)")
        self.country, self.lang, self.date = p.country, p.language, p.effective
        self.work = f"/akn/{p.country}/documentCollection/{p.effective}/{p.id}-code-of-conduct"
        self.expr = f"{self.work}/{p.language}@{p.version}"

    def component_work(self, name):
        return f"{self.work}/!{name}"

    def component_expr(self, name):
        return f"{self.expr}/!{name}"


def identification(meta, sp: Spec, u: Uris, work: str, expr: str):
    ident = sub(meta, "identification", source="#cococ")
    w = sub(ident, "FRBRWork")
    sub(w, "FRBRthis", value=work + ("/main" if "/!" not in work else ""))
    sub(w, "FRBRuri", value=work)
    sub(w, "FRBRdate", date=u.date, name="effective")
    sub(w, "FRBRauthor", href=f"#prj_{sp.project.id}", as_="#author")
    sub(w, "FRBRcountry", value=u.country)
    e = sub(ident, "FRBRExpression")
    sub(e, "FRBRthis", value=expr + ("/main" if "/!" not in expr else ""))
    sub(e, "FRBRuri", value=expr)
    sub(e, "FRBRdate", date=u.date, name="effective")
    sub(e, "FRBRauthor", href=f"#prj_{sp.project.id}", as_="#author")
    sub(e, "FRBRversionNumber", value=sp.project.version)
    sub(e, "FRBRlanguage", language=u.lang)
    m = sub(ident, "FRBRManifestation")
    sub(m, "FRBRthis", value=expr + ("/main.xml" if "/!" not in expr else ".xml"))
    sub(m, "FRBRuri", value=u.expr + ".akn")
    sub(m, "FRBRdate", date=u.date, name="generation")
    sub(m, "FRBRauthor", href="#cococ", as_="#editor")
    sub(m, "FRBRformat", value="application/akn+xml")


def references(meta, sp: Spec, u: Uris):
    refs = sub(meta, "references", source="#cococ")
    onto = f"/akn/ontology"
    sub(refs, "original", eId="original", href=u.expr, showAs=f"{sp.project.name} Code of Conduct")
    sub(refs, "TLCOrganization", eId=f"prj_{sp.project.id}", href=f"{onto}/organizations/{u.country}/{sp.project.id}",
        showAs=sp.project.name)
    sub(refs, "TLCObject", eId="cococ", href=f"{onto}/objects/cococ/{__version__}", showAs=f"cococ {__version__}")
    sub(refs, "TLCRole", eId="author", href=f"{onto}/roles/author", showAs="Author")
    sub(refs, "TLCRole", eId="editor", href=f"{onto}/roles/editor", showAs="Editor")
    base = f"{onto}/organizations/{u.country}/{sp.project.id}"
    for b in sp.bodies:
        sub(refs, "TLCOrganization", eId=tlc_body(b.id), href=f"{base}.{b.id}", showAs=b.title)
    for r in sp.roles:
        sub(refs, "TLCRole", eId=tlc_role(r.id), href=f"{onto}/roles/{sp.project.id}.{r.id}", showAs=r.title)
    cbase = f"{onto}/concepts/{sp.project.id}"
    for t in sp.tiers_by_rank():
        sub(refs, "TLCConcept", eId=tlc_tier(t.id), href=f"{cbase}/tier.{t.id}", showAs=t.title)
    for b in sp.behaviors:
        sub(refs, "TLCConcept", eId=tlc_beh(b.id), href=f"{cbase}/behavior.{b.id}",
            showAs=b.text.split(":")[0][:80])
    for f in sp.factors:
        sub(refs, "TLCConcept", eId=tlc_fac(f.id), href=f"{cbase}/factor.{f.id}", showAs=f.id)
    for s in sp.scopes:
        sub(refs, "TLCConcept", eId=f"scope_{s.id}", href=f"{cbase}/scope.{s.id}", showAs=s.id)
    for c in sp.clauses:
        sub(refs, "TLCConcept", eId=f"clause_{c.id}", href=f"{cbase}/clause.{c.id}", showAs=c.title)
    for p in sp.processes:
        sub(refs, "TLCProcess", eId=tlc_proc(p.id), href=f"{onto}/processes/{sp.project.id}.{p.id}", showAs=p.title)
    for k, desc in QTY_CONCEPTS.items():
        sub(refs, "TLCConcept", eId=f"qty_{k}", href=f"{onto}/concepts/cococ/days.{k}", showAs=desc)


def lifecycle(meta, u: Uris):
    lc = sub(meta, "lifecycle", source="#cococ")
    sub(lc, "eventRef", eId="evt_effective", date=u.date, source="#original", type="generation")


# --------------------------------------------------------------------------- proprietary: the formal model

def proprietary(meta, sp: Spec):
    prop = sub(meta, "proprietary", source="#cococ")
    root = ET.SubElement(prop, C("spec"), {"language": "0.1", "modelSha256": sp.model_hash(),
                                           "profile": sp.project.profile})

    def el(parent, tag, **a):
        return ET.SubElement(parent, C(tag), {k.rstrip("_"): str(v) for k, v in a.items() if v is not None})

    el(root, "severity", lo=sp.sev_lo, hi=sp.sev_hi)
    for f in sp.factors:
        el(root, "factor", id=f.id, refersTo=f"#{tlc_fac(f.id)}", neutral="true" if f.neutral else None,
           implies=" ".join(f.implies) or None)
    for a in sp.actors:
        el(root, "actor", id=a.id, accountable=str(a.accountable).lower(), answerable=a.answerable,
           accountableActor=sp.accountable_for(a.id))
    for b in sp.bodies:
        x = el(root, "body", id=b.id, members=b.members, quorum=b.quorum, escalatesTo=b.escalates_to,
               refersTo=f"#{tlc_body(b.id)}")
        for r in b.drawn_from:
            el(x, "drawnFrom", role=r)
    for s in sp.scopes:
        el(root, "scope", id=s.id, kind=s.kind, covered=str(s.covered).lower())
    for b in sp.behaviors:
        el(root, "behavior", id=b.id, polarity=b.polarity, severity=b.severity, minTier=b.min_tier,
           tags=" ".join(b.tags) or None, textSha=text_hash(b.text), refersTo=f"#{tlc_beh(b.id)}")
    for t in sp.tiers_by_rank():
        el(root, "tier", id=t.id, rank=t.rank,
           duration=("permanent" if t.permanent else f"P{t.duration_days}D" if t.duration_days is not None else None),
           decidedBy=t.decided_by or sp.prescription.decided_by,
           appealTo=None if t.appeal_none else t.appeal_body,
           appealWindow=f"P{t.appeal_window.days}D" if t.appeal_window else None,
           refersTo=f"#{tlc_tier(t.id)}")
    pr = el(root, "prescription", base=sp.prescription.base, semantics="max")
    for r in sp.prescription.rules:
        x = el(pr, "rule", tier=r.tier, positive=str(r.cond.is_positive()).lower())
        x.text = str(r.cond)
    for p in sp.processes:
        res = solve_timing(p)
        x = el(root, "process", id=p.id, owner=p.owner, refersTo=f"#{tlc_proc(p.id)}")
        for s in p.steps:
            ub = res.upper.get(s.id)
            st = el(x, "step", id=s.id, actor=s.actor, latest=f"P{ub}D" if ub is not None else None,
                    earliest=f"P{res.lower.get(s.id, 0)}D")
            for c in s.constraints:
                el(st, "constraint", kind=c.kind, ref=c.ref, days=c.days if c.kind != "after" else None)
    for c in sp.channels:
        el(root, "channel", id=c.id, handledBy=c.handled_by, process=c.process,
           confidential=str(c.confidential).lower(), anonymous=str(c.anonymous).lower())
    for f in sp.facts:
        el(root, "fact", id=f.id)
    if sp.jurisdiction:
        j = el(root, "jurisdiction", default=sp.jurisdiction.default, semantics="first-match")
        for r in sp.jurisdiction.routes:
            x = el(j, "route", to=r.body)
            x.text = str(r.cond)
    for e in sp.appeals:
        el(root, "appealPath", **{"from": e.frm}, to=e.to,
           window=f"P{e.window.days}D" if e.window else None)
    inv = el(root, "invariants", checker=f"cococ {__version__}")
    waived = {w.code for w in sp.waivers if w.subject is None}
    for code in ("I1", "I2", "I3", "I4", "I5", "I6", "I7", "I8", "I9", "I10", "I11", "I12"):
        if code in waived:
            continue
        partial = [w.subject for w in sp.waivers if w.code == code and w.subject]
        el(inv, "holds", code=code, exceptFor=" ".join(partial) or None)
    for w in sp.waivers:
        x = el(inv, "waived", code=w.code, subject=w.subject)
        x.text = w.reason


# --------------------------------------------------------------------------- text

_INLINE = re.compile(
    r"(?P<mark>\{\{(?P<mk>\w+):(?P<ma>[^|}]*)\|(?P<mt>.*?)\}\})"
    r"|(?P<link>\[(?P<lt>[^\]]+?)\]\((?P<lh>[^)\s]+)\))"
    r"|(?P<bold>\*\*(?P<bt>.+?)\*\*)"
    r"|(?P<ital>(?<!\*)\*(?!\*)(?P<it>[^*]+?)\*(?!\*))"
    r"|(?P<code>`(?P<ct>[^`]+)`)",
    re.S,
)


class _Ctx:
    """Per-component state: anchor -> eId map, and cross-document link targets."""

    def __init__(self, u: Uris, doc: Doc, anchors: dict[str, dict[str, str]]):
        self.u, self.doc, self.anchors = u, doc, anchors

    def href(self, h: str) -> str:
        if re.match(r"^[a-z]+:", h):
            return h
        file, _, frag = h.partition("#")
        if not file:  # same document
            return "#" + self.anchors[self.doc.key].get(frag, frag)
        key = next((k for k, v in DOCS.items() if v == file), None)
        if key is None:
            return h
        target = self.u.component_expr(AKN_NAMES[key])
        return target + (f"~{self.anchors[key].get(frag, frag)}" if frag else "")


def _append_text(parent, text):
    if not text:
        return
    if len(parent):
        last = parent[-1]
        last.tail = (last.tail or "") + text
    else:
        parent.text = (parent.text or "") + text


def inline(parent, s: str, ctx: _Ctx):
    pos = 0
    for m in _INLINE.finditer(s):
        _append_text(parent, s[pos:m.start()])
        pos = m.end()
        if m.group("mark"):
            kind, arg, txt = m.group("mk"), m.group("ma"), m.group("mt")
            if kind == "qty":
                concept, _, norm = arg.partition("/")
                el = sub(parent, "quantity", refersTo=f"#{concept}", normalized=norm)
            elif kind == "date":
                el = sub(parent, "date", date=arg)
            else:
                tag = {"org": "organization", "role": "role", "concept": "concept"}[kind]
                el = sub(parent, tag, refersTo=f"#{arg}")
            inline(el, txt, ctx)
        elif m.group("link"):
            el = sub(parent, "ref", href=ctx.href(m.group("lh")))
            inline(el, m.group("lt"), ctx)
        elif m.group("bold"):
            inline(sub(parent, "b"), m.group("bt"), ctx)
        elif m.group("ital"):
            inline(sub(parent, "i"), m.group("it"), ctx)
        elif m.group("code"):
            sub(parent, "placeholder", m.group("ct"))
    _append_text(parent, s[pos:])


def _paras(parent, text: str, ctx: _Ctx):
    for chunk in re.split(r"\n\s*\n", text.strip()):
        inline(sub(parent, "p"), " ".join(chunk.split()), ctx)


def block(parent, b: Block, ctx: _Ctx, eid_prefix: str, n: int):
    if b.kind == "p":
        _paras(parent, b.text, ctx)
    elif b.kind in ("ul", "ol"):
        lst = sub(parent, b.kind)
        for it in b.items:
            li = sub(lst, "li", eId=f"{eid_prefix}__item_{it.id}" if it.id else None,
                     refersTo=f"#{it.refers}" if it.refers else None)
            inline(li, it.text, ctx)
            if it.sub:
                inner = sub(li, "ul")
                for x in it.sub:
                    inline(sub(inner, "li"), x, ctx)
    elif b.kind == "table":
        t = sub(parent, "table", eId=f"{eid_prefix}__table_{n}")
        tr = sub(t, "tr")
        for h in b.head:
            inline(sub(sub(tr, "th"), "p"), h, ctx)
        for row in b.rows:
            tr = sub(t, "tr")
            for c in row:
                inline(sub(sub(tr, "td"), "p"), c, ctx)


def _eids(doc: Doc) -> dict[str, str]:
    """Anchor id -> AKN eId, for every section and list item of a document.

    eIds must be unique across the whole documentCollection, so each
    component's eIds start with its AKN name (``enforcement__sec_ladder``)."""
    out: dict[str, str] = {}

    def walk(secs, prefix, tag):
        for i, s in enumerate(secs, 1):
            eid = f"{prefix}__{tag}_{s.id or i}"
            if s.id:
                out[s.id] = eid
            for b in s.blocks:
                for it in b.items:
                    if it.id:
                        out[it.id] = f"{eid}__item_{it.id}"
            walk(s.subs, eid, "subsec")

    walk(doc.sections, doc.name, "sec")
    return out


def section(parent, s: Section, ctx: _Ctx, eid: str, level: int):
    el = sub(parent, "section" if level == 0 else "subsection", eId=eid,
             refersTo=f"#{s.refers}" if s.refers else None)
    if s.num:
        sub(el, "num", s.num)
    inline(sub(el, "heading"), s.heading, ctx)
    if s.subs:
        if s.blocks:
            intro = sub(el, "intro")
            for n, b in enumerate(s.blocks, 1):
                block(intro, b, ctx, eid, n)
        for i, c in enumerate(s.subs, 1):
            section(el, c, ctx, f"{eid}__subsec_{c.id or i}", level + 1)
    else:
        content = sub(el, "content")
        for n, b in enumerate(s.blocks, 1):
            block(content, b, ctx, eid, n)
        if not s.blocks:
            sub(content, "p")


def _preface(parent, sp: Spec, title: str):
    pf = sub(parent, "preface")
    p = sub(pf, "p", class_="title")
    sub(p, "docTitle", f"{sp.project.name} — {title}")
    p = sub(pf, "p")
    p.text = "Version "
    sub(p, "docNumber", sp.project.version)
    if sp.project.effective:
        sub(p, "docDate", sp.project.effective, date=sp.project.effective).tail = "."
        p[0].tail = ", effective "


# --------------------------------------------------------------------------- validation

DEFAULT_SCHEMA = __import__("os").path.join(
    __import__("os").path.dirname(__import__("os").path.dirname(__file__)), "schemas", "akomantoso30.xsd")


def validate(xml_text: str, schema: str = DEFAULT_SCHEMA) -> list[str]:
    """Validate against the OASIS AKN 3.0 XSD.  Uses lxml if installed, else
    xmllint.  Returns a list of error messages (empty = valid)."""
    import os
    import shutil
    import subprocess
    import tempfile
    if not os.path.exists(schema):
        raise AknError(f"schema not found: {schema}")
    try:
        from lxml import etree  # type: ignore
        xsd = etree.XMLSchema(etree.parse(schema))
        doc = etree.fromstring(xml_text.encode())
        return [] if xsd.validate(doc) else [f"line {e.line}: {e.message}" for e in xsd.error_log]
    except ImportError:
        pass
    if not shutil.which("xmllint"):
        raise AknError("validation needs lxml or xmllint")
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-8") as f:
        f.write(xml_text)
    try:
        r = subprocess.run(["xmllint", "--noout", "--schema", schema, f.name], capture_output=True, text=True)
        return [] if r.returncode == 0 else [l for l in r.stderr.splitlines() if "validates" not in l]
    finally:
        os.unlink(f.name)


def integrity(xml_text: str) -> list[str]:
    """Referential checks the XSD cannot express: every ``refersTo`` and
    every internal ``href`` must name an existing eId (cross-component links
    ``{expression}/!{component}~{eId}`` must name an existing component and eId)."""
    root = ET.fromstring(xml_text)
    eids = {el.get("eId") for el in root.iter() if el.get("eId")}
    coll = root.find(A("documentCollection"))
    expr = coll.find(f"{A('meta')}/{A('identification')}/{A('FRBRExpression')}/{A('FRBRuri')}").get("value")
    comps = {d.get("name") for d in root.iter(A("doc"))}
    errs = []
    for el in root.iter():
        tag = el.tag.split("}")[1]
        for r in (el.get("refersTo") or "").split():
            if not r.startswith("#") or r[1:] not in eids:
                errs.append(f"<{tag}> refersTo {r!r} does not resolve")
        for attr in ("href", "source", "as"):
            h = el.get(attr)
            if not h or tag.startswith("TLC") or tag in ("original",) or tag.startswith("FRBR") and attr == "href" and not h.startswith("#"):
                continue
            if h.startswith("#"):
                if h[1:] not in eids:
                    errs.append(f"<{tag}> {attr} {h!r} does not resolve")
            elif h.startswith(expr + "/!"):
                comp, _, frag = h[len(expr) + 2:].partition("~")
                if comp not in comps or (frag and frag not in eids):
                    errs.append(f"<{tag}> {attr} {h!r} does not resolve")
    return errs


_MIXED = {"p", "heading", "num", "li", "subheading", "docTitle", "docNumber", "docDate", "rule", "route", "waived"}


def _indent(el, level=0):
    """Pretty-print structural elements only; never add whitespace inside
    mixed (text-bearing) content, where it would change the text."""
    local = el.tag.split("}")[1]
    if local in _MIXED or (el.text and el.text.strip()) or not len(el):
        return
    pad = "\n" + "  " * (level + 1)
    el.text = pad
    for i, child in enumerate(el):
        _indent(child, level + 1)
        child.tail = pad if i < len(el) - 1 else "\n" + "  " * level


# --------------------------------------------------------------------------- entry point

def emit(sp: Spec, docs: list[Doc]) -> str:
    u = Uris(sp)
    anchors = {d.key: _eids(d) for d in docs}
    root = ET.Element(A("akomaNtoso"))
    coll = sub(root, "documentCollection", name="codeOfConductSuite")
    meta = sub(coll, "meta")
    identification(meta, sp, u, u.work, u.expr)
    lifecycle(meta, u)
    references(meta, sp, u)
    proprietary(meta, sp)
    _preface(coll, sp, "Code of Conduct Suite")
    body = sub(coll, "collectionBody")
    for i, d in enumerate(docs, 1):
        comp = sub(body, "component", eId=f"cmp_{i}")
        doc = sub(comp, "doc", name=d.name)
        m = sub(doc, "meta")
        # Component meta carries identification only: the TLC references are
        # declared once, in the collection's meta, and shared by all components.
        identification(m, sp, u, u.component_work(d.name), u.component_expr(d.name))
        _preface(doc, sp, d.title)
        mb = sub(doc, "mainBody")
        ctx = _Ctx(u, d, anchors)
        for j, s in enumerate(d.sections, 1):
            section(mb, s, ctx, anchors[d.key][s.id] if s.id else f"{d.name}__sec_{j}", 0)
    _indent(root)
    xml = ET.tostring(root, encoding="unicode")
    head = (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f"<!-- Generated by cococ {__version__} from the Coconauthor specification of {sp.project.id}. "
            f"model sha256:{sp.model_hash()[:16]}. DO NOT EDIT. -->\n")
    return head + xml + "\n"
