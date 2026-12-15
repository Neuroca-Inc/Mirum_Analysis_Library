// Minimal C ABI for ctypes. Native publication uses the same memory-ordering
// operations as UI and disk reads. Each handle belongs to one tick thread.
#include "ring.hpp"
#include <memory>

namespace {
using namespace nexus;
thread_local std::string error;
struct Handle {
    Ring ring;
    Record record;
    Handle(const char* dir, const char* stream, unsigned mb) : ring(dir, stream, true, mb) {}
};

template<class F>
int run(F operation) {
    try { return operation(); }
    catch (const std::exception& e) { error = e.what(); return -1; }
}
}

extern "C" {
uint64_t nx_abi() { return nexus::schema::tag; }
const char* nx_error() { return error.c_str(); }

Handle* nx_open(const char* dir, const char* stream, unsigned mb) {
    try { return new Handle(dir, stream, mb); }
    catch (const std::exception& e) { error = e.what(); return nullptr; }
}
void nx_close(Handle* h) { delete h; }
int nx_publish(Handle* h, int64_t tick, const char* data, size_t size, const double* metrics, unsigned width) {
    return run([&]{ return h->ring.publish(tick, {data, size}, metrics, width); });
}
int nx_send(Handle* h, const char* data, size_t size) {
    return run([&]{ return h->ring.send({data, size}); });
}
int nx_seal(Handle* h) { return run([&]{ h->ring.seal(); return 1; }); }

int nx_receive(Handle* h, const char** data, size_t* length) {
    return run([&]{
        auto next = h->ring.acknowledged() + 1;
        if (next > h->ring.head()) return 0;
        if (!h->ring.read(next, h->record)) throw std::runtime_error("Damaged Nexus message");
        *data = h->record.json.c_str();
        *length = h->record.json.size();
        h->ring.acknowledge(next);
        return 1;
    });
}

int nx_request(Handle* h) { return run([&]{ h->ring.request_flush(); return 1; }); }
uint64_t nx_flushed(Handle* h) { return h->ring.flushed(); }
uint64_t nx_head(Handle* h) { return h->ring.head(); }
uint64_t nx_dropped(Handle* h) { return h->ring.dropped(); }
uint64_t nx_capacity(Handle* h) { return h->ring.capacity(); }
uint64_t nx_arena(Handle* h) { return h->ring.arena_size(); }
}

