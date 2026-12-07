# Code of Conduct

Coconauthor's Code of Conduct is generated from a formal specification, as a demonstration of the tool itself:

- **[The Code of Conduct](conduct/CODE_OF_CONDUCT.md)**: what we expect, what is not accepted, and how to report.
- [Enforcement and repair](conduct/ENFORCEMENT.md): how a response is chosen, and how to appeal.
- [Reporting guide](conduct/REPORTING.md): every channel, every deadline, and confidentiality.
- [Working group manual](conduct/WORKING_GROUP_MANUAL.md): who decides, quorum, conflicts of interest and jurisdiction.
- [Transparency report template](conduct/TRANSPARENCY_REPORT_TEMPLATE.md).

The source of truth is [`conduct/coconauthor.coco`](conduct/coconauthor.coco). The documents above are generated from it, checked on the strictest profile, and proved consistent in Lean ([`conduct/Certificate.lean`](conduct/Certificate.lean)). Do not edit them by hand. Change the specification and run `make conduct`; `make conduct-check` confirms they are in sync.

> The contact addresses use the reserved `.example` domain and must be replaced with real ones before anyone relies on them.
