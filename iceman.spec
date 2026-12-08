# PyInstaller spec: builds a single-file Windows executable (dist/Iceman.exe).
# Usage: pyinstaller iceman.spec

a = Analysis(
    ["iceman.py"],
    pathex=[],
    binaries=[],
    datas=[("assets", "assets")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Iceman",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon="assets/iceman.ico",
)
