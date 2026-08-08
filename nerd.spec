# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller build spec for NERD's standalone executable.
#
# Used by .github/workflows/build.yml (`pyinstaller nerd.spec`), and usable
# identically for a local build: `pip install -e . pyinstaller && pyinstaller nerd.spec`.
#
# pathex=['.'] is required, not decorative: NERD is normally installed
# editable (`pip install -e .`), which uses import hooks that PyInstaller's
# static analysis can't follow. Without pathex pointing at the project root,
# the build succeeds but the resulting binary fails at startup with
# "ModuleNotFoundError: No module named 'nerd'" — this was actually hit
# while setting up packaging, not just guarded against speculatively.

a = Analysis(
    ["scripts/pyinstaller_entry.py"],
    pathex=["."],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="nerd",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    # Console mode is deliberate, not a default left in place: NERD is a
    # dual CLI/GUI tool (`nerd run ...` vs `nerd` with no args). A windowed
    # build would silently swallow all CLI stdout/stderr. The tradeoff is a
    # console window appearing briefly alongside the GUI on double-click.
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
