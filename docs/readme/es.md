# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · **Español** · [Italiano](it.md) · [Português](pt.md)

Versión nativa de **Fire Emblem Engage 2.0.0** para Windows. El instalador traduce a C el código ARM64 de tu copia del juego y lo compila en tu PC. No necesitas emulador.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Descargar para Windows](https://github.com/imalti0r/Rengage/releases/latest) · [Guía de instalación](../installing-engage.md) · [Informar de un error](https://github.com/imalti0r/Rengage/issues/new) · [Compilar desde el código fuente](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## Antes de empezar

Prepara tu juego base, la actualización 2.0.0, tus claves y el firmware extraído. El juego no está incluido. Haz una copia de seguridad de tus partidas.

Se probaron la introducción, la pantalla de título, el primer combate y sus animaciones, la exploración, los menús, el audio, el teclado y ratón, el mando, el chino simplificado y la salida 4K con DLSS. Quedan por comprobar los capítulos posteriores, las sesiones largas y algunos efectos gráficos.

## Instalación

1. Extrae todo el contenido de `Rengage-Setup-windows.zip` sin cambiar las carpetas. Abre `Rengage-Launcher.exe`, elige el idioma en el globo de abajo a la izquierda y pulsa **Instalar / Act.**
2. Selecciona un XCI combinado o indica por separado el juego base y la actualización 2.0.0. Ambos DLC son opcionales. En los dos casos selecciona `prod.keys` y la carpeta NCA del firmware extraído.
3. Elige una carpeta vacía en una unidad con **40 GiB libres** y pulsa **Instalar Engage**. La primera compilación tarda entre 20 y 60 minutos y conserva los originales.
4. Después usa `Rengage-Launcher.exe` en la carpeta del juego y conserva `.launcher`. Para actualizar una instalación existente, elige su carpeta, deja vacíos los campos de archivos y pulsa **Actualizar Engage**.

## Juego y ajustes

El lanzador y el instalador comparten diez idiomas. Al principio usan el idioma de Windows y después recuerdan tu elección. En **F1 → Menú → Idioma del menú**, elige el idioma del menú y del panel de rendimiento. Además de los diez idiomas anteriores, puedes elegir el ruso. El modo automático usa el idioma de Windows. Los textos y las voces del juego no cambian.

- **F1** abre los ajustes del juego y **Tab** el menú de exploración. Los iconos se pueden adaptar al dispositivo de entrada. Son blancos en el campo y azules en los menús.
- El tamaño de ventana determina la resolución, hasta 4K, al reiniciar. La escala 3D va del 25 al 200 %. Los modos de 90 y 120 FPS son experimentales. Si hay problemas, vuelve a 30 o 60 FPS.
- Se admiten el escalado bilineal, FSR 1 y DLSS. **Ajustes → Descargar DLSS** guarda las DLL de NVIDIA Streamline, distribuidas por separado, en `upscalers\streamline`. El modo DLSS y la escala se aplican al instante.
- Desde el lanzador puedes gestionar mods RomFS y hacer copias de `profile/save`. Los ajustes están en `engage.ini` y el registro en `logs/engage.log`.

![Rengage · Juego y ajustes](../screenshots/settings.png)

## Actualizaciones y colaboración

El lanzador busca actualizaciones al abrirse o desde **Ajustes → Buscar actualizaciones**. Verifica la descarga y se reinicia sin perder partidas, mods ni ajustes.

Para compilar necesitas MSYS2 UCRT64 Clang, Python 3.12 y 3.14 y el SDK de .NET. El ZIP ya incluye las herramientas para jugar.

Indica la versión, GPU, controlador y pasos para reproducir el problema. Oculta rutas personales en los registros. No publiques archivos del juego, claves, firmware, partidas, recursos extraídos ni código generado.

Proyecto independiente de aficionados sin relación con Nintendo ni Intelligent Systems. La licencia MIT cubre el código de la adaptación. Las dependencias mantienen sus licencias y el contenido del juego queda excluido. Las marcas pertenecen a sus titulares.

[Cómo colaborar](../../CONTRIBUTING.md) · [Licencias y agradecimientos](../../THIRD_PARTY_NOTICES.md)
