# HarnessLab

[Português (Brasil)](README.pt-BR.md)

HarnessLab is an experimental, local command-line toolkit for documenting fictional automotive wiring harnesses. It validates JSON structure and references, then generates a labeled SVG diagram, a PDF, and a pin table. The included example is marked **SYNTHETIC DEMONSTRATION — NOT FOR VEHICLE USE**.

HarnessLab performs structural documentation checks only. It does not simulate electricity or validate current, voltage, wire gauge, circuit protection, physical component compatibility, or vehicle installation. It is not a certified automotive engineering tool, and it has not been validated on a real vehicle.

## Synthetic preview

This preview is generated from the fictional two-module example in this repository.

[![HarnessLab synthetic wiring diagram](examples/generated/synthetic-demo.svg)](examples/generated/synthetic-demo.svg)

## Quick start

Use Python 3.12 or newer. From the repository directory, run the following commands in an active Python environment.

```sh
python -m pip install -r requirements.txt
python -m harnesslab validate examples/synthetic-demo.json
python -m harnesslab generate examples/synthetic-demo.json --out-dir generated
python -m unittest discover -s tests -v
```

Installation may fetch Python packages. Validation and generation run locally after installation. Quote paths that contain spaces. Validation reports the input path and the field or JSON location when it rejects an input. Generation checks the input before writing `diagram.svg`, `diagram.pdf`, and `pin-table.csv` in the requested directory. A successful rerun replaces those files. Concurrent runs within one account coordinate output updates. On POSIX, the output directory keeps a `.harnesslab.lock` file whose permissions follow the process umask. Keep the file in place while runs may overlap. On Windows, locking applies within a single logon session and creates no file. Concurrent writes from different accounts or Windows sessions are unsupported.

See the bundled demo as [SVG](examples/generated/synthetic-demo.svg), [PDF](examples/generated/synthetic-demo.pdf), or [CSV](examples/generated/synthetic-demo.csv). The diagrams use one landscape A3 page. When the layout scale drops below 0.70, the CLI warns that labels may be difficult to read; long labels can also be reduced to fit. PDF uses built-in Helvetica and displays unsupported characters as `[U+XXXX]`, using additional hexadecimal digits for code points above `U+FFFF`. An unset or blank `SOURCE_DATE_EPOCH` gives the PDF a fixed timestamp. A valid integer Unix timestamp in `SOURCE_DATE_EPOCH` changes the PDF metadata and bytes. An invalid timestamp stops generation with an error. SVG and CSV retain UTF-8 text. CSV prefixes formula-like fields with an apostrophe for spreadsheet use.

Specific categories on a net and its connected pins must match unless the JSON input includes a non-empty `category_exception` explanation. The CLI reports documented exceptions. Categories `generic` and `unknown` are accepted without being rewritten and produce an indeterminate category diagnostic. These are data-consistency rules, not electrical validation. Category colors are visual labels and do not specify physical wire colors. HarnessLab draws only the connections declared in the input.

- [JSON data format](docs/DATA_FORMAT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Provenance and dependency licenses](docs/PROVENANCE_AND_LICENSE.md)

The source code, project tests, documentation, and synthetic example are released under the [MIT License](LICENSE). The historical PAVI Wiring materials, historical pin identifiers and real vehicle data remain private and are not included. This release is a new implementation inspired by the historical PAVI Wiring project, not a recovery of its complete original generator. Parts of development were assisted by generative AI; the code and generated output were reviewed and tested for this release.

## Project History

- **Public release:** repository created 2026-12-01.
- **Lineage:** Original development dates are not verified; the repository creation date is the only verified date.
- **Last verified push:** 2026-12-01. Status: experimental.
- **Development and AI assistance:** Most code was generated with AI coding assistants (including Codex, ChatGPT and Claude) under the owner's direction; some parts were written by the owner. Line-by-line authorship is not claimed. Owner's contribution: requirements, technical direction, domain knowledge, testing, quality evaluation, integration and decisions.
