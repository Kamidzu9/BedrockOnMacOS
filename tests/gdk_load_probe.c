#include <windows.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    const char *path = argc > 1 ? argv[1] : "xgameruntime.dll";
    HMODULE module = LoadLibraryA(path);
    HRESULT (WINAPI *can_unload)(void);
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
    puts("GDK DLL loaded and exports executed successfully.");
    FreeLibrary(module);
    return 0;
}
