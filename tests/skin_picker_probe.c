/* Exercise Minecraft's picker -> StorageFile flow, including inline callbacks
 * that consume/close the operation and then reopen the same picker. */
#define COBJMACROS
#define INITGUID
#include <stdio.h>
#include "windef.h"
#include "winbase.h"
#include "winuser.h"
#include "roapi.h"
#include "winstring.h"
#define WIDL_using_Windows_Foundation
#define WIDL_using_Windows_Foundation_Collections
#include "windows.foundation.h"
#define WIDL_using_Windows_Storage
#include "windows.storage.h"
#define WIDL_using_Microsoft_UI
#define WIDL_using_Microsoft_Windows_Storage_Pickers
#include "microsoft.windows.storage.pickers.h"

/* The pinned IDL only forward-declares IStorageFileStatics. These are its
 * public ABI slots through GetFileFromPathAsync, which is all we call. */
typedef struct storage_statics storage_statics;
typedef struct storage_statics_vtbl
{
    HRESULT (WINAPI *QueryInterface)(storage_statics *, REFIID, void **);
    ULONG (WINAPI *AddRef)(storage_statics *);
    ULONG (WINAPI *Release)(storage_statics *);
    HRESULT (WINAPI *GetIids)(storage_statics *, ULONG *, IID **);
    HRESULT (WINAPI *GetRuntimeClassName)(storage_statics *, HSTRING *);
    HRESULT (WINAPI *GetTrustLevel)(storage_statics *, TrustLevel *);
    HRESULT (WINAPI *GetFileFromPathAsync)(storage_statics *, HSTRING, IAsyncOperation_StorageFile **);
} storage_statics_vtbl;
struct storage_statics { const storage_statics_vtbl *lpVtbl; };
static const IID statics_iid = {0x5984c710,0xdaf2,0x43c8,{0x8b,0xb4,0xa4,0xd3,0xea,0xcf,0xd0,0x3f}};

static unsigned modal_messages;
static BOOL message_owner_disabled;
static LRESULT WINAPI probe_window_proc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam)
{
    if (message == WM_APP + 1)
    {
        ++modal_messages;
        message_owner_disabled = !IsWindowEnabled(hwnd);
        return 0;
    }
    return DefWindowProcW(hwnd, message, wparam, lparam);
}

static unsigned callbacks;
static DWORD caller_thread, callback_thread;
static AsyncStatus completion_status;
static HRESULT result_hr, close_hr;
static IPickFileResult *picked;
static IStorageFile *stored;
static IVectorView_PickFileResult *picked_files;
static LONG refs = 1;
static HRESULT WINAPI handler_qi(IUnknown *iface, REFIID iid, void **out)
{
    if (!out) return E_POINTER;
    *out = NULL;
    if (!IsEqualIID(iid, &IID_IUnknown) && !IsEqualIID(iid, &IID_IAgileObject) &&
        !IsEqualIID(iid, &IID_IAsyncOperationCompletedHandler_PickFileResult) &&
        !IsEqualIID(iid, &IID_IAsyncOperationCompletedHandler_StorageFile) &&
        !IsEqualIID(iid, &IID_IAsyncOperationCompletedHandler_IVectorView_PickFileResult)) return E_NOINTERFACE;
    *out = iface; InterlockedIncrement(&refs); return S_OK;
}
static ULONG WINAPI handler_add(IUnknown *iface) { return InterlockedIncrement(&refs); }
static ULONG WINAPI handler_release(IUnknown *iface) { return InterlockedDecrement(&refs); }
static HRESULT close_operation(IUnknown *operation)
{
    IAsyncInfo *info;
    HRESULT hr = IUnknown_QueryInterface(operation, &IID_IAsyncInfo, (void **)&info);
    if (FAILED(hr)) return hr;
    hr = IAsyncInfo_Close(info);
    IAsyncInfo_Release(info);
    return hr;
}
static HRESULT WINAPI handler_invoke(IAsyncOperationCompletedHandler_PickFileResult *iface,
                                    IAsyncOperation_PickFileResult *operation, AsyncStatus status)
{
    callback_thread = GetCurrentThreadId(); completion_status = status; ++callbacks;
    result_hr = IAsyncOperation_PickFileResult_GetResults(operation, &picked);
    close_hr = close_operation((IUnknown *)operation);
    return S_OK;
}
static HRESULT WINAPI multi_invoke(IAsyncOperationCompletedHandler_IVectorView_PickFileResult *iface,
                                  IAsyncOperation_IVectorView_PickFileResult *operation, AsyncStatus status)
{
    callback_thread = GetCurrentThreadId(); completion_status = status; ++callbacks;
    result_hr = IAsyncOperation_IVectorView_PickFileResult_GetResults(operation, &picked_files);
    close_hr = close_operation((IUnknown *)operation);
    return S_OK;
}
static HRESULT WINAPI storage_invoke(IAsyncOperationCompletedHandler_StorageFile *iface,
                                    IAsyncOperation_StorageFile *operation, AsyncStatus status)
{
    callback_thread = GetCurrentThreadId(); completion_status = status; ++callbacks;
    result_hr = IAsyncOperation_StorageFile_GetResults(operation, &stored);
    close_hr = close_operation((IUnknown *)operation);
    return S_OK;
}
static IAsyncOperationCompletedHandler_PickFileResultVtbl handler_vtbl =
{ (void *)handler_qi, (void *)handler_add, (void *)handler_release, handler_invoke };
static IAsyncOperationCompletedHandler_IVectorView_PickFileResultVtbl multi_vtbl =
{ (void *)handler_qi, (void *)handler_add, (void *)handler_release, multi_invoke };
static IAsyncOperationCompletedHandler_StorageFileVtbl storage_vtbl =
{ (void *)handler_qi, (void *)handler_add, (void *)handler_release, storage_invoke };
#define CHECK(expression) do { if (!(expression)) { printf("FAIL %u: %s\n", __LINE__, #expression); return 1; } } while (0)

int wmain(int argc, WCHAR **argv)
{
    IFileOpenPickerFactory *factory;
    IFileOpenPicker *picker;
    IVector_HSTRING *filters;
    IAsyncOperation_PickFileResult *operation;
    IAsyncOperation_StorageFile *storage_operation;
    IAsyncOperation_IVectorView_PickFileResult *multi_operation;
    IAsyncInfo *info;
    IStorageItem *item;
    storage_statics *statics;
    IAsyncOperationCompletedHandler_PickFileResult handler = { &handler_vtbl };
    IAsyncOperationCompletedHandler_IVectorView_PickFileResult multi_handler = { &multi_vtbl };
    IAsyncOperationCompletedHandler_StorageFile storage_handler = { &storage_vtbl };
    HSTRING name, extension, path, storage_path;
    WindowId window = {0};
    WNDCLASSW window_class = {0};
    HWND owner;
    MSG message;
    AsyncStatus status;
    HRESULT hr;
    HANDLE file;
    BYTE signature[8];
    DWORD read;
    int index = 1;
    BOOL sta = FALSE, multi = FALSE;
    UINT32 count;
    setvbuf(stdout, NULL, _IONBF, 0);
    CHECK(argc >= 2);
    while (index < argc)
    {
        if (!wcscmp(argv[index], L"--sta")) sta = TRUE;
        else if (!wcscmp(argv[index], L"--multi")) multi = TRUE;
        else break;
        ++index;
    }
    CHECK(index < argc);
    CHECK(SUCCEEDED(RoInitialize(sta ? RO_INIT_SINGLETHREADED : RO_INIT_MULTITHREADED)));
    caller_thread = GetCurrentThreadId();
    window_class.lpfnWndProc = probe_window_proc;
    window_class.hInstance = GetModuleHandleW(NULL);
    window_class.lpszClassName = L"BlockintoshPickerProbe";
    CHECK(RegisterClassW(&window_class));
    owner = CreateWindowW(window_class.lpszClassName, L"Picker lifecycle probe", 0,
                          0, 0, 100, 100, NULL, NULL, window_class.hInstance, NULL);
    CHECK(owner != NULL && IsWindowEnabled(owner));
    window.Value = (UINT64)(ULONG_PTR)owner;
    CHECK(WindowsCreateString(L"Microsoft.Windows.Storage.Pickers.FileOpenPicker", 48, &name) == S_OK);
    hr = RoGetActivationFactory(name, &IID_IFileOpenPickerFactory, (void **)&factory);
    printf("PICKER_ACTIVATION=%08lx\n", hr);
    CHECK(hr == S_OK);
    WindowsDeleteString(name);
    CHECK(IFileOpenPickerFactory_CreateInstance(factory, window, &picker) == S_OK);
    CHECK(IFileOpenPicker_get_FileTypeFilter(picker, &filters) == S_OK);
    CHECK(WindowsCreateString(L".png", 4, &extension) == S_OK);
    CHECK(IVector_HSTRING_Append(filters, extension) == S_OK);
    WindowsDeleteString(extension);
    IVector_HSTRING_Release(filters);
    for (; index < argc; ++index)
    {
        callbacks = 0; picked = NULL;
        modal_messages = 0; message_owner_disabled = FALSE;
        if (!wcscmp(argv[index], L"--quit"))
        {
            PostQuitMessage(42);
            CHECK(IFileOpenPicker_PickSingleFileAsync(picker, &operation) == S_OK);
            CHECK(IAsyncOperation_PickFileResult_GetResults(operation, &picked) == E_ABORT);
            CHECK(picked == NULL && IsWindowEnabled(owner));
            CHECK(PeekMessageW(&message, NULL, WM_QUIT, WM_QUIT, PM_REMOVE));
            CHECK(message.message == WM_QUIT && message.wParam == 42);
            IAsyncOperation_PickFileResult_Release(operation);
            printf("PICKER_QUIT_PRESERVED_OK\n");
            continue;
        }
        CHECK(PostMessageW(owner, WM_APP + 1, 0, 0));
        if (multi)
        {
            picked_files = NULL;
            CHECK(IFileOpenPicker_PickMultipleFilesAsync(picker, &multi_operation) == S_OK);
            CHECK(IAsyncOperation_IVectorView_PickFileResult_QueryInterface(multi_operation, &IID_IAsyncInfo, (void **)&info) == S_OK);
            CHECK(IAsyncInfo_get_Status(info, &status) == S_OK && status == Completed);
            CHECK(IAsyncOperation_IVectorView_PickFileResult_put_Completed(multi_operation, &multi_handler) == S_OK);
            CHECK(callbacks == 1 && completion_status == Completed && callback_thread == caller_thread);
            CHECK(result_hr == S_OK && close_hr == S_OK && picked_files != NULL);
            CHECK(IVectorView_PickFileResult_get_Size(picked_files, &count) == S_OK);
            CHECK(count == (!wcscmp(argv[index], L"--cancel") ? 0 : 1));
            if (count) CHECK(IVectorView_PickFileResult_GetAt(picked_files, 0, &picked) == S_OK);
            IVectorView_PickFileResult_Release(picked_files);
            IAsyncOperation_IVectorView_PickFileResult_Release(multi_operation);
        }
        else
        {
            CHECK(IFileOpenPicker_PickSingleFileAsync(picker, &operation) == S_OK);
            CHECK(IAsyncOperation_PickFileResult_QueryInterface(operation, &IID_IAsyncInfo, (void **)&info) == S_OK);
            CHECK(IAsyncInfo_get_Status(info, &status) == S_OK && status == Completed);
            CHECK(IAsyncOperation_PickFileResult_put_Completed(operation, &handler) == S_OK);
            CHECK(callbacks == 1 && completion_status == Completed && callback_thread == caller_thread);
            CHECK(result_hr == S_OK && close_hr == S_OK);
            IAsyncOperation_PickFileResult_Release(operation);
        }
        IAsyncInfo_Release(info);
        CHECK(modal_messages == 1 && message_owner_disabled && IsWindowEnabled(owner));
        if (!wcscmp(argv[index], L"--cancel"))
        {
            CHECK(picked == NULL);
            printf("PICKER_CANCEL_OK\n");
        }
        else
        {
            CHECK(picked != NULL);
            CHECK(IPickFileResult_get_Path(picked, &path) == S_OK);
            CHECK(!wcscmp(WindowsGetStringRawBuffer(path, NULL), argv[index]));
            IPickFileResult_Release(picked);
            /* Minecraft converts the picked path through this second WinRT API. */
            CHECK(WindowsCreateString(L"Windows.Storage.StorageFile", 27, &name) == S_OK);
            hr = RoGetActivationFactory(name, &statics_iid, (void **)&statics);
            printf("STORAGE_FILE_ACTIVATION=%08lx\n", hr);
            CHECK(hr == S_OK);
            WindowsDeleteString(name);
            CHECK(statics->lpVtbl->GetFileFromPathAsync(statics, path, &storage_operation) == S_OK);
            callbacks = 0; stored = NULL;
            CHECK(IAsyncOperation_StorageFile_put_Completed(storage_operation, &storage_handler) == S_OK);
            CHECK(callbacks == 1 && completion_status == Completed && callback_thread == caller_thread);
            CHECK(result_hr == S_OK && close_hr == S_OK && stored != NULL);
            IAsyncOperation_StorageFile_Release(storage_operation);
            CHECK(IStorageFile_QueryInterface(stored, &IID_IStorageItem, (void **)&item) == S_OK);
            CHECK(IStorageItem_get_Path(item, &storage_path) == S_OK);
            CHECK(!wcscmp(WindowsGetStringRawBuffer(storage_path, NULL), argv[index]));
            file = CreateFileW(WindowsGetStringRawBuffer(storage_path, NULL), GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
            CHECK(file != INVALID_HANDLE_VALUE);
            CHECK(ReadFile(file, signature, 8, &read, NULL) && read == 8);
            CHECK(!memcmp(signature, "\x89PNG\r\n\x1a\n", 8));
            CloseHandle(file);
            WindowsDeleteString(storage_path);
            IStorageItem_Release(item);
            IStorageFile_Release(stored);
            WindowsDeleteString(path);
            /* Missing paths must fail without creating a file or a null-success result. */
            CHECK(WindowsCreateString(L"Z:\\blockintosh-missing-skin.png", 31, &path) == S_OK);
            CHECK(statics->lpVtbl->GetFileFromPathAsync(statics, path, &storage_operation) == S_OK);
            callbacks = 0; stored = NULL;
            CHECK(IAsyncOperation_StorageFile_put_Completed(storage_operation, &storage_handler) == S_OK);
            CHECK(callbacks == 1 && completion_status == Error && FAILED(result_hr) && stored == NULL && close_hr == S_OK);
            IAsyncOperation_StorageFile_Release(storage_operation);
            WindowsDeleteString(path);
            statics->lpVtbl->Release(statics);
            printf("PICKER_STORAGE_FILE_PNG_OK\n");
        }
        CHECK(refs == 1);
    }
    IFileOpenPicker_Release(picker);
    IFileOpenPickerFactory_Release(factory);
    DestroyWindow(owner);
    RoUninitialize();
    printf("PICKER_SEQUENCE_OK\n");
    return 0;
}
