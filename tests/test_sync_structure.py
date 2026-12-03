import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SYNC_SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'sync-docs.py'


class StructuralChangeTest(unittest.TestCase):
    def run_case(self, added=False, removed=False, excluded=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / 'site'
            scripts = repo / 'scripts'
            docs = repo / 'docs'
            vitepress = docs / '.vitepress'
            upstream = root / 'upstream' / 'docs'
            for directory in (scripts, vitepress, upstream):
                directory.mkdir(parents=True)
            shutil.copy2(SYNC_SCRIPT, scripts / 'sync-docs.py')
            (scripts / 'check-sync.sh').write_text('EXCLUDE="IGNORED.md DOCKER-117-*.md"\n')
            (scripts / 'sync-manifest.tsv').write_text('GUIDE.md\tguide.md\toldhash\n')
            (docs / 'guide.md').write_text('original site content\n')
            (docs / 'index.md').write_text('Read [the guide](./guide.md) or [alt](/guide).\n')
            (vitepress / 'config.mjs').write_text(
                "export default {\n"
                "  themeConfig: {\n"
                "    sidebar: [\n"
                "      {\n"
                "        text: 'Guide',\n"
                "        items: [\n"
                "          { text: 'Guide', link: '/guide' },\n"
                "        ],\n"
                "      },\n"
                "    ],\n"
                "  },\n"
                "}\n"
            )
            if not removed:
                target = 'See [new](NEW.md).\n' if added else 'changed upstream content\n'
                (upstream / 'GUIDE.md').write_text(target)
            if added:
                (upstream / 'NEW.md').write_text('# New Guide: Overview (#42)\n\nBody.\n')
            if excluded:
                (upstream / 'DOCKER-117-123.md').write_text('# Excluded draft\n')
            result = subprocess.run(
                [sys.executable, str(scripts / 'sync-docs.py'), '--upstream', str(upstream.parent)],
                capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest_text = (scripts / 'sync-manifest.tsv').read_text()
            config_text = (vitepress / 'config.mjs').read_text()
            if added:
                self.assertIn('ADDED: NEW.md (site: docs/new.md)', result.stdout)
                self.assertTrue((docs / 'new.md').is_file())
                self.assertIn('NEW.md\tnew.md\t', manifest_text)
                self.assertNotIn("'/new'", config_text)
                if not removed:
                    self.assertIn('./new.md', (docs / 'guide.md').read_text())
            if removed:
                self.assertIn('REMOVED: GUIDE.md (site: docs/guide.md)', result.stdout)
                self.assertFalse((docs / 'guide.md').exists())
                self.assertNotIn('GUIDE.md\tguide.md\t', manifest_text)
                self.assertNotIn("'/guide'", config_text)
                self.assertEqual((docs / 'index.md').read_text(), 'Read the guide or alt.\n')
            if excluded:
                self.assertNotIn('DOCKER-117-123.md', result.stdout)
                self.assertNotIn('docker-117-123.md', [p.name for p in docs.iterdir()])

    def test_added_guide_is_synced(self):
        self.run_case(added=True)

    def test_removed_guide_is_synced(self):
        self.run_case(removed=True)

    def test_added_and_removed_guides_are_synced(self):
        self.run_case(added=True, removed=True)

    def test_navigation_prioritizes_getting_started(self):
        config = (SYNC_SCRIPT.parents[1] / 'docs' / '.vitepress' / 'config.mjs').read_text()
        sidebar = config.split('    sidebar: [', 1)[1].split('    socialLinks:', 1)[0]
        first_group = sidebar.split('      },', 1)[0]
        self.assertIn("text: 'Get started'", first_group)
        self.assertIn("link: '/guide'", first_group)
        self.assertIn("link: '/docker'", first_group)
        self.assertNotRegex(sidebar, r"link: '/release-\d")
        self.assertNotIn('Upstream Issue Watch.Md', sidebar)

    def test_glob_excluded_guide_is_ignored(self):
        self.run_case(excluded=True)


if __name__ == '__main__':
    unittest.main()
