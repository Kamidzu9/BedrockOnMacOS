#include <windows.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    if (argc > 2 && !freopen(argv[2], "w", stdout)) return 5;
    const char *path = argc > 1 ? argv[1] : "xgameruntime.dll";
    HMODULE module = LoadLibraryA(path);
    HRESULT (WINAPI *can_unload)(void);
    HRESULT (WINAPI *initialize)(ULONG, ULONG);
    if (!module) {
        fprintf(stderr, "LoadLibrary failed: %lu\n", GetLastError());
        return 1;
    }
    const char *exports[] = {"XGameRuntimeInitialize", "InitializeApiImplEx2", "QueryApiImpl"};
    for (unsigned i = 0; i < sizeof(exports) / sizeof(exports[0]); ++i) {
        if (!GetProcAddress(module, exports[i])) {
            fprintf(stderr, "Missing export: %s\n", exports[i]);
            return 2;
        }
    }
    can_unload = (void *)GetProcAddress(module, "DllCanUnloadNow");
    if (!can_unload || can_unload() != S_OK) {
        fprintf(stderr, "DllCanUnloadNow probe failed\n");
        return 3;
    }
    initialize = (void *)GetProcAddress(module, "InitializeApiImpl");
    if (!initialize || initialize(10001, 3181) != S_OK ||
        initialize(10002, 6247) != S_OK || initialize(10002, 7849) != S_OK ||
        initialize(10002, 7850) != (HRESULT)0x89240102 ||
        initialize(10003, 6247) != (HRESULT)0x89240102) {
        fprintf(stderr, "GDK version-range probe failed\n");
        return 4;
    }
    SetEnvironmentVariableA("BOM_GDK_PREVIEW_SERVICES", "7850");
    if (initialize(10002, 7850) != S_OK ||
        initialize(10002, 7851) != (HRESULT)0x89240102 ||
        initialize(10003, 7850) != (HRESULT)0x89240102) return 6;
    SetEnvironmentVariableA("BOM_GDK_PREVIEW_SERVICES", NULL);
    if (initialize(10002, 7850) != (HRESULT)0x89240102) return 7;
    /* A legacy registry bypass must never admit an unsupported interface. */
    HKEY key;
    DWORD enabled = 1;
    if (RegCreateKeyExA(HKEY_LOCAL_MACHINE, "Software\\Microsoft\\GamingServices", 0,
                       NULL, 0, KEY_SET_VALUE, NULL, &key, NULL) != ERROR_SUCCESS) return 8;
    if (RegSetValueExA(key, "IgnoreVersionMismatch", 0, REG_DWORD,
                      (BYTE *)&enabled, sizeof(enabled)) != ERROR_SUCCESS) return 9;
    HRESULT unsupported = initialize(10003, 6247);
    RegDeleteValueA(key, "IgnoreVersionMismatch");
    RegCloseKey(key);
    if (unsupported != (HRESULT)0x89240102) return 10;
    puts("GDK DLL loaded, version range verified and exports executed successfully.");
    FreeLibrary(module);
    return 0;
}
