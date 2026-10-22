/* Isolated loopback backpressure: exercise the captured WS2_sendto wait path. */
#include <winsock2.h>
#include <windows.h>
#include <stdio.h>
static SOCKET listener;
static char payload[4*1024*1024];
static DWORD WINAPI receive_later(void *unused) {
    SOCKET peer;char buffer[65536];int n,total=0,capacity=16384;(void)unused;
    peer=accept(listener,NULL,NULL);if(peer==INVALID_SOCKET)return 2;
    setsockopt(peer,SOL_SOCKET,SO_RCVBUF,(char*)&capacity,sizeof(capacity));
    Sleep(8000);capacity=1024*1024;
    setsockopt(peer,SOL_SOCKET,SO_RCVBUF,(char*)&capacity,sizeof(capacity));
    while((n=recv(peer,buffer,sizeof(buffer),0))>0)total+=n;
    closesocket(peer);return total==sizeof(payload)?0:3;
}
int main(void) {
    WSADATA data;struct sockaddr_in addr={0};int len=sizeof(addr),capacity=4096,sent=0,n;SOCKET client;HANDLE reader;DWORD status;
    HRESULT (WINAPI *name)(HANDLE,PCWSTR)=(void*)GetProcAddress(GetModuleHandleW(L"kernel32.dll"),"SetThreadDescription");
    if(name)name(GetCurrentThread(),L"MINECRAFT MAIN THREAD");
    if(WSAStartup(MAKEWORD(2,2),&data))return 2;
    listener=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);addr.sin_family=AF_INET;addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    if(bind(listener,(void*)&addr,sizeof(addr)) || listen(listener,1) || getsockname(listener,(void*)&addr,&len))return 3;
    reader=CreateThread(NULL,0,receive_later,NULL,0,NULL);client=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
    setsockopt(client,SOL_SOCKET,SO_SNDBUF,(char*)&capacity,sizeof(capacity));
    if(connect(client,(void*)&addr,sizeof(addr)))return 4;
    printf("AFD_PROBE_BEGIN thread=%lu\n",GetCurrentThreadId());fflush(stdout);
    while(sent<sizeof(payload)){n=send(client,payload+sent,sizeof(payload)-sent,0);if(n<=0)return 5;sent+=n;}
    shutdown(client,SD_SEND);closesocket(client);
    if(WaitForSingleObject(reader,60000)!=WAIT_OBJECT_0)return 6;
    GetExitCodeThread(reader,&status);CloseHandle(reader);closesocket(listener);WSACleanup();
    Sleep(2000);printf("AFD_PROBE_END bytes=%d reader=%lu\n",sent,status);return status;
}
