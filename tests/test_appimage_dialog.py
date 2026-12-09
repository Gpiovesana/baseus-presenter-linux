import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class AppImageDialogTests(unittest.TestCase):
    def test_application_quit_waits_for_setup_worker(self):
        code = '''
import time
from unittest import mock
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer
from app import appimage_setup as setup
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
QTimer.singleShot(60, app.quit)
started = time.monotonic()
with mock.patch.object(setup, 'prepare_appimage', side_effect=lambda: time.sleep(0.3)) as prepare:
    setup.show_setup()
    prepare.assert_called_once_with()
assert time.monotonic() - started >= 0.28
print('clean shutdown', flush=True)
'''
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, '-c', code], capture_output=True,
                text=True, timeout=15, env=dict(os.environ, QT_QPA_PLATFORM='offscreen',
                XDG_CONFIG_HOME=directory, LANG='pt_BR.UTF-8'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('clean shutdown', result.stdout)
