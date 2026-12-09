from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files

root = Path(SPECPATH).resolve().parents[1]
datas = [(str(root / 'app/resources'), 'app/resources'),
         (str(root / 'app/translations'), 'app/translations'),
         (str(root / 'extensions'), 'extensions'),
         (str(root / 'version'), '.'), (str(root / 'LICENSE'), '.')]
binaries = []
# Qt loads the 3D viewer's OpenGL functions by module name at runtime.
hiddenimports = ['PyQt5._QOpenGLFunctions_2_1']
for package in ('vosk', 'argostranslate', 'ctranslate2', 'sentencepiece'):
    data, binary, hidden = collect_all(package)
    datas += data
    binaries += binary
    hiddenimports += hidden
datas += collect_data_files('stanza')

# These libraries are opened dynamically, rather than imported as Python modules.
import ctypes.util
for name in ('portaudio', 'udev', 'X11', 'Xfixes'):
    library = ctypes.util.find_library(name)
    if not library:
        raise RuntimeError(f'Missing system library: {name}')
    from PyInstaller.depend.bindepend import resolve_library_path
    binaries.append((resolve_library_path(library), '.'))

a = Analysis([str(root / 'appimage_main.py')], pathex=[str(root)],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports,
             excludes=['tkinter', 'IPython', 'pytest', 'matplotlib', 'PySide6', 'PyQt6',
                       'triton', 'nvidia'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='baseus-presenter',
          console=True, strip=False, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name='baseus-presenter', strip=False, upx=False)
