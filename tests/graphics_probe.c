/* Device-creation diagnostic; no game, accounts, or world data required. */
#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <dxgi1_6.h>
#include <d3d11.h>
#include <d3d12.h>
#include <stdio.h>
#include <string.h>
#include "graphics_indirect_probe.h"
#include "d3d12_raytracing_probe.h"
#include "ngx_feature_probe.h"

#ifndef INDIRECT_TEST_FEATURE_LEVEL
#define INDIRECT_TEST_FEATURE_LEVEL D3D_FEATURE_LEVEL_12_1
#endif

static int execute_indirect_test, render_success, ray_build_success = 1;
static int ngx_dispatch_success = 1;
static int adapter_identity_success = 1;

static int probe_nvidia_identity(IDXGIAdapter1 *adapter) {
    const unsigned device_id = getenv("BOM_PROBE_METALSHARP") ? 0x2704 : 0x2684;
    int passed = 1;
    DXGI_ADAPTER_DESC desc = {0};
    DXGI_ADAPTER_DESC1 desc1 = {0};
    HRESULT hr = IDXGIAdapter1_GetDesc(adapter, &desc);
    printf("NVIDIA_DESC GetDesc hr=0x%08lx vendor=0x%x device=0x%x\n", (unsigned long)hr, desc.VendorId, desc.DeviceId);
    passed = SUCCEEDED(hr) && desc.VendorId == 0x10de && desc.DeviceId == device_id;
    hr = IDXGIAdapter1_GetDesc1(adapter, &desc1);
    printf("NVIDIA_DESC GetDesc1 hr=0x%08lx vendor=0x%x device=0x%x\n", (unsigned long)hr, desc1.VendorId, desc1.DeviceId);
    passed = passed && SUCCEEDED(hr) && desc1.VendorId == 0x10de && desc1.DeviceId == device_id;
    IDXGIAdapter2 *adapter2 = NULL;
    hr = IDXGIAdapter1_QueryInterface(adapter, &IID_IDXGIAdapter2, (void **)&adapter2);
    if (SUCCEEDED(hr) && adapter2) {
        DXGI_ADAPTER_DESC2 desc2 = {0};
        hr = IDXGIAdapter2_GetDesc2(adapter2, &desc2);
        printf("NVIDIA_DESC GetDesc2 hr=0x%08lx vendor=0x%x device=0x%x\n", (unsigned long)hr, desc2.VendorId, desc2.DeviceId);
        passed = passed && SUCCEEDED(hr) && desc2.VendorId == 0x10de && desc2.DeviceId == device_id;
        IDXGIAdapter2_Release(adapter2);
    } else {
        printf("NVIDIA_DESC IDXGIAdapter2 unavailable hr=0x%08lx\n", (unsigned long)hr);
        if (hr != E_NOINTERFACE) passed = 0;
    }
    IDXGIAdapter4 *adapter4 = NULL;
    hr = IDXGIAdapter1_QueryInterface(adapter, &IID_IDXGIAdapter4, (void **)&adapter4);
    if (SUCCEEDED(hr) && adapter4) {
        DXGI_ADAPTER_DESC3 desc3 = {0};
        hr = IDXGIAdapter4_GetDesc3(adapter4, &desc3);
        printf("NVIDIA_DESC GetDesc3 hr=0x%08lx vendor=0x%x device=0x%x\n", (unsigned long)hr, desc3.VendorId, desc3.DeviceId);
        passed = passed && SUCCEEDED(hr) && desc3.VendorId == 0x10de && desc3.DeviceId == device_id;
        IDXGIAdapter4_Release(adapter4);
    } else {
        printf("NVIDIA_DESC IDXGIAdapter4 unavailable hr=0x%08lx\n", (unsigned long)hr);
        if (hr != E_NOINTERFACE) passed = 0;
    }
    printf("NVIDIA_IDENTITY %s\n", passed ? "passed" : "FAILED");
    return passed;
}

static void probe_nvapi(HMODULE module) {
    typedef void * (WINAPI *query_fn)(unsigned int);
    typedef int (WINAPI *initialize_fn)(void);
    typedef int (WINAPI *version_fn)(unsigned int *, char *);
    query_fn query = (query_fn)GetProcAddress(module, "nvapi_QueryInterface");
    initialize_fn initialize = query ? (initialize_fn)query(0x0150e828) : NULL;
    version_fn version = query ? (version_fn)query(0x2926aaad) : NULL;
    int status = initialize ? initialize() : -999;
    printf("NVAPI_INITIALIZE status=%d\n", status);
    if (status == 0 && version) {
        unsigned int driver = 0;
        char branch[64] = {0};
        status = version(&driver, branch);
        printf("NVAPI_DRIVER status=%d version=%u branch=%s\n", status, driver, branch);
    }
    initialize_fn unload = query ? (initialize_fn)query(0xd22bdd7e) : NULL;
    if (unload) printf("NVAPI_UNLOAD status=%d\n", unload());
}

/* GPTK's driver uses four Init arguments; MetalSharp's signed NGX core uses
 * five, including feature-info. Check real initialization with the right ABI. */
static void probe_ngx_dispatch(ID3D12Device *device) {
    ngx_dispatch_success = 0;
    HMODULE ngx = GetModuleHandleA("nvngx.dll");
    typedef unsigned int (WINAPI *init_fn)(ULONGLONG, LPCWSTR, ID3D12Device *, unsigned int);
    typedef unsigned int (WINAPI *metalsharp_init_fn)(ULONGLONG, LPCWSTR, ID3D12Device *, const void *, unsigned int);
    typedef unsigned int (WINAPI *parameters_fn)(void **);
    typedef unsigned int (WINAPI *destroy_fn)(void *);
    typedef unsigned int (WINAPI *shutdown_fn)(void);
    init_fn init = (init_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_Init");
    parameters_fn parameters = (parameters_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_GetCapabilityParameters");
    destroy_fn destroy = (destroy_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_DestroyParameters");
    shutdown_fn shutdown = (shutdown_fn)GetProcAddress(ngx, "NVSDK_NGX_D3D12_Shutdown");
    if (!init || !parameters || !destroy || !shutdown) return;
    WCHAR path[MAX_PATH];
    GetTempPathW(MAX_PATH, path);
    unsigned int result = getenv("BOM_PROBE_METALSHARP")
        ? ((metalsharp_init_fn)init)(0, path, device, NULL, 0x15)
        : init(0, path, device, 0x15);
    printf("NGX_INIT result=0x%08x\n", result);
    if (result == 1) {
        void *caps = NULL;
        result = parameters(&caps);
        printf("NGX_CAPABILITIES result=0x%08x parameters=%p\n", result, caps);
        if (result == 1 && caps) {
            /* MSVC reverses overloaded methods within each virtual group:
             * eight setters, then Get(void*), Get(D3D12), Get(D3D11), Get(int). */
            typedef unsigned int (WINAPI *get_int_fn)(void *, const char *, int *);
            get_int_fn get_int = (get_int_fn)(*(void ***)caps)[11];
            const char *keys[] = {"SuperSampling.Available", "SuperSampling.NeedsUpdatedDriver",
                                  "SuperSampling.FeatureInitResult"};
            for (unsigned j = 0; j < sizeof(keys) / sizeof(keys[0]); ++j) {
                int value = -1;
                unsigned int query = get_int(caps, keys[j], &value);
                printf("NGX_CAP key=%s result=0x%08x value=0x%08x\n", keys[j], query, (unsigned int)value);
                if (j == 0) ngx_dispatch_success = query == 1 && value == 1;
            }
            destroy(caps);
        }
        if (getenv("BOM_PROBE_NGX_FEATURE"))
            ngx_dispatch_success = probe_ngx_feature(device, ngx) && ngx_dispatch_success;
        printf("NGX_SHUTDOWN result=0x%08x\n", shutdown());
    }
}

typedef HRESULT (WINAPI *create_factory_fn)(REFIID, void **);
typedef HRESULT (WINAPI *create_d3d11_fn)(IDXGIAdapter *, D3D_DRIVER_TYPE, HMODULE,
    UINT, const D3D_FEATURE_LEVEL *, UINT, UINT, ID3D11Device **,
    D3D_FEATURE_LEVEL *, ID3D11DeviceContext **);
typedef HRESULT (WINAPI *create_d3d12_fn)(IUnknown *, D3D_FEATURE_LEVEL, REFIID, void **);
typedef HRESULT (WINAPI *serialize_root_fn)(const D3D12_ROOT_SIGNATURE_DESC *,
    D3D_ROOT_SIGNATURE_VERSION, ID3DBlob **, ID3DBlob **);
#ifdef TEST_MSAA_PIXELS
#include "graphics_msaa_probe.h"
#endif
#ifdef TEST_ROV_PIXELS
#include "graphics_rov_probe.h"
#endif

/* Signature creation is a prerequisite, not an ExecuteIndirect rendering test. */
static void probe_root_cbv(ID3D12Device *device, HMODULE module) {
    serialize_root_fn serialize = (serialize_root_fn)GetProcAddress(module, "D3D12SerializeRootSignature");
    D3D12_ROOT_PARAMETER parameter = {0};
    parameter.ParameterType = D3D12_ROOT_PARAMETER_TYPE_CBV;
    parameter.ShaderVisibility = D3D12_SHADER_VISIBILITY_ALL;
    D3D12_ROOT_SIGNATURE_DESC root_desc = {0};
    root_desc.NumParameters = 1;
    root_desc.pParameters = &parameter;
#ifdef TEST_MSAA_PIXELS
    D3D12_DESCRIPTOR_RANGE texture_range = {.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV,.NumDescriptors=1,.BaseShaderRegister=0,.OffsetInDescriptorsFromTableStart=D3D12_DESCRIPTOR_RANGE_OFFSET_APPEND};
    D3D12_ROOT_PARAMETER parameters[3] = {parameter, {0}, {0}};
    parameters[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;
    parameters[1].DescriptorTable.NumDescriptorRanges=1;
    parameters[1].DescriptorTable.pDescriptorRanges=&texture_range;
    parameters[1].ShaderVisibility=D3D12_SHADER_VISIBILITY_PIXEL;
    parameters[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_CBV;
    parameters[2].Descriptor.ShaderRegister=1;
    parameters[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_PIXEL;
    D3D12_STATIC_SAMPLER_DESC sampler={.Filter=D3D12_FILTER_MIN_MAG_MIP_POINT,.AddressU=D3D12_TEXTURE_ADDRESS_MODE_CLAMP,.AddressV=D3D12_TEXTURE_ADDRESS_MODE_CLAMP,.AddressW=D3D12_TEXTURE_ADDRESS_MODE_CLAMP,.ComparisonFunc=D3D12_COMPARISON_FUNC_ALWAYS,.MaxLOD=D3D12_FLOAT32_MAX,.ShaderVisibility=D3D12_SHADER_VISIBILITY_PIXEL};
    root_desc.NumParameters=3;root_desc.pParameters=parameters;
    root_desc.NumStaticSamplers=1;root_desc.pStaticSamplers=&sampler;
#endif
    root_desc.Flags = D3D12_ROOT_SIGNATURE_FLAG_ALLOW_INPUT_ASSEMBLER_INPUT_LAYOUT;
    ID3DBlob *blob = NULL, *error = NULL;
    ID3D12RootSignature *root = NULL;
    ID3D12CommandSignature *signature = NULL;
    HRESULT hr = serialize ? serialize(&root_desc, D3D_ROOT_SIGNATURE_VERSION_1, &blob, &error) : E_NOINTERFACE;
    if (error) ID3D10Blob_Release(error);
    if (SUCCEEDED(hr)) {
        hr = ID3D12Device_CreateRootSignature(device, 0, ID3D10Blob_GetBufferPointer(blob),
            ID3D10Blob_GetBufferSize(blob), &IID_ID3D12RootSignature, (void **)&root);
    }
    if (blob) ID3D10Blob_Release(blob);
    printf("INDIRECT root_signature hr=0x%08lx\n", (unsigned long)hr);
    if (SUCCEEDED(hr)) {
        D3D12_INDIRECT_ARGUMENT_DESC arguments[2] = {0};
        arguments[0].Type = D3D12_INDIRECT_ARGUMENT_TYPE_CONSTANT_BUFFER_VIEW;
        arguments[0].ConstantBufferView.RootParameterIndex = 0;
        arguments[1].Type = D3D12_INDIRECT_ARGUMENT_TYPE_DRAW;
        D3D12_COMMAND_SIGNATURE_DESC desc = {0};
        desc.ByteStride = sizeof(D3D12_GPU_VIRTUAL_ADDRESS) + sizeof(D3D12_DRAW_ARGUMENTS);
        desc.NumArgumentDescs = 2;
        desc.pArgumentDescs = arguments;
        hr = ID3D12Device_CreateCommandSignature(device, &desc, root,
            &IID_ID3D12CommandSignature, (void **)&signature);
        printf("INDIRECT root_cbv_draw_signature hr=0x%08lx\n", (unsigned long)hr);
        if (SUCCEEDED(hr) && execute_indirect_test) {
            int direct_ok = probe_indirect_pixels(device, root, signature, 0);
            int indirect_ok = probe_indirect_pixels(device, root, signature, 1);
            render_success = direct_ok && indirect_ok;
#ifdef TEST_MSAA_PIXELS
            for (unsigned samples = 1; samples <= 4; samples *= 2) {
                for (int blend = 0; blend < 2; ++blend) {
                    int ok = probe_msaa_pixels(device, root, samples, blend, UINT_MAX, 0, 0);
                    render_success = ok && render_success;
                    if (samples > 1) {
                        ok = probe_msaa_pixels(device, root, samples, blend, 1, 0, 0);
                        render_success = ok && render_success;
                        ok = probe_msaa_pixels(device, root, samples, blend, 2, 0, 0);
                        render_success = ok && render_success;
                        ok = probe_msaa_pixels(device, root, samples, blend, UINT_MAX, 1, 0);
                        render_success = ok && render_success;
                    }
                    ok = probe_msaa_pixels(device, root, samples, blend, UINT_MAX, 0, 1);
                    render_success = ok && render_success;
                    if (samples > 1) {
                        ok = probe_msaa_pixels(device, root, samples, blend, UINT_MAX, 1, 1);
                        render_success = ok && render_success;
                    }
                }
            }
#endif
        }
    }
    printf("BEDROCK_ROOT_CBV_SIGNATURE %s\n", SUCCEEDED(hr) ? "supported" : "unsupported");
    if (signature) ID3D12CommandSignature_Release(signature);
    if (root) ID3D12RootSignature_Release(root);
}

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
    if ((argc != 3 && argc != 4) || (strcmp(argv[1], "d3d11") && strcmp(argv[1], "d3d12"))) return 2;
    execute_indirect_test = argc == 4 && !strcmp(argv[3], "indirect");
    if (!freopen(argv[2], "w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    printf("PROBE %s\n", argv[1]);
    if (getenv("BOM_PROBE_METALFX")) {
        char core_path[MAX_PATH];
        GetModuleFileNameA(NULL, core_path, sizeof(core_path));
        char *filename = strrchr(core_path, '\\');
        if (filename) {
            strcpy(filename + 1, "nvngx.dll");
            printf("NGX_CORE_FILE status=%s\n", GetFileAttributesA(core_path) == INVALID_FILE_ATTRIBUTES ? "missing" : "present");
        }
        HMODULE ngx = load("nvngx.dll");
        if (getenv("BOM_PROBE_METALSHARP")) {
            HMODULE alias = load("_nvngx.dll");
            printf("NGX_ALIAS status=%s\n", alias == ngx && alias ? "loaded" : "failed");
            if (!alias || alias != ngx) return 1;
        }
        HMODULE nvapi = load("nvapi64.dll");
        int bridge = ngx && nvapi && GetProcAddress(ngx, "NVSDK_NGX_D3D12_Init") &&
                     GetProcAddress(ngx, "NVSDK_NGX_D3D12_CreateFeature") &&
                     GetProcAddress(ngx, "NVSDK_NGX_D3D12_EvaluateFeature");
        printf("METALFX_BRIDGE %s (module/export check only)\n", bridge ? "loaded" : "failed");
        if (!bridge) return 1;
        probe_nvapi(nvapi);
    }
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
    if (getenv("BOM_PROBE_NVIDIA_IDENTITY")) adapter_identity_success = 0;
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
            if (getenv("BOM_PROBE_NVIDIA_IDENTITY")) adapter_identity_success = probe_nvidia_identity(adapter);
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
            if (device && levels[i] == INDIRECT_TEST_FEATURE_LEVEL) {
                if (getenv("BOM_PROBE_METALFX")) probe_ngx_dispatch(device);
                D3D12_FEATURE_DATA_D3D12_OPTIONS options = {0};
                HRESULT feature_hr=ID3D12Device_CheckFeatureSupport(device,D3D12_FEATURE_D3D12_OPTIONS,&options,sizeof(options));
                printf("CAPS hr=0x%08lx tiled_resources=%u rovs=%u conservative_rasterization=%u resource_binding=%u typed_uav_loads=%u\n",(unsigned long)feature_hr,options.TiledResourcesTier,options.ROVsSupported,options.ConservativeRasterizationTier,options.ResourceBindingTier,options.TypedUAVLoadAdditionalFormats);
                D3D12_FEATURE_DATA_D3D12_OPTIONS5 options5 = {0};
                HRESULT ray_hr = ID3D12Device_CheckFeatureSupport(device, D3D12_FEATURE_D3D12_OPTIONS5,
                                                                &options5, sizeof(options5));
                /* D3D12 feature level and host Metal support do not establish DXR support. */
                printf("DXR hr=0x%08lx raytracing_tier=%u status=%s\n", (unsigned long)ray_hr,
                       options5.RaytracingTier, FAILED(ray_hr) ? "query-failed" :
                       options5.RaytracingTier == D3D12_RAYTRACING_TIER_NOT_SUPPORTED ? "unsupported" : "advertised");
                if (getenv("BOM_PROBE_DXR_BUILD")) {
                    if (FAILED(ray_hr) || options5.RaytracingTier == D3D12_RAYTRACING_TIER_NOT_SUPPORTED) {
                        printf("DXR_BUILD unsupported\n");
                        ray_build_success = 0;
                    } else ray_build_success = probe_dxr_build(device);
                }
                printf("INDIRECT test_feature_level=0x%x\n",levels[i]);
                probe_root_cbv(device, module);
#ifdef TEST_ROV_PIXELS
                render_success=probe_rov_pixels(device,module,1) && render_success;
                render_success=probe_rov_pixels(device,module,4) && render_success;
#endif
            }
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
    if (execute_indirect_test)
        printf("%s %s\n", INDIRECT_TEST_FEATURE_LEVEL == D3D_FEATURE_LEVEL_12_1 ? "BEDROCK_INDIRECT_RENDER" : "DIAGNOSTIC_INDIRECT_RENDER", render_success ? "passed" : "failed");
    return success && (!execute_indirect_test || render_success) && ray_build_success && ngx_dispatch_success && adapter_identity_success ? 0 : 1;
}
