## Rengage 0.1.0 — first official release

Rengage is a native Windows port of **Fire Emblem Engage 2.0.0**: the game's ARM64 code is translated to C and compiled on your PC, with no emulator layer. The project was previously called Engage PC Recomp; it now lives at <https://github.com/imalti0r/Rengage>.

### What is in this release

- **A new launcher and setup wizard**, sharing one midnight-navy and antique-gold design with a left navigation rail (Home, Mods, Saves, Settings, Setup / Update). The Home page shows the display summary, enabled mod count and save shortcuts. Setup accepts a combined cartridge dump (merged XCI) or the base game and 2.0.0 update separately, with the DLC files behind **Optional extras (DLC)**.
- **Launcher and setup in English and 简体中文.**
- **NVIDIA DLSS** at DLAA, Quality, Balanced, Performance and Ultra Performance, plus FSR 1 and bilinear scaling. 4K output, live DLSS mode and render-scale changes, and a hand-typed 3D render scale of 25–200 %.
- **Keyboard and mouse** support with the game's own button prompts redrawn as PC keys (white on the field, blue in menus), plus gamepad support and the Chinese localisation.
- **RomFS mods** with import, search, filters and per-mod details; save backups; and a launcher that checks for its own updates.
- **The verified milestone:** opening movie, title screen, character preview, the first battle with attack cutscenes, post-battle exploration, menus and audio. Save/load and later chapters are not part of that list.

### Still untested

Later chapters, long sessions, save/load and every graphics effect have not been checked. This is still an early release: back up your saves and report problems with logs.

### Requirements

- Windows 10/11 x64, an x86-64-v3 (AVX2) CPU, a Vulkan 1.3 GPU with a current driver, and 40 GiB free for setup.
- Your own Fire Emblem Engage base game and 2.0.0 update, your console keys (`prod.keys`; optional `title.keys`), and an extracted firmware folder. Both DLCs are optional.
- DLSS needs an RTX card and the NVIDIA Streamline DLLs (`sl.interposer.dll`, `sl.common.dll`, `sl.dlss.dll`, `nvngx_dlss.dll`, `NvLowLatencyVk.dll`) placed in `upscalers\streamline\` inside the install folder.

### Installing

1. Download `Rengage-Setup-windows.zip` and extract the entire ZIP, keeping its folders together.
2. Run `Rengage-Launcher.exe` and choose **Setup / Update**.
3. Select your files and an empty install folder, then click **Install Engage**. The first build takes 20–60 minutes.

The setup package is not code-signed; compare its SHA-256 with `SHA256SUMS`. If you used an earlier alpha, choose the same game folder in Setup / Update to update it; saves and settings are kept.
