# Working with the Mirum Analysis Library

Use this directory for read-only analysis of closed Mirum and legacy VDM recordings. Read README.md and docs/standard.md first. For each task pick an actual observable, inspect the run and identify its version and clock. Search START.html or `python -m mirum_analysis catalog TERM` for prior work before adding another implementation.

Use the native dispatcher. Keep recordings on their authorized work volume. Write results to a fresh sibling directory and verify the output against the original sources. Preserve declarations and raw inputs. A report can expose filenames and experimental metadata. Keep it private unless Justin asks to share it.

Look up the actual prior instrument and the correction record in docs/validation.md. Separate current motor observations from old speech readouts. Preserve each measurement unit, clock, control arm and sampling boundary. Check the warnings and exclusions. Describe interventions at the scope of the control. Inspect the complete tables when making numerical claims.

For code changes, add tests and a native evidence example, then run the commands in docs/reproduce.md. Keep original file bytes and historical formulations intact. A new instrument must document the input coordinate system, validation, scope, failure conditions, null or control where appropriate, replay and change history. An analysis job does not authorize a runtime or registry update.
