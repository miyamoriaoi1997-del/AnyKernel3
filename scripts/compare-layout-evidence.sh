#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
out="$GITHUB_WORKSPACE/build-logs/layout-evidence"
mkdir -p "$out"
base=bazel-bin/common/kernel_aarch64/kernel/module
cp "$base/version.o" "$out/baseline-version.o"
cp "$base/.version.o.cmd" "$out/baseline-version.o.cmd"
cp "$GITHUB_WORKSPACE/build-logs/standby-effective.config" "$out/baseline.config"
cp "$GITHUB_WORKSPACE/build-logs/standby-sources.txt" "$out/baseline.sources"
cd "$out"
echo '066f26ada014c8d675a7c57956225805501a774dedf2aa61e27309675e60d2f4  baseline.config' | sha256sum -c -
grep -Fx 'KernelSU ff3502b14d701d4151d8d77caa8360ceca1a1967' baseline.sources
grep -Fx 'susfs4ksu 6fad341f99050199f34c523ab0605e0a6395f0e6' baseline.sources
sudo apt-get install -y libdw-dev libelf-dev zlib1g-dev
helper="$GITHUB_WORKSPACE/scripts/recompute-layout.sh"
bash "$helper" 96 "$KERNEL_ROOT/common" baseline-version.o recomputed96
repo=miyamoriaoi1997-del/Nihily-AnyKernel3
artifact=15923890755
gh api "repos/$repo/actions/artifacts/$artifact" > candidate-artifact.json
jq -e '.workflow_run.id == 47495126591 and .name == "Module-version-intermediates"' candidate-artifact.json >/dev/null
gh api "repos/$repo/actions/artifacts/$artifact/zip" > "$RUNNER_TEMP/layout120.zip"
echo "82bc4683301a4b2eb3127b6b05e74b9288a0718463dde3a0ffb412af9f9bc057  $RUNNER_TEMP/layout120.zip" | sha256sum -c -
mkdir "$RUNNER_TEMP/layout120"
unzip -q "$RUNNER_TEMP/layout120.zip" -d "$RUNNER_TEMP/layout120"
mapfile -d '' -t objects < <(find "$RUNNER_TEMP/layout120" -type f -name '*version.o' -print0)
for obj in "${objects[@]}"; do
  if [[ $(sha256sum "$obj" | cut -d' ' -f1) == 20ad0ff18e7ad6690680b3567ff35f2bbd3292ba3f217a91af3f952412a030f1 ]]; then
    cp "$obj" candidate-version.o
    break
  fi
done
test -s candidate-version.o
# Fetch only the generator and its includes, in a separate partial repository.
upstream=https://android.googlesource.com/kernel/common
repo120="$RUNNER_TEMP/layout120-git"
git init -q "$repo120"
git -C "$repo120" remote add origin "$upstream"
git -C "$repo120" config remote.origin.promisor true
git -C "$repo120" config remote.origin.partialclonefilter blob:none
git -C "$repo120" fetch --depth=1 --filter=blob:none origin 6339582103a28c3dea889354c32b3e7b720a392c
bash "$helper" 120 "$repo120" candidate-version.o recomputed120
for file in expanded.txt module_layout.symtypes; do
  rc=0; diff -u "recomputed96/$file" "recomputed120/$file" > "$file.diff" || rc=$?
  test "$rc" = 1
done
sha256sum baseline-version.o baseline-version.o.cmd candidate-version.o *.diff > comparison.sha256
