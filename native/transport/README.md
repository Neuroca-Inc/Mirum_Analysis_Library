# Nexus transport

The launcher creates a private directory for a single run under `/dev/shm`.
Each feed has one bounded shared mapping. The tap publishes, the GUI reads
and a separate process writes the original rows to permanent JSONL journals.
Readers have independent cursors. An open display can disappear without
changing the publication path.

## Build and verify

From the distribution root, in the runtime's Python environment, run

```sh
make -C native/transport check-schema
make -C native/transport
python3 -B tests/test_ring.py
```

The build produces `native/build/nexus-writer` and
`native/build/libnexus-ring.so`. For a separate output directory, pass
`BIN=/absolute/path` to make and export the same path as `NEXUS_BIN`.
The ABI requires Linux, a little-endian CPU and lock-free 64-bit atomics.

## Size the buffer

`size_mb` is the total shared mapping budget in MiB. It accepts whole
numbers from 8 through 4096, default 48. Free tmpfs capacity and system
memory determine which budgets are usable. The launcher reserves storage
up front. The budget covers the rings, including the message channel.
The application, Python runtime, checkpoint captures and disk writer use
additional memory.

Each mapping contains a 192-byte header, a circular array of typed slots
and a circular byte area for complete, variable-length JSON rows.
The budget first reserves 512 KiB each for commands and chat. The schema's
weights divide the rest. The typed array gets at most one third of each
mapping's available space and the slot count is capped per stream.

| Feed | Typed slots at 48 MiB | Raw bytes at 48 MiB |
|---|---:|---:|
| Telemetry | 3,186 | 1,478,394 |
| Bus | 4,096 | 12,586,652 |
| Maps | 4,096 | 3,960,279 |
| Pulses | 4,096 | 18,071,228 |

At 50,000 bytes per bus row the example retains 251 complete rows and
4,096 summaries. Actual row sizes vary. Choose enough space for the
largest row and for records arriving while the journal writer is busy.
`Transport.capacity(stream)` returns both limits. The journal receipt
also reports the limits, byte totals and counts for the actual session.

## Publication and history

Sequences start at 1. `Ring::head()` returns the last published sequence,
zero while empty. `oldest()` and `raw_oldest()` give the current start
of typed and full-row retention respectively. `summary()` reads scalar
fields and the tick. Missing scalar fields are NaN. `read()` also copies
the full JSON. A false return means the requested record was unavailable.
Use a fresh cursor and show the break in coverage.

The publisher marks a slot busy before reuse and reserves the byte range
before either part of a wrapped copy. The last and first markers become
the same even sequence when the slot is complete. Only then does the head
advance. Readers verify both markers and byte retention after copying.
Overwritten or incomplete records fail the check. The normal publisher
never acquires a reader lock, waits for acknowledgement or issues a
filesystem operation. JSON encoding and the boundary copy still consume
tick time. The original observation list is encoded once for the pulse and
bus records. Each journal gets its own complete row.

The writer starts before tick publication. It batches writes across all
feeds and flushes active streams periodically. `Transport.flush()` is an
explicit visibility barrier for external analysis. Normal close drains,
flushes and calls `fsync`, then releases the shared mappings. Empty stream
files are removed. Names use the Germ prefix and the session UTC stamp.

- The `journal_status` JSON records published, written and lost rows for
  each stream. `complete` covers transport delivery. Runtime completion
  and scientific checks have separate receipts.
- A lagging writer records missed inclusive sequence ranges in
  `journal_gaps` JSONL, returns failure and leaves recoverable rows intact.
  An oversized single row raises a buffer error with the required size.
  Both conditions invalidate a claim of complete capture.
- A killed writer or failed disk write causes a failed close. A missing
  or empty journal receipt also means the capture lacks confirmation.
- On an unexpected launcher disconnect, a surviving writer seals the
  message channel, drains readable records, marks an unclean exit and
  unlinks the mappings. Abrupt termination of both processes can leave a
  private directory until cleanup or reboot.

## Messages and schema changes

The reverse `commands` ring holds up to 64 commands within its byte limit.
A full, busy or sealed channel rejects a send without overwriting a pending
message. Only senders and the final seal arbitrate with a file lock.
The input hook consumes accepted commands in order. `seal()` closes the
channel to new sends and returns all accepted pending commands for the
last boundary.

Edit `schema.json` and run `make -C native/transport schema` to regenerate
`schema.hpp` and `mirum_analysis/_ring_schema.py`. Rebuild both the GUI
and the transport afterwards. All three clients check the layout digest.
The JSON payload preserves nested runtime fields independent of the typed
plot columns. Direct NumPy views describe the slot layout for inspection
of stable data. Use the C++ snapshot methods to read concurrent updates.

