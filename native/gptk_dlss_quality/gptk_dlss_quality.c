/*
 * GPTK DLSS quality: chooses the DLSS mode Apple's DLSS-to-MetalFX bridge renders at.
 *
 * GPTK runs DLSS through Apple's nvngx-on-metalfx, which sizes each mode itself (DLSSOptimalSettingsCallback) and has
 * no setting for it, and Minecraft's ray tracing always asks for Quality. Blockintosh injects this DLL into the game
 * (launcher_gptk_dlss.py) before NGX starts. It never touches Apple's signed DLL on disk: it follows the game's own
 * GetProcAddress lookups of the bridge's parameter functions and, on each parameter object they return, replaces the
 * PerfQualityValue the game sets with BOM_GPTK_DLSS_QUALITY's mode. That one value is what both the render size
 * (the optimal-settings callback) and the DLSS feature the game then creates read.
 *
 * NVSDK_NGX_Parameter's vtable is NGX's ABI (MSVC order, overloads reversed): slot 3 Set(int), 4 Set(unsigned).
 * A vtable that can be made writable is patched in place (GPTK 4's lives in the bridge's .data); otherwise, as for
 * GPTK 3's D3DMetal-owned objects, the object is given a copy of its vtable with those two slots replaced.
 *
 * BOM_GPTK_DLSS_QUALITY: ultra_performance, performance, balanced or quality. Unset or unknown: does nothing.
 * BOM_GPTK_DLSS_QUALITY_LOG: optional file to append what it did to.
 */
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

typedef struct Parameter { void **vtable; } Parameter;
typedef void (*SetInt)(Parameter *, const char *, int);
typedef void (*SetUInt)(Parameter *, const char *, unsigned int);
typedef unsigned int (*GetParameters)(Parameter **);
typedef FARPROC (WINAPI *GetProcAddressFn)(HMODULE, LPCSTR);

#define SLOT_SET_INT 3
#define SLOT_SET_UINT 4
#define VTABLE_SLOTS 17 /* Set x8, Get x8, Reset */
#define MAX_TABLES 16

static int forced = -1;
static const char *forced_name = "";
static CRITICAL_SECTION lock;
static GetProcAddressFn real_get_proc_address;
/* origin: the bridge's vtable; seen: the vtable objects carry after wrapping (origin itself, or a private copy) */
static struct { void **origin; void **seen; SetInt set_int; SetUInt set_uint; } tables[MAX_TABLES];
static int table_count;
static GetParameters real_get_parameters[3]; /* D3D12 GetParameters, AllocateParameters, GetCapabilityParameters */

static void log_line(const char *format, ...)
{
    char path[MAX_PATH], line[512];
    if (!GetEnvironmentVariableA("BOM_GPTK_DLSS_QUALITY_LOG", path, sizeof(path))) return;
    va_list args;
    va_start(args, format);
    vsnprintf(line, sizeof(line), format, args);
    va_end(args);
    FILE *file = fopen(path, "a");
    if (file) {
        fprintf(file, "%s\n", line);
        fclose(file);
    }
}

static int find_table(void **vtable)
{
    for (int i = 0; i < table_count; i++)
        if (tables[i].seen == vtable) return i;
    return -1;
}

static int forced_value(const char *name, int value)
{
    if (forced >= 0 && name && !strcmp(name, "PerfQualityValue") && value != forced) {
        log_line("PerfQualityValue %d -> %d (%s)", value, forced, forced_name);
        return forced;
    }
    return value;
}

static void hook_set_int(Parameter *parameter, const char *name, int value)
{
    EnterCriticalSection(&lock);
    int index = find_table(parameter->vtable);
    SetInt original = index >= 0 ? tables[index].set_int : NULL;
    LeaveCriticalSection(&lock);
    if (original) original(parameter, name, forced_value(name, value));
}

static void hook_set_uint(Parameter *parameter, const char *name, unsigned int value)
{
    EnterCriticalSection(&lock);
    int index = find_table(parameter->vtable);
    SetUInt original = index >= 0 ? tables[index].set_uint : NULL;
    LeaveCriticalSection(&lock);
    if (original) original(parameter, name, (unsigned int)forced_value(name, (int)value));
}

static void wrap(Parameter *parameter)
{
    if (!parameter || !parameter->vtable) return;
    EnterCriticalSection(&lock);
    void **vtable = parameter->vtable;
    if (find_table(vtable) >= 0) goto done; /* already wrapped */
    for (int i = 0; i < table_count; i++)
        if (tables[i].origin == vtable) { /* another object of a copied vtable */
            parameter->vtable = tables[i].seen;
            goto done;
        }
    if (table_count >= MAX_TABLES) goto done;
    SetInt set_int = (SetInt)vtable[SLOT_SET_INT];
    SetUInt set_uint = (SetUInt)vtable[SLOT_SET_UINT];
    void **seen = vtable;
    DWORD old;
    if (VirtualProtect(&vtable[SLOT_SET_INT], 2 * sizeof(void *), PAGE_READWRITE, &old)) {
        vtable[SLOT_SET_INT] = (void *)hook_set_int;
        vtable[SLOT_SET_UINT] = (void *)hook_set_uint;
        VirtualProtect(&vtable[SLOT_SET_INT], 2 * sizeof(void *), old, &old);
        log_line("patched parameter vtable %p in place", (void *)vtable);
    } else {
        /* Not ours to make writable: objects get a private copy, kept for the process's life. */
        seen = HeapAlloc(GetProcessHeap(), 0, VTABLE_SLOTS * sizeof(void *));
        if (!seen) goto done;
        memcpy(seen, vtable, VTABLE_SLOTS * sizeof(void *));
        seen[SLOT_SET_INT] = (void *)hook_set_int;
        seen[SLOT_SET_UINT] = (void *)hook_set_uint;
        parameter->vtable = seen;
        log_line("parameter vtable %p is read-only: objects use a copy", (void *)vtable);
    }
    tables[table_count].origin = vtable;
    tables[table_count].seen = seen;
    tables[table_count].set_int = set_int;
    tables[table_count].set_uint = set_uint;
    table_count++;
done:
    LeaveCriticalSection(&lock);
}

static unsigned int call(int which, Parameter **out)
{
    unsigned int result = real_get_parameters[which] ? real_get_parameters[which](out) : 0xBAD00000u;
    if (out) wrap(*out);
    return result;
}

static unsigned int hook_get_parameters(Parameter **out) { return call(0, out); }
static unsigned int hook_allocate_parameters(Parameter **out) { return call(1, out); }
static unsigned int hook_get_capability_parameters(Parameter **out) { return call(2, out); }

static const struct { const char *name; void *hook; } exports[] = {
    {"NVSDK_NGX_D3D12_GetParameters", (void *)hook_get_parameters},
    {"NVSDK_NGX_D3D12_AllocateParameters", (void *)hook_allocate_parameters},
    {"NVSDK_NGX_D3D12_GetCapabilityParameters", (void *)hook_get_capability_parameters},
};

static FARPROC WINAPI hook_get_proc_address(HMODULE module, LPCSTR name)
{
    FARPROC result = real_get_proc_address(module, name);
    if (!result || !HIWORD((ULONG_PTR)name)) return result;
    for (int i = 0; i < 3; i++) {
        if (!strcmp(name, exports[i].name)) {
            real_get_parameters[i] = (GetParameters)(void (*)(void))result;
            log_line("following %s", name);
            return (FARPROC)exports[i].hook;
        }
    }
    return result;
}

/* Point every GetProcAddress import of one module at the hook. */
static int patch_imports(HMODULE module, FARPROC targets[2])
{
    BYTE *base = (BYTE *)module;
    IMAGE_DOS_HEADER *dos = (IMAGE_DOS_HEADER *)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return 0;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(base + dos->e_lfanew);
    IMAGE_DATA_DIRECTORY directory = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!directory.VirtualAddress) return 0;
    int patched = 0;
    for (IMAGE_IMPORT_DESCRIPTOR *import = (IMAGE_IMPORT_DESCRIPTOR *)(base + directory.VirtualAddress);
            import->Name; import++) {
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(base + (import->OriginalFirstThunk ? import->OriginalFirstThunk
                                                                                          : import->FirstThunk));
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(base + import->FirstThunk);
        for (; slots->u1.Function; names++, slots++) {
            int match = (FARPROC)slots->u1.Function == targets[0] || (targets[1] && (FARPROC)slots->u1.Function == targets[1]);
            if (!match && import->OriginalFirstThunk && !IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) {
                IMAGE_IMPORT_BY_NAME *by_name = (IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData);
                match = !strcmp((const char *)by_name->Name, "GetProcAddress");
            }
            if (!match) continue;
            DWORD old;
            if (VirtualProtect(&slots->u1.Function, sizeof(void *), PAGE_READWRITE, &old)) {
                slots->u1.Function = (ULONG_PTR)hook_get_proc_address;
                VirtualProtect(&slots->u1.Function, sizeof(void *), old, &old);
                patched++;
            }
        }
    }
    return patched;
}

static void start(void)
{
    char value[64];
    if (!GetEnvironmentVariableA("BOM_GPTK_DLSS_QUALITY", value, sizeof(value))) return;
    static const struct { const char *name; int mode; } modes[] = {
        /* NVSDK_NGX_PerfQuality_Value: MaxPerf 0, Balanced 1, MaxQuality 2, UltraPerformance 3 */
        {"performance", 0}, {"balanced", 1}, {"quality", 2}, {"ultra_performance", 3},
    };
    for (unsigned int i = 0; i < sizeof(modes) / sizeof(modes[0]); i++)
        if (!strcmp(value, modes[i].name)) {
            forced = modes[i].mode;
            forced_name = modes[i].name;
        }
    if (forced < 0) {
        log_line("unknown BOM_GPTK_DLSS_QUALITY %s; left as the game asks", value);
        return;
    }
    HMODULE kernel32 = GetModuleHandleA("kernel32.dll"), kernelbase = GetModuleHandleA("kernelbase.dll");
    FARPROC targets[2] = {GetProcAddress(kernel32, "GetProcAddress"),
                          kernelbase ? GetProcAddress(kernelbase, "GetProcAddress") : NULL};
    real_get_proc_address = (GetProcAddressFn)(void (*)(void))targets[0];
    int patched = patch_imports(GetModuleHandleA(NULL), targets);
    log_line("quality %s (mode %d); GetProcAddress imports followed: %d", forced_name, forced, patched);
    if (GetModuleHandleA("nvngx.dll") || GetModuleHandleA("_nvngx.dll"))
        log_line("NGX was already loaded before this DLL: its earlier lookups keep the game's mode");
}

BOOL WINAPI DllMain(HINSTANCE instance, DWORD reason, LPVOID reserved)
{
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(instance);
        InitializeCriticalSection(&lock);
        start();
    }
    return TRUE;
}
