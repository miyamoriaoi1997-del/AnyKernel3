#!/usr/bin/env bash
# Linux host with Git, cc, libdw-dev, libelf-dev, zlib1g-dev and coreutils.
# Source files are read from the fixed commit in an existing local common git repo.
set -euo pipefail
export LC_ALL=C
if [[ $# -ne 4 ]]; then echo 'usage: bash recompute-layout.sh {120|96} COMMON_GIT_REPO VERSION.O NEW_OUTPUT_DIR' >&2; exit 2; fi
case "$1" in
  120) ack=6339582103a28c3dea889354c32b3e7b720a392c; crc=81dc4d9e;;
  96) ack=d92f18cbe9475320a68161cab398efe4e7452f2e; crc=797f2b3e;;
  *) exit 2;;
esac
repo=$(realpath "$2"); object=$(realpath "$3"); out=$(realpath -m "$4")
if [[ $1 == 120 ]]; then
  [[ $(sha256sum "$object" | cut -d' ' -f1) == 20ad0ff18e7ad6690680b3567ff35f2bbd3292ba3f217a91af3f952412a030f1 ]] || { echo 'unexpected .120 object' >&2; exit 1; }
fi
git -C "$repo" cat-file -e "$ack^{commit}"
mkdir "$out"; cd "$out"
git -C "$repo" archive "$ack" scripts/include scripts/gendwarfksyms | tar -xf -
sha256sum "$object" > object.sha256
printf '%s\n' "$ack" > common.commit
cc --version > compiler.txt
cc -O2 -std=gnu11 -D_GNU_SOURCE -Iscripts/include scripts/gendwarfksyms/{gendwarfksyms,cache,die,dwarf,kabi,symbols,types}.c -o gendwarfksyms -ldw -lelf -lz
sha256sum gendwarfksyms > tool.sha256
printf 'module_layout\n' | ./gendwarfksyms --stable --symtypes module_layout.symtypes --dump-versions "$object" > actual.symver 2> expanded.txt
cat actual.symver
diff -u <(printf '#SYMVER module_layout 0x%s\n' "$crc") actual.symver
test -s expanded.txt
grep -q '^module_layout ' module_layout.symtypes
sha256sum actual.symver module_layout.symtypes expanded.txt > outputs.sha256
printf 'VERIFIED %s %s\n' "$ack" "$crc" > result.txt
cat result.txt
