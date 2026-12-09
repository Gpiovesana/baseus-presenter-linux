# AppImage do Baseus Presenter

Distribuição em preparação; nenhum AppImage foi publicado por esta mudança.

## Uso

1. Baixe o AppImage da arquitetura correta. Se necessário, nas propriedades do
   arquivo, permita sua execução como programa; abra-o pelo gerenciador de arquivos.
2. A primeira abertura prepara automaticamente o acesso USB, guarda uma cópia em
   `~/Applications` e cria o atalho no menu. Não pergunta se deseja instalar.
3. A autenticação administrativa só aparece se a preparação USB for necessária. Reconecte o
   receptor após essa etapa. O aplicativo roda como usuário comum.
4. No GNOME 46 Wayland, a extensão pode exigir sair e entrar na sessão.
5. O início automático é opcional, na página **Configurações** do aplicativo.

Se a autenticação for cancelada ou ocorrer um erro, é possível tentar novamente
ou abrir sem a configuração. A conclusão só é registrada após o sucesso.

**X11:** diversas distribuições Linux, conforme os requisitos e os testes do pacote.
**Wayland:** suporte experimental somente no GNOME 46; outros compositores não
são suportados nesta versão. AppImage não elimina as restrições do compositor.

O pacote inclui Python, Qt, captura de áudio, Vosk e Argos. Modelos de voz e
tradução continuam sendo adicionados pela interface, fora do AppImage. As
configurações e os modelos existentes são preservados. Sistemas sem polkit/agente
gráfico não conseguem aplicar a configuração USB pelo assistente. Os comandos
`udevadm` e `modprobe` também precisam estar disponíveis no sistema.

Se esses dois comandos estiverem ausentes, a preparação identifica a distribuição
por `/etc/os-release` e instala apenas os componentes que faltam:

| Família | Gerenciador | Componentes possíveis |
| --- | --- | --- |
| Debian, Ubuntu, Zorin, Kali e derivados | apt-get | udev, kmod |
| Arch e derivados | pacman | systemd, kmod |
| Fedora e derivados | dnf | systemd-udev, kmod |
| openSUSE | zypper | udev, kmod |

Não usa sudo, não mistura repositórios de distribuições e não instala Python/Qt
pelo gerenciador do sistema. No Arch não sincroniza a base isoladamente nem faz
uma atualização completa automática; se a instalação falhar por sistema desatualizado,
informa o erro para o usuário. Famílias desconhecidas não recebem comandos genéricos.
Para obter autenticação gráfica, polkit/pkexec e um agente da sessão precisam
existir previamente; não há como o programa conceder privilégios a si mesmo.
A operação privilegiada não é encerrada por um tempo limite do aplicativo, para
não interromper uma transação do gerenciador de pacotes. A interface permanece
responsiva enquanto aguarda a conclusão ou o cancelamento da autenticação.

O runtime moderno inclui sua biblioteca FUSE; ainda precisa de acesso a `/dev/fuse`.
Ambientes sem FUSE podem usar a alternativa `APPIMAGE_EXTRACT_AND_RUN=1`, mas esse
modo não substitui as permissões USB nem garante compatibilidade do desktop.

## Atualização e remoção

Na primeira versão, Atualizar abre a página oficial para baixar o novo AppImage.
Abra o arquivo novo e use **Configurar AppImage…** para atualizar a cópia/atalho.
Não usa `updater.sh`, não exige terminal e não encerra a versão em execução.

**Remover integração do AppImage…** retira a cópia gerenciada, seu atalho e seu
início automático. Preserva configurações, modelos, regra USB e extensão GNOME.
O arquivo originalmente baixado pode ser apagado manualmente. A instalação antiga
por script não é removida nem substituída. Não habilite dois inícios automáticos.

## Build (desenvolvimento)

Use um ambiente Python com `requirements.txt`, PyInstaller 6 e **PyTorch CPU**.
Não altere a `.venv` em uso para trocar PyTorch; use um ambiente de build separado.
Baixe `appimagetool` do projeto oficial AppImage e execute:

```bash
python tools/build_appimage.py --appimagetool /caminho/appimagetool.AppImage
```

Saídas em `dist/`: AppImage, SHA-256 e registro de Python/glibc/arquitetura. A
ferramenta usa a arquitetura do computador de build, sem compilação cruzada.

**Compatibilidade não é universal:** o primeiro build local usa Zorin 18,
Python 3.12 e glibc 2.39 (x86_64). Portanto não deve ser anunciado como compatível
com distros que usam uma glibc mais antiga. Para distribuir amplamente, gerar em
uma base mais antiga e testar em Debian/Ubuntu, Fedora e Arch, com hardware real.
Isso também vale para plugins Qt, áudio, polkit e integração GNOME.

Referências: [PyInstaller](https://pyinstaller.org/en/stable/spec-files.html),
[appimagetool](https://github.com/AppImage/appimagetool),
[runtime AppImage](https://github.com/AppImage/type2-runtime).
