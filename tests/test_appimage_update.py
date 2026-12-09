import os
import unittest
from unittest import mock


class AppImageUpdateTests(unittest.TestCase):
    def test_appimage_opens_official_releases_without_script_or_quitting(self):
        from app import updater
        with mock.patch('app.appimage_setup.is_appimage', return_value=True), \
                mock.patch('PyQt5.QtGui.QDesktopServices.openUrl', return_value=True) as open_url, \
                mock.patch.object(updater.subprocess, 'Popen') as popen:
            self.assertTrue(updater.start_update_process('v9.0.0'))
            self.assertEqual(open_url.call_args.args[0].toString(),
                'https://github.com/Gpiovesana/baseus-presenter-linux/releases/latest')
            popen.assert_not_called()
