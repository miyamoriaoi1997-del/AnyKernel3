"""Assemble only the installer, its required tools, and one kernel."""
from pathlib import Path
import hashlib
import sys
import zipfile

TOOLS = ('LICENSE', 'META-INF/com/google/android/update-binary',
         'META-INF/com/google/android/updater-script', 'tools/ak3-core.sh',
         'tools/busybox', 'tools/magiskboot')


def package(ak3, image, output):
    entries = {name: ak3 / name for name in TOOLS}
    entries.update({'anykernel.sh': Path(__file__).with_name('anykernel.sh'), 'Image': image})
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for name, path in entries.items():
            z.write(path, name)
    with zipfile.ZipFile(output) as z:
        if z.namelist() != list(entries) or z.testzip() is not None:
            raise ValueError('AK3 archive contents mismatch')
        with z.open('Image') as packaged, image.open('rb') as built:
            if hashlib.file_digest(packaged, 'sha256').digest() != hashlib.file_digest(built, 'sha256').digest():
                raise ValueError('Packaged Image differs from Kleaf output')


if __name__ == '__main__':
    package(*(Path(arg) for arg in sys.argv[1:]))
