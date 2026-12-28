#include "djtt_story_preview.h"
#include "djtt_dialogue_scroll.h"
#include "djtt_media_hash.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include <math.h>

static int choice_header(char *bytes,size_t length,size_t *start,DjttStoryPreview *parsed,unsigned limit)
{
    unsigned count=0,maximum=0;size_t at=*start;
    if(at+4>length||bytes[at]<'1'||bytes[at]>(char)('0'+limit)||bytes[at+1]!=' '||
       bytes[at+2]<'0'||bytes[at+2]>(char)('0'+limit)||bytes[at+3]!='\n')return 0;
    count=(unsigned)(bytes[at]-'0');maximum=(unsigned)(bytes[at+2]-'0');
    if(maximum>count)return 0;
    at+=4;
    for(unsigned i=0;i<count;++i) {
        char *end=memchr(bytes+at,'\n',length-at);
        if(!end)return 0;
        size_t n=(size_t)(end-(bytes+at));
        if(!n||n>=sizeof parsed->selection_labels[i])return 0;
        memcpy(parsed->selection_labels[i],bytes+at,n);at+=n+1;
    }
    parsed->selection_count=(int)count;parsed->selection_maximum=(int)maximum;
    *start=at;return 1;
}

static int picture_dimension(const char *bytes,size_t length,size_t *at,char delimiter,int *out)
{
    unsigned value=0,n=0;
    if(*at>=length||bytes[*at]=='0')return 0;
    while(*at<length&&bytes[*at]>='0'&&bytes[*at]<='9') {
        if(++n>4)return 0;
        value=value*10+(unsigned)(bytes[(*at)++]-'0');
    }
    if(!n||value>1024||*at>=length||bytes[(*at)++]!=delimiter)return 0;
    *out=(int)value;return 1;
}

static int fighter_header(char *bytes,size_t length,size_t *start,DjttStoryPreview *parsed)
{
    int count=0;
    if(!picture_dimension(bytes,length,start,'\n',&count)||count>(parsed->source_map>=2?32:16))return 0;
    size_t at=*start;
    for(int i=0;i<count;++i) {
        char *end=memchr(bytes+at,'\n',length-at);if(!end)return 0;
        size_t n=(size_t)(end-(bytes+at));
        if(!n||n>=sizeof parsed->fighter_labels[i])return 0;
        memcpy(parsed->fighter_labels[i],bytes+at,n);at+=n+1;
    }
    parsed->fighter_count=count;*start=at;return 1;
}

static int media_digest(const char *bytes,size_t length,size_t *at,char out[65],char separator)
{
    if(*at+65>length)return 0;
    for(unsigned i=0;i<64;++i) {
        char c=bytes[*at+i];if(!((c>='0'&&c<='9')||(c>='a'&&c<='f')))return 0;out[i]=c;
    }
    if(bytes[*at+64]!=separator)return 0;*at+=65;return 1;
}

static int phone_number(const char *bytes,size_t length,size_t *at,char separator,unsigned maximum,int *out)
{
    unsigned value=0,count=0;
    while(*at<length&&bytes[*at]>='0'&&bytes[*at]<='9') {
        if(++count>3)return 0;
        value=value*10+(unsigned)(bytes[(*at)++]-'0');
    }
    if(!count||value>maximum||*at>=length||bytes[(*at)++]!=separator)return 0;
    *out=(int)value;return 1;
}

static int phone_line(const char *bytes,size_t length,size_t *at,char out[64],int empty)
{
    const char *end=memchr(bytes+*at,'\n',length-*at);if(!end)return 0;
    size_t n=(size_t)(end-(bytes+*at));if(n>=64||(!n&&!empty))return 0;
    memcpy(out,bytes+*at,n);*at+=n+1;return 1;
}

static int phone_rows(const char *bytes,size_t length,size_t *at,DjttStoryPreview *out)
{
    if(!phone_number(bytes,length,at,' ',171,&out->phone_messages)||
       !phone_number(bytes,length,at,' ',171,&out->phone_position)||
       !phone_number(bytes,length,at,'\n',1,&out->phone_portrait)||
       out->phone_position>out->phone_messages||
       (out->source_phone==1&&(out->phone_position||out->phone_portrait))||
       (out->source_phone==2&&out->phone_position<1))return 0;
    for(int i=0;i<out->fighter_count;++i) {
        if(*at+2>length||bytes[*at+1]!='\n')return 0;
        char flag=bytes[*at];*at+=2;
        if(flag!='n'&&flag!='u'&&flag!='r')return 0;
        out->phone_read[i]=flag=='n'?-1:flag=='u'?0:1;
        if(!phone_line(bytes,length,at,out->phone_left[i],0)||!phone_line(bytes,length,at,out->phone_right[i],1))return 0;
    }
    return 1;
}

static int map_number(const char *bytes,size_t length,size_t *at,char separator,unsigned maximum,int *out)
{
    unsigned value=0,count=0;
    while(*at<length&&bytes[*at]>='0'&&bytes[*at]<='9') {
        if(++count>4)return 0;
        value=value*10+(unsigned)(bytes[(*at)++]-'0');
    }
    if(!count||value>maximum||*at>=length||bytes[(*at)++]!=separator)return 0;
    *out=(int)value;return 1;
}

static int map_rows(const char *bytes,size_t length,size_t *at,DjttStoryPreview *out)
{
    if(out->source_map>=2) {
        if(!phone_number(bytes,length,at,' ',31,&out->map_initial)||out->map_initial>=out->fighter_count)return 0;
        for(int a=0;a<5;++a)if(!phone_number(bytes,length,at,a==4?'\n':' ',31,&out->map_area_shops[a])||out->map_area_shops[a]>=out->fighter_count)return 0;
    }
    for(int i=0;i<out->fighter_count;++i) {
        if(!map_number(bytes,length,at,' ',out->source_map>=2?4:3,&out->map_kind[i])||
           !map_number(bytes,length,at,' ',1024,&out->map_x[i])||
           !map_number(bytes,length,at,'\n',1024,&out->map_y[i])||
           !phone_line(bytes,length,at,out->map_borough[i],0))return 0;
        int place=out->map_kind[i]==0||(out->source_map>=2&&out->map_kind[i]==4);
        if(!place&&(out->map_x[i]||out->map_y[i]||strcmp(out->map_borough[i]," ")))return 0;
        if(out->source_map>=2) {
            if(!phone_number(bytes,length,at,' ',5,&out->map_area[i])||(place?out->map_area[i]>=5:out->map_area[i]!=5))return 0;
            for(int d=0;d<4;++d)if(!phone_number(bytes,length,at,d==3?'\n':' ',(unsigned)out->fighter_count,&out->map_links[i][d])||(!place&&out->map_links[i][d]))return 0;
        }
    }
    if(out->source_map>=2) {
        int places=0;
        for(int i=0;i<out->fighter_count;++i) {
            if(out->map_kind[i]==0||out->map_kind[i]==4)++places;
            for(int d=0;d<4;++d) {
                int target=out->map_links[i][d]-1;
                if(target>=0&&((out->map_kind[target]!=0&&out->map_kind[target]!=4)||out->map_area[target]!=out->map_area[i]))return 0;
            }
        }
        if(places) {
            for(int a=0;a<5;++a) { int row=out->map_area_shops[a];if(out->map_kind[row]!=4||out->map_area[row]!=a)return 0; }
            if(out->map_kind[out->map_initial]!=4)return 0;
        } else {if(out->map_initial!=0)return 0;for(int a=0;a<5;++a)if(out->map_area_shops[a]!=0)return 0;}
    }
    return 1;
}

int djtt_story_preview_load(const char *path, DjttStoryPreview *out)
{
    char bytes[4600];
    DjttStoryPreview parsed = {0};
    memset(out, 0, sizeof *out);
    if (!path || !*path) return 0;
    FILE *file = fopen(path, "rb");
    if (!file) return 0;
    size_t length = fread(bytes, 1, sizeof bytes, file);
    int bad = ferror(file) || length == sizeof bytes;
    fclose(file);
    if (bad || length < 10) return 0;
    parsed.compact = !memcmp(bytes, "DJTB1\n", 6);
    parsed.input_guard = !memcmp(bytes, "DJTG1\n", 6);
    int choice = !memcmp(bytes,"DJTC1\n",6)||!memcmp(bytes,"DJTC2\n",6);
    parsed.source_results = !memcmp(bytes,"DJTR1\n",6);
    parsed.source_phone = !memcmp(bytes,"DJTP1\n",6);
    parsed.source_map = !memcmp(bytes,"DJTW3\n",6)?3:!memcmp(bytes,"DJTW2\n",6)?2:!memcmp(bytes,"DJTW1\n",6);
    parsed.source_crib = !memcmp(bytes,"DJTU1\n",6);
    parsed.menu = parsed.source_phone || parsed.source_map || parsed.source_crib || !memcmp(bytes,"DJTM1\n",6);
    int fighter = parsed.menu || !memcmp(bytes,"DJTF1\n",6);
    parsed.narration_voice = !memcmp(bytes,"DJTS4\n",6);
    parsed.portrait = !memcmp(bytes,"DJTS5\n",6);
    parsed.narration_scene = parsed.narration_voice || !memcmp(bytes,"DJTS3\n",6);
    parsed.source_dialogue = !memcmp(bytes,"DJTD3\n",6)?2:!memcmp(bytes,"DJTD2\n",6);
    parsed.dialogue = parsed.source_dialogue || !memcmp(bytes,"DJTD1\n",6);
    int picture = parsed.source_results || parsed.source_dialogue || parsed.source_phone || parsed.source_map || parsed.source_crib || parsed.narration_scene || parsed.portrait || !memcmp(bytes,"DJTS2\n",6);
    parsed.interactive = parsed.dialogue || choice || fighter || picture || !memcmp(bytes,"DJTS1\n",6);
    if (!parsed.compact && !parsed.interactive && !parsed.input_guard && memcmp(bytes, "DJTV1\n", 6)) return 0;
    for (size_t i=6; i<length; ++i)
        if (bytes[i] != '\n' && ((unsigned char)bytes[i] < 32 || (unsigned char)bytes[i] > 126)) return 0;
    size_t start=6;
    if (parsed.interactive) {
        if(length<72 || bytes[70]!='\n')return 0;
        for(unsigned i=0;i<64;++i)
            if(!((bytes[6+i]>='0'&&bytes[6+i]<='9')||(bytes[6+i]>='a'&&bytes[6+i]<='f')))return 0;
        memcpy(parsed.page_token,bytes+6,64);start=71;
    }
    if(parsed.dialogue&&!parsed.source_dialogue) {
        if(start+4>length||bytes[start]<'0'||bytes[start]>'1'||bytes[start+1]!=' '||
           bytes[start+2]<'0'||bytes[start+2]>'1'||bytes[start+3]!='\n')return 0;
        parsed.dialogue_side=bytes[start]-'0';picture=parsed.portrait=bytes[start+2]-'0';start+=4;
        if(!media_digest(bytes,length,&start,parsed.conversation_token,'\n'))return 0;
    }
    if(parsed.source_dialogue) {
        int lines=0;
        if(!phone_number(bytes,length,&start,' ',1,&parsed.dialogue_side)||
           !phone_number(bytes,length,&start,' ',1,&parsed.dialogue_active_portrait)||
           !phone_number(bytes,length,&start,' ',1,&parsed.dialogue_previous_portrait)||
           !phone_number(bytes,length,&start,'\n',1,&parsed.dialogue_background)||
           !media_digest(bytes,length,&start,parsed.conversation_token,'\n')||
           !phone_number(bytes,length,&start,'\n',8,&lines))return 0;
        size_t used=0;parsed.dialogue_previous=lines>0;
        for(int i=0;i<lines;++i) {
            char line[64]={0};if(!phone_line(bytes,length,&start,line,1)||strlen(line)>39)return 0;
            if(i)parsed.dialogue_previous_body[used++]='\n';
            size_t n=strlen(line);memcpy(parsed.dialogue_previous_body+used,line,n);used+=n;
        }
        if(parsed.dialogue_previous_portrait&&!parsed.dialogue_previous)return 0;
    }
    if(parsed.source_results) {
        if(!phone_number(bytes,length,&start,'\n',8,&parsed.result_count)||parsed.result_count<1)return 0;
        for(int i=0;i<parsed.result_count;++i) {
            char value[64]={0};
            if(!phone_line(bytes,length,&start,parsed.result_labels[i],0)||
               !phone_line(bytes,length,&start,value,0)||strlen(value)>=32)return 0;
            memcpy(parsed.result_values[i],value,strlen(value));
        }
    }
    if(parsed.source_phone) {
        if(start+2>length||bytes[start]<'1'||bytes[start]>'2'||bytes[start+1]!='\n')return 0;
        parsed.source_phone=bytes[start]-'0';start+=2;
    }
    if(fighter && !fighter_header(bytes,length,&start,&parsed))return 0;
    if(parsed.source_phone && !phone_rows(bytes,length,&start,&parsed))return 0;
    if(parsed.source_map && !map_rows(bytes,length,&start,&parsed))return 0;
    if(parsed.source_crib) {
        if(parsed.fighter_count>6)return 0;
        for(int i=0;i<parsed.fighter_count;++i)
            if(!phone_number(bytes,length,&start,'\n',3,&parsed.crib_icon[i]))return 0;
    }
    if(choice && !choice_header(bytes,length,&start,&parsed,!memcmp(bytes,"DJTC2\n",6)?9:8))return 0;
    if(picture && (!picture_dimension(bytes,length,&start,' ',&parsed.picture_width)||
                   !picture_dimension(bytes,length,&start,'\n',&parsed.picture_height)))return 0;
    if(picture&&start+7<=length&&!memcmp(bytes+start,"SHA256 ",7)) {
        start+=7;
        if(!media_digest(bytes,length,&start,parsed.media_sha256,parsed.narration_voice?' ':'\n'))return 0;
        if(parsed.narration_voice&&!media_digest(bytes,length,&start,parsed.voice_sha256,'\n'))return 0;
    }
    if(parsed.source_phone&&(!parsed.media_sha256[0]||parsed.picture_width!=512||parsed.picture_height!=512))return 0;
    if(parsed.source_map&&(!parsed.media_sha256[0]||parsed.picture_width!=1024||parsed.picture_height!=1024))return 0;
    if(parsed.source_crib&&(!parsed.media_sha256[0]||parsed.picture_width!=512||parsed.picture_height!=512))return 0;
    if(parsed.narration_voice&&!parsed.voice_sha256[0])return 0;
    if(parsed.portrait&&(parsed.picture_width!=128||parsed.picture_height!=135))return 0;
    if(parsed.narration_scene&&(parsed.picture_width!=480||parsed.picture_height!=272))return 0;
    if(start+9<=length&&!memcmp(bytes+start,"TYPEFACE ",9)) {
        if(!parsed.source_phone&&!parsed.source_map&&!parsed.source_crib&&!parsed.source_results&&!parsed.dialogue)return 0;
        start+=9;if(!media_digest(bytes,length,&start,parsed.typeface_sha256,'\n'))return 0;
    }
    if(parsed.source_map==3&&!parsed.typeface_sha256[0])return 0;
    if(parsed.source_dialogue&&(!parsed.typeface_sha256[0]||!parsed.media_sha256[0]||parsed.picture_width!=512||parsed.picture_height!=512))return 0;
    if(parsed.source_results&&(!parsed.typeface_sha256[0]||!parsed.media_sha256[0]||parsed.picture_width!=512||parsed.picture_height!=512))return 0;
    char *title = bytes+start, *subtitle = memchr(title, '\n', length-start);
    if (!subtitle) return 0;
    size_t titles = (size_t)(subtitle-title);
    ++subtitle;
    char *body = memchr(subtitle, '\n', length-(size_t)(subtitle-bytes));
    if (!body) return 0;
    size_t subtitles = (size_t)(body-subtitle);
    ++body;
    size_t bodies = length-(size_t)(body-bytes);
    if (!titles || titles >= sizeof parsed.title || !subtitles || subtitles >= sizeof parsed.subtitle ||
        !bodies || bodies >= sizeof parsed.body) return 0;
    memcpy(parsed.title, title, titles);
    memcpy(parsed.subtitle, subtitle, subtitles);
    memcpy(parsed.body, body, bodies);
    if(parsed.source_dialogue==2&&(!djtt_dialogue_lines(parsed.body)||
       (parsed.dialogue_previous&&(!djtt_dialogue_lines(parsed.dialogue_previous_body)||djtt_dialogue_lines(parsed.dialogue_previous_body)>5))))return 0;
    *out = parsed;
    return 1;
}

int djtt_story_preview_confirm(const DjttStoryPreview *page,const char *directory)
{
    if(!page||!page->interactive||page->selection_count||page->fighter_count||!directory||!*directory||page->page_token[64])return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    char path[2048];int n=snprintf(path,sizeof path,"%s/%s.ack",directory,page->page_token);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *file=fopen(path,"wbx");if(!file)return 0;
    int ok=fprintf(file,"DJTA1\n%s\n",page->page_token)==71;
    if(fclose(file))ok=0;
    return ok;
}

int djtt_story_preview_choose(const DjttStoryPreview *page,const char *directory,unsigned mask)
{
    if(!page||!page->interactive||page->fighter_count||page->selection_count<1||page->selection_count>9||
       page->selection_maximum<0||page->selection_maximum>page->selection_count||
       mask>=(1u<<page->selection_count)||!directory||!*directory||page->page_token[64])return 0;
    unsigned count=0;for(unsigned bits=mask;bits;bits>>=1)count+=bits&1;
    if(count>(unsigned)page->selection_maximum)return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    char path[2048];int n=snprintf(path,sizeof path,"%s/%s.ack",directory,page->page_token);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *file=fopen(path,"wbx");if(!file)return 0;
    int ok=fprintf(file,"DJTA2\n%s\n%u\n",page->page_token,mask)>0;
    if(fclose(file))ok=0;
    return ok;
}

int djtt_story_preview_pick(const DjttStoryPreview *page,const char *directory,unsigned row)
{
    if(!page||!page->interactive||page->selection_count||page->fighter_count<1||page->fighter_count>(page->source_map>=2?32:16)||
       row>=(unsigned)page->fighter_count||!directory||!*directory||page->page_token[64])return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    char path[2048];int n=snprintf(path,sizeof path,"%s/%s.ack",directory,page->page_token);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *file=fopen(path,"wbx");if(!file)return 0;
    int ok=fprintf(file,page->menu ? "DJTA4\n%s\n%u\n" : "DJTA3\n%s\n%u\n",page->page_token,row)>0;
    if(fclose(file))ok=0;return ok;
}

int djtt_story_preview_input_requested(const DjttStoryPreview *page,const char *directory)
{
    if(!page||!page->interactive||!directory||!*directory||page->page_token[64])return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    char path[2048];int n=snprintf(path,sizeof path,"%s/%s.press",directory,page->page_token);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *file=fopen(path,"rb");if(!file)return 0;
    char request[72];size_t length=fread(request,1,sizeof request,file);int bad=ferror(file);fclose(file);
    return !bad&&length==71&&!memcmp(request,"DJTI1\n",6)&&
        !memcmp(request+6,page->page_token,64)&&request[70]=='\n';
}

int djtt_story_preview_navigation_requested(const DjttStoryPreview *page,const char *directory,unsigned sequence)
{
    if(!page||!page->interactive||!directory||!*directory||sequence<1||sequence>64||page->page_token[64])return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    char path[2048],raw[128],expected[128];int n=snprintf(path,sizeof path,"%s/%s-%04u.key",directory,page->page_token,sequence);
    if(n<0||(size_t)n>=sizeof path)return 0;
    FILE *file=fopen(path,"rb");if(!file)return 0;
    size_t length=fread(raw,1,sizeof raw,file);int bad=ferror(file)||length==sizeof raw;fclose(file);if(bad)return 0;
    const char *names[]={"Down","Up","Left","Right","PreviousArea","NextArea","Back"};
    for(int key=1;key<=7;++key) {
        n=snprintf(expected,sizeof expected,"DJTI2\n%s\n%u\n%s\n",page->page_token,sequence,names[key-1]);
        if(n>0&&(size_t)n==length&&!memcmp(raw,expected,length))return key;
    }
    return 0;
}

int djtt_story_preview_read_picture(const char *card,const DjttStoryPreview *page,void *pixels,size_t capacity)
{
    if(!card||!page||!page->interactive||page->narration_scene||!pixels||page->picture_width<1||page->picture_width>1024||
       page->picture_height<1||page->picture_height>1024||page->page_token[64])return 0;
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    size_t size=(size_t)page->picture_width*(size_t)page->picture_height*4;
    if(capacity<size)return 0;
    memset(pixels,0,size);
    const char *slash=strrchr(card,'/'),*back=strrchr(card,'\\');
    if(back&&(!slash||back>slash))slash=back;
    size_t prefix=slash?(size_t)(slash-card)+1:0;
    char path[2048];if(prefix+64+5>=sizeof path)return 0;
    memcpy(path,card,prefix);memcpy(path+prefix,page->page_token,64);memcpy(path+prefix+64,".rgba",6);
    FILE *file=fopen(path,"rb");if(!file)return 0;
    size_t length=fread(pixels,1,size,file);int extra=fgetc(file);int bad=ferror(file);fclose(file);
    if(length!=size||extra!=EOF||bad) { memset(pixels,0,size);return 0; }
    char hash[65];djtt_media_sha256(pixels,size,hash);
    if(page->media_sha256[0]&&strcmp(hash,page->media_sha256)) { memset(pixels,0,size);return 0; }
    fprintf(stderr,"[DJTT-MEDIA-BLOB] token=%s kind=rgba sha256=%s bytes=%zu; loaded bytes verified\n",page->page_token,hash,size);fflush(stderr);
    return 1;
}

static uint32_t typeface_word(const unsigned char *bytes)
{
    return (uint32_t)bytes[0]|(uint32_t)bytes[1]<<8|(uint32_t)bytes[2]<<16|(uint32_t)bytes[3]<<24;
}
static float typeface_float(const unsigned char *bytes)
{
    uint32_t word=typeface_word(bytes);float out;memcpy(&out,&word,4);return out;
}
int djtt_story_preview_read_typeface(const char *card,const DjttStoryPreview *page,
    DjttTypeface *out,void *pixels,size_t capacity)
{
    const size_t metadata=24+2*(4+128*20),pixel_size=512*256*4,total=metadata+pixel_size;
    if(!out)return 0;memset(out,0,sizeof *out);
    if(!card||!page||!page->interactive||!page->typeface_sha256[0]||!pixels||capacity<pixel_size||page->page_token[64])return 0;
    memset(pixels,0,pixel_size);
    for(unsigned i=0;i<64;++i)
        if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
    const char *slash=strrchr(card,'/'),*back=strrchr(card,'\\');if(back&&(!slash||back>slash))slash=back;
    size_t prefix=slash?(size_t)(slash-card)+1:0;char path[2048];if(prefix+64+10>=sizeof path)return 0;
    memcpy(path,card,prefix);memcpy(path+prefix,page->page_token,64);memcpy(path+prefix+64,".typeface",10);
    FILE *file=fopen(path,"rb");if(!file)return 0;
    unsigned char *bytes=(unsigned char *)malloc(total);if(!bytes){fclose(file);return 0;}
    size_t length=fread(bytes,1,total,file);int extra=fgetc(file),bad=ferror(file);fclose(file);
    char hash[65];djtt_media_sha256(bytes,length,hash);int ok=length==total&&extra==EOF&&!bad&&!strcmp(hash,page->typeface_sha256)&&
        !memcmp(bytes,"DJTBMF1\0",8)&&typeface_word(bytes+8)==1&&typeface_word(bytes+12)==512&&typeface_word(bytes+16)==256&&typeface_word(bytes+20)==2;
    size_t at=24;
    for(unsigned face=0;ok&&face<2;++face) {
        float height=typeface_float(bytes+at);at+=4;
        if(!isfinite(height)||height<1||height>128){ok=0;break;}out->height[face]=height;
        for(unsigned c=0;ok&&c<128;++c) {
            float *g=out->glyphs[face][c];
            for(unsigned i=0;i<5;++i){g[i]=typeface_float(bytes+at);at+=4;if(!isfinite(g[i]))ok=0;}
            if(g[4]==-1) { if(g[0]||g[1]||g[2]||g[3])ok=0; }
            else if(g[0]<0||g[1]<0||g[0]>=g[2]||g[1]>=g[3]||g[2]>1||g[3]>1||g[4]<=0||g[4]>4)ok=0;
        }
    }
    if(ok) {
        memcpy(pixels,bytes+metadata,pixel_size);
        fprintf(stderr,"[DJTT-MEDIA-BLOB] token=%s kind=typeface sha256=%s bytes=%zu; loaded bytes verified\n",page->page_token,hash,total);fflush(stderr);
    } else memset(out,0,sizeof *out);
    free(bytes);return ok;
}

/* Canonical research Space input for visible crew selection; no ACK writes. */
int djtt_story_preview_toggle_requested(const DjttStoryPreview *page,const char *directory)
{
 if(!page||!directory||!*directory||!page->interactive||page->selection_count<1||page->selection_count>9||
    page->selection_maximum<1||page->selection_maximum>page->selection_count||page->fighter_count||page->menu||page->page_token[64])return 0;
 for(unsigned i=0;i<64;++i)if(!((page->page_token[i]>='0'&&page->page_token[i]<='9')||(page->page_token[i]>='a'&&page->page_token[i]<='f')))return 0;
 char path[2048],raw[128],expected[128];int n=snprintf(path,sizeof path,"%s/%s.toggle",directory,page->page_token);
 if(n<0||(size_t)n>=sizeof path)return 0;
 FILE *file=fopen(path,"rb");if(!file)return 0;
 size_t length=fread(raw,1,sizeof raw,file);int bad=ferror(file)||length==sizeof raw;fclose(file);if(bad)return 0;
 n=snprintf(expected,sizeof expected,"DJTI3\n%s\nToggle\n",page->page_token);
 return n>0&&(size_t)n==length&&!memcmp(raw,expected,length);
}
