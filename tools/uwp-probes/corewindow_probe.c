/* CoreWindow swapchain probe for Blockintosh renderers.
 *
 * A UWP app hands dxgi an ICoreWindow (an IInspectable that also implements ICoreWindowInterop) instead of an HWND.
 * This probe gives each renderer's dxgi a stand-in CoreWindow backed by an ordinary Win32 window, logs every
 * interface the dxgi asks it for, and reports whether IDXGIFactory2::CreateSwapChainForCoreWindow works:
 *   1. as the renderer ships it, then
 *   2. with a vtable shim that maps the CoreWindow to its HWND and calls CreateSwapChainForHwnd on the same factory
 *      (the approach a Blockintosh twinapi.appcore could take for closed dxgi implementations such as D3DMetal's).
 * For each swapchain made it clears the back buffer, reads one pixel back through a staging texture and presents.
 *
 * usage: corewindow_probe.exe d3d11|d3d12
 */
#define COBJMACROS
#define INITGUID
#include <windows.h>
#include <stdio.h>
#include <d3d11.h>
#include <d3d12.h>
#include <dxgi1_6.h>

DEFINE_GUID(IID_ICoreWindowInterop_p, 0x45d64a29, 0xa63e, 0x4cb6, 0xb4, 0x98, 0x57, 0x81, 0xd2, 0x98, 0xcb, 0x4f);
DEFINE_GUID(IID_IInspectable_p, 0xaf86e2e0, 0xb12d, 0x4c6a, 0x9c, 0x5a, 0xd7, 0xaa, 0x65, 0x10, 0x1e, 0x90);
DEFINE_GUID(IID_ICoreWindow_p, 0x79b9d5f2, 0x879e, 0x4b89, 0xb7, 0x98, 0x79, 0xe4, 0x75, 0x98, 0x03, 0x0c);
DEFINE_GUID(IID_IAgileObject_p, 0x94ea2b94, 0xe9cc, 0x49e0, 0xc0, 0xff, 0xee, 0x64, 0xca, 0x8f, 0x5b, 0x90);
DEFINE_GUID(IID_IMarshal_p, 0x00000003, 0x0000, 0x0000, 0xc0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46);

static HWND window;
static PFN_D3D11_CREATE_DEVICE pD3D11CreateDevice;
static PFN_D3D12_CREATE_DEVICE pD3D12CreateDevice;
static HRESULT (WINAPI *pCreateDXGIFactory2)(UINT, REFIID, void **);
static int qi_count;

/* ---- stand-in CoreWindow: IUnknown with ICoreWindowInterop (get_WindowHandle, put_MessageHandled) ---- */
struct fake_core_window
{
    const void *const *vtbl;
    LONG refs;
};

static const char *iid_name(REFIID iid)
{
    if (IsEqualGUID(iid, &IID_IUnknown)) return "IUnknown";
    if (IsEqualGUID(iid, &IID_IInspectable_p)) return "IInspectable";
    if (IsEqualGUID(iid, &IID_ICoreWindowInterop_p)) return "ICoreWindowInterop";
    if (IsEqualGUID(iid, &IID_ICoreWindow_p)) return "ICoreWindow";
    if (IsEqualGUID(iid, &IID_IAgileObject_p)) return "IAgileObject";
    if (IsEqualGUID(iid, &IID_IMarshal_p)) return "IMarshal";
    return NULL;
}

static HRESULT WINAPI fcw_QueryInterface(struct fake_core_window *w, REFIID iid, void **out)
{
    const char *name = iid_name(iid);
    qi_count++;
    if (name) printf("    dxgi asked the CoreWindow for %s\n", name);
    else printf("    dxgi asked the CoreWindow for {%08lx-%04x-%04x-%02x%02x-%02x%02x%02x%02x%02x%02x}\n",
                iid->Data1, iid->Data2, iid->Data3, iid->Data4[0], iid->Data4[1], iid->Data4[2], iid->Data4[3],
                iid->Data4[4], iid->Data4[5], iid->Data4[6], iid->Data4[7]);
    if (IsEqualGUID(iid, &IID_IUnknown) || IsEqualGUID(iid, &IID_ICoreWindowInterop_p) || IsEqualGUID(iid, &IID_IAgileObject_p))
    {
        InterlockedIncrement(&w->refs);
        *out = w;
        return S_OK;
    }
    *out = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI fcw_AddRef(struct fake_core_window *w) { return InterlockedIncrement(&w->refs); }
static ULONG WINAPI fcw_Release(struct fake_core_window *w) { return InterlockedDecrement(&w->refs); }
static HRESULT WINAPI fcw_get_WindowHandle(struct fake_core_window *w, HWND *hwnd)
{
    printf("    dxgi called ICoreWindowInterop::get_WindowHandle\n");
    *hwnd = window;
    return S_OK;
}
static HRESULT WINAPI fcw_put_MessageHandled(struct fake_core_window *w, BOOLEAN v) { return S_OK; }
static const void *const fcw_vtbl[] = { fcw_QueryInterface, fcw_AddRef, fcw_Release, fcw_get_WindowHandle, fcw_put_MessageHandled };
static struct fake_core_window core_window = { fcw_vtbl, 1 };

/* ---- the shim: IDXGIFactory2 slot 16 (CreateSwapChainForCoreWindow) -> slot 15 (CreateSwapChainForHwnd) ---- */
typedef HRESULT (STDMETHODCALLTYPE *for_hwnd_fn)(IDXGIFactory2 *, IUnknown *, HWND, const DXGI_SWAP_CHAIN_DESC1 *,
        const DXGI_SWAP_CHAIN_FULLSCREEN_DESC *, IDXGIOutput *, IDXGISwapChain1 **);
#define MAX_VTBLS 8
static struct { void **vtbl; for_hwnd_fn for_hwnd; } shimmed[MAX_VTBLS];
static int shimmed_count;

static HRESULT STDMETHODCALLTYPE shim_for_core_window(IDXGIFactory2 *iface, IUnknown *device, IUnknown *core,
        const DXGI_SWAP_CHAIN_DESC1 *desc, IDXGIOutput *output, IDXGISwapChain1 **swapchain)
{
    void **vtbl = *(void ***)iface;
    void *interop;
    HWND hwnd = NULL;
    HRESULT hr;
    int i;

    if (!core || !desc || !swapchain) return DXGI_ERROR_INVALID_CALL;
    if (FAILED(hr = IUnknown_QueryInterface(core, &IID_ICoreWindowInterop_p, (void **)&interop))) return DXGI_ERROR_INVALID_CALL;
    hr = ((HRESULT (WINAPI *)(void *, HWND *))(*(void ***)interop)[3])(interop, &hwnd);
    IUnknown_Release((IUnknown *)interop);
    if (FAILED(hr) || !hwnd) return DXGI_ERROR_INVALID_CALL;
    for (i = 0; i < shimmed_count; i++)
        if (shimmed[i].vtbl == vtbl) return shimmed[i].for_hwnd(iface, device, hwnd, desc, NULL, output, swapchain);
    return DXGI_ERROR_INVALID_CALL;
}

static void shim_vtable(IUnknown *object, const char *what)
{
    void **vtbl = *(void ***)object;
    DWORD old;
    int i;

    for (i = 0; i < shimmed_count; i++) if (shimmed[i].vtbl == vtbl) return;
    if (shimmed_count == MAX_VTBLS) return;
    if (!VirtualProtect(&vtbl[16], sizeof(void *), PAGE_READWRITE, &old))
    {
        printf("    shim: VirtualProtect failed on %s's vtable (%lu)\n", what, GetLastError());
        return;
    }
    shimmed[shimmed_count].vtbl = vtbl;
    shimmed[shimmed_count].for_hwnd = (for_hwnd_fn)vtbl[15];
    shimmed_count++;
    vtbl[16] = (void *)shim_for_core_window;
    VirtualProtect(&vtbl[16], sizeof(void *), old, &old);
    FlushInstructionCache(GetCurrentProcess(), NULL, 0);
    printf("    shim: patched %s vtable %p\n", what, vtbl);
}

static void shim_factory(IDXGIFactory2 *factory)
{
    static const IID *iids[] = { &IID_IDXGIFactory2, &IID_IDXGIFactory3, &IID_IDXGIFactory4, &IID_IDXGIFactory5,
                                 &IID_IDXGIFactory6, &IID_IDXGIFactory7 };
    static const char *names[] = { "IDXGIFactory2", "IDXGIFactory3", "IDXGIFactory4", "IDXGIFactory5", "IDXGIFactory6", "IDXGIFactory7" };
    unsigned int i;
    for (i = 0; i < ARRAYSIZE(iids); i++)
    {
        IUnknown *p;
        if (SUCCEEDED(IDXGIFactory2_QueryInterface(factory, iids[i], (void **)&p)))
        {
            shim_vtable(p, names[i]);
            IUnknown_Release(p);
        }
    }
}

static LRESULT CALLBACK wndproc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) { return DefWindowProcW(hwnd, msg, wp, lp); }

static void pump(void)
{
    MSG msg;
    while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&msg); DispatchMessageW(&msg); }
}

static const DXGI_SWAP_CHAIN_DESC1 swap_desc = { 640, 360, DXGI_FORMAT_B8G8R8A8_UNORM, FALSE, {1, 0},
        DXGI_USAGE_RENDER_TARGET_OUTPUT, 2, DXGI_SCALING_STRETCH, DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL, DXGI_ALPHA_MODE_IGNORE, 0 };

/* ---------------- D3D11 ---------------- */
static int test_d3d11(void)
{
    ID3D11Device *device; ID3D11DeviceContext *context; IDXGIDevice *dxgi_device; IDXGIAdapter *adapter;
    IDXGIFactory2 *factory; IDXGISwapChain1 *swapchain = NULL; HRESULT hr; int attempt;

    pD3D11CreateDevice = (void *)GetProcAddress(LoadLibraryA("d3d11.dll"), "D3D11CreateDevice");
    if (!pD3D11CreateDevice) { printf("d3d11.dll unavailable\n"); return 2; }
    hr = pD3D11CreateDevice(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, D3D11_CREATE_DEVICE_BGRA_SUPPORT, NULL, 0,
                           D3D11_SDK_VERSION, &device, NULL, &context);
    printf("D3D11CreateDevice: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    ID3D11Device_QueryInterface(device, &IID_IDXGIDevice, (void **)&dxgi_device);
    IDXGIDevice_GetAdapter(dxgi_device, &adapter);
    hr = IDXGIAdapter_GetParent(adapter, &IID_IDXGIFactory2, (void **)&factory);
    printf("factory from the device: %#lx\n", hr);
    if (FAILED(hr)) return 2;

    for (attempt = 0; attempt < 2; attempt++)
    {
        printf("%s:\n", attempt ? "with the CoreWindow -> HWND shim" : "as shipped");
        if (attempt) shim_factory(factory);
        qi_count = 0;
        hr = IDXGIFactory2_CreateSwapChainForCoreWindow(factory, (IUnknown *)device, (IUnknown *)&core_window,
                                                        &swap_desc, NULL, &swapchain);
        printf("  CreateSwapChainForCoreWindow: %#lx (%d interface queries)\n", hr, qi_count);
        if (SUCCEEDED(hr)) break;
    }
    if (FAILED(hr)) return 1;
    {
        ID3D11Texture2D *buffer, *staging; ID3D11RenderTargetView *rtv; D3D11_TEXTURE2D_DESC desc;
        D3D11_MAPPED_SUBRESOURCE map; static const float color[4] = {0.0f, 0.5f, 1.0f, 1.0f}; int frame;
        IUnknown *back = NULL;

        hr = IDXGISwapChain1_GetCoreWindow(swapchain, &IID_ICoreWindowInterop_p, (void **)&back);
        printf("  GetCoreWindow: %#lx%s\n", hr, back == (IUnknown *)&core_window ? " (the same window)" : "");
        IDXGISwapChain1_GetBuffer(swapchain, 0, &IID_ID3D11Texture2D, (void **)&buffer);
        ID3D11Device_CreateRenderTargetView(device, (ID3D11Resource *)buffer, NULL, &rtv);
        ID3D11Texture2D_GetDesc(buffer, &desc);
        desc.Usage = D3D11_USAGE_STAGING; desc.BindFlags = 0; desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ; desc.MiscFlags = 0;
        ID3D11Device_CreateTexture2D(device, &desc, NULL, &staging);
        ID3D11DeviceContext_ClearRenderTargetView(context, rtv, color);
        ID3D11DeviceContext_CopyResource(context, (ID3D11Resource *)staging, (ID3D11Resource *)buffer);
        if (SUCCEEDED(ID3D11DeviceContext_Map(context, (ID3D11Resource *)staging, 0, D3D11_MAP_READ, 0, &map)))
        {
            printf("  back buffer pixel after clear: %08lx (expected ff0080ff)\n", *(DWORD *)map.pData);
            ID3D11DeviceContext_Unmap(context, (ID3D11Resource *)staging, 0);
        }
        for (frame = 0; frame < 60; frame++)
        {
            ID3D11DeviceContext_OMSetRenderTargets(context, 1, &rtv, NULL);
            ID3D11DeviceContext_ClearRenderTargetView(context, rtv, color);
            hr = IDXGISwapChain1_Present(swapchain, 1, 0);
            if (FAILED(hr)) break;
            pump();
        }
        printf("  Present x%d: %#lx\n", frame, hr);
        return FAILED(hr) ? 1 : 0;
    }
}

/* ---------------- D3D12 ---------------- */
static int test_d3d12(void)
{
    static const D3D12_COMMAND_QUEUE_DESC qdesc = { D3D12_COMMAND_LIST_TYPE_DIRECT };
    ID3D12Device *device; ID3D12CommandQueue *queue; IDXGIFactory2 *factory; IDXGISwapChain1 *swapchain = NULL;
    HRESULT hr; int attempt, frame;

    pCreateDXGIFactory2 = (void *)GetProcAddress(LoadLibraryA("dxgi.dll"), "CreateDXGIFactory2");
    pD3D12CreateDevice = (void *)GetProcAddress(LoadLibraryA("d3d12.dll"), "D3D12CreateDevice");
    if (!pCreateDXGIFactory2 || !pD3D12CreateDevice) { printf("dxgi/d3d12 unavailable\n"); return 2; }
    hr = pCreateDXGIFactory2(0, &IID_IDXGIFactory2, (void **)&factory);
    printf("CreateDXGIFactory2: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    hr = pD3D12CreateDevice(NULL, D3D_FEATURE_LEVEL_11_0, &IID_ID3D12Device, (void **)&device);
    printf("D3D12CreateDevice: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    ID3D12Device_CreateCommandQueue(device, &qdesc, &IID_ID3D12CommandQueue, (void **)&queue);
    for (attempt = 0; attempt < 2; attempt++)
    {
        printf("%s:\n", attempt ? "with the CoreWindow -> HWND shim" : "as shipped");
        if (attempt) shim_factory(factory);
        qi_count = 0;
        hr = IDXGIFactory2_CreateSwapChainForCoreWindow(factory, (IUnknown *)queue, (IUnknown *)&core_window,
                                                        &swap_desc, NULL, &swapchain);
        printf("  CreateSwapChainForCoreWindow: %#lx (%d interface queries)\n", hr, qi_count);
        if (SUCCEEDED(hr)) break;
    }
    if (FAILED(hr)) return 1;
    for (frame = 0; frame < 60; frame++)
    {
        hr = IDXGISwapChain1_Present(swapchain, 1, 0);
        if (FAILED(hr)) break;
        pump();
    }
    printf("  Present x%d: %#lx\n", frame, hr);
    return FAILED(hr) ? 1 : 0;
}

int main(int argc, char **argv)
{
    WNDCLASSW wc = {0};
    int ret;

    setvbuf(stdout, NULL, _IONBF, 0);
    wc.lpfnWndProc = wndproc; wc.hInstance = GetModuleHandleW(NULL); wc.lpszClassName = L"corewindow_probe";
    RegisterClassW(&wc);
    window = CreateWindowW(L"corewindow_probe", L"CoreWindow probe", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                           100, 100, 640, 360, NULL, NULL, wc.hInstance, NULL);
    pump();
    ret = (argc > 1 && !strcmp(argv[1], "d3d12")) ? test_d3d12() : test_d3d11();
    printf("result: %s\n", ret == 0 ? "ok" : ret == 1 ? "swapchain failed" : "device failed");
    DestroyWindow(window);
    return ret;
}
