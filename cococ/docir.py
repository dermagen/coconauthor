"""Document IR shared by every output format.

``render.py`` builds each document once as a tree of sections and blocks;
the Markdown backend (here) and the Akoma Ntoso backend (``akn.py``) print
the same tree, so the two formats cannot say different things.

Inline text is a Markdown subset (``**b**``, ``*i*``, `` `c` ``,
``[text](href)``) plus *semantic marks* that carry the model's meaning into
formats that can express it:

    {{org:cwg|Conduct Working Group}}     a decision body
    {{role:moderator|Moderator}}          a role
    {{concept:tier_ban|Permanent Ban}}    a model concept (tier, behavior, factor, ...)
    {{qty:P28D|day 28}}                   a normalized quantity (ISO 8601 duration)
    {{date:2026-12-06|2026-12-06}}        a date

Markdown prints only the visible text of a mark.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Item:
    text: str
    id: str | None = None
    refers: str | None = None
    sub: list[str] = field(default_factory=list)


@dataclass
class Block:
    kind: str                         # p | ul | ol | table
    text: str = ""
    items: list[Item] = field(default_factory=list)
    head: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class Section:
    heading: str
    id: str | None = None             # stable anchor, derived from model ids
    num: str | None = None            # e.g. "2." for ladder steps
    refers: str | None = None         # model concept this section is about
    blocks: list[Block] = field(default_factory=list)
    subs: list["Section"] = field(default_factory=list)


@dataclass
class Doc:
    key: str                          # code | enforcement | reporting | manual | transparency
    name: str                         # AKN component name, e.g. codeOfConduct
    filename: str
    title: str                        # e.g. "Code of Conduct"
    sections: list[Section] = field(default_factory=list)


def P(text: str) -> Block:
    return Block("p", text=text)


def UL(items) -> Block:
    return Block("ul", items=[i if isinstance(i, Item) else Item(i) for i in items])


def OL(items) -> Block:
    return Block("ol", items=[i if isinstance(i, Item) else Item(i) for i in items])


def TABLE(head, rows) -> Block:
    return Block("table", head=list(head), rows=[list(r) for r in rows])


# --------------------------------------------------------------------------- semantic marks

def mark(kind: str, arg: str, text: str) -> str:
    return "{{" + f"{kind}:{arg}|{text}" + "}}"


MARK_RE = re.compile(r"\{\{(\w+):([^|}]*)\|(.*?)\}\}", re.S)


def plain(text: str) -> str:
    """Visible text of an inline string (semantic marks removed)."""
    return MARK_RE.sub(lambda m: m.group(3), text)


# --------------------------------------------------------------------------- Markdown backend

def _md_cell(s: str) -> str:
    return plain(s).replace("|", "\\|").replace("\n", " ")


def to_markdown(doc: Doc, header: list[str]) -> str:
    L = list(header)

    def sec(s: Section, level: int):
        anchor = f'<a id="{s.id}"></a>' if s.id else ""
        num = f"{s.num} " if s.num else ""
        L.extend([f"{'#' * level} {anchor}{num}{plain(s.heading)}", ""])
        for b in s.blocks:
            block(b)
        for c in s.subs:
            sec(c, level + 1)

    def block(b: Block):
        if b.kind == "p":
            L.extend([plain(b.text), ""])
        elif b.kind in ("ul", "ol"):
            for n, it in enumerate(b.items, 1):
                bullet = "-" if b.kind == "ul" else f"{n}."
                anchor = f'<a id="{it.id}"></a>' if it.id else ""
                L.append(f"{bullet} {anchor}{plain(it.text)}")
                L.extend(f"  - {plain(x)}" for x in it.sub)
            L.append("")
        elif b.kind == "table":
            L.append("| " + " | ".join(_md_cell(h) for h in b.head) + " |")
            L.append("|" + "---|" * len(b.head))
            L.extend("| " + " | ".join(_md_cell(c) for c in r) + " |" for r in b.rows)
            L.append("")

    for s in doc.sections:
        sec(s, 2)
    while L and L[-1] == "":
        L.pop()
    return "\n".join(L) + "\n"
