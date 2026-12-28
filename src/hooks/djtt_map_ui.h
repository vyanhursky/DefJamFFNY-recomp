// Source city/venue artwork; camera placement is a reference reconstruction.
static bool story_map_draw(const ImVec2 size)
{
    if(!g_story_preview.source_map||!g_story_picture||strcmp(g_story_picture_token,g_story_preview.page_token))return false;
    const bool navigation=g_story_preview.source_map>=2,markers=g_story_preview.source_map>=3;
    auto place=[&](int row){return g_story_preview.map_kind[row]==0||(navigation&&g_story_preview.map_kind[row]==4);};
    const float scale=std::min(size.x/480.f,size.y/272.f);
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    const auto texture=g_story_picture->GetTexRef();
    const auto &style=ImGui::GetStyle();
    ImGui::SetNextWindowPos(origin,ImGuiCond_Always);ImGui::SetNextWindowSize(ImVec2(480*scale,272*scale),ImGuiCond_Always);
    ImGui::PushFont(nullptr,11.f*scale/std::max(.01f,style.FontScaleMain*style.FontScaleDpi));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,ImVec2(0,0));ImGui::PushStyleVar(ImGuiStyleVar_FramePadding,ImVec2(4*scale,2*scale));
    ImGui::PushStyleColor(ImGuiCol_Text,ImVec4(.97f,.95f,.89f,1));ImGui::PushStyleColor(ImGuiCol_Button,ImVec4(.15f,.16f,.16f,.94f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered,ImVec4(.36f,.12f,.09f,1));ImGui::PushStyleColor(ImGuiCol_ButtonActive,ImVec4(.50f,.16f,.10f,1));
    ImGui::Begin("##djtt-source-map",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|
        ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoFocusOnAppearing|ImGuiWindowFlags_NoNav);
    ImDrawList *draw=ImGui::GetWindowDrawList();
    static char token[65];static UiTick since;static unsigned frames,revision;static int cursor,focus,announced,announced_marker;static bool armed,sent;
    if(strcmp(token,g_story_preview.page_token)) {
        memcpy(token,g_story_preview.page_token,sizeof token);memcpy(g_story_visible_token,token,sizeof token);
        since=ui_ticks();frames=0;cursor=navigation?g_story_preview.map_initial:0;focus=-1;announced=announced_marker=-1;armed=sent=false;revision=g_story_picture_revision;
        for(int i=0;i<g_story_preview.fighter_count;++i)if(place(i)){focus=navigation?cursor:i;break;}
        fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);fflush(stderr);
    }
    if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
    ++frames;
    bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
    if(!held)armed=true;
    bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;g_story_test_ready=ready;
    bool clicked=false,back=false;
    if(ready) {
        if(navigation) {
            int direction=-1;
            if(ImGui::IsKeyPressed(ImGuiKey_UpArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp,false))direction=0;
            else if(ImGui::IsKeyPressed(ImGuiKey_DownArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown,false))direction=1;
            else if(ImGui::IsKeyPressed(ImGuiKey_LeftArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadLeft,false))direction=2;
            else if(ImGui::IsKeyPressed(ImGuiKey_RightArrow,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadRight,false))direction=3;
            if(place(cursor)&&direction>=0&&g_story_preview.map_links[cursor][direction])cursor=g_story_preview.map_links[cursor][direction]-1;
            int shift=0;
            if(ImGui::IsKeyPressed(ImGuiKey_Q,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadL1,false))shift=-1;
            else if(ImGui::IsKeyPressed(ImGuiKey_E,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadR1,false))shift=1;
            if(place(cursor)&&shift)cursor=g_story_preview.map_area_shops[(g_story_preview.map_area[cursor]+shift+5)%5];
        } else {
            if(ImGui::IsKeyPressed(ImGuiKey_UpArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadUp)||ImGui::IsKeyPressed(ImGuiKey_LeftArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadLeft))cursor=(cursor+g_story_preview.fighter_count-1)%g_story_preview.fighter_count;
            if(ImGui::IsKeyPressed(ImGuiKey_DownArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadDown)||ImGui::IsKeyPressed(ImGuiKey_RightArrow)||ImGui::IsKeyPressed(ImGuiKey_GamepadDpadRight))cursor=(cursor+1)%g_story_preview.fighter_count;
        }
        if(ImGui::IsKeyPressed(ImGuiKey_Escape,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceRight,false))
            for(int i=0;i<g_story_preview.fighter_count;++i)if(g_story_preview.map_kind[i]==1){cursor=i;back=true;break;}
    }
    if(place(cursor))focus=cursor;
    float cx=focus<0?272.f:std::clamp((float)g_story_preview.map_x[focus]-(markers?137.f:navigation?129.f:136.f),0.f,544.f);
    float cy=focus<0?280.f:std::clamp((float)g_story_preview.map_y[focus]-(markers?115.f:navigation?107.f:122.f),0.f,752.f);
    ImDrawList *background=ImGui::GetBackgroundDrawList();background->AddRectFilled(ImVec2(0,0),size,IM_COL32(0,0,0,255));
    background->AddImage(texture,origin,at(480,272),ImVec2(cx/2048.f,cy/2048.f),ImVec2((cx+480)/2048.f,(cy+272)/2048.f));
    auto image=[&](float x,float y,float w,float h,float u,float v,float tw,float th){
        draw->AddImage(texture,at(x,y),at(x+w,y+h),ImVec2(u/1024.f,v/1024.f),ImVec2((u+tw)/1024.f,(v+th)/1024.f));
    };
    auto control=[&](const char *id,const char *label,float width,float height) {
        if(!markers)return ImGui::Button(label,ImVec2(width*scale,height*scale));
        ImVec2 point=ImGui::GetCursorScreenPos();draw->AddRectFilled(point,ImVec2(point.x+width*scale,point.y+height*scale),IM_COL32(0,0,0,225));
        float font=9.5f*scale,text=story_text_width(label,font);if(text>(width-8)*scale)font*=((width-8)*scale)/text;
        story_text(draw,ImVec2(point.x+4*scale,point.y+5*scale),font,ready?IM_COL32_WHITE:IM_COL32(150,150,150,255),label);
        return ImGui::InvisibleButton(id,ImVec2(width*scale,height*scale));
    };
    image(4,2,192,24,128,576,128,16);
    if(markers){image(344,2,128,16,128,608,128,16);story_text(draw,at(307,6),8.f*scale,IM_COL32_WHITE,"Q / E");}
    int drawn_marker=-1;
    draw->PushClipRect(origin,at(480,272),true);
    ImGui::PushItemFlag(ImGuiItemFlags_NoNav,true);
    for(int i=0;i<g_story_preview.fighter_count;++i)if(place(i)) {
        float x=g_story_preview.map_x[i]-cx,y=g_story_preview.map_y[i]-cy;
        if(x<0||x>480||y<24||y>272)continue;
        if(markers&&i==cursor){image(x-24,y+2,48,48,256+32*(i%8),512+32*(i/8),32,32);drawn_marker=i;}
        image(x-8,y-8,16,16,i==cursor?16:0,512,16,16);
        ImGui::SetCursorScreenPos(at(x-10,y-10));ImGui::PushID(i);ImGui::BeginDisabled(!ready);
        if(ImGui::InvisibleButton("##map-pin",ImVec2(20*scale,20*scale)))cursor=focus=i;
        ImGui::EndDisabled();ImGui::PopID();
    }
    draw->PopClipRect();
    if(focus>=0) {
        image(274,markers?34:40,markers?224:196,markers?224:196,0,544,128,128);
        image(282,markers?44:47,markers?200:178,markers?200:178,512+128*(focus%4),128*(focus/4),128,128);
        image(274,markers?232:213,markers?224:196,32,128,544,128,32);
        const char *borough=g_story_preview.map_borough[focus];float text=story_text_width(borough,12.f*scale,1);
        story_text(draw,ImVec2(origin.x+(markers?386:372)*scale-text*.5f,origin.y+(markers?239:220)*scale),12.f*scale,IM_COL32(125,12,10,255),borough,nullptr,1);
    }
    int footer=0;
    for(int i=0;i<g_story_preview.fighter_count;++i)if(!place(i)) {
        bool top_back=markers&&g_story_preview.map_kind[i]==1;
        ImGui::SetCursorScreenPos(top_back?at(379,23):at(10+150*(footer%3),245-24*(footer/3)));ImGui::PushID(i);ImGui::BeginDisabled(!ready);
        if(control("##map-control",top_back?"Esc: Back":g_story_preview.fighter_labels[i],top_back?92:144,top_back?18:22)){cursor=i;clicked=true;}
        if(cursor==i){ImVec2 p=ImGui::GetItemRectMin(),q=ImGui::GetItemRectMax();draw->AddRect(p,q,IM_COL32(226,190,100,255),0,0,2*scale);}
        ImGui::EndDisabled();ImGui::PopID();++footer;
    }
    if(place(cursor)) {
        ImGui::SetCursorScreenPos(markers?at(393,251):at(312,245));ImGui::BeginDisabled(!ready);
        const char *label=markers?(g_story_preview.map_kind[cursor]==4?"Enter: Visit":"Enter: Select"):(navigation&&g_story_preview.map_kind[cursor]==4?"Visit (Enter / Start)":"Travel (Enter / Start)");
        if(control("##map-travel",label,markers?78:158,markers?18:22))clicked=true;
        ImGui::EndDisabled();
    }
    ImGui::PopItemFlag();
    story_text(draw,at(8,28),10.f*scale,IM_COL32(248,242,226,255),navigation?"Arrows: select / Q-E: borough / Esc: Crib":"Available fights / Up-Down: destination");
    if(place(cursor))story_text(draw,at(8,225),10.f*scale,IM_COL32(248,242,226,255),g_story_preview.fighter_labels[cursor]);
    if(markers&&drawn_marker==cursor&&announced_marker!=cursor) {
        announced_marker=cursor;fprintf(stderr,"[DJTT-MAP-MARKER] token=%s row=%d; source selected marker drawn\n",token,cursor);fflush(stderr);
    }
    if(navigation&&announced!=cursor) {
        announced=cursor;
        fprintf(stderr,"[DJTT-MAP-CURSOR] token=%s row=%d; source destination drawn\n",token,cursor);fflush(stderr);
        if(!back){since=ui_ticks();frames=0;ready=g_story_test_ready=false;}
    }
    if(strcmp(g_story_picture_announced,g_story_preview.page_token)) {
        memcpy(g_story_picture_announced,g_story_preview.page_token,sizeof g_story_picture_announced);
        fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=1024 height=1024; source RGBA drawn\n",token);fflush(stderr);
    }
    bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
    if(ready&&(clicked||pressed||back)&&djtt_story_preview_pick(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"),(unsigned)cursor)) {
        sent=true;fprintf(stderr,"[DJTT-MENU-SELECTION] token=%s row=%d; UI row only\n",token,cursor);
        fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
    }
    ImGui::End();ImGui::PopStyleColor(4);ImGui::PopStyleVar(2);ImGui::PopFont();return true;
}
