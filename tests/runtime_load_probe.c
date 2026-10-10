/* Confirm that the copied x64 renderer can load all its native dependencies. */
#include <dlfcn.h>
#include <stdio.h>

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        fprintf(stderr, "Renderer dependency load failed: %s\n", dlerror());
        return 1;
    }
    puts("Relocated x64 renderer dependencies loaded successfully");
    dlclose(library);
    return 0;
}
