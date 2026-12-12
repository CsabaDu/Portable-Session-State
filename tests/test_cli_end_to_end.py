import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
PYTHON = sys.executable


def baseline_state():
    return {
        'schema_version': '1.0',
        'state_id': 'baseline-state',
        'revision': 1,
        'parents': [],
        'scope': 'End-to-end comparison fixture',
        'language': 'en',
        'continuation_brief': 'Preserve the baseline context and compare a candidate.',
        'sources': [
            {'id': 'source-a', 'locator': 'fixture://baseline.txt',
             'description': 'Baseline source'},
        ],
        'records': [
            {'id': 'unchanged-record', 'kind': 'fact', 'text': 'This fact is unchanged.',
             'source_ids': ['source-a'], 'related_ids': []},
            {'id': 'modified-record', 'kind': 'finding', 'text': 'Initial finding.',
             'source_ids': ['source-a'], 'related_ids': ['unchanged-record']},
            {'id': 'removed-record', 'kind': 'question', 'text': 'A baseline-only question.',
             'source_ids': [], 'related_ids': ['unchanged-record']},
        ],
        'aliases': {},
        'gaps': ['Live execution has not been established.'],
        'changes': ['Initial fixture.'],
        'current_state': [
            {'entity_key': 'fixture-status', 'status': 'supported',
             'record_ids': ['unchanged-record', 'modified-record'],
             'rationale': 'Supported by the baseline records.'},
        ],
    }


def candidate_state():
    d = baseline_state()
    d['state_id'] = 'candidate-state'
    d['revision'] = 2
    d['parents'] = ['baseline-state']
    d['scope'] = 'Updated end-to-end comparison fixture'
    d['continuation_brief'] = 'Continue with the candidate context.'
    d['sources'].append(
        {'id': 'source-b', 'locator': 'fixture://candidate.txt',
         'description': 'Candidate source'})
    d['records'][1]['text'] = 'Updated finding.'
    d['records'][1]['source_ids'].append('source-b')
    d['records'].pop(2)
    d['records'].append(
        {'id': 'candidate-record', 'kind': 'task', 'text': 'Implement the follow-up.',
         'source_ids': [], 'related_ids': ['unchanged-record', 'modified-record']})
    d['aliases'] = {
        'removed-record': 'candidate-record',
        'retired-record': 'candidate-record',
    }
    d['gaps'] = ['Candidate gap: external evidence unavailable.']
    d['changes'] = ['Updated one finding.', 'Added one task.', 'Removed one question.']
    d['current_state'][0]['record_ids'] = ['unchanged-record', 'modified-record', 'candidate-record']
    d['current_state'][0]['rationale'] = 'Supported by baseline and candidate records.'
    return d


class CliEndToEndTests(unittest.TestCase):
    def run_cli(self, script, *args):
        result = subprocess.run(
            [PYTHON, str(SCRIPTS / script), *map(str, args)],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode != 0:
            self.fail(
                f'{script} failed with exit code {result.returncode}\n'
                f'stdout:\n{result.stdout}\nstderr:\n{result.stderr}')
        return result.stdout

    def write_pair(self, root, name, d):
        json_path = root / f'{name}.json'
        md_path = root / f'{name}.md'
        json_path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

        render_output = self.run_cli('state.py', 'render', json_path, md_path)
        self.assertIn('Validated sources, records:', render_output)
        return json_path, md_path

    def test_full_pack_unpack_validate_compare_chain(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)

            baseline_json, baseline_md = self.write_pair(root, 'baseline', baseline_state())
            candidate_json, candidate_md = self.write_pair(root, 'candidate', candidate_state())

            baseline_zip = root / 'baseline.zip'
            candidate_zip = root / 'candidate.zip'
            self.run_cli('archive.py', 'pack', baseline_json, baseline_md, baseline_zip)
            self.run_cli('archive.py', 'pack', candidate_json, candidate_md, candidate_zip)

            baseline_out = root / 'baseline-out'
            candidate_out = root / 'candidate-out'
            self.run_cli('archive.py', 'verify', baseline_zip)
            self.run_cli('archive.py', 'verify', candidate_zip)
            self.run_cli('archive.py', 'unpack', baseline_zip, baseline_out)
            self.run_cli('archive.py', 'unpack', candidate_zip, candidate_out)

            unpacked_baseline = baseline_out / 'baseline.json'
            unpacked_candidate = candidate_out / 'candidate.json'
            self.run_cli('state.py', 'validate', unpacked_baseline)
            self.run_cli('state.py', 'validate', unpacked_candidate,
                        '--previous', baseline_json)

            comparison = self.run_cli('compare.py', unpacked_baseline, unpacked_candidate)
            report = json.loads(comparison)

            self.assertEqual(report['state_a'], 'baseline-state')
            self.assertEqual(report['state_b'], 'candidate-state')
            self.assertTrue(report['a_is_direct_parent_of_b'])
            self.assertIn('modified-record', report['records']['modified'])
            self.assertIn('removed-record', report['records']['only_a'])
            self.assertIn('candidate-record', report['records']['only_b'])
            self.assertIn('unchanged-record', report['records']['unchanged'])
            self.assertIn('source-b', report['sources']['only_b'])
            self.assertIn('scope', report['metadata_changed'])

    def test_candidate_retains_history_when_validated_after_baseline(self):
        with tempfile.TemporaryDirectory() as td:
            root = pathlib.Path(td)
            baseline_json, _ = self.write_pair(root, 'baseline', baseline_state())
            candidate_json, _ = self.write_pair(root, 'candidate', candidate_state())

            output = self.run_cli(
                'state.py', 'validate', candidate_json, '--previous', baseline_json)
            self.assertIn('Validated sources, records:', output)


if __name__ == '__main__':
    unittest.main()
