/* Test-only macOS interposer: reproduce the affected numeric hostname without
 * changing the machine's hostname or DNS configuration. */
#include <stddef.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>

static int numeric_gethostname(char *buffer, size_t length)
{
    static const char name[] = "192.168.1.13";
    if (length < sizeof(name)) { errno = ENAMETOOLONG; return -1; }
    memcpy(buffer, name, sizeof(name));
    return 0;
}

__attribute__((used)) static const struct { const void *replacement, *original; }
interpose[] __attribute__((section("__DATA,__interpose"))) = {
    { (const void *)numeric_gethostname, (const void *)gethostname }
};
