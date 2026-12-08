# Coconauthor — formal specifications for codes of conduct

**Coconauthor** turns the machinery of a code of conduct (who decides, which
response follows which incident, deadlines, appeals, jurisdiction) into one
formal specification. Everything else is generated from that specification
and checked against it. The command-line tool is called `cococ`, and
specifications are written in `.coco` files.

You write **one** specification in the small Coconauthor language. `cococ` then:

1. **checks** that the spec is internally consistent (invariants I1–I15, plus
   best-practice lints G1–G9), and gives a counterexample and the source lines
   involved for every failure;
2. **cross-checks** the result with an independent Z3/SMT encoding (optional);
3. **certifies** the result. It emits a Lean 4 file that restates the model and
   proves the invariants, and Lean's kernel then re-checks every claim;
4. **generates** the document suite (Code of Conduct, enforcement ladder,
   reporting guide, working-group manual, transparency template). Each
   deadline, quorum and decision rule in it is *derived* from the model, so
   the documents cannot contradict each other;
5. **exports Akoma Ntoso 3.0** (OASIS LegalDocML). The whole suite becomes
   one `documentCollection`, validated against the official schema. Its
   inline markup links every body, tier, behavior and deadline to the model,
   and the formal model itself is embedded in `<proprietary>`;
6. **composes** codes that sit inside one another (a project within its
   foundation within an umbrella organisation), with Lean certificates;
7. **detects drift** between published documents (Markdown and `akn.xml`) and the spec.

New here? Start with the illustrated introduction,
[*The Code of Codes of Conduct*](docs/cococ.html) (also as [PDF](docs/cococ.pdf)).
For a complete description of the language and the tool, see the
[User Manual](docs/manual.html) (also as [PDF](docs/manual.pdf)).
The theory is in [docs/FORMAL_BASIS.md](docs/FORMAL_BASIS.md).

**This project's own [Code of Conduct](CODE_OF_CONDUCT.md) is written in
Coconauthor.** [`conduct/coconauthor.coco`](conduct/coconauthor.coco) is the
most complete demonstration of the language: a mid-sized project's code on
the strictest profile. It covers moderators, an event team, a working group,
a steering council, an independent appeals panel and an external mediator;
jurisdiction routing; appeal paths that depend on who decided; five
procedures with deadlines; an anonymous channel; and accountability for AI
agents. Its generated suite sits next to it in [`conduct/`](conduct/), proved
consistent in Lean.

The most elaborate codes of conduct in use are modelled in
[`examples/industry/`](examples/industry/): Contributor Covenant 3.0, Django,
CNCF, Kubernetes, the PSF, Rust, Mozilla/MDN, and the Linux Foundation, with
Scheme Reports as a small-community contrast. Each
is an unofficial model, built from its primary sources and labelled as such
in every generated document. Kubernetes → CNCF → Linux Foundation is checked
as a **chain of federations**: each pair, plus every Kubernetes case followed
through its hand-offs to wherever it ends, with Lean certificates.
[docs/COVERAGE.md](docs/COVERAGE.md) describes what the language needed in
order to express them, and what checking them revealed.

## Layout

```
cococ/            the compiler (Python ≥ 3.11, standard library only)
  syntax.py         lexer + uniform statement parser
  model.py          typed model, elaboration, name resolution, prescription semantics
  check.py          reference decision procedures for I1–I15, G1–G9
  smt.py            optional Z3 cross-check (unsat cores for timing conflicts)
  lean.py           Lean 4 certificate emitter
  docir.py          document tree shared by all output formats + Markdown backend
  render.py         builds each document's tree from the model; model.json + manifest.json
  akn.py            Akoma Ntoso 3.0 backend, schema validation, link-integrity check
  compose.py        cross-spec composition: each edge of a federation chain, and
                    resolution of leaf cases through the whole chain
  compose_lean.py   Lean 4 certificates for each edge and for each chain
  cli.py            command-line interface
schemas/          official OASIS AKN 3.0 XSD (+ xml.xsd) for validation
conduct/          this project's own code of conduct: coconauthor.coco and the suite
                  generated from it (`make conduct` regenerates, `make conduct-check` verifies)
CODE_OF_CONDUCT.md  pointer to conduct/, where GitHub looks for it
examples/
  acme.coco         complete, gold-profile spec (consistent)
  broken.coco       one planted defect per invariant
  industry/         unofficial models of real codes: CC 3.0, Django, CNCF,
                    Kubernetes, PSF, Rust, Mozilla/MDN, Linux Foundation,
                    Scheme Reports
                    (`make industry`)
tests/            unittest suite (Z3 and Lean tests are skipped if the tools are missing)
docs/
  FORMAL_BASIS.md   the mathematics, with proofs
  COVERAGE.md       the real-world models and what checking them found
  manual.html       the user manual (and manual.pdf)
  cococ.html        the illustrated introduction (and cococ.pdf)
  book/             its source; `python3 docs/book/build_book.py` rebuilds cococ.html
setup.sh          environment setup without sudo (venv + z3/lxml, elan + Lean)
dev.sh            runs a command with the venv python and Lean on PATH
Makefile
```

## Quick start

On Linux (or WSL), from the repository root:

```sh
bash setup.sh --all          # optional extras: Z3 + lxml in a venv, Lean 4 via elan
bash dev.sh make all         # tests, build, Lean certificates, AKN validation, drift check
```

The core checker needs only Python ≥ 3.11:

```sh
python3 -m cococ check examples/acme.coco
```

From Windows with a WSL distribution, run the same commands through
`wsl -- bash dev.sh …` from the repository folder.

`make all` runs the tests, builds `out/acme/`, checks the Lean certificate,
validates the Akoma Ntoso export, verifies that there is no drift, and then
builds, certifies and validates every industry model into `out/industry/`.
Individual commands:

```
cococ check   SPEC [--z3] [--strict] [--json]
cococ build   SPEC -o DIR [--lean] [--akn] [--z3]
cococ lean    SPEC -o FILE [--run]
cococ akn     SPEC -o FILE [--validate] [--schema XSD]
cococ compose SPEC [--md FILE] [--lean STEM [--run]]   # check SPEC against its federation chain:
                                    # every edge pairwise + leaf cases resolved through the chain;
                                    # --lean: <STEM>_<child>_<fed>.lean per edge and <STEM>_chain_<ids>.lean,
                                    # each proving the findings are exactly the disagreements
cococ explain SPEC --severity N [--factor F]...
cococ verify  SPEC DIR
```

## The Coconauthor language (v0.1)

A file is a list of statements. A statement is a keyword, its arguments, and
an optional `{ … }` block. A statement ends at a newline or `;`. `#` starts a
comment, and `"""…"""` is a multi-line string (its indentation is stripped).
Durations are written `3d`, `2w`, or `3bd` (business days).

| Declaration | Form |
|---|---|
| version | `coco 0.1` |
| project | `project ID "Name" { version "…"; effective YYYY-MM-DD; contact "…"; lineage "…"; profile basic\|gold; country "xx"; language "eng"; note "…"; source "url" … }` |
| pledge | `pledge """…"""` |
| value | `value ID "Title" "Text"` |
| severity scale | `severity LO..HI { level N "label" … }` |
| factor | `factor ID "description" [implies FACTOR \| implies [FACTOR…]]` (an aggravating circumstance, usable in rules); `factor ID neutral "description"`: must never change the response (I14), e.g. AI use |
| actor | `actor ID "Title" accountable` or `actor ID "Title" { answerable ACTOR; text "…" }` (kinds of participant; an automated agent answers through someone accountable, I13) |
| role | `role ID "Title"` |
| body | `body ID "Title" { members N; quorum N; alternates N; decision consensus\|majority\|two_thirds\|unanimous\|…; appointed_by BODY; term 2y; max_per_employer N; drawn_from [ROLE…]; escalates_to BODY; external; text "…" }` |
| fact | `fact ID "description"` (a yes/no fact about a case, used by jurisdiction) |
| jurisdiction | `jurisdiction { route when COND => BODY … ; default BODY }` (first match wins; `COND` may use `involves BODY`) |
| appeal path | `appeal from BODY to BODY [within 30d] ["grounds"]` |
| waiver | `waive CODE [for ID] "reason"` (a documented gap; only I4 I5 I7 I9 I11 I12 G1–G8) |
| federation | `federation NAME "parent.coco" { as PARENT_BODY \| as none; map X => Y …; assume [not] PARENT_FACT … }` (this spec plays `PARENT_BODY` in the parent, or is not named by it; parents may declare their own federations, forming chains; checked by `cococ compose`) |
| scope | `scope ID online\|event\|representation\|private\|other covered\|excluded "text"` |
| behavior | `behavior ID encouraged "text"` or `behavior ID restricted severity N [min_tier TIER] [tags [T…]] "Title: text" { example "…" }` |
| tier | `tier ID rank N "Title" { duration 30d\|permanent; action "…"; repair "…"; reintegration "…"; appeal BODY within 30d \| appeal none; decided_by BODY\|handler; consult BODY; agent_action "…" }` (`agent_action`: what the response means for an automated agent's account, I15) |
| prescription | `prescribe { base TIER; decided_by BODY\|handler; when COND => TIER … }` |
| process | `process ID "Title" { owner BODY; step ID "Title" [by BODY] { within 3d of STEP [per "document"]; after STEP; not_before 7d after STEP } … }` |
| channel | `channel ID "Title" { address "…"; handled_by BODY; process PROC; confidential; anonymous }` |
| clause | `clause ID "Title" [tags [T…]] [in [code, enforcement, reporting, manual]] """text"""` |
| transparency | `transparency { cadence annual; publisher BODY; anonymized; contents ["…"] }` |

Durations: `3d`, `2w`, `3bd` (business days), `24h` (whole days only), `2y`.
A restricted behavior without `severity` is assessed case by case.
`decided_by handler` means "whichever body has jurisdiction over the case".

Rule conditions (`COND`): `severity >= N` (or `>`, `<=`, `<`, `==`, `!=`),
factor names, `and`, `or`, `not`, `( … )`, and `true`. The prescribed tier is
the **highest** tier among `base` and every rule whose condition holds, so
the order of the rules does not matter.

`country` (ISO 3166-1 alpha-2) and `language` (ISO 639-2) feed the Akoma
Ntoso FRBR identifiers. The default `"xx"` is an ISO user-assigned code,
suitable for a community outside any national jurisdiction. The AKN export
needs `effective`.

## Akoma Ntoso export

`akn.xml` is one `<documentCollection name="codeOfConductSuite">` with one
`<component><doc>` per document. Its contents:

| Where | What |
|---|---|
| `meta/identification` | FRBR Work / Expression / Manifestation, e.g. `/akn/xx/documentCollection/2026-12-06/acme-code-of-conduct/eng@1.0.0`; components are `…/!enforcement` |
| `meta/references` | a TLC entry for every model entity: bodies `TLCOrganization`, roles `TLCRole`, tiers/behaviors/factors/scopes/clauses `TLCConcept`, procedures `TLCProcess`, and the kinds of time quantity |
| `mainBody` | `section`/`subsection` with `num`, `heading`, `content`; eIds derive from model ids (`enforcement__sec_ladder__subsec_tier-ban`) and carry `refersTo` |
| inline | `<organization>`, `<role>`, `<concept>` (with `refersTo`); `<quantity refersTo="#qty_deadline" normalized="P28D">day 28</quantity>`; `<ref>` for links, including cross-component `…/!enforcement~eId` links |
| `meta/proprietary` | the Coconauthor model in namespace `urn:cococ:0.1`: tiers, rules with their guards, bodies, procedures with derived earliest/latest bounds, and the invariants checked |

`--validate` checks the output against the OASIS XSD and then checks that
every `refersTo` and internal link resolves, which the XSD does not check.
The tests also confirm that every paragraph, list item and table cell has
the same visible text in Markdown and AKN. Both are printed from the same
document tree.

Clause tags that the gold lints look for: `anti_retaliation`,
`false_reports`, `confidentiality`. Behavior tag: `digital_safety`.

## What a failure looks like

```
examples/broken.coco:52: error [I3] ladder not monotone: incident (severity 2, factors: none)
    gets 'suspension' but the worse incident ('repeated' becomes true) gets only 'timeout'
examples/broken.coco:66: error [I8] deadlines in process 'report' contradict each other
    (cycle slack -3 days): decided within 7 days of received; decided after investigated;
    investigated not before 10 days after acknowledged; acknowledged at or after received
examples/broken.coco:16: error [I6] escalation cycle: team -> board -> team
```
