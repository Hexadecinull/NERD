# NERD — NES ROM Disassembler

[![CI](https://github.com/Hexadecinull/NERD/actions/workflows/ci.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Hexadecinull/NERD/actions/workflows/codeql.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/codeql.yml)
[![Build Executables](https://github.com/Hexadecinull/NERD/actions/workflows/build.yml/badge.svg)](https://github.com/Hexadecinull/NERD/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

NERD automates a CDL-guided, bit-exact disassembly pipeline for NES ROMs: split the ROM → build a `da65` info file from a Mesen 2 Code/Data Log → disassemble with `da65` → reassemble with `ca65`/`ld65` → verify the rebuilt ROM is byte-for-byte identical to the original. It wraps that workflow in a Python library, a CLI, and a desktop GUI.

**Documentation:** this README covers the essentials — for depth, see [docs/USAGE.md](docs/USAGE.md) (full CLI/GUI reference, getting a CDL from Mesen 2, troubleshooting), [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) (how it works and why), [docs/BUILDING.md](docs/BUILDING.md) (building standalone executables), and [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) (contribution guide).

## ⚠️ Educational & personal-use purpose

NERD is a reverse-engineering and educational tool for homebrew developers, students, and retro-computing enthusiasts who want to study or modify NES software they **legally own or otherwise have the right to use** — ROMs dumped from cartridges you own, homebrew, or public-domain releases.

- NERD does **not** download, host, crack, or distribute copyrighted ROM files. It only ever operates on a ROM already sitting on your own disk.
- You're responsible for using it only with ROMs you're legally entitled to use, under whatever copyright law applies to you.
- This project isn't affiliated with, and doesn't condone, piracy. If you plan on sharing a modification, distribute it as an **IPS/BPS patch** against the original ROM — the standard, copyright-respecting convention in the ROM-hacking community — rather than a full modified ROM. The bundled `.gitignore` deliberately excludes ROMs and ROM-derived build artifacts so you don't accidentally commit/push them.

## How it works

1. **Split** — reads the iNES/NES 2.0 header and splits the ROM into `header.bin`, `prg.bin`, and `chr.bin` (sizes are read from the header, not hard-coded).
2. **CDL → RANGE** — providing a `.cdl` file exported from Mesen 2's Code/Data Logger is **highly recommended, not just a nice-to-have**. NERD converts its per-byte code/data flags into `da65` `RANGE` directives, so `da65` knows what's genuine 6502 code versus a data table. It recognizes Mesen 2's `CDLv2` format directly and cross-checks the CRC32 embedded in it against your `prg.bin`, so a CDL log from the wrong ROM gets caught instead of silently mis-aligning.
3. **Disassemble** — generates a `game.info` file (standard PPU/APU/vector labels + the CDL ranges) and runs `da65` to produce `prg.s`.
4. **Reassemble & verify** — assembles `main.s` with `ca65` (including a trainer segment when the ROM has one), links it with `ld65` against a generated `nes.cfg`, and SHA-256-compares the result against your original ROM.

CDL data is technically optional, but treat that as "the pipeline won't refuse to run without it," not as "it works fine without it." Without a CDL file, `da65` falls back to its own default heuristics, which — verified while building this tool, not just assumed — can misidentify data tables as code badly enough that `ca65` fails to reassemble the result at all (typically a relative-branch "Range error"), rather than just being less readable. Real NES games mix code and data too densely for reliable static disassembly without a runtime trace; a CDL log is what actually makes the bit-exact rebuild work in practice, so generate one in Mesen 2 first unless you're disassembling something trivial.

**What's supported:** any ROM whose PRG-ROM is ≤32KB, which is what actually determines whether it fits in a single linearly-disassembled `$8000`–`$FFFF` block. CHR data is never disassembled — it's copied through as a raw binary include, so its size (including CHR-RAM, i.e. no CHR-ROM at all) doesn't matter. A 512-byte trainer, if present, is split out and reassembled too. Mapper number by itself isn't a hard gate: this pipeline was validated end-to-end (bit-exact SHA-256 match) against a commercial mapper 1 (MMC1) game with 32KB PRG, not just mapper 0/NROM. What NERD doesn't yet support is PRG-ROM **larger** than 32KB, i.e. carts that bank-switch *more* PRG than fits in one window — that needs per-bank splitting and a bank-switching-aware linker config, which is a good first contribution if you're interested.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full reasoning behind these constraints, the CDLv2 format spec, and other design decisions.

## Requirements

- Python 3.10+
- The [`cc65`](https://cc65.github.io/) suite (`da65`, `ca65`, `ld65`) installed and on your `PATH`
  - Debian/Ubuntu/WSL: `sudo apt install cc65`
  - Windows/macOS: see the [cc65 releases](https://github.com/cc65/cc65/releases) or build from source
- Tkinter for the GUI (bundled with most Python installs; on some Linux distros: `sudo apt install python3-tk`)

## Installation

**Prebuilt executable:** grab `nerd-windows-x64.exe`, `nerd-macos-arm64`, or `nerd-linux-x64` from the [latest release](https://github.com/Hexadecinull/NERD/releases/latest) — no Python required. You still need the `cc65` suite installed separately (see Requirements above); NERD orchestrates it but doesn't bundle it. On Windows/Linux the executable is console-mode, so running it from a terminal shows `nerd`'s normal output, and double-clicking it (no arguments) launches the GUI with a console window alongside it. See [docs/BUILDING.md](docs/BUILDING.md) if you want to build one yourself or understand how these are made.

**From source:**

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e .
```

## Usage

### GUI

```bash
nerd
```

(or `python -m nerd`) launches the desktop app with no arguments — pick your ROM and (optionally) your CDL file, choose an output folder, and click **Run Full Pipeline**. Progress streams into the log pane in real time; the window stays responsive since the pipeline runs on a background thread.

### CLI

```bash
# Full pipeline: split, disassemble, reassemble, and verify
nerd run game.nes --cdl game.cdl -o build/

# Disassembly only (no rebuild/verify)
nerd disasm game.nes --cdl game.cdl -o build/

# Rebuild and verify an existing project directory against the original ROM
nerd verify build/ game.nes

# Check that da65/ca65/ld65 are installed and on PATH
nerd check

# Print the installed NERD version
nerd --version
```

`nerd run` exits `0` on a verified bit-exact match, `1` on a pipeline error, and `2` if the rebuild succeeded but didn't match — useful for CI. See [docs/USAGE.md](docs/USAGE.md) for the full CLI/GUI reference, every flag, the output-file reference, and troubleshooting.

## Project structure

```
.github/
├── workflows/
│   ├── ci.yml                    # ruff + mypy + pytest, on every push/PR
│   ├── codeql.yml                 # CodeQL security scanning (Python)
│   └── build.yml                   # PyInstaller executables for Win/macOS/Linux, on tags
├── ISSUE_TEMPLATE/                # bug report / feature request / mapper support forms
├── PULL_REQUEST_TEMPLATE.md
└── dependabot.yml                 # weekly, grouped updates for pip (dev deps) + github-actions
docs/
├── USAGE.md                       # full CLI/GUI reference, Mesen 2 CDL walkthrough, troubleshooting
├── ARCHITECTURE.md                 # how it works, and why, module by module
├── BUILDING.md                      # building standalone executables
└── CONTRIBUTING.md                   # contribution guide, incl. how to add mapper support
scripts/
└── pyinstaller_entry.py          # absolute-import shim used only for PyInstaller builds
nerd.spec                          # PyInstaller build spec (see docs/BUILDING.md)
nerd/
├── core/
│   ├── rom.py         # iNES/NES 2.0 header parsing + ROM splitting
│   ├── cdl.py          # CDL parsing (incl. CDLv2 + CRC check) → da65 RANGE directives
│   ├── info_gen.py      # game.info generation
│   ├── build.py          # ca65/ld65 invocation + SHA-256 verification
│   ├── pipeline.py        # orchestrates the full workflow
│   └── tools.py            # da65/ca65/ld65 discovery
├── resources/
│   └── labels.py            # standard PPU/APU/vector LABEL definitions
├── gui/
│   └── app.py                # Tkinter desktop interface
└── cli.py                     # command-line interface
tests/                          # pytest — unit tests plus a real-toolchain integration test
.gitattributes                  # LF normalization + binary handling for ROM/CDL formats
```

## Development

```bash
git clone https://github.com/Hexadecinull/NERD.git
cd NERD
pip install -e ".[dev]"   # adds pytest, ruff, mypy

ruff check .               # lint
ruff format .              # format
mypy nerd                  # type-check
pytest tests/ -v           # unit tests + a real-toolchain integration test (needs cc65; auto-skips without it)
```

Four things run automatically:

- **CI** (`ci.yml`) — lints with `ruff`, type-checks with `mypy`, and runs the test suite (installing `cc65` first so the integration test actually exercises `da65`/`ca65`/`ld65`, not just skips).
- **CodeQL** (`codeql.yml`) — GitHub's static security analysis, on every push/PR plus a weekly scheduled scan.
- **Build Executables** (`build.yml`) — builds standalone `nerd` binaries for Windows/macOS/Linux via the committed `nerd.spec` whenever a `v*` tag is pushed (or manually via workflow dispatch), and attaches them to a GitHub release. See [docs/BUILDING.md](docs/BUILDING.md) for the packaging gotcha (`pathex`/editable installs) this works around.
- **Dependabot** (`dependabot.yml`) — weekly, grouped update PRs for Python dev dependencies and GitHub Actions versions, with a short cooldown so a freshly-published version has a few days to prove itself first.

## Contributing

Issues and PRs are welcome — bank-switched mapper support (for PRG >32KB: MMC1, MMC3, UxROM, CNROM, ...) is the biggest gap and a great place to start. See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for the full guide: dev setup, coding conventions, the copyrighted-ROM-fixtures rule, and a concrete walkthrough of where mapper support would need to change. Issue templates are set up for [bug reports](.github/ISSUE_TEMPLATE/bug_report.yml), [feature requests](.github/ISSUE_TEMPLATE/feature_request.yml), and [mapper support requests](.github/ISSUE_TEMPLATE/mapper_support.yml) specifically.

## License

MIT — see [LICENSE](LICENSE).

## Acknowledgments

Built on top of the [`cc65`](https://cc65.github.io/) toolchain and [Mesen 2](https://www.mesen.ca/)'s Code/Data Logger.
