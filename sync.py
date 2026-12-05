"""Materialize the Lineage kernel snippet without syncing a full ROM checkout."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

BASE = 'kernel/platform/kernel-6.18/'
AOSP = 'https://android.googlesource.com/'
GH = 'https://github.com/'
DEVICE = GH + 'xiaomi17-pudding-dev/'
OVERRIDES = {
    'common': (DEVICE + 'android_kernel_common', '552762b0c5069563e29684b73a0dc3c30c9c2b5e'),
    'vendor/qcom/sm8850': (DEVICE + 'android_kernel_qcom_sm8850', '3675738f2b5f689f273d968176df1b993887ef6c'),
    'vendor/qcom/sm8850-modules': (DEVICE + 'android_kernel_qcom_sm8850-modules', '8dc28712e3070c8c30eba282f7161fda3d81fc55'),
    'vendor/qcom/sm8850-devicetrees': (GH + 'LineageOS/android_kernel_qcom_sm8850-devicetrees', '297ae988607cbecb27d263f3c51c1ae7ea652a7b'),
    'tools/mkbootimg': (AOSP + 'platform/system/tools/mkbootimg', '2405c2f60447a01a9e5a34a6fcd10fa826efa7d8'),
}


def materialize(item):
    dest, (url, ref) = item
    root = Path(sys.argv[1]) / dest
    root.mkdir(parents=True, exist_ok=True)
    def git(*args):
        return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()
    git('init', '-q')
    git('remote', 'add', 'origin', url)
    for attempt in range(3):
        try:
            git('-c', 'http.version=HTTP/1.1', 'fetch', '-q', '--depth=1', 'origin', ref)
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
    git('checkout', '-q', '--detach', 'FETCH_HEAD')
    sha = git('rev-parse', 'HEAD')
    if len(ref) == 40 and sha != ref:
        raise ValueError(dest)
    print(f'{dest} {sha}', flush=True)
    return dest, sha


def main():
    projects = {}
    links = {}
    for p in ET.parse(Path(__file__).with_name('kernel-6.18.xml')).getroot().findall('project'):
        dest = p.attrib['path'].removeprefix(BASE)
        projects[dest] = (AOSP + p.attrib['name'], p.attrib['revision'])
        for link in p.findall('linkfile'):
            links[link.attrib['dest'].removeprefix(BASE)] = Path(dest) / link.attrib['src']
    projects.update(OVERRIDES)
    root = Path(sys.argv[1]).resolve()
    manifest = ET.Element('manifest')
    with ThreadPoolExecutor(4) as pool, open('resolved-sources.tsv', 'w') as log:
        for dest, sha in pool.map(materialize, projects.items()):
            print(dest, projects[dest][0], sha, sep='\t', file=log, flush=True)
            ET.SubElement(manifest, 'project', path=dest)
    for dest, src in links.items():
        link = root / dest
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(root / src)
    ET.ElementTree(manifest).write('kleaf-manifest.xml')

if __name__ == '__main__':
    main()
