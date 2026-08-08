from pathlib import Path

import pytest

from nerd.core import rom


def make_ines(
    prg_banks=2,
    chr_banks=1,
    mapper=0,
    trainer=False,
    nes20=False,
    byte9=0x00,
    prg_fill=0xEA,
    chr_fill=0x00,
):
    flags6 = ((mapper & 0x0F) << 4) | (0x04 if trainer else 0)
    flags7 = (mapper & 0xF0) | (0x08 if nes20 else 0x00)
    header = bytes([0x4E, 0x45, 0x53, 0x1A, prg_banks, chr_banks, flags6, flags7, 0, byte9, 0, 0, 0, 0, 0, 0])
    data = header
    if trainer:
        data += bytes(512)
    data += bytes([prg_fill]) * (prg_banks * rom.PRG_BANK_SIZE)
    data += bytes([chr_fill]) * (chr_banks * rom.CHR_BANK_SIZE)
    return data


def test_parse_header_basic():
    header = rom.parse_header(make_ines(prg_banks=2, chr_banks=1, mapper=0))
    assert header.prg_rom_size == 32768
    assert header.chr_rom_size == 8192
    assert header.mapper == 0
    assert not header.has_trainer
    assert header.mirroring == "horizontal"


def test_parse_header_mapper_and_nes20_bits():
    # Mirrors the real Tetris header this project was validated against:
    # flags6=0x10, flags7=0x08 -> mapper 1, NES 2.0, horizontal mirroring.
    header = rom.parse_header(make_ines(prg_banks=2, chr_banks=2, mapper=1, nes20=True))
    assert header.mapper == 1
    assert header.is_nes20 is True
    assert header.mirroring == "horizontal"


def test_parse_header_rejects_bad_magic():
    with pytest.raises(ValueError):
        rom.parse_header(b"NOT A ROM" + bytes(20))


def test_parse_header_rejects_too_short():
    with pytest.raises(ValueError):
        rom.parse_header(b"NES\x1a\x00")


def test_extended_size_flagged():
    header = rom.parse_header(make_ines(nes20=True, byte9=0x01))
    assert header.uses_extended_size is True


def test_split_rom(tmp_path: Path):
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(prg_banks=2, chr_banks=1))

    split = rom.split_rom(rom_path)
    assert len(split.header) == 16
    assert len(split.prg) == 32768
    assert len(split.chr) == 8192
    assert split.trainer == b""

    out_dir = tmp_path / "out"
    written = rom.write_split(split, out_dir)
    names = {p.name for p in written}
    assert names == {"header.bin", "prg.bin", "chr.bin"}
    assert (out_dir / "prg.bin").read_bytes() == split.prg


def test_split_rom_with_trainer(tmp_path: Path):
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(prg_banks=1, chr_banks=1, trainer=True))

    split = rom.split_rom(rom_path)
    assert len(split.trainer) == 512
    assert len(split.prg) == 16384


def test_split_rom_rejects_extended_size(tmp_path: Path):
    rom_path = tmp_path / "game.nes"
    rom_path.write_bytes(make_ines(nes20=True, byte9=0x01))
    with pytest.raises(ValueError):
        rom.split_rom(rom_path)


def test_start_addr_formula_32k():
    header = rom.parse_header(make_ines(prg_banks=2))
    assert 0x10000 - header.prg_rom_size == 0x8000


def test_start_addr_formula_16k():
    header = rom.parse_header(make_ines(prg_banks=1))
    assert 0x10000 - header.prg_rom_size == 0xC000


def test_fits_linear_disassembly_boundary():
    ok = rom.parse_header(make_ines(prg_banks=2))  # 32KB
    assert ok.fits_linear_disassembly is True

    too_big = rom.parse_header(make_ines(prg_banks=4))  # 64KB
    assert too_big.fits_linear_disassembly is False
