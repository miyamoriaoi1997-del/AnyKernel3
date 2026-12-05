"""Collect a successful beta1 run and compare it with the local Power69 inventories."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryFile
from zipfile import ZipFile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('run', type=int)
p.add_argument('commit')
p.add_argument('output', type=Path, help='new evidence directory')
args = p.parse_args()
reference = Path(__file__).resolve().parents[2]
gh = reference / 'github-cli/bin/gh.exe'
repo = 'repos/miyamoriaoi1997-del/Nihily-AnyKernel3'
base = reference / 'stable69-backports'
branch = 'nihilys-boeffla-beta1'

def api(endpoint):
    return json.loads(subprocess.check_output([gh, 'api', f'{repo}/{endpoint}']))

def verify(script, *inputs):
    return subprocess.check_output([sys.executable, str(script), *map(str, inputs)], text=True).strip()

def require(condition, message):
    if not condition:
        raise ValueError(message)

state = api(f'actions/runs/{args.run}')
require((state['head_sha'], state['head_branch'], state['event'], state['status'], state['conclusion'], state['run_attempt'], state['path']) ==
        (args.commit, branch, 'workflow_dispatch', 'completed', 'success', 1, '.github/workflows/xiaomi17-build.yml'), 'run identity, attempt or conclusion mismatch')
artifacts = api(f'actions/runs/{args.run}/artifacts?per_page=100')['artifacts']
output = args.output.resolve()
output.mkdir(parents=True, exist_ok=False)
package_name = 'Nihilys-Boeffla-beta1-AnyKernel3.zip'
for name, members in {
    'Nihilys-Boeffla-beta1-B-on-AnyKernel3': [package_name],
    'Nova-GKI-export-CRCs': ['vmlinux.symvers', 'abi-image.sha256'],
    'Workqueue-B-on-evidence': ['standby-effective.config', 'standby-sources.txt', 'standby-manifest.xml'],
}.items():
    artifact, = [a for a in artifacts if a['name'] == name and not a['expired']]
    run = artifact['workflow_run']
    require((run['id'], run['head_branch'], run['head_sha']) == (args.run, branch, args.commit), 'artifact run mismatch')
    with TemporaryFile() as archive:
        subprocess.run([gh, 'api', f"{repo}/actions/artifacts/{artifact['id']}/zip"], stdout=archive, check=True)
        require(archive.tell() == artifact['size_in_bytes'], 'archive size mismatch')
        archive.seek(0)
        require('sha256:' + hashlib.file_digest(archive, 'sha256').hexdigest() == artifact['digest'], 'archive digest mismatch')
        with ZipFile(archive) as zipped:
            for member in members:
                info, = [i for i in zipped.infolist() if i.filename == member]
                (output / member).write_bytes(zipped.read(info))
package = output / package_name
with ZipFile(package) as zipped:
    image = zipped.read('Image')
release = re.search(rb'Linux version (6\.12\.69-android16-6-g67990037d1dc2-ab[0-9]{8}-4k) \(', image)
require(release, 'unexpected Linux release')
for marker in [b'boeffla_control\0', b'boeffla_status\0']:
    require(marker in image, f'missing {marker!r}')
results = {
    'commit': args.commit, 'run': args.run, 'release': release[1].decode(),
    'package_sha256': hashlib.sha256(package.read_bytes()).hexdigest(),
    'image_sha256': hashlib.sha256(image).hexdigest(),
    'config': verify(base / 'check-stable-config.py', package, '--baseline'),
    'abi': verify(reference / 'full-lz4p/check-nihilys-abi.py', package, output, '--ab10022413'),
    'layouts': verify(base / 'check-layout.py', package),
    'retention': verify(base / 'retention/check-defaults.py', package),
    'batch': verify(reference / 'full-lz4p/check-batch-calls.py', package),
}
expected = json.loads((base / '47341586434/candidate-verification.json').read_text())['inventories']
require(len(expected) == 3, 'expected three Power69 ROM inventories')
for rom, baseline in expected.items():
    inventory = json.loads(verify(reference / 'check_rom_kernel_crcs.py', reference / f'{rom}-vendor-boot.json', reference / 'dlkm' / rom / 'modules.json', output, package, '--require-load-manifests', '--require-target-zram'))
    for field in ['rom', 'summary', 'issues', 'dlkm_load_lists', 'target_zram']:
        require(inventory[field] == baseline[field], f'{rom}: {field} differs from Power69')
    (output / f'{rom}.json').write_text(json.dumps(inventory, indent=2))
(output / 'artifacts.json').write_text(json.dumps(artifacts, indent=2))
(output / 'verification.json').write_text(json.dumps(results, indent=2))
print(json.dumps(results, indent=2))
