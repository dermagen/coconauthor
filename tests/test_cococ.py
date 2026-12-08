"""Test suite for cococ.  Run:  python3 -m unittest discover -s tests -v   (from work/)"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from cococ import check as chk  # noqa: E402
from cococ.diag import has_errors  # noqa: E402
from cococ.model import load, load_file  # noqa: E402
from cococ.render import build  # noqa: E402
from cococ.syntax import CocoSyntaxError, Duration, parse  # noqa: E402

ACME = os.path.join(ROOT, "examples", "acme.coco")
BROKEN = os.path.join(ROOT, "examples", "broken.coco")

MINIMAL = """
coco 0.1
project p "P" { version "1" }
severity 1..2
factor repeated "again"
role mod "Moderator"
role ext "External"
body team "Team" { members 3 ; quorum 2 ; drawn_from [mod] }
body panel "Panel" { members 3 ; quorum 2 ; drawn_from [ext] }
scope on online covered "online"
scope rep representation covered "representing"
behavior kind encouraged "Be kind."
behavior rude restricted severity 1 "Rudeness"
tier note rank 0 "Note" { appeal none ; repair "say sorry" }
tier warn rank 1 "Warning" { appeal panel within 14d ; repair "apologize" }
prescribe {
  base note
  decided_by team
  when severity >= 2 => warn
  %RULE%
}
process r "Report" {
  owner team
  step received "Received"
  step ack "Acknowledged" { within 2d of received }
  %STEP%
}
channel mail "Mail" { handled_by team ; process r ; confidential }
body med "Mediator" { external }
jurisdiction { route when involves team => med ; default team }
"""


def spec_of(rule="", step=""):
    src = MINIMAL.replace("%RULE%", rule).replace("%STEP%", step)
    sp, d = load(src)
    assert sp is not None and not has_errors(d), [x.render() for x in d]
    return sp


def codes(diags, level="error"):
    return {d.code for d in diags if d.level == level}


class SyntaxTests(unittest.TestCase):
    def test_statement_tree(self):
        st = parse('tier a rank 1 "A" {\n  duration 30d\n  appeal x within 2w\n}\n')
        self.assertEqual(st[0].head, "tier")
        self.assertEqual([c.head for c in st[0].children], ["duration", "appeal"])

    def test_triple_quoted_dedent(self):
        st = parse('pledge """\n    line one\n      indented\n"""')
        self.assertEqual(st[0].args[0].value, "line one\n  indented")

    def test_unterminated_block(self):
        with self.assertRaises(CocoSyntaxError):
            parse("body x {\n members 3\n")

    def test_business_days_worst_case(self):
        self.assertEqual(Duration(3, "bd").days, 5)    # Friday evening -> Wednesday
        self.assertEqual(Duration(5, "bd").days, 7)
        self.assertEqual(Duration(6, "bd").days, 10)
        self.assertEqual(Duration(2, "w").days, 14)


class ElaborationTests(unittest.TestCase):
    def test_unknown_reference(self):
        _, d = load(MINIMAL.replace("decided_by team", "decided_by nobody").replace("%RULE%", "").replace("%STEP%", ""))
        self.assertTrue(any("unknown body 'nobody'" in x.message for x in d))

    def test_unknown_factor_in_rule(self):
        _, d = load(MINIMAL.replace("%RULE%", "when ghost => warn").replace("%STEP%", ""))
        self.assertTrue(any("unknown factor 'ghost'" in x.message for x in d))

    def test_duplicate(self):
        _, d = load(MINIMAL.replace("%RULE%", "").replace("%STEP%", "") + '\nrole mod "Again"\n')
        self.assertTrue(any("duplicate role 'mod'" in x.message for x in d))

    def test_missing_separator_is_an_error(self):
        _, d = load(MINIMAL.replace("members 3 ; quorum 2", "members 3 quorum 2").replace("%RULE%", "").replace("%STEP%", ""))
        self.assertTrue(any("'members' takes 1 argument(s), got 3" in x.message for x in d))

    def test_model_hash_ignores_layout(self):
        a = spec_of()
        b, _ = load("# comment\n\n" + MINIMAL.replace("%RULE%", "").replace("%STEP%", "").replace("members 3", "members   3"))
        self.assertEqual(a.model_hash(), b.model_hash())
        self.assertNotEqual(a.source_sha256, b.source_sha256)


class InvariantTests(unittest.TestCase):
    def test_minimal_is_consistent(self):
        self.assertFalse(has_errors(chk.check(spec_of())))

    def test_acme_is_consistent_and_clean(self):
        sp, d = load_file(ACME)
        d += chk.check(sp)
        self.assertEqual([x.render() for x in d if x.level in ("error", "warning")], [])

    def test_broken_reports_every_planted_defect(self):
        sp, d = load_file(BROKEN)
        d += chk.check(sp)
        self.assertTrue({"I2", "I3", "I4", "I5", "I6", "I7", "I8", "I10"} <= codes(d))

    def test_i3_non_monotone_rule_found(self):
        sp = spec_of(rule="when severity >= 2 and not repeated => warn")
        # severity 2 + repeated loses the warning only if no other rule gives it; base rule does, so still monotone
        self.assertNotIn("I3", codes(chk.check(sp)))
        sp = spec_of(rule="when severity >= 1 and not repeated => warn")
        d = chk.check(sp)
        self.assertIn("I3", codes(d))
        w = next(x for x in d if x.code == "I3").witness
        self.assertEqual(w["lesser"]["repeated"], False)
        self.assertEqual(w["greater"]["repeated"], True)

    def test_i3_info_for_semantic_only_monotonicity(self):
        sp = spec_of(rule="when severity >= 2 and not repeated => warn")
        self.assertIn("I3", codes(chk.check(sp), "info"))

    def test_i8_conflict_names_the_clauses(self):
        sp = spec_of(step='step dec "Decided" { not_before 5d after ack ; within 4d of received }')
        d = [x for x in chk.check(sp) if x.code == "I8"]
        self.assertEqual(len(d), 1)
        self.assertIn("not before 5 days after ack", d[0].message)
        self.assertIn("within 4 days of received", d[0].message)

    def test_i8_bounds(self):
        sp = spec_of(step='step dec "Decided" { after ack ; within 10d of received }\n'
                          'step tell "Told" { within 2d of dec }')
        res = chk.solve_timing(sp.processes[0])
        self.assertTrue(res.feasible)
        self.assertEqual(res.upper["tell"], 12)
        self.assertEqual(res.upper["ack"], 2)

    def test_i8_unbounded_step_warns(self):
        sp = spec_of(step='step dec "Decided" { after ack }')
        self.assertIn("I8", codes(chk.check(sp), "warning"))

    def test_prescription_is_order_independent(self):
        a = spec_of(rule="when repeated => warn")
        src = MINIMAL.replace("when severity >= 2 => warn\n  %RULE%", "when repeated => warn\n  when severity >= 2 => warn")
        b, _ = load(src.replace("%STEP%", ""))
        for (s, f) in a.incidents():
            self.assertEqual(a.prescribe(s, f)[0], b.prescribe(s, f)[0])


JURIS = """
coco 0.1
project j "J" { version "1" ; effective 2026-01-01 }
severity 1..2
factor warned "w"
factor kicked "k" implies warned
role r1 "R1"
role r2 "R2"
fact at_event "event"
body team "Team" { members 3 ; quorum 2 ; drawn_from [r1] }
body panel "Panel" { members 3 ; quorum 2 ; drawn_from [r2] }
body event "Event staff" { members 3 ; quorum 2 ; drawn_from [r1] }
body ext "External" { external }
scope on online covered "o"
scope rep representation covered "r"
behavior kind encouraged "k"
behavior rude restricted "Rudeness"
tier warn rank 0 "Warning" { repair "x" }
tier kick rank 1 "Kick" { repair "x" }
tier ban rank 2 "Ban" { repair "x" }
prescribe {
  base warn
  decided_by handler
  when warned => kick
  when kicked => ban
}
%JURIS%
appeal from team to panel within 14d
appeal from event to team within 14d
appeal from panel to team within 14d
process r "R" {
  owner team
  step received "Received"
  step ack "Ack" { within 24h of received per "Guide" ; within 2d of received per "Manual" }
}
channel mail "Mail" { handled_by team ; process r ; confidential }
%EXTRA%
"""
GOOD_JURIS = """jurisdiction {
  route when involves team and involves panel => ext
  route when involves team => panel
  route when at_event and not involves event => event
  default team
}"""


def juris(j=GOOD_JURIS, extra=""):
    sp, d = load(JURIS.replace("%JURIS%", j).replace("%EXTRA%", extra))
    assert sp is not None and not has_errors(d), [x.render() for x in d]
    return sp, chk.check(sp)


class ExtensionTests(unittest.TestCase):
    """Language features added to cover real-world codes of conduct."""

    def test_factor_implications_restrict_incidents(self):
        sp, _ = juris()
        self.assertNotIn({"warned": False, "kicked": True}, list(sp.valuations()))
        self.assertEqual(len(list(sp.incidents())), 2 * 3)

    def test_monotonicity_uses_all_pairs_with_implications(self):
        # 'kicked and not warned' is impossible, so this rule cannot cause a violation...
        sp, d = juris(extra="")
        self.assertNotIn("I3", codes(d))
        # ...but a rule that loses its force when the worse 'kicked' holds is caught
        src = JURIS.replace("%JURIS%", GOOD_JURIS).replace("%EXTRA%", "").replace(
            "when kicked => ban", "when warned and not kicked => ban")
        sp2, d2 = load(src)
        self.assertIn("I3", codes(chk.check(sp2)))

    def test_jurisdiction_is_total_and_conflict_free(self):
        sp, d = juris()
        self.assertNotIn("I12", codes(d))
        self.assertEqual(sp.route({"at_event": True, "involves:team": False, "involves:panel": False,
                                   "involves:event": False, "involves:ext": False})[0], "event")

    def test_judge_in_own_case_detected(self):
        _, d = juris(GOOD_JURIS.replace("route when involves team => panel\n", ""))
        msgs = [x.message for x in d if x.code == "I12" and x.level == "error"]
        self.assertTrue(any("routed to 'team', which is involved" in m for m in msgs), msgs)

    def test_missing_default_detected(self):
        _, d = juris(GOOD_JURIS.replace("  default team\n", ""))
        self.assertTrue(any("no handling body" in x.message for x in d if x.code == "I12"))

    def test_dead_route_warning(self):
        _, d = juris(GOOD_JURIS.replace("default team", "route when at_event and not involves event => panel\n  default team"))
        self.assertTrue(any("never applies" in x.message for x in d if x.code == "I12"))

    def test_external_bodies_resolve_their_own_conflicts(self):
        _, d = juris(GOOD_JURIS.replace("default team", "route when at_event => ext\n  default team"))
        self.assertFalse(any("'ext'" in x.message for x in d if x.code == "I12" and x.level == "error"))

    def test_judge_in_own_case_without_jurisdiction_block(self):
        # No jurisdiction block: the deciding body hears every case, including
        # one about itself.  The check applies anyway; waiving it is a recorded gap.
        src = MINIMAL.replace("%RULE%", "").replace("%STEP%", "").replace(
            "jurisdiction { route when involves team => med ; default team }\n", "")
        sp, d = load(src)
        msgs = [x.message for x in chk.check(sp) if x.code == "I12" and x.level == "error"]
        self.assertTrue(any("no 'jurisdiction' block" in m and "'team'" in m for m in msgs), msgs)
        sp2, _ = load(src + 'waive I12 for team "documented gap"\n')
        d2 = chk.check(sp2)
        self.assertFalse(has_errors(d2), [x.render() for x in d2])
        self.assertTrue(any(x.code == "I12" and x.level == "waived" for x in d2))
        # an external deciding body resolves its own conflicts
        sp3, _ = load(src.replace("decided_by team", "decided_by med"))
        self.assertFalse(any(x.code == "I12" for x in chk.check(sp3)))

    def test_decider_dependent_appeals(self):
        sp, d = juris()
        self.assertEqual(sp.appeal_of(sp.tier("ban"), "event")[0], "team")
        self.assertNotIn("I4", codes(d))
        _, d2 = juris(extra="")
        src = JURIS.replace("%JURIS%", GOOD_JURIS).replace("%EXTRA%", "").replace(
            "appeal from panel to team within 14d", "appeal from panel to panel within 14d")
        sp3, _ = load(src)
        self.assertTrue(any("deciding body 'panel' itself" in x.message for x in chk.check(sp3)))

    def test_sources_disagreeing_on_a_deadline(self):
        _, d = juris()
        w = [x for x in d if x.code == "I8" and x.level == "warning"]
        self.assertTrue(any("24 hours per Guide; 2 days per Manual" in x.message for x in w), [x.message for x in w])

    def test_hours(self):
        sp, _ = juris()
        self.assertEqual(chk.solve_timing(sp.processes[0]).upper["ack"], 1)
        _, d = load(JURIS.replace("%JURIS%", GOOD_JURIS).replace("%EXTRA%", "").replace("24h", "36h"))
        self.assertTrue(any("multiples of 24h" in x.message for x in d))

    def test_waivers(self):
        _, d = juris(GOOD_JURIS.replace("route when involves team => panel\n", ""),
                     extra='waive I12 for team "documented gap"\nwaive G5 "no reports"\nwaive I9 for mail "unused"')
        self.assertFalse(has_errors(d))
        self.assertTrue(any(x.code == "I12" and x.level == "waived" and x.waiver == "documented gap" for x in d))
        self.assertTrue(any(x.code == "W" and "matches no diagnostic" in x.message for x in d))

    def test_contradictions_cannot_be_waived(self):
        _, d = load(JURIS.replace("%JURIS%", GOOD_JURIS).replace("%EXTRA%", 'waive I3 "nope"'))
        self.assertTrue(any("'I3' cannot be waived" in x.message for x in d))

    def test_capture_resistance(self):
        _, d = juris(extra="")
        self.assertNotIn("I11", codes(d))
        src = JURIS.replace("%JURIS%", GOOD_JURIS).replace("%EXTRA%", "").replace(
            'body team "Team" { members 3 ; quorum 2 ;', 'body team "Team" { members 3 ; quorum 2 ; max_per_employer 2 ;')
        sp, _ = load(src)
        self.assertIn("I11", codes(chk.check(sp)))


INDUSTRY = os.path.join(ROOT, "examples", "industry")


class IndustryModelTests(unittest.TestCase):
    """Every model of a real-world code of conduct is consistent once its
    documented gaps are waived, and the checker reproduces the findings."""

    def diags(self, name):
        sp, d = load_file(os.path.join(INDUSTRY, name + ".coco"))
        self.assertIsNotNone(sp, d)
        return sp, d + chk.check(sp)

    def test_all_consistent_and_buildable(self):
        names = sorted(f[:-5] for f in os.listdir(INDUSTRY) if f.endswith(".coco"))
        self.assertGreaterEqual(len(names), 7)
        for n in names:
            sp, d = self.diags(n)
            self.assertFalse(has_errors(d), (n, [x.render() for x in d if x.level == "error"]))
            self.assertFalse(any(x.code == "W" for x in d), n)  # no stale waivers
            files = build(sp, akn=True)
            self.assertIn("Unofficial formal model", files["CODE_OF_CONDUCT.md"], n)

    def test_django_documents_disagree_on_acknowledgement(self):
        _, d = self.diags("django")
        self.assertTrue(any("1 day per Working Group Manual; 7 days per Reporting Guide" in x.message for x in d))

    def test_rust_ban_complaints_return_to_the_deciders(self):
        _, d = self.diags("rust")
        self.assertTrue(any(x.level == "waived" and "deciding body 'mods' itself" in x.message for x in d))

    def test_cncf_states_no_mapping_from_incidents_to_remedies(self):
        _, d = self.diags("cncf")
        self.assertEqual({x.subject for x in d if x.code == "I10" and "unreachable" in x.message},
                         {"leadership", "suspension", "ban"})

    def test_known_gaps_are_published(self):
        sp, _ = self.diags("kubernetes")
        manual = build(sp)["WORKING_GROUP_MANUAL.md"]
        self.assertIn("## <a id=\"known-gaps\"></a>Known Gaps", manual)
        self.assertIn("No appeal or review of committee decisions is stated.", manual)
        self.assertNotIn("No appeal is ever heard by the body that made the decision", manual)


PARENT = """
coco 0.1
project fed "Foundation" { version "1" }
severity 1..2
role r "R"
fact project_team "in one project with its own team"
fact multi "multi-project"
fact legal "legal risk"
body committee "Committee" { members 5 ; quorum 3 ; drawn_from [r] }
body project "Project responders" { members 3 ; quorum 2 ; drawn_from [r] }
body legal_team "Legal" { external }
scope on online covered "o"
scope rep representation covered "r"
behavior kind encouraged "k"
behavior rude restricted "Rudeness"
tier warn rank 0 "Warning" { repair "x" }
tier ban rank 1 "Ban" { repair "x" }
prescribe { base warn ; decided_by handler }
jurisdiction {
  route when legal => legal_team
  route when project_team and not multi and not involves project => project
  default committee
}
appeal from project to committee within 30d
process r "R" { owner committee ; step a "A" ; step b "B" { within 3d of a } }
channel m "M" { handled_by committee ; process r ; confidential }
"""

CHILD = """
coco 0.1
project child "Child" { version "1" }
severity 1..2
role r "R"
fact multi "multi-project"
body team "Team" { members 3 ; quorum 2 ; drawn_from [r] }
body fed_committee "Foundation committee" { external }
%EXTRA_BODY%
scope on online covered "o"
scope rep representation covered "r"
behavior kind encouraged "k"
behavior rude restricted "Rudeness"
tier warn rank 0 "Warning" { repair "x" }
tier ban rank 1 "Ban" { repair "x" ; %APPEAL% }
prescribe { base warn ; decided_by handler }
jurisdiction {
%ROUTES%
  default team
}
process r "R" { owner team ; step a "A" ; step b "B" { within 3d of a } }
channel m "M" { handled_by team ; process r ; confidential }
federation fed "parent.coco" {
  as project
  map team => project
  map fed_committee => committee
  map multi => multi
  assume project_team
  %ASSUME%
}
"""


class CompositionTests(unittest.TestCase):
    def compose(self, routes="  route when multi => fed_committee\n  route when involves team => fed_committee",
                appeal="appeal fed_committee within 30d", assume="assume not legal", extra_body=""):
        from cococ.compose import compose
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "parent.coco"), "w", encoding="utf-8") as f:
                f.write(PARENT)
            src = (CHILD.replace("%ROUTES%", routes).replace("%APPEAL%", appeal)
                   .replace("%ASSUME%", assume).replace("%EXTRA_BODY%", extra_body))
            child_path = os.path.join(tmp, "child.coco")
            with open(child_path, "w", encoding="utf-8") as f:
                f.write(src)
            sp, d = load_file(child_path)
            self.assertFalse(has_errors(d), [x.render() for x in d])
            (r,) = compose(sp, child_path)
            return r

    def kinds(self, r):
        return sorted((d.code, d.witness["kind"] if d.witness else None) for d in r.diags)

    def test_agreeing_specs(self):
        r = self.compose()
        self.assertEqual(r.diags, [])
        self.assertEqual(r.agree + r.forward, r.cases)

    @unittest.skipUnless(os.path.exists(shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")),
                         "lean not installed")
    def test_agreeing_specs_certificate(self):
        from cococ.compose import compose
        from cococ.compose_lean import emit_composition
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "parent.coco"), "w", encoding="utf-8") as f:
                f.write(PARENT)
            src = (CHILD.replace("%ROUTES%", "  route when multi => fed_committee\n  route when involves team => fed_committee")
                   .replace("%APPEAL%", "appeal fed_committee within 30d").replace("%ASSUME%", "assume not legal")
                   .replace("%EXTRA_BODY%", ""))
            cp = os.path.join(tmp, "child.coco")
            with open(cp, "w", encoding="utf-8") as f:
                f.write(src)
            sp, _ = load_file(cp)
            (r,) = compose(sp, cp)
            cert = emit_composition(sp, "child.coco", r)
            self.assertIn("def findings : List Sig := []", cert)   # full agreement is certified as such
            lf = os.path.join(tmp, "c.lean")
            with open(lf, "w", encoding="utf-8") as f:
                f.write(cert)
            p = subprocess.run([shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean"), lf],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_silent_child_is_a_gap(self):
        r = self.compose(assume="")   # 'legal' becomes a free parent fact the child never mentions
        self.assertEqual(self.kinds(r), [("F2", "silent")])
        self.assertIn("fed.legal", r.diags[0].witness["case"])

    def test_explicit_keep_is_a_conflict(self):
        r = self.compose(routes="  route when involves team => fed_committee\n  route when multi => team")
        self.assertEqual(self.kinds(r), [("F1", "keeps")])

    def test_bounce_is_a_conflict(self):
        r = self.compose(routes="  route when multi => fed_committee\n  route when involves team => fed_committee\n"
                                "  route when not multi => fed_committee")
        self.assertIn(("F1", "bounce"), self.kinds(r))

    def test_leaving_the_federation_is_a_conflict(self):
        r = self.compose(routes="  route when multi => fed_committee\n  route when involves team => mediator",
                         extra_body='body mediator "Mediator" { external }')
        self.assertEqual(self.kinds(r), [("F1", "leaves")])

    def test_missing_appeal_right(self):
        r = self.compose(appeal="appeal none")
        self.assertEqual([d.code for d in r.diags], ["F3"])

    def test_kubernetes_within_cncf(self):
        from cococ.compose import compose
        path = os.path.join(ROOT, "examples", "industry", "kubernetes.coco")
        sp, _ = load_file(path)
        (r,) = compose(sp, path)
        errs = [d for d in r.diags if d.level == "error"]
        self.assertEqual(len(errs), 1)
        self.assertIn("'mediator'", errs[0].message)          # all-recused: mediator vs CNCF committee
        gaps = " ".join(d.message for d in r.diags if d.level == "warning")
        self.assertIn("cncf.legal_risk", gaps)
        self.assertIn("cncf.other_lf", gaps)
        self.assertTrue(any(d.code == "F3" for d in r.diags))
        self.assertEqual(r.cases, 4096)


TOP = """
coco 0.1
project top "Top" { version "1" }
severity 1..2
role r "R"
fact at_event "at an event"
body staff "Staff" { members 3 ; quorum 2 ; drawn_from [r] }
body mid_body "Mid foundation" { members 3 ; quorum 2 ; drawn_from [r] }
scope on online covered "o"
behavior rude restricted "Rudeness"
tier warn rank 0 "Warning"
prescribe { base warn ; decided_by staff }
jurisdiction {
  route when at_event => staff
  %TOPROUTE%
}
%TOPFED%
"""

MID_FED = """
federation top "top.coco" {
  as %AS%
  %MAP%
}
"""


class ChainTests(unittest.TestCase):
    """leaf (child.coco) -> mid (parent.coco) -> top (top.coco)."""

    def chain(self, as_="none", map_="map legal_team => staff", toproute="", topfed=""):
        from cococ.compose import compose_all
        with tempfile.TemporaryDirectory() as tmp:
            files = {
                "top.coco": TOP.replace("%TOPROUTE%", toproute).replace("%TOPFED%", topfed),
                "parent.coco": PARENT + MID_FED.replace("%AS%", as_).replace("%MAP%", map_),
                "child.coco": (CHILD.replace("%ROUTES%", "  route when multi => fed_committee\n"
                                                         "  route when involves team => fed_committee")
                               .replace("%APPEAL%", "appeal fed_committee within 30d").replace("%ASSUME%", "")
                               .replace("%EXTRA_BODY%", "")),
            }
            for n, s in files.items():
                with open(os.path.join(tmp, n), "w", encoding="utf-8") as f:
                    f.write(s)
            cp = os.path.join(tmp, "child.coco")
            sp, d = load_file(cp)
            self.assertFalse(has_errors(d), [x.render() for x in d])
            edges, chains, diags = compose_all(sp, cp)
            self._tmp_specs = files
            return edges, chains, diags

    def test_chain_unaccepted(self):
        edges, (cr,), diags = self.chain()
        self.assertEqual(diags, [])
        self.assertEqual(len(edges), 2)            # child->parent and parent->top, both checked pairwise
        self.assertEqual(cr.cases, 2 ** len(cr.joint_vars))
        kinds = {f.kind for f in cr.findings}
        self.assertEqual(kinds, {"unaccepted"})
        f = cr.findings[0]
        self.assertEqual([(l, b) for l, b, _ in f.path], [(0, "fed_committee"), (1, "legal_team"), (2, "staff")])
        self.assertIn("parent.legal", f.witness)
        self.assertTrue(cr.resolved)               # other cases resolve (at the child, the parent, or top)
        self.assertTrue(any(d.code == "C2" for d in cr.diags))
        # the parent->top edge reports the same gap from the parent's side
        self.assertTrue(any(d.code == "F4" for e in edges for d in e.diags))

    def test_chain_bounce(self):
        _, (cr,), _ = self.chain(as_="mid_body", toproute="route when not at_event => mid_body")
        self.assertIn("bounce", {f.kind for f in cr.findings})
        self.assertTrue(any(d.code == "C1" and d.level == "error" for d in cr.diags))

    def test_chain_escapes(self):
        _, (cr,), _ = self.chain(map_="")
        self.assertEqual({f.kind for f in cr.findings}, {"escapes"})
        self.assertTrue(any(d.code == "C3" for d in cr.diags))

    def test_federation_cycle(self):
        _, chains, diags = self.chain(topfed='federation back "parent.coco" { as none }')
        self.assertTrue(any("federation cycle" in d.message for d in diags), [d.message for d in diags])

    def test_as_none_projects_nothing(self):
        edges, _, _ = self.chain()
        mid_top = next(e for e in edges if e.federation == "top")
        self.assertIsNone(mid_top.binding.as_body)
        self.assertFalse(any(d.code == "F1" and "bounce" in d.message for d in mid_top.diags))

    @unittest.skipUnless(os.path.exists(shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")),
                         "lean not installed")
    def test_chain_certificate(self):
        from cococ.compose_lean import emit_chain
        _, (cr,), _ = self.chain()
        cert = emit_chain(cr)
        self.assertIn("theorem chain_complete", cert)
        with tempfile.TemporaryDirectory() as tmp:
            lf = os.path.join(tmp, "chain.lean")
            with open(lf, "w", encoding="utf-8") as f:
                f.write(cert)
            p = subprocess.run([shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean"), lf],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)


AI_SPEC = """
coco 0.1
project p "P" { version "1" }
severity 1..2
factor repeated "again"
factor ai_assisted neutral "made with an AI tool"
role mod "Moderator"
role ext "External"
body team "Team" { members 3 ; quorum 2 ; drawn_from [mod] }
body panel "Panel" { members 3 ; quorum 2 ; drawn_from [ext] }
scope on online covered "online"
scope rep representation covered "representing"
behavior kind encouraged "Be kind."
behavior rude restricted severity 1 "Rudeness"
behavior unreviewed restricted severity 1 tags [ai] "Unreviewed AI output"
actor person "Person" accountable
actor agent "Agent" { answerable operator }
actor operator "Operator" { answerable person }
tier note rank 0 "Note" { appeal none ; repair "say sorry" }
tier warn rank 1 "Warning" { appeal panel within 14d ; repair "apologize" ; agent_action "pause the bot" }
prescribe {
  base note
  decided_by team
  when severity >= 2 => warn
  when repeated => warn
  %RULE%
}
process r "Report" { owner team ; step received "Received" ; step ack "Ack" { within 2d of received } }
channel mail "Mail" { handled_by team ; process r ; confidential }
body med "Mediator" { external }
jurisdiction { route when involves team => med ; default team }
%EXTRA%
"""


def ai_spec(rule="", extra="", replace=None):
    src = AI_SPEC.replace("%RULE%", rule).replace("%EXTRA%", extra)
    for a, b in (replace or []):
        src = src.replace(a, b)
    return load(src)


class AgentTests(unittest.TestCase):
    """Automated agents and AI tools: accountability (I13), non-exculpation
    (I14), agent responses (I15) and the G9 lint."""

    def check(self, **kw):
        sp, d = ai_spec(**kw)
        self.assertIsNotNone(sp, d)
        return sp, d + (chk.check(sp) if not has_errors(d) else [])

    def test_well_formed_spec_is_consistent(self):
        sp, d = self.check()
        self.assertFalse(has_errors(d), [x.render() for x in d])
        self.assertEqual(sp.accountable_for("agent"), "person")

    def test_ai_use_as_excuse_is_rejected(self):
        # a rule that lets AI use *lower* the response: repeated AI-assisted incidents escape the warning
        sp, d = self.check(replace=[("when repeated => warn", "when repeated and not ai_assisted => warn")])
        i14 = [x for x in d if x.code == "I14"]
        self.assertEqual(len(i14), 1)
        self.assertEqual(i14[0].witness["without"], "warn")
        self.assertEqual(i14[0].witness["with"], "note")

    def test_ai_use_as_aggravation_is_rejected_too(self):
        _, d = self.check(rule="when ai_assisted => warn")
        self.assertIn("I14", codes(d))

    def test_neutrality_cannot_be_waived(self):
        _, d = ai_spec(rule="when ai_assisted => warn", extra='waive I14 "no"')
        self.assertTrue(any("'I14' cannot be waived" in x.message for x in d))

    def test_accountability_dead_end(self):
        _, d = self.check(replace=[("actor operator \"Operator\" { answerable person }", "actor operator \"Operator\"")])
        self.assertTrue(any(x.code == "I13" and x.subject == "agent" for x in d))

    def test_accountability_cycle_is_a_contradiction(self):
        _, d = self.check(replace=[("{ answerable person }", "{ answerable agent }")])
        self.assertTrue(any(x.code == "I6" and "answerability cycle" in x.message for x in d))

    def test_responses_must_say_what_happens_to_an_agent(self):
        _, d = self.check(replace=[(' ; agent_action "pause the bot"', "")])
        self.assertTrue(any(x.code == "I15" and x.subject == "warn" for x in d))

    def test_g9_when_ai_is_not_addressed(self):
        _, d = self.check(replace=[("tags [ai] ", ""), ('actor agent "Agent" { answerable operator }', ""),
                                   ('actor operator "Operator" { answerable person }', "")])
        self.assertIn("G9", codes(d, "warning"))

    def test_neutral_factor_cannot_take_part_in_implications(self):
        _, d = ai_spec(replace=[('factor repeated "again"', 'factor repeated "again" implies ai_assisted')])
        self.assertTrue(any("cannot imply the neutral factor" in x.message for x in d))

    def test_documents_state_it(self):
        sp, _ = load_file(ACME)
        f = build(sp)
        self.assertIn("Automated Agents and AI Tools", f["CODE_OF_CONDUCT.md"])
        self.assertIn("neither an excuse nor an extra penalty", f["CODE_OF_CONDUCT.md"])
        self.assertIn("**Automated agents.** The agent's account is blocked", f["ENFORCEMENT.md"])

    @unittest.skipUnless(os.path.exists(shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")),
                         "lean not installed")
    def test_lean_certifies_and_rejects_tampering(self):
        import re
        from cococ.lean import emit
        lean = shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")
        sp, _ = ai_spec()
        cert = emit(sp)
        self.assertIn("theorem I14_neutral_ai_assisted", cert)
        self.assertIn("theorem I13_accountable", cert)

        def run(text):
            with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as fh:
                fh.write(text)
            try:
                return subprocess.run([lean, fh.name], capture_output=True, text=True, timeout=600).returncode
            finally:
                os.unlink(fh.name)

        self.assertEqual(run(cert), 0)
        # tamper 1: the restated ladder lets AI use lower the response (f_1 = ai_assisted)
        excuse = re.sub(r"\(bif (f_0) then 1 else 0\)", r"(bif (f_0 && !f_1) then 1 else 0)", cert, count=1)
        self.assertNotEqual(excuse, cert)
        self.assertNotEqual(run(excuse), 0)
        # tamper 2: the agent answers to itself (no accountable actor)
        selfish = cert.replace("| .«agent» => some .«operator»", "| .«agent» => some .«agent»", 1)
        self.assertNotEqual(selfish, cert)
        self.assertNotEqual(run(selfish), 0)


class RenderTests(unittest.TestCase):
    def test_build_is_deterministic_and_verifiable(self):
        sp, _ = load_file(ACME)
        f1, f2 = build(sp), build(sp)
        self.assertEqual(f1, f2)
        self.assertIn("CODE_OF_CONDUCT.md", f1)
        with tempfile.TemporaryDirectory() as tmp:
            for n, b in f1.items():
                with open(os.path.join(tmp, n), "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(b)
            env = {**os.environ, "PYTHONPATH": ROOT}
            ok = subprocess.run([sys.executable, "-m", "cococ", "verify", ACME, tmp], capture_output=True, env=env)
            self.assertEqual(ok.returncode, 0, ok.stdout)
            with open(os.path.join(tmp, "REPORTING.md"), "a", encoding="utf-8") as fh:
                fh.write("\nhand edit\n")
            bad = subprocess.run([sys.executable, "-m", "cococ", "verify", ACME, tmp], capture_output=True, env=env)
            self.assertEqual(bad.returncode, 1)
            self.assertIn(b"DRIFTED  REPORTING.md", bad.stdout)

    def test_first_response_is_stated_per_channel(self):
        sp, _ = load_file(os.path.join(ROOT, "conduct", "coconauthor.coco"))
        code = build(sp)["CODE_OF_CONDUCT.md"]
        # email: 2 business days can span 4 calendar days; event desk: 24 hours
        self.assertIn("conduct@coconauthor.example (first response within 4 days).", code)
        self.assertIn("events@coconauthor.example (first response within 1 day).", code)
        self.assertIn("(first response within 4 days; anonymous reports accepted)", code)

    def test_decision_table_omits_neutral_factors_and_transposes(self):
        sp, _ = load_file(os.path.join(ROOT, "conduct", "coconauthor.coco"))
        enf = build(sp)["ENFORCEMENT.md"]
        self.assertIn("| Circumstances | Severity 1 | Severity 2 | Severity 3 | Severity 4 |", enf)
        self.assertIn("*ai assisted* is left out, because it never changes the response", enf)
        table = enf.split("| Circumstances |", 1)[1].split("\n\n", 1)[0]
        self.assertNotIn("ai assisted", table)
        self.assertEqual(table.count("\n| "), 12)   # 3 x 2 x 2 consistent combinations, ai_assisted excluded

    def test_project_code_of_conduct_is_clean_on_the_strictest_profile(self):
        sp, d = load_file(os.path.join(ROOT, "conduct", "coconauthor.coco"))
        self.assertEqual(sp.project.profile, "gold")
        d += chk.check(sp)
        self.assertEqual([x.render() for x in d if x.level in ("error", "warning", "waived")], [])

    def test_documents_agree_on_deadlines(self):
        sp, _ = load_file(ACME)
        f = build(sp)
        # the 28-day decision deadline appears in every document that states it
        self.assertIn("| Decision taken | Conduct Working Group | day 28 |", f["REPORTING.md"])
        self.assertIn("*Decision taken* no later than day 28", f["WORKING_GROUP_MANUAL.md"])
        self.assertIn("| Decision taken by day 28 |", f["TRANSPARENCY_REPORT_TEMPLATE.md"])


SCHEMA = os.path.join(ROOT, "schemas", "akomantoso30.xsd")
try:
    import lxml  # noqa: F401
    HAVE_VALIDATOR = os.path.exists(SCHEMA)
except ImportError:
    HAVE_VALIDATOR = os.path.exists(SCHEMA) and shutil.which("xmllint") is not None


class AknTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from cococ.akn import emit
        from cococ.render import documents
        cls.sp, _ = load_file(ACME)
        cls.docs = documents(cls.sp)
        cls.xml = emit(cls.sp, cls.docs)

    @unittest.skipUnless(HAVE_VALIDATOR, "no AKN schema validator")
    def test_valid_against_oasis_schema(self):
        from cococ.akn import validate
        self.assertEqual(validate(self.xml), [])

    @unittest.skipUnless(HAVE_VALIDATOR, "no AKN schema validator")
    def test_validator_rejects_broken_xml(self):
        from cococ.akn import validate
        bad = self.xml.replace('<FRBRcountry value="xx" />', "", 1)
        self.assertNotEqual(bad, self.xml)
        self.assertNotEqual(validate(bad), [])

    def test_references_and_links_resolve(self):
        from cococ.akn import integrity
        self.assertEqual(integrity(self.xml), [])
        self.assertNotEqual(integrity(self.xml.replace('refersTo="#org_cwg"', 'refersTo="#org_nobody"', 1)), [])

    def test_same_text_as_markdown(self):
        """Every paragraph, list item and table cell of the IR appears verbatim in the AKN text."""
        import re
        import xml.etree.ElementTree as ET
        from cococ.docir import plain
        norm = lambda s: " ".join(s.split())

        def visible(s):
            s = plain(s)
            s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
            return norm(s.replace("**", "").replace("`", "").replace("*", ""))

        root = ET.fromstring(self.xml.split("\n", 2)[2])
        akn_text = norm("".join(root.itertext()))
        texts = []

        def walk(secs):
            for s in secs:
                texts.append(s.heading)
                for b in s.blocks:
                    texts.extend(re.split(r"\n\s*\n", b.text) if b.text else [])
                    texts.extend(i.text for i in b.items)
                    texts.extend(b.head)
                    for r in b.rows:
                        texts.extend(r)
                walk(s.subs)
        for d in self.docs:
            walk(d.sections)
        missing = [t for t in texts if visible(t) and visible(t) not in akn_text]
        self.assertEqual(missing, [])

    def test_semantic_markup(self):
        self.assertIn('<quantity refersTo="#qty_deadline" normalized="P28D">day 28</quantity>', self.xml)
        self.assertIn('<organization refersTo="#org_cwg">Conduct Working Group</organization>', self.xml)
        self.assertIn('<coco:rule tier="ban" positive="true">(severity &gt;= 4 and threat)</coco:rule>', self.xml)

    def test_deterministic(self):
        from cococ.akn import emit
        self.assertEqual(emit(self.sp, self.docs), self.xml)

    def test_requires_effective_date(self):
        from cococ.akn import AknError, emit
        from cococ.render import documents
        sp = spec_of()
        with self.assertRaises(AknError):
            emit(sp, documents(sp))

    def test_verify_covers_akn(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "PYTHONPATH": ROOT}
            r = subprocess.run([sys.executable, "-m", "cococ", "build", ACME, "-o", tmp, "--akn"], capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(tmp, "akn.xml"), "a", encoding="utf-8") as fh:
                fh.write("<!-- edit -->\n")
            r = subprocess.run([sys.executable, "-m", "cococ", "verify", ACME, tmp], capture_output=True, env=env)
            self.assertEqual(r.returncode, 1)
            self.assertIn(b"DRIFTED  akn.xml", r.stdout)


try:
    import z3  # noqa: F401
    HAVE_Z3 = True
except ImportError:
    HAVE_Z3 = False


@unittest.skipUnless(HAVE_Z3, "z3-solver not installed")
class SmtTests(unittest.TestCase):
    def test_agrees_on_examples(self):
        from cococ import smt
        for path, expect in ((ACME, set()), (BROKEN, {"I2", "I3", "I8"})):
            sp, _ = load_file(path)
            ref = codes(chk.check(sp)) & {"I2", "I3", "I8"}
            got = codes(smt.cross_check(sp))
            self.assertEqual(ref, expect)
            self.assertEqual(got, expect)


LEAN = shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")


@unittest.skipUnless(os.path.exists(LEAN), "lean not installed")
class LeanTests(unittest.TestCase):
    def run_lean(self, text):
        with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False, encoding="utf-8") as fh:
            fh.write(text)
        try:
            return subprocess.run([LEAN, fh.name], capture_output=True, text=True, timeout=600)
        finally:
            os.unlink(fh.name)

    def test_certificate_checks(self):
        from cococ.lean import emit
        sp, _ = load_file(ACME)
        r = self.run_lean(emit(sp))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_industry_certificate_with_jurisdiction_checks(self):
        from cococ.lean import emit
        sp, _ = load_file(os.path.join(ROOT, "examples", "industry", "rust.coco"))
        cert = emit(sp)
        self.assertIn("theorem I12_not_judge_in_own_case_mods", cert)
        r = self.run_lean(cert)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def composition_cert(self):
        from cococ.compose import compose
        from cococ.compose_lean import emit_composition
        path = os.path.join(ROOT, "examples", "industry", "kubernetes.coco")
        sp, _ = load_file(path)
        (r,) = compose(sp, path)
        return emit_composition(sp, "kubernetes.coco", r)

    def test_composition_certificate_checks(self):
        cert = self.composition_cert()
        self.assertIn("theorem composition_complete", cert)
        self.assertEqual(cert.count("_occurs :"), 6)   # one per (finding, parent body, parent rule)
        r = self.run_lean(cert)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_composition_certificate_rejects_a_hidden_finding(self):
        import re
        cert = self.composition_cert()
        m = re.search(r"def findings : List Sig := \[\n  (.*?),\n", cert)
        hidden = cert.replace(m.group(1) + ",\n  ", "", 1)      # drop one reported disagreement
        self.assertNotEqual(hidden, cert)
        r = self.run_lean(hidden)
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        self.assertIn("findings.contains", out)    # it is the completeness claim that fails...
        self.assertIn("is false", out)      # ...because decide finds the unreported case

    def chain_cert(self):
        from cococ.compose import compose_all
        from cococ.compose_lean import emit_chain
        path = os.path.join(ROOT, "examples", "industry", "kubernetes.coco")
        sp, _ = load_file(path)
        _, (cr,), _ = compose_all(sp, path)
        return cr, emit_chain(cr)

    def test_industry_chain_certificate(self):
        cr, cert = self.chain_cert()
        self.assertEqual([s.project.id for s, _ in cr.levels], ["kubernetes", "cncf", "lf"])
        self.assertEqual(cr.cases, 2 ** 14)
        self.assertEqual(sorted(f.kind for f in cr.findings), ["escapes", "unaccepted", "unaccepted", "unaccepted"])
        r = self.run_lean(cert)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_chain_certificate_rejects_a_hidden_finding(self):
        import re
        _, cert = self.chain_cert()
        m = re.search(r"def chainFindings : List \(Outcome × Path\) := \[\n  (.*?),\n", cert)
        hidden = cert.replace(m.group(1) + ",\n  ", "", 1)
        self.assertNotEqual(hidden, cert)
        r = self.run_lean(hidden)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("chainFindings.contains", r.stdout + r.stderr)

    def test_composition_certificate_rejects_a_false_witness(self):
        import re
        cert = self.composition_cert()
        w = re.search(r"theorem finding_1_occurs : signature \(jointC ((?:true|false)(?: (?:true|false))*)\)", cert)
        bogus = cert.replace(w.group(1), " ".join(["false"] * len(w.group(1).split())), 2)  # a case where both agree
        self.assertNotEqual(self.run_lean(bogus).returncode, 0)

    def test_tampered_certificate_is_rejected(self):
        from cococ.lean import emit
        sp = spec_of(step='step dec "Decided" { after ack ; within 10d of received }')
        cert = emit(sp)
        self.assertEqual(self.run_lean(cert).returncode, 0)
        forged = cert.replace("t .«dec» - t .«received» ≤ 10", "t .«dec» - t .«received» ≤ 9")
        self.assertNotEqual(forged, cert)
        self.assertNotEqual(self.run_lean(forged).returncode, 0)


if __name__ == "__main__":
    unittest.main()
