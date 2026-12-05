"""Run after SFI4 source preparation, before its normal Kleaf build.
Usage: python3 enable-regalloc.py COMMON_DIR KLEAF_CLANG_BINARY
"""
import argparse
import pathlib
import re
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('common', type=pathlib.Path)
parser.add_argument('clang', type=pathlib.Path)
parser.add_argument('--oryon-1', action='store_true', help='Use the r547379 compiler selected for the Kleaf target and enable both experiments')
parser.add_argument('--sublevel', type=int, choices=(69, 96, 120), default=69,
                    help='Expected ACK 6.12 sublevel (default: 69)')
args = parser.parse_args()
clang = args.clang.resolve(strict=True)
version = subprocess.check_output([clang, '--version'], text=True)
if args.oryon_1:
    if 'r547379' not in version or '20.0.0' not in version:
        raise SystemExit('Expected Android r547379 for the combined experiment')
elif 'b3a530ec65371466' not in version or '19.0.1' not in version:
    raise SystemExit('Expected SFI4 Android clang 19.0.1 b3a530ec65371466')
makefile = args.common / 'Makefile'
data = makefile.read_bytes()
for key, value in [('VERSION', 6), ('PATCHLEVEL', 12), ('SUBLEVEL', args.sublevel)]:
    if not re.search(fr'^{key} = {value}$'.encode(), data, re.M):
        raise SystemExit(f'Expected a prepared 6.12.{args.sublevel} kernel tree')
flag = b'-mllvm -regalloc-enable-advisor=release'
if args.oryon_1:
    flag += b' -mtune=oryon-1'
line = b'KBUILD_CFLAGS   += ' + flag
anchor = b'KBUILD_CFLAGS   += $(KCFLAGS)'
if data.count(anchor) != 1:
    raise SystemExit('Ambiguous KBUILD_CFLAGS insertion point')
with tempfile.TemporaryDirectory() as tmp:
    out = pathlib.Path(tmp) / 'probe.o'
    subprocess.run([clang, '--target=aarch64-linux-gnu', '-O2', *flag.decode().split(), '-x', 'c', '-', '-c', '-o', out], input=b'extern int g(int); int f(int x){return g(x)+x;}', check=True)
if line not in data.splitlines():
    makefile.write_bytes(data.replace(anchor, anchor + b'\n' + line))
print('MLGO release advisor selected for target C compilation. Run the usual SFI4 build.')
