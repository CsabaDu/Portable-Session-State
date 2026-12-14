import json
import pathlib
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import archive
import compare
import state


def sample_state(state_id='state-a', revision=1):
    return {
        'schema_version': '1.0',
        'state_id': state_id,
        'revision': revision,
        'parents': [],
        'scope': 'Test scope',
        'language': 'en',
        'continuation_brief': 'Continue testing.',
        'sources': [
            {'id': 'source-1', 'locator': 'test.txt', 'description': 'A test source'},
        ],
        'records': [
            {'id': 'record-1', 'kind': 'fact', 'text': 'A verified fact',
             'source_ids': ['source-1'], 'related_ids': []},
            {'id': 'record-2', 'kind': 'task', 'text': 'Add a test',
             'source_ids': [], 'related_ids': ['record-1']},
        ],
        'aliases': {},
        'gaps': ['One gap'],
        'changes': ['One change'],
        'current_state': [
            {'entity_key': 'topic', 'status': 'supported',
             'record_ids': ['record-1'], 'rationale': 'Supported by the source.'},
        ],
    }


class StateTests(unittest.TestCase):
    def test_validate_returns_counts(self):
        self.assertEqual(state.validate(sample_state()), (1, 2))

    def test_validate_rejects_duplicate_and_cross_namespace_ids(self):
        d = sample_state()
        d['records'][1]['id'] = 'source-1'
        with self.assertRaises(AssertionError):
            state.validate(d)

    def test_validate_rejects_unsourced_fact(self):
        d = sample_state()
        d['records'][0]['source_ids'] = []
        with self.assertRaises(AssertionError):
            state.validate(d)

    def test_validate_rejects_invalid_alias_supersedes_and_current_state(self):
        cases = []
        d = sample_state(); d['aliases'] = {'old': 'missing'}; cases.append(d)
        d = sample_state(); d['records'][1]['supersedes'] = ['record-2']; cases.append(d)
        d = sample_state(); d['current_state'][0]['record_ids'] = ['missing']; cases.append(d)
        for d in cases:
            with self.subTest(d=d), self.assertRaises(AssertionError):
                state.validate(d)

    def test_validate_previous_retains_history_and_new_revision(self):
        old = sample_state()
        new = sample_state('state-b', 2)
        new['parents'] = ['state-a']
        new['aliases'] = {'record-retired': 'record-1'}
        old['aliases'] = {}
        self.assertEqual(state.validate(new, old), (1, 2))

    def test_validate_previous_rejects_missing_historical_record(self):
        old = sample_state()
        new = sample_state('state-b', 2)
        new['parents'] = ['state-a']
        new['records'] = [new['records'][1]]
        with self.assertRaises(AssertionError):
            state.validate(new, old)

    def test_render_contains_all_supported_value_shapes(self):
        d = sample_state()
        d['extra'] = {'key': 'value'}
        md = state.render(d)
        self.assertIn('# Portable Session State', md)
        self.assertIn('## sources', md)
        self.assertIn('## extra', md)
        self.assertIn('record-1', md)

    def test_validate_accepts_temporal_fields_and_all_record_kinds(self):
        d = sample_state()
        kinds = 'evidence observation fact hypothesis finding decision assumption question task constraint artifact method'.split()
        d['records'] = [
            {'id': f'record-{i}', 'kind': kind,
             'text': f'{kind} text', 'source_ids': ['source-1'] if kind == 'fact' else [],
             'related_ids': [], 'date': '2026-12-12',
             'epistemic_status': 'verified' if kind == 'fact' else 'reported'}
            for i, kind in enumerate(kinds)
        ]
        d['current_state'] = [
            {'entity_key': 'supported-topic', 'status': 'supported',
             'record_ids': ['record-0'], 'rationale': 'Supported record.'},
            {'entity_key': 'uncertain-topic', 'status': 'uncertain',
             'record_ids': ['record-1'], 'rationale': 'Evidence is incomplete.'},
            {'entity_key': 'conflict-topic', 'status': 'conflict',
             'record_ids': ['record-2'], 'rationale': 'Sources disagree.'},
        ]
        self.assertEqual(state.validate(d), (1, 12))

    def test_validate_previous_rejects_missing_historical_source_or_alias(self):
        old = sample_state()
        old['sources'].append({'id': 'source-old', 'locator': 'old.txt',
                               'description': 'Older source'})
        old['aliases'] = {'old-record': 'record-1'}

        cases = []
        d = sample_state('state-b', 2)
        d['parents'] = ['state-a']
        d['records'].append({'id': 'record-3', 'kind': 'task',
                             'text': 'Preserve old record', 'source_ids': [],
                             'related_ids': ['old-record']})
        d['aliases'] = {'old-record': 'record-1'}
        d['sources'] = list(old['sources'][:-1])
        cases.append(d)

        d = sample_state('state-b', 2)
        d['parents'] = ['state-a']
        d['aliases'] = {}
        cases.append(d)

        for d in cases:
            with self.subTest(d=d), self.assertRaises(AssertionError):
                state.validate(d, old)


class CompareTests(unittest.TestCase):
    def test_diff_reports_only_modified_and_unchanged_records(self):
        a = sample_state()
        b = sample_state('state-b', 2)
        b['parents'] = ['state-a']
        b['records'][0]['text'] = 'A changed fact'
        b['records'].append({'id': 'record-3', 'kind': 'question',
                             'text': 'New question', 'source_ids': [], 'related_ids': []})
        result = compare.compare(a, b)
        self.assertEqual(result['records']['count_a'], 2)
        self.assertEqual(result['records']['count_b'], 3)
        self.assertIn('record-1', result['records']['modified'])
        self.assertIn('record-3', result['records']['only_b'])
        self.assertIn('record-2', result['records']['unchanged'])
        self.assertTrue(result['a_is_direct_parent_of_b'])


class ArchiveTests(unittest.TestCase):
    def write_json(self, directory, d):
        p = directory / 'State.json'
        p.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
        return p

    def test_pack_verify_unpack_round_trip(self):
        with tempfile.TemporaryDirectory() as td:
            d = sample_state()
            root = pathlib.Path(td)
            j = self.write_json(root, d)
            md = root / 'State.md'
            md.write_text(state.render(d), encoding='utf-8')
            z = root / 'State.zip'
            archive.pack(j, md, z)
            files = archive.inspect(z)
            self.assertEqual(set(files), {'State.json', 'State.md', 'manifest.json'})
            out = root / 'unpacked'
            archive.unpack(z, out)
            self.assertEqual((out / 'State.json').read_text(encoding='utf-8'), j.read_text(encoding='utf-8'))

    def test_tampered_payload_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            d = sample_state()
            j = self.write_json(root, d)
            md = root / 'State.md'; md.write_text(state.render(d), encoding='utf-8')
            z = root / 'State.zip'; archive.pack(j, md, z)
            tampered = root / 'Tampered.zip'
            with zipfile.ZipFile(z) as source, zipfile.ZipFile(tampered, 'w') as target:
                for info in source.infolist():
                    content = source.read(info.filename)
                    if info.filename == 'State.md':
                        content += b'tampered'
                    target.writestr(info, content)
            with self.assertRaises(ValueError):
                archive.inspect(tampered)

    def test_manifest_payload_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            d = sample_state()
            j = self.write_json(root, d)
            md = root / 'State.md'; md.write_text(state.render(d), encoding='utf-8')
            z = root / 'State.zip'; archive.pack(j, md, z)
            bad = root / 'Bad.zip'
            with zipfile.ZipFile(z) as source:
                files = {info.filename: source.read(info.filename) for info in source.infolist()}
            manifest = json.loads(files['manifest.json'])
            manifest['revision'] = 99
            files['manifest.json'] = json.dumps(manifest).encode()
            with zipfile.ZipFile(bad, 'w') as target:
                for name, content in files.items():
                    target.writestr(name, content)
            with self.assertRaises(ValueError):
                archive.inspect(bad)

    def test_unsafe_and_unexpected_members_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            d = sample_state()
            files = {
                '../State.json': json.dumps(d).encode(),
                'manifest.json': b'{}',
                'State.md': state.render(d).encode(),
            }
            z = root / 'Unsafe.zip'
            with zipfile.ZipFile(z, 'w') as target:
                for name, content in files.items():
                    target.writestr(name, content)
            with self.assertRaises(ValueError):
                archive.inspect(z)

    def test_duplicate_member_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            z = root / 'Duplicate.zip'
            with zipfile.ZipFile(z, 'w') as target:
                target.writestr('State.json', '{}')
                target.writestr('State.json', '{}')
                target.writestr('manifest.json', '{}')
            with self.assertRaises(ValueError):
                archive.inspect(z)

    def test_markdown_mismatch_and_malformed_manifest_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            d = sample_state()
            j = self.write_json(root, d)
            md = root / 'State.md'
            md.write_text(state.render(d), encoding='utf-8')
            z = root / 'State.zip'
            archive.pack(j, md, z)

            mismatched = root / 'Mismatched.zip'
            with zipfile.ZipFile(z) as source:
                files = {info.filename: source.read(info.filename) for info in source.infolist()}
            files['State.md'] += b'\nExtra Markdown'
            with zipfile.ZipFile(mismatched, 'w') as target:
                for name, content in files.items():
                    target.writestr(name, content)
            with self.assertRaises(ValueError):
                archive.inspect(mismatched)

            malformed = root / 'Malformed.zip'
            files['State.md'] = state.render(d).encode('utf-8')
            files['manifest.json'] = b'{}'
            with zipfile.ZipFile(malformed, 'w') as target:
                for name, content in files.items():
                    target.writestr(name, content)
            with self.assertRaises(ValueError):
                archive.inspect(malformed)

    def test_casefold_duplicate_and_directory_member_names_are_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            z = root / 'Members.zip'
            with zipfile.ZipFile(z, 'w') as target:
                target.writestr('State.json', '{}')
                target.writestr('state.json', '{}')
                target.writestr('manifest.json', '{}')
            with self.assertRaises(ValueError):
                archive.inspect(z)

            d = root / 'Directory.zip'
            with zipfile.ZipFile(d, 'w') as target:
                target.writestr('State.json', '{}')
                target.writestr('State.md/', b'')
                target.writestr('manifest.json', '{}')
            with self.assertRaises(ValueError):
                archive.inspect(d)



class PatchRegressionTests(unittest.TestCase):
    def test_bad_parent_lists(self):
        for parents in [['state-a'], ['p','p'], [' ']]:
            with self.subTest(parents=parents), self.assertRaises(AssertionError):
                state.validate(dict(sample_state(), parents=parents))

    def test_empty_parent_object_fails(self):
        with self.assertRaises((AssertionError, KeyError)):
            state.validate(sample_state(), {})

    def test_optimized_python_still_validates(self):
        import subprocess
        with tempfile.TemporaryDirectory() as folder:
            p = pathlib.Path(folder)/'bad.json'
            p.write_text(json.dumps(dict(sample_state(), revision=0)), encoding='utf8')
            result = subprocess.run([sys.executable,'-O',str(ROOT/'scripts/state.py'),'validate',str(p)],capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b'AssertionError',result.stderr)

    def test_archive_version_matrix(self):
        d = sample_state()
        files = {'s.json':json.dumps(d).encode(), 's.md':state.render(d).encode()}
        self.assertEqual(archive.metadata(d,'s.json','s.md',files)['skill_version'],'1.3.1')
        for version in ('1.1.0','1.2.0','1.3.0','1.3.1','9.0.0'):
            files['manifest.json']=json.dumps(archive.metadata(d,'s.json','s.md',files,version)).encode()
            if version=='9.0.0':
                with self.assertRaises(ValueError):
                    archive.pair(files)
            else:
                self.assertEqual(archive.pair(files),d)

if __name__ == '__main__':
    unittest.main()
