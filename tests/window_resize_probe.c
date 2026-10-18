/* Window geometry diagnostic; no game, account, or player data is opened. */
#define UNICODE
#define COBJMACROS
#include <windows.h>
#include <d3d11.h>
#include <stdio.h>
#include <stdlib.h>

static unsigned sizes, positions, enter_size, exit_size;
static DWORD start;
static ID3D11Device *device;
static ID3D11DeviceContext *context;
static IDXGISwapChain *swapchain;
static ID3D11RenderTargetView *target;
static BOOL resize_pending;
static BOOL renderer_error;

static BOOL resize_renderer(HWND hwnd)
{
    RECT rect;
    GetClientRect(hwnd, &rect);
    if (!rect.right || !rect.bottom) return TRUE;
    ID3D11DeviceContext_OMSetRenderTargets(context, 0, NULL, NULL);
    if (target) { ID3D11RenderTargetView_Release(target); target = NULL; }
    HRESULT hr = IDXGISwapChain_ResizeBuffers(swapchain, 0, rect.right, rect.bottom, DXGI_FORMAT_UNKNOWN, 0);
    printf("BUFFERS resize=%08lx requested=%ld,%ld\n", hr, rect.right, rect.bottom);
    if (FAILED(hr)) return FALSE;
    ID3D11Texture2D *buffer = NULL;
    hr = IDXGISwapChain_GetBuffer(swapchain, 0, &IID_ID3D11Texture2D, (void **)&buffer);
    if (FAILED(hr)) return FALSE;
    D3D11_TEXTURE2D_DESC desc;
    ID3D11Texture2D_GetDesc(buffer, &desc);
    printf("BACKBUFFER size=%u,%u\n", desc.Width, desc.Height);
    hr = ID3D11Device_CreateRenderTargetView(device, (ID3D11Resource *)buffer, NULL, &target);
    ID3D11Texture2D_Release(buffer);
    return SUCCEEDED(hr);
}

static void report(HWND hwnd, const char *reason)
{
    RECT client, frame;
    GetClientRect(hwnd, &client);
    GetWindowRect(hwnd, &frame);
    printf("WINDOW t=%lu reason=%s client=%ld,%ld frame=%ld,%ld,%ld,%ld sizes=%u positions=%u enter=%u exit=%u\n",
           GetTickCount() - start, reason, client.right, client.bottom,
           frame.left, frame.top, frame.right, frame.bottom,
           sizes, positions, enter_size, exit_size);
}

static LRESULT CALLBACK proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l)
{
    switch (msg)
    {
    case WM_SIZE:
        ++sizes;
        resize_pending = TRUE;
        printf("SIZE state=%llu width=%u height=%u\n", (unsigned long long)w, LOWORD(l), HIWORD(l));
        report(hwnd, "WM_SIZE");
        InvalidateRect(hwnd, NULL, TRUE);
        break;
    case WM_WINDOWPOSCHANGED:
        ++positions;
        report(hwnd, "WM_WINDOWPOSCHANGED");
        break; /* DefWindowProc must generate WM_SIZE/WM_MOVE. */
    case WM_ENTERSIZEMOVE: ++enter_size; report(hwnd, "WM_ENTERSIZEMOVE"); break;
    case WM_EXITSIZEMOVE: ++exit_size; report(hwnd, "WM_EXITSIZEMOVE"); break;
    case WM_TIMER: report(hwnd, "timer"); break;
    case WM_KEYDOWN:
        if (w == VK_ESCAPE) DestroyWindow(hwnd);
        break;
    case WM_PAINT:
    {
        PAINTSTRUCT paint;
        HDC dc = BeginPaint(hwnd, &paint);
        RECT rect;
        char text[512];
        GetClientRect(hwnd, &rect);
        snprintf(text, sizeof(text), "Client size: %ld x %ld | WM_SIZE events: %u\n\nResize this window by dragging its edge.\nUse the green macOS title-bar button to enter fullscreen, then exit fullscreen.\nPress Escape when finished. No game or player data is opened.", rect.right, rect.bottom, sizes);
        rect.left += 16; rect.top += 16;
        if (!swapchain) DrawTextA(dc, text, -1, &rect, DT_LEFT | DT_WORDBREAK);
        EndPaint(hwnd, &paint);
        return 0;
    }
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(hwnd, msg, w, l);
}

int main(int argc, char **argv)
{
    if (argc > 1 && !freopen(argv[1], "w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    start = GetTickCount();
    SetProcessDPIAware();
    WNDCLASSW wc = {0};
    wc.lpfnWndProc = proc;
    wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"BlockintoshResizeProbe";
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    wc.hCursor = LoadCursorW(NULL, IDC_ARROW);
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowW(wc.lpszClassName, L"Blockintosh resize diagnostic", WS_OVERLAPPEDWINDOW,
                              100, 100, 720, 420, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) return 3;
    ShowWindow(hwnd, SW_SHOWNORMAL);
    SetForegroundWindow(hwnd);
    SetTimer(hwnd, 1, 1000, NULL);
    DWORD duration = argc > 2 ? (DWORD)atoi(argv[2]) * 1000 : 300000;
    if (argc > 3)
    {
        SetWindowTextW(hwnd, L"Blockintosh Metal resize diagnostic - entire window should be blue");
        DXGI_SWAP_CHAIN_DESC desc = {0};
        desc.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        desc.SampleDesc.Count = 1;
        desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
        desc.BufferCount = 2;
        desc.OutputWindow = hwnd;
        desc.Windowed = TRUE;
        desc.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;
        HRESULT hr = D3D11CreateDeviceAndSwapChain(NULL, D3D_DRIVER_TYPE_HARDWARE, NULL, 0,
                        NULL, 0, D3D11_SDK_VERSION, &desc, &swapchain, &device, NULL, &context);
        printf("RENDERER create=%08lx\n", hr);
        if (FAILED(hr)) return 4;
        resize_pending = TRUE;
    }
    /* Device creation can take several seconds on a cold renderer. Start the
     * resize schedule afterward so its initial size is actually presented. */
    start = GetTickCount();
    unsigned auto_step = 0;
    while (GetTickCount() - start < duration)
    {
        MSG msg;
        while (PeekMessageW(&msg, NULL, 0, 0, PM_REMOVE))
        {
            if (msg.message == WM_QUIT) goto done;
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        if (argc > 4 && GetTickCount() - start > (auto_step + 1) * 2000 && auto_step < 3)
        {
            static const int widths[] = {1100, 540, 900}, heights[] = {700, 350, 600};
            SetWindowPos(hwnd, NULL, 0, 0, widths[auto_step], heights[auto_step], SWP_NOMOVE | SWP_NOZORDER);
            ++auto_step;
        }
        if (swapchain)
        {
            if (resize_pending)
            {
                resize_pending = FALSE;
                if (!resize_renderer(hwnd)) { renderer_error = TRUE; break; }
            }
            const float blue[] = {0.05f, 0.35f, 0.8f, 1.0f};
            if (target) ID3D11DeviceContext_ClearRenderTargetView(context, target, blue);
            HRESULT hr = IDXGISwapChain_Present(swapchain, 1, 0);
            if (FAILED(hr)) { printf("PRESENT error=%08lx\n", hr); renderer_error = TRUE; break; }
        }
        Sleep(10);
    }
    DestroyWindow(hwnd);
done:
    if (target) ID3D11RenderTargetView_Release(target);
    if (swapchain) IDXGISwapChain_Release(swapchain);
    if (context) ID3D11DeviceContext_Release(context);
    if (device) ID3D11Device_Release(device);
    printf("END sizes=%u positions=%u enter=%u exit=%u\n", sizes, positions, enter_size, exit_size);
    return renderer_error ? 5 : 0;
}
