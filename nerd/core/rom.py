"""
iNES / NES 2.0 header parsing and ROM splitting.

Reads the 16-byte header at the front of a .nes file to work out exactly
how large the PRG-ROM and CHR-ROM areas are, then slices the file into
header.bin / (trainer.bin) / prg.bin / chr.bin — generalizing the fixed
32KB+16KB assumption a hand-written splitter would otherwise hard-code.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

INES_MAGIC = b"NES\x1a"
HEADER_SIZE = 16
TRAINER_SIZE = 512
PRG_BANK_SIZE = 16384  # 16 KiB
CHR_BANK_SIZE = 8192  # 8 KiB

# The largest PRG-ROM size that can be disassembled as a single linear
# block addressed from (0x10000 - prg_size) up to $FFFF. Above this, the
# ROM has more PRG data than fits in one 16-bit-addressable window, which
# means it relies on bank switching NERD doesn't model yet.
MAX_LINEAR_PRG_SIZE = 32768


@dataclass(frozen=True)
class INesHeader:
    raw: bytes
    prg_rom_size: int  # bytes
    chr_rom_size: int  # bytes (0 means CHR-RAM — nothing to disassemble/split)
    mapper: int
    has_trainer: bool
    battery_backed: bool
    mirroring: str
    is_nes20: bool
    uses_extended_size: bool  # NES 2.0 byte 9 nonzero — sizes may be undercounted

    @property
    def prg_banks(self) -> int:
        return self.prg_rom_size // PRG_BANK_SIZE

    @property
    def chr_banks(self) -> int:
        return self.chr_rom_size // CHR_BANK_SIZE

    @property
    def fits_linear_disassembly(self) -> bool:
        return self.prg_rom_size <= MAX_LINEAR_PRG_SIZE


def parse_header(data: bytes) -> INesHeader:
    if len(data) < HEADER_SIZE:
        raise ValueError("File is too short to contain a 16-byte iNES header.")
    header = data[:HEADER_SIZE]
    if header[:4] != INES_MAGIC:
        raise ValueError(
            "Not a valid iNES/NES 2.0 ROM — missing the 'NES\\x1a' magic bytes "
            "at offset 0. Is this actually a .nes file?"
        )

    flags6 = header[6]
    flags7 = header[7]
    is_nes20 = (flags7 & 0x0C) == 0x08

    mapper = (flags7 & 0xF0) | (flags6 >> 4)
    has_trainer = bool(flags6 & 0x04)
    battery_backed = bool(flags6 & 0x02)
    mirroring = "four-screen" if (flags6 & 0x08) else ("vertical" if (flags6 & 0x01) else "horizontal")

    prg_units = header[4]
    chr_units = header[5]
    uses_extended_size = is_nes20 and header[9] != 0x00

    return INesHeader(
        raw=header,
        prg_rom_size=prg_units * PRG_BANK_SIZE,
        chr_rom_size=chr_units * CHR_BANK_SIZE,
        mapper=mapper,
        has_trainer=has_trainer,
        battery_backed=battery_backed,
        mirroring=mirroring,
        is_nes20=is_nes20,
        uses_extended_size=uses_extended_size,
    )


@dataclass(frozen=True)
class SplitRom:
    header: bytes
    trainer: bytes
    prg: bytes
    chr: bytes
    ines: INesHeader


def split_rom(rom_path: Path) -> SplitRom:
    data = rom_path.read_bytes()
    ines = parse_header(data)

    if ines.uses_extended_size:
        raise ValueError(
            "This ROM uses NES 2.0's extended size field (header byte 9 is "
            "nonzero), which means the PRG/CHR sizes computed from bytes 4/5 "
            "alone would be wrong. NERD doesn't decode the extended field yet."
        )

    offset = HEADER_SIZE
    trainer = b""
    if ines.has_trainer:
        trainer = data[offset : offset + TRAINER_SIZE]
        offset += TRAINER_SIZE

    prg = data[offset : offset + ines.prg_rom_size]
    offset += ines.prg_rom_size
    chr_data = data[offset : offset + ines.chr_rom_size]

    if len(prg) != ines.prg_rom_size:
        raise ValueError(
            f"PRG-ROM data is truncated: header declares {ines.prg_rom_size} "
            f"bytes but only {len(prg)} were available in the file."
        )
    if ines.chr_rom_size and len(chr_data) != ines.chr_rom_size:
        raise ValueError(
            f"CHR-ROM data is truncated: header declares {ines.chr_rom_size} "
            f"bytes but only {len(chr_data)} were available in the file."
        )

    return SplitRom(header=ines.raw, trainer=trainer, prg=prg, chr=chr_data, ines=ines)


def write_split(split: SplitRom, out_dir: Path) -> list[Path]:
    """Write header.bin / trainer.bin / prg.bin / chr.bin. Returns the paths written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    header_path = out_dir / "header.bin"
    header_path.write_bytes(split.header)
    written.append(header_path)

    if split.trainer:
        trainer_path = out_dir / "trainer.bin"
        trainer_path.write_bytes(split.trainer)
        written.append(trainer_path)

    prg_path = out_dir / "prg.bin"
    prg_path.write_bytes(split.prg)
    written.append(prg_path)

    if split.chr:
        chr_path = out_dir / "chr.bin"
        chr_path.write_bytes(split.chr)
        written.append(chr_path)

    return written
