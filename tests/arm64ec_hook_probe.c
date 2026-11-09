/* Run only against arm64ec_hook_target.dll in a disposable Wine prefix.
 * MinHook 1.3.4 is an external diagnostic build dependency, not shipped code.
 */
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "MinHook.h"
#include "../native/arke_bridge/x64_entry.h"

typedef uint64_t (*target_fn)(void *, uint64_t, double, uint64_t, double, uint64_t, uint64_t);
typedef void *(*get_target_fn)(int, void **);
typedef uint64_t (*invoke_target_fn)(int, uint64_t, double, uint64_t, double, uint64_t, uint64_t);
typedef BOOLEAN (WINAPI *is_ec_fn)(ULONG_PTR);
static target_fn original;

static uint64_t hook(void *context, uint64_t a, double b, uint64_t c, double d, uint64_t e, uint64_t f) {
    return original(context, a, b, c, d, e, f) + 1000;
}

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "Usage: arm64ec_hook_probe.exe target.dll plain|patchable|bridge|plain-force\n");
        return 2;
    }
    setvbuf(stdout, NULL, _IONBF, 0);
    HMODULE dll = LoadLibraryA(argv[1]);
    if (!dll) { printf("LOAD_FAILED error=%lu\n", GetLastError()); return 3; }
    get_target_fn get = (get_target_fn)GetProcAddress(dll, "get_target");
    invoke_target_fn invoke = (invoke_target_fn)GetProcAddress(dll, "invoke_target");
    is_ec_fn is_ec = (is_ec_fn)GetProcAddress(GetModuleHandleA("ntdll.dll"), "RtlIsEcCode");
    if (!get || !invoke || !is_ec) { puts("MISSING_EXPORT"); return 4; }
    int patchable = strcmp(argv[2], "patchable") == 0;
    int bridge = strcmp(argv[2], "bridge") == 0;
    void *context;
    target_fn target = (target_fn)get(patchable, &context);
    printf("TARGET mode=%s pointer=%p native_ec=%u bytes=", argv[2], (void *)target,
           (unsigned)is_ec((ULONG_PTR)target));
    for (int i = 0; i < 16; ++i) printf("%02x", ((unsigned char *)target)[i]);
    puts("");
    uint64_t before = target(context, 1, 2.0, 3, 4.0, 5, 6);
    printf("BEFORE result=%llu expected=21\n", (unsigned long long)before);
    if (before != 21) return 5;
    bom_slots slots;
    target_fn native = target;
    if (bridge) {
        if (!is_ec((ULONG_PTR)target) || !bom_find_slots((void *)target, &slots)) {
            puts("BRIDGE_NO_NATIVE_VTABLE"); return 9;
        }
        target = (target_fn)bom_x64_entry((void *)native);
        if (!target || is_ec((ULONG_PTR)target)) { puts("BRIDGE_NOT_X64"); return 10; }
        printf("BRIDGE native=%p x64=%p slots=%u\n", (void *)native, (void *)target, slots.count);
        if (target(context, 1, 2.0, 3, 4.0, 5, 6) != 21) return 11;
    }
    if (is_ec((ULONG_PTR)target) && strcmp(argv[2], "plain-force")) {
        puts("NATIVE_ENTRY_NOT_X64_HOOKABLE");
        return 0;
    }
    MH_STATUS status = MH_Initialize();
    if (status == MH_OK) status = MH_CreateHook((void *)target, hook, (void **)&original);
    printf("CREATE_HOOK status=%s trampoline=%p\n", MH_StatusToString(status), (void *)original);
    if (status != MH_OK) return 6;
    status = MH_EnableHook((void *)target);
    printf("ENABLE_HOOK status=%s\n", MH_StatusToString(status));
    if (status != MH_OK) return 7;
    if (bridge && !bom_publish_slots(&slots, (void *)native, (void *)target)) return 12;
    uint64_t after = target(context, 1, 2.0, 3, 4.0, 5, 6);
    printf("AFTER result=%llu expected=1021\n", (unsigned long long)after);
    uint64_t native_after = invoke(patchable, 1, 2.0, 3, 4.0, 5, 6);
    printf("NATIVE_CALLER result=%llu expected=1021\n", (unsigned long long)native_after);
    MH_DisableHook((void *)target);
    uint64_t restored = target(context, 1, 2.0, 3, 4.0, 5, 6);
    printf("RESTORED result=%llu expected=21\n", (unsigned long long)restored);
    MH_Uninitialize();
    uint64_t native_restored = invoke(patchable, 1, 2.0, 3, 4.0, 5, 6);
    printf("NATIVE_RESTORED result=%llu expected=21\n", (unsigned long long)native_restored);
    return after == 1021 && native_after == 1021 && restored == 21 && native_restored == 21 ? 0 : 8;
}
