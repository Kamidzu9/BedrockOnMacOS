/* Diagnostic-only transparent IXThreadingImpl forwarding. No identityName,
 * buffers, user identifiers, URLs or authentication material are recorded. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define BOM_ASYNC_CAPACITY 512
struct bom_async_record { LONG lock; UINT64 id; uintptr_t block, provider, queue, waiter;
    DWORD thread; double began, ended; HRESULT result; unsigned phase; };
static struct bom_async_record bom_async_records[BOM_ASYNC_CAPACITY];
static LONG64 bom_async_sequence, bom_async_dropped;
static LONG bom_async_initialized;
static char bom_async_directory[2048];
static int bom_async_enabled;
static double bom_async_now(void) { LARGE_INTEGER c,f;QueryPerformanceCounter(&c);QueryPerformanceFrequency(&f);return (double)c.QuadPart/f.QuadPart; }
static void bom_async_record(unsigned phase, void *block, void *provider, void *queue, HANDLE waiter, HRESULT result) {
    struct bom_async_record *r;
    if(!bom_async_enabled || !block) return;
    r=&bom_async_records[((uintptr_t)block>>4)%BOM_ASYNC_CAPACITY];
    if(InterlockedCompareExchange(&r->lock,1,0)) {InterlockedIncrement64(&bom_async_dropped);return;}
    if(phase==1 || r->block!=(uintptr_t)block) {
        if(r->phase==1)InterlockedIncrement64(&bom_async_dropped);
        r->id=InterlockedIncrement64(&bom_async_sequence);r->block=(uintptr_t)block;r->began=bom_async_now();r->ended=0;
        r->thread=GetCurrentThreadId();r->provider=(uintptr_t)provider;r->queue=(uintptr_t)queue;r->waiter=(uintptr_t)waiter;
    }
    r->phase=phase;r->result=result;if(phase!=1)r->ended=bom_async_now();InterlockedExchange(&r->lock,0);
}
static DWORD WINAPI bom_async_worker(void *unused) {
    char path[2300],temp[2300],pid[32];DWORD size=GetEnvironmentVariableA("BOM_GAME_HOST_PID",pid,sizeof(pid));
    (void)unused;if(!size || size>=sizeof(pid))snprintf(pid,sizeof(pid),"windows-%lu",GetCurrentProcessId());
    snprintf(path,sizeof(path),"Z:%s/%s.gdk.json",bom_async_directory,pid);snprintf(temp,sizeof(temp),"Z:%s/%s.gdk.tmp",bom_async_directory,pid);
    for(;;) {
        FILE *out=fopen(temp,"wb");double now=bom_async_now();int comma=0;
        if(out) {
            fprintf(out,"{\"clock\":\"Wine QueryPerformanceCounter seconds; compare durations, not macOS absolute values\",\"qpc_seconds\":%.6f,\"windows_pid\":%lu,\"dropped\":%lld,\"operations\":[",now,GetCurrentProcessId(),(long long)InterlockedCompareExchange64(&bom_async_dropped,0,0));
            for(unsigned i=0;i<BOM_ASYNC_CAPACITY;i++) {
                struct bom_async_record copy,*r=&bom_async_records[i];
                if(InterlockedCompareExchange(&r->lock,1,0))continue;memcpy(&copy,r,sizeof(copy));InterlockedExchange(&r->lock,0);
                if(!copy.id)continue;
                fprintf(out,"%s{\"request_id\":%llu,\"async_block\":\"0x%llx\",\"thread_id\":%lu,\"operation\":\"IXThreadingImpl async/queue boundary\",\"phase\":%u,\"age_ms\":%.3f,\"duration_ms\":%.3f,\"hresult\":%lu,\"provider\":\"0x%llx\",\"queue\":\"0x%llx\",\"wait_handle\":\"0x%llx\"}",comma?",":"",(unsigned long long)copy.id,(unsigned long long)copy.block,copy.thread,copy.phase,(now>copy.began?(now-copy.began)*1000:0),copy.ended?(copy.ended-copy.began)*1000:0,(unsigned long)copy.result,(unsigned long long)copy.provider,(unsigned long long)copy.queue,(unsigned long long)copy.waiter);comma=1;
            }
            fprintf(out,"],\"phases\":{\"1\":\"BOM_GDK_ASYNC_BEGIN\",\"2\":\"completion announced; callback delivery unproven\",\"3\":\"BOM_GDK_ASYNC_COMPLETE status observed\",\"4\":\"queue waiter registered\"},\"limitations\":[\"Only calls through the observed threading interface are covered. Sidecar-internal callbacks may bypass this boundary.\",\"Completion announcement does not establish callback delivery. No missing callback is fabricated.\"]}");fclose(out);MoveFileExA(temp,path,MOVEFILE_REPLACE_EXISTING);
        }
        Sleep(1000);
    }
    return 0;
}
static void bom_async_init(void) {
    char enabled[8];
    if(InterlockedCompareExchange(&bom_async_initialized,1,0))return;
    if(GetEnvironmentVariableA("BOM_GDK_ASYNC_TRACE",enabled,sizeof(enabled))!=1 || enabled[0]!='1')return;
    DWORD n=GetEnvironmentVariableA("BOM_DIAGNOSTICS_DIR",bom_async_directory,sizeof(bom_async_directory));
    if(!n || n>=sizeof(bom_async_directory))return;
    bom_async_enabled=1;HANDLE worker=CreateThread(NULL,0,bom_async_worker,NULL,0,NULL);if(worker)CloseHandle(worker);
}
struct bom_threading_proxy { IXThreadingImpl iface; IXThreadingImpl *inner; LONG references; };
static const IXThreadingImplVtbl bom_threading_vtable;
static HRESULT WINAPI bom_proxy_QueryInterface(IXThreadingImpl *iface, REFIID iid,void **out) {
    struct bom_threading_proxy *p=(void*)iface;
    if(IsEqualGUID(iid,&IID_IUnknown) || IsEqualGUID(iid,&IID_IXThreadingImpl)) {
        if(!out)return E_POINTER;*out=iface;InterlockedIncrement(&p->references);p->inner->lpVtbl->AddRef(p->inner);return S_OK;
    }
    return p->inner->lpVtbl->QueryInterface(p->inner,iid,out);
}
static ULONG WINAPI bom_proxy_AddRef(IXThreadingImpl *iface) {struct bom_threading_proxy *p=(void*)iface;p->inner->lpVtbl->AddRef(p->inner);return InterlockedIncrement(&p->references);}
static ULONG WINAPI bom_proxy_Release(IXThreadingImpl *iface) {struct bom_threading_proxy *p=(void*)iface;p->inner->lpVtbl->Release(p->inner);ULONG refs=InterlockedDecrement(&p->references);if(!refs)free(p);return refs;}
/* Remaining forwarding functions and the vtable are generated from xthread.h,
 * preserving every signature and padding slot of the pinned delegate ABI. */
