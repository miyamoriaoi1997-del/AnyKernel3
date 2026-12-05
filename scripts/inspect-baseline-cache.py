"""Locate retained versioning inputs in a restored Bazel REAPI disk cache."""
import hashlib
import json
import re
import sys
import tarfile
import zipfile
from collections import Counter
from pathlib import Path


def varint(buf, pos):
    value = 0
    for shift in range(0, 70, 7):
        byte = buf[pos]
        pos += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, pos
    raise ValueError('invalid varint')


def fields(buf):
    pos = 0
    while pos < len(buf):
        tag, pos = varint(buf, pos)
        kind = tag & 7
        if kind == 0:
            _, pos = varint(buf, pos)
        elif kind in (1, 5):
            pos += 8 if kind == 1 else 4
        elif kind == 2:
            size, pos = varint(buf, pos)
            end = pos + size
            if end > len(buf):
                raise ValueError('truncated field')
            yield tag >> 3, buf[pos:end]
            pos = end
        else:
            raise ValueError('unsupported wire type')


def matches(name):
    return re.search(r'(?:^|/)kernel/module/(?:version\.(?:o|symtypes)|\.version\.o\.cmd)$', name)


def inspect(root, dest):
    dest.mkdir(parents=True, exist_ok=True)
    cas = {}; actions = []; counts = Counter(); errors = []; hits = []
    for path in root.rglob('*'):
        if not path.is_file():
            continue
        if 'cas' in path.parts:
            cas[path.name] = path
        elif 'ac' in path.parts:
            actions.append(path)
    def save(data, name, via):
        sha = hashlib.sha256(data).hexdigest()
        (dest / (sha + '-' + Path(name).name.lstrip('.'))).write_bytes(data)
        hits.append(dict(path=name, sha256=sha, via=via))
    def entry(blob, digest_field=2):
        f = dict(fields(blob)); name = f[1].decode(); digest = dict(fields(f[digest_field]))[1].decode()
        return name, digest
    def resolve(name, digest, via):
        if matches(name) and digest in cas:
            data = cas[digest].read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError('CAS digest mismatch')
            save(data, name, via)
    for action in actions:
        try:
            for tag, blob in fields(action.read_bytes()):
                if tag not in (2, 3):
                    continue
                name, digest = entry(blob, 2 if tag == 2 else 3)
                if tag == 2:
                    resolve(name, digest, action.name)
                elif digest in cas:
                    tree = list(fields(cas[digest].read_bytes())); nodes = {hashlib.sha256(b).hexdigest(): b for t, b in tree if t == 2}
                    def walk(raw, prefix, depth):
                        if depth > 64:
                            raise ValueError('tree depth')
                        for t, child in fields(raw):
                            if t in (1, 2):
                                n, h = entry(child); child_path = prefix + '/' + n
                                if t == 1:
                                    resolve(child_path, h, action.name)
                                elif h in nodes:
                                    walk(nodes[h], child_path, depth + 1)
                    for t, raw in tree:
                        if t == 1:
                            walk(raw, name, 0)
        except (ValueError, IndexError, KeyError, OSError) as exc:
            errors.append([action.name, str(exc)])
    for digest, path in cas.items():
        try:
            with path.open('rb') as stream:
                first = stream.read(512)
            if first.startswith(b'PK\x03\x04'):
                with zipfile.ZipFile(path) as archive:
                    counts['zip'] += 1
                    for m in archive.infolist():
                        if matches(m.filename) and m.file_size < 256 << 20:
                            save(archive.read(m), m.filename, digest)
            elif first[257:262] == b'ustar' or first.startswith((b'\x1f\x8b', b'BZh', b'\xfd7zXZ')):
                with tarfile.open(path, 'r|*') as archive:
                    counts['tar'] += 1
                    for m in archive:
                        if m.isfile() and matches(m.name) and m.size < 256 << 20:
                            save(archive.extractfile(m).read(), m.name, digest)
            elif first.startswith(b'\x28\xb5\x2f\xfd'):
                counts['uninspected_zstd'] += 1
            elif b'kernel/module/version.o' in first and b':=' in first and path.stat().st_size < 16 << 20:
                save(path.read_bytes(), 'kernel/module/.version.o.cmd', 'content candidate ' + digest)
        except (OSError, ValueError, EOFError, tarfile.TarError, zipfile.BadZipFile) as exc:
            errors.append([digest, str(exc)])
    report = dict(cas=len(cas), actions=len(actions), archives=counts, hits=hits, errors=errors,
                  scope='Exact cache key can contain reused actions. Validate candidates against baseline CRC/config. An empty search is inconclusive.')
    (dest / 'report.json').write_text(json.dumps(report, indent=2))
    print(f'CAS={len(cas)} AC={len(actions)} hits={len(hits)} errors={len(errors)}')


if __name__ == '__main__':
    inspect(Path(sys.argv[1]), Path(sys.argv[2]))
