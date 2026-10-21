/* Diagnostic-only transparent IXThreadingImpl forwarding. No identityName,
 * buffers, user identifiers, URLs or authentication material are recorded. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <winuser.h>
#include <winnls.h>
#define BOM_ASYNC_CAPACITY 2048
struct bom_async_record { LONG lock; UINT64 id; uintptr_t block, provider, queue, waiter;
    DWORD thread; double began, ended; HRESULT result; unsigned phase;
    unsigned callback_expected, callback_instrumented, callback_entered, callback_returned;
    DWORD callback_thread;double callback_begin, callback_end; };
static struct bom_async_record bom_async_records[BOM_ASYNC_CAPACITY];
static LONG64 bom_async_sequence, bom_async_dropped;
static LONG bom_async_initialized;
static char bom_async_directory[2048];
static int bom_async_enabled;
static DWORD bom_async_init_thread;
static double bom_async_now(void) { LARGE_INTEGER c,f;QueryPerformanceCounter(&c);QueryPerformanceFrequency(&f);return (double)c.QuadPart/f.QuadPart; }
static int bom_async_retirable(const struct bom_async_record *r) {
    return !r->id || r->callback_returned || (r->callback_expected==0 && r->phase!=1);
}
static struct bom_async_record *bom_async_lock(uintptr_t block,UINT64 request,int create) {
    int candidate=-1,busy=0;UINT64 oldest=~(UINT64)0;
    for(unsigned i=0;i<16;i++) {
        unsigned index=((block>>4)+i)%BOM_ASYNC_CAPACITY;
        struct bom_async_record *r=&bom_async_records[index];
        if(InterlockedCompareExchange(&r->lock,1,0)) {busy=1;continue;}
        if(r->block==block && (!request || r->id==request))return r;
        if(bom_async_retirable(r) && r->id<oldest) {candidate=(int)index;oldest=r->id;}
        InterlockedExchange(&r->lock,0);
    }
    /* A busy slot could be the matching record. Drop this observation rather
     * than creating a duplicate record or replacing a pending callback. */
    if(create && !busy && candidate>=0) {
        struct bom_async_record *r=&bom_async_records[candidate];
        if(!InterlockedCompareExchange(&r->lock,1,0)) {
            if(r->block==block || bom_async_retirable(r))return r;
            InterlockedExchange(&r->lock,0);
        }
    }
    InterlockedIncrement64(&bom_async_dropped);return NULL;
}
static UINT64 bom_async_record(unsigned phase, void *block, void *provider, void *queue, HANDLE waiter, HRESULT result) {
    struct bom_async_record *r;
    if(!bom_async_enabled || !block) return 0;
    r=bom_async_lock((uintptr_t)block,0,1);if(!r)return 0;
    if(phase==1 || r->block!=(uintptr_t)block) {
        if(r->id && r->block==(uintptr_t)block && !bom_async_retirable(r))InterlockedIncrement64(&bom_async_dropped);
        memset((char*)r+offsetof(struct bom_async_record,id),0,sizeof(*r)-offsetof(struct bom_async_record,id));
        r->id=InterlockedIncrement64(&bom_async_sequence);r->block=(uintptr_t)block;r->began=bom_async_now();r->ended=0;
        r->thread=GetCurrentThreadId();r->provider=(uintptr_t)provider;r->queue=(uintptr_t)queue;r->waiter=(uintptr_t)waiter;
        r->callback_expected=2; /* Unknown until the original Begin/Run boundary. */
    }
    r->phase=phase;r->result=result;if(phase!=1 && !r->ended)r->ended=bom_async_now();UINT64 id=r->id;InterlockedExchange(&r->lock,0);return id;
}
static void bom_async_callback_state(uintptr_t block,UINT64 id,unsigned phase,unsigned expected,unsigned instrumented) {
    struct bom_async_record *r=bom_async_lock(block,id,0);if(!r)return;
    if(r->block==block && r->id==id) {
        if(!phase) {r->callback_expected=expected;r->callback_instrumented=instrumented;}
        if(phase==1) {r->callback_entered=1;r->callback_thread=GetCurrentThreadId();r->callback_begin=bom_async_now();}
        if(phase==2) {r->callback_returned=1;r->callback_end=bom_async_now();}
    } else InterlockedIncrement64(&bom_async_dropped);
    InterlockedExchange(&r->lock,0);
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
                fprintf(out,"%s{\"request_id\":%llu,\"async_block\":\"0x%llx\",\"thread_id\":%lu,\"operation\":\"IXThreadingImpl async/queue boundary\",\"phase\":%u,\"age_ms\":%.3f,\"duration_ms\":%.3f,\"hresult\":%lu,\"provider\":\"0x%llx\",\"queue\":\"0x%llx\",\"wait_handle\":\"0x%llx\",\"callback_expected\":%u,\"callback_instrumented\":%s,\"callback_entered\":%s,\"callback_returned\":%s,\"callback_thread_id\":%lu,\"callback_begin_qpc\":%.6f,\"callback_end_qpc\":%.6f}",comma?",":"",(unsigned long long)copy.id,(unsigned long long)copy.block,copy.thread,copy.phase,(now>copy.began?(now-copy.began)*1000:0),copy.ended?(copy.ended-copy.began)*1000:0,(unsigned long)copy.result,(unsigned long long)copy.provider,(unsigned long long)copy.queue,(unsigned long long)copy.waiter,copy.callback_expected,copy.callback_instrumented?"true":"false",copy.callback_entered?"true":"false",copy.callback_returned?"true":"false",copy.callback_thread,copy.callback_begin,copy.callback_end);comma=1;
            }
            HKL layout=GetKeyboardLayout(bom_async_init_thread);
            WCHAR user[LOCALE_NAME_MAX_LENGTH]={0},system[LOCALE_NAME_MAX_LENGTH]={0};
            char user8[128]={0},system8[128]={0};
            GetUserDefaultLocaleName(user,LOCALE_NAME_MAX_LENGTH);GetSystemDefaultLocaleName(system,LOCALE_NAME_MAX_LENGTH);
            WideCharToMultiByte(CP_UTF8,0,user,-1,user8,sizeof(user8),NULL,NULL);WideCharToMultiByte(CP_UTF8,0,system,-1,system8,sizeof(system8),NULL,NULL);
            fprintf(out,"],\"input_configuration\":{\"query_thread_id\":%lu,\"thread_role\":\"first observed threading-interface query, not assumed to be Minecraft main\",\"keyboard_layout_hkl\":\"0x%llx\",\"layout_available\":%s,\"y_virtual_key_scan\":%u,\"z_virtual_key_scan\":%u,\"windows_user_locale\":\"%s\",\"windows_system_locale\":\"%s\",\"physical_keyboard\":\"unknown; no keystrokes or hardware identifiers captured\"},\"phases\":{\"1\":\"BOM_GDK_ASYNC_BEGIN\",\"2\":\"completion announced; see separate callback entry/return fields\",\"3\":\"BOM_GDK_ASYNC_COMPLETE status observed\",\"4\":\"queue waiter registered; liveness unproven\"},\"limitations\":[\"Only calls through the observed threading interface are covered. Sidecar-internal callbacks may bypass this boundary.\",\"Completion announcement does not establish callback delivery. No missing callback is fabricated.\"]",bom_async_init_thread,(unsigned long long)(uintptr_t)layout,layout?"true":"false",layout?MapVirtualKeyExW('Y',MAPVK_VK_TO_VSC,layout):0,layout?MapVirtualKeyExW('Z',MAPVK_VK_TO_VSC,layout):0,user8,system8);fprintf(out,",\"published_qpc_seconds\":%.6f}",bom_async_now());fclose(out);MoveFileExA(temp,path,MOVEFILE_REPLACE_EXISTING);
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
    bom_async_init_thread=GetCurrentThreadId();bom_async_enabled=1;HANDLE worker=CreateThread(NULL,0,bom_async_worker,NULL,0,NULL);if(worker)CloseHandle(worker);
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
