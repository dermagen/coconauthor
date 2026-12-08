# Coverage of real-world codes of conduct

This document asks whether the Coconauthor model can express the most elaborate
codes of conduct in use today, and what checking them reveals.

Each code is modelled in [`examples/industry/`](../examples/industry/) from its
primary published sources, which are listed in each file and were retrieved on
2026-12-06. The models are **unofficial** and built for analysis. Every
generated document says so in a notice at the top. Prose is paraphrased;
only the structure is formalized.

| Model | Sources modelled |
|---|---|
| [`contributor-covenant-3.coco`](../examples/industry/contributor-covenant-3.coco) | Contributor Covenant 3.0, the template most codes derive from |
| [`django.coco`](../examples/industry/django.coco) | Django CoC, reporting guide, working-group manual, enforcement ladder, transparency, affiliated programs |
| [`cncf.coco`](../examples/industry/cncf.coco) | CNCF CoC v1.3, committee page and charter, incident resolution procedures, jurisdiction policy |
| [`kubernetes.coco`](../examples/industry/kubernetes.coco) | Kubernetes CoC page, CoC Committee charter, incident process, election procedure |
| [`psf.coco`](../examples/industry/psf.coco) | PSF CoC, enforcement and reporting procedures, legacy WG charter, PyCon US procedures |
| [`rust.coco`](../examples/industry/rust.coco) | Rust CoC, moderation team and venue/spam policies, RFC 3392 (Leadership Council) |
| [`mozilla-mdn.coco`](../examples/industry/mozilla-mdn.coco) | Mozilla Community Participation Guidelines 3.1, reporting guide, MDN enforcement guidelines |
| [`linux-foundation.coco`](../examples/industry/linux-foundation.coco) | Linux Foundation Events Code of Conduct (the LF's only published code), top of the Kubernetes → CNCF → LF chain |
| [`scheme.coco`](../examples/industry/scheme.coco) | Scheme Reports CoC (Contributor Covenant 2.1 adapted by the Scheme Language Steering Committee), retrieved 2026-12-08; the smallest governance in the set |

All nine models are **consistent**: they have no contradictions, once their
documented gaps are recorded as waivers. Each one builds the full document
suite, has a Lean certificate that checks, and produces Akoma Ntoso that
validates against the OASIS schema (`make industry`).

## What the model had to gain

The first version of Coconauthor could not express these codes faithfully. Reading the
sources produced seven extensions. Each one is required by at least one real
code:

| Feature | Syntax | Needed for |
|---|---|---|
| Jurisdiction: routing a case to a body by facts about the case | `fact`, `jurisdiction { route when … => BODY; default BODY }` | CNCF / Linux Foundation / project responders; Kubernetes → CNCF / LF Events / mediator; Django OCWG / event teams / Board; PyCon staff; Mozilla HR vs MDN vs the impartial panel |
| Body-level conflict (`involves B`): the body cannot act impartially as a whole | `route when involves B => …` | CNCF (too few unconflicted members), Django (all chairs), Kubernetes (all recuse), PSF (more than two responders recuse), Rust (moderator conflict) |
| Appeal paths that depend on the deciding body | `appeal from B to C [within D] "grounds"`, `decided_by handler` | CNCF (appeals only from project decisions), Django (reconsideration by the Board), MDN (impartial panel) |
| Escalation factors that imply one another | `factor kicked "…" implies warned` | Rust (warning → kick → ban), CC 3.0, Django, MDN |
| Severity assessed case by case | `severity` optional on behaviors | every real code (none pre-assigns severities) |
| Governance of bodies | `external`, `alternates`, `decision`, `appointed_by`, `term`, `max_per_employer` | CNCF alternates and company cap; Kubernetes employer cap and Steering Committee election; external LF / HR / mediators |
| Hour-based deadlines; deadlines tagged with their source document | `within 24h of action per "Working Group Manual"` | Django 24-hour review of unilateral action; PyCon 24-hour acknowledgement; divergent deadlines |
| Consultation before a response | tier `consult BODY` | CNCF: LF legal counsel before bans or long suspensions |
| Documented gaps | `waive CODE [for ID] "reason"` | every code (see below) |

New invariants:

* **I11 capture resistance.** No single employer can supply a quorum. Kubernetes
  states exactly this rule ("at most quorum − 1 per employer"). CNCF caps
  elected seats at 2 per company, against a quorum of 3.
* **I12 jurisdiction.** Every case has a handling body, and no body handles a
  case in which it is itself conflicted. Routes that can never apply are
  reported.
* **I3** now checks every comparable pair of incidents whenever factor
  implications exist. The consistent incidents then form a sublattice rather
  than a product of chains, so checking covering pairs alone no longer
  suffices.

### Waivers: incompleteness is not inconsistency

A faithful model of a real code must be able to say "the source provides no
appeal". `waive` records such a gap with its reason. The diagnostic becomes
*waived*, the Lean certificate omits that claim, and the working-group manual
lists the gap under **Known Gaps**. The manual also stops asserting guarantees
that no longer hold, such as "no appeal is heard by the deciding body".

Only completeness codes can be waived: I4, I5, I7, I9, I11, I12, I13, I15 and G1–G9.
Contradictions are never waivable. These are a partition violation (I1), a
coverage failure (I2), a non-monotone ladder (I3), an escalation cycle (I6),
infeasible deadlines (I8) and a disordered ladder (I10).

A waiver that matches nothing is itself reported, so waivers cannot go stale.

## Findings

### Feature matrix (as modelled)

| | CC 3.0 | Django | CNCF | Kubernetes | PSF | Rust | Mozilla/MDN |
|---|---|---|---|---|---|---|---|
| Graduated ladder with repair at each step | yes | yes | remedies listed, no order | unordered examples | yes | 3-step | 4 levels |
| Rules linking incidents to responses | yes | yes | **none** | **none** | partial | yes | yes |
| Jurisdiction / routing across bodies | — | yes | **most elaborate** | yes | yes | yes | yes |
| Appeal to another body | **none** | Board, **no time limit** | project → CNCF only, **no time limit** | **none** | **none** | **to the same team** | impartial panel, **no time limit** |
| Quorum survives a recusal | — | yes (3 members, 2 must agree) | yes (alternates) | yes (5 / 3) | yes (10 / 6*) | not stated | not stated |
| Employer cap below quorum | — | — | yes | yes | — | — | — |
| First-response deadline | **none** | 1 day **vs** 7 days | 3 business days | 3 business days | 1 week; PyCon 24 h | **none** | **none** |
| Deadline on reviewing emergency action | — | 24 h | **none** | **none** | — | — | — |
| Anti-retaliation clause | **none** | yes | yes | yes (CNCF text) | **none** | **none** | yes |
| False / bad-faith report clause | **none** | yes | yes | yes | weak (no response) | **none** | yes |
| Transparency reports with cadence | **none** | annual + 6-monthly statistics | **no cadence** | **no cadence** | 2024 report, **no cadence** | **none** | **none** |
| Official representation in scope | yes | yes | **no** | **no** | **no** | **no** | yes |
| AI tools / automated agents addressed | **no** | AI misuse is a violation; output must be reviewed and owned | **no** | **no** | **no** | **no** | **no** |

\* PSF: the incident quorum is not stated. The model uses the legacy charter's
quorum for policy votes (half of the voting members plus one) and says so.

### Automated agents and AI tools

The G9 lint reports that **no code except Django's addresses AI tools or
automated agents**. The same holds for the Linux Foundation's events code.
Django's code makes misuse of generative AI content a violation and asks
people to review and own AI output. The Django model therefore declares an
AI tool answerable through the person who uses it (I13). Following its
"impact matters more than intent", it also models AI use as a neutral
factor (I14).

Both are labelled as interpretations in `django.coco`. The Django
documents do not say what happens to an agent's account at each step, so
I15 is a recorded gap there.

The `acme.coco` example shows the full pattern:
* actors `agent → operator → person`;
* `factor ai_assisted neutral`;
* restricted behaviors for unreviewed AI output, undisclosed automation and
  automated flooding;
* an `agent_action` on every response.

The rationale is in FORMAL_BASIS §2.3.

### Problems found by the checker

These come from running `cococ check` on the faithful models. They are not
editorial judgements:

1. **Django: the documents disagree on the acknowledgement deadline.** The
   working-group manual says "ideally within a day"; the reporting guide says
   "within one week" (I8, divergent sources). Only the stricter deadline
   binds, so the reporting guide understates the commitment.
2. **Django: no route for a doubly-conflicted case.** A report concerning
   all Working Group chairs goes to the DSF Board. Nothing says what happens
   if the Board is conflicted too (I12, waived).
3. **CNCF and Kubernetes: no mapping from incidents to responses.** Their
   remedies are listed as examples. The checker proves that every response
   above a warning is unreachable from the stated rules (I10), so the
   choice is entirely discretionary.
4. **CNCF and Kubernetes: emergency actions have no review deadline.** Any
   member may act alone, and the committee reviews afterwards, but no time
   limit is set (G7). Django sets 24 hours.
5. **CNCF: the CNCF committee's own decisions are final.** Appeals exist only
   from project decisions, and with no time limit (I4, waived).
6. **Kubernetes: no appeal of any kind** (I4, waived).
7. **PSF: no appeal and no anti-retaliation clause.** Also, no route covers a
   case where both the lead responders and the Board are conflicted (I4,
   G2 and I12, waived).
8. **Rust: complaints about a ban go back to the deciders.** Rule 7 sends a
   disputed ban to "that moderator or another one". The checker reports an
   appeal to the deciding body itself (I4, waived), and the Leadership
   Council "may not overrule" moderation. Rust also states no
   confidentiality guarantee for reports (I9, waived).
9. **Mozilla: a single Response Lead triages reports under the Mozilla-wide
   guidelines,** so a recusal leaves no one to act (I5, waived). The appeal
   address for Mozilla-wide decisions is a mailbox whose reviewer is not
   stated.
10. **CC 3.0: the template omits appeals, anti-retaliation, false-report
    handling and response times entirely.** It also does not say who
    handles a report about the moderators themselves (I12, waived). Every
    adopter inherits these gaps unless they fill them in.
11. **Scheme Reports: the governing body is the only enforcer, with no way
    around it.** Every report goes jointly to all three Steering Committee
    members, who also govern the standards process. Nothing says what happens
    when a report concerns one of them (I12, waived; the page has no
    jurisdiction rules, and I12 applies to such codes too): the single reporting
    address reaches the respondent, and no quorum is stated to show that the
    other two can act alone (I5, waived). There is no appeal (I4), no response
    time beyond "promptly" (G7), and the Warning and Temporary Ban periods are
    "a specified period" with no bounds. The Warning step forbids contact with
    the enforcers, who here are the steering committee itself. The inherited
    Contributor Covenant 2.1 ladder uses "sustained inappropriate behavior"
    for both level 3 and level 4. The model resolves this by making a
    *pattern* the trigger for a permanent ban; the checker proves that the
    resulting table is monotone.

### Composition: Kubernetes within CNCF

`kubernetes.coco` declares that Kubernetes plays CNCF's "project responders"
body (`federation cncf "cncf.coco" { … }`). `cococ compose` then checks every
joint case of the two jurisdictions; the theory is in FORMAL_BASIS §7.1. The
report is written to `out/industry/kubernetes/COMPOSITION_REPORT.md`. The Lean
certificate `out/industry/kubernetes/Composition_kubernetes_cncf.lean` proves
that the findings below are exactly the disagreements, with none missing and
none spurious.

Of 4,096 joint cases, 1,216 agree and 448 are forwarded under CNCF's own
transfer rules. The rest produce:

1. **Conflict: when the whole Kubernetes committee must recuse.** Kubernetes'
   incident process sends the case to a "third-party mediator". CNCF's
   jurisdiction policy requires project responders to transfer it to the
   CNCF Code of Conduct Committee when a majority of them are conflicted, or
   to the Linux Foundation at an LF event. The two published policies give
   different answers for the same case.
2. **Gap: legal risk.** CNCF requires transfer, ending with the Linux
   Foundation. Kubernetes' own documents state no such rule. They defer to
   the CNCF Jurisdiction Policy by reference, so the rule applies, but a
   reader of the Kubernetes documents alone would not learn it.
3. **Gap: incidents affecting other Linux Foundation communities.** Same
   pattern as the legal-risk gap.
4. **Gap: the appeal right.** CNCF lets project decisions be appealed to the
   CNCF committee on stated grounds. The Kubernetes documents mention no
   appeal at all.

Composition also found an error in **this repository's CNCF model**, before
the findings above. The route "CNCF committee conflicted → Linux
Foundation" came before "a project keeps its own incidents", which sent
purely in-Kubernetes cases to the Linux Foundation. Each spec was internally
consistent, so only composition could catch it. The CNCF model is fixed and
the fix is documented in `cncf.coco`.

### The chain: Kubernetes within CNCF within the Linux Foundation

[`linux-foundation.coco`](../examples/industry/linux-foundation.coco) models
the Linux Foundation from **its own** published document only: the LF Events
Code of Conduct, the only code of conduct among the LF's published policies.
It covers LF events (in person or virtual), related ancillary and social
events, and online conduct before, during or after an event. It names one
executive as the contact, and states no team, quorum, procedure, deadline,
appeal, conflict-of-interest rule, anti-retaliation clause or transparency
report. Above all, it names **no handler for any other incident**. What CNCF's
documents say the LF does is deliberately left out, so that the two can be
compared. `cncf.coco` declares `federation lf "linux-foundation.coco" { as none;
… }`, because the LF's code never names CNCF.

`cococ compose examples/industry/kubernetes.coco` now checks both edges and the
whole chain. It writes three Lean certificates to `out/industry/kubernetes/`:
`Composition_kubernetes_cncf.lean`, `Composition_cncf_lf.lean`, and
`Composition_chain_kubernetes_cncf_lf.lean`.

**CNCF within the LF** (4,096 joint cases, 3,072 agree):

1. **Gap (unaccepted): CNCF hands cases to the LF that the LF's code does not
   accept.** CNCF's jurisdiction policy sends incidents involving legal risk,
   incidents affecting other LF communities, and incidents where the CNCF
   committee lacks enough unconflicted members to the Linux Foundation. The
   LF's own published code covers only its events, so it names no handler
   for these cases. These are three findings, one per CNCF route.
2. **Gap: online conduct around an LF event.** The LF's code claims online
   conduct before, during or after its events. CNCF's routes send only
   incidents *at* LF-produced events to the LF. Otherwise CNCF keeps such
   cases at its committee by default, without a rule that addresses them.
3. **Conflict: the same, inside one project.** For an online incident around
   an LF event that is entirely within a project, CNCF's explicit project
   route keeps it with the project's responders, while the LF's code assigns
   it to the event organizers. CNCF's jurisdiction policy also describes the
   LF and the CNCF committee working *jointly* in LF-event cases. Coconauthor's
   routing names a single handler, so this dual claim appears as a conflict;
   see FORMAL_BASIS §8.

**The chain from Kubernetes** (16,384 joint cases, including the facts each
level adds; 7,296 resolve at some level):

4. **Gap (unaccepted, two levels up).** Kubernetes hands multi-project
   cases to CNCF. Pairwise, that is a legitimate forward. But when such a
   case also involves legal risk, another LF community, or a conflicted CNCF
   committee, CNCF passes it on to the LF, where it ends with no handler.
   That gives three paths, e.g. `kubernetes: cncf_cocc → cncf: lf → linux-foundation:
   organizers (no handler)`. Neither pairwise check shows this, because each
   sees only one hand-off.
5. **Conflict (escapes).** The all-recused route to a "third-party mediator"
   leaves the federation at the first step (finding 1 above, seen from the
   chain).

The cases that do not resolve stop where the LF's published code stops.
CNCF's policy relies on an LF jurisdiction that the LF's own code of
conduct does not state.

### Corrections to an earlier, unpublished review

Reading the primary sources corrected three claims in an earlier comparative
review of these codes, which is not part of this repository:

* **Mozilla's "separate impartial appeals panel".** Only the MDN enforcement
  guidelines state one, and they give no composition, time limit or remedies.
  The Mozilla-wide guidelines state no panel. The review's "gold standard"
  should be attributed to MDN, with these caveats.
* **Django's appeal.** "Reconsideration" by the DSF Board has **no time
  limit**. Only affiliated programs have a 30-day escalation window.
* **Kubernetes' SLA.** The three-business-day response is stated on the
  kubernetes.io page. The committee's own incident process says only
  "usually within a few days". The two sources diverge, and the model records
  the stricter commitment.

## Limits

* The models encode what the sources **state**. They do not cover unwritten
  practice, or unread documents. Django's `events.md`, `membership.md` and
  `statistics.md` were not read, for example, and may fill some gaps.
* Severity levels and escalation factors are interpretations of each
  ladder's "event" descriptions. Interpretations are labelled in each file's
  header. Rust's rule 8 ("less leeway" for moderators) is the clearest
  example.
* A model is a snapshot. Re-running `cococ verify` against rebuilt documents
  detects drift in the model, not in the upstream sources.
