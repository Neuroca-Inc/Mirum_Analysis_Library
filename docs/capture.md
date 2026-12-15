# Recording integrity and queued input

Use the two read-only companions on closed native Mirum rc.2 recordings. Place each export outside its recording and the software directory. The capture route takes a single session in a run directory. The pending queue reader accepts one or more recording roots and requires h5py for HDF5 boundaries. Compressed Zstandard streams require zstandard.

```sh
python -m mirum_analysis.capture "$RUN" "$OUT/actions"
python -m mirum_analysis.pending "$RUN"
```

Capture reads earlier journal parts in order, then the live tail, hashing both the file and decoded bytes. It requires one session, one finite firing_var and one pulse count per tick, count agreement with actual pulse IDs, one aperture row and one completed motor clock per tick and one session completion. It joins release and witness to UTD by motor_trace_id and compares payloads without host timing and record type. It then compares keyboard events to the output embedded in each reafference pair. This contract is specific to the sphere and keyboard configuration. A valid empty output yields zero. A partial chain blocks completion. Check receipt.json before using any export. The file utd_events.jsonl copies the original UTD motor rows byte for byte including timestamps. The source_rows.jsonl line map uses one-based row numbers within each source part. These are motor records with the rc.2 schema. Keep them separate from legacy text logs. Duplicate IDs, clock gaps and misaligned channels are errors. The joins cannot detect a complete action chain absent from every source.

Pending independently reconstructs accepted minus polled sensory inputs at each saved next-tick boundary. It verifies order, ID and the complete payload against the HDF5 sensory descriptor. A continuation starts with its inherited queue. An unfinished queue at a recording boundary is valid. A missing last checkpoint, reordered item, lost observation or changed payload fails. Inspect the tick and receptor IDs in the returned JSON alongside the motor journal.
