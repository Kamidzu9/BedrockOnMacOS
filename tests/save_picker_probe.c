/* Exercise Minecraft's legacy WinRT export ABI through NSSavePanel. */
#define COBJMACROS
#define INITGUID
#include <stdio.h>
#include "windef.h"
#include "winbase.h"
#include "roapi.h"
#include "winstring.h"
#define WIDL_using_Windows_Foundation
#define WIDL_using_Windows_Foundation_Collections
#include "windows.foundation.h"
#define WIDL_using_Windows_Storage
#include "windows.storage.h"
#define WIDL_using_Windows_Storage_Pickers
#include "windows.storage.pickers.h"

/* The game inserts its extension vector into FileTypeChoices. */
static HSTRING file_extension;
static ULONG WINAPI vector_add(IVector_HSTRING *iface) { return 2; }
static ULONG WINAPI vector_release(IVector_HSTRING *iface) { return 1; }
static HRESULT WINAPI vector_size(IVector_HSTRING *iface, UINT32 *size) { *size = 1; return S_OK; }
static HRESULT WINAPI vector_at(IVector_HSTRING *iface, UINT32 index, HSTRING *value)
{ return index ? E_BOUNDS : WindowsDuplicateString(file_extension, value); }
static IVector_HSTRINGVtbl vector_vtbl = {
    .AddRef = vector_add, .Release = vector_release, .get_Size = vector_size, .GetAt = vector_at
};
static IVector_HSTRING vector = { &vector_vtbl };

/* Desktop callers set the owner via IInitializeWithWindow. */
static const IID initialize_iid = {0x3e68d4bd,0x7135,0x4d10,{0x80,0x18,0x9f,0xb6,0xd9,0xf3,0x3f,0xa1}};
typedef struct initialize_window initialize_window;
typedef struct {
    HRESULT (WINAPI *QueryInterface)(initialize_window *, REFIID, void **);
    ULONG (WINAPI *AddRef)(initialize_window *);
    ULONG (WINAPI *Release)(initialize_window *);
    HRESULT (WINAPI *Initialize)(initialize_window *, HWND);
} initialize_vtbl;
struct initialize_window { const initialize_vtbl *lpVtbl; };

static HANDLE completed;
static unsigned callbacks;
static AsyncStatus completion_status;
static LONG refs = 1;
static HRESULT WINAPI handler_qi(IAsyncOperationCompletedHandler_StorageFile *iface, REFIID iid, void **out)
{
    if (!out) return E_POINTER;
    *out = NULL;
    if (!IsEqualIID(iid, &IID_IUnknown) && !IsEqualIID(iid, &IID_IAgileObject) &&
        !IsEqualIID(iid, &IID_IAsyncOperationCompletedHandler_StorageFile)) return E_NOINTERFACE;
    *out = iface; InterlockedIncrement(&refs); return S_OK;
}
static ULONG WINAPI handler_add(IAsyncOperationCompletedHandler_StorageFile *iface) { return InterlockedIncrement(&refs); }
static ULONG WINAPI handler_release(IAsyncOperationCompletedHandler_StorageFile *iface) { return InterlockedDecrement(&refs); }
static HRESULT WINAPI handler_invoke(IAsyncOperationCompletedHandler_StorageFile *iface,
                                    IAsyncOperation_StorageFile *operation, AsyncStatus status)
{ completion_status = status; ++callbacks; SetEvent(completed); return S_OK; }
static IAsyncOperationCompletedHandler_StorageFileVtbl handler_vtbl =
{ handler_qi, handler_add, handler_release, handler_invoke };


#define CHECK(expression) do { if (!(expression)) { printf("FAIL %u: %s\n", __LINE__, #expression); return 1; } } while (0)
int wmain(int argc, WCHAR **argv)
{
    IInspectable *instance;
    IFileSavePicker *picker;
    initialize_window *owner;
    IMap_HSTRING_IVector_HSTRING *choices;
    IAsyncOperation_StorageFile *operation;
    IAsyncInfo *info;
    IStorageFile *result;
    IStorageItem *item;
    IAsyncOperationCompletedHandler_StorageFile handler = { &handler_vtbl };
    HSTRING name, suggested, label, path;
    HRESULT hr;
    BOOLEAN replaced;
    HANDLE file;
    BYTE bytes[16];
    DWORD read;
    setvbuf(stdout, NULL, _IONBF, 0);
    CHECK(argc == 2);
    CHECK(SUCCEEDED(RoInitialize(RO_INIT_MULTITHREADED)));
    CHECK(WindowsCreateString(L"Windows.Storage.Pickers.FileSavePicker", wcslen(L"Windows.Storage.Pickers.FileSavePicker"), &name) == S_OK);
    hr = RoActivateInstance(name, &instance);
    printf("SAVE_PICKER_ACTIVATION=%08lx\n", hr);
    CHECK(hr == S_OK);
    WindowsDeleteString(name);
    CHECK(IInspectable_QueryInterface(instance, &IID_IFileSavePicker, (void **)&picker) == S_OK);
    IInspectable_Release(instance);
    CHECK(IFileSavePicker_QueryInterface(picker, &initialize_iid, (void **)&owner) == S_OK);
    CHECK(owner->lpVtbl->Initialize(owner, NULL) == S_OK);
    owner->lpVtbl->Release(owner);
    CHECK(WindowsCreateString(L"My world 日本語", wcslen(L"My world 日本語"), &suggested) == S_OK);
    CHECK(IFileSavePicker_put_SuggestedFileName(picker, suggested) == S_OK);
    WindowsDeleteString(suggested);
    CHECK(IFileSavePicker_put_SuggestedStartLocation(picker, PickerLocationId_DocumentsLibrary) == S_OK);
    CHECK(WindowsCreateString(L"Export", 6, &label) == S_OK);
    CHECK(IFileSavePicker_put_CommitButtonText(picker, label) == S_OK);
    WindowsDeleteString(label);
    CHECK(IFileSavePicker_get_FileTypeChoices(picker, &choices) == S_OK);
    CHECK(WindowsCreateString(L".mcworld", 8, &file_extension) == S_OK);
    CHECK(WindowsCreateString(L"Minecraft World", 15, &label) == S_OK);
    CHECK(IMap_HSTRING_IVector_HSTRING_Insert(choices, label, &vector, &replaced) == S_OK);
    WindowsDeleteString(label);
    IMap_HSTRING_IVector_HSTRING_Release(choices);
    completed = CreateEventW(NULL, TRUE, FALSE, NULL);
    CHECK(completed != NULL);
    CHECK(IFileSavePicker_PickSaveFileAsync(picker, &operation) == S_OK);
    CHECK(IAsyncOperation_StorageFile_QueryInterface(operation, &IID_IAsyncInfo, (void **)&info) == S_OK);
    CHECK(IAsyncOperation_StorageFile_put_Completed(operation, &handler) == S_OK);
    CHECK(WaitForSingleObject(completed, 180000) == WAIT_OBJECT_0);
    CHECK(IAsyncInfo_get_ErrorCode(info, &hr) == S_OK);
    printf("SAVE_PICKER_STATUS=%u ERROR=%08lx\n", completion_status, hr);
    CHECK(callbacks == 1 && completion_status == Completed);
    CHECK(IAsyncOperation_StorageFile_GetResults(operation, &result) == S_OK);
    if (!wcscmp(argv[1], L"--cancel"))
    {
        CHECK(result == NULL);
        printf("SAVE_PICKER_CANCEL_OK\n");
    }
    else
    {
        CHECK(result != NULL);
        CHECK(IStorageFile_QueryInterface(result, &IID_IStorageItem, (void **)&item) == S_OK);
        CHECK(IStorageItem_get_Path(item, &path) == S_OK);
        CHECK(!wcscmp(WindowsGetStringRawBuffer(path, NULL), argv[1]));
        file = CreateFileW(WindowsGetStringRawBuffer(path, NULL), GENERIC_READ | GENERIC_WRITE,
                          FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        CHECK(file != INVALID_HANDLE_VALUE);
        CHECK(ReadFile(file, bytes, sizeof(bytes), &read, NULL));
        CHECK(read == 0 || (read == 8 && !memcmp(bytes, "original", 8)));
        CHECK(SetFilePointer(file, 0, NULL, FILE_BEGIN) != INVALID_SET_FILE_POINTER);
        CHECK(WriteFile(file, "exported", 8, &read, NULL) && read == 8);
        CloseHandle(file);
        WindowsDeleteString(path);
        IStorageItem_Release(item);
        IStorageFile_Release(result);
        printf("SAVE_PICKER_HOST_WRITE_OK\n");
    }
    CHECK(IAsyncInfo_Close(info) == S_OK);
    IAsyncInfo_Release(info);
    IAsyncOperation_StorageFile_Release(operation);
    IFileSavePicker_Release(picker);
    WindowsDeleteString(file_extension);
    CloseHandle(completed);
    RoUninitialize();
    return 0;
}
