#include <windows.h>
#include <stdio.h>
#include <string.h>

static unsigned failures;
#define CHECK(e) do { if (!(e)) { printf("FAIL line %u: %s\n", __LINE__, #e); ++failures; } } while (0)
int main(int argc, char **argv)
{
    HMODULE module = LoadLibraryA(argc > 1 ? argv[1] : "xgameruntime.dll");
    HRESULT (WINAPI *query)(const GUID *, const GUID *, void **);
    const GUID store_class = {0x0dd112ac,0x7c24,0x448c,{0xb9,0x2b,0x39,0x60,0xfb,0x5b,0xd3,0x0c}};
    const GUID unknown = {0,0,0,{0xc0,0,0,0,0,0,0,0x46}};
    void *store = NULL, *context = NULL;
    void **vtable;
    unsigned char block[256], saved[256], license[144], product[16];
    HRESULT (WINAPI *create)(void *, void *, void **);
    HRESULT (WINAPI *license_async)(void *, void *, void *);
    HRESULT (WINAPI *license_result)(void *, void *, void *);
    HRESULT (WINAPI *products_async)(void *, void *, UINT32, UINT32, void *);
    HRESULT (WINAPI *products_result)(void *, void *, void *);
    const HRESULT store_unavailable = (HRESULT)0x89245301;
    CHECK(module != NULL);
    if (!module) return 1;
    query = (void *)GetProcAddress(module, "QueryApiImpl");
    CHECK(query != NULL);
    if (!query) return 1;
    CHECK(query(&store_class, &unknown, &store) == S_OK && store);
    if (!store) return 1;
    vtable = *(void ***)store;
    create = vtable[3]; license_async = vtable[28]; license_result = vtable[29];
    products_async = vtable[5]; products_result = vtable[6];
    CHECK(create(store, NULL, &context) == S_OK && context);
    /* A caller-owned block with a foreign queue must never be changed by an
       unsupported Store query. Guard both async bookkeeping and result bytes. */
    memset(block, 0xa5, sizeof(block)); memcpy(saved, block, sizeof(block));
    memset(license, 0x5a, sizeof(license)); memset(product, 0x5a, sizeof(product));
    CHECK(license_async(store, context, block) == store_unavailable);
    CHECK(!memcmp(block, saved, sizeof(block)));
    CHECK(license_result(store, block, license) == store_unavailable);
    CHECK(products_async(store, context, 0xffffffff, 10, block) == store_unavailable);
    CHECK(!memcmp(block, saved, sizeof(block)));
    CHECK(products_result(store, block, product) == store_unavailable);
    for (unsigned i = 0; i < sizeof(license); ++i) CHECK(license[i] == 0x5a);
    CHECK(*(void **)product == NULL);
    for (unsigned i = sizeof(void *); i < sizeof(product); ++i) CHECK(product[i] == 0x5a);
    printf("Store failure-path probe: %u failures\n", failures);
    return failures ? 1 : 0;
}
