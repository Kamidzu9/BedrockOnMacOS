#define COBJMACROS
#define INITGUID
#include <windef.h>
#include <winbase.h>
#include <objbase.h>
#include <stdio.h>
#include <stdlib.h>
#include "xthread.h"

static IXThreadingImpl *threading;
static unsigned failures, completed, cleaned;
static const char identity;
#define CHECK(e) do { if (!(e)) { printf("FAIL line %u: %s\n", __LINE__, #e); ++failures; } } while (0)
static void CALLBACK completion(XAsyncBlock *block) { CHECK(block->callback==completion);++completed; }
static HRESULT CALLBACK provider(XAsyncOp op, const XAsyncProviderData *data)
{
    switch(op) {
    case Begin: return threading->lpVtbl->XAsyncSchedule(threading, data->async, 0);
    case DoWork: threading->lpVtbl->XAsyncComplete(threading, data->async, S_OK, sizeof(int)); break;
    case GetResult: *(int *)data->buffer = 42; break;
    case Cleanup: ++cleaned; break;
    default: break;
    }
    return S_OK;
}
#ifdef BOM_EXPECT_DIAGNOSTIC_PROXY
static LONG heap_completed;
static void CALLBACK heap_completion(XAsyncBlock *block) {
    int result=0;SIZE_T used=0;
    CHECK(block->callback==heap_completion);
    CHECK(threading->lpVtbl->XAsyncGetResult(threading,block,(void*)&identity,sizeof(result),&result,&used)==S_OK);
    CHECK(result==42);free(block);InterlockedIncrement(&heap_completed);
}
#endif
int main(void)
{
    HMODULE wrapper = LoadLibraryA("xgameruntime.dll"), native = LoadLibraryA("xgameruntime.dll.threading");
    HRESULT (WINAPI *query)(const GUID *, const GUID *, void **);
    HRESULT (WINAPI *native_query)(const GUID *, const GUID *, void **);
    HRESULT (WINAPI *init)(ULONG,ULONG);
    IXThreadingImpl *native_impl = NULL;
    XTaskQueueHandle queue = NULL, duplicate = NULL;
    XAsyncBlock block = {0};
    SIZE_T size = 0, used = 0;
    int result = 0;
    CHECK(wrapper && native);
    if (!wrapper || !native) { printf("Load error: %lu\n",GetLastError()); return 1; }
    init = (void *)GetProcAddress(wrapper,"InitializeApiImpl");
    query = (void *)GetProcAddress(wrapper,"QueryApiImpl");
    native_query = (void *)GetProcAddress(native,"QueryApiImpl");
    CHECK(init && query && native_query);
    if (!init || !query || !native_query) return 1;
    HRESULT hr = init(10001,3181);
    printf("Wrapper initialize: %08lx\n",hr);
    CHECK(query(&CLSID_XThreadingImpl,&IID_IXThreadingImpl,(void **)&threading)==S_OK && threading);
    CHECK(native_query(&CLSID_XThreadingImpl,&IID_IXThreadingImpl,(void **)&native_impl)==S_OK && native_impl);
    if (!threading || !native_impl) return 1;
#ifdef BOM_EXPECT_DIAGNOSTIC_PROXY
    CHECK(threading->lpVtbl != native_impl->lpVtbl);
    IXThreadingImpl *alias = NULL;
    CHECK(threading->lpVtbl->QueryInterface(threading,&IID_IXThreadingImpl,(void**)&alias)==S_OK && alias==threading);
    if(alias)alias->lpVtbl->Release(alias);
#else
    CHECK(threading->lpVtbl == native_impl->lpVtbl);
#endif
    CHECK(threading->lpVtbl->XTaskQueueCreate(threading,Manual,Manual,&queue)==S_OK && queue);
    CHECK(threading->lpVtbl->XTaskQueueDuplicateHandle(threading,queue,&duplicate)==S_OK && duplicate);
    threading->lpVtbl->XTaskQueueCloseHandle(threading,queue);
    block.queue=duplicate; block.callback=completion;
    CHECK(threading->lpVtbl->XAsyncBegin(threading,&block,NULL,(void *)&identity,"ThreadingProbe",provider)==S_OK);
#ifdef BOM_EXPECT_DIAGNOSTIC_PROXY
    for(unsigned i=0;i<100 && threading->lpVtbl->XAsyncGetStatus(threading,&block,FALSE)==E_PENDING;i++)
        threading->lpVtbl->XTaskQueueDispatch(threading,duplicate,Work,10);
    CHECK(threading->lpVtbl->XAsyncGetStatus(threading,&block,FALSE)==S_OK);
    CHECK(completed==0); /* Completed work is not delivered completion. */
    printf("CALLBACK_PENDING block=%p queue=%p\n",&block,duplicate);fflush(stdout);
    char release_path[4096];
    if(GetEnvironmentVariableA("BOM_CALLBACK_PROBE_RELEASE",release_path,sizeof(release_path))) {
        for(unsigned i=0;i<2000 && GetFileAttributesA(release_path)==INVALID_FILE_ATTRIBUTES;i++)Sleep(10);
    } else Sleep(1600);
#endif
    for (unsigned i=0;i<100 && !completed;++i) {
        threading->lpVtbl->XTaskQueueDispatch(threading,duplicate,Work,10);
        threading->lpVtbl->XTaskQueueDispatch(threading,duplicate,Completion,10);
    }
    CHECK(completed==1);
    CHECK(threading->lpVtbl->XAsyncGetStatus(threading,&block,FALSE)==S_OK);
    CHECK(threading->lpVtbl->XAsyncGetResultSize(threading,&block,&size)==S_OK && size==sizeof(result));
    CHECK(threading->lpVtbl->XAsyncGetResult(threading,&block,(void *)&identity,sizeof(result),&result,&used)==S_OK);
    CHECK(result==42 && used==sizeof(result) && cleaned==1);
    threading->lpVtbl->XTaskQueueCloseHandle(threading,duplicate);
#ifdef BOM_EXPECT_DIAGNOSTIC_PROXY
    XTaskQueueHandle immediate=NULL;
    CHECK(threading->lpVtbl->XTaskQueueCreate(threading,Immediate,Immediate,&immediate)==S_OK);
    XAsyncBlock *heap=calloc(1,sizeof(*heap));heap->queue=immediate;heap->callback=heap_completion;
    CHECK(threading->lpVtbl->XAsyncBegin(threading,heap,NULL,(void*)&identity,"ImmediateDeletionProbe",provider)==S_OK);
    for(unsigned i=0;i<1000 && !InterlockedCompareExchange(&heap_completed,0,0);i++)Sleep(1);
    CHECK(heap_completed==1 && cleaned==2);
    threading->lpVtbl->XTaskQueueCloseHandle(threading,immediate);
#endif
    native_impl->lpVtbl->Release(native_impl); threading->lpVtbl->Release(threading);
#ifdef BOM_EXPECT_DIAGNOSTIC_PROXY
    Sleep(1500); /* Allow the background snapshot to observe GetResult. */
#endif
    printf("Native threading probe: %u failures\n",failures);
    return failures ? 1 : 0;
}
