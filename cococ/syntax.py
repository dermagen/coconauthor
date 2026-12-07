"""Concrete syntax of the Coconauthor specification language.

The surface syntax is deliberately small and uniform: a file is a sequence of
*statements*; a statement is a head keyword, zero or more arguments, and an
optional ``{ ... }`` block of nested statements.  Statements end at a newline
or ``;``.  All meaning is assigned later, by elaboration (``model.py``), so
this module knows nothing about Codes of Conduct.

    behavior doxxing restricted severity 4 tags [digital_safety] "Publishing ..."
    tier suspension rank 3 "Temporary suspension" {
      duration 90d
      appeal appeals within 30d
    }
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


class CocoSyntaxError(Exception):
    def __init__(self, msg: str, line: int):
        super().__init__(f"line {line}: {msg}")
        self.msg = msg
        self.line = line


@dataclass(frozen=True)
class Tok:
    kind: str  # IDENT STRING NUMBER DURATION RANGE DATE OP ARROW LBRACE RBRACE LBRACK RBRACK LPAREN RPAREN COMMA NL EOF
    value: object
    line: int

    def __repr__(self) -> str:  # compact, for error messages
        return f"{self.kind}:{self.value!r}"


_TOKEN_RE = re.compile(
    r"""
    (?P<WS>[ \t\r]+)
  | (?P<COMMENT>\#[^\n]*)
  | (?P<NL>\n)
  | (?P<TSTRING>\"\"\"(?:.|\n)*?\"\"\")
  | (?P<STRING>"(?:[^"\\\n]|\\.)*")
  | (?P<DATE>\d{4}-\d{2}-\d{2})
  | (?P<RANGE>\d+\.\.\d+)
  | (?P<DECIMAL>\d+\.\d+)
  | (?P<DURATION>\d+(?:d|w|bd|h|y)\b)
  | (?P<NUMBER>\d+)
  | (?P<ARROW>=>)
  | (?P<OP>>=|<=|==|!=|<|>)
  | (?P<LBRACE>\{) | (?P<RBRACE>\}) | (?P<LBRACK>\[) | (?P<RBRACK>\])
  | (?P<LPAREN>\() | (?P<RPAREN>\)) | (?P<COMMA>,) | (?P<SEMI>;)
  | (?P<IDENT>[A-Za-z_][A-Za-z0-9_\-]*)
    """,
    re.VERBOSE,
)


def _dedent_block(s: str) -> str:
    """Normalise a triple-quoted string: strip common indentation and outer blank lines."""
    lines = s.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    indents = [len(l) - len(l.lstrip()) for l in lines if l.strip()]
    cut = min(indents) if indents else 0
    return "\n".join(l[cut:] for l in lines)


def tokenize(src: str) -> list[Tok]:
    toks: list[Tok] = []
    pos, line = 0, 1
    while pos < len(src):
        m = _TOKEN_RE.match(src, pos)
        if not m:
            raise CocoSyntaxError(f"unexpected character {src[pos]!r}", line)
        kind = m.lastgroup
        text = m.group(kind)
        start_line = line
        line += text.count("\n")
        pos = m.end()
        if kind in ("WS", "COMMENT"):
            continue
        if kind == "SEMI":
            kind = "NL"
        if kind == "TSTRING":
            toks.append(Tok("STRING", _dedent_block(text[3:-3]), start_line))
        elif kind == "STRING":
            body = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text[1:-1])
            toks.append(Tok("STRING", body, start_line))
        elif kind == "NUMBER":
            toks.append(Tok("NUMBER", int(text), start_line))
        elif kind == "RANGE":
            lo, hi = text.split("..")
            toks.append(Tok("RANGE", (int(lo), int(hi)), start_line))
        elif kind == "DURATION":
            toks.append(Tok("DURATION", Duration.parse(text), start_line))
        else:
            toks.append(Tok(kind, text, start_line))
    toks.append(Tok("NL", "\n", line))
    toks.append(Tok("EOF", None, line))
    return toks


@dataclass(frozen=True)
class Duration:
    """A duration in calendar days.  ``bd`` (business days) is converted
    conservatively: n business days <= ceil(n * 7 / 5) + 2 calendar days is an
    over-approximation, so we keep the unit and expose ``days_upper``."""

    amount: int
    unit: str  # d | w | bd | h (whole days only, in deadlines) | y (terms of office)

    @staticmethod
    def parse(text: str) -> "Duration":
        m = re.fullmatch(r"(\d+)(d|w|bd|h|y)", text)
        assert m
        return Duration(int(m.group(1)), m.group(2))

    @property
    def days(self) -> int:
        """Largest number of calendar days this duration can span (holidays ignored).

        n business days span at most n + 2*ceil(n/5) calendar days (worst case:
        the clock starts on a Friday evening).  Hours round up to whole days."""
        if self.unit == "d":
            return self.amount
        if self.unit == "w":
            return 7 * self.amount
        if self.unit == "h":
            return -(-self.amount // 24)
        if self.unit == "y":
            return 365 * self.amount
        return self.amount + 2 * -(-self.amount // 5)

    @property
    def days_min(self) -> int:
        """Smallest number of calendar days this duration can span."""
        if self.unit == "h":
            return self.amount // 24
        return {"w": 7, "y": 365}.get(self.unit, 1) * self.amount

    def __str__(self) -> str:
        name = {"bd": "business day", "w": "week", "h": "hour", "y": "year", "d": "day"}[self.unit]
        return f"{self.amount} {name}{'s' if self.amount != 1 else ''}"


@dataclass
class Stmt:
    head: str
    args: list  # Tok | list[Tok]
    children: list["Stmt"] = field(default_factory=list)
    line: int = 0
    has_block: bool = False

    def __repr__(self) -> str:
        return f"Stmt({self.head!r}, {self.args!r}, {len(self.children)} children, line {self.line})"


class _Parser:
    def __init__(self, toks: list[Tok]):
        self.toks = toks
        self.i = 0

    def peek(self) -> Tok:
        return self.toks[self.i]

    def next(self) -> Tok:
        t = self.toks[self.i]
        self.i += 1
        return t

    def skip_nl(self) -> None:
        while self.peek().kind == "NL":
            self.i += 1

    def parse_block_body(self, closing: str | None) -> list[Stmt]:
        out: list[Stmt] = []
        while True:
            self.skip_nl()
            t = self.peek()
            if closing is None and t.kind == "EOF":
                return out
            if closing is not None and t.kind == closing:
                self.next()
                return out
            if t.kind == "EOF":
                raise CocoSyntaxError("unexpected end of file: missing '}'", t.line)
            out.append(self.parse_stmt())

    def parse_list(self, open_tok: Tok) -> list[Tok]:
        items: list[Tok] = []
        while True:
            self.skip_nl()
            t = self.next()
            if t.kind == "RBRACK":
                return items
            if t.kind == "COMMA":
                continue
            if t.kind in ("EOF", "LBRACE", "RBRACE", "LBRACK"):
                raise CocoSyntaxError("unterminated list", open_tok.line)
            items.append(t)

    def parse_stmt(self) -> Stmt:
        head = self.next()
        if head.kind != "IDENT":
            raise CocoSyntaxError(f"expected a keyword, found {head!r}", head.line)
        st = Stmt(head.value, [], line=head.line)
        while True:
            t = self.peek()
            if t.kind in ("NL", "EOF", "RBRACE"):
                return st
            if t.kind == "LBRACE":
                self.next()
                st.children = self.parse_block_body("RBRACE")
                st.has_block = True
                return st
            self.next()
            if t.kind == "LBRACK":
                st.args.append(self.parse_list(t))
            else:
                st.args.append(t)


def parse(src: str) -> list[Stmt]:
    p = _Parser(tokenize(src))
    return p.parse_block_body(None)
