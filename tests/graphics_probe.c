/* Device-creation diagnostic; no game, accounts, or world data required. */
#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <dxgi1_4.h>
#include <d3d11.h>
#include <d3d12.h>
#include <stdio.h>
#include <string.h>
#include "graphics_indirect_probe.h"

#ifndef INDIRECT_TEST_FEATURE_LEVEL
#define INDIRECT_TEST_FEATURE_LEVEL D3D_FEATURE_LEVEL_12_1
#endif

static int execute_indirect_test, render_success;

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
            if (device && levels[i] == INDIRECT_TEST_FEATURE_LEVEL) {
                D3D12_FEATURE_DATA_D3D12_OPTIONS options = {0};
                HRESULT feature_hr=ID3D12Device_CheckFeatureSupport(device,D3D12_FEATURE_D3D12_OPTIONS,&options,sizeof(options));
                printf("CAPS hr=0x%08lx tiled_resources=%u rovs=%u conservative_rasterization=%u resource_binding=%u typed_uav_loads=%u\n",(unsigned long)feature_hr,options.TiledResourcesTier,options.ROVsSupported,options.ConservativeRasterizationTier,options.ResourceBindingTier,options.TypedUAVLoadAdditionalFormats);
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
    return success && (!execute_indirect_test || render_success) ? 0 : 1;
}
