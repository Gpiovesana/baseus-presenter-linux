import ctypes.util
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from app import appimage_runtime


class AppImageRuntimeTests(unittest.TestCase):
    def test_bundled_audio_does_not_need_host_portaudio_or_linker(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.object(sys, 'frozen', True, create=True), \
                mock.patch.object(sys, '_MEIPASS', directory, create=True), \
                mock.patch.object(ctypes.util, 'find_library', return_value=None) as host_lookup:
            library = Path(directory) / 'libportaudio.so.2'
            library.touch()
            appimage_runtime.prepare_runtime()
            self.assertEqual(ctypes.util.find_library('portaudio'), str(library))
            host_lookup.assert_not_called()
            self.assertIsNone(ctypes.util.find_library('unknown'))
            host_lookup.assert_called_once_with('unknown')
