"""Resolve bundled native libraries without requiring the host's linker tools."""
import ctypes.util
from pathlib import Path
import sys


def prepare_runtime():
    if not getattr(sys, 'frozen', False):
        return
    original = ctypes.util.find_library
    directory = Path(sys._MEIPASS)
    libraries = {'portaudio': 'libportaudio.so.2', 'udev': 'libudev.so.1',
                 'X11': 'libX11.so.6', 'Xfixes': 'libXfixes.so.3'}

    def find_library(name):
        if name in libraries:
            path = directory / libraries[name]
            if path.is_file():
                return str(path)
        return original(name)

    ctypes.util.find_library = find_library
