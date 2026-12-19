"""The editable XeLaTeX source and its published PDF share one filing system."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_pdf as renderer
import latex_files as files


class FilingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='Skills test ')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / 'output'
        self.data = json.loads((ROOT / 'references/samples/demo_notes.json').read_text(encoding='utf-8'))
        self.data['lectures'][0]['id'] = 'S3_4'
        self.pdf, = renderer.output_paths(self.data, self.output)
        self.project = files.project_for(self.output, self.pdf)

    def candidate(self, pdf, body=b'new'):
        folder = self.root / 'stage' / pdf.stem
        folder.mkdir(parents=True)
        (folder / (pdf.stem + '.tex')).write_bytes(body)
        return pdf, body, folder

    def test_matching_paths_for_both_kinds_and_archives(self):
        for mode, kind in [('summary', 'StudyGuide'), ('cheat', 'CheatSheet')]:
            self.data['mode'] = mode
            for suffix, subfolder in [('', ''), ('__r09', 'archive')]:
                stable, = renderer.output_paths(self.data, self.output)
                name = 'DEMO101__03.04__' + kind + suffix
                target = stable.parent / subfolder / (name + '.pdf')
                source = files.source_file(files.project_for(self.output, target))
                self.assertEqual(source, self.root/'latex/lecture-review-pdf/DEMO101'/subfolder/name/(name+'.tex'))

    def test_shared_revision_uses_highest_existing_number_and_saves_edits(self):
        files.publish(self.output, [self.candidate(self.pdf, b'original')])
        files.source_file(self.project).write_bytes(b'edited')
        (self.project / 'figure.png').write_bytes(b'crop')
        (self.project.parent / 'archive' / (self.pdf.stem+'__r08')).mkdir(parents=True)
        candidate = self.candidate(self.pdf)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            files.publish(self.output, [candidate])
        files.publish(self.output, [candidate], overwrite=True)
        archived = self.pdf.parent / 'archive' / (self.pdf.stem + '__r09.pdf')
        old_project = files.project_for(self.output, archived)
        self.assertEqual(archived.read_bytes(), b'original')
        self.assertEqual(files.source_file(old_project).read_bytes(), b'edited')
        self.assertEqual((old_project / 'figure.png').read_bytes(), b'crop')
        self.assertEqual(self.pdf.read_bytes(), b'new')
        self.assertEqual(files.source_file(self.project).read_bytes(), b'new')

    def test_legacy_pdf_only_and_missing_output(self):
        self.pdf.parent.mkdir(parents=True)
        self.pdf.write_bytes(b'previous')
        files.publish(self.output, [self.candidate(self.pdf)], overwrite=True)
        old = self.pdf.parent / 'archive' / (self.pdf.stem + '__r01.pdf')
        self.assertEqual(old.read_bytes(), b'previous')
        self.assertFalse(files.project_for(self.output, old).exists())
        self.pdf.unlink()
        with self.assertRaisesRegex(ValueError, 'LaTeX project already exists'):
            renderer.build(self.data, self.output)
        with self.assertRaisesRegex(ValueError, 'would move input'):
            renderer.build(self.data, self.output, overwrite=True, input_path=self.project/'input.json')

    def test_second_publish_error_rolls_back_pdf_and_source(self):
        self.data['settings']['layout'] = 'separate'
        self.data['lectures'].append(dict(copy.deepcopy(self.data['lectures'][0]), id='S3_5'))
        targets = renderer.output_paths(self.data, self.output)
        files.publish(self.output, [self.candidate(p, b'original') for p in targets])
        replacement = [self.candidate(p) for p in targets]
        replacement[1][2].joinpath(targets[1].stem + '.tex').unlink()
        with self.assertRaises(FileNotFoundError):
            files.publish(self.output, replacement, overwrite=True)
        for pdf in targets:
            project = files.project_for(self.output, pdf)
            self.assertEqual(pdf.read_bytes(), b'original')
            self.assertEqual(files.source_file(project).read_bytes(), b'original')
        self.assertFalse(list(self.root.rglob('*__r01*')))

    def test_rejected_pdf_keeps_old_pair_and_diagnostics(self):
        files.publish(self.output, [self.candidate(self.pdf, b'original')])
        scratch = self.root/'custom'
        with patch.object(renderer, 'compile_tex', return_value=b'invalid'), \
                patch.object(renderer, 'inspect_rendered', return_value={'errors':['bad page']}), \
                self.assertRaisesRegex(RuntimeError, 'bad page'):
            renderer.build(self.data, self.output, temp_root=scratch, overwrite=True)
        self.assertTrue(any(scratch.iterdir()))
        self.assertEqual(self.pdf.read_bytes(), b'original')
        self.assertEqual(files.source_file(self.project).read_bytes(), b'original')

    def test_xelatex_places_both_passes_and_dotted_stem_in_project(self):
        try:
            renderer.find_engine()
        except RuntimeError:
            self.skipTest('Requires XeLaTeX')
        renderer.validate(self.data)
        renderer.build(self.data, self.output)
        self.assertIn(r'\begin{document}', files.source_file(self.project).read_text(encoding='utf-8'))
        build = self.project / 'build'
        for name in [self.pdf.stem+'.aux', self.pdf.stem+'.log', 'compile-1.txt', 'compile-2.txt']:
            self.assertTrue((build / name).is_file(), name)
        self.assertEqual((build / self.pdf.name).read_bytes(), self.pdf.read_bytes())
        self.assertEqual(list(self.output.rglob('*.*')), [self.pdf])
        self.assertFalse(any((files.latex_root(self.output) / '.runs').iterdir()))
