#define COBJMACROS
#include <windows.h>
#include <objbase.h>
#include <stdio.h>
#include <wchar.h>
int wmain(int argc, WCHAR **argv)
{
    if (argc > 1 && !_wfreopen(argv[1], L"w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    HRESULT apartment = CoInitializeEx(NULL, COINIT_MULTITHREADED);
    printf("CoInitializeEx HRESULT=%08lx\n", apartment);
    HMODULE module = LoadLibraryW(L"GameInput.dll");
    if (!module) { printf("LOAD_ERROR %lu\n", GetLastError()); return 1; }
    WCHAR path[32768]; GetModuleFileNameW(module, path, 32768);
    printf("GameInput loaded: %ls\n", path);
    HRESULT (WINAPI *create)(IUnknown **) = (void *)GetProcAddress(module, "GameInputCreate");
    if (!create) { printf("EXPORT_ERROR %lu\n", GetLastError()); return 1; }
    IUnknown *input = NULL, *identity = NULL;
    HRESULT hr = create(&input);
    printf("GameInputCreate HRESULT=%08lx object=%p\n", hr, input);
    if (FAILED(hr) || !input) return 1;
    hr = IUnknown_QueryInterface(input, &IID_IUnknown, (void **)&identity);
    printf("QueryInterface(IUnknown) HRESULT=%08lx object=%p\n", hr, identity);
    if (identity) IUnknown_Release(identity);
    printf("Releasing GameInput object\n");
    IUnknown_Release(input);
    printf("GameInput object released\n");
    if (SUCCEEDED(apartment)) CoUninitialize();
    printf("Probe complete\n");
    /* Module intentionally retained: runtime worker threads may still use it. */
    return FAILED(hr) || !identity;
}
