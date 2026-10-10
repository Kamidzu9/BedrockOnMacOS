/* Exercise Minecraft's WinAppSDK picker ABI through the native Mac bridge. */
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
#define WIDL_using_Microsoft_UI
#define WIDL_using_Microsoft_Windows_Storage_Pickers
#include "microsoft.windows.storage.pickers.h"

static HANDLE completed;
static unsigned callbacks;
static AsyncStatus completion_status;
static LONG refs = 1;
static HRESULT WINAPI handler_qi(IAsyncOperationCompletedHandler_PickFileResult *iface, REFIID iid, void **out)
{
    if (!out) return E_POINTER;
    *out = NULL;
    if (!IsEqualIID(iid, &IID_IUnknown) && !IsEqualIID(iid, &IID_IAgileObject) &&
        !IsEqualIID(iid, &IID_IAsyncOperationCompletedHandler_PickFileResult)) return E_NOINTERFACE;
    *out = iface; InterlockedIncrement(&refs); return S_OK;
}
static ULONG WINAPI handler_add(IAsyncOperationCompletedHandler_PickFileResult *iface) { return InterlockedIncrement(&refs); }
static ULONG WINAPI handler_release(IAsyncOperationCompletedHandler_PickFileResult *iface) { return InterlockedDecrement(&refs); }
static HRESULT WINAPI handler_invoke(IAsyncOperationCompletedHandler_PickFileResult *iface,
                                    IAsyncOperation_PickFileResult *operation, AsyncStatus status)
{ completion_status = status; ++callbacks; SetEvent(completed); return S_OK; }
static IAsyncOperationCompletedHandler_PickFileResultVtbl handler_vtbl =
{ handler_qi, handler_add, handler_release, handler_invoke };

#define CHECK(expression) do { if (!(expression)) { printf("FAIL %u: %s\n", __LINE__, #expression); return 1; } } while (0)
int wmain(int argc, WCHAR **argv)
{
    IFileOpenPickerFactory *factory;
    IFileOpenPicker *picker;
    IVector_HSTRING *filters;
    IAsyncOperation_PickFileResult *operation;
    IAsyncInfo *info;
    IPickFileResult *result;
    IAsyncOperationCompletedHandler_PickFileResult handler = { &handler_vtbl };
    HSTRING name, extension, path;
    WindowId window = {0};
    HRESULT hr;
    char utf8[32768];
    HANDLE file;
    BYTE signature[8];
    DWORD read;
    setvbuf(stdout, NULL, _IONBF, 0);
    CHECK(argc == 2);
    CHECK(SUCCEEDED(RoInitialize(RO_INIT_MULTITHREADED)));
    CHECK(WindowsCreateString(L"Microsoft.Windows.Storage.Pickers.FileOpenPicker",
          wcslen(L"Microsoft.Windows.Storage.Pickers.FileOpenPicker"), &name) == S_OK);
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
    completed = CreateEventW(NULL, TRUE, FALSE, NULL);
    CHECK(completed != NULL);
    CHECK(IFileOpenPicker_PickSingleFileAsync(picker, &operation) == S_OK);
    CHECK(IAsyncOperation_PickFileResult_QueryInterface(operation, &IID_IAsyncInfo, (void **)&info) == S_OK);
    CHECK(IAsyncOperation_PickFileResult_put_Completed(operation, &handler) == S_OK);
    CHECK(WaitForSingleObject(completed, 180000) == WAIT_OBJECT_0);
    CHECK(callbacks == 1 && completion_status == Completed);
    CHECK(IAsyncOperation_PickFileResult_GetResults(operation, &result) == S_OK);
    if (!wcscmp(argv[1], L"--cancel"))
    {
        CHECK(result == NULL);
        printf("PICKER_CANCEL_OK\n");
    }
    else
    {
        CHECK(result != NULL);
        CHECK(IPickFileResult_get_Path(result, &path) == S_OK);
        CHECK(!wcscmp(WindowsGetStringRawBuffer(path, NULL), argv[1]));
        file = CreateFileW(WindowsGetStringRawBuffer(path, NULL), GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
        CHECK(file != INVALID_HANDLE_VALUE);
        CHECK(ReadFile(file, signature, 8, &read, NULL) && read == 8);
        CHECK(!memcmp(signature, "\x89PNG\r\n\x1a\n", 8));
        CloseHandle(file);
        WideCharToMultiByte(CP_UTF8, 0, WindowsGetStringRawBuffer(path, NULL), -1, utf8, sizeof(utf8), NULL, NULL);
        printf("PICKER_HOST_PNG_OK %s\n", utf8);
        WindowsDeleteString(path);
        IPickFileResult_Release(result);
    }
    CHECK(IAsyncInfo_Close(info) == S_OK);
    IAsyncInfo_Release(info);
    IAsyncOperation_PickFileResult_Release(operation);
    IFileOpenPicker_Release(picker);
    IFileOpenPickerFactory_Release(factory);
    CloseHandle(completed);
    RoUninitialize();
    return 0;
}
