/* Interactive Wine clipboard fixture. Logs booleans and key state only. */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <shellapi.h>
#include <stdio.h>
#include <wchar.h>

static const WCHAR fixture[] = L"Blockintosh caf\x00e9 \x65e5\x672c\x8a9e\r\nLine two";
static FILE *output;
static HWND edit;
static WNDPROC edit_proc;
static const WCHAR host_fixture[] = L"Mac to Wine caf\x00e9 \x65e5\x672c\x8a9e\nLine two";

static BOOL same_text(const WCHAR *left, const WCHAR *right)
{
    for (;;) {
        while (*left == '\r') ++left;
        while (*right == '\r') ++right;
        if (*left != *right) return FALSE;
        if (!*left) return TRUE;
        ++left; ++right;
    }
}

static LRESULT CALLBACK input_proc(HWND window, UINT message, WPARAM key, LPARAM detail)
{
    if ((message == WM_KEYDOWN || message == WM_KEYUP) &&
        (key == 'A' || key == 'C' || key == 'V' || key == 'X' || key == 'Z' || key == 'Y')) {
        fprintf(output, "{\"type\":\"key\",\"key\":%u,\"down\":%s,\"control\":%s}\n",
            (unsigned)key, message == WM_KEYDOWN ? "true" : "false",
            (GetKeyState(VK_CONTROL) & 0x8000) ? "true" : "false");
        fflush(output);
    }
    return CallWindowProcW(edit_proc, window, message, key, detail);
}

static LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam)
{
    if (message == WM_CREATE) {
        CreateWindowW(L"STATIC", L"Test Command and Control copy/paste. Expected: Unicode text and two lines.",
            WS_VISIBLE | WS_CHILD, 15, 12, 650, 24, window, NULL, NULL, NULL);
        edit = CreateWindowExW(WS_EX_CLIENTEDGE, L"EDIT", fixture,
            WS_VISIBLE | WS_CHILD | WS_TABSTOP | ES_MULTILINE | ES_AUTOVSCROLL,
            15, 45, 650, 150, window, (HMENU)101, NULL, NULL);
        edit_proc = (WNDPROC)SetWindowLongPtrW(edit, GWLP_WNDPROC, (LONG_PTR)input_proc);
        SendMessageW(edit, WM_SETFONT, (WPARAM)GetStockObject(DEFAULT_GUI_FONT), TRUE);
        CreateWindowW(L"BUTTON", L"CHECK TEXT AND CLIPBOARD", WS_VISIBLE | WS_CHILD | WS_TABSTOP,
            15, 215, 280, 35, window, (HMENU)102, NULL, NULL);
        SetFocus(edit);
        return 0;
    }
    if (message == WM_COMMAND && LOWORD(wparam) == 102) {
        WCHAR text[1024]; BOOL matches = FALSE, opened = OpenClipboard(window);
        GetWindowTextW(edit, text, 1024);
        if (opened) {
            HANDLE value = GetClipboardData(CF_UNICODETEXT);
            const WCHAR *data = value ? GlobalLock(value) : NULL;
            if (data) { matches = same_text(data, fixture); GlobalUnlock(value); }
            CloseClipboard();
        }
        fprintf(output, "{\"type\":\"check\",\"textMatches\":%s,\"clipboardMatches\":%s,\"clipboardOpened\":%s}\n",
            same_text(text, fixture) ? "true" : "false", matches ? "true" : "false", opened ? "true" : "false");
        fflush(output);
        return 0;
    }
    if (message == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcW(window, message, wparam, lparam);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, WCHAR *command, int show)
{
    int count; WCHAR **arguments = CommandLineToArgvW(GetCommandLineW(), &count);
    (void)previous; (void)command;
    if ((count != 2 && count != 3) || !(output = _wfopen(arguments[1], L"a"))) return 2;
    WNDCLASSW type = {0}; type.lpfnWndProc = window_proc; type.hInstance = instance;
    type.lpszClassName = L"BlockintoshClipboardProbe"; type.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    type.hCursor = LoadCursorW(NULL, IDC_ARROW); RegisterClassW(&type);
    HWND window = CreateWindowW(type.lpszClassName, L"Blockintosh Clipboard QA", WS_OVERLAPPEDWINDOW,
        CW_USEDEFAULT, CW_USEDEFAULT, 700, 320, NULL, NULL, instance, NULL);
    if (count == 3 && !wcscmp(arguments[2], L"--bridge")) {
        WCHAR signal[MAX_PATH]; BOOL written = FALSE;
        if (OpenClipboard(window)) {
            HGLOBAL value = GlobalAlloc(GMEM_MOVEABLE, sizeof(fixture));
            WCHAR *data = value ? GlobalLock(value) : NULL;
            if (data) {
                memcpy(data, fixture, sizeof(fixture)); GlobalUnlock(value);
                if (EmptyClipboard() && SetClipboardData(CF_UNICODETEXT, value)) written = TRUE;
                else GlobalFree(value);
            }
            CloseClipboard();
        }
        _snwprintf(signal, MAX_PATH, L"%ls.windows-ready", arguments[1]);
        FILE *ready = _wfopen(signal, L"w"); if (ready) fclose(ready);
        _snwprintf(signal, MAX_PATH, L"%ls.host-ready", arguments[1]);
        DWORD start = GetTickCount(); MSG message;
        while (GetFileAttributesW(signal) == INVALID_FILE_ATTRIBUTES && GetTickCount() - start < 30000) {
            while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&message); DispatchMessageW(&message); }
            Sleep(10);
        }
        BOOL received = FALSE; start = GetTickCount();
        while (!received && GetTickCount() - start < 5000) {
            while (PeekMessageW(&message, NULL, 0, 0, PM_REMOVE)) { TranslateMessage(&message); DispatchMessageW(&message); }
            if (OpenClipboard(window)) {
                HANDLE value = GetClipboardData(CF_UNICODETEXT);
                const WCHAR *data = value ? GlobalLock(value) : NULL;
                if (data) { received = same_text(data, host_fixture); GlobalUnlock(value); }
                CloseClipboard();
            }
            if (!received) Sleep(20);
        }
        fprintf(output, "{\"type\":\"bridge\",\"windowsWrite\":%s,\"hostReadMatches\":%s}\n", written ? "true" : "false", received ? "true" : "false");
        fclose(output); DestroyWindow(window); LocalFree(arguments);
        return written && received ? 0 : 1;
    }
    ShowWindow(window, show); SetFocus(edit);
    MSG message;
    while (GetMessageW(&message, NULL, 0, 0) > 0) { TranslateMessage(&message); DispatchMessageW(&message); }
    fclose(output); LocalFree(arguments); return 0;
}
