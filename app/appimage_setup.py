"""User-level AppImage integration; only the fixed USB operation uses polkit."""
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

from .i18n import tr
from .uninstall import desktop_quote

RULES = '''KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="abc8", ATTRS{idProduct}=="ca08", TAG+="uaccess"
KERNEL=="event*", SUBSYSTEM=="input", ATTRS{idVendor}=="abc8", ATTRS{idProduct}=="ca08", TAG+="uaccess"
KERNEL=="uinput", SUBSYSTEM=="misc", OPTIONS+="static_node=uinput", TAG+="uaccess"
'''
MARKER = 'X-Baseus-AppImage=true'
ENTRY = 'baseus-presenter-appimage.desktop'
RELEASES = 'https://github.com/Gpiovesana/baseus-presenter-linux/releases/latest'
SYSTEM_PATH = '/usr/sbin:/usr/bin:/sbin:/bin'


def is_appimage():
    return bool(getattr(sys, 'frozen', False) and os.environ.get('APPIMAGE'))


def system_environment():
    env = dict(os.environ)
    # PyInstaller's libraries/plugins must not be injected into system programs.
    original = env.pop('LD_LIBRARY_PATH_ORIG', None)
    env.pop('LD_LIBRARY_PATH', None)
    if original:
        env['LD_LIBRARY_PATH'] = original
    for key in ('QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'PYTHONPATH', 'PYTHONHOME'):
        env.pop(key, None)
    return env


def session_support():
    session = os.environ.get('XDG_SESSION_TYPE', '').lower()
    if session == 'x11':
        return True, tr('X11: compatível com diversas distribuições Linux, conforme os requisitos do pacote.')
    if session == 'wayland' and 'gnome' in os.environ.get('XDG_CURRENT_DESKTOP', '').lower():
        try:
            result = subprocess.run(['gnome-shell', '--version'], capture_output=True,
                                    text=True, timeout=5, env=system_environment())
            if result.returncode == 0 and re.search(r'\b46(?:\.|\b)', result.stdout):
                return True, tr('Wayland com GNOME 46: suporte experimental. A extensão pode exigir sair e entrar na sessão.')
        except (OSError, subprocess.SubprocessError):
            pass
    return False, tr('Esta sessão não tem suporte confirmado. Em Wayland, os efeitos requerem GNOME 46 (experimental). Use uma sessão X11 para outros ambientes.')


def system_dependency_command():
    missing = [name for name in ('udevadm', 'modprobe')
               if not shutil.which(name, path=SYSTEM_PATH)]
    if not missing:
        return ''
    try:
        distro = platform.freedesktop_os_release()
    except OSError:
        distro = {}
    families = {distro.get('ID', ''), *distro.get('ID_LIKE', '').split()}
    choices = (
        ({'debian', 'ubuntu', 'kali'}, 'apt-get', ('install', '-y', '--no-install-recommends'),
         {'udevadm': 'udev', 'modprobe': 'kmod'}),
        ({'arch', 'manjaro'}, 'pacman', ('-S', '--needed', '--noconfirm'),
         {'udevadm': 'systemd', 'modprobe': 'kmod'}),
        ({'fedora', 'rhel', 'centos'}, 'dnf', ('install', '-y'),
         {'udevadm': 'systemd-udev', 'modprobe': 'kmod'}),
        ({'suse', 'opensuse', 'opensuse-leap', 'opensuse-tumbleweed'}, 'zypper',
         ('--non-interactive', 'install'), {'udevadm': 'udev', 'modprobe': 'kmod'}),
    )
    for names, manager, options, packages in choices:
        executable = shutil.which(manager, path=SYSTEM_PATH)
        if families & names and executable:
            command = shlex.join([executable, *options, *dict.fromkeys(packages[name] for name in missing)])
            if manager == 'apt-get':
                return 'export DEBIAN_FRONTEND=noninteractive\n' + shlex.join([executable, 'update']) + '\n' + command
            # Do not refresh pacman's database alone or upgrade the user's system.
            return command
    raise RuntimeError(tr('Faltam componentes do sistema e não foi possível identificar um gerenciador compatível. O aplicativo não alterou os pacotes instalados.'))


def usb_configuration_needed():
    try:
        return (Path('/etc/udev/rules.d/99-baseus-presenter.rules').read_text() != RULES
                or not Path('/dev/uinput').exists())
    except OSError:
        return True


def configure_usb():
    pkexec = shutil.which('pkexec')
    if not pkexec:
        raise RuntimeError(tr('Autenticação gráfica indisponível. Instale o polkit e um agente de autenticação da sua distribuição.'))
    install = system_dependency_command()
    # Root runs only fixed operations and allowlisted package commands, never user code.
    command = '''set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 022
''' + ('''if ! command -v udevadm >/dev/null 2>&1 || ! command -v modprobe >/dev/null 2>&1; then
''' + install + '\nfi\n' if install else '') + '''
modprobe uinput
temporary=$(mktemp /etc/udev/rules.d/.baseus-presenter.XXXXXX)
trap 'rm -f -- "$temporary"' EXIT
printf %s ''' + shlex.quote(RULES) + ''' > "$temporary"
chmod 644 "$temporary"
mv -fT -- "$temporary" /etc/udev/rules.d/99-baseus-presenter.rules
udevadm control --reload-rules
udevadm trigger --subsystem-match=hidraw
udevadm trigger --subsystem-match=input
udevadm trigger --subsystem-match=misc --sysname-match=uinput
'''
    result = subprocess.run([pkexec, '/bin/sh', '-c', command], capture_output=True,
                            text=True, env=system_environment())
    if result.returncode:
        if result.returncode in (126, 127):
            raise RuntimeError(tr('A configuração USB não foi concluída ou a autenticação foi cancelada. Tente novamente.'))
        raise RuntimeError(tr('Não foi possível preparar o acesso USB. Detalhes do sistema:\n\n{0}', result.stderr.strip()[-800:]))


def data_root():
    value = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    return value if value.is_absolute() else Path.home() / '.local/share'


def config_root():
    value = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
    return value if value.is_absolute() else Path.home() / '.config'


def receipt_path():
    return data_root() / 'baseus_presenter/appimage.json'


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_receipt():
    try:
        return json.loads(receipt_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def atomic_write(path, contents, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError(tr('O destino não pode ser um link simbólico: {0}', path))
    fd, temporary = tempfile.mkstemp(prefix='.baseus-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(contents)
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def check_entry(path):
    if path.is_symlink() or (path.exists() and MARKER not in path.read_text(encoding='utf-8').splitlines()):
        raise ValueError(tr('O destino contém um arquivo que não foi criado por este assistente: {0}', path))


def appimage_autostart_enabled():
    return desktop_autostart_enabled(config_root() / 'autostart' / ENTRY)


def desktop_autostart_enabled(path):
    import configparser
    settings = configparser.ConfigParser(interpolation=None)
    try:
        settings.read(path, encoding='utf-8')
        return (path.is_file() and not settings.getboolean('Desktop Entry', 'Hidden', fallback=False)
                and settings.getboolean('Desktop Entry', 'X-GNOME-Autostart-enabled', fallback=True))
    except (OSError, ValueError, configparser.Error):
        return False


def set_appimage_autostart(enabled):
    path = config_root() / 'autostart' / ENTRY
    check_entry(path)
    if enabled:
        legacy = path.parent / 'baseus-presenter.desktop'
        if desktop_autostart_enabled(legacy):
            raise ValueError(tr('Existe um início automático da instalação anterior. Desative-o nas configurações da sessão antes de habilitar o AppImage.'))
        launcher = data_root() / 'applications' / ENTRY
        check_entry(launcher)
        atomic_write(path, launcher.read_bytes())
    else:
        path.unlink(missing_ok=True)


def install_integration(source, autostart):
    source = Path(source).resolve(strict=True)
    target = Path.home() / 'Applications/BaseusPresenter.AppImage'
    launcher = data_root() / 'applications' / ENTRY
    automatic = config_root() / 'autostart' / ENTRY
    receipt = read_receipt()
    if not isinstance(receipt, dict):
        receipt = {}
    if target.is_symlink() or (target.exists() and target != source and
                              receipt.get('sha256') != digest(target)):
        raise ValueError(tr('O destino contém um arquivo que não foi criado por este assistente: {0}', target))
    for path in (launcher, automatic):
        check_entry(path)
    if autostart and desktop_autostart_enabled(automatic.parent / 'baseus-presenter.desktop'):
        raise ValueError(tr('Existe um início automático da instalação anterior. Desative-o nas configurações da sessão antes de habilitar o AppImage.'))
    icon = data_root() / 'baseus_presenter/appimage.png'
    for path in (icon, receipt_path()):
        if path.is_symlink():
            raise ValueError(tr('O destino não pode ser um link simbólico: {0}', path))
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    if target != source:
        fd, temporary = tempfile.mkstemp(prefix='.baseus-', dir=target.parent)
        os.close(fd)
        try:
            shutil.copyfile(source, temporary)
            os.chmod(temporary, 0o755)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
    text = ('[Desktop Entry]\nType=Application\nName=Baseus Presenter (AppImage)\n'
            f'Exec={desktop_quote(target)}\nIcon={icon}\nTerminal=false\n'
            f'Categories=Utility;\nStartupNotify=false\n{MARKER}\n')
    outputs = {
        icon: (Path(__file__).parent / 'resources/baseus-presenter.png').read_bytes(),
        launcher: text.encode(), automatic: text.encode() if autostart else None,
        receipt_path(): json.dumps({'schema': 1, 'sha256': digest(temporary or target)}).encode(),
    }
    changed = []
    try:
        for path, contents in outputs.items():
            previous = path.read_bytes() if path.exists() else None
            if contents is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, contents)
            changed.append((path, previous))
        # Replace the executable only after all integration files are ready.
        if temporary:
            os.replace(temporary, target)
    except BaseException:
        for path, previous in reversed(changed):
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                atomic_write(path, previous)
        raise
    finally:
        if temporary:
            Path(temporary).unlink(missing_ok=True)
    return target


def remove_integration():
    target = Path.home() / 'Applications/BaseusPresenter.AppImage'
    receipt = read_receipt()
    for path in (data_root() / 'applications' / ENTRY, config_root() / 'autostart' / ENTRY):
        check_entry(path)
    if target.is_symlink() or (target.exists() and
            (not isinstance(receipt, dict) or receipt.get('sha256') != digest(target))):
        raise ValueError(tr('O AppImage instalado foi modificado. Remova o arquivo manualmente para preservá-lo.'))
    for path in (data_root() / 'applications' / ENTRY, config_root() / 'autostart' / ENTRY,
                 data_root() / 'baseus_presenter/appimage.png', receipt_path(),
                 config_root() / 'baseus_presenter/appimage-setup.json', target):
        path.unlink(missing_ok=True)


def prepare_appimage():
    warning = None
    if usb_configuration_needed():
        configure_usb()
        warning = tr('Acesso USB configurado. Reconecte o receptor Baseus.')
    install_integration(os.environ['APPIMAGE'], autostart=appimage_autostart_enabled())
    supported, _message = session_support()
    if supported and os.environ.get('XDG_SESSION_TYPE') == 'wayland':
        from .gnome_extension import prepare_wayland_extension
        extension_warning = prepare_wayland_extension()
        if extension_warning:
            warning = (warning or '') + '\n' + extension_warning
    marker = config_root() / 'baseus_presenter/appimage-setup.json'
    atomic_write(marker, json.dumps(setup_identity()).encode())
    return warning


def show_setup(parent=None):
    from PyQt5.QtCore import QThread, QTimer, Qt
    from PyQt5.QtGui import QIcon
    from PyQt5.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
    from .gui_style import STYLE

    class SetupDialog(QDialog):
        def reject(self):
            if not self.worker or not self.worker.isRunning():
                super().reject()

        def closeEvent(self, event):
            if self.worker and self.worker.isRunning():
                event.ignore()
            else:
                super().closeEvent(event)

    dialog = SetupDialog(parent)
    dialog.worker = None
    dialog.setWindowTitle(tr('Preparando Baseus Presenter — AppImage'))
    dialog.setWindowIcon(QIcon(str(Path(__file__).parent / 'resources/baseus-presenter.png')))
    dialog.setStyleSheet(STYLE)
    dialog.setMinimumWidth(560)
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(16)
    _supported, message = session_support()
    for content in (tr('Preparando seu Baseus Presenter'),
                    tr('X11: diversas distribuições Linux, conforme os requisitos do pacote.\nWayland: somente GNOME 46, com suporte experimental.'), message):
        label = QLabel(content)
        label.setWordWrap(True)
        label.setTextFormat(Qt.PlainText)
        if content == tr('Preparando seu Baseus Presenter'):
            label.setObjectName('heading')
        layout.addWidget(label)
    status = QLabel(tr('Preparando automaticamente o acesso USB e o atalho. A senha será solicitada somente se forem necessárias permissões administrativas.'))
    status.setWordWrap(True)
    status.setTextFormat(Qt.PlainText)
    layout.addWidget(status)
    buttons = QHBoxLayout()
    cancel = QPushButton(tr('Cancelar'))
    cancel.clicked.connect(dialog.reject)
    skip = QPushButton(tr('Abrir sem configurar'))
    skip.clicked.connect(dialog.accept)
    retry = QPushButton(tr('Tentar novamente'))
    for button in (cancel, skip, retry):
        buttons.addWidget(button)
    skip.hide()
    retry.hide()
    layout.addLayout(buttons)

    class SetupWorker(QThread):
        def run(self):
            self.error = None
            self.warning = None
            try:
                self.warning = prepare_appimage()
            except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
                self.error = str(error)

    def finished():
        worker = dialog.worker
        cancel.setEnabled(True)
        if worker.error:
            status.setText(worker.error)
            skip.show()
            retry.show()
            return
        if worker.warning:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.information(dialog, tr('Configuração do AppImage'), worker.warning.strip())
        dialog.accept()

    def configure():
        worker = SetupWorker(dialog)
        worker.finished.connect(finished)
        dialog.worker = worker
        cancel.setEnabled(False)
        skip.hide()
        retry.hide()
        status.setText(tr('Preparando automaticamente o acesso USB e o atalho. A senha será solicitada somente se forem necessárias permissões administrativas.'))
        worker.start()

    retry.clicked.connect(configure)
    QTimer.singleShot(0, configure)
    try:
        return dialog.exec_() == QDialog.Accepted
    finally:
        # Application shutdown/SIGTERM can end exec_ without calling reject().
        if dialog.worker:
            dialog.worker.wait()


def setup_identity():
    return {'schema': 2, 'version': (Path(__file__).resolve().parents[1] / 'version').read_text().strip(),
            'session': os.environ.get('XDG_SESSION_TYPE'),
            'desktop': os.environ.get('XDG_CURRENT_DESKTOP')}


def needs_setup():
    try:
        value = json.loads((config_root() / 'baseus_presenter/appimage-setup.json').read_text())
        return value != setup_identity() or usb_configuration_needed()
    except (OSError, ValueError):
        return True
