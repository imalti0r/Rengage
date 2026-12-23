// Windowed entry point for the bundled launcher; forward arguments without a shell.
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <wchar.h>

// If the package is incomplete, Python and its language catalogs may be unavailable.
static const wchar_t *extraction_help(void) {
    LANGID lang = GetUserDefaultUILanguage();
    switch (PRIMARYLANGID(lang)) {
    case LANG_CHINESE:
        switch (SUBLANGID(lang)) {
        case SUBLANG_CHINESE_TRADITIONAL:
        case SUBLANG_CHINESE_HONGKONG:
        case SUBLANG_CHINESE_MACAU:
            return L"請完整解壓縮安裝包，再執行 Rengage-Launcher.exe。";
        default:
            return L"请完整解压安装包后重新运行 Rengage-Launcher.exe。";
        }
    case LANG_JAPANESE: return L"ZIP 全体を展開して Rengage-Launcher.exe を再実行してください。";
    case LANG_KOREAN: return L"설치 ZIP 전체의 압축을 풀고 Rengage-Launcher.exe를 다시 실행하세요.";
    case LANG_FRENCH: return L"Extrayez tout le ZIP et relancez Rengage-Launcher.exe.";
    case LANG_GERMAN: return L"Entpacke die gesamte ZIP-Datei und starte Rengage-Launcher.exe erneut.";
    case LANG_SPANISH: return L"Extrae todo el ZIP y vuelve a ejecutar Rengage-Launcher.exe.";
    case LANG_ITALIAN: return L"Estrai tutto lo ZIP e riavvia Rengage-Launcher.exe.";
    case LANG_PORTUGUESE: return L"Extraia todo o ZIP e execute Rengage-Launcher.exe novamente.";
    default: return L"Extract the entire setup ZIP, keeping its files together, then run Rengage-Launcher.exe again.";
    }
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR arguments, int show) {
    (void)instance; (void)previous; (void)show;
    wchar_t folder[32768], python[32768], command[32768];
    DWORD n = GetModuleFileNameW(NULL, folder, 32768);
    if (!n || n >= 32768) goto fail;
    while (n && folder[n - 1] != L'\\') n--;
    if (!n) goto fail;
    folder[n - 1] = 0;
    int written = swprintf(python, 32768, L"%ls\\python\\pythonw.exe", folder);
    if (written >= 0 && written < 32768 && GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES) {
        // Installed games keep complete, immutable launcher packages in .launcher/<inventory hash>.
        written = swprintf(python, 32768, L"%ls\\launcher-current.txt", folder);
        if (written < 0 || written >= 32768) goto fail;
        HANDLE file = CreateFileW(python, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        if (file == INVALID_HANDLE_VALUE) goto fail;
        char identity[65] = {0}; DWORD bytes = 0;
        BOOL valid = GetFileSize(file, NULL) == 64 && ReadFile(file, identity, 64, &bytes, NULL) && bytes == 64;
        CloseHandle(file);
        if (!valid) goto fail;
        for (int i = 0; i < 64; i++)
            if (!((identity[i] >= '0' && identity[i] <= '9') || (identity[i] >= 'a' && identity[i] <= 'f'))) goto fail;
        written = swprintf(python, 32768, L"%ls\\.launcher\\%hs", folder, identity);
        if (written < 0 || written >= 32768) goto fail;
        wcscpy(folder, python);
        written = swprintf(python, 32768, L"%ls\\python\\pythonw.exe", folder);
    }
    if (written < 0 || written >= 32768 || GetFileAttributesW(python) == INVALID_FILE_ATTRIBUTES) goto fail;
    written = swprintf(command, 32768, L"\"%ls\" -I -m engage_setup.gui %ls", python, arguments);
    if (written < 0 || written >= 32768) goto fail;
    STARTUPINFOW si = {.cb = sizeof si};
    PROCESS_INFORMATION pi;
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, folder, &si, &pi)) goto fail;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return 0;
fail:
    MessageBoxW(NULL, extraction_help(),
                L"Rengage", MB_OK | MB_ICONERROR);
    return 1;
}
