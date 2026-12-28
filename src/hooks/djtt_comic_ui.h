// Every page includes its previous speaker state. Paper/photo placement is
// reconstructed; DJTD3 uses original five-line text coordinates/input policy.
#include "djtt_dialogue_scroll.h"
extern "C" void xbox_NoteAnchorEvent(const char *);
static bool story_comic_draw(const ImVec2 size)
{
    if(!g_story_preview.source_dialogue||!g_story_picture||strcmp(g_story_picture_token,g_story_preview.page_token))return false;
    const bool scroll=g_story_preview.source_dialogue==2;
    const float scale=std::min(size.x/480.f,size.y/272.f);
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    static char token[65];static UiTick since;static unsigned frames,revision;static bool armed,sent;
    static int offset,announced_offset;
    const bool fresh=strcmp(token,g_story_preview.page_token)!=0;
    if(fresh) {
        memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);
        since=ui_ticks();frames=0;armed=sent=false;revision=g_story_picture_revision;offset=0;announced_offset=-1;
    }
    if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
    const int lines=scroll?djtt_dialogue_lines(g_story_preview.body):0,maximum=djtt_dialogue_maximum(lines);
    char visible[202];const char *active_body=g_story_preview.body;
    if(scroll){djtt_dialogue_window(active_body,offset,visible);active_body=visible;}
    const auto texture=g_story_picture->GetTexRef();
    ImDrawList *draw=ImGui::GetBackgroundDrawList();draw->AddRectFilled(ImVec2(0,0),size,IM_COL32(0,0,0,255));
    if(g_story_preview.dialogue_background)draw->AddImage(texture,origin,at(480,272),ImVec2(0,0),ImVec2(.5f,.5f));
    auto panel=[&](int side,const char *body,bool portrait,bool active) {
        const float x=side?90:0,y=side?0:152;
        const int gray=scroll?127:144;const ImU32 tint=active?IM_COL32_WHITE:IM_COL32(gray,gray,gray,255);
        ImVec2 uv0(side?1.f:.5f,0),uv1(side?.5f:1.f,.125f);
        draw->AddImage(texture,at(x,y),at(x+390,y+120),uv0,uv1,tint);
        if(portrait) {
            float u=active?0:.25f;float px=side?384:4,py=side?12:164;
            draw->AddImage(texture,at(px,py),at(px+92,py+97),ImVec2(u,.5f),ImVec2(u+.25f,391.f/512.f),tint);
        }
        unsigned count=1;size_t length=strlen(body);
        for(size_t i=0;i<length;++i)if(body[i]=='\n'&&i+1<length)++count;
        float line=scroll?19.f:std::min(20.f,80.f/std::max(1u,count));
        float font=scroll?14.f:std::min(11.5f,line*.72f);
        if(!scroll){float width=story_text_width(body,font*scale,1),max_width=260*scale;if(width>max_width)font*=max_width/width;}
        float tx=side?(scroll?119:118):108,ty=side?(scroll?18:16):172;
        ImVec4 clip(at(tx,ty).x,at(tx,ty).y,at(tx+260,ty+(scroll?95:82)).x,at(tx+260,ty+(scroll?95:82)).y);
        story_text(draw,at(tx,ty),font*scale,IM_COL32(0,0,0,255),body,&clip,1,line*scale);
    };
    const int side=g_story_preview.dialogue_side;
    if(g_story_preview.dialogue_previous)panel(1-side,g_story_preview.dialogue_previous_body,g_story_preview.dialogue_previous_portrait,false);
    panel(side,active_body,g_story_preview.dialogue_active_portrait,true);
    if(!strncmp(g_story_preview.title,"SUPPLIED",8)) {
        draw->AddRectFilled(at(105,126),at(475,144),IM_COL32(0,0,0,220));
        story_text(draw,at(110,130),8.f*scale,IM_COL32(255,215,110,255),g_story_preview.title);
    }
    float bx=side?402:20,by=side?96:250;
    const bool final_window=!scroll||offset==maximum;
    draw->AddRectFilled(at(bx,by),at(bx+66,by+19),IM_COL32(0,0,0,245));
    story_text(draw,at(bx+5,by+4),10.f*scale,IM_COL32_WHITE,final_window?"Enter: Next":"Down: More");
    if(strcmp(g_story_picture_announced,g_story_preview.page_token)) {
        memcpy(g_story_picture_announced,g_story_preview.page_token,sizeof g_story_picture_announced);
        fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=512 height=512; source RGBA drawn\n",g_story_preview.page_token);fflush(stderr);
    }
    if(fresh){
        fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);fflush(stderr);
        const char *shots=getenv("RECOMP_DJTT_UI_SHOT_ANCHORS");
        if(shots&&!strcmp(shots,"1"))xbox_NoteAnchorEvent("djtt.scene.page");
    }
    if(scroll&&announced_offset!=offset) {
        announced_offset=offset;fprintf(stderr,"[DJTT-DIALOGUE-VIEW] token=%s offset=%d lines=%d; five source lines drawn\n",token,offset,lines);fflush(stderr);
    }
    ++frames;
    bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
    if(!held)armed=true;
    bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;g_story_test_ready=ready;
    ImGui::SetNextWindowPos(origin,ImGuiCond_Always);ImGui::SetNextWindowSize(ImVec2(480*scale,272*scale),ImGuiCond_Always);
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,ImVec2(0,0));
    ImGui::Begin("##djtt-source-comic",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoNav);
    ImGui::SetCursorScreenPos(at(bx,by));ImGui::BeginDisabled(!ready||!final_window);
    bool clicked=ImGui::InvisibleButton("##comic-next",ImVec2(66*scale,19*scale));ImGui::EndDisabled();
    int direction=0;
    if(scroll&&maximum) {
        for(int d=-1;d<=1;d+=2) {
            float x=side?370:374,y=d<0?(side?26:178):(side?71:223);
            draw->AddTriangleFilled(at(x,y+(d<0?10:0)),at(x+12,y+(d<0?10:0)),at(x+6,y+(d<0?0:10)),IM_COL32(60,40,15,255));
            ImGui::SetCursorScreenPos(at(x-3,y-3));ImGui::BeginDisabled(!ready||(d<0?offset==0:offset==maximum));
            if(ImGui::InvisibleButton(d<0?"##comic-up":"##comic-down",ImVec2(18*scale,16*scale)))direction=d;
            ImGui::EndDisabled();
        }
        if(ready) {
            if(ImGui::IsKeyPressed(ImGuiKey_DownArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown,false))direction=1;
            else if(ImGui::IsKeyPressed(ImGuiKey_UpArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp,false))direction=-1;
        }
    }
    bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
    if(ready&&direction) {
        int next=djtt_dialogue_step(offset,lines,direction);
        if(next!=offset){offset=next;since=ui_ticks();frames=0;g_story_test_ready=false;}
    } else if(ready&&final_window&&(clicked||pressed)&&djtt_story_preview_confirm(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"))) {
        sent=true;fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
    }
    ImGui::End();ImGui::PopStyleVar();return true;
}
