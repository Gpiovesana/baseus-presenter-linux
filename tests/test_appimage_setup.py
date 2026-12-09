import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from app import appimage_setup as setup


class AppImageSetupTests(unittest.TestCase):
    def test_system_dependencies_use_native_manager_only_when_missing(self):
        for distro, command, packages in [
                ({'ID': 'kali', 'ID_LIKE': 'debian'}, 'apt-get', ('udev', 'kmod')),
                ({'ID': 'zorin', 'ID_LIKE': 'ubuntu debian'}, 'apt-get', ('udev', 'kmod')),
                ({'ID': 'arch'}, 'pacman', ('systemd', 'kmod')),
                ({'ID': 'fedora'}, 'dnf', ('systemd-udev', 'kmod')),
                ({'ID': 'opensuse-tumbleweed', 'ID_LIKE': 'suse'}, 'zypper', ('udev', 'kmod'))]:
            with self.subTest(distro=distro), \
                    mock.patch.object(setup.platform, 'freedesktop_os_release', return_value=distro), \
                    mock.patch.object(setup.shutil, 'which', side_effect=lambda name, **_: '/usr/bin/'+name if name == command else None):
                install = setup.system_dependency_command()
                self.assertIn(command, install)
                for package in packages:
                    self.assertIn(package, install)
                self.assertNotIn('sudo', install)
                self.assertNotIn('-Sy ', install)
        with mock.patch.object(setup.shutil, 'which', return_value='/usr/bin/tool'), \
                mock.patch.object(setup.platform, 'freedesktop_os_release') as read_distro:
            self.assertEqual(setup.system_dependency_command(), '')
            read_distro.assert_not_called()

    def test_unknown_distribution_never_runs_an_arbitrary_package_command(self):
        with mock.patch.object(setup.platform, 'freedesktop_os_release', return_value={'ID': 'unknown'}), \
                mock.patch.object(setup.shutil, 'which', return_value=None):
            with self.assertRaises(RuntimeError):
                setup.system_dependency_command()

    def test_automatic_preparation_only_requests_authentication_when_needed(self):
        for needed in (False, True):
            with tempfile.TemporaryDirectory() as directory, \
                    mock.patch.dict(os.environ, XDG_CONFIG_HOME=directory, APPIMAGE='/tmp/source.AppImage'), \
                    mock.patch.object(setup, 'usb_configuration_needed', side_effect=[needed, False]), \
                    mock.patch.object(setup, 'configure_usb') as usb, \
                    mock.patch.object(setup, 'install_integration') as integrate, \
                    mock.patch.object(setup, 'session_support', return_value=(True, 'X11')), \
                    mock.patch.dict(os.environ, XDG_SESSION_TYPE='x11'):
                setup.prepare_appimage()
                self.assertEqual(usb.call_count, int(needed))
                integrate.assert_called_once_with('/tmp/source.AppImage', autostart=False)
                self.assertFalse(setup.needs_setup())

    def test_cancelled_automatic_authentication_does_not_install_or_mark_ready(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.dict(os.environ, XDG_CONFIG_HOME=directory), \
                mock.patch.object(setup, 'usb_configuration_needed', return_value=True), \
                mock.patch.object(setup, 'configure_usb', side_effect=RuntimeError('cancelled')), \
                mock.patch.object(setup, 'install_integration') as integrate:
            with self.assertRaises(RuntimeError):
                setup.prepare_appimage()
            integrate.assert_not_called()
            self.assertFalse((Path(directory) / 'baseus_presenter/appimage-setup.json').exists())

    def test_autostart_can_be_changed_without_reinstalling_image(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'), XDG_CONFIG_HOME=str(home / 'config')):
                setup.install_integration(source, False)
                setup.set_appimage_autostart(True)
                self.assertTrue(setup.appimage_autostart_enabled())
                setup.set_appimage_autostart(False)
                self.assertFalse(setup.appimage_autostart_enabled())

    def test_disabled_legacy_autostart_does_not_block_appimage(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'), XDG_CONFIG_HOME=str(home / 'config')):
                setup.install_integration(source, False)
                legacy = home / 'config/autostart/baseus-presenter.desktop'
                legacy.parent.mkdir(parents=True, exist_ok=True)
                legacy.write_text('[Desktop Entry]\nHidden=true\n')
                setup.set_appimage_autostart(True)
                self.assertTrue(setup.appimage_autostart_enabled())
                legacy.write_text('[Desktop Entry]\nHidden=false\n')
                with self.assertRaises(ValueError):
                    setup.set_appimage_autostart(True)
                self.assertEqual(legacy.read_text(), '[Desktop Entry]\nHidden=false\n')

    def test_receipt_array_does_not_break_installation(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'),
                                    XDG_CONFIG_HOME=str(home / 'config')):
                setup.receipt_path().parent.mkdir(parents=True)
                setup.receipt_path().write_text('[]')
                self.assertTrue(setup.install_integration(source, False).exists())

    def test_removal_preserves_models_and_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'),
                                    XDG_CONFIG_HOME=str(home / 'config')):
                target = setup.install_integration(source, False)
                settings = home / 'config/baseus_presenter/baseus_pointer.json'
                settings.parent.mkdir(parents=True)
                settings.write_text('{"keep": true}')
                setup.remove_integration()
                self.assertFalse(target.exists())
                self.assertTrue(source.exists())
                self.assertEqual(settings.read_text(), '{"keep": true}')

    def test_failure_copying_never_replaces_previous_image(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'old image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'),
                                    XDG_CONFIG_HOME=str(home / 'config')):
                target = setup.install_integration(source, False)
                source.write_bytes(b'new image')
                with mock.patch.object(setup.shutil, 'copyfile', side_effect=OSError('no space')):
                    with self.assertRaises(OSError):
                        setup.install_integration(source, False)
                self.assertEqual(target.read_bytes(), b'old image')

    def test_failure_writing_launcher_keeps_previous_image_and_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'old image')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'),
                                    XDG_CONFIG_HOME=str(home / 'config')):
                target = setup.install_integration(source, False)
                receipt = setup.receipt_path().read_bytes()
                source.write_bytes(b'new image')
                write = setup.atomic_write
                def fail_launcher(path, *args, **kwargs):
                    if path.name.endswith('.desktop'):
                        raise OSError('no space')
                    return write(path, *args, **kwargs)
                with mock.patch.object(setup, 'atomic_write', side_effect=fail_launcher):
                    with self.assertRaises(OSError):
                        setup.install_integration(source, False)
                self.assertEqual(target.read_bytes(), b'old image')
                self.assertEqual(setup.receipt_path().read_bytes(), receipt)
                setup.install_integration(source, False)
                self.assertEqual(target.read_bytes(), b'new image')

    def test_setup_checks_package_version_after_upgrade(self):
        with tempfile.TemporaryDirectory() as directory, \
                mock.patch.dict(os.environ, XDG_CONFIG_HOME=directory), \
                mock.patch.object(setup, 'setup_identity', return_value={'version': 'new'}), \
                mock.patch.object(setup, 'usb_configuration_needed', return_value=False):
            path = Path(directory) / 'baseus_presenter/appimage-setup.json'
            path.parent.mkdir()
            path.write_text('{"version": "old"}')
            self.assertTrue(setup.needs_setup())
            path.write_text('{"version": "new"}')
            self.assertFalse(setup.needs_setup())

    def test_session_support_requires_gnome_46_for_wayland(self):
        with mock.patch.dict(os.environ, XDG_SESSION_TYPE='x11', clear=True):
            self.assertTrue(setup.session_support()[0])
        for desktop, version, supported in [('GNOME', 'GNOME Shell 46.2', True),
                                             ('GNOME', 'GNOME Shell 47.0', False),
                                             ('KDE', 'GNOME Shell 46.2', False)]:
            with mock.patch.dict(os.environ, XDG_SESSION_TYPE='wayland',
                                 XDG_CURRENT_DESKTOP=desktop, clear=True), \
                    mock.patch.object(setup.subprocess, 'run', return_value=mock.Mock(
                        returncode=0, stdout=version)):
                self.assertEqual(setup.session_support()[0], supported)

    def test_unknown_session_is_not_claimed_supported(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(setup.session_support()[0])

    def test_integration_copies_image_and_preserves_settings(self):
        with tempfile.TemporaryDirectory(prefix='baseus test ') as directory:
            home = Path(directory)
            source = home / 'Download $50%.AppImage'
            source.write_bytes(b'\x7fELFfake-appimage')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data'),
                                    XDG_CONFIG_HOME=str(home / 'config')):
                target = setup.install_integration(source, autostart=True)
                self.assertEqual(target.read_bytes(), source.read_bytes())
                launcher = home / 'data/applications/baseus-presenter-appimage.desktop'
                self.assertIn('X-Baseus-AppImage=true', launcher.read_text())
                self.assertIn('Terminal=false', launcher.read_text())
                auto = home / 'config/autostart/baseus-presenter-appimage.desktop'
                self.assertTrue(auto.exists())
                setup.install_integration(source, autostart=False)
                self.assertFalse(auto.exists())
                self.assertTrue(source.exists())

    def test_integration_refuses_unowned_target_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            source = home / 'source.AppImage'
            source.write_bytes(b'image')
            target = home / 'Applications/BaseusPresenter.AppImage'
            target.parent.mkdir()
            target.write_text('unrelated file')
            with mock.patch.object(setup.Path, 'home', return_value=home), \
                    mock.patch.dict(os.environ, XDG_DATA_HOME=str(home / 'data')):
                with self.assertRaises(ValueError):
                    setup.install_integration(source, False)
                self.assertEqual(target.read_text(), 'unrelated file')
                target.unlink()
                target.symlink_to(source)
                with self.assertRaises(ValueError):
                    setup.install_integration(source, False)

    def test_cancelled_privilege_request_is_an_error(self):
        with mock.patch.object(setup.shutil, 'which', return_value='/usr/bin/pkexec'), \
                mock.patch.object(setup.subprocess, 'run', return_value=mock.Mock(
                    returncode=126, stderr='cancelled')):
            with self.assertRaises(RuntimeError):
                setup.configure_usb()

    def test_privileged_command_contains_no_user_paths(self):
        with mock.patch.object(setup.shutil, 'which', return_value='/usr/bin/pkexec'), \
                mock.patch.object(setup.subprocess, 'run', return_value=mock.Mock(
                    returncode=0)) as run:
            setup.configure_usb()
            args = run.call_args.args[0]
            self.assertEqual(args[:3], ['/usr/bin/pkexec', '/bin/sh', '-c'])
            self.assertNotIn(str(Path.home()), args[3])
            self.assertIn('99-baseus-presenter.rules', args[3])


if __name__ == '__main__':
    unittest.main()
