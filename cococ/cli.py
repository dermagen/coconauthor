"""cococ command-line interface.

  cococ check   SPEC [--z3] [--strict] [--json]   decide all invariants
  cococ build   SPEC -o DIR [--lean]              check, then generate the document suite
  cococ lean    SPEC -o FILE [--run]              emit (and optionally run) the Lean certificate
  cococ explain SPEC --severity N [--factor F]... compute a prescription, with the rules that fired
  cococ verify  SPEC DIR                          detect drift between DIR and a fresh build
  cococ compose SPEC [--md FILE]                  check SPEC against the federations it declares
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

from . import __version__
from .check import check
from .diag import Diagnostic, has_errors
from .model import load_file


def _load_checked(path, strict=False, z3=False, quiet=False):
    spec, diags = load_file(path)
    if spec is not None and not has_errors(diags):
        diags += check(spec)
        if z3:
            from . import smt
            zd = smt.cross_check(spec)
            ref = {d.code for d in diags if d.level == "error" and d.code in ("I2", "I3", "I8")}
            got = {d.code for d in zd}
            diags += zd
            if ref != got:
                diags.append(Diagnostic("Z", "error", f"z3 and the reference checker disagree on {sorted(ref ^ got)}"))
            else:
                diags.append(Diagnostic("Z", "info", "z3 cross-check agrees with the reference checker (I2, I3, I8)"))
    if strict:
        for d in diags:
            if d.level == "warning":
                d.level = "error"
    if not quiet:
        for d in diags:
            print(d.render(path), file=sys.stderr)
    return spec, diags


def _summary(diags):
    n = {lvl: sum(d.level == lvl for d in diags) for lvl in ("error", "warning", "info", "waived")}
    s = f"{n['error']} error(s), {n['warning']} warning(s)"
    return s + (f", {n['waived']} documented gap(s) waived" if n["waived"] else "")


def cmd_check(a):
    spec, diags = _load_checked(a.spec, a.strict, a.z3, quiet=a.json)
    if a.json:
        print(json.dumps({"ok": not has_errors(diags), "diagnostics": [d.to_json() for d in diags],
                          "model_sha256": spec.model_hash() if spec else None}, indent=2))
    else:
        status = "INCONSISTENT" if has_errors(diags) else "consistent"
        print(f"{a.spec}: {status} — {_summary(diags)}")
    return 1 if has_errors(diags) else 0


def cmd_build(a):
    from .render import build
    spec, diags = _load_checked(a.spec, a.strict, a.z3)
    if has_errors(diags):
        print(f"{a.spec}: not built — {_summary(diags)}", file=sys.stderr)
        return 1
    os.makedirs(a.out, exist_ok=True)
    try:
        files = build(spec, akn=a.akn)
    except Exception as e:  # AknError
        if type(e).__name__ != "AknError":
            raise
        print(f"{a.spec}: {e}", file=sys.stderr)
        return 1
    if a.lean:
        from .lean import emit
        files["Certificate.lean"] = emit(spec, os.path.basename(a.spec))
    for name, body in files.items():
        with open(os.path.join(a.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
    print(f"{a.spec}: consistent — wrote {len(files)} files to {a.out}")
    return 0


def cmd_lean(a):
    from .lean import emit
    spec, diags = _load_checked(a.spec)
    if has_errors(diags):
        print("refusing to emit a certificate for an inconsistent spec", file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(emit(spec, os.path.basename(a.spec)))
    print(f"wrote {a.out}")
    if a.run:
        lean = shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")
        r = subprocess.run([lean, a.out], capture_output=True, text=True)
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        print("lean: certificate " + ("CHECKED" if r.returncode == 0 else "FAILED"))
        return r.returncode
    return 0


def cmd_akn(a):
    from .akn import AknError, emit, integrity, validate
    from .render import documents
    spec, diags = _load_checked(a.spec)
    if has_errors(diags):
        print("refusing to export an inconsistent spec", file=sys.stderr)
        return 1
    try:
        xml = emit(spec, documents(spec))
    except AknError as e:
        print(f"{a.spec}: {e}", file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(xml)
    print(f"wrote {a.out}")
    if a.validate:
        errs = validate(xml, a.schema) if a.schema else validate(xml)
        for e in errs[:50]:
            print(e, file=sys.stderr)
        print("Akoma Ntoso 3.0 schema: " + ("VALID" if not errs else f"INVALID ({len(errs)} errors)"))
        ref = integrity(xml)
        for e in ref[:50]:
            print(e, file=sys.stderr)
        print("references and links: " + ("all resolve" if not ref else f"{len(ref)} unresolved"))
        return 1 if errs or ref else 0
    return 0


def cmd_compose(a):
    from .compose import compose_all, markdown_report
    spec, diags = _load_checked(a.spec, quiet=True)
    if spec is None or has_errors(diags):
        for d in diags:
            print(d.render(a.spec), file=sys.stderr)
        print(f"{a.spec}: fix the spec's own errors before composing", file=sys.stderr)
        return 1
    if not spec.federations:
        print(f"{a.spec}: declares no 'federation'", file=sys.stderr)
        return 2
    results, chain_results, cdiags = compose_all(spec, a.spec)
    bad = False
    for d in cdiags:
        print(d.render(a.spec))
        bad = True
    for r in results:
        here = os.path.relpath(r.child_path)
        for d in r.diags:
            print(d.render(here))
        errs = sum(d.level == "error" for d in r.diags)
        warns = sum(d.level == "warning" for d in r.diags)
        bad |= errs > 0
        print(f"{here} within {r.federation}: {'DISAGREE' if errs else 'agree'} — {r.cases} joint cases "
              f"({r.agree} agree, {r.forward} forwarded); {errs} conflict(s), {warns} gap(s)")
    for cr in chain_results:
        for d in cr.diags:
            print(d.render(a.spec))
        errs = sum(d.level == "error" for d in cr.diags)
        bad |= errs > 0
        resolved = sum(cr.resolved.values())
        print(f"chain {' -> '.join(cr.names)}: {cr.cases} joint cases, {resolved} resolved; "
              f"{errs} conflict(s), {len(cr.diags) - errs} gap(s)")
    if a.md:
        with open(a.md, "w", encoding="utf-8", newline="\n") as f:
            f.write(markdown_report(spec, results, chain_results))
        print(f"wrote {a.md}")
    if a.lean:
        from .compose_lean import emit_chain, emit_composition
        outs = []
        stem = a.lean[:-5] if a.lean.endswith(".lean") else a.lean
        for i, r in enumerate(results):
            if r.parent is None or not r.cases:
                continue
            out = a.lean if len(results) == 1 and not chain_results else \
                f"{stem}_{r.child.project.id}_{r.federation}.lean"
            outs.append((out, emit_composition(r.child, os.path.basename(r.child_path), r)))
        for cr in chain_results:
            outs.append((f"{stem}_chain_{'_'.join(s.project.id for s, _ in cr.levels)}.lean", emit_chain(cr)))
        for out, text in outs:
            with open(out, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            print(f"wrote {out}")
            if a.run:
                lean = shutil.which("lean") or os.path.expanduser("~/.elan/bin/lean")
                p = subprocess.run([lean, out], capture_output=True, text=True)
                sys.stdout.write(p.stdout)
                sys.stderr.write(p.stderr)
                print(f"lean: {os.path.basename(out)} {'CHECKED' if p.returncode == 0 else 'FAILED'}")
                if p.returncode:
                    return 2
    return 1 if bad else 0


def cmd_explain(a):
    spec, diags = _load_checked(a.spec, quiet=True)
    if spec is None or has_errors([d for d in diags if d.code == "E"]):
        for d in diags:
            print(d.render(a.spec), file=sys.stderr)
        return 1
    unknown = set(a.factor) - set(spec.factor_ids)
    if unknown:
        print(f"unknown factor(s): {', '.join(sorted(unknown))}; known: {', '.join(spec.factor_ids)}", file=sys.stderr)
        return 2
    if not (spec.sev_lo <= a.severity <= spec.sev_hi):
        print(f"severity must be in {spec.sev_lo}..{spec.sev_hi}", file=sys.stderr)
        return 2
    flags = {f: f in a.factor for f in spec.factor_ids}
    rank, fired = spec.prescribe(a.severity, flags)
    t = spec.tier_of_rank(rank)
    print(f"incident: severity {a.severity}; factors: {', '.join(a.factor) or 'none'}")
    print(f"minimum response: {t.title} [{t.id}, rank {rank}]")
    print(f"  base: {spec.prescription.base}")
    for r in fired:
        print(f"  line {r.line}: when {r.cond} => {r.tier}" + ("   <- decisive" if spec.tier(r.tier).rank == rank else ""))
    if t.appeal_body and not t.appeal_none:
        print(f"appeal: {spec.body(t.appeal_body).title}, within {t.appeal_window}")
    return 0


def cmd_verify(a):
    from .render import build
    spec, diags = _load_checked(a.spec, quiet=True)
    if has_errors(diags):
        print("spec is inconsistent; run `cococ check` first", file=sys.stderr)
        return 1
    files = build(spec, akn=os.path.exists(os.path.join(a.dir, "akn.xml")))
    drift = 0
    for name, body in sorted(files.items()):
        p = os.path.join(a.dir, name)
        if not os.path.exists(p):
            print(f"MISSING  {name}")
            drift += 1
            continue
        with open(p, encoding="utf-8") as f:
            if f.read() != body:
                print(f"DRIFTED  {name}")
                drift += 1
            else:
                print(f"ok       {name}")
    print("no drift" if not drift else f"{drift} document(s) out of sync with the spec")
    return 1 if drift else 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cococ", description="Coconauthor: Code of Conduct specification compiler")
    ap.add_argument("--version", action="version", version=f"cococ {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("check", help="check a spec's invariants")
    p.add_argument("spec")
    p.add_argument("--z3", action="store_true", help="cross-check with the Z3 SMT backend")
    p.add_argument("--strict", action="store_true", help="treat warnings as errors")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("build", help="check, then generate the document suite")
    p.add_argument("spec")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--lean", action="store_true", help="also emit Certificate.lean")
    p.add_argument("--akn", action="store_true", help="also emit the Akoma Ntoso collection akn.xml")
    p.add_argument("--z3", action="store_true")
    p.add_argument("--strict", action="store_true")
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("lean", help="emit the Lean 4 proof certificate")
    p.add_argument("spec")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--run", action="store_true", help="run `lean` on the certificate")
    p.set_defaults(fn=cmd_lean)

    p = sub.add_parser("akn", help="export the suite as an Akoma Ntoso 3.0 documentCollection")
    p.add_argument("spec")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--validate", action="store_true", help="validate against the OASIS AKN 3.0 XSD")
    p.add_argument("--schema", help="path to akomantoso30.xsd (default: schemas/ in the source tree)")
    p.set_defaults(fn=cmd_akn)

    p = sub.add_parser("compose", help="check a spec against the federation(s) it declares")
    p.add_argument("spec")
    p.add_argument("--md", help="also write a Markdown composition report")
    p.add_argument("--lean", help="also write the Lean composition certificate to this file")
    p.add_argument("--run", action="store_true", help="run `lean` on the composition certificate")
    p.set_defaults(fn=cmd_compose)

    p = sub.add_parser("explain", help="compute the prescribed response for an incident")
    p.add_argument("spec")
    p.add_argument("--severity", type=int, required=True)
    p.add_argument("--factor", action="append", default=[])
    p.set_defaults(fn=cmd_explain)

    p = sub.add_parser("verify", help="check generated documents for drift")
    p.add_argument("spec")
    p.add_argument("dir")
    p.set_defaults(fn=cmd_verify)

    a = ap.parse_args(argv)
    return a.fn(a)
