#ifndef DJTT_ATOMIC_OUTPUT_H
#define DJTT_ATOMIC_OUTPUT_H
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include <stdint.h>
#ifdef _WIN32
#include <windows.h>
#include <fcntl.h>
#include <io.h>
#include <share.h>
#include <sys/stat.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif

static inline uint64_t djtt_pending_clock_ms(void)
{
#ifdef _WIN32
 return GetTickCount64();
#else
 struct timespec now;
 if(clock_gettime(CLOCK_MONOTONIC,&now))return 0;
 return (uint64_t)now.tv_sec*1000u+(uint64_t)now.tv_nsec/1000000u;
#endif
}

/* Single-writer immutable commit: no visible final name until complete and
 * flushed. Readers use the last receipt as the visibility barrier for its
 * preceding artifacts. Linux/macOS use a same-directory no-replace hard link;
 * Windows MoveFileEx without REPLACE_EXISTING has the same admission rule. */
static inline int djtt_atomic_output(const char *path,const void *bytes,size_t size)
{
 char directory[4096],temp[4096];
 size_t length=strlen(path);
 if(length>=sizeof directory)return 0;
 memcpy(directory,path,length+1);
 char *slash=strrchr(directory,'/');
#ifdef _WIN32
 char *backslash=strrchr(directory,'\\');
 if(backslash&&(!slash||backslash>slash))slash=backslash;
#endif
 if(!slash||slash==directory)return 0;
 *slash=0;
 FILE *f=NULL;
#ifdef _WIN32
 static volatile LONG sequence;
 int n=snprintf(temp,sizeof temp,"%s\\.djtt-write-%lu-%llu-%lu.tmp",directory,(unsigned long)GetCurrentProcessId(),
                (unsigned long long)djtt_pending_clock_ms(),(unsigned long)InterlockedIncrement(&sequence));
 WCHAR temp_wide[4096],path_wide[4096];
 if(n<1||(size_t)n>=sizeof temp||
    !MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,temp,-1,temp_wide,4096)||
    !MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path,-1,path_wide,4096))return 0;
 int fd;
 if(_wsopen_s(&fd,temp_wide,_O_WRONLY|_O_CREAT|_O_EXCL|_O_BINARY|_O_NOINHERIT,
             _SH_DENYRW,_S_IREAD|_S_IWRITE))return 0;
 f=_fdopen(fd,"wb");
 if(!f)_close(fd);
#else
 int n=snprintf(temp,sizeof temp,"%s/.djtt-write-XXXXXX",directory);
 if(n<1||(size_t)n>=sizeof temp)return 0;
 int fd=mkstemp(temp);
 if(fd<0)return 0;
 f=fdopen(fd,"wb");
 if(!f)close(fd);
#endif
 int ok=f&&fwrite(bytes,1,size,f)==size&&!fflush(f);
 if(ok){
#ifdef _WIN32
  ok=!_commit(_fileno(f));
#else
  ok=!fsync(fileno(f));
#endif
 }
 if(f&&fclose(f))ok=0;
#ifdef _WIN32
 if(ok)ok=MoveFileExW(temp_wide,path_wide,MOVEFILE_WRITE_THROUGH)!=0;
 if(!ok)DeleteFileW(temp_wide);
#else
 if(ok){
  ok=!link(temp,path);
  if(ok){
   int dir=open(directory,O_RDONLY|O_DIRECTORY|O_CLOEXEC);
   ok=dir>=0;
   if(dir>=0){if(fsync(dir))ok=0;close(dir);}
  }
 }
 remove(temp);
#endif
 return ok;
}

#endif
