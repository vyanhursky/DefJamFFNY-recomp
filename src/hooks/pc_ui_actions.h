#pragma once
#include <string>
namespace pcui
{
enum class Folder
{
    Data,
    Saves,
    Mods,
    Install,
    Settings,
    Logs,
    GameLogs // the game's own run logs; the same folder as Logs when they are kept together
};
std::string folder_path(Folder which);
bool copy_text(const std::string &text);
bool open_path(const std::string &path, bool reveal = false);
const std::string &action_status();
void clear_action_status();
void setup_choose();
bool setup_poll();
// Mod ZIPs or local campaign sources, chosen with the system dialog or dropped on the window
// (any thread). archive_take returns each path once.
void archive_choose(bool iso = false);
void archive_drop(const std::string &path);
bool archive_take(std::string &path);
void studio_folder_choose(bool output);
bool studio_output_take(std::string &path);
std::string setup_path();
bool setup_ready();
// Called after launcher teardown. Never starts installation; opens the setup wizard.
bool setup_launch();
} // namespace pcui
