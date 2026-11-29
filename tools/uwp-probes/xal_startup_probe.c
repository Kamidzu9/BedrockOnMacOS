/* What Windows 10 Edition's Xbox Live library (xsapi.dll) reads as it starts, before Sign In can reach the web
 * account manager: NetworkInformation.GetConnectionProfiles and Windows.System.Power.PowerManager. Prints each
 * call's HRESULT and value; nothing about the player.
 *   x86_64-w64-mingw32-gcc -O1 -o xal_startup_probe.exe tools/uwp-probes/xal_startup_probe.c -lruntimeobject
 * usage: xal_startup_probe.exe */
#include <windows.h>
#include <stdio.h>
#include <roapi.h>
#include <winstring.h>

static const GUID IID_IActivationFactory_p = {0x00000035,0,0,{0xc0,0,0,0,0,0,0,0x46}};
static const GUID IID_INetworkInformationStatics_p = {0x5074f851,0x950d,0x4165,{0x9c,0x15,0x36,0x56,0x19,0x48,0x1e,0xea}};
static const GUID IID_IPowerManagerStatics_p = {0x1394825d,0x62ce,0x4364,{0x98,0xd5,0xaa,0x28,0xc7,0xfb,0xd1,0x5b}};

#define SLOT(o, n) ((*(void ***)(o))[n])
typedef HRESULT (WINAPI *fn_qi)(void *, const GUID *, void **);
typedef HRESULT (WINAPI *fn_ptr)(void *, void **);
typedef HRESULT (WINAPI *fn_u32)(void *, UINT32 *);
typedef HRESULT (WINAPI *fn_i64)(void *, INT64 *);

static void *statics(const WCHAR *name, const GUID *iid)
{
    HSTRING class_name;
    void *factory = NULL, *value = NULL;
    HRESULT hr;

    WindowsCreateString(name, (UINT32)wcslen(name), &class_name);
    hr = RoGetActivationFactory(class_name, &IID_IActivationFactory_p, &factory);
    WindowsDeleteString(class_name);
    printf("%ls factory: %#lx\n", name, hr);
    if (FAILED(hr)) return NULL;
    hr = ((fn_qi)SLOT(factory, 0))(factory, iid, &value);
    printf("%ls statics: %#lx\n", name, hr);
    return SUCCEEDED(hr) ? value : NULL;
}

int main(void)
{
    void *network, *power, *profiles = NULL;
    UINT32 size = 0, value;
    INT64 time;
    HRESULT hr;
    int failures = 0;

    setvbuf(stdout, NULL, _IONBF, 0);
    RoInitialize(RO_INIT_MULTITHREADED);

    if ((network = statics(L"Windows.Networking.Connectivity.NetworkInformation", &IID_INetworkInformationStatics_p)))
    {
        /* INetworkInformationStatics: 6 GetConnectionProfiles; IVectorView: 7 get_Size */
        hr = ((fn_ptr)SLOT(network, 6))(network, &profiles);
        if (SUCCEEDED(hr)) ((fn_u32)SLOT(profiles, 7))(profiles, &size);
        printf("GetConnectionProfiles: %#lx, %u profile(s)\n", hr, size);
        failures += FAILED(hr);
    }
    else failures++;

    if ((power = statics(L"Windows.System.Power.PowerManager", &IID_IPowerManagerStatics_p)))
    {
        static const struct { int slot; const char *name; } reads[] =
            { {6, "EnergySaverStatus"}, {9, "BatteryStatus"}, {12, "PowerSupplyStatus"}, {15, "RemainingChargePercent"} };
        int i;
        for (i = 0; i < 4; i++)
        {
            hr = ((fn_u32)SLOT(power, reads[i].slot))(power, &value);
            printf("%s: %#lx, %u\n", reads[i].name, hr, value);
            failures += FAILED(hr);
        }
        hr = ((fn_i64)SLOT(power, 18))(power, &time);
        printf("RemainingDischargeTime: %#lx, %lld\n", hr, (long long)time);
        failures += FAILED(hr);
    }
    else failures++;

    printf("result: %s\n", failures ? "failed" : "ok");
    return failures != 0;
}
