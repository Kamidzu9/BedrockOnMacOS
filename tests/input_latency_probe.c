/* By default, synthetic window-targeted queue-to-render testing, bypassing
 * HID/AppKit/GameInput. BOM_INPUT_PROBE_REAL_INPUT disables that sender and
 * counts OS-delivered keyboard/mouse events for up to 180 s (Escape exits).
 * Neither mode measures optical input-to-photon latency. */
#define COBJMACROS
#include <windows.h>
#include <d3d11.h>
#include <stdio.h>
#include <stdlib.h>

#define LIMIT 4096
static LARGE_INTEGER frequency;
static double sent[LIMIT], received[LIMIT], rendered[LIMIT], intervals[100000];
static unsigned pending, sent_count, interval_count;
static volatile LONG stop_sender;
static unsigned key_downs, key_ups, mouse_moves, mouse_downs, mouse_ups;
static BOOL finish_requested;
static double clock_ms(void) { LARGE_INTEGER t; QueryPerformanceCounter(&t); return 1000.0*t.QuadPart/frequency.QuadPart; }
static DWORD WINAPI sender(void *target)
{
    for (unsigned i=1;i<LIMIT && !InterlockedCompareExchange(&stop_sender,0,0);i++) {
        sent[i]=clock_ms();
        if (!PostMessageA((HWND)target,WM_APP+1,i,0)) break;
        sent_count=i;
        Sleep(37);
    }
    return 0;
}

static LRESULT CALLBACK proc(HWND window, UINT message, WPARAM w, LPARAM l)
{
    if (message==WM_KEYDOWN) ++key_downs;
    if (message==WM_KEYUP && w==VK_ESCAPE) finish_requested=TRUE;
    if (message==WM_KEYUP) ++key_ups;
    if (message==WM_MOUSEMOVE) ++mouse_moves;
    if (message==WM_LBUTTONDOWN) ++mouse_downs;
    if (message==WM_LBUTTONUP) ++mouse_ups;
    if (message==WM_APP+1 && w<LIMIT) { received[w]=clock_ms(); pending=(unsigned)w; return 0; }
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
    LARGE_INTEGER start, now, measured;
    QueryPerformanceFrequency(&frequency);
    QueryPerformanceCounter(&start);
    measured = start;
    unsigned frames = 0;
    BOOL measuring = FALSE;
    BOOL real_input=getenv("BOM_INPUT_PROBE_REAL_INPUT")!=NULL;
    HANDLE thread=real_input ? NULL : CreateThread(NULL,0,sender,window,0,NULL);
    if (!real_input && !thread) return 8;
    double previous=0;
    unsigned last_title=0;
    for (;;)
    {
        MSG message;
        while (PeekMessageA(&message, NULL, 0, 0, PM_REMOVE))
        {
            TranslateMessage(&message);
            DispatchMessageA(&message);
        }
        if (finish_requested) break;
        if (real_input && key_downs+key_ups+mouse_downs+mouse_ups+mouse_moves!=last_title) {
            last_title=key_downs+key_ups+mouse_downs+mouse_ups+mouse_moves;
            char title[200];
            snprintf(title,sizeof(title),"Input test: keys %u/%u, moves %u, clicks %u/%u",key_downs,key_ups,mouse_moves,mouse_downs,mouse_ups);
            SetWindowTextA(window,title);
        }
        const float blue[] = {(pending+key_downs+mouse_downs)%2 ? 0.8f : 0.05f, 0.35f, 0.8f, 1.0f};
        ID3D11DeviceContext_ClearRenderTargetView(context, target, blue);
        hr = IDXGISwapChain_Present(chain, 0, 0);
        if (FAILED(hr)) return 7;
        double finished=clock_ms();
        if (pending && !rendered[pending]) rendered[pending]=finished;
        if (measuring && previous && interval_count<100000) intervals[interval_count++]=finished-previous;
        previous=finished;
        QueryPerformanceCounter(&now);
        if (!measuring && (double)(now.QuadPart - start.QuadPart) / frequency.QuadPart >= 0.5)
        {
            measuring = TRUE;
            measured = now;
        }
        else if (measuring)
        {
            ++frames;
            if ((double)(now.QuadPart - measured.QuadPart) / frequency.QuadPart >= (real_input ? 180.0 : 4.0)) break;
        }
    }
    double seconds = (double)(now.QuadPart - measured.QuadPart) / frequency.QuadPart;
    InterlockedExchange(&stop_sender,1);
    if (thread) { WaitForSingleObject(thread,2000); CloseHandle(thread); }
    printf("{\"keyDowns\":%u,\"keyUps\":%u,\"mouseMoves\":%u,\"mouseDowns\":%u,\"mouseUps\":%u,\"frames\":%u,\"seconds\":%.6f,\"fps\":%.3f,\"syntheticQueueSamples\":[",key_downs,key_ups,mouse_moves,mouse_downs,mouse_ups,frames, seconds, frames / seconds);
    unsigned samples=0;
    for (unsigned i=1;i<=sent_count;i++) if (rendered[i] && sent[i]>=1000.0*measured.QuadPart/frequency.QuadPart) {
        printf("%s{\"queueMs\":%.6f,\"queueToPresentReturnMs\":%.6f}",samples++ ? "," : "",received[i]-sent[i],rendered[i]-sent[i]);
    }
    printf("],\"frameIntervalsMs\":[");
    for (unsigned i=0;i<interval_count;i++) printf("%s%.6f",i ? "," : "",intervals[i]);
    printf("]}\n");
    ID3D11RenderTargetView_Release(target);
    IDXGISwapChain_Release(chain);
    ID3D11DeviceContext_Release(context);
    ID3D11Device_Release(device);
    DestroyWindow(window);
    return 0;
}
