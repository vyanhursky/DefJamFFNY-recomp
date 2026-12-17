#include "pc_startup_progress.h"
#include "pc_startup_trace.h"
#include <algorithm>
#include <optional>

#if !defined(_WIN32)
#include <SDL3/SDL.h>

extern "C" void host_posix_call_on_main(void (*fn)(void *), void *arg);
extern "C" int host_posix_have_video(void);
extern "C" void host_posix_startup_events(void (*handler)(const SDL_Event *, void *), void *arg);
#endif

namespace {

bool had_focus;

class StartupProgress {
public:
    bool finish();
    void tick(const char *message);
private:
    bool tried = false;
    bool close_requested = false;
    void *window = nullptr;
#if !defined(_WIN32)
    void *renderer = nullptr;
#endif
    void update(const char *message);
    void destroy();
};

static constexpr char closing[] = "Finishing safely before closing...";

bool StartupProgress::finish()
{
    if (window) {
        destroy();
        pc_startup_mark("fighter_status_closed", close_requested ? "quit_requested=1" : nullptr);
    }
    return close_requested;
}

void StartupProgress::tick(const char *message)
{
    if (!tried) {
        update(message);
        tried = true;
        pc_startup_mark(window ? "fighter_status_shown" : "fighter_status_unavailable", nullptr);
    } else if (window) {
        update(message);
    }
}

#if defined(_WIN32)
namespace {
constexpr wchar_t window_class[] = L"DefJamFighterStartup";
constexpr int width = 548, height = 166;

LRESULT CALLBACK status_proc(HWND handle, UINT msg, WPARAM wp, LPARAM lp)
{
    if (msg == WM_CLOSE || (msg == WM_KEYDOWN && wp == VK_ESCAPE)) {
        auto *close = reinterpret_cast<bool *>(GetWindowLongPtrW(handle, GWLP_USERDATA));
        if (close) *close = true;
        return 0;
    }
    return DefWindowProcW(handle, msg, wp, lp);
}
}

void StartupProgress::update(const char *message)
{
    if (!window) {
        HINSTANCE instance = GetModuleHandleW(nullptr);
        WNDCLASSW wc = {};
        wc.lpfnWndProc = status_proc;
        wc.hInstance = instance;
        wc.hCursor = LoadCursor(nullptr, IDC_ARROW);
        wc.lpszClassName = window_class;
        if (!RegisterClassW(&wc) && GetLastError() != ERROR_CLASS_ALREADY_EXISTS) return;
        auto handle = CreateWindowExW(0, window_class, L"Def Jam Recompiled",
            WS_CAPTION | WS_SYSMENU, (GetSystemMetrics(SM_CXSCREEN) - width) / 2,
            (GetSystemMetrics(SM_CYSCREEN) - height) / 2, width, height,
            nullptr, nullptr, instance, nullptr);
        if (!handle) return;
        SetWindowLongPtrW(handle, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&close_requested));
        window = handle;
        ShowWindow(handle, SW_SHOW);
    }
    HWND handle = static_cast<HWND>(window);
    MSG event;
    while (PeekMessageW(&event, handle, 0, 0, PM_REMOVE)) DispatchMessageW(&event);
    if (close_requested) message = closing;
    RECT bounds;
    GetClientRect(handle, &bounds);
    HDC dc = GetDC(handle);
    HBRUSH background = CreateSolidBrush(RGB(26, 28, 33));
    FillRect(dc, &bounds, background);
    DeleteObject(background);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, RGB(242, 242, 245));
    auto font = CreateFontW(-21, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
                           OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, DEFAULT_QUALITY,
                           DEFAULT_PITCH, L"Segoe UI");
    HGDIOBJ previous = SelectObject(dc, font);
    wchar_t text[256] = {};
    if (!MultiByteToWideChar(CP_UTF8, 0, message, -1, text, 256))
        lstrcpyW(text, L"Preparing fighter packs...");
    RECT label = {24, 18, bounds.right - 24, 82};
    DrawTextW(dc, text, -1, &label, DT_NOPREFIX | DT_WORDBREAK | DT_END_ELLIPSIS);
    SelectObject(dc, previous);
    DeleteObject(font);
    RECT track = {24, bounds.bottom - 34, bounds.right - 24, bounds.bottom - 22};
    HBRUSH gray = CreateSolidBrush(RGB(59, 63, 74));
    FillRect(dc, &track, gray);
    DeleteObject(gray);
    track.left += static_cast<LONG>((track.right - track.left - 88) * (pc_startup_now() % 1200) / 1200);
    track.right = track.left + 88;
    HBRUSH accent = CreateSolidBrush(RGB(108, 180, 243));
    FillRect(dc, &track, accent);
    DeleteObject(accent);
    ReleaseDC(handle, dc);
}

void StartupProgress::destroy()
{
    auto handle = static_cast<HWND>(window);
    had_focus = GetForegroundWindow() == handle;
    DestroyWindow(handle);
}

#else
void StartupProgress::update(const char *message)
{
    if (!host_posix_have_video()) return;
    struct Frame { StartupProgress &self; const char *message; } frame{*this, message};
    host_posix_call_on_main([](void *arg) {
        auto &frame = *static_cast<Frame *>(arg);
        auto &self = frame.self;
        constexpr float width = 576, height = 144, margin = 24, segment = 90;
        auto *window = static_cast<SDL_Window *>(self.window);
        auto *renderer = static_cast<SDL_Renderer *>(self.renderer);
        if (!window) {
            window = SDL_CreateWindow("Def Jam Recompiled", (int)width, (int)height,
                                      SDL_WINDOW_HIDDEN | SDL_WINDOW_HIGH_PIXEL_DENSITY);
            if (!window) return;
            renderer = SDL_CreateRenderer(window, "software");
            if (!renderer) { SDL_DestroyWindow(window); return; }
            SDL_SetRenderLogicalPresentation(renderer, (int)width, (int)height, SDL_LOGICAL_PRESENTATION_LETTERBOX);
            SDL_ShowWindow(window);
            SDL_RaiseWindow(window);
            self.window = window;
            self.renderer = renderer;
            host_posix_startup_events([](const SDL_Event *event, void *arg) {
                auto &progress = *static_cast<StartupProgress *>(arg);
                const SDL_WindowID id = SDL_GetWindowID(static_cast<SDL_Window *>(progress.window));
                if (event->type == SDL_EVENT_QUIT ||
                    (event->type == SDL_EVENT_WINDOW_CLOSE_REQUESTED && event->window.windowID == id) ||
                    (event->type == SDL_EVENT_KEY_DOWN && event->key.windowID == id && event->key.key == SDLK_ESCAPE))
                    progress.close_requested = true;
            }, &self);
        }
        const char *message = self.close_requested ? closing : frame.message;
        SDL_SetRenderDrawColor(renderer, 26, 28, 33, 255);
        SDL_RenderClear(renderer);
        SDL_SetRenderDrawColor(renderer, 242, 242, 245, 255);
        SDL_SetRenderScale(renderer, 2, 2);
        // The helper's stage messages are short. Wrap longer messages within two rows.
        constexpr size_t columns = 33;
        const char *remaining = message;
        for (int row = 0; row < 2 && *remaining; ++row) {
            size_t count = std::min(strlen(remaining), columns);
            if (strlen(remaining) > columns && row == 0) {
                while (count > 0 && remaining[count] != ' ') --count;
                if (!count) count = columns;
            }
            char line[columns + 1] = {};
            memcpy(line, remaining, count);
            if (row == 1 && remaining[count]) memcpy(line + count - 3, "...", 3);
            SDL_RenderDebugText(renderer, margin / 2, 12.f + row * 12.f, line);
            remaining += count;
            while (*remaining == ' ') ++remaining;
        }
        SDL_SetRenderScale(renderer, 1, 1);
        SDL_FRect track = {margin, height - 38, width - 2 * margin, 9};
        SDL_SetRenderDrawColor(renderer, 59, 63, 74, 255);
        SDL_RenderFillRect(renderer, &track);
        track.x += (track.w - segment) * (float)(pc_startup_now() % 1200) / 1200.f;
        track.w = segment;
        SDL_SetRenderDrawColor(renderer, 108, 180, 243, 255);
        SDL_RenderFillRect(renderer, &track);
        SDL_RenderPresent(renderer);
    }, &frame);
}

void StartupProgress::destroy()
{
    host_posix_call_on_main([](void *arg) {
        auto &self = *static_cast<StartupProgress *>(arg);
        had_focus = SDL_GetKeyboardFocus() == static_cast<SDL_Window *>(self.window);
        host_posix_startup_events(nullptr, nullptr);
        SDL_DestroyRenderer(static_cast<SDL_Renderer *>(self.renderer));
        SDL_DestroyWindow(static_cast<SDL_Window *>(self.window));
    }, this);
}
#endif

} // namespace

extern "C" int pc_startup_progress_had_focus(void) { return had_focus; }

extern "C" int pc_startup_progress_tick(const char *message)
{
    static std::optional<StartupProgress> window;
    if (message) {
        if (!window) window.emplace();
        window->tick(message);
        return 0;
    }
    if (!window) return 0;
    const bool quit = window->finish();
    window.reset();
    return quit;
}
