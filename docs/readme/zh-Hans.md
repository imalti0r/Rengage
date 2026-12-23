# Rengage

[English](../../README.md) · **简体中文** · [繁體中文](zh-Hant.md) · [日本語](ja.md) · [한국어](ko.md) · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

**Fire Emblem Engage 2.0.0** 的 Windows 原生移植版。安装器会在你的电脑上把游戏的 ARM64 代码转换成 C 并编译，运行时无需模拟器。

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[下载 Windows 安装包](https://github.com/imalti0r/Rengage/releases/latest) · [安装指南](../installing-engage.md) · [反馈问题](https://github.com/imalti0r/Rengage/issues/new) · [从源码构建](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## 开始之前

你需要自己准备游戏本体、2.0.0 更新、密钥和解包后的固件。发布包不含游戏。请先备份存档。

已在实机验证开场动画、标题画面、第一场战斗及攻击动画、探索、菜单、音频、键鼠、手柄、简体中文和 4K DLSS 输出。后续章节、长时间运行及部分画面效果仍待验证。

## 安装

1. 完整解压 `Rengage-Setup-windows.zip`，保留目录结构。打开 `Rengage-Launcher.exe`，在左下角的地球图标切换语言，然后选择 **安装与更新**。
2. 选择合并 XCI，或分别提供本体与 2.0.0 更新。两个 DLC 均为可选。两种方式都需要选择 `prod.keys` 和解包后的固件 NCA 文件夹。
3. 选择至少有 **40 GiB** 可用空间的空文件夹，点击 **安装 Engage**。首次构建约需 20–60 分钟，原始文件保持不变。
4. 完成后请使用游戏目录内的 `Rengage-Launcher.exe`，并保留同目录的 `.launcher`。已有安装可选择原目录，保持文件栏为空，点击 **更新 Engage**。

## 游玩与设置

启动器与安装器共用 10 种界面语言。首次启动跟随 Windows 显示语言，之后记住你的选择。在 **F1 → 菜单 → 菜单语言** 中可以单独设置菜单和性能浮层的语言。除上述 10 种语言外，还支持俄语。选择“自动”可跟随 Windows，不影响游戏文本和语音。

- **F1** 打开游戏内设置，**Tab** 打开探索菜单。按键提示可跟随输入设备，场景中为白色，菜单中为蓝色。
- 窗口尺寸决定游戏分辨率，最高 4K，重启生效。3D 渲染比例可手动设为 25%–200%。90 和 120 FPS 属于实验选项，遇到异常请切回 30 或 60 FPS。
- 支持双线性、FSR 1 和 DLSS。通过 **设置 → 下载 DLSS 文件** 获取未随包分发的 NVIDIA Streamline DLL，保存到 `upscalers\streamline`。DLSS 模式和渲染比例可即时调整。
- 启动器可管理 RomFS 模组并备份 `profile/save` 下的存档。设置保存在 `engage.ini`，日志位于 `logs/engage.log`。

![Rengage · 游玩与设置](../screenshots/settings.png)

## 更新与贡献

启动时自动检查更新，也可选择 **设置 → 检查更新**。启动器校验下载文件后重启，保留存档、模组和设置。

源码构建需要 MSYS2 UCRT64 Clang、Python 3.12 和 3.14 以及 .NET SDK。安装包已包含玩家所需工具。

反馈时请提供版本、显卡、驱动和复现步骤，分享日志前请删除个人路径。请勿上传游戏文件、密钥、固件、存档、提取资源或生成的游戏代码。

本项目由爱好者独立开发，与 Nintendo 或 Intelligent Systems 无隶属关系。MIT 许可仅适用于移植代码。依赖项保留各自许可，任天堂游戏内容不在许可范围内。商标归各自所有者所有。

[贡献指南](../../CONTRIBUTING.md) · [第三方声明与致谢](../../THIRD_PARTY_NOTICES.md)
