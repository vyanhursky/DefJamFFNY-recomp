// Included after story_picture_update. All font bytes are reconstructed privately
// from the player's own source assets, hashed before upload, retired with UI.
static ImTextureData *g_story_typeface;
static DjttTypeface g_story_typeface_data;
static char g_story_typeface_token[65],g_story_typeface_announced[65];
static void story_typeface_retire()
{
    if(g_story_typeface) {
        g_story_typeface->WantDestroyNextFrame=true;g_story_typeface->UnusedFrames=INT_MAX;
        g_story_typeface->SetStatus(ImTextureStatus_WantDestroy);story_picture_update(g_story_typeface);
        delete g_story_typeface;g_story_typeface=nullptr;g_story_test_ready=false;
    }
    g_story_typeface_token[0]=0;
}
static bool story_typeface_ready()
{
    return !g_story_preview.typeface_sha256[0]||(g_story_typeface&&!strcmp(g_story_typeface_token,g_story_preview.page_token));
}
static void story_typeface_sync(bool active)
{
    if(!active||!g_story_preview.typeface_sha256[0]){story_typeface_retire();return;}
    if(story_typeface_ready())return;
    story_typeface_retire();
    static char attempted[65];static UiTick last;UiTick now=ui_ticks();
    if(!strcmp(attempted,g_story_preview.page_token)&&now-last<1000)return;
    memcpy(attempted,g_story_preview.page_token,sizeof attempted);last=now;
    ImTextureData *texture=new ImTextureData();texture->Create(ImTextureFormat_RGBA32,512,256);
    if(!djtt_story_preview_read_typeface(getenv("RECOMP_DJTT_STORY_PREVIEW"),&g_story_preview,&g_story_typeface_data,
        texture->Pixels,(size_t)texture->GetSizeInBytes())) {
        delete texture;fprintf(stderr,"[DJTT-TYPEFACE-RESOURCE] token=%s action=read-refused\n",attempted);fflush(stderr);return;
    }
    story_picture_update(texture);
    if(texture->Status!=ImTextureStatus_OK||texture->GetTexID()==ImTextureID_Invalid) {
        g_story_typeface=texture;story_typeface_retire();return;
    }
    texture->DestroyPixels();g_story_typeface=texture;memcpy(g_story_typeface_token,attempted,sizeof attempted);
    ++g_story_picture_revision;g_story_test_ready=false;
}
static float story_text_width(const char *text,float height,unsigned face=0)
{
    if(!g_story_typeface||face>1)return ImGui::CalcTextSize(text).x;
    float x=0,max=0;
    for(const unsigned char *p=(const unsigned char *)text;*p;++p) {
        if(*p=='\n'){max=std::max(max,x);x=0;continue;}
        unsigned c=*p<128?*p:'?';float a=g_story_typeface_data.glyphs[face][c][4];
        if(a<0)a=g_story_typeface_data.glyphs[face]['?'][4];x+=std::max(0.f,a)*height;
    }
    return std::max(max,x);
}
static void story_text(ImDrawList *draw,ImVec2 position,float height,ImU32 color,const char *text,
    const ImVec4 *clip=nullptr,unsigned face=0,float line_height=0)
{
    if(!g_story_typeface||face>1) {draw->AddText(ImGui::GetFont(),height,position,color,text,nullptr,0,clip);return;}
    if(clip)draw->PushClipRect(ImVec2(clip->x,clip->y),ImVec2(clip->z,clip->w),true);
    float x=position.x,y=position.y;float h=g_story_typeface_data.height[face];
    for(const unsigned char *p=(const unsigned char *)text;*p;++p) {
        if(*p=='\n'){x=position.x;y+=line_height>0?line_height:height*1.45f;continue;}
        unsigned c=*p<128?*p:'?';const float *g=g_story_typeface_data.glyphs[face][c];
        if(g[4]<0)g=g_story_typeface_data.glyphs[face]['?'];
        if(g[4]<0)continue;
        float w=(g[2]-g[0])*512.f*height/h,gh=(g[3]-g[1])*256.f*height/h;
        draw->AddImage(g_story_typeface->GetTexRef(),ImVec2(x,y),ImVec2(x+w,y+gh),ImVec2(g[0],g[1]),ImVec2(g[2],g[3]),color);
        x+=g[4]*height;
    }
    if(clip)draw->PopClipRect();
    if(strcmp(g_story_typeface_announced,g_story_preview.page_token)) {
        memcpy(g_story_typeface_announced,g_story_preview.page_token,sizeof g_story_typeface_announced);
        fprintf(stderr,"[DJTT-TYPEFACE-DRAW] token=%s; source glyphs drawn\n",g_story_preview.page_token);fflush(stderr);
    }
}
