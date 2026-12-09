#!/usr/bin/env python3
"""Build a self-contained test AppImage with the current Python environment."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--appimagetool', required=True, type=Path)
    args = parser.parse_args()
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'aarch64'):
        parser.error('Build on Linux x86_64 or aarch64 for that same architecture.')
    output = ROOT / 'dist'
    build = ROOT / 'build/appimage'
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm',
                    '--workpath', str(build / 'pyinstaller'), '--distpath', str(build / 'frozen'),
                    str(ROOT / 'packaging/appimage/baseus.spec')], check=True, cwd=ROOT)
    appdir = build / 'BaseusPresenter.AppDir'
    if appdir.exists():
        shutil.rmtree(appdir)
    shutil.copytree(build / 'frozen/baseus-presenter', appdir / 'usr/bin', symlinks=True)
    shutil.copy2(ROOT / 'packaging/appimage/AppRun', appdir / 'AppRun')
    (appdir / 'AppRun').chmod(0o755)
    shutil.copy2(ROOT / 'packaging/appimage/baseus-presenter.desktop', appdir)
    shutil.copy2(ROOT / 'app/resources/baseus-presenter.png', appdir)
    shutil.copy2(appdir / 'baseus-presenter.png', appdir / '.DirIcon')
    output.mkdir(exist_ok=True)
    version = (ROOT / 'version').read_text().strip()
    image = output / f'BaseusPresenter-{version}-{platform.machine()}.AppImage'
    tool = args.appimagetool.resolve(strict=True)
    tool.chmod(tool.stat().st_mode | 0o100)
    subprocess.run([str(tool), str(appdir), str(image)], check=True,
                   env=dict(os.environ, ARCH=platform.machine(), APPIMAGE_EXTRACT_AND_RUN='1',
                            APPIMAGELAUNCHER_DISABLE='1'))
    with image.open('rb') as stream:
        sha = hashlib.file_digest(stream, 'sha256').hexdigest()
    image.with_suffix('.AppImage.sha256').write_text(f'{sha}  {image.name}\n')
    image.with_suffix('.build.json').write_text(json.dumps({
        'python': sys.version, 'libc': platform.libc_ver(),
        'architecture': platform.machine(), 'test_build': True,
        'dependencies': {name: importlib.metadata.version(name) for name in (
            'PyQt5', 'sounddevice', 'evdev', 'pyudev', 'vosk', 'argostranslate',
            'stanza', 'ctranslate2', 'torch', 'pyinstaller')},
        'compatibility': 'Validate on target distributions before publishing.',
    }, indent=2) + '\n')
    print(image)


if __name__ == '__main__':
    main()
