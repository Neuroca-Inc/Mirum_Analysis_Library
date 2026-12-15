#pragma once
// Compact views of ring-backed signals. No stored sample survives its ring.
// Tick buckets are anchored at zero, so advancing one tick only adds to the
// right-hand bucket and, at most, discards one bucket from the left.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <deque>
#include <limits>
#include <string>
#include <vector>

namespace nx::monitor {
struct Bucket {
    int64_t key, first, last;
    uint64_t first_seq;
    double low, high, end;
    bool gap;
};

struct Trace {
    uint64_t seq = 0;
    int span = 0, width = 0;
    std::deque<Bucket> columns;
    bool pending_gap = false;
    int64_t key(int64_t tick) const { return tick * width / span; }

    void begin(int ticks, int pixels, uint64_t oldest, uint64_t head) {
        pixels = std::max(1, std::min(ticks, pixels));
        if (span != ticks || width != pixels || seq > head || seq+1 < oldest) {
            columns.clear();
            pending_gap = false;
            span = ticks;
            width = pixels;
            seq = std::max<uint64_t>(oldest ? oldest-1 : 0, head > uint64_t(span) ? head-span : 0);
        }
        while (!columns.empty() && columns.front().first_seq < oldest) columns.pop_front();
    }

    void sample(uint64_t s, int64_t tick, double value) {
        seq = s;
        if (tick < 0 || !std::isfinite(value)) {
            pending_gap = true;
            return;
        }
        int64_t k = key(tick);
        if (!columns.empty() && tick < columns.back().last) columns.clear();
        while (!columns.empty() && columns.front().key <= k-width) columns.pop_front();
        if (columns.empty() || columns.back().key != k) {
            bool gap = pending_gap || (!columns.empty() && columns.back().last+1 < tick);
            columns.push_back({k,tick,tick,s,value,value,value,gap});
        } else {
            auto& b = columns.back();
            b.low = std::min(b.low, value);
            b.high = std::max(b.high, value);
            b.end = value;
            b.last = tick;
            b.gap = b.gap || pending_gap;
        }
        pending_gap = false;
    }
};

inline constexpr std::array<const char*,9> surfaces = {
    "Heat","Cold","Excitation","Inhibition","Void ray","Memory ray","Frontier","Cycle","Sentinel"
};

// A map contains *only the latest state*, never an event history. Above
// 65,536 neurons read a user-selected page. Missing observations have no
// inferred value, including after attaching to an already overwritten ring.
struct Cell {
    double value = 0;
    int64_t when = -1;
    double read(double retention, int64_t now) const {
        if (when < 0 || now < when) return std::numeric_limits<double>::quiet_NaN();
        return now == when ? value : value * std::pow(retention, now - when);
    }
};
struct MapState {
    static constexpr int page_size = 65536;
    std::array<std::vector<Cell>,9> cells;
    std::array<double,9> retention{};
    int population = 0, offset = 0, size = 0;
    int64_t tick = -1, since = -1;
    uint64_t seq = 0;
    bool partial = false;
    void reset(int n, int first, bool missing) {
        population = n;
        offset = std::clamp(first, 0, std::max(0, n-1));
        size = std::min(page_size, n-offset);
        partial = missing;
        since = tick = -1;
        for (auto& surface : cells) surface.assign(size, Cell{});
    }
    void update(int k, int node, double value, int64_t when) {
        if (k>=0 && k<9 && node>=offset && node-offset<size && std::isfinite(value))
            cells[k][node-offset] = {value,when};
    }
};
} // namespace nx::monitor
