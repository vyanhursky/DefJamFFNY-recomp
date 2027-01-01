#include "djtt_narration_pcm.h"
#include "djtt_media_hash.h"
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
static unsigned word(const unsigned char *p) { return unsigned(p[0])|(unsigned(p[1])<<8)|(unsigned(p[2])<<16)|(unsigned(p[3])<<24); }
bool djtt_pcm_decode(const unsigned char *p,std::size_t size,DjttNarrationPcm &out)
{
    out=DjttNarrationPcm{};
    if(!p||size<32||size>32u*1024u*1024u||std::memcmp(p,"DJNA1\0\0\0",8))return false;
    unsigned rate=word(p+8),channels=word(p+12),bits=word(p+16),frames=word(p+20),bytes=word(p+24),reserved=word(p+28);
    if(rate!=44100||channels!=2||bits!=16||!frames||frames>44100u*180u||bytes!=frames*4||reserved||size!=32u+bytes)return false;
    out.frames=frames;out.samples.assign(p+32,p+size);return true;
}
bool djtt_pcm_load(const char *card,const char *token,const char *expected,DjttNarrationPcm &out)
{
    out=DjttNarrationPcm{};
    if(!card||!token||std::strlen(card)>2000||std::strlen(token)!=64)return false;
    for(unsigned i=0;i<64;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='a'&&token[i]<='f')))return false;
    std::string path(card);auto slash=path.find_last_of("/\\");
    path=(slash==std::string::npos?std::string():path.substr(0,slash+1))+token+".voice";
    std::ifstream file(path,std::ios::binary|std::ios::ate);if(!file)return false;
    auto length=file.tellg();if(length<32||length>32*1024*1024)return false;
    std::vector<unsigned char> raw(static_cast<std::size_t>(length));file.seekg(0);
    if(!file.read(reinterpret_cast<char *>(raw.data()),static_cast<std::streamsize>(raw.size())))return false;
    char hash[65];djtt_media_sha256(raw.data(),raw.size(),hash);
    if(!expected||std::strlen(expected)!=64||std::strcmp(hash,expected)||!djtt_pcm_decode(raw.data(),raw.size(),out))return false;
    std::memcpy(out.sha256,hash,65);
    std::fprintf(stderr,"[DJTT-MEDIA-BLOB] token=%s kind=voice sha256=%s bytes=%zu; loaded bytes verified\n",token,hash,raw.size());std::fflush(stderr);
    return true;
}
