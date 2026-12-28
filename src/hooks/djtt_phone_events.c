#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#endif
/* DJEV1: bounded ASCII records from the native front-end thread, independent
 * of stderr and its diagnostic limit. The session directory is process-unique. */
#define _POSIX_C_SOURCE 200809L
#include "djtt_phone_events.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#endif

static unsigned sequence;
static int stream_failed;
static char chain[65] =
 "0000000000000000000000000000000000000000000000000000000000000000";

static int append_event(const char *path,const char *row,int length)
{
#ifdef _WIN32
 WCHAR wide[4096];
 if(!MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path,-1,wide,4096))return 0;
 HANDLE file=CreateFileW(wide,FILE_APPEND_DATA|FILE_READ_ATTRIBUTES,FILE_SHARE_READ,NULL,
                         sequence?OPEN_EXISTING:CREATE_NEW,FILE_FLAG_OPEN_REPARSE_POINT,NULL);
 if(file==INVALID_HANDLE_VALUE)return 0;
 BY_HANDLE_FILE_INFORMATION info;
 DWORD written=0;
 int ok=GetFileType(file)==FILE_TYPE_DISK&&GetFileInformationByHandle(file,&info)&&
        !(info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT))&&
        WriteFile(file,row,(DWORD)length,&written,NULL)&&written==(DWORD)length;
 return CloseHandle(file)&&ok;
#else
 int fd=open(path,O_WRONLY|O_APPEND|O_NOFOLLOW|O_CLOEXEC|(sequence?0:(O_CREAT|O_EXCL)),0600);
 if(fd<0)return 0;
 ssize_t written;
 do{written=write(fd,row,(size_t)length);}while(written<0&&errno==EINTR);
 int closed=close(fd);
 return written==length&&!closed;
#endif
}

int djtt_phone_boundary(unsigned *last_sequence, char digest[65])
{
 if(stream_failed||!sequence)return 0;
 *last_sequence=sequence;
 memcpy(digest,chain,65);
 return 1;
}

int djtt_phone_event(const DjttNativeSessionContext *owner, const char *token,
                     const char *kind, unsigned a, unsigned b, const char *hash)
{
 const char *enabled=getenv("RECOMP_DJTT_PHONE_EVENTS");
 if(!enabled||strcmp(enabled,"1"))return 1;
 if(stream_failed)return 0;
 const char *root=getenv("RECOMP_DJTT_SESSION_ROOT"),*process=getenv("RECOMP_DJTT_SESSION_NONCE");
 if(!root||!process||!owner||sequence==100000){stream_failed=1;return 0;}
 char file[4096],row[384];
 int p=snprintf(file,sizeof file,"%s/phone.events",root);
 int n=snprintf(row,sizeof row,"DJEV1 djtt %s %s %u %s %u %u %s %s %u %u %s\n",
                owner->bank,process,owner->serial,owner->nonce,owner->profile,sequence+1,token,kind,a,b,hash?hash:"-");
 if(p<1||(size_t)p>=sizeof file||n<1||(size_t)n>=sizeof row){stream_failed=1;return 0;}
 if(!append_event(file,row,n)){stream_failed=1;return 0;}
 char entry[64+sizeof row];
 memcpy(entry,chain,64);
 memcpy(entry+64,row,(size_t)n);
 djtt_media_sha256(entry,64+(size_t)n,chain);
 ++sequence;
 return 1;
}
