/* IXMLHTTPRequest2 (FreeThreadedXMLHTTP60), as Windows 10 Edition's services use it: one asynchronous GET to the URL
 * given (by default the public Minecraft service discovery endpoint the game asks first), reporting the HTTP status,
 * the number of body bytes and any error. Prints no headers or body.
 * usage: xhr2_probe.exe [url] */
#define COBJMACROS
#include <windows.h>
#include <stdio.h>
#include <objbase.h>

static const GUID CLSID_FreeThreadedXMLHTTP60_p = {0x88d96a09, 0xf192, 0x11d4, {0xa6, 0x5f, 0x00, 0x40, 0x96, 0x32, 0x51, 0xe5}};
static const GUID IID_IXMLHTTPRequest2_p = {0xe5d37dc0, 0x552a, 0x4d52, {0x9c, 0xc0, 0xa1, 0x4d, 0x54, 0x6f, 0xbd, 0x04}};
static const GUID IID_IXMLHTTPRequest2Callback_p = {0xa44a9299, 0xe321, 0x40de, {0x88, 0x66, 0x34, 0x1b, 0x41, 0x66, 0x91, 0x62}};

static HANDLE done;
static DWORD http_status;
static HRESULT error = S_OK;
static ULONGLONG bytes;

#define SLOT(o, n) ((*(void ***)(o))[n])

static HRESULT WINAPI cb_QueryInterface(void *self, REFIID iid, void **out)
{
    if (IsEqualGUID(iid, &IID_IUnknown) || IsEqualGUID(iid, &IID_IXMLHTTPRequest2Callback_p)) { *out = self; return S_OK; }
    *out = NULL;
    return E_NOINTERFACE;
}
static ULONG WINAPI cb_AddRef(void *self) { return 2; }
static ULONG WINAPI cb_Release(void *self) { return 1; }
static HRESULT WINAPI cb_OnRedirect(void *self, void *xhr, const WCHAR *url) { return S_OK; }
static HRESULT WINAPI cb_OnHeadersAvailable(void *self, void *xhr, DWORD status, const WCHAR *message)
{
    http_status = status;
    return S_OK;
}
static HRESULT WINAPI cb_OnDataAvailable(void *self, void *xhr, ISequentialStream *stream) { return S_OK; }
static HRESULT WINAPI cb_OnResponseReceived(void *self, void *xhr, ISequentialStream *stream)
{
    char buffer[4096];
    ULONG read;
    while (SUCCEEDED(ISequentialStream_Read(stream, buffer, sizeof(buffer), &read)) && read) bytes += read;
    SetEvent(done);
    return S_OK;
}
static HRESULT WINAPI cb_OnError(void *self, void *xhr, HRESULT hr)
{
    error = hr;
    SetEvent(done);
    return S_OK;
}
static const void *cb_vtbl[] = { cb_QueryInterface, cb_AddRef, cb_Release, cb_OnRedirect, cb_OnHeadersAvailable,
                                 cb_OnDataAvailable, cb_OnResponseReceived, cb_OnError };
static struct { const void **vtbl; } callback = { cb_vtbl };

int wmain(int argc, WCHAR **argv)
{
    const WCHAR *url = argc > 1 ? argv[1]
        : L"https://client.discovery.minecraft-services.net/api/v1.0/discovery/MinecraftPE/builds/1.21.51";
    void *xhr;
    HRESULT hr;

    setvbuf(stdout, NULL, _IONBF, 0);
    CoInitializeEx(NULL, COINIT_MULTITHREADED);
    done = CreateEventW(NULL, TRUE, FALSE, NULL);
    hr = CoCreateInstance(&CLSID_FreeThreadedXMLHTTP60_p, NULL, CLSCTX_INPROC_SERVER, &IID_IXMLHTTPRequest2_p, &xhr);
    printf("FreeThreadedXMLHTTP60: %#lx\n", hr);
    if (FAILED(hr)) return 2;
    /* IXMLHTTPRequest2: Open is slot 3, Send slot 4 */
    hr = ((HRESULT (WINAPI *)(void *, const WCHAR *, const WCHAR *, void *, const WCHAR *, const WCHAR *, const WCHAR *,
            const WCHAR *))SLOT(xhr, 3))(xhr, L"GET", url, &callback, NULL, NULL, NULL, NULL);
    if (SUCCEEDED(hr)) hr = ((HRESULT (WINAPI *)(void *, void *, ULONGLONG))SLOT(xhr, 4))(xhr, NULL, 0);
    printf("Open/Send: %#lx\n", hr);
    if (FAILED(hr)) return 1;
    if (WaitForSingleObject(done, 60000)) { printf("result: timed out\n"); return 1; }
    printf("HTTP status %lu, %llu body bytes, error %#lx\n", http_status, bytes, error);
    printf("result: %s\n", SUCCEEDED(error) && http_status ? "online" : "failed");
    return FAILED(error);
}
