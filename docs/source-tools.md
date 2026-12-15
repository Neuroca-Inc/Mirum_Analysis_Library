# Connect local analysis tools

Nexus discovers optional scripts in a separate folder named `Nexus_Tools` beside the application. For a different location, export `MIRUM_SOURCE_TOOLS` with its absolute path. This folder contains the scripts and a `TOOLS.sha256` manifest with one lowercase SHA-256 digest, two spaces and a relative file path per line. Keep inputs and results separate from both folders.

Run these commands from Nexus before starting a study.

```sh
python3 -B -m mirum_analysis source verify
python3 -B -m mirum_analysis source list
```

A zero count means the optional folder is absent. The 34 built-in analysis actions work independently. Verification checks missing, changed and unlisted files. Only install scripts from a source you trust.

In the desktop, open **Original tools** and select a script to inspect it. The browser launcher also shows its arguments and input paths. The standalone dashboard reads a local manifest through **Original tools → Browse commands offline**. That view lists commands without running them.

Use `mirum-analysis source info TOOL_ID` for supported flags. Use `mirum-analysis source run TOOL_ID --work NEW_FOLDER -- ARGUMENTS` to execute one command. A script with fixed relative inputs can expose exact path bindings. Pass `--map ./inputs/bundle.zip=/path/to/input.zip` before the argument separator for a tool listing that input. Relative destinations resolve under the new work directory.

Linux execution uses bubblewrap with read-only inputs, an isolated network namespace and a writable output directory. The job records the tool digest, input bindings, command arguments, return code and logs. Review the script and install its dependencies before execution.
