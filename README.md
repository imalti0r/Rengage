# Rengage

**English** · [简体中文](docs/readme/zh-Hans.md) · [繁體中文](docs/readme/zh-Hant.md) · [日本語](docs/readme/ja.md) · [한국어](docs/readme/ko.md) · [Français](docs/readme/fr.md) · [Deutsch](docs/readme/de.md) · [Español](docs/readme/es.md) · [Italiano](docs/readme/it.md) · [Português](docs/readme/pt.md)

A native Windows port of **Fire Emblem Engage 2.0.0** — no emulator, no Switch required.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**[Download the Windows installer](https://github.com/imalti0r/Rengage/releases/latest)** · [Install guide](docs/installing-engage.md) · [Report a bug](https://github.com/imalti0r/Rengage/issues/new) · [Build from source](docs/building-engage.md)

![The launcher: Play Engage, with the display, mods and saves summary](docs/screenshots/launcher.png)

## What this is

The game's ARM64 code is translated to C and compiled for your PC, so Engage runs natively on Windows with your own copy of the game. There is no emulator layer.

**Verified on the real game:** the opening movie, the title screen, the first battle with attack cutscenes, exploration, menus, audio, keyboard and mouse, gamepad, the Chinese localisation, and 4K output with DLSS.

Later chapters, long sessions and every graphics effect have not been checked. Back up your saves.

## What works

- **Keyboard and mouse**, with the game's own button prompts redrawn as PC keys — white prompts on the field, blue prompts in the menus. Set **F1 → Controls → Button prompts** to follow your input device.
- **NVIDIA DLSS** at DLAA, Quality, Balanced, Performance and Ultra Performance, plus FSR 1 and bilinear scaling. The performance overlay reports the resolution you chose, the real 3D render size and the DLSS mode with its ratio. NVIDIA's Streamline DLLs are not bundled: **Settings → Download DLSS files** fetches them into `upscalers\streamline` for you.
- **Resolution up to 4K**, with a 3D render scale from 25 % to 200 % typed by hand.
- **RomFS mods**, save backups, and a launcher that checks for its own updates.
- **Ten interface languages** in the launcher and installer. Use the globe at the bottom left of either window. They follow Windows on first launch and remember your choice. Choose the F1 menu and performance overlay language under **F1 → Menu → Menu language**. These ten languages and Russian are available. Auto follows Windows. This leaves game text and voices unchanged.

![Settings: window mode, DLSS mode, render scale, button prompts](docs/screenshots/settings.png)

## Installing

1. Download `Rengage-Setup-windows.zip` from [Releases](https://github.com/imalti0r/Rengage/releases/latest) and extract it, keeping its folders together.
2. Open **Rengage-Launcher.exe** and choose **Setup/Update**.
3. Select your base game, the **2.0.0** update, your keys and an extracted firmware folder. Both DLCs are optional. A merged XCI can supply the base game, update and included DLC. You still need your keys and firmware.
4. Pick an empty install folder with **40 GiB free** and click **Install Engage**.

Setup builds the game on your PC and leaves your dumps untouched. The first build takes 20–60 minutes. Afterwards use the `Rengage-Launcher.exe` inside your game folder; keep its `.launcher` folder with the game.

The game is not included. You need your own base game, 2.0.0 update, keys and firmware.

## Playing

**F1** opens the in-game settings: picture, game, sound, controls, menu, advanced and mods. **Tab** opens the exploration menu in game.

- **Window size is the game resolution.** Change it in **F1 → Screen**, or in the launcher's settings. It applies on the next start — Engage allocates its display buffers once at launch.
- **DLSS mode and render scale apply immediately**, no restart.
- Saves live in `profile/save` inside your install folder; back them up from the launcher.
- **90 and 120 FPS are experimental.** Switch back to 30 or 60 FPS if you encounter issues.

## Updates

To update manually, select your existing game folder in Setup, leave the file fields empty and click **Update Engage**.

The launcher checks for a newer release when it opens; **Settings → Check for updates** checks on demand. An update downloads, verifies its checksum, and restarts the launcher. Saves, mods and settings are kept.

## Building from source

See [the build guide](docs/building-engage.md). Source builds need MSYS2 UCRT64 Clang, Python 3.12 and 3.14, and the .NET SDK; the setup ZIP already contains what players need.

Settings are in `engage.ini`, logs in `logs/engage.log` next to the executable.

## Helping out

[Open an issue](https://github.com/imalti0r/Rengage/issues/new) with your version, GPU and driver, what you were doing and how to reproduce it. Check logs for personal paths before sharing.

Please don't upload game files, keys, firmware, saves, extracted assets or generated game code. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Credits and license

The port's code is under the [MIT License](LICENSE). Dependencies keep their own licenses; Nintendo game content is not covered. This is an independent fan project, not affiliated with Nintendo or Intelligent Systems. Fire Emblem and Nintendo Switch are their respective owners' trademarks.

Upstream projects and their credits are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
