/* Diagnostic fixture: compare ordinary EC entries with x64 hookable entries. */
#include <stdint.h>

#ifdef __arm64ec__
#define HYBRID_PATCHABLE __declspec(hybrid_patchable)
#else
#define HYBRID_PATCHABLE
#endif

class OrdinaryApi {
public:
    virtual __declspec(noinline) uint64_t call(uint64_t a, double b, uint64_t c,
                                               double d, uint64_t e, uint64_t f) {
        return a + (uint64_t)b + c + (uint64_t)d + e + f;
    }
};

class PatchableApi {
public:
    virtual HYBRID_PATCHABLE __declspec(noinline)
    uint64_t call(uint64_t a, double b, uint64_t c,
                  double d, uint64_t e, uint64_t f) {
        return a + (uint64_t)b + c + (uint64_t)d + e + f;
    }
};

extern "C" __declspec(dllexport) void *get_target(int patchable, void **context) {
    static OrdinaryApi ordinary;
    static PatchableApi hybrid;
    *context = patchable ? (void *)&hybrid : (void *)&ordinary;
    return (*(void ***)*context)[0];
}

extern "C" __declspec(dllexport) __declspec(noinline)
uint64_t invoke_target(int patchable, uint64_t a, double b, uint64_t c,
                       double d, uint64_t e, uint64_t f) {
    void *context;
    typedef uint64_t (*function)(void *, uint64_t, double, uint64_t, double, uint64_t, uint64_t);
    function call = (function)get_target(patchable, &context);
    return call(context, a, b, c, d, e, f);
}
