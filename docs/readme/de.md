# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · **Deutsch** · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

Native Windows-Portierung von **Fire Emblem Engage 2.0.0**. Das Installationsprogramm übersetzt den ARM64-Code deiner Spielkopie in C und kompiliert ihn auf deinem PC. Du brauchst keinen Emulator.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Windows-Download](https://github.com/imalti0r/Rengage/releases/latest) · [Installationsanleitung](../installing-engage.md) · [Fehler melden](https://github.com/imalti0r/Rengage/issues/new) · [Aus dem Quellcode bauen](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## Vorbereitung

Halte dein Basisspiel, das Update 2.0.0, deine Schlüssel und die entpackte Firmware bereit. Das Spiel ist nicht enthalten. Sichere zuerst deine Spielstände.

Getestet wurden das Intro, der Titelbildschirm, der erste Kampf mit Angriffsanimationen, Erkundung, Menüs, Ton, Tastatur und Maus, Gamepad, vereinfachtes Chinesisch sowie 4K mit DLSS. Spätere Kapitel, lange Sitzungen und einige Grafikeffekte sind noch ungeprüft.

## Installation

1. Entpacke `Rengage-Setup-windows.zip` vollständig mit allen Unterordnern. Öffne `Rengage-Launcher.exe`, wähle unten links über die Weltkugel die Sprache und klicke auf **Setup / Update**.
2. Wähle eine kombinierte XCI oder gib Basisspiel und Update 2.0.0 einzeln an. Beide DLCs sind optional. In beiden Fällen brauchst du `prod.keys` und den NCA-Ordner der entpackten Firmware.
3. Wähle einen leeren Ordner auf einem Laufwerk mit **40 GiB freiem Speicher** und klicke auf **Engage installieren**. Der erste Build dauert etwa 20–60 Minuten. Die Originaldateien bleiben unverändert.
4. Starte danach `Rengage-Launcher.exe` im Spielordner und behalte `.launcher` dort. Für ein Update wählst du den bisherigen Ordner, lässt die Dateifelder leer und klickst auf **Engage aktualisieren**.

## Spielen und Einstellungen

Launcher und Installation unterstützen zehn Sprachen. Beim ersten Start gilt die Windows-Anzeigesprache. Danach wird deine Auswahl gespeichert. Unter **F1 → Menü → Menüsprache** wählst du die Sprache für das Menü und die Leistungsanzeige. Neben den zehn Sprachen steht auch Russisch zur Wahl. Die automatische Einstellung folgt Windows. Spieltexte und Sprachausgabe bleiben unverändert.

- **F1** öffnet die Einstellungen im Spiel, **Tab** das Erkundungsmenü. Die Tastensymbole können dem Eingabegerät folgen. Auf dem Feld sind sie weiß, in Menüs blau.
- Die Fenstergröße bestimmt beim nächsten Start die Auflösung bis 4K. Die 3D-Skalierung reicht von 25 bis 200 %. 90 und 120 FPS sind experimentell. Wechsle bei Problemen auf 30 oder 60 FPS.
- Bilineare Skalierung, FSR 1 und DLSS sind verfügbar. **Einstellungen → DLSS herunterladen** speichert die separat angebotenen NVIDIA Streamline-DLLs unter `upscalers\streamline`. DLSS-Modus und Skalierung wirken sofort.
- Der Launcher verwaltet RomFS-Mods und sichert Spielstände aus `profile/save`. Einstellungen liegen in `engage.ini`, das Protokoll unter `logs/engage.log`.

![Rengage · Spielen und Einstellungen](../screenshots/settings.png)

## Updates und Mitarbeit

Der Launcher sucht beim Start oder über **Einstellungen → Nach Updates suchen** nach Updates. Nach der Prüfung des Downloads startet er neu. Spielstände, Mods und Einstellungen bleiben erhalten.

Für einen eigenen Build brauchst du MSYS2 UCRT64 Clang, Python 3.12 und 3.14 sowie das .NET SDK. Zum Spielen enthält das ZIP bereits alle Werkzeuge.

Nenne Version, GPU, Treiber und Schritte zum Nachstellen. Entferne persönliche Pfade aus Protokollen. Lade keine Spieldateien, Schlüssel, Firmware, Spielstände, extrahierten Inhalte oder generierten Spielcode hoch.

Unabhängiges Fanprojekt ohne Verbindung zu Nintendo oder Intelligent Systems. Die MIT-Lizenz gilt für den Portierungscode. Abhängigkeiten behalten ihre Lizenzen. Spielinhalte sind ausgenommen. Marken gehören ihren jeweiligen Inhabern.

[Mitwirken](../../CONTRIBUTING.md) · [Lizenzen und Danksagungen](../../THIRD_PARTY_NOTICES.md)
