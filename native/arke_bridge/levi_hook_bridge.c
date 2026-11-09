/* AMD64 client import proxy, loaded only by the debug launch's copy of Arke.
 * Non-hook imports forward directly to the installed LeviLamina DLL.
 */
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#include "x64_entry.h"

#define HOOK_NAME "?hook@memory@ll@@YAHPEAX0PEAPEAXW4HookPriority@12@_N@Z"
#define HOOK_EX_NAME "?hookEx@memory@ll@@YAHPEAX0PEAPEAXW4HookPriority@12@W4RegisterSaveOptions@12@_N@Z"
#define UNHOOK_NAME "?unhook@memory@ll@@YA_NPEAX0_N@Z"
typedef int (*hook_fn)(void *, void *, void **, int, BOOLEAN);
typedef int (*hook_ex_fn)(void *, void *, void **, int, int, BOOLEAN);
typedef BOOLEAN (*unhook_fn)(void *, void *, BOOLEAN);
typedef BOOLEAN (WINAPI *is_ec_fn)(ULONG_PTR);
static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
static CRITICAL_SECTION lock;
static hook_fn real_hook;
static hook_ex_fn real_hook_ex;
static unhook_fn real_unhook;
static is_ec_fn is_ec;
static HANDLE log_file = INVALID_HANDLE_VALUE;
static struct { void *target, *entry; } bridges[128];
static unsigned bridge_count;

static void trace(const char *format, ...) {
    char line[1600];
    va_list args;
    va_start(args, format);
    int length = vsnprintf(line, sizeof(line) - 2, format, args);
    va_end(args);
    if (length < 0) return;
    if ((unsigned)length > sizeof(line) - 2) length = sizeof(line) - 2;
    line[length++] = '\n'; line[length] = 0;
    DWORD written;
    if (log_file != INVALID_HANDLE_VALUE) WriteFile(log_file, line, length, &written, NULL);
    HANDLE output = GetStdHandle(STD_ERROR_HANDLE);
    if (output && output != INVALID_HANDLE_VALUE) WriteFile(output, line, length, &written, NULL);
}

static BOOL CALLBACK initialize(PINIT_ONCE init, PVOID parameter, PVOID *context) {
    (void)init; (void)parameter; (void)context;
    InitializeCriticalSection(&lock);
    wchar_t path[32768];
    DWORD count = GetEnvironmentVariableW(L"BOM_ARKE_BRIDGE_LOG", path, 32768);
    if (count && count < 32768)
        log_file = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    HMODULE levi = GetModuleHandleW(L"LeviLamina.dll");
    real_hook = (hook_fn)GetProcAddress(levi, HOOK_NAME);
    real_hook_ex = (hook_ex_fn)GetProcAddress(levi, HOOK_EX_NAME);
    real_unhook = (unhook_fn)GetProcAddress(levi, UNHOOK_NAME);
    is_ec = (is_ec_fn)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "RtlIsEcCode");
    trace("BOM_ARKE_BRIDGE initialized version=1 hook=%p hookEx=%p unhook=%p ec=%p",
          (void *)real_hook, (void *)real_hook_ex, (void *)real_unhook, (void *)is_ec);
    return TRUE;
}

static void fatal(const char *reason, void *target) {
    trace("BOM_ARKE_BRIDGE REJECT reason=%s target=%p (native code left untouched)", reason, target);
    /* Arke does not consistently check hook failures. Stop this test process
     * instead of continuing with an uninitialized original-function pointer.
     */
    TerminateProcess(GetCurrentProcess(), 0xE0424F4D);
}

static int renderer_target(void *target) {
    MEMORY_BASIC_INFORMATION memory;
    wchar_t path[32768];
    if (!VirtualQuery(target, &memory, sizeof(memory)) || memory.Type != MEM_IMAGE ||
        !GetModuleFileNameW((HMODULE)memory.AllocationBase, path, 32768)) return 0;
    wchar_t *name = wcsrchr(path, L'\\');
    name = name ? name + 1 : path;
    trace("BOM_ARKE_BRIDGE native-module=%ls base=%p rva=0x%llx", name, memory.AllocationBase,
          (unsigned long long)((uintptr_t)target - (uintptr_t)memory.AllocationBase));
    return !_wcsicmp(name, L"dxgi.dll") || !_wcsicmp(name, L"d3d12.dll") ||
           !_wcsicmp(name, L"d3d12core.dll");
}

static int install(void *target, void *detour, void **original, int priority,
                   int options, BOOLEAN suspend, int extended) {
    InitOnceExecuteOnce(&once, initialize, NULL, NULL);
    if (!real_hook || !real_hook_ex || !real_unhook || !is_ec || !target || !original) {
        fatal("missing-api-or-argument", target); return -1;
    }
    /* Ordinary x64 hooks, including all Bedrock hooks, stay with LeviLamina. */
    if (!is_ec((ULONG_PTR)target)) {
        int result = extended ? real_hook_ex(target, detour, original, priority, options, suspend)
                              : real_hook(target, detour, original, priority, suspend);
        trace("BOM_ARKE_BRIDGE passthrough x64=%p result=%d", target, result);
        return result;
    }
    EnterCriticalSection(&lock);
    void *entry = NULL;
    for (unsigned i = 0; i < bridge_count; ++i)
        if (bridges[i].target == target) entry = bridges[i].entry;
    bom_slots slots;
    int fresh = entry == NULL;
    if (fresh) {
        if (!renderer_target(target)) {
            fatal("native-target-is-not-dxgi-or-d3d12", target); return -1;
        }
        if (bridge_count == 128 || !bom_find_slots(target, &slots)) {
            fatal("native-target-has-no-readonly-vtable-slots", target); return -1;
        }
        entry = bom_x64_entry(target);
        if (!entry || is_ec((ULONG_PTR)entry)) {
            fatal("x64-entry-allocation-failed", target); return -1;
        }
    }
    *original = NULL;
    int result = extended ? real_hook_ex(entry, detour, original, priority, options, suspend)
                          : real_hook(entry, detour, original, priority, suspend);
    trace("BOM_ARKE_BRIDGE hook native=%p x64=%p detour=%p original=%p result=%d slots=%u",
          target, entry, detour, *original, result, fresh ? slots.count : 0);
    if (result < 0 || !*original || (fresh && !bom_publish_slots(&slots, target, entry))) {
        fatal("hook-or-vtable-publication-failed", target); return -1;
    }
    if (fresh) {
        bridges[bridge_count].target = target;
        bridges[bridge_count++].entry = entry;
    }
    LeaveCriticalSection(&lock);
    return result;
}

int bom_hook(void *target, void *detour, void **original, int priority, BOOLEAN suspend) {
    return install(target, detour, original, priority, 0, suspend, 0);
}
int bom_hook_ex(void *target, void *detour, void **original, int priority, int options, BOOLEAN suspend) {
    return install(target, detour, original, priority, options, suspend, 1);
}
BOOLEAN bom_unhook(void *target, void *detour, BOOLEAN suspend) {
    InitOnceExecuteOnce(&once, initialize, NULL, NULL);
    if (!real_unhook) { fatal("missing-unhook", target); return FALSE; }
    EnterCriticalSection(&lock);
    for (unsigned i = 0; i < bridge_count; ++i)
        if (bridges[i].target == target) { target = bridges[i].entry; break; }
    BOOLEAN result = real_unhook(target, detour, suspend);
    LeaveCriticalSection(&lock);
    /* Entries stay valid until exit, including after a mod is disabled. */
    trace("BOM_ARKE_BRIDGE unhook target=%p result=%u", target, (unsigned)result);
    return result;
}
