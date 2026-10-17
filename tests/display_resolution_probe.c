#include <windows.h>
#include <stdio.h>
int main(int argc,char **argv)
{
    if(argc>1 && !freopen(argv[1],"w",stdout))return 1;
    printf("%d %d\n",GetSystemMetrics(SM_CXSCREEN),GetSystemMetrics(SM_CYSCREEN));
    return 0;
}
