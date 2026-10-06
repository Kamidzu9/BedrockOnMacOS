/* Focused native JSON lifecycle probe; synthetic input only. */
#define COBJMACROS
#define INITGUID
#include <stdio.h>
#include "windef.h"
#include "winbase.h"
#include "roapi.h"
#include "winstring.h"
#define WIDL_using_Windows_Data_Json
#include "windows.data.json.h"
static unsigned failures;
#define CHECK(e) do { if (!(e)) { printf("FAIL line %u: %s\n", __LINE__, #e); failures++; } } while(0)
static HSTRING string(const WCHAR *text) {
    HSTRING value=NULL;
    CHECK(WindowsCreateString(text,wcslen(text),&value)==S_OK);
    return value;
}
int main(void) {
    IJsonValueStatics *statics=NULL;
    IJsonValue *value=NULL;
    IJsonObject *object=NULL,*nested=NULL;
    IJsonArray *array=NULL;
    HSTRING name=string(L"Windows.Data.Json.JsonValue");
    HRESULT hr=RoInitialize(RO_INIT_MULTITHREADED);
    CHECK(SUCCEEDED(hr));
    hr=RoGetActivationFactory(name,&IID_IJsonValueStatics,(void**)&statics);
    printf("JSON activation=%08lx\n",hr);WindowsDeleteString(name);
    if(FAILED(hr)||!statics)return 1;
    HSTRING input=string(L"{\"Token\":\"synthetic\",\"expires_in\":3600,\"DisplayClaims\":{\"xui\":[{\"gtg\":\"TestPlayer\"}]}}");
    hr=IJsonValueStatics_Parse(statics,input,&value);
    printf("JSON parse=%08lx\n",hr);WindowsDeleteString(input);
    CHECK(hr==S_OK&&value);
    if(value) {
        hr=IJsonValue_GetObject(value,&object);printf("JSON object=%08lx\n",hr);
        CHECK(hr==S_OK&&object);IJsonValue_Release(value);value=NULL;
    }
    if(object) {
        HSTRING key=string(L"Token"),token=NULL;
        CHECK(IJsonObject_GetNamedString(object,key,&token)==S_OK&&token);
        if(token) { CHECK(!wcscmp(WindowsGetStringRawBuffer(token,NULL),L"synthetic"));WindowsDeleteString(token); }
        WindowsDeleteString(key);key=string(L"expires_in");
        DOUBLE expiry=0;CHECK(IJsonObject_GetNamedNumber(object,key,&expiry)==S_OK&&expiry==3600);WindowsDeleteString(key);
        key=string(L"DisplayClaims");CHECK(IJsonObject_GetNamedObject(object,key,&nested)==S_OK&&nested);WindowsDeleteString(key);
        if(nested) {
            key=string(L"xui");CHECK(IJsonObject_GetNamedArray(nested,key,&array)==S_OK&&array);WindowsDeleteString(key);
            if(array) {
                IJsonObject *user=NULL;CHECK(IJsonArray_GetObjectAt(array,0,&user)==S_OK&&user);
                if(user)IJsonObject_Release(user);IJsonArray_Release(array);
            }
            IJsonObject_Release(nested);
        }
        IJsonObject_Release(object);
    }
    input=string(L"\"a string\"");CHECK(IJsonValueStatics_Parse(statics,input,&value)==S_OK&&value);WindowsDeleteString(input);
    if(value) { object=NULL;CHECK(FAILED(IJsonValue_GetObject(value,&object)));CHECK(!object);IJsonValue_Release(value);value=NULL; }
    input=string(L"{invalid}");CHECK(FAILED(IJsonValueStatics_Parse(statics,input,&value)));WindowsDeleteString(input);
    if(value)IJsonValue_Release(value);
    IJsonValueStatics_Release(statics);RoUninitialize();
    printf("JSON probe failures=%u\n",failures);return failures?1:0;
}
