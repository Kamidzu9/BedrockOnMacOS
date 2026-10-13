/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Private filesystem RPC to the host's NSOpenPanel. No shell invocation.
 */
#include "winuser.h"

#define PICKER_MAX_MESSAGE (128 * 1024)

#define PICKER_REQUEST_V2 0x324b5042

static BOOL picker_append_string( BYTE *data, DWORD *size, const WCHAR *value, UINT32 length )
{
    UINT32 i;
    if (*size > PICKER_MAX_MESSAGE - sizeof(WCHAR) ||
        length > (PICKER_MAX_MESSAGE - *size) / sizeof(WCHAR) - 1) return FALSE;
    for (i = 0; i < length; ++i) if (!value[i]) return FALSE;
    memcpy( data + *size, value, length * sizeof(WCHAR) );
    *size += (length + 1) * sizeof(WCHAR);
    return TRUE;
}

/* A native panel lives in another process, but the calling Win32 apartment
 * still needs a modal message loop. In particular, deliver activation and
 * button-release events before running the game's import continuation. */
static BOOL picker_dispatch_messages( void )
{
    MSG message;
    while (PeekMessageW( &message, NULL, 0, 0, PM_REMOVE ))
    {
        if (message.message == WM_QUIT)
        {
            PostQuitMessage( message.wParam );
            return FALSE;
        }
        TranslateMessage( &message );
        DispatchMessageW( &message );
    }
    return TRUE;
}

/* mode: 0 single open, 1 multiple open, 2 save. */
static HRESULT macos_pick( HWND owner, DWORD mode, DWORD location, HSTRING commit, const WCHAR *name,
                           const WCHAR *extension, UINT32 filter_count, HSTRING *filters,
                           CRITICAL_SECTION *cs, BOOL *cancel_requested,
                           WCHAR **paths, UINT32 *count )
{
    WCHAR directory[1024], identifier[40], request[1100], temporary[1100], response[1100];
    GUID guid;
    HANDLE file = INVALID_HANDLE_VALUE;
    DWORD written, size, read, length;
    DWORD header[] = {PICKER_REQUEST_V2, mode, location, filter_count};
    UINT32 filter_length, i;
    ULONGLONG started = GetTickCount64();
    BYTE *data = NULL;
    WCHAR *cursor, *end;
    HRESULT hr = E_FAIL;
    BOOL canceled, owner_disabled = FALSE;
    HWND previous_focus = NULL;
    DWORD owner_process;

    *paths = NULL;
    *count = 0;
    length = GetEnvironmentVariableW( L"BOM_FILE_PICKER_DIR", directory, ARRAY_SIZE(directory) );
    if (!length || length >= ARRAY_SIZE(directory)) return HRESULT_FROM_WIN32(ERROR_NOT_READY);
    if (FAILED(hr = CoCreateGuid( &guid ))) return hr;
    StringFromGUID2( &guid, identifier, ARRAY_SIZE(identifier) );
    identifier[37] = 0; /* Drop braces; leave only the request UUID. */
    lstrcpyW( request, directory );
    lstrcatW( request, L"\\" );
    lstrcatW( request, identifier + 1 );
    lstrcpyW( temporary, request );
    lstrcpyW( response, request );
    lstrcatW( request, L".request" );
    lstrcatW( temporary, L".tmp" );
    lstrcatW( response, L".response" );
    file = CreateFileW( temporary, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL );
    if (file == INVALID_HANDLE_VALUE) return HRESULT_FROM_WIN32(GetLastError());
    hr = E_FAIL;
    if (!(data = calloc( 1, PICKER_MAX_MESSAGE ))) { hr = E_OUTOFMEMORY; goto done; }
    memcpy( data, header, sizeof(header) );
    size = sizeof(header);
    cursor = (WCHAR *)WindowsGetStringRawBuffer( commit, &filter_length );
    if (!picker_append_string( data, &size, cursor, filter_length ) ||
        !picker_append_string( data, &size, name, wcslen(name) ) ||
        !picker_append_string( data, &size, extension, wcslen(extension) )) goto done;
    for (i = 0; i < filter_count; ++i)
    {
        const WCHAR *filter = WindowsGetStringRawBuffer( filters[i], &filter_length );
        if (!picker_append_string( data, &size, filter, filter_length )) goto done;
    }
    if (size > PICKER_MAX_MESSAGE - sizeof(WCHAR)) goto done;
    size += sizeof(WCHAR); /* Extra NUL ends the message. */
    if (!WriteFile( file, data, size, &written, NULL ) || written != size) goto done;
    free( data );
    data = NULL;
    CloseHandle( file );
    file = INVALID_HANDLE_VALUE;
    /* Treat only a window in this process as the picker owner. */
    if (owner && (!IsWindow(owner) || !GetWindowThreadProcessId(owner, &owner_process) ||
                  owner_process != GetCurrentProcessId())) owner = NULL;
    if (owner && IsWindowEnabled(owner))
    {
        previous_focus = GetFocus();
        owner_disabled = TRUE;
        if (GetCapture() == owner) ReleaseCapture();
        EnableWindow( owner, FALSE );
    }
    if (!MoveFileW( temporary, request )) goto done;
    for (;;)
    {
        if (!picker_dispatch_messages()) { hr = E_ABORT; goto done; }
        if (owner && !IsWindow(owner)) { hr = E_ABORT; goto done; }
        EnterCriticalSection( cs );
        canceled = *cancel_requested;
        LeaveCriticalSection( cs );
        if (canceled) { hr = E_ABORT; goto done; }
        file = CreateFileW( response, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL );
        if (file != INVALID_HANDLE_VALUE) break;
        if (GetTickCount64() - started > 2 * 60 * 60 * 1000) { hr = HRESULT_FROM_WIN32(ERROR_TIMEOUT); goto done; }
        if (MsgWaitForMultipleObjectsEx( 0, NULL, 50, QS_ALLINPUT,
                                        MWMO_INPUTAVAILABLE | MWMO_ALERTABLE ) == WAIT_FAILED)
        { hr = HRESULT_FROM_WIN32(GetLastError()); goto done; }
    }
    hr = E_FAIL;
    size = GetFileSize( file, NULL );
    if (size < 8 || size > PICKER_MAX_MESSAGE || size % 2) goto done;
    if (!(data = malloc( size ))) { hr = E_OUTOFMEMORY; goto done; }
    if (!ReadFile( file, data, size, &read, NULL ) || read != size) goto done;
    hr = *(HRESULT *)data;
    if (FAILED(hr)) goto done;
    cursor = (WCHAR *)(data + sizeof(DWORD));
    end = (WCHAR *)(data + size);
    if (end[-1] || end[-2]) { hr = E_FAIL; goto done; }
    while (cursor < end - 1 && *cursor)
    {
        length = wcslen( cursor );
        if (cursor + length + 1 >= end || ++*count > (mode == 1 ? 1024 : 1)) { hr = E_FAIL; goto done; }
        cursor += length + 1;
    }
    if (cursor != end - 1 && !(cursor == end - 2 && !*count)) { hr = E_FAIL; goto done; }
    /* Copy so the caller owns a normal, NUL-separated WCHAR buffer. */
    if (!(*paths = malloc( size - sizeof(DWORD) ))) { hr = E_OUTOFMEMORY; goto done; }
    memcpy( *paths, data + sizeof(DWORD), size - sizeof(DWORD) );
done:
    if (file != INVALID_HANDLE_VALUE) CloseHandle( file );
    DeleteFileW( temporary );
    DeleteFileW( request );
    DeleteFileW( response );
    free( data );
    if (owner_disabled && IsWindow(owner))
    {
        EnableWindow( owner, TRUE );
        SetForegroundWindow( owner );
        if (GetWindowThreadProcessId(owner, NULL) == GetCurrentThreadId())
        {
            SetActiveWindow( owner );
            SetFocus( previous_focus && IsWindow(previous_focus) ? previous_focus : owner );
        }
    }
    if (FAILED(hr)) { free( *paths ); *paths = NULL; *count = 0; }
    return hr;
}

static HRESULT macos_pick_files( HWND owner, BOOL multiple, UINT32 filter_count, HSTRING *filters,
                                 DWORD location, HSTRING commit, CRITICAL_SECTION *cs,
                                 BOOL *cancel_requested, WCHAR **paths, UINT32 *count )
{
    return macos_pick( owner, multiple ? 1 : 0, location, commit, L"", L"", filter_count,
                       filters, cs, cancel_requested, paths, count );
}
