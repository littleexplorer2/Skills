"""Exercise the personal notes layout with synthetic sources, including real PDF crops."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_pdf as renderer
import check_pdf
from note_figures import prepare_figures


def notes():
    return json.loads((ROOT / 'references/samples/demo_notes.json').read_text(encoding='utf-8'))


def illustrated():
    data = notes()
    lecture = data['lectures'][0]
    lecture['source_pdf'] = 'course/crop #1.pdf'
    lecture['sections'][0]['blocks'].append({'figure': {
        'page': 2, 'crop': [0, 0, .5, 1], 'width': .3, 'caption': 'Read the left panel.',
    }})
    return data


def make_source(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        doc.new_page(width=300, height=200)
        page = doc.new_page(width=300, height=200)
        page.draw_rect((20, 20, 130, 180), fill=(1, 0, 0))
        page.draw_rect((170, 20, 280, 180), fill=(0, 0, 1))
        doc.save(path)


class NotesContract(unittest.TestCase):
    def test_no_quiz_needed_and_guides_still_require_it(self):
        data = notes()
        for layout in ('combined', 'separate'):
            data['settings']['layout'] = layout
            renderer.validate(data)
            self.assertEqual(check_pdf.expected_settings(data)['mode'], 'summary')
        guide = json.loads((ROOT / 'references/samples/demo_summary.json').read_text(encoding='utf-8'))
        guide['settings']['style'] = 'guide'
        renderer.validate(guide)
        guide['lectures'][0].pop('self_checks')
        with self.assertRaisesRegex(ValueError, 'self-check'):
            renderer.validate(guide)
        cheat = json.loads((ROOT / 'references/samples/demo_cheat.json').read_text(encoding='utf-8'))
        cheat['settings']['style'] = 'notes'
        with self.assertRaisesRegex(ValueError, 'unsupported in cheat'):
            renderer.validate(cheat)

    def test_missing_provenance_empty_topics_and_ambiguous_blocks_rejected(self):
        for change in [
            {'heading': ''}, {'topic': ' '}, {'source_pages': ''}, {'blocks': []},
            {'blocks': [{'text': 'a', 'insight': 'b'}]}, {'blocks': [{'insight': ' '}]},
            {'blocks': [{'flow': ['Start']}]}, {'blocks': [{'table': [['a', 'b'], ['x', 'y', 'z']]}]},
            {'blocks': [{'image': 'foo.png'}]}, {'blocks': [{}]},
        ]:
            data = notes()
            data['lectures'][0]['sections'][0].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'sections'):
                renderer.validate(data)

    def test_bad_figure_paths_pages_and_bounds_rejected(self):
        for path in ['../x.pdf', '/tmp/input.pdf', 'D:/input.pdf', 'my.png', 'dir\\..\\other.pdf', '']:
            data = illustrated()
            data['lectures'][0]['source_pdf'] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'source_pdf'):
                renderer.validate(data)
        for change in [
            {'page': 0}, {'page': True}, {'caption': ''}, {'width': float('nan')},
            {'width': 1.1}, {'crop': [0, 0, 1]}, {'crop': [0, .5, 1, .5]},
            {'crop': [-1, 0, 1, 1]}, {'crop': [0, 0, float('inf'), 1]},
        ]:
            data = illustrated()
            data['lectures'][0]['sections'][0]['blocks'][-1]['figure'].update(change)
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'figure'):
                renderer.validate(data)

    def test_empty_or_missing_page_preserves_old_output_and_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = illustrated()
            lecture = data['lectures'][0]
            source = root / lecture['source_pdf']
            make_source(source)
            previous = source.read_bytes()
            target = renderer.output_paths(data, root / 'out')[0]
            target.parent.mkdir(parents=True)
            target.write_bytes(b'previous')
            for number in (1, 3):
                lecture['sections'][0]['blocks'][-1]['figure']['page'] = number
                renderer.validate(data)
                with self.assertRaisesRegex(ValueError, 'PDF page'):
                    renderer.build(data, root / 'out', input_path=root / 'in.json', overwrite=True)
                self.assertEqual(target.read_bytes(), b'previous')
                self.assertEqual(source.read_bytes(), previous)
            with self.assertRaisesRegex(ValueError, 'aliases'):
                prepare_figures([lecture], root / 'in.json', root / 'temp', [source])

    def test_crop_symlinks_cannot_leave_input_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = illustrated()
            duplicate = root / 'in' / data['lectures'][0]['source_pdf']
            duplicate.parent.mkdir(parents=True)
            make_source(root / 'outside.pdf')
            try:
                duplicate.symlink_to(root / 'outside.pdf')
            except OSError:
                self.skipTest('Symlinks unavailable')
            with self.assertRaisesRegex(ValueError, 'inside'):
                prepare_figures(data['lectures'], root / 'in' / 'in.json', root / 'temp', [])

    def test_blocks_reject_unclosed_emphasis_or_forbidden_file_inclusion(self):
        for text in ('**unclosed', '**$x**$ condition', r'$\includegraphics{image.png}$'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                renderer.note_rich(text)
        with self.assertRaises(ValueError):
            renderer.note_rich('$$x$$', inline=True)

    def test_rotated_crop_uses_visible_coordinates(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = illustrated()
            lecture = data['lectures'][0]
            source = root / lecture['source_pdf']
            make_source(root / 'before.pdf')
            source.parent.mkdir()
            with pymupdf.open(root / 'before.pdf') as original:
                original[1].set_rotation(90)
                original.save(source)
            lecture['sections'][0]['blocks'][-1]['figure']['crop'] = [0, 0, 1, .5]
            prepare_figures([lecture], root / 'in.json', root / 'job', [])
            pix = pymupdf.Pixmap(next((root / 'job').glob('*.png')))
            self.assertEqual(pix.pixel(pix.width // 2, pix.height // 2), (255, 0, 0))


class PrintedNotes(unittest.TestCase):
    def setUp(self):
        try:
            renderer.find_engine()
        except RuntimeError:
            self.skipTest('Requires XeLaTeX')

    def test_white_report_left_edge_and_line_spacing(self):
        data = notes()
        section = data['lectures'][0]['sections'][0]
        section['blocks'][:1] = [
            {'text': 'FirstBaseline ' + 'sample ' * 16 + 'WrappedLine\nSecondBaseline'},
            {'text': r'$$\mathrm{FormulaMarker}=v_0+at$$'},
        ]
        renderer.validate(data)
        with tempfile.TemporaryDirectory() as folder:
            content = renderer.compile_tex(renderer.summary_tex(data, data['lectures']), Path(folder))
        with pymupdf.open(stream=content, filetype='pdf') as doc:
            page = doc[0]
            # Both the page margin and the unused lower page must be unruled white.
            for region in ((4, 50, 40, 720), (55, 600, 540, 740)):
                pixels = page.get_pixmap(clip=pymupdf.Rect(region), alpha=False)
                self.assertTrue(pixels.is_unicolor)
                self.assertEqual(pixels.pixel(0, 0), (255, 255, 255))
            start, wrapped, end = [page.search_for(mark)[0] for mark in
                                   ('FirstBaseline', 'WrappedLine', 'SecondBaseline')]
            # XeLaTeX uses TeX points (72.27 per inch), PDF coordinates use 72.
            self.assertAlmostEqual(wrapped.y0 - start.y0, 14.4 * 72 / 72.27, delta=.05)
            self.assertAlmostEqual(end.y0 - wrapped.y0, (14.4+1.4) * 72 / 72.27, delta=.05)
            formula = page.search_for('FormulaMarker')[0]
            self.assertAlmostEqual(formula.x0, start.x0, delta=2)
            self.assertLess(formula.y0 - end.y0, 24)
            header = page.search_for('物理量')[0]
            self.assertTrue(any(d['fill'] and d['rect'].contains(header)
                                for d in page.get_drawings()))
            self.assertLess(page.search_for('平均速度')[0].y0 - page.search_for('平均速率')[0].y0, 20)
            self.assertGreater(page.search_for('虚构讲义')[0].y0, 760)

    def test_narrow_figure_only_uses_free_space_and_preserves_block_order(self):
        data = illustrated()
        lecture = data['lectures'][0]
        blocks = lecture['sections'][0]['blocks']
        picture = blocks[-1]
        wide = copy.deepcopy(picture)
        wide['figure'].update(width=.8, crop=[0, 0, 1, .32], caption='WideCaption')
        short = copy.deepcopy(picture)
        short['figure'].update(crop=[0, .04, .5, .2], caption='ShortCaption')
        lecture['sections'] = [dict(lecture['sections'][0], blocks=[
            picture, {'text': 'BesideMarker'}, short, {'text': 'BelowMarker ' + 'Long explanation. ' * 8},
            wide, {'text': 'LastMarker'},
        ])]
        renderer.validate(data)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            make_source(root / lecture['source_pdf'])
            renderer.build(data, root / 'out', input_path=root / 'in.json')
            with pymupdf.open(renderer.output_paths(data, root / 'out')[0]) as doc:
                page = doc[0]
                tall, low, wide = [pymupdf.Rect(info['bbox']) for info in page.get_image_info()]
                self.assertAlmostEqual(tall.x0, low.x0, delta=.5)
                self.assertAlmostEqual(tall.x0, wide.x0, delta=.5)
                for mark in ('BesideMarker', 'BelowMarker', 'WideCaption', 'LastMarker'):
                    self.assertEqual(len(page.search_for(mark)), 1)
                side = page.search_for('BesideMarker')[0]
                self.assertGreater(side.x0, tall.x1)
                self.assertLess(side.y1, tall.y1)
                below = page.search_for('BelowMarker')[0]
                self.assertAlmostEqual(below.x0, low.x0, delta=1)
                self.assertGreater(below.y0, low.y1)
                self.assertGreater(page.search_for('WideCaption')[0].y0, wide.y1)
                self.assertGreater(page.search_for('LastMarker')[0].y0, wide.y1)

    def test_long_math_and_display_introductions_return_to_full_width(self):
        data = illustrated()
        lecture = data['lectures'][0]
        picture = lecture['sections'][0]['blocks'][-1]
        picture['figure'].update(width=.64, crop=[0, 0, 1, .6])
        formula = (r'$\frac{\partial E(u,v)}{\partial u} = \left(\sum_{i,j} 2 w(i,j) '
                   r'[I(i+u,j+v)-I(i,j)]\, I_x(i+u,j+v)\right)$')
        lecture['sections'] = [dict(lecture['sections'][0], blocks=[
            picture, {'text': 'FullWidth ' + formula},
            picture, {'text': 'Introduction'}, {'text': '$$v=v_0+at$$'},
        ])]
        renderer.validate(data)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            make_source(root / lecture['source_pdf'])
            renderer.build(data, root / 'out', input_path=root / 'in.json')
            with pymupdf.open(renderer.output_paths(data, root / 'out')[0]) as doc:
                page = doc[0]
                first, second = [pymupdf.Rect(info['bbox']) for info in page.get_image_info()]
                for mark, image in [('FullWidth', first), ('Introduction', second)]:
                    line, = page.search_for(mark)
                    self.assertAlmostEqual(line.x0, image.x0, delta=1)
                    self.assertGreater(line.y0, image.y1)

    def test_source_crop_topic_links_colors_and_page_breaks_in_real_pdf(self):
        data = illustrated()
        first = data['lectures'][0]
        first['sections'][0]['blocks'].insert(0, {'text': r'CourseText **Important** **$r_k>0$**.'})
        first['sections'][0]['blocks'].insert(1, {'insight': 'Derived **StillBlue**.'})
        table = next(b['table'] for b in first['sections'][0]['blocks'] if 'table' in b)
        table[-1] = ['Kernel', '**$17$**', 'Constant']
        second = copy.deepcopy(first)
        second.update(id='L02', title='ChapterTwo')
        second['sections'][0].pop('topic')
        second['sections'][0]['blocks'][-1]['figure'].update(crop=[.5, 0, 1, 1], width=.7)
        data['lectures'].append(second)
        renderer.validate(data)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            make_source(root / first['source_pdf'])
            renderer.build(data, root / 'out', input_path=root / 'in.json')
            pdf = renderer.output_paths(data, root / 'out')[0]
            with pymupdf.open(pdf) as doc:
                self.assertEqual(len(doc), 2)
                self.assertNotIn('ChapterTwo', doc[0].get_text())
                self.assertIn('ChapterTwo', doc[1].get_text())
                for i, page in enumerate(doc):
                    self.assertEqual([link['page'] for link in page.get_links()], [i, i])
                    text = ''.join(page.get_text().split())
                    self.assertIn('PDFp.2', text)
                    self.assertIn('Readtheleftpanel.', text)
                    self.assertIn('路程与位移' if i == 0 else 'Distance与Displacement', text)
                    self.assertIn('最后相除', text)
                    self.assertIn('Averagespeed', text)
                    self.assertNotIn('**', text)
                    self.assertNotIn('r_k', text)
                    images = page.get_images()
                    self.assertEqual(len(images), 1)
                    pix = pymupdf.Pixmap(doc, images[0][0])
                    self.assertEqual(pix.pixel(pix.width // 2, pix.height // 2),
                                     (255, 0, 0) if i == 0 else (0, 0, 255))
                    spans = [s for b in page.get_text('dict')['blocks']
                             for line in b.get('lines', []) for s in line['spans']]
                    # The same size and weight apply to captions, tables, flow nodes,
                    # page furniture and highlights. Mathematical scripts retain their sizes.
                    prose = [s for s in spans if s['font'].startswith(('Fandol', 'LMSans'))]
                    self.assertEqual({round(s['size'], 1) for s in prose}, {10.8, 12.6, 17.9})
                    for span in prose:
                        self.assertEqual('Bold' in span['font'], span['size'] > 11, span)
                    for word in ('Important', 'StillBlue', 'Kernel', 'Read', 'PDF'):
                        mark = next(s for s in prose if word in s['text'])
                        self.assertAlmostEqual(mark['size'], 10.8, delta=.08)
                    # A highlighted formula at the start of a cell must stay on its row.
                    baseline = next(s['origin'][1] for s in spans if 'Kernel' in s['text'])
                    red_number = next(s for s in spans if s['text'].strip() == '17')
                    self.assertEqual(red_number['color'], 0xC72329)
                    self.assertAlmostEqual(baseline, red_number['origin'][1], delta=.5)
                    for word, color in [('CourseText', 0), ('Important', 0xC72329),
                                        ('Derived', 0x1264B4), ('StillBlue', 0x1264B4)]:
                        self.assertTrue(any(word in s['text'] and s['color'] == color for s in spans), word)
                    self.assertTrue(any(s['color'] == 0xC72329 and s['font'].startswith('CMMI')
                                        for s in spans))

    def test_separate_note_checks_follow_only_their_chapter(self):
        data = notes()
        data['settings'].update(layout='separate', language='en')
        second = copy.deepcopy(data['lectures'][0])
        second.update(id='L02', title='OnlySecond')
        second['self_checks'] = [{
            'category': 'concept', 'question': 'Which rule applies to this second example?',
            'answer': 'Apply the second rule.', 'explanation': 'It follows from the given assumptions.',
        }]
        data['lectures'].append(second)
        renderer.validate(data)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'out'
            renderer.build(data, root)
            a, b = renderer.output_paths(data, root)
            with pymupdf.open(a) as first, pymupdf.open(b) as last:
                self.assertEqual(len(first), 1)
                self.assertNotIn('OnlySecond', first[0].get_text())
                self.assertEqual(len(last), 3)
                self.assertIn('Which rule', last[1].get_text())
                self.assertNotIn('Apply the second', last[1].get_text())
                self.assertIn('Apply the second', last[2].get_text())


if __name__ == '__main__':
    unittest.main()
