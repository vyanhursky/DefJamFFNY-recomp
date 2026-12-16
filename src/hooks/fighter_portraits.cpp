#include "fighter_portraits.h"
#include "kernel/nv2a_portrait.h"
#include "texture_pack.h"

#include <array>
#include <chrono>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

extern "C" std::ptrdiff_t xbox_GetMemoryOffset(void);

namespace {
namespace fs = std::filesystem;
constexpr uint32_t PaletteBytes = 256 * 4;
constexpr uint32_t CacheSlots = 128;
constexpr uint32_t RamBytes = 0x04000000;
constexpr uint32_t ContiguousAlias = 0x80000000;
fs::path cache_dir;
bool trace;


const uint8_t *guest_bytes(uint32_t va, uint32_t bytes)
{
    const uint32_t physical = va >= ContiguousAlias ? va - ContiguousAlias : va;
    if (physical < 0x10000 || physical >= RamBytes || bytes > RamBytes - physical)
        return nullptr;
    return reinterpret_cast<const uint8_t *>(xbox_GetMemoryOffset()) + va;
}

uint32_t guest_word(uint32_t va)
{
    uint32_t value = 0;
    if (const auto *bytes = guest_bytes(va, sizeof value))
        std::memcpy(&value, bytes, sizeof value);
    return value;
}

uint32_t expanded_edge(uint32_t edge)
{
    return edge * NV2A_PORTRAIT_SCALE;
}

size_t expanded_bytes(uint32_t edge)
{
    return size_t(expanded_edge(edge)) * expanded_edge(edge) * 4;
}

fs::path cache_path(uint32_t edge, const uint8_t *indices, const uint8_t *palette)
{
    // The hash chooses a slot. Both native byte arrays are the actual identity.
    uint64_t hash = 14695981039346656037ull;
    for (uint32_t i = 0; i < edge * edge; ++i)
        hash = (hash ^ indices[i]) * 1099511628211ull;
    for (uint32_t i = 0; i < PaletteBytes; ++i)
        hash = (hash ^ palette[i]) * 1099511628211ull;
    // Mix all hash bits into the slot index.
    hash ^= hash >> 32;
    hash ^= hash >> 16;
    hash ^= hash >> 8;
    return cache_dir / (std::to_string(edge) + "-" + std::to_string(hash % CacheSlots) + ".bgra");
}

int load_portrait(const RecompTextureSource *source, uint8_t *bgra)
{
    try {
        const uint32_t edge = source->width;
        const auto *indices = static_cast<const uint8_t *>(source->data);
        const auto *palette = static_cast<const uint8_t *>(source->palette);
        const auto native_bytes = edge * edge;
        const auto hd_bytes = expanded_bytes(edge);
        std::ifstream file(cache_path(edge, indices, palette), std::ios::binary | std::ios::ate);
        if (!file || file.tellg() != std::streamoff(native_bytes + PaletteBytes + hd_bytes))
            return 0;
        std::array<uint8_t, 128 * 128 + PaletteBytes> key;
        file.seekg(0);
        if (!file.read(reinterpret_cast<char *>(key.data()), native_bytes + PaletteBytes) ||
            std::memcmp(key.data(), indices, native_bytes) ||
            std::memcmp(key.data() + native_bytes, palette, PaletteBytes))
            return 0;
        return !!file.read(reinterpret_cast<char *>(bgra), hd_bytes);
    } catch (const std::exception &) {
        return 0;
    }
}
} // namespace

extern "C" void defjam_portraits_init(const char *data_root, const char *user_data)
{
    try {
        const char *texture_trace = std::getenv("RECOMP_TEXTURE_TRACE");
        trace = texture_trace && *texture_trace && *texture_trace != '0';
        if (data_root && *data_root)
            cache_dir = fs::u8path(data_root) / "cache" / "fighter-portraits-v1";
        else if (user_data && *user_data)
            cache_dir = fs::u8path(user_data).lexically_normal().parent_path() / "fighter-portraits-v1";
        if (cache_dir.empty())
            return;
        texture_pack_set_portrait_loader(load_portrait);
        std::error_code error;
        if (fs::is_directory(cache_dir, error)) {
            const fs::directory_iterator end;
            for (fs::directory_iterator file(cache_dir, error); !error && file != end; file.increment(error)) {
                if (file->path().extension() == ".bgra" && file->is_regular_file(error)) {
                    texture_pack_portrait_changed();
                    break;
                }
            }
        }
    } catch (const std::exception &) {
        cache_dir.clear();
    }
}

extern "C" void defjam_portrait_begin(uint32_t context, uint32_t descriptor)
{
    if (trace)
        std::fprintf(stderr, "[PORTRAITS] snapshot descriptor %08X at context %08X\n", descriptor, context);
    if (cache_dir.empty() || (descriptor != 0x00286508 && descriptor != 0x00286538))
        return;
    const uint32_t edge = guest_word(descriptor + 0x28);
    if ((edge != 32 && edge != 128) || edge != guest_word(descriptor + 0x2c))
        return;

    // Use the bitmap pointer and data placement that the stock quantizer reads.
    if (!guest_bytes(context, 0x0c))
        return;
    const uint32_t resource = guest_word(context + 8);
    if (!guest_bytes(resource, 0x44))
        return;
    const uint32_t manager = guest_word(resource + 0x40);
    if (!guest_bytes(manager, 0x1c))
        return;
    const uint32_t bitmap = guest_word(manager + 0x18);
    if (!guest_bytes(bitmap, 0x14))
        return;
    const uint32_t delta = (guest_word(bitmap + 0x0c) & 0x1000) ? guest_word(bitmap + 0x10) : 0x10;
    // The bitmap encodes a guest address. The NV2A method uses its physical offset.
    const uint32_t data = bitmap + delta;
    const uint32_t target = data >= ContiguousAlias ? data - ContiguousAlias : data;
    if (trace)
        std::fprintf(stderr, "[PORTRAITS] snapshot %ux%u bitmap %08X target %08X\n", edge, edge, bitmap, target);
    if (target < RamBytes && guest_bytes(target, edge * edge * 4))
        nv2a_portrait_begin(target, edge);
}

extern "C" void defjam_portrait_store(uint32_t edge, uint32_t indices_va, uint32_t palette_va)
{
    if (cache_dir.empty() || (edge != 32 && edge != 128))
        return;
    const auto native_bytes = edge * edge;
    const auto *indices = guest_bytes(indices_va, native_bytes);
    const auto *palette = guest_bytes(palette_va, PaletteBytes);
    if (!indices || !palette) {
        nv2a_portrait_take(edge, nullptr);
        return;
    }

    try {
        std::vector<uint8_t> bgra(expanded_bytes(edge));
        if (!nv2a_portrait_take(edge, bgra.data())) {
            if (trace)
                std::fprintf(stderr, "[PORTRAITS] no expanded raster for %ux%u copy\n", edge, edge);
            return;
        }

        std::error_code error;
        fs::create_directories(cache_dir, error);
        if (error)
            return;
        const auto path = cache_path(edge, indices, palette);
        auto temporary = path;
        temporary += "." + std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()) + ".tmp";
        std::ofstream file(temporary, std::ios::binary);
        file.write(reinterpret_cast<const char *>(indices), native_bytes);
        file.write(reinterpret_cast<const char *>(palette), PaletteBytes);
        file.write(reinterpret_cast<const char *>(bgra.data()), bgra.size());
        file.close();
        if (file)
            fs::rename(temporary, path, error);
        if (!file || error) {
            fs::remove(temporary, error);
            return;
        }
        texture_pack_portrait_changed();
        std::fprintf(stderr, "[PORTRAITS] saved %ux%u\n", expanded_edge(edge), expanded_edge(edge));
    } catch (const std::exception &) {
        nv2a_portrait_take(edge, nullptr);
    }
}
