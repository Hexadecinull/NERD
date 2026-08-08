# Usage Guide

This covers everything from getting a CDL log out of Mesen 2 through to iterating on a disassembly. For *why* things work this way, see [ARCHITECTURE.md](ARCHITECTURE.md). For turning NERD into a standalone executable, see [BUILDING.md](BUILDING.md).

## Contents

- [Step 1: Generate a CDL log in Mesen 2](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended)
- [Step 2: Run NERD](#step-2-run-nerd)
- [CLI reference](#cli-reference)
- [GUI reference](#gui-reference)
- [Output files reference](#output-files-reference)
- [Troubleshooting](#troubleshooting)
- [Example workflows](#example-workflows)

## Step 1: Generate a CDL log in Mesen 2 (highly recommended)

A Code/Data Log records, at runtime, which ROM bytes the CPU actually executed as instructions versus read as data. Without one, `da65` has to guess — and for anything beyond trivial code, it guesses wrong often enough that `ca65` fails to reassemble the result at all (see [Troubleshooting](#reassembly-fails-with-a-range-error-or-similar-without-a-cdl-file)). Generating a CDL log is a few minutes of playing the game; skipping it usually costs more time than that in debugging a failed rebuild.

1. Launch **Mesen 2** and open your ROM.
2. Open the debugger: **Debug → Debugger**, or `Ctrl+D`.
3. Play through as much of the game as you can — visit menus, play multiple levels, let deaths/game-overs happen, let music loop, exercise as many code paths as possible. The CDL only knows about code that actually ran.
4. In the debugger window's file/disk menu, go to **Code/Data Logger → Save CDL data as...**
5. Save it next to your ROM (e.g. `game.cdl` alongside `game.nes`).

(Exact menu wording/placement can drift slightly between Mesen versions — look for "Code/Data Logger" under the debugger's file menu if the above doesn't match exactly.)

You can re-open the same ROM later, load more debugger sessions, and re-save the CDL to accumulate more coverage — Mesen merges newly-observed code/data into the existing log rather than starting over, so playing more of the game and re-saving only improves the result.

## Step 2: Run NERD

```bash
nerd run game.nes --cdl game.cdl -o build/
```

This splits the ROM, converts the CDL into `da65` ranges, disassembles, reassembles, and reports whether the rebuild is bit-exact — all in one step. See below for doing these individually, and for what to do once you have a working `build/` directory (editing `prg.s` and re-verifying).

## CLI reference

```
nerd [--version] <command> [args]
```

Running `nerd` with **no arguments at all** launches the GUI. Everything below is for the CLI specifically.

### `nerd run <rom> [options]`

Split, disassemble, reassemble, and verify in one step.

| Flag | Description |
| --- | --- |
| `rom` | Path to the `.nes` file (positional, required). |
| `-o, --output PATH` | Output directory. Default: `nerd_output`. |
| `-c, --cdl PATH` | Path to a Mesen 2 `.cdl` file. Optional but highly recommended. |
| `--cdl-header-size N` | Override the auto-detected CDL header size, in bytes. You shouldn't need this for a genuine Mesen 2 `CDLv2` export — it exists for CDL files from other/older tools that don't carry the `CDLv2` signature NERD otherwise auto-detects. |
| `--no-verify` | Stop after disassembly; skip the reassemble/verify step. |

Exit codes: `0` bit-exact match, `1` pipeline error (bad path, `da65`/`ca65`/`ld65` failure, unsupported ROM shape), `2` the rebuild succeeded but didn't match the original — useful for scripting/CI (`nerd run game.nes --cdl game.cdl -o build/ && echo verified`).

### `nerd disasm <rom> [options]`

Same as `run`, but stops after producing `prg.s`/`main.s`/`nes.cfg` — no reassembly. Same `-o`/`-c`/`--cdl-header-size` flags as `run`. Useful if you only want the disassembly to read, or want to inspect/edit `game.info` before reassembling.

### `nerd verify <project_dir> <rom>`

Reassembles an existing project directory (one that already has `main.s`/`nes.cfg` in it, from a prior `disasm` or `run`) and checks the result against `rom`. This is what lets you edit `prg.s` by hand and re-check bit-exactness without re-running the disassembly step:

```bash
nerd disasm game.nes --cdl game.cdl -o build/
# ... edit build/prg.s ...
nerd verify build/ game.nes   # will NOT be bit-exact anymore once you've actually changed something, by design
```

### `nerd check`

Reports whether `da65`, `ca65`, and `ld65` are found on `PATH`, with their resolved paths. Exit code `0` if all three are found, `1` otherwise. Good first step if anything else fails unexpectedly.

### `nerd gui`

Explicitly launch the GUI (equivalent to running `nerd` with no arguments — this subcommand exists mainly so `nerd gui` is discoverable from `--help`).

### `nerd --version`

Prints the installed NERD version.

## GUI reference

Launch with `nerd` (no arguments) or `nerd gui`.

**1. Inputs**
- **ROM file (.nes)** — required. Selecting a ROM auto-fills the output folder as `<romname>_nerd` next to it if you haven't set one yet.
- **CDL file (optional)** — see [Step 1](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended) above for why you generally want this.
- **Output folder** — where every generated file goes.

**2. Run**
- **Disassemble** — split + CDL processing + `da65`, equivalent to `nerd disasm`.
- **Reassemble && Verify** — `ca65`/`ld65` + SHA-256 compare, equivalent to `nerd verify`. Disabled until a disassembly has completed in this session.
- **Run Full Pipeline** — both steps back to back, equivalent to `nerd run`.

All three run on a background thread, so the window stays responsive; the progress bar animates while a job is running.

**Log pane** shows the same messages the CLI prints to stdout, live.

**Status bar** (bottom): left side shows the current job state; right side shows whether `da65`/`ca65`/`ld65` were found (**Tools → Check Dependencies** to refresh).

**Help menu**: the educational-use notice and an About dialog with the same information.

## Output files reference

Written into your chosen output directory:

| File | What it is |
| --- | --- |
| `header.bin` | The original 16-byte iNES/NES 2.0 header. |
| `trainer.bin` | The 512-byte trainer block, only written if the ROM has one. |
| `prg.bin` | Raw PRG-ROM bytes, exactly as extracted from the ROM. |
| `chr.bin` | Raw CHR-ROM bytes — not written at all for CHR-RAM games (nothing to extract). |
| `game.info` | The generated `da65` config: start address, standard PPU/APU/vector labels, and (if a CDL was provided) the `RANGE` directives derived from it. Safe to hand-edit before reassembling. |
| `prg.s` | `da65`'s disassembly output — this is the file you actually read/edit. |
| `main.s` | The top-level `ca65` source that stitches `header.bin` (+ `trainer.bin` if present) + `prg.s` + `chr.bin` (if present) into segments. |
| `nes.cfg` | The `ld65` linker config matching `main.s`'s segments. |
| `main.o` | Intermediate object file from `ca65`. Not needed after linking. |
| `output.nes` | The reassembled ROM — compare against your original to confirm bit-exactness. |

## Troubleshooting

#### `[MISSING] da65` / `ca65` / `ld65` when running `nerd check`

The `cc65` suite isn't installed or isn't on `PATH`. Debian/Ubuntu/WSL: `sudo apt install cc65`. Windows/macOS: see the [cc65 releases](https://github.com/cc65/cc65/releases) page. This is a system-level dependency NERD orchestrates but doesn't bundle — true whether you're running from source or a prebuilt NERD executable.

#### Reassembly fails with a "Range error" (or similar) without a CDL file

This means `da65`, without any runtime trace to go on, disassembled part of a data table as if it were code — commonly producing a phantom branch instruction whose target ends up further away than an 8-bit relative offset can reach once `ca65` tries to re-encode it. This is expected for anything beyond trivial code; see [Step 1](#step-1-generate-a-cdl-log-in-mesen-2-highly-recommended). Fix: provide `--cdl`.

#### `WARNING: the CRC32 embedded in this CDL file does not match prg.bin`

The `.cdl` file's embedded checksum doesn't match the PRG-ROM you're disassembling — almost always because the CDL was logged against a different ROM, a different revision/region of the same game, or a different build. NERD still proceeds (the ranges just might be misaligned), but you should treat the disassembly's accuracy with suspicion until you regenerate the CDL against the exact ROM file you're disassembling.

#### `This ROM's PRG-ROM is NKB, which is larger than the 32KB that fits in a single $8000-$FFFF window`

Your ROM's total PRG-ROM is bigger than 32KB, meaning it genuinely relies on bank switching *more* PRG than fits in the CPU's addressable window at once. NERD doesn't support this yet — see [ARCHITECTURE.md](ARCHITECTURE.md#the-real-constraint-is-prg-size-not-mapper-number) for why, and consider filing (or picking up) a **Mapper support request** issue.

#### `NES 2.0's extended size field ... isn't decoded`

Your ROM's header uses NES 2.0's extended PRG/CHR size encoding (header byte 9 is nonzero) rather than the basic byte 4/5 bank counts. NERD doesn't decode this yet — this is a real (if uncommon) gap, not a bug being worked around; a fix here would be a welcome contribution.

#### GUI won't launch: `_tkinter.TclError` or `ModuleNotFoundError: No module named 'tkinter'`

Tkinter isn't installed. On some Linux distributions it's a separate system package from Python itself: `sudo apt install python3-tk`. Windows/macOS python.org installers bundle it.

#### `No main.s found in ... — run disassembly first`

You ran `nerd verify` (or clicked **Reassemble && Verify**) on a directory that doesn't have a completed `nerd disasm`/`nerd run` in it yet.

## Example workflows

**Quick look at a homebrew ROM, no CDL on hand yet:**

```bash
nerd disasm my_homebrew.nes -o build/
less build/prg.s
```

**The recommended full round-trip:**

```bash
nerd run my_game.nes --cdl my_game.cdl -o build/
```

**Iterating on a modification:**

```bash
nerd disasm game.nes --cdl game.cdl -o build/
# confirm your starting point is sound before changing anything:
nerd verify build/ game.nes
# now make your changes in build/prg.s, then rebuild as often as you like:
nerd verify build/ game.nes   # will differ from the original now — that's expected once you've changed something
```

At this point `build/output.nes` is your modified ROM. If you plan on sharing the modification, consider distributing it as an IPS/BPS patch against the original rather than the full ROM (see the README's educational-use note).

**Scripting / CI:**

```bash
nerd run game.nes --cdl game.cdl -o build/
case $? in
  0) echo "bit-exact" ;;
  2) echo "rebuilt but doesn't match — investigate build/prg.s" ; exit 1 ;;
  *) echo "pipeline failed" ; exit 1 ;;
esac
```
