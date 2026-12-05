from pathlib import Path
import re
import subprocess
import sys

root = Path(sys.argv[1])
image = (root / 'Image').read_bytes()
if image[56:60] != b'ARM\x64' or (int.from_bytes(image[24:32], 'little') >> 1) & 3 != 1:
    sys.exit('Expected a 4K AArch64 Image header')
release = re.search(rb'Linux version (6\.18\.32-android17-5-g552762b0c506-4k) ', image)
if not release:
    sys.exit('Unexpected Image version')
for partition in ('vendor_ramdisk', 'vendor_dlkm', 'system_dlkm'):
    modules = sorted((root / partition).glob('*.ko'))
    if not modules:
        sys.exit(f'{partition} is empty')
    for module in modules:
        result = subprocess.check_output(['modinfo', '-F', 'vermagic', module]).split()
        if not result or result[0] != release[1]:
            sys.exit(f'{module}: vermagic mismatch')
    print(partition, len(modules), release[1].decode())
