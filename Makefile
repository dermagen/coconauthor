# cococ developer tasks (run inside Arch:  wsl -d Arch -- bash dev.sh make <target>)
PY   ?= python3
LEAN ?= lean
SPEC ?= examples/acme.coco
OUT  ?= out/acme

.PHONY: all check build lean akn verify test broken clean industry conduct conduct-check

all: test build lean akn verify industry conduct-check

# ---- the project's own code of conduct (conduct/coconauthor.coco)
CONDUCT := conduct/coconauthor.coco

# Regenerate the published suite in conduct/ after editing the specification.
conduct:
	$(PY) -m cococ check $(CONDUCT) --strict
	$(PY) -m cococ build $(CONDUCT) -o conduct --lean --akn --strict
	$(LEAN) conduct/Certificate.lean && echo "Lean: conduct certificate checked"
	$(PY) -m cococ akn $(CONDUCT) -o conduct/akn.xml --validate

# Check, without changing anything, that the committed suite matches the specification.
conduct-check:
	$(PY) -m cococ check $(CONDUCT) --strict
	$(PY) -m cococ verify $(CONDUCT) conduct
	$(LEAN) conduct/Certificate.lean && echo "Lean: conduct certificate checked"

check:
	$(PY) -m cococ check $(SPEC) --strict $(if $(shell $(PY) -c 'import z3' 2>/dev/null && echo y),--z3)

build:
	$(PY) -m cococ build $(SPEC) -o $(OUT) --lean --akn

akn:
	$(PY) -m cococ akn $(SPEC) -o $(OUT)/akn.xml --validate

lean: build
	$(LEAN) $(OUT)/Certificate.lean && echo "Lean: certificate checked"

verify:
	$(PY) -m cococ verify $(SPEC) $(OUT)

INDUSTRY := $(basename $(notdir $(wildcard examples/industry/*.coco)))

# Build, certify and validate every model of a real-world code of conduct.
industry:
	@for m in $(INDUSTRY); do \
	  $(PY) -m cococ build examples/industry/$$m.coco -o out/industry/$$m --lean --akn || exit 1; \
	  $(LEAN) out/industry/$$m/Certificate.lean || exit 1; \
	  $(PY) -m cococ akn examples/industry/$$m.coco -o out/industry/$$m/akn.xml --validate | tail -2 || exit 1; \
	done
	@echo "industry models: all built, certified and valid"
	@# Composition is expected to report the published disagreements (exit 1); see docs/COVERAGE.md.
	@# The chain Kubernetes -> CNCF -> Linux Foundation: pairwise certificates for each edge, one for the chain.
	rm -f out/industry/kubernetes/Composition*.lean
	-$(PY) -m cococ compose examples/industry/kubernetes.coco --md out/industry/kubernetes/COMPOSITION_REPORT.md \
	   --lean out/industry/kubernetes/Composition
	@for f in out/industry/kubernetes/Composition*.lean; do \
	  $(LEAN) $$f || exit 1; echo "Lean: $$f checked"; \
	done

broken:
	-$(PY) -m cococ check examples/broken.coco

test:
	$(PY) -m unittest discover -s tests -v

clean:
	rm -rf out
