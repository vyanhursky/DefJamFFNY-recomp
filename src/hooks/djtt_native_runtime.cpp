/* Optional game-owned data worker. The original frontend owns input. */
#include "djtt_native_runtime.h"
#include "djtt_venue_runtime.h"
#include "djtt_crib_save_io.h"
#include "djtt_media_hash.h"
#include "pc_ui_model.h"
#include <cstdio>
#include <cstdlib>
#include <cerrno>
#include <chrono>
#include <cstring>
#include <fstream>
#include <filesystem>
#include <map>
#include <string>
#include <vector>
#include <system_error>
#include <thread>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <bcrypt.h>
#include <fcntl.h>
#include <io.h>
#else
#include <fcntl.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <signal.h>
#include <time.h>
extern char **environ;
#endif
namespace {
namespace fs=std::filesystem;
std::string overlay;
fs::path owned_session;
bool unhealthy=false;
std::chrono::steady_clock::time_point next_health_check;
std::map<std::string,std::string> overwritten;
std::vector<std::string> introduced;

struct NativeLog {
 fs::path path;
 unsigned long long start=0;
};

#ifdef _WIN32
struct Handle {
 HANDLE value=nullptr;
 ~Handle(){close();}
 void close(){
  if(value&&value!=INVALID_HANDLE_VALUE)CloseHandle(value);
  value=nullptr;
 }
};

Handle worker,worker_job;
int previous_log_mode=-1;

std::string getenv_utf8(const char *key){
 const auto name=fs::u8path(key).native();
 DWORD size=GetEnvironmentVariableW(name.c_str(),nullptr,0);
 if(!size)return {};
 std::wstring value(size,L'\0');
 DWORD copied=GetEnvironmentVariableW(name.c_str(),value.data(),size);
 if(!copied||copied>=size)return {};
 value.resize(copied);
 return pcui::path_utf8(fs::path(value));
}

bool set_environment(const char *key,const std::string &value){
 const auto name=fs::u8path(key).native();
 const auto wide=fs::u8path(value).native();
 // Native C callbacks use the CRT environment. CreateProcessW reads the OS
 // environment, so publish the original Unicode value there as well.
 if(_putenv_s(key,value.c_str()))return false;
 return SetEnvironmentVariableW(name.c_str(),value.empty()?nullptr:wide.c_str())!=FALSE
        ||(value.empty()&&GetLastError()==ERROR_ENVVAR_NOT_FOUND);
}

bool random_bytes(unsigned char *data,size_t size){
 return BCryptGenRandom(nullptr,data,static_cast<ULONG>(size),BCRYPT_USE_SYSTEM_PREFERRED_RNG)==0;
}

bool native_log(NativeLog &log){
 const auto h=reinterpret_cast<HANDLE>(_get_osfhandle(_fileno(stderr)));
 LARGE_INTEGER size{};
 if(!h||h==INVALID_HANDLE_VALUE||GetFileType(h)!=FILE_TYPE_DISK||!GetFileSizeEx(h,&size))
  return false;
 wchar_t path[32768];
 const DWORD length=GetFinalPathNameByHandleW(h,path,static_cast<DWORD>(std::size(path)),FILE_NAME_NORMALIZED);
 if(!length||length>=std::size(path))return false;
 // Use normal spelling for regular paths, with the extended prefix for long paths.
 const std::wstring resolved(path,length);
 if(length<MAX_PATH&&resolved.compare(0,8,L"\\\\?\\UNC\\")==0)log.path=L"\\\\"+resolved.substr(8);
 else if(length<MAX_PATH&&resolved.compare(0,4,L"\\\\?\\")==0)log.path=resolved.substr(4);
 else log.path=resolved;
 log.start=static_cast<unsigned long long>(size.QuadPart);
 return true;
}

std::wstring quote_argument(const std::wstring &argument){
 std::wstring quoted=L"\"";
 size_t backslashes=0;
 for(wchar_t c:argument){
  if(c==L'\\'){++backslashes;continue;}
  quoted.append(backslashes*(c==L'"'?2:1),L'\\');
  backslashes=0;
  if(c==L'"')quoted+=L'\\';
  quoted+=c;
 }
 quoted.append(backslashes*2,L'\\');
 return quoted+L'"';
}

bool spawn_worker(std::vector<std::string> &arguments,const fs::path &session){
 SECURITY_ATTRIBUTES inheritable{sizeof(SECURITY_ATTRIBUTES),nullptr,TRUE};
 Handle log{CreateFileW((session/"worker.log").c_str(),GENERIC_WRITE,FILE_SHARE_READ,
                        &inheritable,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr)};
 Handle input{CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,
                          &inheritable,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr)};
 if(log.value==INVALID_HANDLE_VALUE||input.value==INVALID_HANDLE_VALUE)return false;

 std::wstring command;
 for(const auto &value:arguments){
  if(!command.empty())command+=L' ';
  command+=quote_argument(fs::u8path(value).native());
 }
 const auto program=fs::u8path(arguments.front());
 Handle job{CreateJobObjectW(nullptr,nullptr)};
 JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
 limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
 if(!job.value||!SetInformationJobObject(job.value,JobObjectExtendedLimitInformation,&limits,sizeof limits))
  return false;

 HANDLE inherited[]={input.value,log.value};
 SIZE_T size=0;
 InitializeProcThreadAttributeList(nullptr,2,0,&size);
 if(!size)return false;
 std::vector<unsigned char> storage(size);
 STARTUPINFOEXW startup{};
 startup.StartupInfo.cb=sizeof startup;
 startup.StartupInfo.dwFlags=STARTF_USESTDHANDLES;
 startup.StartupInfo.hStdInput=input.value;
 startup.StartupInfo.hStdOutput=log.value;
 startup.StartupInfo.hStdError=log.value;
 startup.lpAttributeList=reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
 if(!InitializeProcThreadAttributeList(startup.lpAttributeList,2,0,&size))return false;
 PROCESS_INFORMATION process{};
 // Assign the job at creation, so even an abrupt host exit cannot orphan the child.
 const bool started=UpdateProcThreadAttribute(startup.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
                                              inherited,sizeof inherited,nullptr,nullptr)&&
   UpdateProcThreadAttribute(startup.lpAttributeList,0,PROC_THREAD_ATTRIBUTE_JOB_LIST,
                             &job.value,sizeof job.value,nullptr,nullptr)&&
   CreateProcessW(program.c_str(),command.data(),nullptr,nullptr,TRUE,
                  CREATE_NO_WINDOW|EXTENDED_STARTUPINFO_PRESENT,nullptr,nullptr,&startup.StartupInfo,&process);
 const DWORD error=GetLastError();
 DeleteProcThreadAttributeList(startup.lpAttributeList);
 if(!started){
  fprintf(stderr,"[DJTT-OWNED-RUNTIME] source-service CreateProcess Windows error=%lu\n",error);
  return false;
 }
 CloseHandle(process.hThread);
 worker.value=process.hProcess;
 worker_job.value=job.value;
 job.value=nullptr;
 return true;
}

void stop_worker(){
 // The handle belongs to a private job created for the trusted worker.
 worker_job.close();
 if(worker.value)WaitForSingleObject(worker.value,5000);
 worker.close();
}

bool worker_running(){
 return worker.value&&WaitForSingleObject(worker.value,0)==WAIT_TIMEOUT;
}

#else
pid_t worker=-1;

std::string getenv_utf8(const char *key){
 if(const char *value=getenv(key))return value;
 return {};
}

bool set_environment(const char *key,const std::string &value){
 return (value.empty()?unsetenv(key):setenv(key,value.c_str(),1))==0;
}

bool random_bytes(unsigned char *data,size_t size){
 FILE *random=fopen("/dev/urandom","rb");
 if(!random)return false;
 const size_t got=fread(data,1,size,random);
 fclose(random);
 return got==size;
}

bool native_log(NativeLog &log){
 char path[4096]={0};
 struct stat st;
 if(fstat(STDERR_FILENO,&st)||!S_ISREG(st.st_mode))return false;
#ifdef __APPLE__
 if(fcntl(STDERR_FILENO,F_GETPATH,path))return false;
#else
 ssize_t length=readlink("/proc/self/fd/2",path,sizeof(path)-1);
 if(length<=0)return false;
 path[length]=0;
#endif
 log.path=path;
 log.start=static_cast<unsigned long long>(st.st_size);
 return true;
}

bool spawn_worker(std::vector<std::string> &arguments,const fs::path &session){
 std::vector<char*>argv;
 for(auto &value:arguments)argv.push_back(value.data());
 argv.push_back(nullptr);
 posix_spawn_file_actions_t actions;
 int result=posix_spawn_file_actions_init(&actions);
 if(result)return false;
 const auto worker_log=session/"worker.log";
 result=posix_spawn_file_actions_addopen(&actions,STDOUT_FILENO,worker_log.c_str(),
                                         O_WRONLY|O_CREAT|O_EXCL,0600);
 if(!result)result=posix_spawn_file_actions_adddup2(&actions,STDOUT_FILENO,STDERR_FILENO);
 if(!result)result=posix_spawn(&worker,argv[0],&actions,nullptr,argv.data(),environ);
 posix_spawn_file_actions_destroy(&actions);
 if(result)worker=-1;
 return !result;
}

void stop_worker(){
 if(worker<=0)return;
 // Only this process's own child; never kill a game or a foreign worker.
 int status=0;
 pid_t result;
 do {result=waitpid(worker,&status,WNOHANG);} while(result<0&&errno==EINTR);
 if(result==0){
  kill(worker,SIGTERM);
  for(unsigned i=0;i<20&&result==0;++i){
   std::this_thread::sleep_for(std::chrono::milliseconds(25));
   do {result=waitpid(worker,&status,WNOHANG);} while(result<0&&errno==EINTR);
  }
  if(result==0){
   kill(worker,SIGKILL);
   while(waitpid(worker,&status,0)<0&&errno==EINTR){}
  }
 }
 worker=-1;
}

bool worker_running(){
 if(worker<=0)return false;
 int status=0;
 const pid_t result=waitpid(worker,&status,WNOHANG);
 if(result==worker||(result<0&&errno==ECHILD))worker=-1;
 return result==0||(result<0&&errno==EINTR);
}
#endif

void environment(const char *key,const std::string &value){
 if(!overwritten.count(key)&&std::find(introduced.begin(),introduced.end(),key)==introduced.end()){
  const auto old=getenv_utf8(key);
  if(old.empty())introduced.emplace_back(key);else overwritten.emplace(key,old);
 }
 if(!set_environment(key,value))throw std::runtime_error("environment");
}

void restore_environment(){
 for(const auto &v:overwritten)set_environment(v.first.c_str(),v.second);
 for(const auto &key:introduced)set_environment(key.c_str(),{});
 overwritten.clear();
 introduced.clear();
}
bool hex(const std::string&s,size_t n){return s.size()==n&&s.find_first_not_of("0123456789abcdef")==std::string::npos;}
std::string bytes(const fs::path &p,size_t limit){
 std::error_code ec;if(!fs::is_regular_file(p,ec)||fs::file_size(p,ec)>limit||ec)return {};
 std::ifstream f(p,std::ios::binary);std::string out((std::istreambuf_iterator<char>(f)),{});return f.bad()?std::string():out;
}
bool configuration(const fs::path&p,std::map<std::string,std::string>&v){
 std::string raw=bytes(p,16384);if(raw.empty()||raw.back()!='\n'||raw.find_first_of("\r\0",0,2)!=std::string::npos)return false;
 size_t at=0;while(at<raw.size()){
  size_t end=raw.find('\n',at),split=raw.find('=',at);if(split>=end||split==at)return false;
  std::string key=raw.substr(at,split-at),value=raw.substr(split+1,end-split-1);if(value.empty()||!v.emplace(key,value).second)return false;at=end+1;
 }
 const char*keys[]={"schema","python","worker","config","overlay","bank","screens_sha256"};
 const auto pack=v.find("venue_pack_sha256");
 const auto phone=v.find("phone_movie");
 if(v.size()!=7u+(pack!=v.end())+(phone!=v.end())||(pack!=v.end()&&!hex(pack->second,64))||
    (phone!=v.end()&&phone->second!="djttMail"))return false;
 for(const char*k:keys)if(!v.count(k))return false;
 if(v["schema"]!="djtt-owned-native-runtime-1"||!hex(v["bank"],16)||!hex(v["screens_sha256"],64))return false;
 for(const char*k:{"python","worker","config","overlay"})if(!fs::u8path(v[k]).is_absolute())return false;
 return true;
}
int refused(const char*why){
#ifdef _WIN32
 if(previous_log_mode!=-1){
  fflush(stderr);
  _setmode(_fileno(stderr),previous_log_mode);
  previous_log_mode=-1;
 }
#endif
 restore_environment();
 fprintf(stderr,"[DJTT-OWNED-RUNTIME] REFUSED reason=%s; original saves untouched\n",why);
 fflush(stderr);
 return -1;
}
}
extern "C" const char*djtt_native_runtime_game_directory(const char*original){return overlay.empty()?original:overlay.c_str();}
extern "C" int djtt_native_runtime_uses_frontend_log(void){return !owned_session.empty();}
extern "C" int djtt_native_runtime_healthy(void){
 if(owned_session.empty())return 1; // stock and explicit legacy QA
 if(unhealthy)return 0;
 const auto now=std::chrono::steady_clock::now();
 if(now<next_health_check)return 1;
 next_health_check=now+std::chrono::milliseconds(250);
 std::error_code ec;
 const bool failed=fs::exists(owned_session/"failed.json",ec);
 if(!worker_running()||failed||ec){
  unhealthy=true;
  fprintf(stderr,"[DJTT-OWNED-RUNTIME] FAILED source worker unavailable; save not acknowledged; keep bank for repair and restart\n");
  fflush(stderr);
  return 0;
 }
 return 1;
}
extern "C" int djtt_native_runtime_start(void){
 if(!owned_session.empty())return djtt_native_runtime_healthy()?1:-1;
 if(getenv_utf8("RECOMP_DJTT_RUNTIME_DISABLE")=="1")return 0;
 const auto data=getenv_utf8("DEFJAM_DATA"),override_path=getenv_utf8("RECOMP_DJTT_RUNTIME_CONFIG");
 if(data.empty()&&override_path.empty())return 0;
 const fs::path ini=override_path.empty()?fs::u8path(data)/"campaigns"/"djtt"/"runtime.ini":fs::u8path(override_path);
 std::error_code ec;if(!fs::exists(ini,ec)&&!ec)return 0;
 std::map<std::string,std::string>config;
 if(ec||data.empty()||!configuration(ini,config))return refused("installed-config");
 if(!djtt_crib_save_io_supported())return refused("checked-native-profile-close-unavailable");
 try{
  fs::path root=fs::canonical(fs::u8path(data))/"campaigns"/"djtt";
  // An installed selector can only name the interpreter and worker explicitly
  // authorized by the host's private-development launch environment.
  const auto trusted_python=getenv_utf8("RECOMP_DJTT_TRUSTED_PYTHON"),
             trusted_worker=getenv_utf8("RECOMP_DJTT_TRUSTED_WORKER");
  if(trusted_python.empty()||trusted_worker.empty()||config["python"]!=trusted_python||config["worker"]!=trusted_worker)
   return refused("private-runtime-not-authorized");
  const auto cfg=fs::u8path(config["config"]),mounted=fs::u8path(config["overlay"]);
  const auto generation=cfg.parent_path();
  if(fs::canonical(root)!=root||fs::canonical(cfg)!=cfg||fs::canonical(mounted)!=mounted||
     cfg.filename()!="runtime.json"||mounted!=generation/"extracted"||
     generation.parent_path()!=root/"versions"||!hex(pcui::path_utf8(generation.filename()),32))
   return refused("installed-generation-owner");
  if(fs::canonical(ini.parent_path())!=root)return refused("installed-config-owner");
  const fs::path screen=fs::u8path(config["overlay"])/"screens"/"screens.viv";
  std::string raw=bytes(screen,256*1024*1024);char hash[65];djtt_media_sha256(raw.data(),raw.size(),hash);
  if(raw.empty()||config["screens_sha256"]!=hash)return refused("installed-native-menu-archive");
  const auto venue_pack=config.find("venue_pack_sha256");
  if(venue_pack!=config.end()&&!djtt_venue_installed_pack_valid(config["overlay"].c_str(),venue_pack->second.c_str()))
   return refused("installed-physical-venue-pack");
  if(!fs::is_regular_file(fs::u8path(config["python"]))||!fs::is_regular_file(fs::u8path(config["worker"]))||!fs::is_regular_file(fs::u8path(config["config"])))return refused("installed-source-service");
  // Follow the caller's actual log. Never redirect a harness or parent pipe.
  if(fflush(stderr))return refused("native-log-flush");
  NativeLog log;
  if(!native_log(log))return refused("native-log-must-be-regular-file");
#ifdef _WIN32
  // The log carries exact LF-delimited evidence shared by several readers.
  // Change only translation on the original stream, keeping its file and offset.
  previous_log_mode=_setmode(_fileno(stderr),_O_BINARY);
  if(previous_log_mode==-1)return refused("native-log-binary-mode");
#endif
  unsigned char random[32];
  if(!random_bytes(random,sizeof random))return refused("session-nonce");
  char nonce[65];for(unsigned i=0;i<32;++i)snprintf(nonce+i*2,3,"%02x",random[i]);
  fs::path runtime=root/"runtime";
  fs::create_directory(runtime);
  if(fs::canonical(runtime)!=runtime)return refused("session-root-owner");
  fs::path session=runtime/nonce;
  if(!fs::create_directory(session))return refused("session-private-directory");
#ifndef _WIN32
  if(chmod(session.c_str(),0700))return refused("session-private-directory");
#endif
  auto env=environment;
  env("RECOMP_DJTT_RUNTIME_SCREEN_HASH",config["screens_sha256"]);env("RECOMP_DJTT_SESSION_ROOT",pcui::path_utf8(session));env("RECOMP_DJTT_SESSION_BANK",config["bank"]);env("RECOMP_DJTT_SESSION_NONCE",nonce);
  if(const auto phone=config.find("phone_movie");phone!=config.end())env("RECOMP_DJTT_NATIVE_PHONE_MOVIE",phone->second);
  for(const char*k:{"RECOMP_DJTT_NATIVE_CAMPAIGN_PICKER","RECOMP_DJTT_NATIVE_PICKER_ACK","RECOMP_DJTT_NATIVE_NEW_GAME_GATE","RECOMP_DJTT_NATIVE_NEW_GAME_SETUP","RECOMP_DJTT_OWNED_INITIAL_SAVE","RECOMP_DJTT_OWNED_CRIB_SAVE","RECOMP_DJTT_PHONE_EVENTS","RECOMP_DJTT_FULL_TUTORIAL","RECOMP_DJTT_NARRATION_AUDIO"})env(k,"1");
  env("RECOMP_DJTT_NATIVE_BANK_PROBE",config["bank"]);env("RECOMP_DJTT_STORY_PREVIEW",pcui::path_utf8(session/"card.txt"));env("RECOMP_DJTT_SCENE_ACK_DIR",pcui::path_utf8(session/"acks"));env("RECOMP_DJTT_UI_INPUT_DIR",pcui::path_utf8(session/"input"));env("RECOMP_DJTT_UI_STYLE","takeover");
  if(getenv_utf8("RECOMP_DJTT_DEVELOPMENT_COMBAT")=="1"){
   fs::create_directory(session/"matches");
   env("RECOMP_DJTT_SESSION_COMBAT",nonce);
   if(venue_pack!=config.end()){
    env("RECOMP_DJTT_OWNED_VENUE_ROOT",config["overlay"]);
    env("RECOMP_DJTT_OWNED_VENUE_PACK",venue_pack->second);
   }
   if(getenv_utf8("RECOMP_DJTT_DEVELOPMENT_COMPOUND")=="1"){
    env("RECOMP_DJTT_SESSION_COMPOUND",nonce);
    env("RECOMP_DJTT_NATIVE_AUTOMATIC",pcui::path_utf8(session/"round.txt"));
   }
   for(const char *key:{"RECOMP_DJTT_CAMPAIGN_V2","RECOMP_DJTT_CAMPAIGN_LIMBS",
       "RECOMP_DJTT_FULL_CAMPAIGN","RECOMP_DJTT_CAMPAIGN_PROTOTYPE",
       "RECOMP_DJTT_OWNED_CAP_INIT","RECOMP_DJTT_OWNED_CAP_PREFIGHT",
       "RECOMP_DJTT_NATIVE_CONTROLLER_RETURN","RECOMP_DJTT_OWNED_WALLET",
       "RECOMP_DJTT_OWNED_RETURN","RECOMP_DJTT_NATIVE_RESULT_CLEANUP",
       "RECOMP_DJTT_NATIVE_PROFILE_RESULT_ISOLATION"})env(key,"1");
   if(getenv_utf8("RECOMP_DJTT_DEVELOPMENT_GYM")=="1"){
    const auto shop_trace=session/"shops";
    fs::create_directory(shop_trace);
    env("RECOMP_DJTT_NATIVE_SHOP_TRACE",pcui::path_utf8(shop_trace));
    env("RECOMP_DJTT_NATIVE_SHOP_PROBE","1");
    env("RECOMP_TEST_OBSERVATIONS","1");
   }
   env("RECOMP_DJTT_CAMPAIGN_CAPTURE_DIR",pcui::path_utf8(session/"matches"));
   env("RECOMP_DJTT_NATIVE_LAUNCH",pcui::path_utf8(session/"launch.txt"));
   env("RECOMP_DJTT_NATIVE_RETURN",pcui::path_utf8(session/"return.txt"));
   env("RECOMP_DJTT_NATIVE_HUB_NEXT",pcui::path_utf8(session/"next-capsule.txt"));
  }
#ifdef _WIN32
  const auto parent=GetCurrentProcessId();
#else
  const auto parent=getpid();
#endif
  std::vector<std::string> arguments={trusted_python,"-B","-E","-s",trusted_worker,
     "--config",config["config"],"--root",pcui::path_utf8(session),"--nonce",nonce,
     "--log",pcui::path_utf8(log.path),"--log-start",std::to_string(log.start),
     "--parent",std::to_string(parent)};
  if(!spawn_worker(arguments,session))return refused("source-service-spawn");
  if(atexit(stop_worker)){stop_worker();return refused("source-service-cleanup");}
  const std::string ready="DJRD1\n"+config["bank"]+"\n"+nonce+"\n";
  for(unsigned i=0;i<600;++i){
   if(!worker_running()){stop_worker();return refused("source-service-exited-before-ready");}
   if(bytes(session/"ready.txt",256)==ready){
    overlay=config["overlay"];
    owned_session=session;
    overwritten.clear();
    introduced.clear();
    fprintf(stderr,"[DJTT-OWNED-RUNTIME] READY bank=%s root=%s; native player input, no menu driver\n",
            config["bank"].c_str(),pcui::path_utf8(session).c_str());
    fflush(stderr);
    return 1;
   }
   if(fs::exists(session/"failed.json")){stop_worker();return refused("source-service-initialization");}
   std::this_thread::sleep_for(std::chrono::milliseconds(100));
  }
  stop_worker();return refused("source-service-ready-timeout");
 }catch(const std::exception&e){stop_worker();fprintf(stderr,"[DJTT-OWNED-RUNTIME] %s\n",e.what());return refused("source-service-filesystem");}
}
