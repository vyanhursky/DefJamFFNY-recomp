// Actual native3D Crib backdrop, with source PSP paper-strip/icons.
// The old menu areas are temporarily masked; camera/services remain incomplete.
static bool story_crib_draw(const ImVec2 size)
{
    if(!g_story_preview.source_crib||!g_story_picture||strcmp(g_story_picture_token,g_story_preview.page_token))return false;
    const float scale=std::min(size.x/480.f,size.y/272.f);
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    const auto texture=g_story_picture->GetTexRef();const auto &style=ImGui::GetStyle();
    ImGui::SetNextWindowPos(origin,ImGuiCond_Always);ImGui::SetNextWindowSize(ImVec2(480*scale,272*scale),ImGuiCond_Always);
    ImGui::PushFont(nullptr,11.f*scale/std::max(.01f,style.FontScaleMain*style.FontScaleDpi));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,ImVec2(0,0));ImGui::PushStyleColor(ImGuiCol_Text,ImVec4(.96f,.94f,.86f,1));
    ImGui::Begin("##djtt-native-crib",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|
        ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoFocusOnAppearing|ImGuiWindowFlags_NoNav);
    ImDrawList *draw=ImGui::GetForegroundDrawList();
    draw->AddRectFilled(ImVec2(0,0),ImVec2(size.x,origin.y+38*scale),IM_COL32(0,0,0,255));
    draw->AddRectFilled(ImVec2(0,origin.y+183*scale),size,IM_COL32(0,0,0,255));
    auto image=[&](float x,float y,float w,float h,float u,float v,float tw,float th,ImU32 tint=IM_COL32_WHITE){
        draw->AddImage(texture,at(x,y),at(x+w,y+h),ImVec2(u/512.f,v/512.f),ImVec2((u+tw)/512.f,(v+th)/512.f),tint);
    };
    image(4,2,64,32,256,0,32,16);image(50,201,380,47.5f,0,0,256,32);
    story_text(draw,at(82,4),11.f*scale,IM_COL32(245,240,219,255),g_story_preview.subtitle);
    story_text(draw,at(210,4),11.f*scale,IM_COL32(245,240,219,255),g_story_preview.body);
    static char token[65];static UiTick since;static unsigned frames,revision;static int cursor;static bool armed,sent;
    if(strcmp(token,g_story_preview.page_token)) {
        memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);
        since=ui_ticks();frames=0;cursor=0;armed=sent=false;revision=g_story_picture_revision;
        fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);fflush(stderr);
    }
    if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
    ++frames;
    bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
    if(!held)armed=true;
    bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;g_story_test_ready=ready;
    if(ready) {
        if(ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp)||ImGui::IsKeyPressed(ImGuiKey_LeftArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadLeft))cursor=(cursor+g_story_preview.fighter_count-1)%g_story_preview.fighter_count;
        if(ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown)||ImGui::IsKeyPressed(ImGuiKey_RightArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadRight))cursor=(cursor+1)%g_story_preview.fighter_count;
    }
    bool clicked=false;ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true);
    for(int i=0;i<g_story_preview.fighter_count;++i) {
        float x=60+(i+.5f)*360/g_story_preview.fighter_count;
        image(x-16,208,32,32,32*g_story_preview.crib_icon[i],64,32,32,i==cursor?IM_COL32_WHITE:IM_COL32(255,255,255,120));
        if(i==cursor)draw->AddRect(at(x-19,205),at(x+19,243),IM_COL32(112,25,16,255),0,0,2*scale);
        ImGui::SetCursorScreenPos(at(x-24,202));ImGui::PushID(i);ImGui::BeginDisabled(!ready);
        if(ImGui::InvisibleButton("##crib-option",ImVec2(48*scale,44*scale))){cursor=i;clicked=true;}
        ImGui::EndDisabled();ImGui::PopID();
    }
    ImGui::PopItemFlag();
    const char *label=g_story_preview.fighter_labels[cursor];float text=story_text_width(label,11.f*scale);
    story_text(draw,ImVec2(origin.x+240*scale-text*.5f,origin.y+248*scale),11.f*scale,IM_COL32(242,235,211,255),label);
    if(strcmp(g_story_picture_announced,g_story_preview.page_token)) {
        memcpy(g_story_picture_announced,g_story_preview.page_token,sizeof g_story_picture_announced);
        fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=512 height=512; source RGBA drawn\n",token);fflush(stderr);
    }
    bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
    if(ready&&(clicked||pressed)&&djtt_story_preview_pick(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"),(unsigned)cursor)) {
        sent=true;fprintf(stderr,"[DJTT-MENU-SELECTION] token=%s row=%d; UI row only\n",token,cursor);
        fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
    }
    ImGui::End();ImGui::PopStyleColor();ImGui::PopStyleVar();ImGui::PopFont();return true;
}
