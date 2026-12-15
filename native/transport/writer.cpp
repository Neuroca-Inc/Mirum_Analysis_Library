// Drain bounded shared memory independently of the app and the runtime.
// The private stdin pipe detects launcher death, even if the UI is detached.
#include "ring.hpp"
#include <chrono>
#include <cstdio>
#include <memory>
#include <poll.h>
#include <sstream>

namespace {
using namespace nexus;
using Clock = std::chrono::steady_clock;

class File {
    std::FILE* fp_ = nullptr;
    std::string path_;
    std::array<char, 65536> buffer_{};
    [[noreturn]] void fail() const { throw std::runtime_error(path_ + ": " + std::strerror(errno)); }
public:
    explicit File(const std::string& path) : path_(path) {
        fp_ = std::fopen(path.c_str(), "wxb");
        if (!fp_) fail();
        std::setvbuf(fp_, buffer_.data(), _IOFBF, buffer_.size());
    }
    ~File() { if (fp_) std::fclose(fp_); }
    File(const File&) = delete;
    void line(const std::string& raw) {
        if (std::fwrite(raw.data(), 1, raw.size(), fp_) != raw.size() || std::fputc('\n', fp_) == EOF) fail();
    }
    void flush() { if (std::fflush(fp_) || std::ferror(fp_)) fail(); }
    void finish(bool empty = false) {
        flush();
        if (!empty && ::fsync(::fileno(fp_))) fail();
        int rc = std::fclose(fp_);
        fp_ = nullptr;
        if (rc || (empty && ::unlink(path_.c_str()))) fail();
    }
};

struct Journal {
    Ring ring;
    std::string name;
    File stream;
    uint64_t next = 1, lost = 0, bytes = 0;
    Journal(const std::string& directory, const std::string& id, const std::string& path)
        : ring(directory, id, true), name(id), stream(path) {}
    void gap(File& losses, uint64_t until) {
        losses.line("{\"stream\":\"" + name + "\",\"first\":" + std::to_string(next)
                    + ",\"last\":" + std::to_string(until) + "}");
        lost += until - next + 1;
        next = until + 1;
    }
    // A busy stream cannot starve its neighbors.
    bool drain(Record& row, File& losses, bool periodic_flush) {
        const auto last = ring.head();
        const auto oldest = ring.oldest();
        if (next < oldest) gap(losses, oldest - 1);
        const uint64_t begin = bytes, first = next;
        while (next <= last && next - first < 256 && bytes - begin < 1024 * 1024) {
            if (ring.read(next, row)) {
                stream.line(row.json);
                bytes += row.json.size() + 1;
                ++next;
            } else {
                gap(losses, next);
            }
        }
        ring.acknowledge(next - 1, lost);
        if (ring.flushed() < next - 1 && (periodic_flush || ring.requested() > ring.flushed())) {
            stream.flush();
            ring.mark_flushed();
        }
        return next <= ring.head();
    }
    void finish(std::ostream& receipt) {
        stream.finish(next == 1);
        ring.mark_flushed();
        receipt << '"' << name << R"(":{"published":)" << next - 1
                << R"(,"written":)" << next - 1 - lost << R"(,"lost":)" << lost
                << R"(,"bytes":)" << bytes << R"(,"summary_slots":)" << ring.capacity()
                << R"(,"arena_bytes":)" << ring.arena_size() << '}';
    }
};

void cleanup_orphan(const std::string& dir) {
    for (const auto& s : schema::streams) ::unlink((dir + "/" + s.name + ".ring").c_str());
    ::rmdir(dir.c_str());
}

int write_loop(std::string dir, std::string output, std::string prefix, std::string stamp) {
    ::umask(0077);
    if (prefix.find('/') != std::string::npos || stamp.find('/') != std::string::npos)
        throw std::runtime_error("Invalid journal path component");
    auto path = [&](const std::string& kind, const std::string& ext = ".jsonl") {
        return output + "/" + prefix + "_" + kind + "_" + stamp + ext;
    };
    Ring commands(dir, "commands");
    std::vector<std::unique_ptr<Journal>> journals;
    for (const auto& s : schema::streams) if (std::string_view(s.name) != "commands")
        journals.push_back(std::make_unique<Journal>(dir, s.name, path(s.name)));
    File losses(path("journal_gaps"));
    File status(path("journal_status", ".json"));
    std::puts("ready");
    std::fflush(stdout);
    bool closing = false, orphan = false;
    auto previous = Clock::now();
    Record row;
    for (;;) {
        bool busy = false;
        const auto now = Clock::now();
        const bool flush = closing || now - previous >= std::chrono::milliseconds(125);
        if (flush) previous = now;
        for (auto& j : journals) busy |= j->drain(row, losses, flush);
        if (closing) {
            if (!busy) break;
            continue;
        }
        pollfd in{STDIN_FILENO, POLLIN, 0};
        int rc = ::poll(&in, 1, busy ? 0 : 2);
        if (rc < 0 && errno != EINTR) throw std::runtime_error("Writer control pipe failed");
        if (rc > 0) {
            char msg = 0;
            auto n = ::read(STDIN_FILENO, &msg, 1);
            if (n < 0 && errno == EINTR) continue;
            closing = true;
            orphan = n != 1 || msg != 'Q';
            commands.seal();
        }
    }
    std::ostringstream result;
    result << R"({"schema":"nexus.journals.v1","streams":{)";
    uint64_t total = 0;
    for (const auto& j : journals) {
        if (j != journals.front()) result << ',';
        j->finish(result);
        total += j->lost;
    }
    const auto pending = commands.head() - commands.acknowledged();
    const bool ok = !(total || orphan || pending);
    result << R"(},"lost":)" << total << R"(,"pending_messages":)" << pending
           << R"(,"unclean_exit":)" << (orphan ? "true" : "false")
           << R"(,"complete":)" << (ok ? "true" : "false") << '}';
    losses.finish(!total);
    status.line(result.str());
    status.finish();
    if (orphan) cleanup_orphan(dir);
    if (!ok) std::fprintf(stderr, "Incomplete journals: %llu lost records, %llu pending messages%s\n",
                          static_cast<unsigned long long>(total), static_cast<unsigned long long>(pending),
                          orphan ? ", launcher disconnected" : "");
    return ok ? 0 : 3;
}
} // namespace

int main(int argc, char** argv) {
    if (argc != 5) { std::fputs("Usage: nexus-writer rings session germ_prefix UTC\n", stderr); return 2; }
    try { return write_loop(argv[1], argv[2], argv[3], argv[4]); }
    catch (const std::exception& ex) { std::fprintf(stderr, "Journal writer: %s\n", ex.what()); return 1; }
}

