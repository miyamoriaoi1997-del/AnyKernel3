"""Check the complete checkout against Google's resolved release manifest."""
import re
import sys
from xml.etree import ElementTree


def projects(path):
    result = {}
    for project in ElementTree.parse(path).findall('project'):
        name, revision = project.attrib['name'], project.attrib['revision']
        key = (project.get('path', name), name)
        if key in result or not re.fullmatch('[0-9a-f]{40}', revision):
            raise ValueError(f'Invalid or duplicate pin: {key} {revision}')
        result[key] = revision
    return result


if __name__ == '__main__':
    expected, actual = map(projects, sys.argv[1:])
    if len(expected) != 50 or expected != actual:
        sys.exit(f'Manifest mismatch: {sorted(actual.items() ^ expected.items())}')
    print(f'Verified {len(expected)} exact release revisions')
