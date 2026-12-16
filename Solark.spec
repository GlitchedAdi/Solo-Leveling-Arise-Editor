# Builds dist/Solark.exe:  python -m PyInstaller Solark.spec
import re
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

version = re.search(r"VERSION = '([0-9.]+)'", open('solark.py', encoding='utf8').read()).group(1)
number = tuple(int(x) for x in version.split('.')) + (0,)
info = VSVersionInfo(ffi=FixedFileInfo(filevers=number, prodvers=number), kids=[
    StringFileInfo([StringTable('040904B0', [StringStruct('FileDescription', 'Solark save editor'), StringStruct('ProductName', 'Solark'), StringStruct('FileVersion', version),
                                             StringStruct('ProductVersion', version), StringStruct('OriginalFilename', 'Solark.exe'), StringStruct('LegalCopyright', 'GPL-3.0')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
files = ['weapons.json', 'cosmetics.json', 'materials.json', 'upgrades.json', 'style.qss', 'solark.ico', 'solark_mark.png', 'check.png', 'down.png', 'LICENSE']
a = Analysis(['solark.py'], datas=[(f, '.') for f in files], excludes=['tkinter', 'unittest', 'pydoc', 'PyQt6.QtNetwork', 'PyQt6.QtPdf', 'PyQt6.QtSvg'])
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name='Solark', icon='solark.ico', version=info, console=False, upx=False)
