# Formal basis of Coconauthor

This note defines what a Code of Conduct *specification* is, what it means
for one to be *internally consistent*, how consistency is decided, and how
the documents are derived from it. The implementation follows this note
section by section. The module that implements each part is named in
brackets.

## 0. What is formalized, and what is not

A Code of Conduct has two layers:

* **The normative shell**, made of values, the pledge, and descriptions of
  behavior ("harassment", "welcoming"). Applying it to a case takes human
  judgment. Coconauthor does **not** formalize it. The text is kept verbatim, and
  every piece of it is pinned by content hash (§6).
* **The procedural machinery**, made of who decides, the sanction ladder,
  appeals, quorum, escalation, deadlines, and scope. This is "an algorithm in
  disguise", and Coconauthor formalizes it completely.

The two layers meet at one interface. A human body *assesses* an incident and
records a severity level and a set of circumstances (factors). From then on,
everything is computed. Coconauthor does not try to decide whether something was
harassment. It decides what follows once the working group has found that it
was.

## 1. Signature  [`model.py`]

A specification `M` is a finite structure over these sorts:

| Sort | Elements | Attributes |
|---|---|---|
| `Beh` | behaviors | polarity ∈ {enc, res}; severity `sev(b)` ∈ S; floor tier `min(b)` |
| `Tier` | sanction tiers | rank `ρ(t)` ∈ ℕ; duration `δ(t)` ∈ ℕ ∪ {∞, ⊥}; decider `dec(t)` ∈ Body; appeal `app(t)` ∈ Body × ℕ ∪ {none} |
| `Body` | decision bodies | members `n(B)`, quorum `q(B)`, roles `R(B)` ⊆ Role, escalation `esc(B)` ∈ Body ∪ {⊥} |
| `Role` | roles | — |
| `Scope` | spaces | kind ∈ {online, event, representation, private, other}; covered ∈ 𝔹 |
| `Factor` | aggravating circumstances | — |
| `Proc` | procedures | steps `s₀ … sₖ` (with `s₀` the time origin); constraints (§4), each optionally tagged with the source document that states it |
| `Chan` | reporting channels | handler ∈ Body; process ∈ Proc; confidential, anonymous ∈ 𝔹 |
| `Fact` | yes/no facts about a *case* | used only by jurisdiction (§1.1) |
| `Waiver` | documented gaps | code, optional subject, reason (§2.2) |

Bodies also carry `external` (outside this community, such as a foundation's
legal team, HR or a mediator), `alternates`, a decision rule, `appointed_by`,
a term, and `max_per_employer`. Behaviors may omit a severity, meaning it is
assessed case by case. Factors may carry implications `f ⇒ g`; for example,
"kicked" implies "warned".

The severity scale is a finite interval `S = [lo, hi] ⊂ ℕ`.

**Incidents.** The *incident space* is `I = S × 𝔹^F`, where `F` is the set
of factors. It is ordered as a product of chains:

    (s, φ) ≤ (s', φ')   iff   s ≤ s'  and  φ(f) → φ'(f) for every f ∈ F.

So `x ≤ y` reads "y is at least as bad as x".

**Prescription.** A spec contains a base tier `t₀` and rules `gᵢ ⇒ tᵢ`. Each
guard `gᵢ` is a Boolean formula over the atoms `sev ⋈ k` and `f ∈ F`. The
prescribed rank is

    P(x) = max( {ρ(t₀)} ∪ { ρ(tᵢ) | x ⊨ gᵢ } ).

This max-semantics makes `P` independent of the order of the rules, so
moving a rule never changes its meaning. First-match semantics, the usual
alternative, has no such property.

With factor implications, the incident space is restricted to the
*consistent* valuations, `I = S × {φ ∈ 𝔹^F | φ(f) → φ(g) for every f ⇒ g}`.

### 1.1 Jurisdiction and appeal paths

A *case* is a valuation `κ` of the case variables `V = Fact ∪ {involves B |
B ∈ Body}`. Here `involves B` means that **B cannot act impartially as a
body**: too many of its members are parties to the case, or must recuse. A
single conflicted member is handled by recusal instead, which I5 checks.
Jurisdiction is a first-match list of guarded routes plus a default:

    route(κ) = Bᵢ for the first i with κ ⊨ gᵢ, else the default.

When a tier is `decided_by handler`, its possible deciders are
`D(t) = { route(κ) | κ ∈ 𝔹^V }`. An appeal path is a partial map from
deciding bodies to `(Body, window)`. A tier may override it, with its own
`appeal` or with `appeal none`.

## 2. Invariants  [`check.py`]

`M` is **consistent** iff all of the following hold. Each is decidable,
because every quantifier ranges over a finite set, or (for I8) over a
difference-constraint system, which is decidable in polynomial time.

| | Statement |
|---|---|
| **I1** partition | ∀b. ¬(pol(b)=enc ∧ pol(b)=res); encouraged behaviors carry no severity |
| **I2** coverage | ∀b. pol(b)=res ∧ sev(b) defined → sev(b) ∈ S ∧ ρ(min(b)) ≤ P(sev(b), ∅) |
| **I3** monotonicity | ∀x,y ∈ I. x ≤ y → P(x) ≤ P(y) |
| **I4** appeal | ∀t. ρ(t) > 0 → ∀d ∈ D(t), d internal → app(t,d) = (B, w) with w > 0 ∧ B ≠ d; [lint] R(B) ∩ R(d) = ∅ |
| **I5** quorum | ∀B internal. 1 ≤ q(B) ≤ n(B) and q(B) ≤ n(B) + alt(B) − 1 (quorum survives one recusal) |
| **I6** escalation | `esc` is acyclic, witnessed by a level function ℓ with esc(B)=C → ℓ(B) < ℓ(C); [warn, I11] cycles in `appointed_by` (self-perpetuating bodies) |
| **I7** scope closure | (∃ covered online/event scope) → ∃ covered representation scope |
| **I8** timing | each process's constraint system is satisfiable; [warn] every step is bounded relative to s₀ |
| **I9** channels | ∀c. handler(c) and process(c) are defined; [lint] confidential(c) |
| **I10** ladder | ρ injective; δ non-decreasing in ρ, with ∞ only at the top; [warn] every tier is P(x) for some x |
| **I11** capture | ∀B. maxEmployer(B) < q(B): no single employer can supply a quorum |
| **I12** jurisdiction | ∀κ. route(κ) is defined, and ∀B internal. κ(involves B) → route(κ) ≠ B; [warn] every route fires for some κ. Without a `jurisdiction` block, route(κ) is the deciding body for every κ, so each internal decider violates I12 |
| **I13** accountability | ∀ actor a. the `answerable` chain from a reaches an accountable actor; cycles are reported under I6 (§2.3) |
| **I14** non-exculpation | ∀ neutral f. ∀(s, φ) ∈ I. P(s, φ[f := ⊤]) = P(s, φ[f := ⊥]) (§2.3) |
| **I15** agent responses | if any actor is not accountable: ∀t. ρ(t) > 0 → t states what it means for an agent's account |

I8 also warns when several clauses tagged with *different source documents*
bound the same step from the same reference with different durations. Only
the strictest binds, so the others misstate the commitment.

Codes **G1–G8** are *gold-standard lints*. They encode the recommendations
of the CoC review: a repair action on every tier, anti-retaliation and
false-report clauses, a confidentiality clause, anonymized transparency
reports, a digital-safety category, a stated first-response time, and a
values statement. **G9** reports a code that does not address automated agents
or AI tools at all. Lints are warnings under `profile basic` and errors under
`profile gold`.

### 2.1 Two results that make I3 cheap and robust

**Lemma (covering pairs).** Let `I` be a finite product of chains and
`f : I → ℕ`. Then `f` is monotone iff `f(x) ≤ f(y)` for every *covering
pair*, that is, every pair where `y` is `x` with one coordinate raised by one
step.
*Proof.* (⇐) If `x ≤ y`, then `y` can be reached from `x` by a finite chain
of covering steps that raise one coordinate at a time. Apply the hypothesis
to each step and use transitivity of ≤ on ℕ. ∎

The reference checker therefore tests `|S|·2^|F|·(|F|+1)` covering pairs
instead of all pairs. On failure it returns the covering pair as a
counterexample, together with the source lines of the rules that stopped
firing.

**Theorem (positive rules are monotone by construction).** Call a guard
*positive* if it contains no negation and its severity atoms are all of the
form `sev ≥ k` or `sev > k`. If every guard is positive, then `P` is
monotone.
*Proof.* Atomic positive guards are upward-closed in `I`, and upward-closed
sets are closed under ∧ and ∨. So `x ≤ y` implies `{i | x ⊨ gᵢ} ⊆ {i | y ⊨ gᵢ}`,
and max is monotone under set inclusion. ∎

When a spec uses non-positive guards and is still monotone, the checker
emits an `info` diagnostic. In that case monotonicity holds only because
of how the particular rules interact, and an edit elsewhere could break it.

**With factor implications** the covering-pair lemma does not apply. The
consistent valuations form a sublattice of `𝔹^F`, since they are closed
under ∧ and ∨. But a single covering step in the product can leave that
sublattice: from `∅`, setting only `kicked` violates `kicked ⇒ warned`. The
checker therefore tests every comparable pair of consistent incidents. The
Lean statement of I3 carries the implications as hypotheses on both
incidents. The positive-rules theorem still holds, because its proof never
used the product structure.

### 2.2 Incompleteness versus inconsistency: waivers

Real codes of conduct are often *incomplete*: no appeal, no quorum, no
deadline. Few are *inconsistent*. Coconauthor keeps the two apart.
`waive CODE [for SUBJECT] "reason"` turns a completeness diagnostic (I4, I5,
I7, I9, I11, I12, I13, I15, G1–G9) into a **waived** one. A waived item is still
reported, printed in the working-group manual under *Known Gaps*, and listed
in the AKN `proprietary` model. The Lean certificate omits the corresponding
claims; for example, `requiredAppeals` excludes waived tiers. A waiver that
matches no diagnostic is itself a warning.

Contradictions (I1, I2, I3, I6, infeasible I8, I10, I14) cannot be waived. A
spec that contains one is rejected. This makes the guarantee precise: **every
built spec is consistent, and every property it lacks is explicitly listed.**

### 2.3 Automated agents and AI tools

Codes of conduct assume that every participant is a person. Automated agents
break that assumption: bots, scripts, and AI assistants that open issues,
pull requests and comments, the author of this toolchain included. Two
questions follow, and Coconauthor makes a code's answers to both explicit and
checkable.

**Who answers for an agent?** An `actor` sort is added to the signature.
Each actor is *accountable* (a person, an organisation), or *answerable*
through another actor, as an agent answers through its operator. **I13**
requires every chain of `answerable` links to end at an accountable actor. A
dead end is a gap and can be waived. A cycle is a contradiction, since no one
would be accountable, and is reported under I6.

*Lean.* A rank witness, `rank(a)` = the number of steps to an accountable
actor, is supplied. `I13_accountable` proves, by `decide`, that each checked
actor is either accountable or answers through an actor of strictly lower
rank that is itself checked or accountable. Induction on the rank then
gives termination at an accountable actor.

**Is "I used AI" an excuse?** A factor may be declared `neutral`. **I14**
requires that switching a neutral factor on or off never changes the
prescribed response, in either direction:

    ∀ neutral f. ∀ (s, φ) ∈ I.  P(s, φ[f := ⊤]) = P(s, φ[f := ⊥]).

A neutral factor may not take part in implications, so flipping it always
stays within the consistent incidents. With `factor ai_assisted neutral`,
AI use is neither an excuse nor an extra penalty. Combined with I13, the
person who answers for a contribution is responsible for it as if they had
made it themselves. The underlying faults are named as their own restricted
behaviors (tag `ai`): submitting AI output one has not reviewed,
undisclosed automation, and automated flooding. They carry their own
severities. The defence "the AI wrote it" therefore concedes a different
violation instead of escaping one.

I14 is a property the spec *declares*. A rule that contradicts it, such as
`when repeated and not ai_assisted => warning`, which silently forgives
AI-assisted repeats, is an inconsistency and cannot be waived.
`I14_neutral_f` restates the property in Lean over the whole incident
space.

Whether AI use *should* be neutral is a policy choice, not a theorem. A
community that wants AI use to aggravate can declare an ordinary factor
instead, and I3 then checks that it only ever aggravates. Coconauthor's
contribution is to make the choice explicit and to check that the rules
honour it.

**What happens to the agent?** Sanctions such as "suspension" and "repair"
presuppose a person. A response to an agent's behavior reaches its
accountable actor, and **I15** requires every punitive tier to state what it
means for the agent's own account: pause, rate-limit, revoke tokens, block.
I15 applies whenever the code recognises non-accountable actors.

## 3. Assessment semantics of business days  [`syntax.py`]

`n bd` (business days) spans between `n` and `n + 2⌈n/5⌉` calendar days,
depending on where weekends fall (holidays are ignored). In deadlines
(`within`), Coconauthor uses the upper bound. In waiting periods (`not_before`), it
uses the lower bound. This choice gives every constraint its most permissive
reading. A conflict reported by I8 is therefore a conflict for every
alignment of the calendar, so there are no false alarms. The derived
deadlines stated in documents are worst-case calendar days.

## 4. Timing calculus  [`check.solve_timing`]

Each step `s` of a process has a time `t(s) ∈ ℤ` (days), with `t(s₀) = 0`.
The clauses translate into difference constraints `t(v) − t(u) ≤ w`:

| Clause on step `s` | Constraints |
|---|---|
| `within d of r` | t(s) − t(r) ≤ d,  t(r) − t(s) ≤ 0 |
| `after r` | t(r) − t(s) ≤ 0 |
| `not_before d after r` | t(r) − t(s) ≤ −d |
| (implicit) | t(s₀) − t(s) ≤ 0 for every s |

Standard results (Bellman–Ford over the constraint graph, with an edge
u→v of weight w for each constraint):

* **Feasibility.** The system is satisfiable iff the graph has no negative
  cycle. A negative cycle *is* the minimal explanation of a conflict: its
  edges are exactly the clauses that cannot hold together, and the sum of
  their weights is the shortfall in days. This is what an I8 error reports.
* **Derived deadlines.** In every admissible run, the latest time of `v` is
  `t(v) − t(s₀) ≤ dist(s₀, v)`, where `dist` is the shortest-path distance.
  The *certificate* for this claim is the shortest path itself: summing the
  path's constraints gives the bound (the Farkas certificate for difference
  logic). Documents state only deadlines derived this way.

## 5. Trust architecture  [`check.py`, `smt.py`, `lean.py`]

Coconauthor separates **finding** answers from **checking** them:

```
            ┌─────────────── untrusted search ───────────────┐
 .coco ──▶  elaborate ──▶ reference checker (exact, exhaustive) ──▶ witnesses
                     └──▶ Z3 encoding (independent, optional)  ──▶ must agree
                                                                     │
            ┌──────────────── trusted checking ──────────────┐       ▼
            Lean 4 kernel  ◀── Certificate.lean: model restated + witnesses + theorems
```

* The **reference checker** decides every invariant exactly. It has no
  dependencies, and it produces counterexamples.
* The **Z3 backend** (`--z3`) is a second, independently written encoding of
  I2, I3 and I8 in linear integer arithmetic. It uses tracked assertions, so
  a timing conflict is explained by an **unsat core** of clause lines. Coconauthor
  reports an error if the two implementations disagree (N-version checking).
* The **Lean certificate** restates the compiled model in Lean 4 core, with no
  mathlib, and proves:
  `I1_partition`, `I2_coverage`, `I3_monotone` (over the *whole* incident
  space, not just covering pairs), `I4_appeal`, `I5_quorum`,
  `I6_escalation_acyclic` (using the level-function witness),
  `I10_reachable_*`, for each process `I8_feasible` (using the witness
  schedule) and `deadline_*` for every deadline the documents state, and,
  when there is a jurisdiction, `I12_total` and one
  `I12_not_judge_in_own_case_B` per internal body. The I12 theorems quantify
  over all `2^|V|` cases; they are emitted when `|V| ≤ 12`, and otherwise
  left to the exhaustive reference checker.

  Finite claims are closed by `decide`, which means evaluation in the
  kernel. Deadline claims are closed by the generic lemma `path_bound`,
  proved once by induction in the certificate's prelude and then applied to
  the witness path. `#print axioms` shows that the invariant theorems
  (I1–I6, I8_feasible, I10) use no axioms at all, and the deadline theorems use only Lean's standard three
  (`propext`, `Classical.choice`, `Quot.sound`).

This approach is **translation validation**: every compiled spec carries its
own proof, so the compiler itself does not need to be verified. The trusted
base is the Lean kernel plus the *restatement gap*: a reviewer must confirm
that `Certificate.lean` says what the `.coco` file says. That task is small,
because the certificate is a flat list of definitions that mirror the
source line by line. Tampering tests confirm the check has teeth. A forged
schedule, a tightened deadline, or a negated rule guard each makes `lean`
fail.

## 6. Generation  [`render.py`]

The documents are a function of the model: `docs = G(M)`.

* **Derived facts.** Every factual sentence is computed from `M`: the ladder
  table, who decides, appeal windows, the full decision table (`P` evaluated
  on every incident), and the worst-case deadlines from §4. The decision
  deadline is the same `dist(s₀, decided)` in the reporting guide, the
  working-group manual, and the transparency template. The documents
  *cannot* disagree with one another.
* **Pinned prose.** Free text (pledge, values, behavior descriptions, tier
  actions, clauses) is copied verbatim. `manifest.json` records a SHA-256
  for each piece and for each generated document.
* **Identity.** `model_sha256` hashes the canonical JSON of `M`. It ignores
  comments and layout, and it is stamped into every document header and
  into the Lean certificate. `cococ verify` regenerates the documents and
  reports any file that differs. This makes drift detectable, the failure
  mode in which vendored copies of v2.1 and v3.0 coexist in one
  organization.

### 6.1 Formats as printings of one tree  [`docir.py`, `akn.py`]

`G` factors as `G = print ∘ D`. Here `D(M)` builds a format-neutral
document tree (sections, paragraphs, lists, tables), and the inline text of
the tree carries *semantic marks* (body, role, concept, quantity). Markdown
and Akoma Ntoso are two printers of the same tree:

* `print_md` discards the marks and keeps their visible text.
* `print_akn` turns each mark into the matching AKN inline element
  (`organization`, `role`, `concept`, `quantity normalized="P…D"`), each with
  `refersTo` pointing at a TLC entry in `meta/references`. It also embeds
  `M` itself, as XML, in `meta/proprietary`.

Two properties are tested. (i) **Text parity:** both printers yield the
same visible text for every block. (ii) **Well-formedness:** the AKN output
validates against the OASIS AKN 3.0 schema, and every `refersTo` and
internal link resolves to an `eId`. The XSD cannot express the second
check. The AKN file is therefore a self-describing artifact: it carries the
prose, the links from the prose to the model, and the model.

## 7. Relation to existing work

This design combines established ideas rather than inventing new ones:

* the Rules-as-Code practice of formalizing the computable core of a norm
  and leaving judgment to humans (Catala, OpenFisca, Blawx);
* consistency checking of contract clauses with SMT and unsat cores
  (ContractCheck-style);
* the separation of a logical document from its renderings, and FRBR
  identification, as in Akoma Ntoso / LegalDocML (§6.1). The suite is
  exported as an AKN 3.0 `documentCollection`.

Coconauthor started from a hand-written Lean file that proved monotonicity
once, for a single, fixed prescription function. The generator replaces it:
every spec gets its own certificate, with every invariant restated for that
spec.

### 7.1 Composition of specs  [`compose.py`]

A federation is a set of specs whose jurisdictions overlap: Kubernetes is
one of the CNCF projects that has its own responders. A child spec `C`
declares its parent `P` with a **binding**:

* `as Q`: the body `Q ∈ Body_P` that `C` plays as a whole, or `as none`
  when `P`'s documents do not name `C` at all (the Linux Foundation's
  published code never names CNCF);
* `map x => y`: a child fact or body `x` stands for a parent fact or body
  `y` (`involves x` translates to `involves y`);
* `assume [not] f`: a parent fact that always holds for `C`'s cases.

**Joint cases.** A joint case `k` values every case variable of `C`, plus
every parent variable that is neither mapped nor assumed. The parent's
variables are *free*: `C`'s documents say nothing about them, so agreement
must hold for both values. The translation `tr(k)` gives each parent
variable the disjunction of the child variables mapped onto it.

**Projection.** `π(b) = Q` for an internal child body (undefined under
`as none`); `π(b) = y` for an external child body mapped to `y`; otherwise
undefined.

**Agreement.** Let `a = route_C(k)` and `b = route_P(tr(k))`. Either may be
undefined: a spec whose jurisdiction has no default can name no handler for
a case. A waived I12 records this as a documented gap.

| Case | Meaning | Verdict |
|---|---|---|
| `π(a) = b` | both specs name the same handler | agree |
| `a` internal, `b` undefined | the child keeps a case the parent does not claim | agree |
| `a` external, `π(a)` defined, `b` undefined | the child hands the case to the parent, whose documents name no handler for it | **F4** gap (unaccepted) |
| `a` external, `π(a) = Y ∈ Body_P` internal, `b ≠ Q` | `Y` receives the case and applies `P`'s own transfer rules | forward |
| `a` internal, `b ≠ Q`, explicit child route | the child keeps a case the parent assigns elsewhere | **F1** conflict |
| `a` internal, `b ≠ Q`, child default route | the child's documents never state the transfer `P` requires | **F2** gap |
| `a` external, `b = Q` | the child hands off a case it must keep (it would bounce back) | **F1** conflict |
| `π(a)` undefined | the case leaves the federation | **F1** conflict |
| `π(a)` external in `P`, `≠ b` | misdirected | **F1** conflict |

**Appeals (F3).** Every parent appeal path *from* `Q` should be granted by
the child for its punitive decisions. If the child is silent, F3 is a
warning. If the child names a different body or window, F3 is an error.

All `2^(|V_C| + |free|)` joint cases are enumerated, at most `2^20`, in order
of increasing number of true variables, so every finding comes with a
*minimal* witness. Findings are grouped by the child route that causes them.

**Certificate** [`compose_lean.py`]. When two specs genuinely disagree, a
theorem "the specs agree" would be false. The composition certificate
(`cococ compose SPEC --lean FILE`) therefore proves that **the reported
findings are exactly the disagreements**.

* It restates both route functions, each returning the handler *and* the
  line of the route that fired, since the verdict depends on whether a rule
  or the default applied. It also restates the translation, the projection,
  and the classification table above, as Lean definitions.
* It lists the findings as *signatures*: (verdict, child handler, child
  route, parent handler, parent route).
* `composition_complete`: for all `2^n` joint cases, the verdict is *agree*
  or *forward*, or the case's signature is in the list (`decide`). No
  disagreement is missing.
* `finding_k_occurs`: each listed signature is produced by its minimal
  witness case (`decide`). No finding is spurious.
* `appeal_t_d`: the exact status of every appeal right the parent grants
  against the child's decisions (F3).

`#print axioms` reports only `propext`. Tampering tests confirm the check
has teeth: hiding a finding, replacing a witness with a case where the specs
agree, changing a child route, or inventing a finding each makes `lean`
fail. When two specs agree completely, the certificate has an empty finding
list, and `composition_complete` is then the plain agreement theorem.

**What it found.** Composing `kubernetes.coco` with `cncf.coco` (4,096 joint
cases) gives one conflict and three gaps; see [COVERAGE.md](COVERAGE.md).
Before that, it exposed a route-ordering error in the CNCF *model*: purely
in-project incidents were sent to the Linux Foundation whenever the CNCF
committee was conflicted. Neither spec alone could reveal this, because each
was internally consistent.

### 7.2 Chains of federations  [`compose.py`, `compose_lean.py`]

A parent may itself declare a federation, which gives a chain `S₀ → S₁ → … →
Sₖ`, for example Kubernetes → CNCF → Linux Foundation. A spec may declare
several parents; the chains are then every root-ward path, and a cycle in
the declarations is an error. `cococ compose S₀` checks:

1. **Every edge pairwise** (§7.1), including edges above the leaf (CNCF →
   LF), each with its own certificate.
2. **Chain resolution from the leaf.** A joint case values `S₀`'s case
   variables plus, for every edge `Sᵢ → Sᵢ₊₁`, the free variables of
   `Sᵢ₊₁`. The translation composes edge by edge:
   `kᵢ₊₁ = trᵢ(kᵢ, freeᵢ₊₁)`. A leaf case is then *followed through its
   hand-offs*. Start with `h₀ = route₀(k₀)`. At level `i`, an internal
   handler resolves the case, and so does an external handler of the top
   level (it leaves the federation, for example to the police). An external
   handler mapped by `upᵢ` to `y ∈ Body_{i+1}` hands the case up:
   `hᵢ₊₁ = routeᵢ₊₁(kᵢ₊₁)`, and the walk continues at level `i+1`. A path
   ends in one of these outcomes:

   | Outcome | Meaning | Code |
   |---|---|---|
   | resolved | an internal body of some level handles it | — |
   | bounce | level `i+1` routes it to the body that level `i` plays (`asBodyᵢ`): sent back down | **C1** conflict |
   | unaccepted | level `i+1`'s documents name no handler for a case handed to it | **C2** gap |
   | escapes | it is handed to an external body that level `i+1` does not know | **C3** conflict |

   Every path that does not resolve is a finding, grouped by the exact
   path `((level, body, route line), …)`, with a minimal witness. Pairwise
   checks cannot see these: each edge may look locally fine ("forwarded")
   while the case still ends nowhere two levels up.
3. **Chain certificate** (`emit_chain`). It contains one body type per level,
   every `routeᵢ`, `upᵢ` and `asBodyᵢ`, the composed translation, and a
   `resolve` function unrolled level by level that mirrors `resolve_path`.
   `chain_complete` states that every joint case resolves, or that its
   (outcome, path) is listed. Each `chain_finding_k_occurs` proves a listed
   path on its witness. Both theorems depend on **no axioms**. Hiding a
   finding, replacing a witness with a resolving case, inventing a finding,
   and changing a hand-off are each rejected by `lean`.

**What it found.** For Kubernetes → CNCF → LF (16,384 joint cases), every
Kubernetes case that leaves through CNCF to the Linux Foundation for legal
risk, cross-community impact or a conflicted CNCF committee ends
*unaccepted*. CNCF's jurisdiction policy assigns these cases to the LF, but
the LF's own published code covers only LF events. The mediator route
escapes the federation altogether. See [COVERAGE.md](COVERAGE.md).

## 8. Limits and roadmap

* **Judgment is out of scope by design.** The severity assessment is an
  input to Coconauthor, not an output.
* **Federation.** Chains of any length are checked (§7.2), but Lean
  certificates are emitted only for up to 14 joint case variables, and the
  reference checker handles up to 20. Variables add up along a chain, so
  long chains need more `map`/`assume` bindings. Joint jurisdiction, where
  two bodies act together (CNCF's policy has the LF and the CNCF committee
  collaborate at LF events), is not modelled. The routing semantics name one
  handler, so a dual claim shows up as a conflict.
* **Amendments.** A model diff could generate a changelog and flag
  changes that weaken earlier guarantees, for example a longer deadline or
  a removed appeal.
* **Verified generator.** Moving from translation validation to a Lean proof
  that `G` preserves the invariants for *all* specs would remove the
  restatement gap.
* **Localization.** Pinned prose could be keyed by language, so that a
  translation is checked to cover exactly the same set of clauses.
