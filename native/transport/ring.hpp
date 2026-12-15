// Linux, single producer and independent consumers. Raw UTF-8 and typed
// summaries have separate retention horizons within the same bounded map.
#pragma once
#include "schema.hpp"
#include <algorithm>
#include <array>
#include <cerrno>
#include <cstring>
#include <fcntl.h>
#include <limits>
#include <stdexcept>
#include <string>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace nexus {
static_assert(__atomic_always_lock_free(8, nullptr), "Nexus needs lock-free 64-bit atomics");
static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "Nexus ABI requires little endian");

namespace detail {
inline uint64_t load(const uint64_t& x) { return __atomic_load_n(&x, __ATOMIC_ACQUIRE); }
inline void put(uint64_t& x, uint64_t y) { __atomic_store_n(&x, y, __ATOMIC_RELEASE); }
// Publish invalidation BEFORE replacing bytes. A release store alone would
// order only earlier operations. Readers pair this with a post-copy fence.
inline void invalidate(uint64_t& x, uint64_t y) { __atomic_store_n(&x, y, __ATOMIC_SEQ_CST); }
inline void fence() { __atomic_thread_fence(__ATOMIC_SEQ_CST); }

constexpr uint64_t magic = 0x31474e495258454eULL; // NEXRING1
struct alignas(64) Header {
    uint64_t signature, abi, index, capacity, stride, arena, reserved0, reserved1;
    alignas(64) uint64_t head; uint64_t reserved_bytes, sealed, requested;
    alignas(64) uint64_t acknowledged; uint64_t dropped, flushed;
};
static_assert(sizeof(Header) == 192);
struct Slot { uint64_t begin; int64_t tick; uint64_t end_byte, size; };
static_assert(sizeof(Slot) == 32);
inline std::vector<std::string> names(const schema::Stream* s) {
    std::vector<std::string> out;
    if (s) for (unsigned i = 0; i < s->width; ++i) out.emplace_back(s->metrics[i].name);
    return out;
}
} // namespace detail

struct Record {
    int64_t tick = -1;
    std::string json;
    const schema::Stream* stream = nullptr;
    std::array<double, schema::max_metrics> values{};
    std::vector<std::string> fields() const { return detail::names(stream); }
    double get(std::string_view name) const {
        if (name == "tick") return static_cast<double>(tick);
        if (stream) for (unsigned i = 0; i < stream->width; ++i)
            if (name == stream->metrics[i].name) return values[i];
        return std::numeric_limits<double>::quiet_NaN();
    }
};

class Ring {
    int fd_ = -1;
    detail::Header* h_ = nullptr;
    size_t size_ = 0, slots_ = 0, bytes_ = 0;
    char* base_ = nullptr;
    char* arena_ = nullptr;
    const schema::Stream* s_;
    bool commands_, writable_;

    detail::Slot* slot(uint64_t seq) const {
        return reinterpret_cast<detail::Slot*>(base_ + sizeof(*h_) + ((seq - 1) % slots_) * s_->stride);
    }
    uint64_t& finish(detail::Slot* p) const {
        return *reinterpret_cast<uint64_t*>(reinterpret_cast<char*>(p) + s_->stride - 8);
    }
    void cleanup() noexcept {
        if (base_) ::munmap(base_, size_);
        if (fd_ != -1) ::close(fd_);
    }
    void check_writer() const {
        if (!writable_) throw std::runtime_error("Ring opened read-only");
    }
    bool snapshot(uint64_t seq, Record& out, bool include_json) const {
        if (!seq || seq > head()) return false;
        auto p = slot(seq);
        if (detail::load(p->begin) != seq * 2) return false;
        out.stream = s_;
        out.tick = p->tick;
        if (s_->width) std::memcpy(out.values.data(), p + 1, s_->width * sizeof(double));
        out.json.clear();
        uint64_t start = 0;
        if (include_json) {
            const auto length = p->size, end = p->end_byte;
            if (!length || length > bytes_ || length > end) return false;
            start = end - length;
            if (detail::load(h_->reserved_bytes) - start > bytes_) return false;
            const size_t pos = start % bytes_, first = std::min<size_t>(length, bytes_ - pos);
            out.json.assign(arena_ + pos, first);
            if (first < length) out.json.append(arena_, length - first);
        }
        detail::fence();
        return (!include_json || detail::load(h_->reserved_bytes) - start <= bytes_)
            && detail::load(finish(p)) == seq * 2 && detail::load(p->begin) == seq * 2;
    }

    // An oversized raw row still advances the sequence. Its empty payload is
    // visible as loss to every reader; the typed summary remains available.
    bool commit(int64_t tick, std::string_view data, const double* metrics) {
        const uint64_t seq = head() + 1;
        auto p = slot(seq);
        detail::invalidate(p->begin, seq * 2 + 1);
        const uint64_t start = detail::load(h_->reserved_bytes);
        const size_t length = data.size() > bytes_ ? 0 : data.size();
        detail::invalidate(h_->reserved_bytes, start + length);
        p->tick = tick;
        p->end_byte = start + length;
        p->size = length;
        if (s_->width) std::memcpy(static_cast<void*>(p + 1), metrics, s_->width * sizeof(double));
        const size_t pos = start % bytes_, first = std::min(length, bytes_ - pos);
        if (first) std::memcpy(arena_ + pos, data.data(), first);
        if (length > first) std::memcpy(arena_, data.data() + first, length - first);
        detail::put(finish(p), seq * 2);
        detail::put(p->begin, seq * 2);
        detail::put(h_->head, seq);
        return length != 0;
    }

public:
    // Default clients map observations read-only. Only the tap creates rings;
    // the sidecar uses write access to acknowledge consumed data.
    Ring(const std::string& directory, const std::string& stream,
         bool writable = false, unsigned create_mb = 0)
        : s_(schema::find(stream)), commands_(stream == "commands"),
          writable_(writable || commands_ || create_mb) {
        if (!s_) throw std::runtime_error("Unknown Nexus stream " + stream);
        const std::string path = directory + "/" + stream + ".ring";
        const int flags = (writable_ ? O_RDWR : O_RDONLY) | O_CLOEXEC | O_NOFOLLOW
                          | (create_mb ? O_CREAT | O_EXCL : 0);
        fd_ = ::open(path.c_str(), flags, 0600);
        if (fd_ < 0) throw std::runtime_error(path + ": " + std::strerror(errno));
        try {
            if (create_mb) {
                if (create_mb < 8 || create_mb > 4096) throw std::runtime_error("Invalid ring budget");
                size_ = (uint64_t(create_mb - 1) << 20) * s_->weight / schema::total_weight;
                if (commands_ || stream == "chat") size_ += 512 * 1024;
                // Reserve backing before mapping. Avoid a later SIGBUS on a
                // partly full tmpfs. Never truncate files a reader has mapped.
                int ec = ::posix_fallocate(fd_, 0, static_cast<off_t>(size_));
                if (ec) throw std::runtime_error("Cannot reserve " + path + ": " + std::strerror(ec));
            }
            struct stat st{};
            if (::fstat(fd_, &st) || !S_ISREG(st.st_mode) || st.st_uid != ::geteuid()
                || st.st_size < 4096 || st.st_size > (off_t(4) << 30))
                throw std::runtime_error("Invalid Nexus ring " + path);
            size_ = static_cast<size_t>(st.st_size);
            void* p = ::mmap(nullptr, size_, PROT_READ | (writable_ ? PROT_WRITE : 0), MAP_SHARED, fd_, 0);
            if (p == MAP_FAILED) throw std::runtime_error(path + ": " + std::strerror(errno));
            base_ = static_cast<char*>(p);
            h_ = static_cast<detail::Header*>(p);
            slots_ = std::min<size_t>(s_->capacity, (size_ - sizeof(*h_)) / (3 * s_->stride));
            bytes_ = size_ - sizeof(*h_) - slots_ * s_->stride;
            arena_ = base_ + size_ - bytes_;
            if (create_mb) {
                h_->abi = schema::tag; h_->index = s_->index; h_->capacity = slots_;
                h_->stride = s_->stride; h_->arena = bytes_;
                detail::put(h_->signature, detail::magic);
            }
            if (detail::load(h_->signature) != detail::magic || h_->abi != schema::tag
                || h_->index != s_->index || h_->capacity != slots_ || !slots_
                || h_->stride != s_->stride || h_->arena != bytes_)
                throw std::runtime_error("Incompatible Nexus ring " + path);
        } catch (...) {
            cleanup();
            if (create_mb) ::unlink(path.c_str());
            throw;
        }
    }
    Ring(const Ring&) = delete;
    Ring& operator=(const Ring&) = delete;
    ~Ring() { cleanup(); }
    uint64_t head() const { return detail::load(h_->head); }
    uint64_t capacity() const { return slots_; }
    uint64_t arena_size() const { return bytes_; }
    uint64_t oldest() const { auto n = head(); return n > slots_ ? n - slots_ + 1 : 1; }
    // Locate the first full payload still retained, independently of the
    // fixed summary history. The writer may advance again before read().
    uint64_t raw_oldest() const {
        const auto last = head(), reserved = detail::load(h_->reserved_bytes);
        uint64_t lo = last > slots_ ? last - slots_ + 1 : 1, hi = last + 1;
        if (reserved <= bytes_) return lo;
        const uint64_t threshold = reserved - bytes_;
        while (lo < hi) {
            const auto mid = lo + (hi - lo) / 2;
            const auto p = slot(mid);
            if (detail::load(p->begin) != mid * 2) { lo = mid + 1; continue; }
            const auto start = p->end_byte - p->size;
            detail::fence();
            if (detail::load(p->begin) != mid * 2 || start < threshold) lo = mid + 1;
            else hi = mid;
        }
        return lo;
    }
    uint64_t dropped() const { return detail::load(h_->dropped); }
    uint64_t acknowledged() const { return detail::load(h_->acknowledged); }
    uint64_t requested() const { return detail::load(h_->requested); }
    uint64_t flushed() const { return detail::load(h_->flushed); }
    bool sealed() const { return detail::load(h_->sealed) != 0; }
    std::vector<std::string> fields() const { return detail::names(s_); }
    std::string unit(std::string_view field) const {
        if (field == "tick") return "tick";
        for (unsigned i = 0; i < s_->width; ++i)
            if (field == s_->metrics[i].name) return s_->metrics[i].unit;
        return {};
    }
    bool read(uint64_t seq, Record& out) const { return snapshot(seq, out, true); }
    bool summary(uint64_t seq, Record& out) const { return snapshot(seq, out, false); }
    bool publish(int64_t tick, std::string_view row, const double* metrics, unsigned width) {
        check_writer();
        if (commands_ || width != s_->width || (width && !metrics))
            throw std::runtime_error("Unexpected Nexus summary layout");
        return commit(tick, row, metrics);
    }
    void acknowledge(uint64_t seq, uint64_t lost = 0) {
        check_writer();
        detail::put(h_->dropped, lost);
        detail::put(h_->acknowledged, seq);
    }
    void request_flush() { check_writer(); detail::put(h_->requested, head()); }
    void mark_flushed() { check_writer(); detail::put(h_->flushed, acknowledged()); }

    // Only message senders arbitrate with each other. No polling or lock
    // acquisition on either the normal read or the tick publication path.
    bool send(std::string_view row) {
        if (!commands_ || row.empty() || row.size() > bytes_
            || row.find_first_of("\n\r") != std::string_view::npos) return false;
        if (::flock(fd_, LOCK_EX | LOCK_NB)) return false;
        const auto n = head(), ack = acknowledged();
        bool ok = !sealed() && n - ack < slots_;
        if (ok && n > ack) {
            auto pending = slot(ack + 1);
            const auto start = pending->end_byte - pending->size;
            ok = detail::load(h_->reserved_bytes) + row.size() - start <= bytes_;
        }
        if (ok) ok = commit(-1, row, nullptr);
        ::flock(fd_, LOCK_UN);
        return ok;
    }
    void seal() {
        if (!commands_) throw std::runtime_error("Expected command ring");
        while (::flock(fd_, LOCK_EX)) {
            if (errno != EINTR) throw std::runtime_error("Could not seal message channel");
        }
        detail::put(h_->sealed, 1);
        ::flock(fd_, LOCK_UN);
    }
};
} // namespace nexus

