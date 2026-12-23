# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · **Français** · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

Portage natif de **Fire Emblem Engage 2.0.0** pour Windows. L’installateur traduit le code ARM64 de votre exemplaire en C et le compile sur votre PC. Aucun émulateur requis.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Télécharger pour Windows](https://github.com/imalti0r/Rengage/releases/latest) · [Guide d’installation](../installing-engage.md) · [Signaler un problème](https://github.com/imalti0r/Rengage/issues/new) · [Compiler les sources](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## Avant de commencer

Préparez votre jeu de base, la mise à jour 2.0.0, vos clés et le firmware extrait. Le jeu n’est pas fourni. Faites une copie de vos sauvegardes.

Les essais couvrent la cinématique d’ouverture, l’écran titre, le premier combat et ses animations, l’exploration, les menus, le son, le clavier et la souris, la manette, le chinois simplifié et la 4K avec DLSS. Les chapitres suivants, les longues sessions et certains effets restent à vérifier.

## Installation

1. Extrayez entièrement `Rengage-Setup-windows.zip` en conservant les dossiers. Ouvrez `Rengage-Launcher.exe`, choisissez votre langue avec le globe en bas à gauche et cliquez sur **Installer / MAJ**.
2. Sélectionnez un XCI fusionné ou indiquez séparément le jeu et la mise à jour 2.0.0. Les deux DLC sont facultatifs. Dans les deux cas, indiquez `prod.keys` et le dossier NCA du firmware extrait.
3. Choisissez un dossier vide sur un disque disposant de **40 GiB libres**. Cliquez sur **Installer Engage**. La première compilation prend de 20 à 60 minutes et préserve les fichiers d’origine.
4. Utilisez ensuite `Rengage-Launcher.exe` dans le dossier du jeu et conservez `.launcher`. Pour mettre à jour une installation existante, choisissez son dossier, laissez les champs de fichiers vides et cliquez sur **Mettre à jour Engage**.

## Jeu et réglages

Le lanceur et l’installateur partagent dix langues. Ils suivent d’abord la langue d’affichage de Windows, puis mémorisent votre choix. Dans **F1 → Menu → Langue du menu**, choisissez la langue du menu et du panneau de performances. Le russe s’ajoute aux dix langues ci-dessus. Le mode automatique suit Windows. Les textes et les voix du jeu restent inchangés.

- **F1** ouvre les réglages en jeu et **Tab** le menu d’exploration. Les icônes peuvent suivre le périphérique utilisé. Elles sont blanches sur le terrain et bleues dans les menus.
- La taille de la fenêtre détermine la résolution, jusqu’en 4K, au prochain lancement. L’échelle de rendu 3D va de 25 à 200 %. Les modes 90 et 120 FPS sont expérimentaux. Revenez à 30 ou 60 FPS en cas de problème.
- Le jeu propose le filtrage bilinéaire, FSR 1 et DLSS. **Paramètres → Télécharger DLSS** place les DLL NVIDIA Streamline distribuées séparément dans `upscalers\streamline`. Le mode DLSS et l’échelle de rendu changent immédiatement.
- Gérez les mods RomFS et copiez les sauvegardes de `profile/save` dans le lanceur. Les paramètres sont dans `engage.ini` et le journal dans `logs/engage.log`.

![Rengage · Jeu et réglages](../screenshots/settings.png)

## Mises à jour et contributions

Le lanceur recherche les mises à jour au démarrage ou via **Paramètres → Rechercher des mises à jour**. Il vérifie le téléchargement puis redémarre en conservant sauvegardes, mods et réglages.

Pour compiler les sources, installez MSYS2 UCRT64 Clang, Python 3.12 et 3.14 et le SDK .NET. Le ZIP contient déjà les outils nécessaires pour jouer.

Précisez la version, le GPU, le pilote et les étapes de reproduction. Masquez les chemins personnels des journaux. Ne publiez aucun fichier du jeu, clé, firmware, sauvegarde, ressource extraite ou code généré.

Projet indépendant de fans, sans affiliation à Nintendo ou Intelligent Systems. La licence MIT couvre le code du portage. Les dépendances conservent leurs licences et le contenu du jeu est exclu. Les marques appartiennent à leurs propriétaires.

[Contribuer](../../CONTRIBUTING.md) · [Licences et remerciements](../../THIRD_PARTY_NOTICES.md)
