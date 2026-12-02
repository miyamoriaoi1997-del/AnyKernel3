#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
root=$(pwd -P)
data=$root/data/xiaomi17
recipe=$data/r18
out=$root/release
work=$(mktemp -d "${RUNNER_TEMP:?}/nova92.XXXXXXXX")
mkdir "$out" "$work/src"
cd "$work/src"
ack=ea16424de1900583be7e32ab3a897f231116196a
repo_rev=97dc5c1bd9527c2abe2183b16a4b7ef037dc34a7
ak3_rev=41f04bdb4ee30a44e429c2c1131d5e8bb32b15f1
manifest=$data/manifest_16995534.xml
printf '%s  %s\n' acdaaae89e5f604e17c7b16f984ca5985f138edc0c5ba6fd3c42157835d1785f "$manifest" | sha256sum -c -
repo=$work/repo
curl -fsSL --retry 3 "https://gerrit.googlesource.com/git-repo/+/$repo_rev/repo?format=TEXT" | base64 -d > "$repo"
printf '%s  %s\n' 6cba294d6218bbd4a1500598207b3979c752c7a122aef9429e4d7fef688833b5 "$repo" | sha256sum -c -
chmod +x "$repo"
git config --global user.name 'Nova CI'
git config --global user.email 'nova-ci@users.noreply.github.com'
"$repo" init -u "file://$manifest" --standalone-manifest --no-use-superproject --depth=1 --repo-rev=v2.54
test "$(git -C .repo/repo rev-parse HEAD)" = "$repo_rev"
"$repo" sync -c --no-tags --no-use-superproject --fail-fast -j4 --retry-fetches=3
"$repo" manifest -r -o "$out/resolved.xml"
python3 "$recipe/verify_manifest.py" "$manifest" "$out/resolved.xml"
test "$(git -C common rev-parse HEAD)" = "$ack"
grep -Fx 'SUBLEVEL = 92' common/Makefile
grep -Fx 'KMI_GENERATION=6' common/build.config.constants
for p in sfi-tag-limit sfi4-userdata ufs-fast-discard nova-lz4p-crypto nova-lz4p-tail-bounds nova-lz4p-default task-slot3 tegra-mc-compat; do
  git -C common apply --check --whitespace=error "$data/$p.patch"
  git -C common apply --whitespace=error "$data/$p.patch"
  (cd "$data" && sha256sum "$p.patch") >> "$out/patches.sha256"
done
# CIFS selects built-in netfs. Kleaf must no longer require that standalone module.
test "$(grep -Fc '"fs/netfs/netfs.ko",' common/modules.bzl)" = 1
sed -i '/"fs\/netfs\/netfs\.ko",/d' common/modules.bzl
cp "$recipe/nova.fragment" common/arch/arm64/configs/nova.fragment
tools/bazel build --config=stamp --repo_manifest="$(pwd -P):$out/resolved.xml" --defconfig_fragment=//common:arch/arm64/configs/nova.fragment //common:kernel_aarch64
kout=bazel-bin/common/kernel_aarch64
image=$kout/Image
common/scripts/extract-ikconfig "$image" > "$out/effective.config"
while IFS= read -r setting; do grep -Fx "$setting" "$out/effective.config" >/dev/null || { echo "Missing $setting" >&2; exit 1; }; done < "$recipe/nova.fragment"
if grep -Eq '^CONFIG_.*(KSU|SUSFS).*=[ym]$' "$out/effective.config"; then exit 1; fi
grep -aoE 'Linux version 6\.12\.92-android16-6([- ][^[:cntrl:]]*)' "$image" > "$out/version.txt"
for marker in 'Nova SFI4 userdata queue' 'ufs_unmap_max_descriptors' 'Nova selected lz4p at ZRAM module init' lz4p-nova; do
  grep -aFq "$marker" "$image"
done
test -s "$kout/vmlinux.symvers"
cp "$kout/vmlinux.symvers" "$out/vmlinux.symvers"
cp "$manifest" "$out/"
git init -q "$work/ak3"
git -C "$work/ak3" fetch -q --depth=1 https://github.com/osm0sis/AnyKernel3.git "$ak3_rev"
git -C "$work/ak3" checkout -q --detach FETCH_HEAD
test "$(git -C "$work/ak3" rev-parse HEAD)" = "$ak3_rev"
python3 "$recipe/package.py" "$work/ak3" "$image" "$out/Nova-6.12.92-stock-AK3.zip"
printf '%s  Image\n' "$(sha256sum "$image" | cut -d' ' -f1)" > "$out/abi-image.sha256"
printf 'workflow=%s\nrun=%s\nattempt=%s\nack=%s\nak3=%s\nrepo=%s\n' "$GITHUB_SHA" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" "$ack" "$ak3_rev" "$repo_rev" > "$out/build.txt"
(cd "$out" && sha256sum * > SHA256SUMS && sha256sum -c SHA256SUMS)
