# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · **繁體中文** · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

**Fire Emblem Engage 2.0.0** 的 Windows 原生移植版。安裝器會在你的電腦上把遊戲的 ARM64 程式碼轉換成 C 並編譯，執行時無需模擬器。

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[下載 Windows 安裝包](https://github.com/imalti0r/Rengage/releases/latest) · [安裝指南](../installing-engage.md) · [回報問題](https://github.com/imalti0r/Rengage/issues/new) · [從原始碼建置](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## 開始之前

你需要自己準備遊戲本體、2.0.0 更新、金鑰和解壓縮後的韌體。安裝包不含遊戲。請先備份存檔。

已在實機驗證開場動畫、標題畫面、第一場戰鬥及攻擊動畫、探索、選單、音訊、鍵鼠、控制器、簡體中文和 4K DLSS 輸出。後續章節、長時間執行及部分畫面效果仍待驗證。

## 安裝

1. 完整解壓 `Rengage-Setup-windows.zip`，保留目錄結構。開啟 `Rengage-Launcher.exe`，在左下角的地球圖示切換語言，然後選擇 **安裝與更新**。
2. 選擇合併 XCI，或分別提供本體與 2.0.0 更新。兩個 DLC 均為可選。兩種方式都需要選擇 `prod.keys` 和解壓縮後的韌體 NCA 資料夾。
3. 選擇至少有 **40 GiB** 可用空間的空資料夾，點選 **安裝 Engage**。首次建置約需 20–60 分鐘，原始檔案保持不變。
4. 完成後請使用遊戲目錄內的 `Rengage-Launcher.exe`，並保留同目錄的 `.launcher`。已有安裝可選擇原目錄，保持檔案欄為空，點選 **更新 Engage**。

## 遊玩與設定

啟動器與安裝器共用 10 種介面語言。首次啟動跟隨 Windows 顯示語言，之後記住你的選擇。在 **F1 → 選單 → 選單語言** 中可以單獨設定選單與效能監視器的語言。除了上述 10 種語言，也支援俄語。選擇「自動」可跟隨 Windows，不影響遊戲文字和語音。

- **F1** 開啟遊戲內設定，**Tab** 開啟探索選單。按鍵提示可跟隨輸入裝置，場景中為白色，選單中為藍色。
- 視窗尺寸決定遊戲解析度，最高 4K，重啟生效。3D 渲染比例可手動設為 25%–200%。90 和 120 FPS 屬於實驗選項，遇到異常請切回 30 或 60 FPS。
- 支援雙線性、FSR 1 和 DLSS。透過 **設定 → 下載 DLSS 檔案** 獲取未隨包分發的 NVIDIA Streamline DLL，儲存到 `upscalers\streamline`。DLSS 模式和渲染比例可即時調整。
- 啟動器可管理 RomFS 模組並備份 `profile/save` 下的存檔。設定儲存在 `engage.ini`，記錄檔位於 `logs/engage.log`。

![Rengage · 遊玩與設定](../screenshots/settings.png)

## 更新與貢獻

啟動時會自動檢查更新，也可選擇 **設定 → 檢查更新**。啟動器驗證下載檔案後重啟，保留存檔、模組和設定。

原始碼建置需要 MSYS2 UCRT64 Clang、Python 3.12 和 3.14 以及 .NET SDK。安裝包已包含玩家所需工具。

回報時請提供版本、顯示卡、驅動和重現步驟，分享記錄檔前請刪除個人路徑。請勿上傳遊戲檔案、金鑰、韌體、存檔、提取資源或生成的遊戲程式碼。

本專案由愛好者獨立開發，與 Nintendo 或 Intelligent Systems 無隸屬關係。MIT 授權僅適用於移植程式碼。相依套件保留各自授權，任天堂遊戲內容不在授權範圍內。商標歸各自所有者所有。

[貢獻指南](../../CONTRIBUTING.md) · [第三方宣告與致謝](../../THIRD_PARTY_NOTICES.md)
