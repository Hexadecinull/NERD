"""
High-level orchestration of the full NERD workflow:

    split ROM -> (optionally) convert CDL to RANGE data -> generate
    game.info -> run da65 -> generate main.s/nes.cfg -> run ca65/ld65 ->
    SHA-256 compare against the original ROM.

This module has no knowledge of the CLI or the GUI — both call into it the
same way, through Pipeline.run_disassembly() / Pipeline.run_build_and_verify().
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import build as build_mod
from . import cdl as cdl_mod
from . import info_gen
from . import rom as rom_mod

LogFn = Callable[[str], None]


@dataclass
class PipelineConfig:
    rom_path: Path
    output_dir: Path
    cdl_path: Path | None = None
    cdl_header_size: int | None = None  # None = auto-detect (recommended)


class PipelineError(Exception):
    """Raised for any pipeline failure the caller should surface to the user."""


class Pipeline:
    def __init__(self, config: PipelineConfig, log: LogFn = print):
        self.config = config
        self.log = log

    # ---------------------------------------------------------------- split + disasm
    def run_disassembly(self) -> rom_mod.SplitRom:
        cfg = self.config
        if not cfg.rom_path.exists():
            raise PipelineError(f"ROM file not found: {cfg.rom_path}")
        if cfg.cdl_path and not cfg.cdl_path.exists():
            raise PipelineError(f"CDL file not found: {cfg.cdl_path}")

        self.log(f"Reading header from {cfg.rom_path.name}...")
        split = rom_mod.split_rom(cfg.rom_path)
        ines = split.ines
        self.log(
            f"{'NES 2.0' if ines.is_nes20 else 'iNES'} header: mapper {ines.mapper}, "
            f"PRG {ines.prg_rom_size // 1024}KB, "
            f"CHR {(ines.chr_rom_size // 1024) if ines.chr_rom_size else 0}KB"
            f"{' (CHR-RAM)' if ines.chr_rom_size == 0 else ''}, "
            f"{ines.mirroring} mirroring"
        )

        if not ines.fits_linear_disassembly:
            raise PipelineError(
                f"This ROM's PRG-ROM is {ines.prg_rom_size // 1024}KB, which is larger "
                f"than the {rom_mod.MAX_LINEAR_PRG_SIZE // 1024}KB that fits in a single "
                "$8000-$FFFF window. NERD disassembles PRG-ROM as one linear block, so "
                "ROMs relying on PRG bank switching beyond that aren't supported yet — "
                "this would need per-bank splitting and a bank-switching-aware linker "
                "config. (Mapper number alone isn't the issue: NERD's own validation ROM "
                "is mapper 1/MMC1 with 32KB of PRG, and disassembles/rebuilds fine.)"
            )
        if ines.mapper != 0:
            self.log(
                f"Note: mapper {ines.mapper} (not NROM). NERD disassembles the whole "
                "PRG-ROM as one linear $8000-$FFFF block regardless of mapper — this "
                "reproduces the ROM file bit-for-bit, but the addresses/labels in the "
                "generated source won't necessarily reflect which bank is actually "
                "active at runtime if this cartridge bank-switches."
            )

        written = rom_mod.write_split(split, cfg.output_dir)
        self.log("Wrote " + ", ".join(p.name for p in written))

        start_addr = 0x10000 - ines.prg_rom_size

        ranges = None
        if cfg.cdl_path:
            self.log(f"Reading CDL data from {cfg.cdl_path.name}...")
            header_info = (
                cdl_mod.CdlHeaderInfo(cfg.cdl_header_size, "manual override", None)
                if cfg.cdl_header_size is not None
                else cdl_mod.inspect_header(cfg.cdl_path, split.prg, ines.chr_rom_size)
            )
            self.log(f"CDL format: {header_info.format} ({header_info.header_size}-byte header)")
            if header_info.crc_ok is False:
                self.log(
                    "WARNING: the CRC32 embedded in this CDL file does not match "
                    "prg.bin — this CDL was likely logged against a different ROM "
                    "or a different revision. Ranges below may be misaligned."
                )
            prg_cdl = cdl_mod.load_prg_cdl(cfg.cdl_path, ines.prg_rom_size, header_info.header_size)
            ranges = cdl_mod.extract_ranges(prg_cdl, start_addr)
            self.log(f"Extracted {len(ranges)} code/data ranges from CDL data.")
        else:
            self.log("No CDL file provided — da65 will fall back to its own default heuristics.")

        info_path = cfg.output_dir / "game.info"
        info_gen.generate_info(info_path, "prg.bin", "prg.s", start_addr, ranges)
        self.log(f"Wrote {info_path.name}")

        self.log("Running da65...")
        # No trailing input filename here: game.info's own INPUTNAME already
        # names prg.bin, and da65 errors ("Input file name already given")
        # if it's specified both ways.
        result = build_mod.run_tool(["da65", "-i", "game.info"], cwd=cfg.output_dir)
        if not result.ok:
            raise PipelineError(f"da65 failed:\n{result.stderr or result.stdout}")
        self.log("da65 completed — prg.s generated.")

        self._write_main_s(split)
        self._write_nes_cfg(split, start_addr)
        self.log("Wrote main.s and nes.cfg")

        return split

    def _write_main_s(self, split: rom_mod.SplitRom) -> None:
        lines = ['.segment "HEADER"', '    .incbin "header.bin"']
        if split.trainer:
            lines += ["", '.segment "TRAINER"', '    .incbin "trainer.bin"']
        lines += ["", '.segment "CODE"', '    .include "prg.s"']
        if split.chr:
            lines += ["", '.segment "CHR"', '    .incbin "chr.bin"']
        (self.config.output_dir / "main.s").write_text("\n".join(lines) + "\n")

    def _write_nes_cfg(self, split: rom_mod.SplitRom, start_addr: int) -> None:
        prg_size = split.ines.prg_rom_size
        lines = [
            "MEMORY {",
            "    HEADER: start = $0000, size = $0010, fill = yes;",
        ]
        if split.trainer:
            lines.append("    TRAINER: start = $0000, size = $0200, fill = yes;")
        lines.append(f"    PRG:    start = ${start_addr:04X}, size = ${prg_size:04X}, fill = yes;")
        if split.chr:
            lines.append(f"    CHR:    start = $0000, size = ${len(split.chr):04X}, fill = yes;")
        lines.append("}")
        lines += ["", "SEGMENTS {", "    HEADER: load = HEADER, type = ro;"]
        if split.trainer:
            lines.append("    TRAINER: load = TRAINER, type = ro;")
        lines.append("    CODE:   load = PRG,    type = ro;")
        if split.chr:
            lines.append("    CHR:    load = CHR,    type = ro;")
        lines.append("}")
        (self.config.output_dir / "nes.cfg").write_text("\n".join(lines) + "\n")

    # ---------------------------------------------------------------- build + verify
    def run_build_and_verify(self) -> bool:
        cfg = self.config
        if not (cfg.output_dir / "main.s").exists():
            raise PipelineError(
                f"No main.s found in {cfg.output_dir} — run disassembly first (`nerd disasm` or `nerd run`)."
            )
        if not cfg.rom_path.exists():
            raise PipelineError(f"ROM file not found: {cfg.rom_path}")

        self.log("Assembling with ca65 and linking with ld65...")
        result = build_mod.assemble_and_link(cfg.output_dir)
        if not result.ok:
            raise PipelineError(
                f"Build failed:\n{result.stderr or result.stdout}\n\n"
                "This usually means da65 misidentified some data bytes as code "
                "(most common when disassembling without a CDL file, since "
                "there's no runtime trace to say otherwise). Try re-running "
                "with a Mesen 2 Code/Data Log (--cdl)."
            )
        self.log("Build succeeded — output.nes created.")

        rebuilt = cfg.output_dir / "output.nes"
        orig_hash = build_mod.sha256_of(cfg.rom_path)
        new_hash = build_mod.sha256_of(rebuilt)
        match = orig_hash == new_hash

        self.log(f"Original SHA-256: {orig_hash}")
        self.log(f"Rebuilt  SHA-256: {new_hash}")
        self.log("Bit-exact match!" if match else "Mismatch — rebuilt ROM differs from the original.")
        return match
