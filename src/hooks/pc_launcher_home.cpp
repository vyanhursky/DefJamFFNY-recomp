#include "pc_launcher_home.h"
#include "pc_ui_theme.h"
#include "pc_ui_actions.h"
#include "pc_mods.h"
#include "pc_save_import.h"
#include "pc_ui_internal.h"
#include <algorithm>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#ifndef DEFJAM_VERSION
#define DEFJAM_VERSION "dev"
#endif
#if defined(DEFJAM_APP)
const char *pc_app_game_version();
float pc_app_beside_play_width();
void pc_app_beside_play(float width, float height);
#endif

// <data>/last-error.txt: the game's last fatal message (host_fatal in src/main.c). On a Steam
// Deck or a Mac the dialog can go unseen, so Home repeats it until the player dismisses it.
static std::string last_error(bool dismiss = false)
{
    static bool loaded = false;
    static std::string text;
    auto path = std::filesystem::u8path(pcui::folder_path(pcui::Folder::Data)) / "last-error.txt";
    std::error_code error;
    if (dismiss) { std::filesystem::remove(path, error); text.clear(); return text; }
    if (loaded) return text;
    loaded = true;
    if (!std::filesystem::is_regular_file(path, error) || std::filesystem::file_size(path, error) > 8192) return text;
    std::ifstream input(path, std::ios::binary);
    text.assign(std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>());
    while (!text.empty() && (text.back() == '\n' || text.back() == '\r')) text.pop_back();
    return text;
}

UiHomeResult ui_launcher_home(float width, float height, const char *focus)
{
    UiHomeResult r;
    float s = ImGui::GetStyle().FontScaleMain;
    bool poster = width >= 950 * s && height >= 390 * s;
    if (poster) {
        float left = width * .30f;
        ImGui::BeginChild("hero", ImVec2(left, 0), ImGuiChildFlags_None,
                          ImGuiWindowFlags_NoScrollbar | ImGuiWindowFlags_NoBackground);
        auto start = ImGui::GetCursorScreenPos();
        pcui::brickwork(start, ImVec2(left, height), s);
        ImGui::TextWrapped("NEW YORK / 2004 / RECOMPILED");
        pcui::poster(ImVec2(start.x, start.y + 45 * s), ImVec2(left - 10 * s, 290 * s), s);
        ImGui::EndChild();
        ImGui::SameLine(0, 20 * s);
    }
    ImGui::BeginChild("home tasks", ImVec2(0, 0), ImGuiChildFlags_None, ImGuiWindowFlags_NoBackground);
    pcui::heading("READY TO PLAY", 26 * s);
#if defined(DEFJAM_APP)
    ImGui::TextDisabled("Game v%s", pc_app_game_version());
#else
    ImGui::TextDisabled("Game v%s", DEFJAM_VERSION);
#endif
    if (pcui::mod_busy() || pcui::mod_external_busy())
        ImGui::TextWrapped("Finishing a mod operation. Play will be available when it finishes.");
    else if (pcui::mod_recovery_needed())
        ImGui::TextWrapped("Play is unavailable until the interrupted mod operation is recovered. Open Mods to fix it.");
    else if (pcui::save_import_busy()) ImGui::TextWrapped("Finishing save import. Play will be available when it finishes.");
    {
        std::string stopped = last_error();
        if (!stopped.empty()) {
            ImGui::PushStyleColor(ImGuiCol_Text, ImVec4(1.0f, 0.5f, 0.45f, 1.0f));
            ImGui::TextWrapped("The game stopped with an error last time:");
            ImGui::PopStyleColor();
            ImGui::TextWrapped("%s", stopped.c_str());
            if (ImGui::SmallButton("Dismiss")) last_error(true);
            ui_target("Dismiss error");
        }
    }
    // The Mods label says when a mod has an update. "##Mods" keeps the widget's identity (focus, navigation,
    // automation) the same either way.
    const struct { const char *label, *target; UiHomeRoute route; } destinations[] = {
        {"Settings", "Settings", UiHomeRoute::Settings},
        {"Controls", "Configure", UiHomeRoute::Controls},
        {pcui::mod_updates_available() > 0 ? "Mods (Updates Available)##Mods" : "Mods##Mods", "Mods", UiHomeRoute::Mods},
        {"Songs", "Songs", UiHomeRoute::Songs},
        {"Logs + Fix", "Logs + Fix", UiHomeRoute::Logs},
        {"Cheats+Hacks", "Cheats+Hacks", UiHomeRoute::Cheats},
    };
    if (ImGui::BeginTable("destinations", 2, ImGuiTableFlags_SizingStretchSame)) {
        for (const auto &destination : destinations) {
            ImGui::TableNextColumn();
            if (pcui::navigation_button(destination.label, ImVec2(-1, 44 * s))) {
                r.route = destination.route;
                r.target = destination.target;
            }
            ui_target(destination.target);
            if (destination.route == UiHomeRoute::Settings) ui_target("Advanced");
            if (destination.route == UiHomeRoute::Logs) ui_target("Help");
            if (focus && !strcmp(focus, destination.target)) ImGui::SetKeyboardFocusHere(-1);
        }
        ImGui::EndTable();
    }
    ImGui::Separator();
    ui_home_fields();
    ImGui::Separator();
    ui_home_devices();
    ImGui::EndChild();
    return r;
}
