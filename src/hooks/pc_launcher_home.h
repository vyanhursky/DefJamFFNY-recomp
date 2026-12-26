#pragma once
enum class UiHomeRoute { None, Settings, Controls, Mods, Songs, Logs, Cheats };

struct UiHomeResult
{
    bool play = false;
    UiHomeRoute route = UiHomeRoute::None;
    const char *target = nullptr;
};
UiHomeResult ui_launcher_home(float width, float height, const char *focus = nullptr);
void ui_home_fields();
void ui_home_devices();
