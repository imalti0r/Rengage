# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · **Português**

Versão nativa de **Fire Emblem Engage 2.0.0** para Windows. O instalador traduz o código ARM64 da sua cópia do jogo para C e o compila no seu PC. Você pode jogar sem emulador.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Baixar para Windows](https://github.com/imalti0r/Rengage/releases/latest) · [Guia de instalação](../installing-engage.md) · [Relatar um problema](https://github.com/imalti0r/Rengage/issues/new) · [Compilar o código-fonte](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## Antes de começar

Prepare o jogo base, a atualização 2.0.0, suas chaves e o firmware extraído. O jogo não está incluído. Faça um backup das suas partidas.

Os testes cobriram a abertura, a tela inicial, a primeira batalha e suas animações de ataque, a exploração, os menus, o áudio, o teclado e o mouse, o controle, o chinês simplificado e a saída 4K com DLSS. Capítulos posteriores, sessões longas e alguns efeitos gráficos ainda precisam de testes.

## Instalação

1. Extraia todo o conteúdo de `Rengage-Setup-windows.zip` mantendo a estrutura das pastas. Abra `Rengage-Launcher.exe`, escolha o idioma pelo globo no canto inferior esquerdo e clique em **Instalar / Atual.**
2. Escolha um XCI combinado ou selecione o jogo base e a atualização 2.0.0 separadamente. Os dois DLCs são opcionais. Em ambos os casos, selecione `prod.keys` e a pasta NCA do firmware extraído.
3. Escolha uma pasta vazia em uma unidade com **40 GiB livres** e clique em **Instalar Engage**. A primeira compilação leva de 20 a 60 minutos e mantém os originais intactos.
4. Depois, use `Rengage-Launcher.exe` na pasta do jogo e mantenha `.launcher` nela. Para atualizar uma instalação existente, selecione a mesma pasta, deixe os campos de arquivo vazios e clique em **Atualizar Engage**.

## Jogo e configurações

O inicializador e o instalador compartilham dez idiomas. No primeiro uso, seguem o idioma de exibição do Windows. Depois, lembram sua escolha. Em **F1 → Menu → Idioma do menu**, escolha o idioma do menu e do painel de desempenho. Além dos dez idiomas acima, você pode escolher o russo. O modo automático segue o idioma do Windows. Os textos e as vozes do jogo não mudam.

- **F1** abre as configurações do jogo e **Tab** abre o menu de exploração. Os ícones podem acompanhar o dispositivo de entrada. Eles ficam brancos em campo e azuis nos menus.
- O tamanho da janela determina a resolução, até 4K, ao reiniciar. A escala 3D vai de 25 a 200%. Os modos de 90 e 120 FPS são experimentais. Se houver problemas, volte para 30 ou 60 FPS.
- Há suporte a ampliação bilinear, FSR 1 e DLSS. **Configurações → Baixar DLSS** salva as DLLs NVIDIA Streamline, distribuídas separadamente, em `upscalers\streamline`. O modo DLSS e a escala são aplicados imediatamente.
- Use o inicializador para gerenciar mods RomFS e fazer backup das partidas em `profile/save`. As configurações ficam em `engage.ini` e o registro em `logs/engage.log`.

![Rengage · Jogo e configurações](../screenshots/settings.png)

## Atualizações e contribuições

O inicializador procura atualizações ao abrir ou em **Configurações → Verificar atualizações**. Ele verifica o download e reinicia mantendo partidas, mods e configurações.

Para compilar, instale MSYS2 UCRT64 Clang, Python 3.12 e 3.14 e o SDK do .NET. O ZIP já inclui as ferramentas para jogar.

Informe a versão, a GPU, o driver e os passos para reproduzir o problema. Remova caminhos pessoais dos registros. Não publique arquivos do jogo, chaves, firmware, partidas, recursos extraídos ou código gerado.

Projeto independente de fãs sem vínculo com a Nintendo ou a Intelligent Systems. A licença MIT cobre o código da adaptação. As dependências mantêm suas licenças e o conteúdo do jogo fica de fora. As marcas pertencem aos respectivos titulares.

[Como contribuir](../../CONTRIBUTING.md) · [Licenças e agradecimentos](../../THIRD_PARTY_NOTICES.md)
