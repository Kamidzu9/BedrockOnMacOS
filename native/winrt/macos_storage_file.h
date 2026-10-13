/* SPDX-License-Identifier: LGPL-2.1-or-later
 * The export picker returns the selected path through IStorageItem. Keep this
 * small result object in our own DLL: the macOS engine has no StorageFile
 * activation factory. File I/O remains with the game using the returned path.
 * Unsupported StorageFile operations return E_NOTIMPL.
 */
struct macos_storage_file
{
    IStorageFile IStorageFile_iface;
    IStorageItem IStorageItem_iface;
    LONG ref;
    HSTRING path;
};

static HRESULT macos_file_query( struct macos_storage_file *file, REFIID iid, void **out )
{
    if (!out) return E_POINTER;
    *out = NULL;
    if (IsEqualGUID(iid, &IID_IUnknown) || IsEqualGUID(iid, &IID_IInspectable) ||
        IsEqualGUID(iid, &IID_IAgileObject) || IsEqualGUID(iid, &IID_IStorageFile))
        *out = &file->IStorageFile_iface;
    else if (IsEqualGUID(iid, &IID_IStorageItem)) *out = &file->IStorageItem_iface;
    else return E_NOINTERFACE;
    InterlockedIncrement( &file->ref );
    return S_OK;
}

static ULONG macos_file_release( struct macos_storage_file *file )
{
    ULONG ref = InterlockedDecrement( &file->ref );
    if (!ref) { WindowsDeleteString( file->path ); free( file ); }
    return ref;
}

static HRESULT macos_file_iids( ULONG *count, IID **iids )
{
    if (!count || !iids) return E_POINTER;
    *count = 0;
    if (!(*iids = CoTaskMemAlloc( 2 * sizeof(IID) ))) return E_OUTOFMEMORY;
    (*iids)[0] = IID_IStorageFile;
    (*iids)[1] = IID_IStorageItem;
    *count = 2;
    return S_OK;
}

static HRESULT WINAPI macos_IStorageFile_QueryInterface( IStorageFile *iface, REFIID riid, void **ppvObject )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageFile_iface );
    return macos_file_query( file, riid, ppvObject );
}

static ULONG WINAPI macos_IStorageFile_AddRef( IStorageFile *iface )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageFile_iface );
    return InterlockedIncrement( &file->ref );
}

static ULONG WINAPI macos_IStorageFile_Release( IStorageFile *iface )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageFile_iface );
    return macos_file_release( file );
}

static HRESULT WINAPI macos_IStorageFile_GetIids( IStorageFile *iface, ULONG *iidCount, IID **iids )
{
    return macos_file_iids( iidCount, iids );
}

static HRESULT WINAPI macos_IStorageFile_GetRuntimeClassName( IStorageFile *iface, HSTRING *className )
{
    if (!className) return E_POINTER;
    return WindowsCreateString( L"Windows.Storage.StorageFile", 27, className );
}

static HRESULT WINAPI macos_IStorageFile_GetTrustLevel( IStorageFile *iface, TrustLevel *trustLevel )
{
    if (!trustLevel) return E_POINTER;
    *trustLevel = BaseTrust;
    return S_OK;
}

static HRESULT WINAPI macos_IStorageFile_get_FileType( IStorageFile *iface, HSTRING *value )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageFile_iface );
    const WCHAR *path = WindowsGetStringRawBuffer( file->path, NULL ), *extension = L"", *cursor;
    if (!value) return E_POINTER;
    for (cursor = path; *cursor; ++cursor)
    {
        if (*cursor == L'\\' || *cursor == L'/') extension = L"";
        else if (*cursor == L'.') extension = cursor;
    }
    return WindowsCreateString( extension, wcslen(extension), value );
}

static HRESULT WINAPI macos_IStorageFile_get_ContentType( IStorageFile *iface, HSTRING *value )
{
    if (!value) return E_POINTER;
    return WindowsCreateString( L"application/octet-stream", 24, value );
}

static HRESULT WINAPI macos_IStorageFile_OpenAsync( IStorageFile *iface, FileAccessMode mode, __FIAsyncOperation_1_Windows__CStorage__CStreams__CIRandomAccessStream **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_OpenTransactedWriteAsync( IStorageFile *iface, __FIAsyncOperation_1_Windows__CStorage__CStorageStreamTransaction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_CopyOverloadDefaultNameAndOptions( IStorageFile *iface, IStorageFolder *folder, __FIAsyncOperation_1_Windows__CStorage__CStorageFile **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_CopyOverloadDefaultOptions( IStorageFile *iface, IStorageFolder *folder, HSTRING name, __FIAsyncOperation_1_Windows__CStorage__CStorageFile **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_CopyOverload( IStorageFile *iface, IStorageFolder *folder, HSTRING name, NameCollisionOption option, __FIAsyncOperation_1_Windows__CStorage__CStorageFile **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_CopyAndReplaceAsync( IStorageFile *iface, IStorageFile *file, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_MoveOverloadDefaultNameAndOptions( IStorageFile *iface, IStorageFolder *folder, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_MoveOverloadDefaultOptions( IStorageFile *iface, IStorageFolder *folder, HSTRING name, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_MoveOverload( IStorageFile *iface, IStorageFolder *folder, HSTRING name, NameCollisionOption option, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageFile_MoveAndReplaceAsync( IStorageFile *iface, IStorageFile *file, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static const IStorageFileVtbl macos_IStorageFile_vtbl =
{
    macos_IStorageFile_QueryInterface,
    macos_IStorageFile_AddRef,
    macos_IStorageFile_Release,
    macos_IStorageFile_GetIids,
    macos_IStorageFile_GetRuntimeClassName,
    macos_IStorageFile_GetTrustLevel,
    macos_IStorageFile_get_FileType,
    macos_IStorageFile_get_ContentType,
    macos_IStorageFile_OpenAsync,
    macos_IStorageFile_OpenTransactedWriteAsync,
    macos_IStorageFile_CopyOverloadDefaultNameAndOptions,
    macos_IStorageFile_CopyOverloadDefaultOptions,
    macos_IStorageFile_CopyOverload,
    macos_IStorageFile_CopyAndReplaceAsync,
    macos_IStorageFile_MoveOverloadDefaultNameAndOptions,
    macos_IStorageFile_MoveOverloadDefaultOptions,
    macos_IStorageFile_MoveOverload,
    macos_IStorageFile_MoveAndReplaceAsync
};

static HRESULT WINAPI macos_IStorageItem_QueryInterface( IStorageItem *iface, REFIID riid, void **ppvObject )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    return macos_file_query( file, riid, ppvObject );
}

static ULONG WINAPI macos_IStorageItem_AddRef( IStorageItem *iface )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    return InterlockedIncrement( &file->ref );
}

static ULONG WINAPI macos_IStorageItem_Release( IStorageItem *iface )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    return macos_file_release( file );
}

static HRESULT WINAPI macos_IStorageItem_GetIids( IStorageItem *iface, ULONG *iidCount, IID **iids )
{
    return macos_file_iids( iidCount, iids );
}

static HRESULT WINAPI macos_IStorageItem_GetRuntimeClassName( IStorageItem *iface, HSTRING *className )
{
    if (!className) return E_POINTER;
    return WindowsCreateString( L"Windows.Storage.StorageFile", 27, className );
}

static HRESULT WINAPI macos_IStorageItem_GetTrustLevel( IStorageItem *iface, TrustLevel *trustLevel )
{
    if (!trustLevel) return E_POINTER;
    *trustLevel = BaseTrust;
    return S_OK;
}

static HRESULT WINAPI macos_IStorageItem_RenameAsyncOverloadDefaultOptions( IStorageItem *iface, HSTRING name, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageItem_RenameAsync( IStorageItem *iface, HSTRING name, NameCollisionOption option, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageItem_DeleteAsyncOverloadDefaultOptions( IStorageItem *iface, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageItem_DeleteAsync( IStorageItem *iface, StorageDeleteOption option, IAsyncAction **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageItem_GetBasicPropertiesAsync( IStorageItem *iface, __FIAsyncOperation_1_Windows__CStorage__CFileProperties__CBasicProperties **operation )
{
    if (!operation) return E_POINTER;
    *operation = NULL;
    return E_NOTIMPL;
}

static HRESULT WINAPI macos_IStorageItem_get_Name( IStorageItem *iface, HSTRING *value )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    const WCHAR *path = WindowsGetStringRawBuffer( file->path, NULL ), *name = path, *cursor;
    if (!value) return E_POINTER;
    for (cursor = path; *cursor; ++cursor) if (*cursor == L'\\' || *cursor == L'/') name = cursor + 1;
    return WindowsCreateString( name, wcslen(name), value );
}

static HRESULT WINAPI macos_IStorageItem_get_Path( IStorageItem *iface, HSTRING *value )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    if (!value) return E_POINTER;
    return WindowsDuplicateString( file->path, value );
}

static HRESULT WINAPI macos_IStorageItem_get_Attributes( IStorageItem *iface, FileAttributes *value )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    DWORD attributes;
    if (!value) return E_POINTER;
    attributes = GetFileAttributesW( WindowsGetStringRawBuffer( file->path, NULL ) );
    if (attributes == INVALID_FILE_ATTRIBUTES) return HRESULT_FROM_WIN32(GetLastError());
    *value = attributes & (FILE_ATTRIBUTE_READONLY | FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM | FILE_ATTRIBUTE_ARCHIVE | FILE_ATTRIBUTE_TEMPORARY);
    return S_OK;
}

static HRESULT WINAPI macos_IStorageItem_get_DateCreated( IStorageItem *iface, DateTime *value )
{
    struct macos_storage_file *file = CONTAINING_RECORD( iface, struct macos_storage_file, IStorageItem_iface );
    WIN32_FILE_ATTRIBUTE_DATA data;
    if (!value) return E_POINTER;
    if (!GetFileAttributesExW( WindowsGetStringRawBuffer( file->path, NULL ), GetFileExInfoStandard, &data ))
        return HRESULT_FROM_WIN32(GetLastError());
    value->UniversalTime = ((ULONGLONG)data.ftCreationTime.dwHighDateTime << 32) | data.ftCreationTime.dwLowDateTime;
    return S_OK;
}

static HRESULT WINAPI macos_IStorageItem_IsOfType( IStorageItem *iface, StorageItemTypes type, boolean *value )
{
    if (!value) return E_POINTER;
    *value = type == StorageItemTypes_File;
    return S_OK;
}

static const IStorageItemVtbl macos_IStorageItem_vtbl =
{
    macos_IStorageItem_QueryInterface,
    macos_IStorageItem_AddRef,
    macos_IStorageItem_Release,
    macos_IStorageItem_GetIids,
    macos_IStorageItem_GetRuntimeClassName,
    macos_IStorageItem_GetTrustLevel,
    macos_IStorageItem_RenameAsyncOverloadDefaultOptions,
    macos_IStorageItem_RenameAsync,
    macos_IStorageItem_DeleteAsyncOverloadDefaultOptions,
    macos_IStorageItem_DeleteAsync,
    macos_IStorageItem_GetBasicPropertiesAsync,
    macos_IStorageItem_get_Name,
    macos_IStorageItem_get_Path,
    macos_IStorageItem_get_Attributes,
    macos_IStorageItem_get_DateCreated,
    macos_IStorageItem_IsOfType
};

static HRESULT macos_storage_file_create( const WCHAR *path, IStorageFile **out )
{
    struct macos_storage_file *file;
    HANDLE handle;
    HRESULT hr;
    if (!out) return E_POINTER;
    *out = NULL;
    if (!(file = calloc( 1, sizeof(*file) ))) return E_OUTOFMEMORY;
    file->IStorageFile_iface.lpVtbl = &macos_IStorageFile_vtbl;
    file->IStorageItem_iface.lpVtbl = &macos_IStorageItem_vtbl;
    file->ref = 1;
    if (FAILED(hr = WindowsCreateString( path, wcslen(path), &file->path )))
    { macos_file_release( file ); return hr; }
    /* Match WinRT: create a missing file; preserve an existing file's data. */
    handle = CreateFileW( path, GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                          NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL );
    if (handle == INVALID_HANDLE_VALUE)
    { hr = HRESULT_FROM_WIN32(GetLastError()); macos_file_release( file ); return hr; }
    CloseHandle( handle );
    *out = &file->IStorageFile_iface;
    return S_OK;
}
