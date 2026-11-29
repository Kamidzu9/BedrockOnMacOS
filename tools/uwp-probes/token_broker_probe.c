/* Asks the UWP token broker (Windows.Security.Authentication.Web.Core.WebAuthenticationCoreManager, from
 * twinapi.appcore with patches/uwp) for an Xbox token the way Windows 10 Edition's XSAPI does: find the Xbox
 * account provider, build a WebTokenRequest with Url/Target/Policy/HttpMethod properties, GetTokenSilentlyAsync.
 * Prints the status and, for a successful sign-in, only whether a token and signature came back and the gamertag
 * claim; never the token or signature themselves.
 *   status 0 Success, 1 UserCancel, 3 UserInteractionRequired (no Xbox account signed in)
 * usage: token_broker_probe.exe */
#define COBJMACROS
#include <windows.h>
#include <stdio.h>
#include <roapi.h>
#include <winstring.h>

static const GUID IID_IActivationFactory_p = {0x00000035,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const GUID IID_IWebAuthenticationCoreManagerStatics_p = {0x6aca7c92,0xa581,0x4479,{0x9c,0x10,0x75,0x2e,0xff,0x44,0xfd,0x34}};
static const GUID IID_IWebTokenRequestFactory_p = {0x6cf2141c,0x0ff0,0x4c67,{0xb8,0x4f,0x99,0xdd,0xbe,0x4a,0x72,0xc9}};

#define SLOT(o, n) ((*(void ***)(o))[n])
typedef HRESULT (WINAPI *fn_ptr)(void *, void **);
typedef HRESULT (WINAPI *fn_str_ptr)(void *, HSTRING, void **);

static HSTRING str(const WCHAR *s) { HSTRING h; WindowsCreateString(s, wcslen(s), &h); return h; }

/* IAsyncOperation<T>::GetResults is slot 8 (after IInspectable's 6, put_Completed, get_Completed) */
static HRESULT results(void *operation, void **out) { return ((fn_ptr)SLOT(operation, 8))(operation, out); }

static void put(void *map, const WCHAR *key, const WCHAR *value)
{
    boolean replaced;
    ((HRESULT (WINAPI *)(void *, HSTRING, HSTRING, boolean *))SLOT(map, 10))(map, str(key), str(value), &replaced);
}

static void claim(void *map, const WCHAR *key)
{
    HSTRING value = NULL;
    if (SUCCEEDED(((HRESULT (WINAPI *)(void *, HSTRING, HSTRING *))SLOT(map, 6))(map, str(key), &value)) && value)
        printf("  %ls: %s\n", key, WindowsGetStringLen(value) ? "present" : "empty");
    else
        printf("  %ls: missing\n", key);
}

int main(void)
{
    void *factory, *manager, *request_factory, *operation, *provider, *request, *props, *result, *responses, *response;
    INT32 status = -1;
    UINT32 count = 0;
    HSTRING token = NULL;
    HRESULT hr;

    setvbuf(stdout, NULL, _IONBF, 0);
    RoInitialize(RO_INIT_MULTITHREADED);
    hr = RoGetActivationFactory(str(L"Windows.Security.Authentication.Web.Core.WebAuthenticationCoreManager"),
                                &IID_IActivationFactory_p, &factory);
    if (SUCCEEDED(hr)) hr = IUnknown_QueryInterface((IUnknown *)factory, &IID_IWebAuthenticationCoreManagerStatics_p, &manager);
    printf("WebAuthenticationCoreManager: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    /* FindAccountProviderAsync(id) is slot 11 */
    hr = ((fn_str_ptr)SLOT(manager, 11))(manager, str(L"https://xsts.auth.xboxlive.com"), &operation);
    if (SUCCEEDED(hr)) hr = results(operation, &provider);
    printf("FindAccountProviderAsync: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    hr = RoGetActivationFactory(str(L"Windows.Security.Authentication.Web.Core.WebTokenRequest"),
                                &IID_IActivationFactory_p, &factory);
    if (SUCCEEDED(hr)) hr = IUnknown_QueryInterface((IUnknown *)factory, &IID_IWebTokenRequestFactory_p, &request_factory);
    /* IWebTokenRequestFactory::Create(provider, scope, clientId) is slot 6 */
    if (SUCCEEDED(hr)) hr = ((HRESULT (WINAPI *)(void *, void *, HSTRING, HSTRING, void **))SLOT(request_factory, 6))(
            request_factory, provider, str(L"xboxlive.signin"), str(L""), &request);
    if (SUCCEEDED(hr)) hr = ((fn_ptr)SLOT(request, 10))(request, &props);   /* get_Properties */
    printf("WebTokenRequest: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    put(props, L"Url", L"https://xboxlive.com");
    put(props, L"Target", L"user.auth.xboxlive.com");
    put(props, L"Policy", L"MBI_SSL");
    put(props, L"HttpMethod", L"GET");
    /* GetTokenSilentlyAsync(request) is slot 6 */
    hr = ((HRESULT (WINAPI *)(void *, void *, void **))SLOT(manager, 6))(manager, request, &operation);
    if (SUCCEEDED(hr)) hr = results(operation, &result);
    if (SUCCEEDED(hr)) hr = ((HRESULT (WINAPI *)(void *, INT32 *))SLOT(result, 8))(result, &status);   /* ResponseStatus */
    printf("GetTokenSilentlyAsync: %#lx, status %d\n", hr, status);
    if (FAILED(hr)) return 1;
    if (status == 0)
    {
        ((fn_ptr)SLOT(result, 6))(result, &responses);                                              /* ResponseData */
        ((HRESULT (WINAPI *)(void *, UINT32 *))SLOT(responses, 7))(responses, &count);              /* get_Size */
        if (count && SUCCEEDED(((HRESULT (WINAPI *)(void *, UINT32, void **))SLOT(responses, 6))(responses, 0, &response)))
        {
            ((HRESULT (WINAPI *)(void *, HSTRING *))SLOT(response, 6))(response, &token);           /* get_Token */
            printf("  token: %s\n", token && WindowsGetStringLen(token) ? "present (XBL3.0)" : "missing");
            ((fn_ptr)SLOT(response, 9))(response, &props);                                          /* get_Properties */
            claim(props, L"Signature");
            claim(props, L"XboxUserId");
            claim(props, L"Gamertag");
            claim(props, L"AgeGroup");
        }
    }
    printf("result: %s\n", status == 0 ? "signed in" : status == 3 ? "signed out (user interaction required)" : "other");
    return 0;
}
