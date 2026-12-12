"""Build a committed skill release or verify an installation against its manifest."""
import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import stat
import subprocess
import sys
import tarfile
import zipfile
import xml.etree.ElementTree as ET


MANIFEST = 'release-manifest.json'
VERSION = re.compile(r'^# Portable Session State v(\d+\.\d+\.\d+)\s*$', re.MULTILINE)
HASH = re.compile(r'[0-9a-f]{64}\Z')
COMMIT = re.compile(r'(?:[0-9a-f]{40}|[0-9a-f]{64})\Z')
VISUAL_EXTENSIONS = {'.svg', '.png', '.jpg', '.jpeg', '.gif', '.webp'}


def category(name):
    path = pathlib.PurePosixPath(name)
    if path.parts[0] == 'tests':
        return 'test'
    if path.suffix.lower() in {'.py', '.sh', '.js', '.exe'} or path.parts[0] == 'scripts':
        return 'executable'
    if path.parts[0] == 'assets' and path.suffix.lower() in VISUAL_EXTENSIONS:
        return 'visual asset'
    if path.suffix.lower() in {'.md', '.txt', '.rst'}:
        return 'documentation'
    return 'metadata'


def safe_path(name):
    if not isinstance(name, str) or not name or '\\' in name or '\x00' in name:
        return False
    parts = name.split('/')
    return all(part not in ('', '.', '..') for part in parts) and parts[0] != MANIFEST


def digest(data):
    return hashlib.sha256(data).hexdigest()

def parse_yaml_subset(data):
    """Parse the block mappings/lists and scalar values used by skill metadata."""
    text = data.decode('utf-8')
    tokens = []
    for number, line in enumerate(text.splitlines(), 1):
        if '\t' in line:
            raise ValueError(f'YAML line {number}: tabs are not supported')
        quote = None
        end = len(line)
        i = 0
        while i < len(line):
            char = line[i]
            if quote == "'":
                if char == "'" and i + 1 < len(line) and line[i + 1] == "'":
                    i += 2
                    continue
                if char == "'":
                    quote = None
            elif quote == '"':
                if char == '\\':
                    i += 2
                    continue
                if char == '"':
                    quote = None
            elif char in ("'", '"'):
                quote = char
            elif char == '#' and (i == 0 or line[i - 1].isspace()):
                end = i
                break
            i += 1
        content = line[:end]
        if not content.strip():
            continue
        indent = len(content) - len(content.lstrip(' '))
        tokens.append((indent, content[indent:].rstrip(), number))
    if not tokens:
        raise ValueError('Empty YAML document')

    def scalar(value, number):
        value = value.strip()
        if not value:
            raise ValueError(f'YAML line {number}: empty scalar')
        if value[0] == '"':
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError as exc:
                raise ValueError(f'YAML line {number}: unsupported quoted scalar') from exc
            if not isinstance(parsed, str):
                raise ValueError(f'YAML line {number}: expected string')
            return parsed
        if value[0] == "'":
            if len(value) < 2 or value[-1] != "'":
                raise ValueError(f'YAML line {number}: unsupported quoted scalar')
            return value[1:-1].replace("''", "'")
        if value.lower() in ('true', 'false'):
            return value.lower() == 'true'
        if value.lower() in ('null', '~'):
            return None
        if re.fullmatch(r'-?(?:0|[1-9]\d*)', value):
            return int(value)
        if re.fullmatch(r'-?(?:0|[1-9]\d*)\.\d+', value):
            return float(value)
        if (value[0] in '&*!|>@`{}[],'
                or re.search(r':\s', value)
                or value.endswith(':')):
            raise ValueError(f'YAML line {number}: unsupported scalar syntax')
        return value

    def parse_block(index, indent):
        is_list = tokens[index][1] == '-' or tokens[index][1].startswith('- ')
        result = [] if is_list else {}
        while index < len(tokens) and tokens[index][0] == indent:
            _, content, number = tokens[index]
            if is_list:
                if not (content == '-' or content.startswith('- ')):
                    raise ValueError(f'YAML line {number}: mixed list and mapping')
                value = content[1:].strip()
                index += 1
                if value:
                    result.append(scalar(value, number))
                elif index < len(tokens) and tokens[index][0] > indent:
                    child, index = parse_block(index, tokens[index][0])
                    result.append(child)
                else:
                    result.append(None)
                continue
            match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_-]*):(?:[ \t]+(.*)|[ \t]*)', content)
            if not match:
                raise ValueError(f'YAML line {number}: unsupported mapping entry')
            key, value = match.groups()
            if key in result:
                raise ValueError(f'YAML line {number}: duplicate key {key!r}')
            index += 1
            if value:
                result[key] = scalar(value, number)
            elif index < len(tokens) and tokens[index][0] > indent:
                result[key], index = parse_block(index, tokens[index][0])
            else:
                result[key] = None
        if index < len(tokens) and tokens[index][0] > indent:
            raise ValueError(f'YAML line {tokens[index][2]}: invalid indentation')
        return result, index

    parsed, index = parse_block(0, tokens[0][0])
    if index != len(tokens) or not isinstance(parsed, dict):
        raise ValueError('Unsupported YAML document structure')
    return parsed


def yaml_semantic_digest(name, data):
    if pathlib.PurePosixPath(name).suffix.lower() not in {'.yaml', '.yml'}:
        return None
    try:
        parsed = parse_yaml_subset(data)
    except (UnicodeError, ValueError):
        return None
    canonical = json.dumps(parsed, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return digest(canonical.encode('utf-8'))

def passive_visual(name, data):
    if pathlib.PurePosixPath(name).suffix.lower() != '.svg':
        return False
    try:
        text = data.decode('utf-8')
        if '<!' in text or '<?' in text:
            return False
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError):
        return False
    namespace = '{http://www.w3.org/2000/svg}'
    elements = {'svg', 'g', 'path', 'rect', 'circle', 'ellipse', 'line',
                'polyline', 'polygon'}
    attributes = {'viewBox', 'width', 'height', 'x', 'y', 'x1', 'x2', 'y1', 'y2',
                  'cx', 'cy', 'r', 'rx', 'ry', 'd', 'points', 'fill', 'stroke',
                  'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'opacity',
                  'fill-opacity', 'stroke-opacity'}
    if root.tag != namespace + 'svg':
        return False
    for element in root.iter():
        if (not element.tag.startswith(namespace) or element.tag[len(namespace):] not in elements
                or (element.text and element.text.strip()) or (element.tail and element.tail.strip())):
            return False
        for key, value in element.attrib.items():
            if key not in attributes or not re.fullmatch(r'[#A-Za-z0-9.,%+\-\s]*', value):
                return False
    return True

def entry(name, data, executable):
    return {'sha256': digest(data), 'semantic_sha256': yaml_semantic_digest(name, data),
            'executable': executable, 'category': category(name)}

def validate_manifest(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {'format_version', 'skill_version', 'git_commit', 'files'}:
        raise ValueError('Invalid release manifest fields')
    if (manifest['format_version'] != 1 or type(manifest['format_version']) is not int
            or not isinstance(manifest['skill_version'], str)
            or not re.fullmatch(r'\d+\.\d+\.\d+', manifest['skill_version'])
            or not isinstance(manifest['git_commit'], str)
            or not COMMIT.fullmatch(manifest['git_commit'])):
        raise ValueError('Invalid release manifest version or commit')
    files = manifest['files']
    if not isinstance(files, dict) or 'SKILL.md' not in files:
        raise ValueError('Invalid release manifest files')
    for name, info in files.items():
        if (not safe_path(name) or not isinstance(info, dict)
                or set(info) != {'sha256', 'semantic_sha256', 'executable', 'category'}
                or not isinstance(info['sha256'], str) or not HASH.fullmatch(info['sha256'])
                or (info['semantic_sha256'] is not None
                    and (not isinstance(info['semantic_sha256'], str)
                         or not HASH.fullmatch(info['semantic_sha256'])))
                or (pathlib.PurePosixPath(name).suffix.lower() not in {'.yaml', '.yml'}
                    and info['semantic_sha256'] is not None)
                or set(info) != {'sha256', 'executable', 'category'}
                or not isinstance(info['sha256'], str) or not HASH.fullmatch(info['sha256'])
                or type(info['executable']) is not bool or info['category'] != category(name)):
            raise ValueError(f'Invalid release manifest entry: {name!r}')
    for name in files:
        parts = name.split('/')
        if any('/'.join(parts[:i]) in files for i in range(1, len(parts))):
            raise ValueError(f'Conflicting release manifest path: {name!r}')


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate manifest key: {key!r}')
        result[key] = value
    return result


def build(repository, revision, output):
    commit = subprocess.run(
        ['git', '-C', str(repository), 'rev-parse', '--verify', '--end-of-options',
         revision + '^{commit}'], check=True, capture_output=True, text=True).stdout.strip()
    if not COMMIT.fullmatch(commit):
        raise ValueError('Git returned an invalid commit identifier')
    archive = subprocess.run(
        ['git', '-C', str(repository), 'archive', '--format=tar', commit],
        check=True, capture_output=True).stdout
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode='r:') as source:
        for member in source:
            if member.isdir():
                continue
            if not member.isfile() or not safe_path(member.name) or member.name in files:
                raise ValueError(f'Unsupported or duplicate release member: {member.name!r}')
            files[member.name] = (source.extractfile(member).read(), bool(member.mode & 0o111))
    if 'SKILL.md' not in files:
        raise ValueError('Committed tree has no SKILL.md')
    match = VERSION.search(files['SKILL.md'][0].decode('utf-8'))
    if not match:
        raise ValueError('SKILL.md has no recognizable skill version')
    manifest = {
        'format_version': 1, 'skill_version': match.group(1), 'git_commit': commit,
        'files': {name: entry(name, *files[name]) for name in sorted(files)},
    }
    validate_manifest(manifest)
    manifest_bytes = (json.dumps(manifest, indent=2, ensure_ascii=True) + '\n').encode()
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as target:
        for name, (data, executable) in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(info, data)
        target.writestr(MANIFEST, manifest_bytes)
    return manifest


def installed_entries(root):
    entries = {}
    errors = []

    def visit(directory):
        try:
            with os.scandir(directory) as iterator:
                items = list(iterator)
        except OSError as exc:
            errors.append((directory.relative_to(root).as_posix(), str(exc)))
            return
        for item in items:
            path = pathlib.Path(item.path)
            name = path.relative_to(root).as_posix()
            try:
                mode = item.stat(follow_symlinks=False).st_mode
            except OSError as exc:
                entries[name] = ('unreadable', None)
                errors.append((name, str(exc)))
                continue
            if stat.S_ISDIR(mode):
                entries[name] = ('directory', None)
                visit(path)
            elif stat.S_ISREG(mode):
                entries[name] = ('file', bool(mode & 0o111))
            else:
                entries[name] = ('non-regular', None)

    visit(root)
    return entries, errors


def verify(root, manifest_bytes):
    manifest = json.loads(manifest_bytes.decode('utf-8'), object_pairs_hook=unique_object)
    validate_manifest(manifest)
    root = pathlib.Path(root)
    if not root.is_dir():
        raise ValueError(f'Installation is not a directory: {root}')
    actual, errors = installed_entries(root)
    expected = manifest['files']
    expected_dirs = set()
    for name in expected:
        parts = name.split('/')
        expected_dirs.update('/'.join(parts[:i]) for i in range(1, len(parts)))
    differences = []

    def add(name, kind, message, presentation=False):
        differences.append((name, kind, message, presentation))

    for name, message in errors:
        add(name, 'metadata', f'cannot inspect: {message}')
    for name, info in sorted(expected.items()):
        found = actual.get(name)
        presentation = info['category'] == 'visual asset'
        if found is None:
            add(name, info['category'], 'missing', presentation)
        elif found[0] != 'file':
            add(name, info['category'], f'expected regular file, found {found[0]}')
        else:
            try:
                data = (root / name).read_bytes()
                if digest(data) != info['sha256']:
                    message = 'content differs'
                    if (info['semantic_sha256'] is not None
                            and yaml_semantic_digest(name, data) == info['semantic_sha256']):
                        message += ' (YAML semantics equivalent; strict byte-level integrity failure)'
                    add(name, info['category'], message,
                    add(name, info['category'], 'content differs',
                        presentation and passive_visual(name, data))
            except OSError as exc:
                add(name, info['category'], f'cannot read: {exc}')
            if found[1] != info['executable']:
                add(name, info['category'], 'executable permission differs')
    for name, (kind, _) in sorted(actual.items()):
        if name == MANIFEST:
            if kind != 'file':
                add(name, 'metadata', f'expected regular file, found {kind}')
            else:
                try:
                    if (root / name).read_bytes() != manifest_bytes:
                        add(name, 'metadata', 'differs from trusted manifest')
                except OSError as exc:
                    add(name, 'metadata', f'cannot read: {exc}')
        elif name not in expected and not (kind == 'directory' and name in expected_dirs):
            add(name, category(name), f'unexpected {kind}')
    if MANIFEST not in actual:
        add(MANIFEST, 'metadata', 'missing')
    return manifest, differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    release = commands.add_parser('build', help='build a ZIP from a committed Git tree')
    release.add_argument('--repository', type=pathlib.Path, default=pathlib.Path.cwd())
    release.add_argument('--commit', default='HEAD')
    release.add_argument('--output', type=pathlib.Path, required=True)
    check = commands.add_parser('verify', help='compare an installation to a trusted manifest')
    check.add_argument('installation', type=pathlib.Path)
    check.add_argument('--manifest', type=pathlib.Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'build':
            manifest = build(args.repository, args.commit, args.output)
            print(f"Built {args.output}: v{manifest['skill_version']} commit {manifest['git_commit']}")
            return 0
        manifest, differences = verify(args.installation, args.manifest.read_bytes())
        print(f"Release v{manifest['skill_version']} commit {manifest['git_commit']}")
        for label, presentation in [('Behavioral/integrity differences', False),
                                    ('Presentation-only differences', True)]:
            print(f'{label}:')
            selected = [d for d in differences if d[3] == presentation]
            if not selected:
                print('  none')
            for name, kind, message, _ in selected:
                print(f'  [{kind}] {name}: {message}')
        return 1 if any(not item[3] for item in differences) else 0
    except (OSError, ValueError, UnicodeError, json.JSONDecodeError,
            subprocess.CalledProcessError, tarfile.TarError, zipfile.BadZipFile) as exc:
        print(f'Release integrity error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
