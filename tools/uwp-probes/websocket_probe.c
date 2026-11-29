/* Windows.Networking.Sockets.MessageWebSocket the way Windows 10 Edition's Xbox Live library uses it: UTF-8 messages,
 * a subprotocol and a request header, ConnectAsync, a DataWriter on OutputStream to send, MessageReceived's DataReader
 * to read, then Close and the Closed event. Point it at tools/uwp-probes/websocket_echo.py; prints what it checked.
 *   x86_64-w64-mingw32-gcc -O1 -municode -o websocket_probe.exe tools/uwp-probes/websocket_probe.c -lruntimeobject
 * usage: websocket_probe.exe ws://127.0.0.1:PORT/echo */
#include <windows.h>
#include <stdio.h>
#include <roapi.h>
#include <winstring.h>

typedef struct { INT64 value; } EventRegistrationToken;

#define SLOT(o, n) ((*(void ***)(o))[n])
typedef HRESULT (WINAPI *fn_qi)(void *, const GUID *, void **);

static const GUID IID_IActivationFactory_p = {0x00000035,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const GUID IID_IAsyncInfo_p = {0x00000036,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const GUID IID_IMessageWebSocket_p = {0x33727d08,0x34d5,0x4746,{0xad,0x7b,0x8d,0xde,0x5b,0xc2,0xef,0x88}};
static const GUID IID_IWebSocket_p = {0xf877396f,0x99b1,0x4e18,{0xbc,0x08,0x85,0x0c,0x9a,0xdf,0x15,0x6e}};
static const GUID IID_IWebSocketControl_p = {0x2ec4bdc3,0xd9a5,0x455a,{0x98,0x11,0xde,0x24,0xd4,0x53,0x37,0xe9}};
static const GUID IID_IUriRuntimeClassFactory_p = {0x44a9796f,0x723e,0x4fdf,{0xa2,0x18,0x03,0x3e,0x75,0xb0,0xc0,0x84}};
static const GUID IID_IDataWriterFactory_p = {0x338c67c2,0x8b84,0x4c2b,{0x9c,0x50,0x7b,0x87,0x67,0x84,0x7a,0x1f}};

static HANDLE received_event, closed_event;
static WCHAR received_text[256];
static INT32 received_type = -1;
static UINT16 closed_code;

static HSTRING str(const WCHAR *s) { HSTRING h; WindowsCreateString(s, (UINT32)wcslen(s), &h); return h; }

static void *factory(const WCHAR *name, const GUID *iid)
{
    HSTRING h = str(name);
    void *f = NULL, *out = NULL;
    if (SUCCEEDED(RoGetActivationFactory(h, &IID_IActivationFactory_p, &f))) ((fn_qi)SLOT(f, 0))(f, iid, &out);
    WindowsDeleteString(h);
    return out;
}

/* waits for an IAsyncInfo-carrying operation; returns its error code */
static HRESULT wait(void *op)
{
    void *info = NULL;
    INT32 status = 0;
    HRESULT error = E_FAIL;
    int i;
    if (FAILED(((fn_qi)SLOT(op, 0))(op, &IID_IAsyncInfo_p, &info))) return E_NOINTERFACE;
    for (i = 0; i < 1500 && !status; i++)
    {
        ((HRESULT (WINAPI *)(void *, INT32 *))SLOT(info, 7))(info, &status);
        if (!status) Sleep(10);
    }
    if (!status) return HRESULT_FROM_WIN32(ERROR_TIMEOUT);
    ((HRESULT (WINAPI *)(void *, HRESULT *))SLOT(info, 8))(info, &error);
    return error;
}

/* one delegate type for both events: Invoke(sender, args) */
static HRESULT WINAPI d_QI(void *self, REFIID iid, void **out) { *out = self; return S_OK; }
static ULONG WINAPI d_AddRef(void *self) { return 2; }
static ULONG WINAPI d_Release(void *self) { return 1; }
static HRESULT WINAPI on_message(void *self, void *sender, void *args)
{
    void *reader = NULL;
    UINT32 length = 0;
    HSTRING text = NULL;
    ((HRESULT (WINAPI *)(void *, INT32 *))SLOT(args, 6))(args, &received_type);
    if (SUCCEEDED(((HRESULT (WINAPI *)(void *, void **))SLOT(args, 7))(args, &reader)))
    {
        ((HRESULT (WINAPI *)(void *, INT32))SLOT(reader, 8))(reader, 0);             /* UnicodeEncoding Utf8 */
        ((HRESULT (WINAPI *)(void *, UINT32 *))SLOT(reader, 6))(reader, &length);    /* UnconsumedBufferLength */
        if (SUCCEEDED(((HRESULT (WINAPI *)(void *, UINT32, HSTRING *))SLOT(reader, 26))(reader, length, &text)))
            lstrcpynW(received_text, WindowsGetStringRawBuffer(text, NULL), ARRAYSIZE(received_text));
    }
    SetEvent(received_event);
    return S_OK;
}
static HRESULT WINAPI on_closed(void *self, void *sender, void *args)
{
    ((HRESULT (WINAPI *)(void *, UINT16 *))SLOT(args, 6))(args, &closed_code);
    SetEvent(closed_event);
    return S_OK;
}
static const void *message_vtbl[] = { d_QI, d_AddRef, d_Release, on_message };
static const void *closed_vtbl[] = { d_QI, d_AddRef, d_Release, on_closed };
static struct { const void **v; } message_handler = { message_vtbl }, closed_handler = { closed_vtbl };

#define CHECK(what, expr) do { HRESULT hr_ = (expr); printf("%-34s %#lx\n", what, hr_); if (FAILED(hr_)) return 1; } while (0)

int wmain(int argc, WCHAR **argv)
{
    void *inspectable = NULL, *message = NULL, *websocket = NULL, *control = NULL, *base_control = NULL, *protocols = NULL;
    void *uri_factory, *uri = NULL, *action = NULL, *stream = NULL, *writer_factory, *writer = NULL, *store = NULL;
    EventRegistrationToken token;
    HSTRING name = str(L"Windows.Networking.Sockets.MessageWebSocket");
    UINT32 written = 0;

    if (argc < 2) { printf("usage: websocket_probe.exe ws://127.0.0.1:PORT/echo\n"); return 2; }
    setvbuf(stdout, NULL, _IONBF, 0);
    RoInitialize(RO_INIT_MULTITHREADED);
    received_event = CreateEventW(NULL, TRUE, FALSE, NULL);
    closed_event = CreateEventW(NULL, TRUE, FALSE, NULL);

    CHECK("activate MessageWebSocket", RoActivateInstance(name, (IInspectable **)&inspectable));
    CHECK("IMessageWebSocket", ((fn_qi)SLOT(inspectable, 0))(inspectable, &IID_IMessageWebSocket_p, &message));
    CHECK("IWebSocket", ((fn_qi)SLOT(inspectable, 0))(inspectable, &IID_IWebSocket_p, &websocket));
    CHECK("Control", ((HRESULT (WINAPI *)(void *, void **))SLOT(message, 6))(message, &control));
    CHECK("Control.MessageType = Utf8", ((HRESULT (WINAPI *)(void *, INT32))SLOT(control, 9))(control, 1));
    CHECK("IWebSocketControl", ((fn_qi)SLOT(control, 0))(control, &IID_IWebSocketControl_p, &base_control));
    CHECK("SupportedProtocols", ((HRESULT (WINAPI *)(void *, void **))SLOT(base_control, 12))(base_control, &protocols));
    CHECK("SupportedProtocols.Append", ((HRESULT (WINAPI *)(void *, HSTRING))SLOT(protocols, 13))(protocols, str(L"probe.v1")));
    CHECK("SetRequestHeader", ((HRESULT (WINAPI *)(void *, HSTRING, HSTRING))SLOT(websocket, 8))(websocket,
            str(L"X-Blockintosh-Probe"), str(L"header-check")));
    CHECK("add MessageReceived", ((HRESULT (WINAPI *)(void *, void *, EventRegistrationToken *))SLOT(message, 8))(message,
            &message_handler, &token));
    CHECK("add Closed", ((HRESULT (WINAPI *)(void *, void *, EventRegistrationToken *))SLOT(websocket, 9))(websocket,
            &closed_handler, &token));

    uri_factory = factory(L"Windows.Foundation.Uri", &IID_IUriRuntimeClassFactory_p);
    if (!uri_factory) { printf("no Uri factory\n"); return 1; }
    CHECK("Uri", ((HRESULT (WINAPI *)(void *, HSTRING, void **))SLOT(uri_factory, 6))(uri_factory, str(argv[1]), &uri));
    CHECK("ConnectAsync", ((HRESULT (WINAPI *)(void *, void *, void **))SLOT(websocket, 7))(websocket, uri, &action));
    CHECK("connected", wait(action));

    CHECK("OutputStream", ((HRESULT (WINAPI *)(void *, void **))SLOT(websocket, 6))(websocket, &stream));
    writer_factory = factory(L"Windows.Storage.Streams.DataWriter", &IID_IDataWriterFactory_p);
    if (!writer_factory) { printf("no DataWriter factory\n"); return 1; }
    CHECK("DataWriter(OutputStream)", ((HRESULT (WINAPI *)(void *, void *, void **))SLOT(writer_factory, 6))(writer_factory,
            stream, &writer));
    CHECK("DataWriter.WriteString", ((HRESULT (WINAPI *)(void *, HSTRING, UINT32 *))SLOT(writer, 27))(writer,
            str(L"hello from Blockintosh \x2713"), &written));
    printf("%-34s %u bytes\n", "  written", written);
    CHECK("DataWriter.StoreAsync", ((HRESULT (WINAPI *)(void *, void **))SLOT(writer, 29))(writer, &store));
    CHECK("stored", wait(store));

    printf("%-34s %s\n", "echo received", WaitForSingleObject(received_event, 10000) ? "no" : "yes");
    printf("%-34s type %d, text %s\n", "  message", received_type,
           !wcscmp(received_text, L"hello from Blockintosh \x2713") ? "matches" : "differs");
    CHECK("Close(1000)", ((HRESULT (WINAPI *)(void *, UINT16, HSTRING))SLOT(websocket, 11))(websocket, 1000, str(L"done")));
    {
        BOOL closed = !WaitForSingleObject(closed_event, 10000);
        printf("%-34s %s, code %u\n", "Closed raised", closed ? "yes" : "no", closed_code);
    }
    printf("result: %s\n", received_type == 1 && !wcscmp(received_text, L"hello from Blockintosh \x2713") && closed_code == 1000
           ? "ok" : "failed");
    return 0;
}
