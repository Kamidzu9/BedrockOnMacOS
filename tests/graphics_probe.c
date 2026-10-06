/* Device-creation diagnostic; no game, accounts, or world data required. */
#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <dxgi1_4.h>
#include <d3d11.h>
#include <d3d12.h>
#include <stdio.h>
#include <string.h>

typedef HRESULT (WINAPI *create_factory_fn)(REFIID, void **);
typedef HRESULT (WINAPI *create_d3d11_fn)(IDXGIAdapter *, D3D_DRIVER_TYPE, HMODULE,
    UINT, const D3D_FEATURE_LEVEL *, UINT, UINT, ID3D11Device **,
    D3D_FEATURE_LEVEL *, ID3D11DeviceContext **);
typedef HRESULT (WINAPI *create_d3d12_fn)(IUnknown *, D3D_FEATURE_LEVEL, REFIID, void **);

static HMODULE load(const char *name) {
    HMODULE module = LoadLibraryA(name);
    char path[32768] = {0};
    if (module) GetModuleFileNameA(module, path, sizeof path);
    printf("MODULE %s path=%s error=%lu\n", name, path, module ? 0 : GetLastError());
    if (module) {
        IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)module;
        IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)((BYTE *)module + dos->e_lfanew);
        printf("IMAGE %s size=0x%lx\n", name, (unsigned long)nt->OptionalHeader.SizeOfImage);
    }
    fflush(stdout);
    return module;
}

int main(int argc, char **argv) {
    if (argc != 3 || (strcmp(argv[1], "d3d11") && strcmp(argv[1], "d3d12"))) return 2;
    if (!freopen(argv[2], "w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    printf("PROBE %s\n", argv[1]);
    HMODULE dxgi = load("dxgi.dll");
    create_factory_fn factory_fn = dxgi ? (create_factory_fn)GetProcAddress(dxgi, "CreateDXGIFactory1") : NULL;
    IDXGIFactory1 *factory = NULL;
    HRESULT hr = factory_fn ? factory_fn(&IID_IDXGIFactory1, (void **)&factory) : E_NOINTERFACE;
    printf("FACTORY hr=0x%08lx\n", (unsigned long)hr);
    if (FAILED(hr)) {
        printf("RESULT no-factory\n");
        return 1;
    }
    IDXGIAdapter1 *adapter = NULL;
    if (factory) {
        hr = IDXGIFactory1_EnumAdapters1(factory, 0, &adapter);
        printf("ENUM_ADAPTER hr=0x%08lx\n", (unsigned long)hr);
        if (adapter) {
            DXGI_ADAPTER_DESC1 desc = {0};
            hr = IDXGIAdapter1_GetDesc1(adapter, &desc);
            char name[512] = {0};
            WideCharToMultiByte(CP_UTF8, 0, desc.Description, -1, name, sizeof name, NULL, NULL);
            printf("ADAPTER hr=0x%08lx name=%s vendor=0x%x device=0x%x flags=0x%x\n",
                (unsigned long)hr, name, desc.VendorId, desc.DeviceId, desc.Flags);
        }
    }
    int success = 0, bedrock_level = 0;
    const D3D_FEATURE_LEVEL levels[] = {D3D_FEATURE_LEVEL_12_1, D3D_FEATURE_LEVEL_12_0,
        D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
    HMODULE module = load(!strcmp(argv[1], "d3d11") ? "d3d11.dll" : "d3d12.dll");
    for (unsigned i = 0; i < sizeof levels / sizeof levels[0]; i++) {
        if (!strcmp(argv[1], "d3d11")) {
            create_d3d11_fn create = module ? (create_d3d11_fn)GetProcAddress(module, "D3D11CreateDevice") : NULL;
            ID3D11Device *device = NULL;
            ID3D11DeviceContext *context = NULL;
            D3D_FEATURE_LEVEL actual = 0;
            hr = create ? create((IDXGIAdapter *)adapter, adapter ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE,
                NULL, 0, &levels[i], 1, D3D11_SDK_VERSION, &device, &actual, &context) : E_NOINTERFACE;
            printf("DEVICE d3d11 requested=0x%x actual=0x%x hr=0x%08lx\n", levels[i], actual, (unsigned long)hr);
            if (context) ID3D11DeviceContext_Release(context);
            if (device) ID3D11Device_Release(device);
        } else {
            create_d3d12_fn create = module ? (create_d3d12_fn)GetProcAddress(module, "D3D12CreateDevice") : NULL;
            ID3D12Device *device = NULL;
            hr = create ? create((IUnknown *)adapter, levels[i], &IID_ID3D12Device, (void **)&device) : E_NOINTERFACE;
            printf("DEVICE d3d12 requested=0x%x hr=0x%08lx\n", levels[i], (unsigned long)hr);
            if (device) ID3D12Device_Release(device);
        }
        if (SUCCEEDED(hr)) success = 1;
        if (!strcmp(argv[1], "d3d12") && levels[i] == D3D_FEATURE_LEVEL_12_1 && SUCCEEDED(hr)) bedrock_level = 1;
    }
    if (adapter) IDXGIAdapter1_Release(adapter);
    if (factory) IDXGIFactory1_Release(factory);
    if (!strcmp(argv[1], "d3d12"))
        printf("BEDROCK_D3D12_12_1 %s\n", bedrock_level ? "supported" : "unsupported");
    printf("RESULT %s\n", success ? "device-created" : "no-device");
    return success ? 0 : 1;
}
