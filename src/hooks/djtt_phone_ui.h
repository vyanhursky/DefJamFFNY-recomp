// Included by pc_ui.cpp after its source-media and input gate declarations.
// Source phone artwork; viewport layout is a first reference reconstruction.
static bool story_phone_draw(const ImVec2 size)
{
    if(!g_story_preview.source_phone||!g_story_picture||strcmp(g_story_picture_token,g_story_preview.page_token))return false;
    const float scale=std::min(size.x/480.f,size.y/272.f);
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    const auto texture=g_story_picture->GetTexRef();
    ImDrawList *background=ImGui::GetBackgroundDrawList();
    background->AddRectFilled(ImVec2(0,0),size,IM_COL32(0,0,0,255));
    background->AddImage(texture,origin,at(480,272),ImVec2(0,0),ImVec2(480.f/512.f,272.f/512.f));
    if(strcmp(g_story_picture_announced,g_story_preview.page_token)) {
        memcpy(g_story_picture_announced,g_story_preview.page_token,sizeof g_story_picture_announced);
        fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=512 height=512; source RGBA drawn\n",g_story_preview.page_token);fflush(stderr);
    }
    ImGui::SetNextWindowPos(origin,ImGuiCond_Always);
    ImGui::SetNextWindowSize(ImVec2(480*scale,272*scale),ImGuiCond_Always);
    // The PSP viewport already contains the display scale. Cancel the host
    // font scale here so DPI/automatic overlay scaling is not applied twice.
    const auto &style=ImGui::GetStyle();
    ImGui::PushFont(nullptr,11.f*scale/std::max(.01f,style.FontScaleMain*style.FontScaleDpi));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,ImVec2(0,0));
    ImGui::PushStyleVar(ImGuiStyleVar_ItemSpacing,ImVec2(0,0));
    ImGui::PushStyleVar(ImGuiStyleVar_FramePadding,ImVec2(0,0));
    ImGui::PushStyleVar(ImGuiStyleVar_FrameBorderSize,0);
    ImGui::PushStyleColor(ImGuiCol_Text,ImVec4(0,0,0,1));
    ImGui::PushStyleColor(ImGuiCol_ChildBg,ImVec4(0,0,0,0));
    ImGui::PushStyleColor(ImGuiCol_Header,ImVec4(.10f,.30f,.49f,1));
    ImGui::PushStyleColor(ImGuiCol_HeaderHovered,ImVec4(.20f,.43f,.64f,1));
    ImGui::PushStyleColor(ImGuiCol_Button,ImVec4(0,0,0,0));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered,ImVec4(.16f,.40f,.62f,.15f));
    ImGui::PushStyleColor(ImGuiCol_ButtonActive,ImVec4(.16f,.40f,.62f,.25f));
    ImGui::Begin("##djtt-source-phone",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|
        ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoFocusOnAppearing|ImGuiWindowFlags_NoNav);
    ImDrawList *draw=ImGui::GetWindowDrawList();
    auto icon=[&](float x,float y,float w,float h,float u,float v,float tw,float th){
        draw->AddImage(texture,at(x,y),at(x+w,y+h),ImVec2(u/512.f,v/512.f),ImVec2((u+tw)/512.f,(v+th)/512.f));
    };
    auto button=[&](const char *id,const char *label,float x,float y,float w,bool selected,bool enabled){
        icon(x,y,w,24,208,280,64,32);
        ImGui::SetCursorScreenPos(at(x,y));ImGui::BeginDisabled(!enabled);
        bool pressed=ImGui::InvisibleButton(id,ImVec2(w*scale,24*scale));ImGui::EndDisabled();
        float text=story_text_width(label,11.f*scale);
        story_text(draw,ImVec2(origin.x+(x+w*.5f)*scale-text*.5f,origin.y+(y+5)*scale),11.f*scale,
            selected?IM_COL32(190,0,0,255):IM_COL32(70,70,70,255),label);
        return pressed;
    };
    draw->AddRectFilled(at(83,64),at(405,218),IM_COL32(230,239,245,255),5*scale);
    draw->AddRectFilled(at(83,64),at(195,84),IM_COL32(62,123,173,255),5*scale);
    draw->AddRectFilled(at(83,187),at(405,218),IM_COL32(205,222,234,255));
    icon(87,69,16,16,16,280,16,16);
    icon(340,68,64,16,64,280,64,16);
    char heading[64];
    if(g_story_preview.source_phone==1)snprintf(heading,sizeof heading,"Messages:%d",g_story_preview.phone_messages);
    else snprintf(heading,sizeof heading,"Inbox:%d of %d",g_story_preview.phone_position,g_story_preview.phone_messages);
    story_text(draw,at(104,68),11.f*scale,IM_COL32_WHITE,heading);

    static char token[65];static UiTick since;static unsigned frames,revision;static int cursor,mail_cursor;static bool armed,sent;
    if(strcmp(token,g_story_preview.page_token)) {
        memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);
        since=ui_ticks();frames=0;cursor=mail_cursor=0;armed=sent=false;revision=g_story_picture_revision;
        fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);fflush(stderr);
    }
    if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
    ++frames;
    bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
    if(!held)armed=true;
    bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;
    g_story_test_ready=ready;
    bool moved=false,back=false,clicked=false;
    const int last=g_story_preview.fighter_count-1;
    const bool exit_row=g_story_preview.source_phone==1&&g_story_preview.phone_read[last]==-1&&!strncmp(g_story_preview.fighter_labels[last],"Back",4);
    if(ready) {
        if(exit_row&&(ImGui::IsKeyPressed(ImGuiKey_LeftArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadLeft))){cursor=last;moved=true;}
        if(exit_row&&cursor==last&&(ImGui::IsKeyPressed(ImGuiKey_RightArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadRight))){cursor=mail_cursor;moved=true;}
        if(ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp)) {
            cursor=(cursor+g_story_preview.fighter_count-1)%g_story_preview.fighter_count;moved=true;
        }
        if(ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown)) {
            cursor=(cursor+1)%g_story_preview.fighter_count;moved=true;
        }
        if((ImGui::IsKeyPressed(ImGuiKey_Escape,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false))&&
            g_story_preview.phone_read[g_story_preview.fighter_count-1]==-1&&
            !strncmp(g_story_preview.fighter_labels[g_story_preview.fighter_count-1],"Back",4)) {
            cursor=g_story_preview.fighter_count-1;back=true;moved=true;
        }
    }
    if(g_story_preview.source_phone==1&&(!exit_row||cursor<last))mail_cursor=cursor;
    ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true);
    if(g_story_preview.source_phone==1) {
        ImGui::SetCursorScreenPos(at(84,88));
        ImGui::BeginChild("##phone-inbox",ImVec2(320*scale,98*scale),ImGuiChildFlags_None);
        ImGui::BeginDisabled(!ready);
        for(int i=0;i<g_story_preview.fighter_count-(exit_row?1:0);++i) {
            ImGui::PushID(i);ImVec2 row=ImGui::GetCursorScreenPos();
            if(ImGui::Selectable("##phone-row",i==cursor,ImGuiSelectableFlags_None,ImVec2(0,16*scale)))cursor=i;
            if(moved&&i==cursor)ImGui::SetScrollHereY(.5f);
            ImDrawList *list=ImGui::GetWindowDrawList();
            ImU32 color=i==cursor?IM_COL32(255,255,255,255):IM_COL32(0,0,0,255);
            ImVec4 left_clip(row.x+54*scale,row.y,row.x+152*scale,row.y+16*scale);
            ImVec4 right_clip(row.x+155*scale,row.y,row.x+318*scale,row.y+16*scale);
            story_text(list,ImVec2(left_clip.x,row.y+2*scale),11.f*scale,color,g_story_preview.phone_left[i],&left_clip);
            story_text(list,ImVec2(right_clip.x,row.y+2*scale),11.f*scale,color,g_story_preview.phone_right[i],&right_clip);
            if(g_story_preview.phone_read[i]==0)
                list->AddImage(texture,ImVec2(row.x+10*scale,row.y+4*scale),ImVec2(row.x+18*scale,row.y+12*scale),
                    ImVec2(0,280.f/512.f),ImVec2(8.f/512.f,288.f/512.f),i==cursor?IM_COL32_WHITE:IM_COL32(0,0,0,255));
            if(g_story_preview.phone_read[i]>=0&&i==cursor) {
                float u=g_story_preview.phone_read[i]?40.f:16.f;
                list->AddImage(texture,ImVec2(row.x+26*scale,row.y),ImVec2(row.x+42*scale,row.y+16*scale),
                    ImVec2(u/512.f,280.f/512.f),ImVec2((u+16)/512.f,296.f/512.f));
            }
            ImGui::PopID();
        }
        ImGui::EndDisabled();ImGui::EndChild();
        clicked=button("##phone-read","Read",320,190,82,!exit_row||cursor!=last,ready&&g_story_preview.fighter_count>(exit_row?1:0));
        if(clicked&&exit_row&&cursor==last)cursor=mail_cursor;
        if(exit_row&&button("##phone-exit","Exit",224,190,90,cursor==last,ready)){cursor=last;clicked=true;}
    } else {
        draw->AddRectFilled(at(84,85),at(404,119),IM_COL32(205,222,234,255));
        if(g_story_preview.phone_portrait)icon(92,86,32,32,144,280,32,32);
        std::string subtitle=g_story_preview.subtitle;size_t split=subtitle.find(" / ");
        std::string sender=subtitle.substr(0,split),subject=split==std::string::npos?"":subtitle.substr(split+3);
        story_text(draw,at(151,90),11.f*scale,IM_COL32(51,122,179,255),"From");
        story_text(draw,at(180,90),11.f*scale,IM_COL32(0,0,0,255),sender.c_str());
        story_text(draw,at(136,103),11.f*scale,IM_COL32(51,122,179,255),"Subject");
        story_text(draw,at(180,103),11.f*scale,IM_COL32(0,0,0,255),subject.c_str());
        ImVec4 body_clip(origin.x+91*scale,origin.y+123*scale,origin.x+402*scale,origin.y+186*scale);
        story_text(draw,at(91,123),11.f*scale,IM_COL32(0,0,0,255),g_story_preview.body,&body_clip,0,16*scale);
        for(int i=0;i<g_story_preview.fighter_count;++i) {
            ImGui::PushID(i);
            const char *label=g_story_preview.fighter_count==1?"Continue":g_story_preview.fighter_labels[i];
            if(button("##phone-continue",label,402-94*(i+1),190,92,i==cursor,ready)){cursor=i;clicked=true;}
            ImGui::PopID();
        }
    }
    ImGui::PopItemFlag();
    story_text(draw,at(86,220),8.f*scale,IM_COL32(192,202,212,255),"Enter / Start: confirm   Esc / B: back");
    bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
    if(ready&&(clicked||pressed||back)&&djtt_story_preview_pick(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"),(unsigned)cursor)) {
        sent=true;
        fprintf(stderr,"[DJTT-MENU-SELECTION] token=%s row=%d; UI row only\n",token,cursor);
        fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
    }
    ImGui::End();ImGui::PopStyleColor(7);ImGui::PopStyleVar(4);ImGui::PopFont();
    return true;
}
