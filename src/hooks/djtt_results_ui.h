// Source-art summary; all values are inert host-validated receipt strings.
static bool story_results_draw(const ImVec2 size)
{
    if(!g_story_preview.source_results||!g_story_picture||strcmp(g_story_picture_token,g_story_preview.page_token))return false;
    const float scale=std::min(size.x/480.f,size.y/272.f);
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    auto texture=g_story_picture->GetTexRef();ImDrawList *draw=ImGui::GetBackgroundDrawList();
    draw->AddRectFilled(ImVec2(0,0),size,IM_COL32(12,10,8,235));
    auto image=[&](float x,float y,float w,float h,float u,float v,float uw,float vh) {
        draw->AddImage(texture,at(x,y),at(x+w,y+h),ImVec2(u/512.f,v/512.f),ImVec2((u+uw)/512.f,(v+vh)/512.f));
    };
    image(4,4,256,24,256,0,128,16);
    image(145,36,190,218,0,0,128,128);
    image(151,66,178,153,0,170,112,100);
    image(151,43,32,19,256,32,128,32);
    story_text(draw,at(159,46),12*scale,IM_COL32_WHITE,"P1",nullptr,1);
    story_text(draw,at(189,46),11*scale,IM_COL32(0,0,0,255),g_story_preview.subtitle,nullptr,1);
    for(int i=0;i<g_story_preview.result_count;++i) {
        float y=70+19*i;bool total=!strcmp(g_story_preview.result_labels[i],"FIGHT EARNINGS");
        if(total)image(151,y-2,178,19,256,32,128,32);
        ImU32 color=total?IM_COL32_WHITE:IM_COL32(12,12,9,255);
        story_text(draw,at(156,y),10*scale,color,g_story_preview.result_labels[i]);
        float width=story_text_width(g_story_preview.result_values[i],10*scale);
        story_text(draw,ImVec2(at(324,y).x-width,at(324,y).y),10*scale,color,g_story_preview.result_values[i]);
    }
    if(!strncmp(g_story_preview.title,"RECORDED",8))story_text(draw,at(268,8),9*scale,IM_COL32(255,220,145,255),"RECORDED UI PREVIEW");
    story_text(draw,at(10,250),9*scale,IM_COL32(255,220,145,255),g_story_preview.body);
    static char token[65];static UiTick since;static unsigned frames,revision;static bool armed,sent;
    bool fresh=strcmp(token,g_story_preview.page_token)!=0;
    if(fresh){memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);since=ui_ticks();frames=0;armed=sent=false;revision=g_story_picture_revision;}
    if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
    if(strcmp(g_story_picture_announced,token)) {
        memcpy(g_story_picture_announced,token,sizeof g_story_picture_announced);
        fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=512 height=512; source RGBA drawn\n",token);fflush(stderr);
    }
    if(fresh){fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);fflush(stderr);}
    ++frames;bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
    if(!held)armed=true;bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;g_story_test_ready=ready;
    story_text(draw,at(356,248),10*scale,IM_COL32_WHITE,"Enter: Continue");
    ImGui::SetNextWindowPos(origin,ImGuiCond_Always);ImGui::SetNextWindowSize(ImVec2(480*scale,272*scale),ImGuiCond_Always);
    ImGui::Begin("##djtt-source-results",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoNav);
    ImGui::SetCursorScreenPos(at(350,240));ImGui::BeginDisabled(!ready);bool clicked=ImGui::InvisibleButton("##summary-next",ImVec2(125*scale,30*scale));ImGui::EndDisabled();
    bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
    if(ready&&(clicked||pressed)&&djtt_story_preview_confirm(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"))) {
        sent=true;fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
    }
    ImGui::End();return true;
}
