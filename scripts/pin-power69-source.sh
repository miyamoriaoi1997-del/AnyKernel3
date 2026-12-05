#!/usr/bin/env bash
# Reproduce the resolved sources recorded in standby-sources.txt of run 47341586434.
set -euo pipefail
[[ "$GITHUB_REF_NAME" == nihilys-boeffla-beta1 ]] || exit 0
repo=$1
case "${repo##*/}" in
  KernelSU)           revision=ff3502b14d701d4151d8d77caa8360ceca1a1967 ;;
  AnyKernel3)         revision=e1e9dce98430c5c6f231f7094a8c7f4ecaf50948 ;;
  kernel_patches)     revision=70c394f16d82b0f85a4f07617630d82dde6d203c ;;
  susfs4ksu)          revision=6fad341f99050199f34c523ab0605e0a6395f0e6 ;;
  kernel-build-tools) revision=b46264b70e3cdf70d08c9ae2df6ea3002b242ebc ;;
  mkbootimg)          revision=f5c284e8998dd8a085cf027bb518b6c2b84cf744 ;;
  SukiSU_patch)       revision=4ee085a39e3c95e44c9cac7af040e83bf926e6fa ;;
  Action-Build)       revision=af51d063a8d685d95609980116d6ed4fc82b43ae ;;
  *) echo "Unknown Power69 source: $repo" >&2; exit 1 ;;
esac
if [[ $(git -C "$repo" rev-parse HEAD) != "$revision" ]]; then
  git -C "$repo" cat-file -e "$revision^{commit}" 2>/dev/null || git -C "$repo" fetch --depth=1 origin "$revision"
  git -C "$repo" checkout --detach "$revision"
fi
[[ $(git -C "$repo" rev-parse HEAD) == "$revision" ]]
