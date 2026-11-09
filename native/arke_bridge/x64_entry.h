/* Process-local x64 entries for ARM64EC COM vtables. No renderer text is patched.
 * Kept in a header so the diagnostic fixture uses the shipped implementation.
 */
#ifndef BOM_ARKE_X64_ENTRY_H
#define BOM_ARKE_X64_ENTRY_H
#include <windows.h>
#include <stdint.h>
#include <string.h>

static void *bom_x64_entry(void *native) {
    /* A generous, hookable prefix; indirect tail jump preserves all arguments,
     * including floating-point registers, stack arguments and the return PC.
     * FEX performs the same EC entry transition as an x64 virtual call.
     */
    unsigned char *entry = (unsigned char *)VirtualAlloc(NULL, 4096,
        MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    DWORD previous;
    if (!entry) return NULL;
    memset(entry, 0x90, 32);
    memcpy(entry + 32, "\xff\x25\x00\x00\x00\x00", 6);
    memcpy(entry + 38, &native, sizeof(native));
    if (!VirtualProtect(entry, 4096, PAGE_EXECUTE_READ, &previous) ||
        !FlushInstructionCache(GetCurrentProcess(), entry, 46)) {
        VirtualFree(entry, 0, MEM_RELEASE);
        return NULL;
    }
    return entry;
}

/* Only exact aligned pointers in the target module's read-only data are
 * eligible. This includes shared COM vtables, not instructions, IATs or heap
 * objects. The publisher uses atomic pointer writes after the hook is ready.
 */
typedef struct { void **slots[256]; unsigned count; } bom_slots;

static int bom_find_slots(void *target, bom_slots *out) {
    MEMORY_BASIC_INFORMATION memory;
    out->count = 0;
    if (!VirtualQuery(target, &memory, sizeof(memory)) || memory.Type != MEM_IMAGE)
        return 0;
    unsigned char *base = (unsigned char *)memory.AllocationBase;
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew > 0x100000)
        return 0;
    IMAGE_NT_HEADERS64 *nt = (IMAGE_NT_HEADERS64 *)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        return 0;
    IMAGE_SECTION_HEADER *section = IMAGE_FIRST_SECTION(nt);
    for (unsigned i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        DWORD flags = section[i].Characteristics;
        SIZE_T start = section[i].VirtualAddress, size = section[i].Misc.VirtualSize;
        if (!(flags & IMAGE_SCN_CNT_INITIALIZED_DATA) || !(flags & IMAGE_SCN_MEM_READ) ||
            (flags & (IMAGE_SCN_MEM_WRITE | IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_DISCARDABLE)) ||
            start >= nt->OptionalHeader.SizeOfImage || size > nt->OptionalHeader.SizeOfImage - start)
            continue;
        for (SIZE_T offset = (start + 7) & ~(SIZE_T)7; offset + sizeof(void *) <= start + size; offset += sizeof(void *)) {
            void **slot = (void **)(base + offset);
            if (*slot != target) continue;
            if (out->count == sizeof(out->slots) / sizeof(out->slots[0])) return 0;
            out->slots[out->count++] = slot;
        }
    }
    return out->count != 0;
}

static int bom_publish_slots(const bom_slots *slots, void *target, void *entry) {
    for (unsigned i = 0; i < slots->count; ++i) {
        DWORD previous, ignored;
        void **slot = slots->slots[i];
        if (!VirtualProtect(slot, sizeof(void *), PAGE_READWRITE, &previous)) return 0;
        void *found = InterlockedCompareExchangePointer((void *volatile *)slot, entry, target);
        BOOL restored = VirtualProtect(slot, sizeof(void *), previous, &ignored);
        if (found != target || !restored) return 0;
    }
    return 1;
}
#endif
