# Provenance and licensing

## Project history and authorship

HarnessLab is a new CLI implementation inspired by the historical PAVI Wiring project. It is not a recovery of the original generator. The public candidate was prepared from the owner-authorized Phase 01-B.07 candidate in an isolated Phase 01-F.07 workspace. This release adds duplicate-key rejection, category-consistency diagnostics, a dense-diagram warning, updated tests and release documentation.

The project code, tests, release documentation, and synthetic example were developed for PAVI Lab with generative AI assistance. The owner authorized these new materials for public release under MIT. The published notice uses the same owner attribution pattern as the previously published PAVI Lab projects: `Copyright (c) 2026 Elito Pavi`. The exact historical R01/R02 code was not republished, and this review does not establish authorship for historical assets.

## Data provenance

The sample describes two fictional modules, ten fictional pin positions, and three fictional nets. Names, labels, categories, identifiers, and relationships in the example are invented for demonstration and do not represent real vehicles, components, connectors, or pinouts. The SVG, PDF, and CSV included here are generated from that JSON fixture.

Not included: historical R01/R02 materials, the 54 historical pin identifiers, real vehicle data, customer diagrams, OEM pinouts or documents, uncertain historical scripts, private screenshots, or confidential reports. The complete historical archive remains private. No historical data was knowingly included in the public candidate.

The public application processes local JSON and writes local files. It makes no network requests and does not transmit project inputs to external services.

## Licenses

The root [MIT License](../LICENSE) applies only to the newly authorized HarnessLab source code, project tests, original release documentation, and synthetic demonstration data and generated examples in this repository. It does not apply to excluded historical materials or third-party components. This project license does not grant rights over any OEM, customer, or third-party material.

| Dependency | Pinned version/commit | License | Scope |
| --- | --- | --- | --- |
| ReportLab | `5.1.2` | BSD | PDF generation runtime dependency |
| actions/checkout | `3d3c42e5aac5ba805825da76410c181273ba90b1` | MIT | CI checkout action |
| actions/setup-python | `6d4fd22b20465ccc0f7354476588e8df7c9ca0e0` | MIT | CI Python setup action |

ReportLab 5.1.2 was available from PyPI and installed and tested on Windows with Python 3.12 for this release candidate. Its upstream release notes for the 5.1 line document sandbox security fixes. The version remains pinned to the owner-selected candidate version; generated PDFs were compared for reproducibility. Its transitive packages are installed by pip and remain governed by their own licenses. No dependency sources or fonts are vendored.

## Audit limits

The release audit compared the authorized candidate hash, file inventory, code, tests, and synthetic fixture. It cannot prove authorship or licensing for unknown source material outside the supplied archive, nor can it establish originality relative to every external project. The claim that the example data are fictional rests on owner direction and review of the small included fixture; it is not a legal opinion. The owner granted the specific publication authorization recorded for Phase 01-F.07.

## CI provenance

GitHub Actions is configured for a Windows/Linux × Python 3.12/3.13 matrix with read-only repository contents permission. Actions are pinned to full commit SHAs. The workflow does not deploy Pages or publish artifacts.

## Project History

- **Public release:** repository created 2026-12-01.
- **Lineage:** Original development dates are not verified; the repository creation date is the only verified date.
- **Last verified push:** 2026-12-01. Status: experimental.
- **Development and AI assistance:** Most code was generated with AI coding assistants (including Codex, ChatGPT and Claude) under the owner's direction; some parts were written by the owner. Line-by-line authorship is not claimed. Owner's contribution: requirements, technical direction, domain knowledge, testing, quality evaluation, integration and decisions.
