"""Native LaTeX output isolation and failure protection."""
import copy,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import build_pdf as r
class PipelineTests(unittest.TestCase):
 def data(self):
  return json.loads((Path(__file__).resolve().parents[1]/'references/samples/demo_summary.json').read_text())
 def test_separate_source_and_checks_are_isolated(self):
  d = self.data()
  d['settings']['layout'] = 'separate'
  first = d['lectures'][0]
  second = copy.deepcopy(first)
  second.update(id='L5', title='SECONDLECTURE', source_name='second.pdf')
  first['self_checks'][0].update(question='FIRSTQUESTION', answer='FIRSTANSWER')
  second['self_checks'][0].update(question='SECONDQUESTION', answer='SECONDANSWER')
  d['lectures'].append(second)
  r.validate(d)
  tex = r.summary_tex(d, [first])
  for text in ('FIRSTQUESTION', 'FIRSTANSWER'):
   self.assertIn(text, tex)
  for text in ('SECONDLECTURE', 'SECONDQUESTION', 'SECONDANSWER'):
   self.assertNotIn(text, tex)

 def test_nested_section_keeps_its_brief_and_paragraphs_in_place(self):
  d = self.data()
  r.validate(d)
  tex = r.summary_tex(d, d['lectures'])
  labels = r.LABELS[d['settings']['language']]
  _, overview_and_body = tex.split(r'\parttitle{'+labels['overall']+'}', 1)
  mind_map, outline_and_synthesis = overview_and_body.split(r'\reviewheading{'+labels['outline']+'}', 1)
  outline, synthesis_and_body = outline_and_synthesis.split(r'\reviewheading{'+labels['synthesis']+'}', 1)
  synthesis, body = synthesis_and_body.split(r'\parttitle{'+labels['ideas']+'}', 1)
  sections = d['lectures'][0]['sections']
  child = sections[1]['subsections'][0]
  section_title = f'1.2.1 · {child["heading"]}'
  self.assertIn(section_title, mind_map)
  self.assertNotIn(child['brief'], mind_map)
  self.assertIn(section_title, body)
  self.assertLess(outline.index(section_title), outline.index(child['brief']))
  self.assertNotIn(child['brief'], synthesis)
  self.assertIn(sections[0]['synthesis']+r'\par'+'\n'+sections[1]['synthesis']+r'\par', synthesis)
  self.assertNotIn(r'\hyperlink', synthesis)
  self.assertNotIn('[1.', synthesis)
  definitions = child['concept_entries'][0]['details']
  first, second = child['main_idea']
  logic = child['logic_steps'][0]['heading']
  order = [body.index(text) for text in (definitions, first, second, logic)]
  self.assertEqual(order, sorted(order))
  self.assertIn(first+r'\par'+'\n'+second+r'\par', body)

 def test_compiled_summary_has_tree_hierarchy_and_dedicated_pages(self):
  try:
   engine = r.find_engine()
   import pymupdf
  except (ImportError, RuntimeError):
   self.skipTest('XeLaTeX and PyMuPDF are required')
  data = self.data()
  r.validate(data)
  with tempfile.TemporaryDirectory() as folder:
   content = r.compile_tex(r.summary_tex(data, data['lectures']), Path(folder), engine)
  with pymupdf.open(stream=content, filetype='pdf') as pdf:
   labels = r.LABELS[data['settings']['language']]
   pages = [''.join(page.get_text().split()) for page in pdf]
   ideas_heading = ''.join(labels['ideas'].split())
   ideas_page = next(i for i, text in enumerate(pages) if ideas_heading in text)
   last_overview = ''.join(data['lectures'][0]['sections'][-1]['synthesis'].split())
   self.assertGreater(ideas_page, 0)
   self.assertIn(last_overview, ''.join(pages[:ideas_page]))
   self.assertNotIn(last_overview, ''.join(pages[ideas_page:]))
   self.assertNotIn(labels['concepts'].split('/')[0].strip(), ''.join(pages[:ideas_page]))
   question_heading = ''.join(labels['self_checks'].split())
   answer_heading = ''.join(labels['answers'].split())
   question_page = next(i for i, text in enumerate(pages) if question_heading in text)
   answer_page = next(i for i, text in enumerate(pages) if answer_heading in text)
   section = data['lectures'][0]['sections'][1]
   last_explanation = section['subsections'][0]['logic_steps'][-1]['heading']
   body_page = next(i for i, text in enumerate(pages) if last_explanation in text)
   self.assertLess(body_page, question_page)
   self.assertLess(question_page, answer_page)
   for item in data['lectures'][0]['self_checks']:
    self.assertIn(''.join(item['question'].split()), ''.join(pages[question_page:answer_page]))
    self.assertIn(''.join(item['answer'].split()), ''.join(pages[answer_page:]))
    self.assertNotIn(''.join(item['question'].split()), ''.join(pages[answer_page:]))
   spans = [span for page in pdf for block in page.get_text('dict')['blocks']
            for line in block.get('lines', []) for span in line['spans']]
   parent = next(span for span in spans if section['heading'] in span['text'])
   child_heading = section['subsections'][0]['heading']
   child = next(span for span in spans if child_heading in span['text'])
   self.assertGreater(child['bbox'][0], parent['bbox'][0])
   self.assertTrue(any(0 < path['rect'].width < 17 and path['rect'].height == 0
                       for path in pdf[0].get_drawings()))
   self.assertTrue(all(link.get('page', -1) >= 0 for link in pdf[0].get_links()))
   body_heading = ''.join(labels['ideas'].split('/')[0].split())
   first_body_span = next(i for i, span in enumerate(spans)
                          if body_heading in ''.join(span['text'].split()))
   body_spans = spans[first_body_span:]
   def font_size(needle):
    return next(span['size'] for span in body_spans if needle in span['text'])
   concepts_heading = labels['concepts'].split('/')[0].strip()
   self.assertAlmostEqual(font_size(section['heading']), font_size(child_heading), delta=.1)
   self.assertAlmostEqual(font_size(child_heading), font_size(concepts_heading), delta=.1)
   term = next(span for span in body_spans if span['text'].strip() == '单产')
   self.assertNotIn('Bold', term['font'])
   self.assertGreater(font_size(concepts_heading), term['size'])
   for span in spans:
    if span['font'].startswith(('LMSans', 'Fandol')):
     self.assertIn(round(span['size'], 1), (10.8, 12.6, 17.9))
     self.assertEqual('Bold' in span['font'], span['size'] > 11, span)

 def test_combined_questions_are_grouped_before_their_matching_answers(self):
  d = self.data()
  second = copy.deepcopy(d['lectures'][0])
  second['id'] = 'L5'
  second['self_checks'] = [{
   'category': 'concept', 'question': 'ANOTHERCONCEPTQUESTION',
   'answer': 'ANOTHERCONCEPTANSWER', 'explanation': 'Reasoning',
  }]
  d['lectures'].append(second)
  d['self_checks'] = [{
   'category': 'framework', 'question': 'FRAMEWORKQUESTION',
   'answer': 'FRAMEWORKANSWER', 'explanation': 'Reasoning',
  }]
  r.validate(d)
  tex = r.summary_tex(d, d['lectures'])
  labels = r.LABELS[d['settings']['language']]
  questions, answers = tex.split(labels['answers'], 1)
  calculation, concept = d['lectures'][0]['self_checks']
  for content, field in ((questions, 'question'), (answers, 'answer')):
   ordered = [concept, second['self_checks'][0], calculation, d['self_checks'][0]]
   positions = [content.index(r.rich(check[field])) for check in ordered]
   self.assertEqual(positions, sorted(positions))
  self.assertIn(',start=3]', questions)
  self.assertEqual(answers.count(r'\item '), 4)
  self.assertNotIn(calculation['pitfall'], questions)
  self.assertIn(r'\color{focus}'+labels['trap'], answers)
  self.assertIn(calculation['pitfall'], answers)

 def test_structured_guides_require_detailed_self_checks(self):
  d = self.data()
  lecture = d['lectures'][0]
  del lecture['self_checks'][0]['explanation']
  with self.assertRaisesRegex(ValueError, r'self_checks\[0\]\.explanation'):
   r.validate(d)
  lecture['self_checks'].clear()
  with self.assertRaisesRegex(ValueError, 'requires self-check'):
   r.validate(d)
  d['settings']['layout'] = 'separate'
  with self.assertRaisesRegex(ValueError, 'requires self-check'):
   r.validate(d)

 def test_body_text_is_escaped_and_math_is_native(self):
  self.assertEqual(r.rich('**A&B**'),r'{\color{focus}A\&B}')
  self.assertEqual(r.rich('**$x>0$**'),r'{\color{focus}\(x>0\)}')
  self.assertEqual(r.rich('**A&B**',cheat=True),r'\textbf{A\&B}')
  self.assertIn(r'\frac{a}{b}',r.rich(r'$$\frac{a}{b}$$'))
  self.assertNotIn('svg',r.rich(r'$x_1$'))
 def test_compile_failure_preserves_previous_final(self):
  d=self.data()
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder)/'output';target=r.output_paths(d,root)[0];target.parent.mkdir(parents=True);target.write_bytes(b'previous')
   with patch.object(r,'compile_tex',side_effect=RuntimeError('compile failed')),self.assertRaises(RuntimeError):
    r.build(d,root,overwrite=True)
   self.assertEqual(target.read_bytes(),b'previous')
 def test_group_failure_does_not_publish_partial_outputs(self):
  d=self.data();d['settings']['layout']='separate'
  first=d['lectures'][0];second=copy.deepcopy(first);second['id']='L99';d['lectures']=[first,second]
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder)/'output'
   with patch.object(r,'compile_tex',side_effect=[b'pdf',RuntimeError('second failed')]),patch.object(r,'inspect_rendered',return_value={'errors':[]}),self.assertRaises(RuntimeError):r.build(d,root)
   self.assertTrue(all(not p.exists() for p in r.output_paths(d,root)))
 def test_nonsilent_math_and_equation_grouping(self):
  with self.assertRaises(ValueError):r.rich('$x\ny$')
  tex=r.rich('$$x=1$$\n$$y=2$$')
  self.assertEqual(tex.count(r'\begin{gather*}'),1)
  self.assertIn(r'\\',tex)
if __name__=='__main__':unittest.main()
