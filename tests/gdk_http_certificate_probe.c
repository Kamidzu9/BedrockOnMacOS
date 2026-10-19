/* Exercise the production HTTP client with deterministic WinHTTP outcomes. */
#include "../artifacts/gdk-build/dlls/xgameruntime/GDKComponent/System/Networking/HTTPClient.h"
#include <stdio.h>

static BOOL query_result;
static DWORD query_error;
static PCERT_CONTEXT query_certificate;
static unsigned failures, queries;

static BOOL WINAPI certificate_query(HINTERNET request, DWORD option, LPVOID buffer, LPDWORD size)
{
    ++queries;
    if (option != WINHTTP_OPTION_SERVER_CERT_CONTEXT || *size != sizeof(PCCERT_CONTEXT))
        ++failures;
    *(PCERT_CONTEXT *)buffer = query_certificate;
    SetLastError(query_error);
    return query_result;
}

#define WinHttpQueryOption certificate_query
#include "../artifacts/gdk-build/dlls/xgameruntime/GDKComponent/System/Networking/HTTPClient.c"
#undef WinHttpQueryOption

#define CHECK(e) do { if (!(e)) { printf("FAIL line %u: %s\n", __LINE__, #e); ++failures; } } while (0)

static void missing_certificate(BOOL result, DWORD error, HRESULT expected)
{
    SIZE_T count = 99;
    XNetworkingThumbprint *thumbprints = (void *)1;
    query_result = result;
    query_error = error;
    query_certificate = NULL;
    CHECK(httpclient_ObtainThumbprints((HINTERNET)1, &count, &thumbprints) == expected);
    CHECK(count == 0 && thumbprints == NULL);
}

int main(int argc, char **argv)
{
    CERT_CONTEXT certificate = {0};
    PCERT_CONTEXT output = NULL;
    if (argc > 1 && !freopen(argv[1], "w", stdout)) return 2;
    /* Regression: successful query with a null certificate must not crash. */
    missing_certificate(TRUE, ERROR_SUCCESS, HRESULT_FROM_WIN32(ERROR_WINHTTP_SECURE_FAILURE));
    /* A failed query with no last error must not turn into S_OK, either. */
    missing_certificate(FALSE, ERROR_SUCCESS, HRESULT_FROM_WIN32(ERROR_WINHTTP_SECURE_FAILURE));
    missing_certificate(FALSE, ERROR_WINHTTP_CONNECTION_ERROR,
                        HRESULT_FROM_WIN32(ERROR_WINHTTP_CONNECTION_ERROR));
    /* Keep the valid-certificate path and caller pointer validation intact. */
    query_result = TRUE;
    query_error = ERROR_SUCCESS;
    query_certificate = &certificate;
    CHECK(httpclient_ObtainServerCertificate((HINTERNET)1, &output) == S_OK);
    CHECK(output == &certificate);
    CHECK(httpclient_ObtainServerCertificate((HINTERNET)1, NULL) == E_POINTER);
    CHECK(queries == 4);
    printf("RESULT failures=%u\n", failures);
    return failures ? 1 : 0;
}
