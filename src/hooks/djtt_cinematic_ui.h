// Fit the original animated480x272 canvas to the viewport in Takeover style.
// The source scene renderer still owns time, quads, voice and natural end.
static bool story_cinematic_draw(const ImVec2 size)
{
    const char *style=getenv("RECOMP_DJTT_UI_STYLE");
    if(!g_story_preview.narration_scene||!style||strcmp(style,"takeover"))return false;
    const float scale=std::min(size.x/480.f,size.y/272.f);
    if(scale<=0)return true;
    const ImVec2 origin((size.x-480.f*scale)*.5f,(size.y-272.f*scale)*.5f);
    auto at=[&](float x,float y){return ImVec2(origin.x+x*scale,origin.y+y*scale);};
    const auto &theme=ImGui::GetStyle();
    ImGui::SetNextWindowPos(ImVec2(0,0),ImGuiCond_Always);ImGui::SetNextWindowSize(size,ImGuiCond_Always);
    ImGui::PushFont(nullptr,9.5f*scale/std::max(.01f,theme.FontScaleMain*theme.FontScaleDpi));
    ImGui::PushStyleVar(ImGuiStyleVar_WindowPadding,ImVec2(0,0));
    ImGui::PushStyleColor(ImGuiCol_Text,ImVec4(.96f,.94f,.86f,1));
    ImGui::PushStyleColor(ImGuiCol_Button,ImVec4(0,0,0,.85f));
    ImGui::PushStyleColor(ImGuiCol_ButtonHovered,ImVec4(.15f,.12f,.08f,.95f));
    ImGui::Begin("##djtt-source-cinematic",nullptr,ImGuiWindowFlags_NoDecoration|ImGuiWindowFlags_NoBackground|
        ImGuiWindowFlags_NoSavedSettings|ImGuiWindowFlags_NoFocusOnAppearing|ImGuiWindowFlags_NoNav|
        ImGuiWindowFlags_NoScrollbar|ImGuiWindowFlags_NoScrollWithMouse);
    ImGui::GetBackgroundDrawList()->AddRectFilled(ImVec2(0,0),size,IM_COL32(0,0,0,255));
    bool drawn=story_scene_draw(size,true);
    if(drawn) {
        const char *page=g_story_preview.page_token;
        if(strcmp(g_story_picture_announced,page)) {
            memcpy(g_story_picture_announced,page,sizeof g_story_picture_announced);
            fprintf(stderr,"[DJTT-SCENE-PICTURE] token=%s width=%d height=%d; source RGBA drawn\n",page,
                g_story_preview.picture_width,g_story_preview.picture_height);fflush(stderr);
        }
        static char token[65];static UiTick since;static unsigned frames,revision;static bool armed,sent;
        if(strcmp(token,page)) {
            memcpy(token,page,sizeof token);memcpy(g_story_visible_token,page,sizeof g_story_visible_token);
            since=ui_ticks();frames=0;armed=sent=false;revision=g_story_picture_revision;
            fprintf(stderr,"[DJTT-SCENE-PAGE] token=%s; awaiting UI confirmation\n",token);
            fprintf(stderr,"[DJTT-CINEMATIC-VIEWPORT] token=%s window=%dx%d rect=%d,%d,%d,%d; fitted source 480x272 scene drawn\n",
                token,(int)(size.x+.5f),(int)(size.y+.5f),(int)(origin.x+.5f),(int)(origin.y+.5f),
                (int)(480.f*scale+.5f),(int)(272.f*scale+.5f));fflush(stderr);
        }
        if(revision!=g_story_picture_revision&&!sent){revision=g_story_picture_revision;since=ui_ticks();frames=0;armed=false;}
        ++frames;
        bool held=ImGui::IsKeyDown(ImGuiKey_Enter)||ImGui::IsKeyDown(ImGuiKey_GamepadStart)||ImGui::IsKeyDown(ImGuiKey_GamepadFaceDown);
        if(!held)armed=true;
        bool ready=armed&&!sent&&frames>=3&&ui_ticks()-since>=250;g_story_test_ready=ready;
        const char *label=sent?"Continuing...":g_story_scene_clock.ended?"Continue (Enter / Start)":"Skip (Enter / Start)";
        float width=ImGui::CalcTextSize(label).x+16*scale;
        ImGui::SetCursorScreenPos(at(480-width/scale-6,5));ImGui::BeginDisabled(!ready);
        bool clicked=ImGui::Button(label,ImVec2(width,19*scale));ImGui::EndDisabled();
        if(strstr(g_story_preview.title,"SUPPLIED")||strstr(g_story_preview.title,"Source cinematic control")) {
            ImGui::GetWindowDrawList()->AddRectFilled(at(4,4),at(210,20),IM_COL32(0,0,0,200));
            ImGui::SetCursorScreenPos(at(6,5));ImGui::TextUnformatted("Story preview / No campaign progress");
        }
        bool pressed=ImGui::IsKeyPressed(ImGuiKey_Enter,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadStart,false)||ImGui::IsKeyPressed(ImGuiKey_GamepadFaceDown,false);
        if(ready&&(clicked||pressed)&&djtt_story_preview_confirm(&g_story_preview,getenv("RECOMP_DJTT_SCENE_ACK_DIR"))) {
            sent=true;
            if(g_story_preview.narration_voice) {
                g_story_scene_clock.stopped=true;
                if(!g_story_scene_clock.paused)g_story_scene_clock.paused=ui_ticks();
                fprintf(stderr,"[DJTT-NARRATION-CONFIRM] token=%s; voice confirmation accepted\n",token);
                djtt_narration_audio_request(getenv("RECOMP_DJTT_STORY_PREVIEW"),token,g_story_preview.voice_sha256,3);
            }
            fprintf(stderr,"[DJTT-SCENE-ACK] token=%s drawn_frames=%u; UI confirmation only\n",token,frames);fflush(stderr);
        }
    } else {
        ImGui::SetCursorScreenPos(at(190,130));ImGui::TextUnformatted("Loading story...");
    }
    ImGui::End();ImGui::PopStyleColor(3);ImGui::PopStyleVar();ImGui::PopFont();return true;
}
