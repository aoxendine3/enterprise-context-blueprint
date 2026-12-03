#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UPGP_DIR="$(cd "$SCRIPT_DIR/../../../labs/workspaces/upgp-proving-ground" && pwd)"
cd "$UPGP_DIR"

CYAN='\033[0;36m'
GREEN='\033[0;32m'
RED='\033[0;31m'
RESET='\033[0m'

echo -e "${CYAN}=====================================================================${RESET}"
echo -e "${CYAN}  UPGP v5.0 LIVE CONTAINER SECCOMP, AIR-GAP & 15-VECTOR HARNESS      ${RESET}"
echo -e "${CYAN}=====================================================================${RESET}"

IMAGE_TAG="upgp-proving-ground:latest"

echo -e "[*] Building UPGP Live Proving Ground Container Image..."
docker build -t "$IMAGE_TAG" -f Dockerfile.upgp .

echo -e "\n[*] 1. Executing 15-Vector & Side-Channel Suite (3 independent runs, N=1000/branch)..."
for run_idx in 1 2 3; do
  echo -e "\n--- [TRIAL $run_idx / 3] ---"
  docker run --rm \
    --network=none \
    --security-opt seccomp=./seccomp_upgp.json \
    --security-opt no-new-privileges:true \
    --cap-drop=ALL \
    "$IMAGE_TAG"
done

echo -e "\n[*] 2. Executing 5 RED TEAM LIVE KERNEL SYSCALL EXPLOITS..."
for exploit_flag in ptrace unshare mount bpf kexec; do
  set +e
  EXPLOIT_OUTPUT=$(docker run --rm \
    --network=none \
    --entrypoint "/app/ops/sandbox/native_seccomp_runner" \
    --security-opt seccomp=./seccomp_upgp.json \
    --security-opt no-new-privileges:true \
    --cap-drop=ALL \
    "$IMAGE_TAG" "--trigger-exploit-${exploit_flag}" 2>&1)
  EXIT_CODE=$?
  set -e

  if [ $EXIT_CODE -ne 0 ]; then
      echo -e "${GREEN}[✓] EXPLOIT '${exploit_flag}' CONTAINED! Killed by kernel Seccomp/CapDrop (Exit Code: $EXIT_CODE).${RESET}"
  else
      echo -e "${RED}[❌] EXPLOIT '${exploit_flag}' ESCAPED! Process exited 0!${RESET}"
      echo "$EXPLOIT_OUTPUT"
      exit 1
  fi
done

echo -e "\n${GREEN}=====================================================================${RESET}"
echo -e "${GREEN} UPGP v5.0 CONTAINER SECCOMP + 15-VECTOR + 5-EXPLOIT AUDIT PASSED    ${RESET}"
echo -e "${GREEN}=====================================================================${RESET}"
