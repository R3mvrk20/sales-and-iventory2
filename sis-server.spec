# -*- mode: python ; coding: utf-8 -*-
# Bundles the Django project into desktop/server-dist/sis-server/ (run: npm run build:server)
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

datas = [("templates", "templates"), ("static", "static")]
binaries = []
hiddenimports = []

django_datas, django_binaries, django_hidden = collect_all("django")
datas += django_datas
binaries += django_binaries
hiddenimports += django_hidden

for app in ("config", "accounts", "core", "inventory", "sales", "reports"):
    hiddenimports += collect_submodules(app)

datas += collect_data_files("tzdata")

a = Analysis(
    ["run_server.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="sis-server", console=True)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="sis-server")
