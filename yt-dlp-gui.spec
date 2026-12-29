# -*- mode: python ; coding: utf-8 -*-
import os

# FFmpeg viene incluso solo se presente: senza, l'app propone l'installazione al primo avvio
ffmpeg_dir = os.path.join(SPECPATH, 'ffmpeg', 'bin')
ffmpeg_datas = [(ffmpeg_dir, 'ffmpeg/bin')] if os.path.isdir(ffmpeg_dir) else []

# Deno (runtime JavaScript per YouTube) viene installato da requirements.txt
try:
    from deno import find_deno_bin
    deno_datas = [(find_deno_bin(), 'deno')]
except (ImportError, FileNotFoundError):
    print('ATTENZIONE: Deno non trovato, non sara incluso nell\'eseguibile')
    deno_datas = []


a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=ffmpeg_datas + deno_datas,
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
    name='yt-dlp-gui',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
