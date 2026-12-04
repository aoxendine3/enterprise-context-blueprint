# Temp, Log, and Artifact Path Policy

## Objective
- All temporary files, logs, and generated artifacts must reside **inside the SSOT Agentic Brain project directory**.
- The `~/.gemini` hierarchy is to be treated as corrupt and **no writes** should target it.

## Implementation
1. **Environment Variable**
   ```bash
   export TMPDIR="$(pwd)/tmp"
   mkdir -p "$TMPDIR"
   ```
   Include this in any script that may create temporary files.
2. **Wrapper Script** (`ops/scripts/set_local_tmp.sh`)
   ```bash
   #!/usr/bin/env bash
   set -e
   PROJECT_ROOT="$(git rev-parse --show-toplevel)"
   export TMPDIR="${PROJECT_ROOT}/tmp"
   mkdir -p "${TMPDIR}"
   echo "TMPDIR set to ${TMPDIR}"
   ```
   Make executable with `chmod +x ops/scripts/set_local_tmp.sh`.
3. **Audit Write Guard** (`ops/scripts/audit_write.sh`)
   ```bash
   #!/usr/bin/env bash
   # Block any attempt to write inside $HOME/.gemini
   for arg in "$@"; do
       if [[ "$arg" == *"$HOME/.gemini"* ]]; then
           echo "Write to .gemini is prohibited by policy" >&2
           exit 1
       fi
   done
   exec "$@"
   ```
   Use as `ops/scripts/audit_write.sh <command>`.
4. **Integrate into Existing Scripts**
   - Prefix calls to `agent_speak.sh`, test runners, etc., with the wrapper:
     ```bash
     ops/scripts/set_local_tmp.sh && ./ops/scripts/agent_speak.sh "..."
     ```
   - Or invoke via the guard when a command may touch the home directory:
     ```bash
     ops/scripts/audit_write.sh ./ops/scripts/agent_speak.sh "..."
     ```
5. **Documentation**
   - Add this policy description to `docs/plans/temp_policy.md` (this file) and reference it in the project README.

## Verification
- `echo test > tmp/check.txt` → should succeed.
- `ops/scripts/set_local_tmp.sh && echo "audio test" > tmp/audio.log` → creates file in `tmp/`.
- `echo fail > ~/.gemini/test.txt` → blocked by `audit_write.sh`.

## Persistence
- This file is stored within the project and will be part of version control.
- Future tooling should honor the `TMPDIR` setting and the audit script to enforce the rule.
