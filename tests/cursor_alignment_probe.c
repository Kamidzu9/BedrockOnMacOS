/* Manual Win32 coordinate diagnostic. No game, accounts or saves are opened.
 * Compare the system pointer with the green cross (GetCursorPos) and red cross
 * (WM_MOUSEMOVE/button client coordinates) after moving/resizing the window. */
#define UNICODE
#include <windows.h>
#include <windowsx.h>
#include <stdio.h>
static POINT message_point = {-100, -100};
static BOOL fullscreen;
static LONG_PTR old_style;
static RECT old_frame;
static void toggle(HWND hwnd)
{
    if (!fullscreen) {
        MONITORINFO monitor = {.cbSize = sizeof(monitor)};
        GetMonitorInfoW(MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), &monitor);
        old_style = GetWindowLongPtrW(hwnd, GWL_STYLE); GetWindowRect(hwnd, &old_frame);
        SetWindowLongPtrW(hwnd, GWL_STYLE, WS_POPUP | WS_VISIBLE);
        SetWindowPos(hwnd, NULL, monitor.rcMonitor.left, monitor.rcMonitor.top,
                     monitor.rcMonitor.right-monitor.rcMonitor.left,
                     monitor.rcMonitor.bottom-monitor.rcMonitor.top, SWP_NOZORDER | SWP_FRAMECHANGED);
    } else {
        SetWindowLongPtrW(hwnd, GWL_STYLE, old_style);
        SetWindowPos(hwnd, NULL, old_frame.left, old_frame.top,
                     old_frame.right-old_frame.left, old_frame.bottom-old_frame.top,
                     SWP_NOZORDER | SWP_FRAMECHANGED);
    }
    fullscreen = !fullscreen;
}
static void cross(HDC dc, POINT point, COLORREF color, int radius)
{
    HPEN pen = CreatePen(PS_SOLID, 2, color); HGDIOBJ previous = SelectObject(dc, pen);
    MoveToEx(dc, point.x-radius, point.y, NULL); LineTo(dc, point.x+radius, point.y);
    MoveToEx(dc, point.x, point.y-radius, NULL); LineTo(dc, point.x, point.y+radius);
    SelectObject(dc, previous); DeleteObject(pen);
}
static LRESULT CALLBACK proc(HWND hwnd, UINT msg, WPARAM w, LPARAM l)
{
    switch (msg) {
    case WM_MOUSEMOVE: case WM_LBUTTONDOWN: case WM_RBUTTONDOWN:
        message_point = (POINT){GET_X_LPARAM(l), GET_Y_LPARAM(l)};
        if (msg != WM_MOUSEMOVE) {
            POINT screen; GetCursorPos(&screen); POINT client = screen; ScreenToClient(hwnd, &client);
            RECT rect; GetClientRect(hwnd, &rect);
            printf("CLICK screen=%ld,%ld cursorClient=%ld,%ld messageClient=%ld,%ld clientSize=%ld,%ld dpi=%u\n",
                   screen.x, screen.y, client.x, client.y, message_point.x, message_point.y,
                   rect.right, rect.bottom, GetDpiForWindow(hwnd)); fflush(stdout);
        }
        InvalidateRect(hwnd, NULL, TRUE); return 0;
    case WM_TIMER: case WM_SIZE: case WM_MOVE: InvalidateRect(hwnd, NULL, TRUE); return 0;
    case WM_KEYDOWN:
        if (w == 'G') toggle(hwnd);
        if (w == VK_ESCAPE) DestroyWindow(hwnd);
        return 0;
    case WM_PAINT: {
        PAINTSTRUCT ps; HDC dc = BeginPaint(hwnd, &ps); RECT rect; GetClientRect(hwnd, &rect);
        POINT cursor; GetCursorPos(&cursor); ScreenToClient(hwnd, &cursor);
        for (int y = 1; y <= 3; y++) for (int x = 1; x <= 3; x++) {
            int cx = rect.right*x/4, cy = rect.bottom*y/4;
            Ellipse(dc, cx-12, cy-12, cx+12, cy+12);
        }
        cross(dc, cursor, RGB(0,170,0), 18); cross(dc, message_point, RGB(220,0,0), 10);
        wchar_t text[512];
        swprintf(text, 512, L"Green: GetCursorPos (%ld,%ld)  Red: mouse message (%ld,%ld)\n"
                 L"Client %ld x %ld; DPI %u. Move between displays and resize.\n"
                 L"G: game fullscreen. Green window button: native fullscreen. Escape: close.",
                 cursor.x, cursor.y, message_point.x, message_point.y,
                 rect.right, rect.bottom, GetDpiForWindow(hwnd));
        rect.left = rect.top = 12; DrawTextW(dc, text, -1, &rect, DT_LEFT | DT_WORDBREAK);
        EndPaint(hwnd, &ps); return 0;
    }
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(hwnd, msg, w, l);
}
int main(void)
{
    SetProcessDPIAware();
    WNDCLASSW wc = {0}; wc.lpfnWndProc = proc; wc.hInstance = GetModuleHandleW(NULL);
    wc.lpszClassName = L"BlockintoshCursorAlignmentProbe";
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW+1); wc.hCursor = LoadCursorW(NULL, IDC_ARROW);
    RegisterClassW(&wc);
    HWND hwnd = CreateWindowW(wc.lpszClassName, L"Blockintosh cursor alignment diagnostic",
                             WS_OVERLAPPEDWINDOW, 160, 160, 850, 600, NULL, NULL, wc.hInstance, NULL);
    if (!hwnd) return 2;
    ShowWindow(hwnd, SW_SHOWNORMAL); SetTimer(hwnd, 1, 100, NULL);
    MSG msg; while (GetMessageW(&msg, NULL, 0, 0) > 0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    return 0;
}
