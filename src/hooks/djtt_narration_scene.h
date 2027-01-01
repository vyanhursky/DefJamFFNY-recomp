#ifndef DJTT_NARRATION_SCENE_H
#define DJTT_NARRATION_SCENE_H
#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

struct DjttSceneTexture { unsigned width=0,height=0;std::vector<unsigned char> pixels; };
struct DjttSceneVertex { float x=0,y=0,u=0,v=0; };
struct DjttSceneQuad { unsigned texture=0,color=0;std::array<DjttSceneVertex,4> vertices; };
struct DjttSceneFrame { float time=0;std::vector<DjttSceneQuad> quads; };
struct DjttNarrationScene {
    float duration=0;
    std::vector<DjttSceneTexture> textures;
    std::vector<DjttSceneFrame> frames;
};
/* Private converted data, never executable code/pointers. Exact EOF and bounded
 * allocation; failed decode clears output. Only480x272 scenes are admitted. */
bool djtt_scene_decode(const unsigned char *bytes,std::size_t size,DjttNarrationScene &out);
bool djtt_scene_load(const char *card,const char *token,const char *expected,DjttNarrationScene &out);
std::size_t djtt_scene_frame(const DjttNarrationScene &scene,double seconds);
#endif
