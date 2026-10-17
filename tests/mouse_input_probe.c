/* Live-input diagnostic: logs counts/deltas only; no keystrokes or player data. */
#define UNICODE
#define COBJMACROS
#include <windows.h>
#include <objbase.h>
#include <stdio.h>
#include <stdint.h>
static unsigned moves, clicks, keys;
static HWND window;
static IUnknown *inputs[3];
static const GUID ids[3] = {
 {0x11be2a7e,0x4254,0x445a,{0x9c,0x09,0xff,0xc4,0x0f,0x00,0x69,0x18}},
 {0x40ffb7e4,0x6150,0x407a,{0xb4,0x39,0x13,0x2b,0xad,0xc0,0x8d,0x2d}},
 {0xbbaa66d2,0x837a,0x40f7,{0xa3,0x03,0x91,0x7d,0x50,0x09,0x55,0xf4}}};
static LRESULT CALLBACK proc(HWND hwnd,UINT msg,WPARAM w,LPARAM l)
{
 if(msg==WM_MOUSEMOVE)++moves;
 if(msg==WM_LBUTTONDOWN || msg==WM_RBUTTONDOWN)++clicks;
 if(msg==WM_KEYDOWN){++keys;if(w==VK_ESCAPE)DestroyWindow(hwnd);}
 if(msg==WM_DESTROY){PostQuitMessage(0);return 0;}
 if(msg==WM_PAINT){PAINTSTRUCT ps;HDC dc=BeginPaint(hwnd,&ps);
  const char *text="Move and click inside this window. Press Escape to close.\nDiagnostic only: no game, accounts or saves are opened.";
  RECT rect={16,16,670,140};DrawTextA(dc,text,-1,&rect,DT_LEFT|DT_WORDBREAK);EndPaint(hwnd,&ps);return 0;}
 return DefWindowProcW(hwnd,msg,w,l);
}
int main(int argc,char **argv)
{
 if(argc>1 && !freopen(argv[1],"w",stdout))return 2;
 setvbuf(stdout,NULL,_IONBF,0);
 CoInitializeEx(NULL,COINIT_MULTITHREADED);
 HMODULE dll=LoadLibraryW(L"GameInput.dll");
 WCHAR path[32768];if(dll){GetModuleFileNameW(dll,path,32768);printf("GAMEINPUT module=%ls\n",path);}
 HRESULT(WINAPI *create)(IUnknown**)=(void*)GetProcAddress(dll,"GameInputCreate");
 IUnknown *input=NULL;HRESULT hr=create?create(&input):E_FAIL;printf("CREATE hr=%08lx\n",hr);if(!input)return 3;
 for(unsigned v=0;v<3;v++)printf("INTERFACE v=%u hr=%08lx\n",v,IUnknown_QueryInterface(input,&ids[v],(void**)&inputs[v]));
 WNDCLASSW wc={0};wc.lpfnWndProc=proc;wc.hInstance=GetModuleHandleW(NULL);wc.lpszClassName=L"BlockintoshLiveMouseProbe";wc.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);wc.hCursor=LoadCursorW(NULL,IDC_ARROW);
 RegisterClassW(&wc);window=CreateWindowW(wc.lpszClassName,L"Blockintosh mouse diagnostic - move/click here",WS_OVERLAPPEDWINDOW,100,100,700,260,NULL,NULL,wc.hInstance,NULL);
 if(!window){printf("WINDOW_ERROR %lu\n",GetLastError());return 4;}
 if(argc>3)SetWindowTextA(window,argv[3]);
 ShowWindow(window,SW_SHOWNORMAL);SetForegroundWindow(window);
 unsigned duration=argc>2?atoi(argv[2]):180;DWORD start=GetTickCount(),last=0;
 for(;;){MSG msg;while(PeekMessageW(&msg,NULL,0,0,PM_REMOVE)){if(msg.message==WM_QUIT)goto done;TranslateMessage(&msg);DispatchMessageW(&msg);}
  DWORD elapsed=GetTickCount()-start;if(elapsed>duration*1000)break;
  if(elapsed-last>=500){last=elapsed;POINT p={0};GetCursorPos(&p);DWORD pid=0;GetWindowThreadProcessId(GetForegroundWindow(),&pid);
   printf("WINDOW t=%lu foreground=%d visible=%d moves=%u clicks=%u keys=%u cursor=%ld,%ld\n",elapsed,pid==GetCurrentProcessId(),IsWindowVisible(window),moves,clicks,keys,p.x,p.y);
   for(unsigned v=0;v<3;v++)if(inputs[v]){
    HRESULT(WINAPI *read)(void*,UINT,void*,IUnknown**)=(void*)(*(void***)inputs[v])[4];IUnknown *reading=NULL;hr=read(inputs[v],0x20,NULL,&reading);
    uint8_t state[128]={0};BOOL valid=FALSE;
    if(reading){BOOL(WINAPI *mouse)(void*,void*)=(void*)(*(void***)reading)[v?14:16];valid=mouse(reading,state);IUnknown_Release(reading);}
    printf("MOUSE v=%u hr=%08lx valid=%d buttons=%u x=%lld y=%lld absolute=%lld,%lld\n",v,hr,valid,*(unsigned*)state,*(long long*)(state+8),*(long long*)(state+16),*(long long*)(state+24),*(long long*)(state+32));
   }
  }
  Sleep(10);
 }
 DestroyWindow(window);
done:
 for(unsigned v=0;v<3;v++)if(inputs[v])IUnknown_Release(inputs[v]);
 IUnknown_Release(input);printf("END moves=%u clicks=%u keys=%u\n",moves,clicks,keys);return 0;
}
