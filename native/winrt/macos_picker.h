/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Private filesystem RPC to the host's NSOpenPanel. No shell invocation.
 */
#define PICKER_MAX_MESSAGE (128 * 1024)

static HRESULT macos_pick_files( BOOL multiple, UINT32 filter_count, HSTRING *filters,
                                 CRITICAL_SECTION *cs, BOOL *cancel_requested,
                                 WCHAR **paths, UINT32 *count )
{
    WCHAR directory[1024], identifier[40], request[1100], temporary[1100], response[1100];
    GUID guid;
    HANDLE file = INVALID_HANDLE_VALUE;
    DWORD mode = multiple, written, size, read, length;
    UINT32 filter_length, i;
    ULONGLONG started = GetTickCount64();
    BYTE *data = NULL;
    WCHAR *cursor, *end;
    HRESULT hr = E_FAIL;
    BOOL canceled;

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
    if (!WriteFile( file, &mode, sizeof(mode), &written, NULL ) || written != sizeof(mode)) goto done;
    size = sizeof(mode) + 2 * sizeof(WCHAR);
    for (i = 0; i < filter_count; ++i)
    {
        const WCHAR *filter = WindowsGetStringRawBuffer( filters[i], &filter_length );
        length = filter_length;
        if (length > 32 || size + (length + 1) * sizeof(WCHAR) > PICKER_MAX_MESSAGE) goto done;
        size += (length + 1) * sizeof(WCHAR);
        if (!WriteFile( file, filter, (length + 1) * sizeof(WCHAR), &written, NULL ) ||
            written != (length + 1) * sizeof(WCHAR)) goto done;
    }
    if (!WriteFile( file, L"\0", (filter_count ? 1 : 2) * sizeof(WCHAR), &written, NULL )) goto done;
    CloseHandle( file );
    file = INVALID_HANDLE_VALUE;
    if (!MoveFileW( temporary, request )) goto done;
    for (;;)
    {
        EnterCriticalSection( cs );
        canceled = *cancel_requested;
        LeaveCriticalSection( cs );
        if (canceled) { hr = E_ABORT; goto done; }
        file = CreateFileW( response, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL );
        if (file != INVALID_HANDLE_VALUE) break;
        if (GetTickCount64() - started > 2 * 60 * 60 * 1000) { hr = HRESULT_FROM_WIN32(ERROR_TIMEOUT); goto done; }
        Sleep( 50 );
    }
    size = GetFileSize( file, NULL );
    if (size < 8 || size > PICKER_MAX_MESSAGE || size % 2) goto done;
    if (!(data = malloc( size ))) { hr = E_OUTOFMEMORY; goto done; }
    if (!ReadFile( file, data, size, &read, NULL ) || read != size) goto done;
    hr = *(HRESULT *)data;
    if (FAILED(hr)) goto done;
    cursor = (WCHAR *)(data + sizeof(DWORD));
    end = (WCHAR *)(data + size);
    if (end[-1] || end[-2]) { hr = E_FAIL; goto done; }
    while (*cursor)
    {
        length = wcslen( cursor );
        if (cursor + length + 1 >= end || ++*count > (multiple ? 1024 : 1)) { hr = E_FAIL; goto done; }
        cursor += length + 1;
    }
    /* Copy so the caller owns a normal, NUL-separated WCHAR buffer. */
    if (!(*paths = malloc( size - sizeof(DWORD) ))) { hr = E_OUTOFMEMORY; goto done; }
    memcpy( *paths, data + sizeof(DWORD), size - sizeof(DWORD) );
done:
    if (file != INVALID_HANDLE_VALUE) CloseHandle( file );
    DeleteFileW( temporary );
    DeleteFileW( request );
    DeleteFileW( response );
    free( data );
    return hr;
}
