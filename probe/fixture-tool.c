// Test only, never packed in the ramdisk.
#include <string.h>
#include <unistd.h>
int main(int argc,char **argv){
    if(argc==4&&!strcmp(argv[1],"subcontext")){
        unsigned char b[10];
        if(read(3,b,10)!=10||b[0]!=18)return 1;
        b[0]=26;
        return write(3,b,10)!=10;
    }
    return argc<2;
}
