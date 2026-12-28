#include "djtt_narration_scene.h"
#include "djtt_media_hash.h"
#include <cstdio>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <string>

namespace {
struct BadScene {};
struct Reader {
    const unsigned char *data;std::size_t size,at=0;
    const unsigned char *take(std::size_t n) {
        if(n>size-at)throw BadScene{};
        const unsigned char *p=data+at;at+=n;return p;
    }
    unsigned word() {
        const unsigned char *p=take(4);
        return unsigned(p[0])|(unsigned(p[1])<<8)|(unsigned(p[2])<<16)|(unsigned(p[3])<<24);
    }
    float scalar() {
        unsigned bits=word();float v;std::memcpy(&v,&bits,4);
        if(!std::isfinite(v))throw BadScene{};return v;
    }
};
void check(bool yes) { if(!yes)throw BadScene{}; }
}

bool djtt_scene_decode(const unsigned char *bytes,std::size_t size,DjttNarrationScene &out)
{
    out=DjttNarrationScene{};
    if(!bytes||size<32||size>16u*1024u*1024u)return false;
    try {
        Reader r{bytes,size};check(!std::memcmp(r.take(8),"DJTN1\0\0\0",8));
        unsigned width=r.word(),height=r.word(),textures=r.word(),frames=r.word();
        DjttNarrationScene scene;scene.duration=r.scalar();unsigned reserved=r.word();
        check(width==480&&height==272&&textures>=1&&textures<=64&&frames>=1&&frames<=4096&&
              scene.duration>=0&&scene.duration<=180&&reserved==0);
        scene.textures.reserve(textures);scene.frames.reserve(frames);
        for(unsigned i=0;i<textures;++i) {
            DjttSceneTexture t;t.width=r.word();t.height=r.word();unsigned length=r.word();
            check(t.width>=1&&t.width<=1024&&t.height>=1&&t.height<=1024&&length==t.width*t.height*4);
            const unsigned char *p=r.take(length);t.pixels.assign(p,p+length);scene.textures.push_back(std::move(t));
        }
        float previous=0;
        for(unsigned i=0;i<frames;++i) {
            DjttSceneFrame frame;frame.time=r.scalar();unsigned count=r.word();
            check(frame.time>=previous&&frame.time<=scene.duration&&(!i?frame.time==0:true)&&count<=64);
            previous=frame.time;frame.quads.reserve(count);
            for(unsigned n=0;n<count;++n) {
                DjttSceneQuad q;q.texture=r.word();q.color=r.word();check(q.texture<textures);
                for(auto &v:q.vertices) {
                    v.x=r.scalar();v.y=r.scalar();v.u=r.scalar();v.v=r.scalar();
                    check(std::fabs(v.x)<=16384&&std::fabs(v.y)<=16384&&v.u>=-.01f&&v.u<=1.01f&&v.v>=-.01f&&v.v<=1.01f);
                }
                frame.quads.push_back(q);
            }
            scene.frames.push_back(std::move(frame));
        }
        check(r.at==r.size&&previous==scene.duration);out=std::move(scene);return true;
    } catch(const BadScene &) { return false; }
}

bool djtt_scene_load(const char *card,const char *token,const char *expected,DjttNarrationScene &out)
{
    out=DjttNarrationScene{};
    if(!card||!token||std::strlen(card)>2000||std::strlen(token)!=64)return false;
    for(unsigned i=0;i<64;++i)if(!((token[i]>='0'&&token[i]<='9')||(token[i]>='a'&&token[i]<='f')))return false;
    std::string path(card);auto slash=path.find_last_of("/\\");
    path=(slash==std::string::npos?std::string():path.substr(0,slash+1))+token+".scene";
    std::ifstream file(path,std::ios::binary|std::ios::ate);if(!file)return false;
    auto length=file.tellg();if(length<32||length>16*1024*1024)return false;
    std::vector<unsigned char> raw(static_cast<std::size_t>(length));file.seekg(0);
    if(!file.read(reinterpret_cast<char *>(raw.data()),static_cast<std::streamsize>(raw.size())))return false;
    char hash[65];djtt_media_sha256(raw.data(),raw.size(),hash);
    if(expected&&*expected&&std::strcmp(expected,hash))return false;
    if(!djtt_scene_decode(raw.data(),raw.size(),out))return false;
    std::fprintf(stderr,"[DJTT-MEDIA-BLOB] token=%s kind=scene sha256=%s bytes=%zu; loaded bytes verified\n",token,hash,raw.size());std::fflush(stderr);
    return true;
}

std::size_t djtt_scene_frame(const DjttNarrationScene &scene,double seconds)
{
    if(scene.frames.empty()||!std::isfinite(seconds)||seconds<=0)return 0;
    auto next=std::upper_bound(scene.frames.begin(),scene.frames.end(),seconds,
        [](double t,const DjttSceneFrame &f){return t<f.time;});
    return next==scene.frames.begin()?0:static_cast<std::size_t>(next-scene.frames.begin()-1);
}
