/* Real D3D12 swapchain pacing measurement; no Minecraft or player data. */
#define COBJMACROS
#include <windows.h>
#include <initguid.h>
#include <dxgi1_4.h>
#include <d3d12.h>
#include <stdio.h>
#include <stdlib.h>
#define CHECK(call) do { HRESULT result = (call); if (FAILED(result)) { printf("{\"error\":\"%s\",\"hr\":%lu}\n", #call, (unsigned long)result); return 5; } } while (0)
static LRESULT CALLBACK proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l)
{ return DefWindowProcA(hwnd, msg, w, l); }
static DWORD image_size(const char *name)
{
    BYTE *base = (BYTE *)GetModuleHandleA(name);
    if (!base) return 0;
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(base + dos->e_lfanew);
    return nt->OptionalHeader.SizeOfImage;
}
int main(int argc, char **argv)
{
    if (argc != 2 || !freopen(argv[1], "w", stdout)) return 2;
    SetProcessDPIAware();
    WNDCLASSA wc = {0}; wc.lpfnWndProc = proc; wc.hInstance = GetModuleHandleA(NULL);
    wc.lpszClassName = "BlockintoshD3D12PacingProbe";
    if (!RegisterClassA(&wc)) return 3;
    HWND hwnd = CreateWindowA(wc.lpszClassName, "Blockintosh D3D12 pacing diagnostic",
        WS_OVERLAPPEDWINDOW, 100, 100, 320, 240, NULL, NULL, wc.hInstance, NULL);
    if (getenv("BOM_PACING_PROBE_FULLSCREEN")) {
        MONITORINFO monitor = {.cbSize = sizeof(monitor)};
        GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), &monitor);
        SetWindowLongPtrW(hwnd, GWL_STYLE, WS_POPUP | WS_VISIBLE);
        SetWindowPos(hwnd, NULL, monitor.rcMonitor.left, monitor.rcMonitor.top,
                     monitor.rcMonitor.right-monitor.rcMonitor.left,
                     monitor.rcMonitor.bottom-monitor.rcMonitor.top, SWP_NOZORDER | SWP_FRAMECHANGED);
    }
    ShowWindow(hwnd, SW_SHOWNORMAL); SetForegroundWindow(hwnd);
    HMODULE module = LoadLibraryA("d3d12.dll");
    HRESULT (WINAPI *create)(IUnknown *, D3D_FEATURE_LEVEL, REFIID, void **) =
        (void *)GetProcAddress(module, "D3D12CreateDevice");
    if (!create) return 4;
    ID3D12Device *device; ID3D12CommandQueue *queue; IDXGIFactory2 *factory;
    CHECK(create(NULL, D3D_FEATURE_LEVEL_11_0, &IID_ID3D12Device, (void **)&device));
    CHECK(CreateDXGIFactory1(&IID_IDXGIFactory2, (void **)&factory));
    D3D12_COMMAND_QUEUE_DESC qdesc = {.Type = D3D12_COMMAND_LIST_TYPE_DIRECT};
    CHECK(ID3D12Device_CreateCommandQueue(device, &qdesc, &IID_ID3D12CommandQueue, (void **)&queue));
    DXGI_SWAP_CHAIN_DESC1 desc = {0};
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1; desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    desc.BufferCount = 2; desc.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    IDXGISwapChain1 *chain1; IDXGISwapChain3 *chain;
    CHECK(IDXGIFactory2_CreateSwapChainForHwnd(factory, (IUnknown *)queue, hwnd, &desc, NULL, NULL, &chain1));
    CHECK(IDXGISwapChain1_QueryInterface(chain1, &IID_IDXGISwapChain3, (void **)&chain));
    if (getenv("BOM_PACING_PROBE_RESIZE")) {
        if (!SetWindowPos(hwnd, NULL, 100, 100, GetSystemMetrics(SM_CXSCREEN) / 2,
                          GetSystemMetrics(SM_CYSCREEN) / 2, SWP_NOZORDER)) return 7;
        CHECK(IDXGISwapChain3_ResizeBuffers(chain, 0, 0, 0, DXGI_FORMAT_UNKNOWN, 0));
    }
    BOOL cursor_round_trip = TRUE;
    if (getenv("BOM_PACING_PROBE_GEOMETRY")) {
        POINT saved, actual, target = {GetSystemMetrics(SM_CXSCREEN) / 3, GetSystemMetrics(SM_CYSCREEN) / 3};
        if (!GetCursorPos(&saved) || !SetCursorPos(target.x, target.y)) return 8;
        Sleep(100);
        cursor_round_trip = GetCursorPos(&actual) && abs(actual.x - target.x) <= 2 && abs(actual.y - target.y) <= 2;
        SetCursorPos(saved.x, saved.y);
        if (!cursor_round_trip) return 8;
    }
    ID3D12CommandAllocator *allocator; ID3D12GraphicsCommandList *list; ID3D12Fence *fence;
    CHECK(ID3D12Device_CreateCommandAllocator(device, D3D12_COMMAND_LIST_TYPE_DIRECT, &IID_ID3D12CommandAllocator, (void **)&allocator));
    CHECK(ID3D12Device_CreateCommandList(device, 0, D3D12_COMMAND_LIST_TYPE_DIRECT, allocator, NULL, &IID_ID3D12GraphicsCommandList, (void **)&list));
    CHECK(ID3D12GraphicsCommandList_Close(list));
    CHECK(ID3D12Device_CreateFence(device, 0, D3D12_FENCE_FLAG_NONE, &IID_ID3D12Fence, (void **)&fence));
    D3D12_DESCRIPTOR_HEAP_DESC heap_desc = {.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV, .NumDescriptors = 2};
    ID3D12DescriptorHeap *heap; ID3D12Resource *buffers[2];
    CHECK(ID3D12Device_CreateDescriptorHeap(device, &heap_desc, &IID_ID3D12DescriptorHeap, (void **)&heap));
    D3D12_CPU_DESCRIPTOR_HANDLE handles[2];
    /* MinGW's struct-return macros require the explicit output argument. */
    heap->lpVtbl->GetCPUDescriptorHandleForHeapStart(heap, &handles[0]);
    handles[1].ptr = handles[0].ptr + ID3D12Device_GetDescriptorHandleIncrementSize(device, D3D12_DESCRIPTOR_HEAP_TYPE_RTV);
    for (UINT i = 0; i < 2; i++) {
        CHECK(IDXGISwapChain3_GetBuffer(chain, i, &IID_ID3D12Resource, (void **)&buffers[i]));
        ID3D12Device_CreateRenderTargetView(device, buffers[i], NULL, handles[i]);
    }
    HANDLE event = CreateEventW(NULL, FALSE, FALSE, NULL); UINT64 serial = 0;
    LARGE_INTEGER frequency, start, now, measured; QueryPerformanceFrequency(&frequency);
    const char *warmup = getenv("BOM_PACING_PROBE_WARMUP_SECONDS");
    double warmup_seconds = warmup ? atof(warmup) : 0.5;
    QueryPerformanceCounter(&start); measured = start; unsigned frames = 0; BOOL measuring = FALSE;
    for (;;) {
        MSG message; while (PeekMessageA(&message, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&message); DispatchMessageA(&message); }
        UINT index = IDXGISwapChain3_GetCurrentBackBufferIndex(chain);
        CHECK(ID3D12CommandAllocator_Reset(allocator));
        CHECK(ID3D12GraphicsCommandList_Reset(list, allocator, NULL));
        D3D12_RESOURCE_BARRIER barrier = {.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION};
        barrier.Transition.pResource = buffers[index]; barrier.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
        barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_PRESENT; barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_RENDER_TARGET;
        ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
        const float color[] = {0.05f, 0.35f, 0.8f, 1};
        ID3D12GraphicsCommandList_ClearRenderTargetView(list, handles[index], color, 0, NULL);
        barrier.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET; barrier.Transition.StateAfter = D3D12_RESOURCE_STATE_PRESENT;
        ID3D12GraphicsCommandList_ResourceBarrier(list, 1, &barrier);
        CHECK(ID3D12GraphicsCommandList_Close(list));
        ID3D12CommandList *commands[] = {(ID3D12CommandList *)list};
        ID3D12CommandQueue_ExecuteCommandLists(queue, 1, commands);
        CHECK(IDXGISwapChain3_Present(chain, 0, 0));
        CHECK(ID3D12CommandQueue_Signal(queue, fence, ++serial));
        if (ID3D12Fence_GetCompletedValue(fence) < serial) {
            CHECK(ID3D12Fence_SetEventOnCompletion(fence, serial, event));
            if (WaitForSingleObject(event, 10000) != WAIT_OBJECT_0) return 6;
        }
        QueryPerformanceCounter(&now);
        if (!measuring && (double)(now.QuadPart-start.QuadPart)/frequency.QuadPart >= warmup_seconds) { measuring = TRUE; measured = now; }
        else if (measuring && ++frames && (double)(now.QuadPart-measured.QuadPart)/frequency.QuadPart >= 3) break;
    }
    double seconds = (double)(now.QuadPart-measured.QuadPart)/frequency.QuadPart;
    D3D12_RESOURCE_DESC rendered;
    buffers[0]->lpVtbl->GetDesc(buffers[0], &rendered);
    HDC desktop = GetDC(NULL);
    int caps_width = GetDeviceCaps(desktop, HORZRES), caps_height = GetDeviceCaps(desktop, VERTRES);
    ReleaseDC(NULL, desktop);
    printf("{\"frames\":%u,\"seconds\":%.6f,\"fps\":%.3f,\"syncInterval\":0,\"d3d12ImageSize\":%lu,\"dxgiImageSize\":%lu,"
           "\"bufferWidth\":%llu,\"bufferHeight\":%u,\"screenWidth\":%d,\"screenHeight\":%d,\"capsWidth\":%d,\"capsHeight\":%d,\"cursorRoundTrip\":%s}\n",
        frames, seconds, frames/seconds, (unsigned long)image_size("d3d12.dll"), (unsigned long)image_size("dxgi.dll"),
        (unsigned long long)rendered.Width, rendered.Height, GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN),
        caps_width, caps_height, cursor_round_trip ? "true" : "false");
    CloseHandle(event); ID3D12Fence_Release(fence); ID3D12GraphicsCommandList_Release(list);
    ID3D12CommandAllocator_Release(allocator); ID3D12DescriptorHeap_Release(heap);
    for (int i = 0; i < 2; i++) ID3D12Resource_Release(buffers[i]);
    IDXGISwapChain3_Release(chain); IDXGISwapChain1_Release(chain1); IDXGIFactory2_Release(factory);
    ID3D12CommandQueue_Release(queue); ID3D12Device_Release(device); DestroyWindow(hwnd);
    return 0;
}
