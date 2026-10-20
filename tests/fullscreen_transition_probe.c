/* Isolated window-state exercise; no game, account or player data. */
#define UNICODE
#include <windows.h>
#include <stdio.h>
static BOOL game_fullscreen;
static LONG_PTR saved_style;
static RECT saved_frame;
static void toggle_game_fullscreen(HWND hwnd) {
    if (!game_fullscreen) {
        MONITORINFO monitor={.cbSize=sizeof(monitor)};
        GetMonitorInfoW(MonitorFromWindow(hwnd,MONITOR_DEFAULTTONEAREST),&monitor);
        saved_style=GetWindowLongPtrW(hwnd,GWL_STYLE); GetWindowRect(hwnd,&saved_frame);
        SetWindowLongPtrW(hwnd,GWL_STYLE,WS_POPUP|WS_VISIBLE);
        SetWindowPos(hwnd,NULL,monitor.rcMonitor.left,monitor.rcMonitor.top,
                     monitor.rcMonitor.right-monitor.rcMonitor.left,monitor.rcMonitor.bottom-monitor.rcMonitor.top,
                     SWP_NOZORDER|SWP_FRAMECHANGED|SWP_SHOWWINDOW);
    } else {
        SetWindowLongPtrW(hwnd,GWL_STYLE,saved_style);
        SetWindowPos(hwnd,NULL,saved_frame.left,saved_frame.top,saved_frame.right-saved_frame.left,
                     saved_frame.bottom-saved_frame.top,SWP_NOZORDER|SWP_FRAMECHANGED|SWP_SHOWWINDOW);
    }
    game_fullscreen=!game_fullscreen;
    printf("GAME_FULLSCREEN=%d\n",game_fullscreen); fflush(stdout);
}
static LRESULT CALLBACK proc(HWND hwnd,UINT msg,WPARAM w,LPARAM l) {
    switch(msg) {
    case WM_KEYDOWN:
        if(w=='G') { toggle_game_fullscreen(hwnd); return 0; }
        if(w==VK_ESCAPE) { DestroyWindow(hwnd); return 0; }
        break;
    case WM_PAINT: {
        PAINTSTRUCT paint; HDC dc=BeginPaint(hwnd,&paint); RECT rect;
        GetClientRect(hwnd,&rect); rect.left+=24;rect.top+=24;
        DrawTextW(dc,L"Blockintosh fullscreen controls diagnostic\n\nG: toggle simulated in-game fullscreen\nGreen macOS button: native fullscreen\nEscape: close\n\nNo Minecraft, accounts or player data are opened.",-1,&rect,DT_LEFT|DT_WORDBREAK);
        EndPaint(hwnd,&paint); return 0;
    }
    case WM_SIZE: InvalidateRect(hwnd,NULL,TRUE); break;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    }
    return DefWindowProcW(hwnd,msg,w,l);
}
int main(void) {
    SetProcessDPIAware();
    WNDCLASSW wc={0};wc.lpfnWndProc=proc;wc.hInstance=GetModuleHandleW(NULL);
    wc.lpszClassName=L"BlockintoshFullscreenControlsProbe";wc.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);
    wc.hCursor=LoadCursorW(NULL,IDC_ARROW);RegisterClassW(&wc);
    HWND hwnd=CreateWindowW(wc.lpszClassName,L"Blockintosh fullscreen controls diagnostic",WS_OVERLAPPEDWINDOW,
                             160,160,850,500,NULL,NULL,wc.hInstance,NULL);
    if (!hwnd) return 2;
    ShowWindow(hwnd, SW_SHOWNORMAL);
    SetForegroundWindow(hwnd);
    MSG msg;while(GetMessageW(&msg,NULL,0,0)>0){TranslateMessage(&msg);DispatchMessageW(&msg);}
    return 0;
}
