# Contributing to NERD

Thanks for considering it. This covers how to get set up, what's expected of a PR, and — since it's by far the most-requested gap — how to approach bank-switched mapper support specifically.

Read [ARCHITECTURE.md](ARCHITECTURE.md) first if you're touching anything in `nerd/core/`. Several things in there look like they could be simplified and aren't, for reasons explained in that document.

## Ways to contribute

- **Bug reports** — use the [Bug report](../.github/ISSUE_TEMPLATE/bug_report.yml) issue template.
- **Feature requests** — use the [Feature request](../.github/ISSUE_TEMPLATE/feature_request.yml) template.
- **Mapper support** — the single biggest gap (see below) — use the [Mapper support request](../.github/ISSUE_TEMPLATE/mapper_support.yml) template, whether you're requesting it or offering to build it.
- **Documentation** — this file and its neighbors in `docs/` are fair game for PRs like anything else.
- **Code** — see the workflow below.

## Development setup

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e ".[dev]"   # adds pytest, ruff, mypy
sudo apt install cc65     # or your platform's equivalent — needed for the integration test and for actually running NERD
```

## Before opening a PR

```bash
ruff check .          # lint
ruff format .          # format (or `ruff format --check .` to only check)
mypy nerd               # type-check
pytest tests/ -v          # unit tests + the real-toolchain integration test
```

All four run in CI (`.github/workflows/ci.yml`) on every push/PR — running them locally first just saves a round trip. The PR template has a checklist mirroring this.

### Rule: no copyrighted ROM data, anywhere

Test fixtures, example files, screenshots, everything — must not include actual game ROM content. This project's own validation during development used a real commercial ROM, but that ROM is not, and will not be, committed anywhere in this repository. Every existing test builds a synthetic ROM in a few lines instead (fixed fill bytes, no real code or graphics) — see `tests/test_pipeline_integration.py`'s `_make_rom()` for the pattern, or `tests/test_rom.py`'s `make_ines()` for a more configurable version. Follow the same approach for anything new. This isn't just a legal precaution; it's also what keeps the test suite runnable by anyone who clones the repo, without needing to separately obtain a ROM.

## Coding conventions

- **Type hints throughout**, checked with `mypy` (see `[tool.mypy]` in `pyproject.toml`). The GUI module is checked less strictly (`disallow_untyped_defs = false` for `nerd.gui.*`) because Tkinter's stubs are incomplete enough that fighting them line-by-line isn't worth it — that relaxation is scoped to the GUI specifically, not a general opt-out.
- **`ruff` for lint + format** (config in `pyproject.toml`); 119-character line length. Import order matters (`ruff check --fix` will sort it for you).
- **`nerd/core/` has no CLI/GUI knowledge**, and `nerd/cli.py`/`nerd/gui/app.py` have no disassembly logic — both are thin translators to/from `nerd.core.pipeline.Pipeline`. Keep it that way; if you're adding a feature, the actual logic almost certainly belongs in `core/`.
- **Log via the `log` callback, not `print`**, inside anything `Pipeline` calls — this is what lets the same code path feed both the CLI's stdout and the GUI's log pane.
- **Docstrings explain *why*, not just *what*,** particularly in `core/`. Several modules include a paragraph on a design decision that looks arbitrary until you know the reason (see `cdl.py`'s module docstring, or the `STARTADDR` comment in `pipeline.py`) — if you find another one of these while working on something, it's worth writing down before it's forgotten.

## Adding bank-switched mapper support

This is the project's biggest known gap, and worth a proper explanation of where to start. Currently, `nerd.core.rom.INesHeader.fits_linear_disassembly` gates anything with PRG-ROM over 32KB — see [ARCHITECTURE.md](ARCHITECTURE.md#the-real-constraint-is-prg-size-not-mapper-number) for exactly why that's the constraint (it's a CPU address-space limit, not a mapper restriction).

Supporting a bank-switched mapper properly needs, roughly:

1. **Per-bank splitting** in `rom.py` — instead of one `prg.bin`, produce one file per bank (or one file with a way to tell `da65` about bank boundaries).
2. **A `da65` `.info` file per bank** (or a scheme for disassembling each bank as its own unit) in `info_gen.py`, since `da65` disassembles a single linear address range per invocation.
3. **A bank-switching-aware `nes.cfg`** in `pipeline.py`'s `_write_nes_cfg` — `ld65` supports this (`ca65`'s `.segment` mechanism combined with multiple `MEMORY` banks mapped to overlapping CPU address ranges), but it's a genuinely different config shape than the current flat one.
4. **A synthetic multi-bank test fixture** in `tests/test_pipeline_integration.py`, following the existing pattern — this needs to actually prove a bit-exact round-trip through the real toolchain, the same way the existing cases do.

Start with **one** mapper (MMC1 is probably the most useful first target — common, well-documented, and simpler than MMC3's IRQ-driven banking) rather than trying to build a general bank-switching framework up front. Open a [Mapper support request](../.github/ISSUE_TEMPLATE/mapper_support.yml) issue to discuss the approach before investing a lot of time, especially for the `nes.cfg`/linker-config shape — that's the part most likely to need iteration.

## Pull request process

1. Fork, branch, make your change.
2. Run the checks above.
3. Open a PR — the template will prompt for the relevant checklist.
4. CI runs automatically (lint, type-check, tests, and CodeQL). A maintainer will review once it's green.

Small, focused PRs are easier to review than large ones — if a change naturally splits into independent pieces (e.g. "refactor X" and "add feature Y that depends on X"), consider opening them separately.

## Reporting a security issue

If you've found something that looks like an actual security vulnerability (as opposed to a regular bug), please use GitHub's private vulnerability reporting (repository **Security** tab → **Report a vulnerability**) rather than a public issue, so there's time to address it before it's publicly visible.

## Code of conduct

Be respectful, assume good faith, and keep discussion focused on the technical substance. Maintainers may close or lock discussions that don't meet this bar.
