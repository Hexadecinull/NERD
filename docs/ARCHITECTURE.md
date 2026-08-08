# Architecture

This document explains how NERD is built and, more importantly, *why* — several of the decisions below came from bugs found while actually running the pipeline against a real ROM, not from reading a spec. If you're planning to contribute (especially bank-switched mapper support), read this first.

## Overview

NERD turns a NES ROM into re-assemblable 6502 source and verifies the round-trip is bit-for-bit identical. There are two halves:

1. **Split + disassemble** (`Pipeline.run_disassembly`) — read the ROM header, slice out `header.bin`/`trainer.bin`/`prg.bin`/`chr.bin`, optionally turn a Mesen 2 CDL log into `da65` `RANGE` directives, generate `game.info`, and run `da65` to produce `prg.s`.
2. **Reassemble + verify** (`Pipeline.run_build_and_verify`) — generate `main.s`/`nes.cfg`, run `ca65` + `ld65` to produce `output.nes`, and SHA-256-compare it against the original.

The CLI and GUI are both thin wrappers around `nerd.core.pipeline.Pipeline` — neither contains any disassembly logic itself, so anything you can do in one you can do in the other.

```mermaid
flowchart TD
    A[game.nes] -->|rom.py: parse_header + split_rom| B[header.bin / trainer.bin / prg.bin / chr.bin]
    C[game.cdl, optional] -->|cdl.py: inspect_header + extract_ranges| D[Code/ByteTable RANGE list]
    B --> E
    D -->|info_gen.py: generate_info| E[game.info]
    E -->|da65| F[prg.s]
    B --> G[main.s + nes.cfg]
    F --> G
    G -->|ca65 + ld65| H[output.nes]
    A -->|SHA-256| I{Match?}
    H -->|SHA-256| I
```

## Module breakdown

| Module | Responsibility |
| --- | --- |
| `nerd/core/rom.py` | iNES/NES 2.0 header parsing; splitting a ROM into its component files. No knowledge of CDL, da65, or the CLI/GUI. |
| `nerd/core/cdl.py` | Parsing `.cdl` files (CDLv2-aware) and collapsing per-byte flags into `Code`/`ByteTable` ranges. |
| `nerd/core/info_gen.py` | Renders a `da65` `.info` file from a start address, the standard label set, and an optional range list. Pure string formatting — no I/O beyond writing the one file. |
| `nerd/core/build.py` | Thin subprocess wrapper around `ca65`/`ld65`, plus SHA-256 comparison. |
| `nerd/core/tools.py` | Locates `da65`/`ca65`/`ld65` on `PATH` and reports versions — used by `nerd check` and the GUI's status bar. |
| `nerd/core/pipeline.py` | Orchestrates the above into the two entry points (`run_disassembly`, `run_build_and_verify`). This is the only module that knows the *order* things happen in. |
| `nerd/resources/labels.py` | The standard PPU/APU/vector `LABEL` block, as a plain string constant (see below for why). |
| `nerd/cli.py` | argparse subcommands (`run`/`disasm`/`verify`/`check`/`gui`), each translating flags into a `PipelineConfig` and calling `Pipeline`. |
| `nerd/gui/app.py` | Tkinter front end. Runs the pipeline on a background thread; all widget updates from that thread go through `.after()` (see below). |

## Design decisions

### The real constraint is PRG size, not mapper number

`rom.py`'s `INesHeader.fits_linear_disassembly` checks `prg_rom_size <= 32768`, not `mapper == 0`. This wasn't the original assumption — early design docs for this project talked about "NROM-256" and mapper 0 specifically. Then the actual validation ROM (used throughout development to confirm bit-exact rebuilds) turned out to be **mapper 1 (MMC1)**, and it disassembled and rebuilt bit-exact without any special-casing.

The reason is that `da65`/`ca65`/`ld65` here never model *runtime* bank switching at all — NERD disassembles the entire `prg.bin` as one linear block addressed from `0x10000 - prg_size` up to `$FFFF`, and reassembles it the same way. That's a statement about the CPU's 16-bit address space (a maximum of 32KB of PRG can be linearly addressed in the upper half of memory at once), not about what mapper chip the cartridge uses. CHR-ROM is never disassembled at all — it's `.incbin`'d as an opaque blob by `ca65`, so its size is unconstrained regardless of mapper.

What this means practically: NERD will happily disassemble a bank-switched game as long as its **total** PRG-ROM is ≤32KB (i.e. bank switching isn't actually doing anything, or the mapper is present for CHR banking / other reasons but PRG happens to fit). It will refuse (with a `PipelineError`, not a silent bad output) anything with more PRG than that, since that genuinely needs per-bank splitting this project doesn't implement yet.

### CDL header size is detected, not hardcoded

Mesen 2's CDL export format begins with a 9-byte header: the ASCII signature `"CDLv2"` followed by a **little-endian CRC32 of the PRG-ROM** (`cdl.py`'s `CDLV2_MAGIC` / `CDLV2_HEADER_SIZE`). This was reverse-engineered by inspecting a real `.cdl` file byte-for-byte, not found in documentation — an earlier draft of this project's CDL-parsing script hardcoded a 16-byte header, which was simply wrong (verified: `len(cdl_file) - (prg_size + chr_size) == 9`, not 16). That earlier version still happened to produce a bit-exact rebuild anyway, because `da65` range misclassification doesn't break the reassembly round-trip, it just makes the output less readable as *code* — see "Bit-exactness doesn't require correct classification" below.

`cdl.inspect_header()` handles this properly:
- If the file starts with `"CDLv2"`, use the known 9-byte header, and **cross-check the embedded CRC32 against the actual `prg.bin` bytes being disassembled**. A mismatch means this CDL log doesn't belong to this ROM (wrong game, wrong revision, wrong build) — surfaced as a warning rather than silently producing a garbled disassembly.
- Otherwise, infer the header size as `len(cdl_file) - (prg_size + chr_size)`. This doesn't require knowing the exact format of whatever produced the file — it only requires knowing how large the body (one status byte per PRG byte, then one per CHR byte) should be, which is derivable from the ROM header alone.

### Bit-exactness doesn't require correct code/data classification

This is worth spelling out because it's counterintuitive: if `da65` mislabels a data table as `Code` (or vice versa), the *reassembled bytes are still identical*. `.byte` statements emit exactly the bytes given; disassembled instructions re-encode to exactly the bytes they were decoded from. Every byte value has *some* valid 6502 encoding, so `da65` can always produce *something* for any range, correctly classified or not.

What correct classification actually buys you is (a) a disassembly that reads as sensible code instead of nonsense opcodes threaded through a data table, and (b) reassembly that doesn't *fail outright* — `ca65` can reject the result if a misclassified "branch instruction" that's actually data bytes produces a relative-offset out of range (a "Range error"), which is by far the most common practical reason the no-CDL path breaks on real games (see `docs/USAGE.md`'s troubleshooting section). So CDL data isn't required for bit-exactness in principle, but it's required in practice for anything beyond trivial code.

### `da65` is invoked without a trailing filename

`game.info`'s `GLOBAL` block already sets `INPUTNAME "prg.bin"`. Calling `da65 -i game.info prg.bin` (naming the input both ways) fails with `Error: Input file name already given` — found by actually running the exact command from an early version of this project's guide, not by reading `da65`'s source. `pipeline.py` calls `da65 -i game.info` only.

### `STARTADDR` is `0x10000 - prg_size`

For a 32KB PRG-ROM this is `$8000`; for 16KB it's `$C000`. This matters because the CPU's interrupt vectors (`NMI`/`RESET`/`IRQ`, at `$FFFA`–`$FFFF`) must fall inside whatever's disassembled — a 16KB PRG-ROM is mirrored across both halves of `$8000`–`$FFFF` on real NROM-128 hardware, so disassembling it as if loaded at `$8000` would put the vectors *outside* the disassembled range entirely. Anchoring to the top of the address space (`0x10000 - prg_size`) instead of a fixed `$8000` handles both sizes (and anything in between) with the same formula.

### `nerd/resources/labels.py` is a Python string, not a bundled data file

The standard PPU/APU/vector `LABEL` block is embedded as a string constant rather than a separate `.info`-fragment file loaded via `importlib.resources`. This is a deliberate trade of "slightly less conventional" for "one less way packaging can break": a bundled non-Python resource file needs correct `package-data`/`MANIFEST.in` configuration to survive both `pip install` and PyInstaller bundling, and getting that wrong is a common, easy-to-miss failure mode. A plain `.py` module has none of that risk — it just works under `pip install`, `pip install -e .`, and PyInstaller alike. (This is also why the PyInstaller build in `nerd.spec` doesn't need a `datas=[...]` entry — there's no data file to bundle.)

### SHA-256 uses `hashlib`, not `sha256sum`

`build.py`'s `sha256_of()` reads the file and hashes it in Python rather than shelling out to the `sha256sum` CLI. This isn't purely a style preference — `sha256sum` doesn't exist on Windows by default, and NERD needs to run identically across all three platforms it ships prebuilt executables for.

### GUI threading model

The pipeline (subprocess calls to `da65`/`ca65`/`ld65`, which can take a few seconds) runs on a background `threading.Thread`, not the Tkinter main loop — otherwise the window would freeze for the duration. Log lines cross the thread boundary through a `queue.Queue`, drained on the main loop via `self.after(100, self._poll_log_queue)`; this is the only thread-safe way to touch Tkinter widgets from work started on another thread. Every other UI update from the worker thread (button states, status text, error dialogs) is similarly wrapped in `self.after(0, lambda: ...)`.

One non-obvious bug this pattern caused during development: `except SomeError as e:` implicitly unbinds `e` when the `except` block exits (this is real Python semantics, meant to avoid reference cycles keeping tracebacks alive). A `lambda` inside that block that closes over `e` and is only *called later* — exactly what `self.after(0, lambda: messagebox.showerror(..., str(e)))` does — raises `NameError` at call time, not at definition time, so it only surfaces the moment an error dialog actually needs to show. `ruff`'s `F821` check catches this (`e` is genuinely undefined by the time the lambda body would run); the fix is capturing `msg = str(e)` into a plain local *before* the lambda, so the closure has something that outlives the `except` block.

## Testing strategy

- `tests/test_rom.py`, `tests/test_cdl.py`, `tests/test_info_gen.py` — pure-logic unit tests against synthetic in-memory data. No `cc65` dependency; run anywhere.
- `tests/test_pipeline_integration.py` — builds synthetic ROMs (NOP-filled PRG, so they disassemble/reassemble trivially even without CDL data) and runs them through the **real** `da65`/`ca65`/`ld65`, parametrized over PRG size (32KB and 16KB, exercising both `STARTADDR` cases), CHR-RAM, and trainer presence. Auto-skips if `cc65` isn't on `PATH`; CI installs it specifically so this actually runs there rather than silently skipping.

This split exists because none of the three real bugs found while building NERD — the `da65` duplicate-input error, a CRC check that compared the wrong bytes, and `main.s` silently dropping the trainer segment — were things the pure-logic tests could have caught. Only running the actual toolchain surfaced them. If you're adding a feature that touches the disassemble/reassemble round-trip, add a case to the integration test, not just a unit test.

## Packaging

Covered in depth in `docs/BUILDING.md`. The short version: `nerd.spec` builds a single-file `console=True` executable via PyInstaller, using `pathex=["."]` to work around editable-install (`pip install -e .`) import hooks that PyInstaller's static analyzer can't otherwise follow.
