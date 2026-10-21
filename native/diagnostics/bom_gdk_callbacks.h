/* A fixed trampoline per pending XAsync completion. Context, queue, block,
 * result and native scheduling remain unchanged. No locks span user callbacks.
 * Callback entry is the earliest point at which the caller may delete its
 * block; never dereference that block after forwarding the original callback. */
#define BOM_CALLBACK_CAPACITY 256
struct bom_callback { LONG state;uintptr_t block;UINT64 request;
    XAsyncCompletionRoutine *original; };
static struct bom_callback bom_callbacks[BOM_CALLBACK_CAPACITY];
static XAsyncCompletionRoutine *const bom_callback_functions[BOM_CALLBACK_CAPACITY];
static void bom_callback_dispatch(unsigned index,XAsyncBlock *block) {
    struct bom_callback *slot=&bom_callbacks[index];
    /* Bit 4 pins the slot until Begin/Run returns, even when an Immediate
     * queue invokes (and deletes the block in) its callback synchronously. */
    if(InterlockedCompareExchange(&slot->state,6,5)!=5 &&
       InterlockedCompareExchange(&slot->state,2,1)!=1) {InterlockedIncrement64(&bom_async_dropped);return;}
    XAsyncCompletionRoutine *original=slot->original;
    uintptr_t address=slot->block;UINT64 request=slot->request;
    /* Native providers can keep private block aliases; the function's fixed
     * slot recovers the original callback even if that pointer differs. */
    if(block && block->callback==bom_callback_functions[index])block->callback=original;
    XAsyncBlock *caller_block=(XAsyncBlock*)address;
    if(caller_block!=block && caller_block->callback==bom_callback_functions[index])caller_block->callback=original;
    bom_async_callback_state(address,request,1,0,0);
    original(block);
    bom_async_callback_state(address,request,2,0,0);
    InterlockedAnd(&slot->state,~2);
}
static int bom_callback_arm(XAsyncBlock *block,UINT64 request) {
    if(!request || !block)return -1;
    if(!block->callback) {bom_async_callback_state((uintptr_t)block,request,0,0,0);return -1;}
    for(unsigned i=0;i<BOM_CALLBACK_CAPACITY;i++) {
        struct bom_callback *slot=&bom_callbacks[i];
        if(InterlockedCompareExchange(&slot->state,-1,0))continue;
        slot->block=(uintptr_t)block;slot->request=request;slot->original=block->callback;
        block->callback=bom_callback_functions[i];
        InterlockedExchange(&slot->state,5);
        bom_async_callback_state((uintptr_t)block,request,0,1,1);return i;
    }
    InterlockedIncrement64(&bom_async_dropped);
    bom_async_callback_state((uintptr_t)block,request,0,1,0);return -1;
}
static void bom_callback_finished(int index,XAsyncBlock *block,HRESULT result) {
    if(index<0)return;
    struct bom_callback *slot=&bom_callbacks[index];
    if(FAILED(result) && InterlockedCompareExchange(&slot->state,4,5)==5) {
        if(block && block->callback==bom_callback_functions[index])block->callback=slot->original;
    }
    InterlockedAnd(&slot->state,~4);
}
