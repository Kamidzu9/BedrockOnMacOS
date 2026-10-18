/* Measure real D3DMetal presentation with VSync disabled; no game data. */
#define COBJMACROS
#include <windows.h>
#include <d3d11.h>
#include <stdio.h>

static LRESULT CALLBACK proc(HWND window, UINT message, WPARAM w, LPARAM l)
{
    return DefWindowProcA(window, message, w, l);
}

int main(int argc, char **argv)
{
    if (argc != 2 || !freopen(argv[1], "w", stdout)) return 2;
    SetProcessDPIAware();
    WNDCLASSA wc = {0};
    wc.lpfnWndProc = proc;
    wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "BlockintoshFramePacingProbe";
    if (!RegisterClassA(&wc)) return 3;
    HWND window = CreateWindowA(wc.lpszClassName, "Blockintosh frame pacing diagnostic",
        WS_OVERLAPPEDWINDOW, 100, 100, 320, 240, NULL, NULL, wc.hInstance, NULL);
    if (!window) return 4;
    ShowWindow(window, SW_SHOWNORMAL);
    SetForegroundWindow(window);
    DXGI_SWAP_CHAIN_DESC desc = {0};
    desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.BufferCount = 2;
    desc.OutputWindow = window;
    desc.Windowed = TRUE;
    desc.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;
    ID3D11Device *device = NULL;
    ID3D11DeviceContext *context = NULL;
    IDXGISwapChain *chain = NULL;
    HRESULT hr = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0,
        NULL, 0, D3D11_SDK_VERSION, &desc, &chain, &device, NULL, &context);
    if (FAILED(hr)) { printf("{\"error\":\"create\",\"hr\":%lu}\n", (unsigned long)hr); return 5; }
    ID3D11Texture2D *buffer = NULL;
    ID3D11RenderTargetView *target = NULL;
    hr = IDXGISwapChain_GetBuffer(chain, 0, &IID_ID3D11Texture2D, (void **)&buffer);
    if (SUCCEEDED(hr)) hr = ID3D11Device_CreateRenderTargetView(device, (ID3D11Resource *)buffer, NULL, &target);
    if (buffer) ID3D11Texture2D_Release(buffer);
    if (FAILED(hr)) return 6;
    LARGE_INTEGER frequency, start, now, measured;
    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&start);
    measured = start;
    unsigned frames = 0;
    BOOL measuring = FALSE;
    for (;;)
    {
        MSG message;
        while (PeekMessageA(&message, NULL, 0, 0, PM_REMOVE))
        {
            TranslateMessage(&message);
            DispatchMessageA(&message);
        }
        const float blue[] = {0.05f, 0.35f, 0.8f, 1.0f};
        ID3D11DeviceContext_ClearRenderTargetView(context, target, blue);
        hr = IDXGISwapChain_Present(chain, 0, 0);
        if (FAILED(hr)) return 7;
        QueryPerformanceCounter(&now);
        if (!measuring && (double)(now.QuadPart - start.QuadPart) / frequency.QuadPart >= 0.5)
        {
            measuring = TRUE;
            measured = now;
        }
        else if (measuring)
        {
            ++frames;
            if ((double)(now.QuadPart - measured.QuadPart) / frequency.QuadPart >= 3.0) break;
        }
    }
    double seconds = (double)(now.QuadPart - measured.QuadPart) / frequency.QuadPart;
    printf("{\"frames\":%u,\"seconds\":%.6f,\"fps\":%.3f,\"syncInterval\":0}\n", frames, seconds, frames / seconds);
    ID3D11RenderTargetView_Release(target);
    IDXGISwapChain_Release(chain);
    ID3D11DeviceContext_Release(context);
    ID3D11Device_Release(device);
    DestroyWindow(window);
    return 0;
}
