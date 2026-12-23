# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · **Italiano** · [Português](pt.md)

Versione nativa di **Fire Emblem Engage 2.0.0** per Windows. Il programma di installazione traduce in C il codice ARM64 della tua copia del gioco e lo compila sul PC. Non serve un emulatore.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Scarica per Windows](https://github.com/imalti0r/Rengage/releases/latest) · [Guida all’installazione](../installing-engage.md) · [Segnala un problema](https://github.com/imalti0r/Rengage/issues/new) · [Compila dai sorgenti](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## Prima di iniziare

Prepara il gioco base, l’aggiornamento 2.0.0, le tue chiavi e il firmware estratto. Il gioco non è incluso. Fai una copia dei salvataggi.

Sono stati provati il filmato introduttivo, la schermata del titolo, la prima battaglia con le animazioni di attacco, l’esplorazione, i menu, l’audio, la tastiera e il mouse, il controller, il cinese semplificato e il 4K con DLSS. Restano da verificare i capitoli successivi, le sessioni lunghe e alcuni effetti grafici.

## Installazione

1. Estrai tutto `Rengage-Setup-windows.zip` mantenendo la struttura delle cartelle. Apri `Rengage-Launcher.exe`, scegli la lingua dal globo in basso a sinistra e premi **Installa / Agg.**
2. Scegli un XCI combinato o indica separatamente il gioco base e l’aggiornamento 2.0.0. Entrambi i DLC sono facoltativi. In ogni caso seleziona `prod.keys` e la cartella NCA del firmware estratto.
3. Scegli una cartella vuota su un disco con **40 GiB liberi** e premi **Installa Engage**. La prima compilazione dura 20–60 minuti e lascia intatti i file originali.
4. Da quel momento usa `Rengage-Launcher.exe` nella cartella di gioco e conserva `.launcher`. Per aggiornare una copia esistente, scegli la stessa cartella, lascia vuoti i campi dei file e premi **Aggiorna Engage**.

## Gioco e impostazioni

Il launcher e il programma di installazione condividono dieci lingue. Al primo avvio usano la lingua di Windows, poi ricordano la tua scelta. In **F1 → Menu → Lingua del menu** puoi scegliere la lingua del menu e del pannello prestazioni. Oltre alle dieci lingue elencate è disponibile il russo. La modalità automatica segue Windows. I testi e le voci del gioco rimangono invariati.

- **F1** apre le impostazioni di gioco e **Tab** il menu di esplorazione. Le icone possono seguire il dispositivo di input. Sono bianche sul campo e blu nei menu.
- Le dimensioni della finestra determinano la risoluzione, fino al 4K, al riavvio. La scala 3D va dal 25 al 200%. Le modalità a 90 e 120 FPS sono sperimentali. In caso di problemi torna a 30 o 60 FPS.
- Sono disponibili il filtro bilineare, FSR 1 e DLSS. **Impostazioni → Scarica DLSS** salva in `upscalers\streamline` le DLL NVIDIA Streamline distribuite separatamente. Modalità DLSS e scala si applicano subito.
- Il launcher gestisce le mod RomFS e crea copie dei salvataggi in `profile/save`. Le impostazioni sono in `engage.ini` e il registro in `logs/engage.log`.

![Rengage · Gioco e impostazioni](../screenshots/settings.png)

## Aggiornamenti e contributi

Il launcher cerca aggiornamenti all’avvio o da **Impostazioni → Cerca aggiornamenti**. Verifica il download e si riavvia mantenendo salvataggi, mod e impostazioni.

Per compilare servono MSYS2 UCRT64 Clang, Python 3.12 e 3.14 e l’SDK .NET. Lo ZIP include gli strumenti necessari per giocare.

Indica versione, GPU, driver e passaggi per riprodurre il problema. Rimuovi i percorsi personali dai registri. Non pubblicare file di gioco, chiavi, firmware, salvataggi, risorse estratte o codice generato.

Progetto indipendente di appassionati senza affiliazione a Nintendo o Intelligent Systems. La licenza MIT copre il codice del porting. Le dipendenze mantengono le loro licenze e i contenuti del gioco sono esclusi. I marchi appartengono ai rispettivi titolari.

[Come contribuire](../../CONTRIBUTING.md) · [Licenze e ringraziamenti](../../THIRD_PARTY_NOTICES.md)
