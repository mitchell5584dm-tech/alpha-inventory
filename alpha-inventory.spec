a = Analysis(
    ['api/main.py'],
    pathex=['.'],
    datas=[('web', 'web'), ('data', 'data')],
    hiddenimports=['api.routes.inventory', 'api.routes.alerts', 'api.routes.dashboard', 'api.routes.reorder'],
    collects_data_files=['core'],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name='alpha-inventory', console=True, onefile=True)
