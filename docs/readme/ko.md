# Rengage

[English](../../README.md) · [简体中文](zh-Hans.md) · [繁體中文](zh-Hant.md) · [日本語](ja.md) · **한국어** · [Français](fr.md) · [Deutsch](de.md) · [Español](es.md) · [Italiano](it.md) · [Português](pt.md)

**Fire Emblem Engage 2.0.0**의 Windows 네이티브 이식판입니다. 설치 프로그램이 직접 준비한 게임의 ARM64 코드를 PC에서 C로 변환하고 컴파일하므로 에뮬레이터 없이 실행됩니다.

[![MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE)

[Windows 설치 파일 다운로드](https://github.com/imalti0r/Rengage/releases/latest) · [설치 안내](../installing-engage.md) · [문제 신고](https://github.com/imalti0r/Rengage/issues/new) · [소스 빌드](../building-engage.md)

![Rengage](../screenshots/launcher.png)

## 시작하기 전에

본편과 2.0.0 업데이트, 키, 압축을 푼 펌웨어를 직접 준비하세요. 게임은 포함되지 않습니다. 먼저 저장 데이터를 백업하세요.

오프닝, 타이틀 화면, 첫 전투와 공격 연출, 탐색, 메뉴, 오디오, 키보드와 마우스, 게임패드, 중국어 간체, DLSS 4K 출력을 확인했습니다. 후반부와 장시간 플레이, 일부 그래픽 효과는 아직 검증하지 않았습니다.

## 설치

1. `Rengage-Setup-windows.zip` 의 폴더 구조를 유지한 채 전체 압축을 풉니다. `Rengage-Launcher.exe` 를 열고 왼쪽 아래 지구본에서 언어를 선택한 다음 **설치 / 업데이트** 를 누르세요.
2. 통합 XCI를 사용하거나 본편과 2.0.0 업데이트를 따로 선택합니다. 두 DLC는 선택 사항입니다. 두 방식 모두 `prod.keys` 와 추출한 펌웨어 NCA 폴더가 필요합니다.
3. 여유 공간이 **40 GiB** 이상인 드라이브에서 빈 폴더를 선택하고 **Engage 설치** 를 누르세요. 첫 빌드에는 약 20~60분이 걸리며 원본은 유지됩니다.
4. 이후에는 게임 폴더의 `Rengage-Launcher.exe` 를 사용하고 `.launcher` 폴더를 유지하세요. 기존 설치를 업데이트하려면 같은 폴더를 고르고 파일 입력란을 비운 채 **Engage 업데이트** 를 누르세요.

## 플레이 및 설정

런처와 설치 프로그램은 10개 언어를 지원합니다. 처음에는 Windows 표시 언어를 따르고 이후에는 선택한 언어를 기억합니다. **F1 → 메뉴 → 메뉴 언어**에서 메뉴와 성능 표시 언어를 선택하세요. 위 10개 언어와 러시아어가 지원됩니다. 자동으로 설정하면 Windows 언어를 따릅니다. 게임 내 텍스트와 음성에는 영향을 주지 않습니다.

- **F1** 은 게임 내 설정, **Tab** 은 탐색 메뉴를 엽니다. 입력 장치에 따라 바뀌는 키 표시는 필드에서 흰색, 메뉴에서 파란색입니다.
- 창 크기가 게임 해상도를 결정합니다. 최대 4K이며 재시작 시 적용됩니다. 3D 렌더링 배율은 25~200%입니다. 90/120 FPS는 실험적 기능이므로 문제가 생기면 30/60 FPS로 돌아가세요.
- 이중 선형, FSR 1, DLSS를 지원합니다. **설정 → DLSS 다운로드** 에서 별도 배포되는 NVIDIA Streamline DLL을 `upscalers\streamline` 에 받으세요. DLSS 모드와 렌더링 배율은 즉시 적용됩니다.
- 런처에서 RomFS 모드를 관리하고 `profile/save` 를 백업할 수 있습니다. 설정 파일은 `engage.ini` 이며 로그는 `logs/engage.log` 에 있습니다.

![Rengage · 플레이 및 설정](../screenshots/settings.png)

## 업데이트 및 기여

시작할 때 자동으로 업데이트를 확인합니다. **설정 → 업데이트 확인** 으로도 가능합니다. 다운로드 후 검증하고 다시 시작하며 저장 데이터, 모드와 설정은 유지됩니다.

소스 빌드에는 MSYS2 UCRT64 Clang, Python 3.12 및 3.14, .NET SDK가 필요합니다. 플레이에 필요한 도구는 설치 파일에 포함됩니다.

신고 시 버전, GPU, 드라이버와 재현 단계를 적고 로그에서 개인 경로를 지워 주세요. 게임 파일, 키, 펌웨어, 저장 데이터, 추출한 리소스나 생성된 게임 코드를 올리지 마세요.

Nintendo 및 Intelligent Systems와 무관한 독립 팬 프로젝트입니다. 이식 코드는 MIT 라이선스, 의존성은 각 라이선스를 따릅니다. 게임 콘텐츠는 제외되며 상표는 각 소유자에게 귀속됩니다.

[기여 안내](../../CONTRIBUTING.md) · [외부 라이선스와 감사의 글](../../THIRD_PARTY_NOTICES.md)
