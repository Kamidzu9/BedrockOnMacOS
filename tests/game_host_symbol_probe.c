/* Compare the host's former/local and Wine-compatible/global symbol scopes.
 * Run each mode in a fresh process; never call an Nt entry point here. */
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    int global = !strcmp(argv[2], "global");
    void *core = dlopen(argv[1], RTLD_NOW | (global ? RTLD_GLOBAL : RTLD_LOCAL));
    if (!core) { fprintf(stderr, "%s\n", dlerror()); return 3; }
    const char *names[] = {"NtCreateThreadEx", "NtCreateEvent", "NtSetEvent", "NtClose"};
    int missing = 0;
    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        int direct = dlsym(core, names[i]) != NULL;
        int visible = dlsym(RTLD_DEFAULT, names[i]) != NULL;
        printf("scope=%s symbol=%s in_core=%d process_visible=%d\n", argv[2], names[i], direct, visible);
        if (!direct || (global && !visible) || (!global && visible)) ++missing;
    }
    return missing ? 1 : 0;
}
