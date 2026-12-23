# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · **日本語** · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

**Fire Emblem Engage 2.0.0** の Windows ネイティブ移植版です。お手持ちのゲームの ARM64 コードを PC 上で C に変換してコンパイルするため、エミュレーターは不要です。

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Windows 版をダウンロード](https://github.com/imalti0r/Rengage/releases/latest) · [インストールガイド](../installing-engage.md) · [不具合を報告](https://github.com/imalti0r/Rengage/issues/new) · [ソースからビルド](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## 始める前に

本編、更新データ 2.0.0、キー、展開済みファームウェアをご用意ください。ゲームは同梱されていません。セーブデータは事前にバックアップしてください。

オープニング、タイトル画面、最初の戦闘と攻撃演出、探索、メニュー、音声、キーボードとマウス、ゲームパッド、簡体字中国語、DLSS での 4K 出力を確認しました。後半の章や長時間の動作、一部の描画効果は未検証です。

## インストール

1. `Rengage-Setup-windows.zip` をフォルダー構成ごと展開します。`Rengage-Launcher.exe` を開き、左下の地球アイコンで言語を選んで **インストール / 更新** を押します。
2. 統合 XCI、または本編と更新 2.0.0 を個別に指定します。2 つの DLC は任意です。どちらの場合も `prod.keys` と展開済みのファームウェア NCA フォルダーを指定してください。
3. **40 GiB** 以上の空きがある空のフォルダーを選び、**Engage をインストール** を押します。初回は約 20～60 分かかります。元のファイルは変更されません。
4. 以降はゲームフォルダー内の `Rengage-Launcher.exe` を使い、`.launcher` は残してください。既存の環境は同じフォルダーを選び、ファイル欄を空にして **Engage を更新** を押します。

## プレイと設定

ランチャーとインストーラーは 10 言語に対応します。初回は Windows の表示言語、その後は前回の選択を使用します。ゲームと F1 メニューの対応言語は別です。

- **F1** でゲーム内設定、**Tab** で探索メニューを開きます。入力機器に応じたキー表示はフィールドで白、メニューで青です。
- ウィンドウサイズがゲームの解像度になります。最大 4K で、変更は再起動後に反映されます。3D 解像度は 25～200% です。90 / 120 FPS は試験的な機能です。問題があれば 30 / 60 FPS に戻してください。
- バイリニア、FSR 1、DLSS に対応します。**設定 → DLSS をダウンロード** から別配布の NVIDIA Streamline DLL を `upscalers\streamline` に取得できます。DLSS モードと描画倍率はすぐに反映されます。
- ランチャーから RomFS MOD の管理と `profile/save` のバックアップができます。設定は `engage.ini`、ログは `logs/engage.log` にあります。

![Rengage · プレイと設定](../screenshots/settings.png)

## 更新と開発への参加

起動時または **設定 → 更新を確認** で更新を探します。ダウンロード後に検証して再起動します。セーブ、MOD、設定は保持されます。

ソースからのビルドには MSYS2 UCRT64 Clang、Python 3.12 と 3.14、.NET SDK が必要です。プレイに必要なツールは同梱されています。

報告にはバージョン、GPU、ドライバー、再現手順を添え、ログから個人用パスを除いてください。ゲーム、キー、ファームウェア、セーブ、抽出素材、生成コードは公開しないでください。

任天堂およびインテリジェントシステムズとは無関係のファンプロジェクトです。移植コードは MIT、依存ライブラリは各自のライセンスに従います。ゲーム内容は対象外です。商標は各所有者に帰属します。

[貢献ガイド](../../CONTRIBUTING.md) · [第三者ライセンスと謝辞](../../THIRD_PARTY_NOTICES.md)
