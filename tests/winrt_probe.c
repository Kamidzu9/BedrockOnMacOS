#define COBJMACROS
#define INITGUID
#include <stdio.h>
#include "windef.h"
#include "winbase.h"
#include "roapi.h"
#include "winstring.h"
#include "shobjidl.h"
#define WIDL_using_Windows_Foundation
#include "windows.foundation.h"
#define WIDL_using_Windows_ApplicationModel_DataTransfer
#include "windows.applicationmodel.datatransfer.h"
#define WIDL_using_Windows_Foundation_Metadata
#include "windows.foundation.metadata.h"
#define WIDL_using_Windows_System_Profile
#include "windows.system.profile.h"
#define WIDL_using_Windows_UI_ViewManagement_Core
#include "windows.ui.viewmanagement.core.h"
static unsigned failures;
#define CHECK(expr) do { if (!(expr)) { fprintf(stdout,"FAIL line %u: %s\n", __LINE__, #expr); ++failures; } } while (0)
static LONG refs = 1;
static HRESULT WINAPI handler_qi(IUnknown *iface, REFIID iid, void **out)
{ if (!out) return E_POINTER; *out = NULL; if (!IsEqualIID(iid, &IID_IUnknown)) return E_NOINTERFACE; *out = iface; InterlockedIncrement(&refs); return S_OK; }
static ULONG WINAPI handler_add(IUnknown *iface) { return InterlockedIncrement(&refs); }
static ULONG WINAPI handler_release(IUnknown *iface) { return InterlockedDecrement(&refs); }
static IUnknownVtbl handler_vtbl = {handler_qi, handler_add, handler_release};
int wmain(int argc, WCHAR **argv)
{
    HSTRING name, runtime_name = NULL;
    IDataTransferManagerInterop *interop = NULL;
    IDataTransferManagerStatics2 *statics2 = NULL;
    IDataTransferManager *manager = NULL;
    IUnknown *identity = NULL;
    IUnknown handler = {&handler_vtbl};
    EventRegistrationToken token, second;
    boolean supported = TRUE;
    HWND window;
    HRESULT hr;
    void *bad = (void *)1;
    ULONG count = 0;
    IID *iids = NULL;
    if (argc > 1 && !_wfreopen(argv[1], L"w", stdout)) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    CHECK(SUCCEEDED(RoInitialize(RO_INIT_MULTITHREADED)));
    CHECK(SUCCEEDED(WindowsCreateString(L"Windows.ApplicationModel.DataTransfer.DataTransferManager", wcslen(L"Windows.ApplicationModel.DataTransfer.DataTransferManager"), &name)));
    hr = RoGetActivationFactory(name, &IID_IDataTransferManagerInterop, (void **)&interop);
    fprintf(stdout, "DataTransferManager activation HRESULT=%08lx\n", hr);
    CHECK(SUCCEEDED(hr) && interop);
    if (!interop) return 1;
    CHECK(SUCCEEDED(IDataTransferManagerInterop_QueryInterface(interop, &IID_IDataTransferManagerStatics2, (void **)&statics2)));
    if (statics2) {
        CHECK(IDataTransferManagerStatics2_IsSupported(statics2, &supported) == S_OK && !supported);
        CHECK(IDataTransferManagerStatics2_IsSupported(statics2, NULL) == E_POINTER);
        IDataTransferManagerStatics2_Release(statics2);
    }
    window = CreateWindowW(L"STATIC", L"WinRT probe", 0, 0, 0, 10, 10, NULL, NULL, NULL, NULL);
    CHECK(window != NULL);
    CHECK(IDataTransferManagerInterop_GetForWindow(interop, window, &IID_IDataTransferManager, (void **)&manager) == S_OK && manager);
    CHECK(IDataTransferManagerInterop_GetForWindow(interop, NULL, &IID_IDataTransferManager, &bad) == E_INVALIDARG && !bad);
    bad = (void *)1;
    CHECK(IDataTransferManagerInterop_GetForWindow(interop, window, &IID_IClassFactory, &bad) == E_NOINTERFACE && !bad);
    CHECK(IDataTransferManagerInterop_ShowShareUIForWindow(interop, window) == HRESULT_FROM_WIN32(ERROR_NOT_SUPPORTED));
    if (manager) {
        CHECK(IDataTransferManager_QueryInterface(manager, &IID_IUnknown, (void **)&identity) == S_OK && (void *)identity == (void *)manager);
        if (identity) IUnknown_Release(identity);
        CHECK(IDataTransferManager_GetIids(manager, &count, &iids) == S_OK && count == 1 && IsEqualIID(iids, &IID_IDataTransferManager));
        CoTaskMemFree(iids);
        CHECK(IDataTransferManager_GetRuntimeClassName(manager, &runtime_name) == S_OK);
        WindowsDeleteString(runtime_name);
        CHECK(IDataTransferManager_add_DataRequested(manager, (void *)&handler, &token) == S_OK && refs == 2 && token.value);
        CHECK(IDataTransferManager_add_TargetApplicationChosen(manager, (void *)&handler, &second) == S_OK && refs == 3 && second.value != token.value);
        CHECK(IDataTransferManager_remove_DataRequested(manager, token) == S_OK && refs == 2);
        CHECK(IDataTransferManager_Release(manager) == 0 && refs == 1);
    }
    IApiInformationStatics *metadata = NULL;
    IAnalyticsInfoStatics *analytics = NULL;
    IAnalyticsVersionInfo *version_info = NULL;
    HSTRING class_name, method_name, version_string = NULL;
    UINT32 version_length = 0;
    CHECK(WindowsCreateString(L"Windows.Foundation.Metadata.ApiInformation", wcslen(L"Windows.Foundation.Metadata.ApiInformation"), &class_name) == S_OK);
    CHECK(RoGetActivationFactory(class_name, &IID_IApiInformationStatics, (void **)&metadata) == S_OK && metadata);
    WindowsDeleteString(class_name);
    CHECK(WindowsCreateString(L"IsSupported", 11, &method_name) == S_OK);
    if (metadata) {
        supported = FALSE;
        CHECK(IApiInformationStatics_IsMethodPresent(metadata, name, method_name, &supported) == S_OK && supported);
        CHECK(IApiInformationStatics_IsMethodPresentWithArity(metadata, name, method_name, 0, &supported) == S_OK && supported);
        CHECK(IApiInformationStatics_IsMethodPresentWithArity(metadata, name, method_name, 1, &supported) == S_OK && !supported);
        supported = TRUE;
        CHECK(IApiInformationStatics_IsMethodPresent(metadata, NULL, method_name, &supported) == E_INVALIDARG && !supported);
        CHECK(IApiInformationStatics_IsMethodPresent(metadata, name, method_name, NULL) == E_POINTER);
        IApiInformationStatics_Release(metadata);
    }
    WindowsDeleteString(method_name);
    CHECK(WindowsCreateString(L"Windows.System.Profile.AnalyticsInfo", wcslen(L"Windows.System.Profile.AnalyticsInfo"), &class_name) == S_OK);
    CHECK(RoGetActivationFactory(class_name, &IID_IAnalyticsInfoStatics, (void **)&analytics) == S_OK && analytics);
    WindowsDeleteString(class_name);
    if (analytics) {
        CHECK(IAnalyticsInfoStatics_get_VersionInfo(analytics, &version_info) == S_OK && version_info);
        if (version_info) {
            CHECK(IAnalyticsVersionInfo_get_DeviceFamilyVersion(version_info, &version_string) == S_OK);
            const WCHAR *text = WindowsGetStringRawBuffer(version_string, &version_length);
            CHECK(version_length > 0 && version_length <= 20);
            for (UINT32 i = 0; i < version_length; i++) CHECK(text[i] >= L'0' && text[i] <= L'9');
            WindowsDeleteString(version_string);
            IAnalyticsVersionInfo_Release(version_info);
        }
        IAnalyticsInfoStatics_Release(analytics);
    }
    ICoreInputViewStatics *input_statics = NULL;
    ICoreInputView *input_view = NULL;
    CHECK(WindowsCreateString(L"Windows.UI.ViewManagement.Core.CoreInputView", wcslen(L"Windows.UI.ViewManagement.Core.CoreInputView"), &class_name) == S_OK);
    CHECK(RoGetActivationFactory(class_name, &IID_ICoreInputViewStatics, (void **)&input_statics) == S_OK && input_statics);
    WindowsDeleteString(class_name);
    if (input_statics) {
        CHECK(ICoreInputViewStatics_GetForCurrentView(input_statics, &input_view) == S_OK && input_view);
        if (input_view) {
            supported = TRUE;
            CHECK(ICoreInputView_TryHidePrimaryView(input_view, &supported) == S_OK && !supported);
            CHECK(ICoreInputView_TryShowPrimaryView(input_view, &supported) == S_OK && !supported);
            CHECK(ICoreInputView_TryHidePrimaryView(input_view, NULL) == E_POINTER);
            ICoreInputView_Release(input_view);
        }
        ICoreInputViewStatics_Release(input_statics);
    }
    DestroyWindow(window);
    IDataTransferManagerInterop_Release(interop);
    interop = NULL;
    CHECK(RoGetActivationFactory(name, &IID_IDataTransferManagerInterop, (void **)&interop) == S_OK && interop);
    if (interop) IDataTransferManagerInterop_Release(interop);
    WindowsDeleteString(name); RoUninitialize();
    fprintf(stdout, "WinRT failures=%u\n", failures);
    return failures ? 1 : 0;
}
