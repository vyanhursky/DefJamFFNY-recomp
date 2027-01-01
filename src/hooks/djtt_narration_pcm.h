#ifndef DJTT_NARRATION_PCM_H
#define DJTT_NARRATION_PCM_H
#include <cstddef>
#include <vector>
struct DjttNarrationPcm { unsigned frames=0; char sha256[65]={}; std::vector<unsigned char> samples; };
bool djtt_pcm_decode(const unsigned char *,std::size_t,DjttNarrationPcm &);
bool djtt_pcm_load(const char *card,const char *token,const char *expected,DjttNarrationPcm &);
#endif
