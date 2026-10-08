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
    HRESULT (WINAPI *initialize_ex)(ULONG, ULONG, CHAR);
    initialize_ex = (void *)GetProcAddress(module, "InitializeApiImplEx");
    if (!initialize_ex || initialize_ex(10006, 4429, 3) != S_OK ||
        initialize_ex(10006, 4429, 2) != (HRESULT)0x89240102 ||
        initialize_ex(10006, 4430, 3) != (HRESULT)0x89240102 ||
        initialize_ex(10007, 4429, 3) != (HRESULT)0x89240102) return 11;
    /* The mixed-version XSAPI client must obtain its actual COM contracts. */
    HRESULT (WINAPI *query)(const GUID *, const GUID *, void **);
    const GUID xsapi_classes[] = {
        {0x073b7dcb,0x1fcf,0x4030,{0x94,0xbe,0xe3,0xc9,0xeb,0x62,0x34,0x28}},
        {0x8836fe87,0xedb9,0x4fe3,{0x8d,0xad,0x05,0xf0,0xd2,0xcd,0x5b,0x40}},
        {0x37e56907,0x2f10,0x41e8,{0xb7,0x2f,0x36,0xed,0xb1,0x85,0x33,0x1a}}
    };
    query = (void *)GetProcAddress(module, "QueryApiImpl");
    if (!query) return 12;
    for (unsigned i = 0; i < sizeof(xsapi_classes) / sizeof(xsapi_classes[0]); ++i) {
        void *object = NULL;
        if (query(&xsapi_classes[i], &xsapi_classes[i], &object) != S_OK || !object) return 13;
        ULONG (WINAPI *release)(void *) = (*(void ***)object)[2];
        release(object);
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
