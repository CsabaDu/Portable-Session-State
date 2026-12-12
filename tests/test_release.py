import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts' / 'release.py'
sys.path.insert(0, str(ROOT / 'scripts'))
import release


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Release Test')
        self.git('config', 'user.email', 'release-test@example.invalid')
        self.write('SKILL.md', '# Portable Session State v1.3.0\n')
        self.write('README.md', 'Documentation\n')
        self.write('references/instructions.md', 'Instructions\n')
        self.write('scripts/run.py', 'print("ok")\n')
        self.write('tests/test_run.py', 'Test\n')
        self.write('agents/openai.yaml',
                   'interface:\n'
                   '  display_name: Portable Session State\n'
                   '  short_description: Capture, merge, compare, validate and resume context\n'
                   '  icon_small: assets/icon.svg\n'
                   '  icon_large: assets/icon.svg\n'
                   "  brand_color: '#E20074'\n"
                   'policy:\n'
                   '  products:\n'
                   '    - chatgpt\n'
                   '    - codex\n'
                   '    - api\n'
                   '    - atlas\n'
                   '  allow_implicit_invocation: true\n')
        self.write('assets/icon.svg', '<svg xmlns="http://www.w3.org/2000/svg"/>\n')
        (self.repo / 'scripts/run.py').chmod(0o755)
        self.git('add', '.')
        self.git('commit', '-qm', 'Fixture')
        self.commit = self.git('rev-parse', 'HEAD').strip()
        self.zip = self.root / 'skill.zip'
        release.build(self.repo, 'HEAD', self.zip)
        self.install = self.root / 'installed'
        with zipfile.ZipFile(self.zip) as package:
            package.extractall(self.install)
            for info in package.infolist():
                if info.external_attr >> 16 & 0o111:
                    (self.install / info.filename).chmod(0o755)
            self.manifest_bytes = package.read(release.MANIFEST)
        self.trusted = self.root / 'trusted-manifest.json'
        self.trusted.write_bytes(self.manifest_bytes)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout

    def write(self, name, content):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def run_verify(self):
        return subprocess.run([sys.executable, '-B', str(SCRIPT), 'verify', str(self.install),
                               '--manifest', str(self.trusted)],
                              capture_output=True, text=True)

    def test_build_uses_committed_tree_and_embeds_complete_manifest(self):
        self.write('scripts/run.py', 'uncommitted change\n')
        self.write('untracked.txt', 'not distributed\n')
        other = self.root / 'other.zip'
        manifest = release.build(self.repo, 'HEAD', other)
        with zipfile.ZipFile(other) as package:
            self.assertEqual(package.read('scripts/run.py'), b'print("ok")\n')
            self.assertEqual(set(package.namelist()), set(manifest['files']) | {release.MANIFEST})
            self.assertNotIn('untracked.txt', package.namelist())
            for name, info in manifest['files'].items():
                self.assertEqual(release.digest(package.read(name)), info['sha256'])
        self.assertEqual(manifest['git_commit'], self.commit)
        self.assertEqual(manifest['skill_version'], '1.3.0')
        self.assertTrue(manifest['files']['scripts/run.py']['executable'])
        self.assertEqual(self.run_verify().returncode, 0)

    def test_reports_all_categories_and_unknown_files_as_failures(self):
        for name in ['SKILL.md', 'references/instructions.md', 'scripts/run.py',
                     'tests/test_run.py', 'agents/openai.yaml']:
            (self.install / name).write_text('changed', encoding='utf-8')
        (self.install / 'assets/icon.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><circle r="2"/></svg>', encoding='utf-8')
        (self.install / 'README.md').unlink()
        (self.install / 'extra.py').write_text('extra', encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 1, result.stderr)
        for expected in ['[documentation] SKILL.md', '[documentation] references/instructions.md',
                         '[documentation] README.md: missing', '[executable] scripts/run.py',
                         '[test] tests/test_run.py', '[metadata] agents/openai.yaml',
                         '[visual asset] assets/icon.svg', '[executable] extra.py: unexpected']:
            self.assertIn(expected, result.stdout)
        self.assertLess(result.stdout.index('Presentation-only differences:'), result.stdout.index('assets/icon.svg'))

    def test_visual_only_difference_is_reported_without_failure(self):
        (self.install / 'assets/icon.svg').write_text(
            '<svg xmlns="http://www.w3.org/2000/svg"><circle r="2"/></svg>', encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 0)
        self.assertIn('[visual asset] assets/icon.svg: content differs', result.stdout)
        (self.install / 'assets/icon.svg').unlink()
        result = self.run_verify()
        self.assertEqual(result.returncode, 0)
        self.assertIn('[visual asset] assets/icon.svg: missing', result.stdout)
        self.assertIn('Behavioral/integrity differences:\n  none', result.stdout)

    def test_active_or_unrecognized_visual_changes_fail(self):
        for content in ['<svg xmlns="http://www.w3.org/2000/svg"><script/></svg>',
                        '<svg xmlns="http://www.w3.org/2000/svg" onload="alert"/>',
                        'not svg']:
            with self.subTest(content=content):
                (self.install / 'assets/icon.svg').write_text(content, encoding='utf-8')
                result = self.run_verify()
                self.assertEqual(result.returncode, 1)
                self.assertIn('[visual asset] assets/icon.svg: content differs', result.stdout)
                self.assertLess(result.stdout.index('assets/icon.svg'),
                                result.stdout.index('Presentation-only differences:'))

    def test_yaml_formatting_equivalence_is_reported_but_remains_strict_failure(self):
        (self.install / 'agents/openai.yaml').write_text(
            "policy:\n"
            "  allow_implicit_invocation: true\n"
            "  products:\n"
            "    - chatgpt\n"
            "    - codex\n"
            "    - api\n"
            "    - atlas\n"
            "interface:\n"
            "  brand_color: \"#E20074\"\n"
            "  icon_large: 'assets/icon.svg'\n"
            "  icon_small: assets/icon.svg\n"
            "  short_description: 'Capture, merge, compare, validate and resume context'\n"
            "  display_name: Portable Session State\n",
            encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 1)
        self.assertIn('agents/openai.yaml: content differs '
                      '(YAML semantics equivalent; strict byte-level integrity failure)',
                      result.stdout)
        self.assertIn('Behavioral/integrity differences:', result.stdout)

    def test_yaml_behavior_change_and_unsupported_syntax_are_not_equivalent(self):
        path = self.install / 'agents/openai.yaml'
        path.write_text(path.read_text(encoding='utf-8').replace('chatgpt', 'other'),
                        encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 1)
        self.assertIn('agents/openai.yaml: content differs', result.stdout)
        self.assertNotIn('YAML semantics equivalent', result.stdout)

        path.write_text('interface: &defaults\n  display_name: Portable Session State\n',
                        encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('YAML semantics equivalent', result.stdout)

    @unittest.skipUnless(hasattr(os, 'symlink'), 'symlinks unavailable')
    def test_symlinks_and_executable_mode_are_not_presentation_only(self):
        (self.install / 'assets/icon.svg').unlink()
        (self.install / 'assets/icon.svg').symlink_to('../README.md')
        (self.install / 'scripts/run.py').chmod(0o644)
        result = self.run_verify()
        self.assertEqual(result.returncode, 1)
        self.assertIn('assets/icon.svg: expected regular file, found non-regular', result.stdout)
        self.assertIn('scripts/run.py: executable permission differs', result.stdout)

    def test_manifest_tampering_missing_files_and_extra_nested_files(self):
        (self.install / release.MANIFEST).write_text('{}', encoding='utf-8')
        (self.install / 'scripts/run.py').unlink()
        extra = self.install / 'new'
        extra.mkdir()
        (extra / 'hidden').write_text('unexpected', encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 1)
        for expected in ['release-manifest.json: differs from trusted manifest',
                         'scripts/run.py: missing', 'new: unexpected directory',
                         'new/hidden: unexpected file']:
            self.assertIn(expected, result.stdout)
        (self.install / release.MANIFEST).unlink()
        self.assertIn('release-manifest.json: missing', self.run_verify().stdout)

    def test_rejects_malformed_and_duplicate_manifest_entries(self):
        manifest = json.loads(self.manifest_bytes)
        manifest['files']['../outside'] = manifest['files']['SKILL.md']
        self.trusted.write_text(json.dumps(manifest), encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 2)
        self.assertIn('Invalid release manifest entry', result.stderr)
        self.trusted.write_text('{"files": {}, "files": {}}', encoding='utf-8')
        result = self.run_verify()
        self.assertEqual(result.returncode, 2)
        self.assertIn('Duplicate manifest key', result.stderr)


if __name__ == '__main__':
    unittest.main()
