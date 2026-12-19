"""Validated content contract and output protection, shared by the LaTeX renderer and PDF checker."""

import math, re

from pathlib import Path, PureWindowsPath

PROFILES = {
    'comfortable': (8.2, 9.0),
    'dense': (7.2, 8.2),
    'ultra': (6.6, 7.2),
}

DEFAULT_CHEAT_MARGIN_MM = 3.0

SUMMARY_MIN_FONT_PT = 5.0

LANGUAGES = ('en', 'zh', 'zh-en')
CHECK_CATEGORIES = ('concept', 'calculation', 'framework')

LABELS = {
    'en': {
        'course': 'Course study guide', 'title': 'Lecture Review',
        'subtitle': 'Lecture logic + Exam concepts',
        'source_note': 'Based on supplied course materials. References identify original source pages.',
        'coverage': 'Coverage', 'overall': 'PART I · Course Overview',
        'mind_map': 'Lecture Mind Map', 'outline': 'Annotated Outline', 'synthesis': 'Course Synthesis',
        'ideas': 'PART II · Detailed Review',
        'concepts': 'Concepts and Definitions', 'main_idea': 'Main Ideas', 'logic': 'Teaching Logic',
        'priority': 'Priority', 'keywords': 'Keywords', 'example': 'Example',
        'caution': 'Pitfall', 'self_checks': 'PART III · Self Check',
        'concept': 'Conceptual Understanding', 'calculation': 'Calculations',
        'framework': 'Course Framework and Understanding',
        'answers': 'Answers and Explanations', 'answer': 'Answer',
        'explanation': 'Reasoning', 'trap': 'Trap',
        'cheat_title': 'Cheat Sheet', 'front': 'FRONT', 'back': 'BACK', 'sources': 'Sources',
    },
    'zh': {
        'course': '课程复习资料', 'title': '课程复习', 'subtitle': '讲解逻辑与考试概念',
        'source_note': '根据提供的课程资料整理；出处页码对应原始资料。',
        'coverage': '覆盖范围', 'overall': '第一部分 · 总体内容总结',
        'mind_map': '课件思维导图', 'outline': '课程大纲与简述', 'synthesis': '课件短文总结',
        'ideas': '第二部分 · 内容精讲',
        'concepts': '概念与含义', 'main_idea': '主要内容与思想', 'logic': '讲解逻辑',
        'priority': '优先级', 'keywords': '关键词', 'example': '例子', 'caution': '易错点',
        'self_checks': '第三部分 · 习题自测',
        'concept': '概念辨析', 'calculation': '公式计算', 'framework': '课程框架与理解',
        'answers': '答案与解析', 'answer': '答案', 'explanation': '解题思路', 'trap': '设陷点',
        'cheat_title': '考试速查表', 'front': '正面', 'back': '背面', 'sources': '来源',
    },
    'zh-en': {
        'course': '课程复习资料 / Course study guide', 'title': '课程复习 / Lecture Review',
        'subtitle': '讲解逻辑与考试概念 / Lecture logic + Exam concepts',
        'source_note': '根据提供的课程资料整理；出处页码对应原始资料。 / References identify original source pages.',
        'coverage': '覆盖范围 / Coverage', 'overall': '第一部分 · 总体内容总结 / Overview',
        'mind_map': '课件思维导图 / Mind Map', 'outline': '课程大纲与简述 / Annotated Outline', 'synthesis': '课件短文总结 / Course Synthesis',
        'ideas': '第二部分 · 内容精讲 / Detailed Review',
        'concepts': '概念与含义 / Concepts and Definitions', 'main_idea': '主要内容与思想 / Main Ideas',
        'logic': '讲解逻辑 / Teaching Logic',
        'priority': '优先级 / Priority', 'keywords': '关键词 / Keywords',
        'example': '例子 / Example', 'caution': '易错点 / Pitfall',
        'self_checks': '第三部分 · 习题自测 / Self Check',
        'concept': '概念辨析 / Conceptual Understanding', 'calculation': '公式计算 / Calculations',
        'framework': '课程框架与理解 / Course Framework',
        'answers': '答案与解析 / Answers and Explanations', 'answer': '答案 / Answer',
        'explanation': '解题思路 / Reasoning', 'trap': '设陷点 / Trap',
        'cheat_title': '考试速查表 / Cheat Sheet', 'front': '正面 / FRONT', 'back': '背面 / BACK', 'sources': '来源 / Sources',
    },
}

def require(obj, key, typ, path='$', *, optional=False, nonempty=False):
    field = f'{path}.{key}'
    if key not in obj:
        if optional:
            return
        raise ValueError(f'{field}: required field is missing')
    if type(obj[key]) is not typ:
        raise ValueError(f'{field}: expected {typ.__name__}, got {type(obj[key]).__name__}')
    if nonempty and not obj[key].strip():
        raise ValueError(f'{field}: must not be empty')

def object_fields(value, path, allowed):
    if not isinstance(value, dict):
        raise ValueError(f'{path}: expected object, got {type(value).__name__}')
    unknown = set(value) - set(allowed)
    if unknown:
        raise ValueError(f'{path}: unknown field(s): {", ".join(sorted(unknown))}')

def string_fields(obj, fields, path, *, required=False):
    for key in fields:
        require(obj, key, str, path, optional=not required, nonempty=required)

def validate_checks(checks, path, *, summary):
    if not isinstance(checks, list):
        raise ValueError(f'{path}: expected list')
    required = ('question', 'answer')
    optional = ()
    if summary:
        required += ('category', 'explanation')
        optional = ('pitfall',)
    for i, check in enumerate(checks):
        p = f'{path}[{i}]'
        object_fields(check, p, required + optional)
        string_fields(check, required, p, required=True)
        if summary:
            if check['category'] not in CHECK_CATEGORIES:
                raise ValueError(f'{p}.category: must be one of {", ".join(CHECK_CATEGORIES)}')
            require(check, 'pitfall', str, p, optional=True, nonempty=True)


def validate_teaching(content, path, doc):
    summary = doc['mode'] == 'summary'
    for key in ('logic_steps', 'concept_entries'):
        require(content, key, list, path, optional=not summary)
    steps = content.get('logic_steps', [])
    entries = content.get('concept_entries', [])
    if summary and not steps:
        raise ValueError(f'{path}.logic_steps: each section requires at least one teaching step')
    if not summary and not entries:
        raise ValueError(f'{path}.concept_entries: each cheat lecture requires at least one concept entry')
    for j, step in enumerate(steps):
        q = f'{path}.logic_steps[{j}]'
        object_fields(step, q, ('heading', 'detail', 'source_pages'))
        string_fields(step, ('heading', 'detail', 'source_pages'), q, required=True)
    for j, entry in enumerate(entries):
        q = f'{path}.concept_entries[{j}]'
        object_fields(entry, q, ('heading', 'details', 'keywords', 'formula', 'example', 'caution', 'priority', 'source_pages', 'cheat_text', 'page'))
        string_fields(entry, ('heading', 'source_pages'), q, required=True)
        string_fields(entry, ('details', 'formula', 'example', 'caution', 'priority', 'cheat_text'), q)
        if summary:
            require(entry, 'details', str, q, nonempty=True)
        raw = re.sub(r'\$\$[\s\S]+?\$\$|\$[^$\n]+?\$', '', entry.get('formula', ''))
        if re.search(r'[_^]|[∫Σ∑]', raw):
            raise ValueError(f'{q}.formula: use math delimiters for mathematical notation')
        if 'keywords' in entry:
            require(entry, 'keywords', list, q)
            for k, keyword in enumerate(entry['keywords']):
                if not isinstance(keyword, str) or not keyword.strip():
                    raise ValueError(f'{q}.keywords[{k}]: expected nonempty string')
        if entry.get('page') is not None and (type(entry['page']) is not int or entry['page'] not in (1, 2)):
            raise ValueError(f'{q}.page: must be null, 1 or 2')
        if not summary:
            require(entry, 'cheat_text', str, q, nonempty=True)
            if doc['settings'].get('sides') == 'single' and entry.get('page') == 2:
                raise ValueError(f'{q}.page: page 2 is incompatible with settings.sides=single')


def text_list(value, path, *, minimum=1):
    if not isinstance(value, list) or len(value) < minimum:
        raise ValueError(f'{path}: expected a list of at least {minimum} nonempty text entries')
    for index, entry in enumerate(value):
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError(f'{path}[{index}]: expected nonempty string')


def is_notes(doc):
    # Older summary inputs have no style and retain their detailed guide layout.
    return doc['mode'] == 'summary' and doc['settings'].get('style') == 'notes'


def validate_figure(figure, path):
    object_fields(figure, path, ('page', 'crop', 'caption', 'width'))
    require(figure, 'caption', str, path, nonempty=True)
    require(figure, 'page', int, path)
    if figure['page'] < 1:
        raise ValueError(f'{path}.page: expected a 1-based PDF page')
    require(figure, 'crop', list, path)
    if len(figure['crop']) != 4:
        raise ValueError(f'{path}.crop: expected [left, top, right, bottom]')
    x0, y0, x1, y1 = [finite_number(v, path + '.crop') for v in figure['crop']]
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError(f'{path}.crop: expected an ordered rectangle within [0, 1]')
    if not 0 < finite_number(figure.get('width', .5), path + '.width') <= 1:
        raise ValueError(f'{path}.width: expected a fraction in (0, 1]')


def validate_note_sections(lecture, path):
    sections = lecture['sections']
    if not sections:
        raise ValueError(f'{path}.sections: expected nonempty list')
    has_figure = False
    for i, section in enumerate(sections):
        p = f'{path}.sections[{i}]'
        object_fields(section, p, ('heading', 'topic', 'source_pages', 'blocks'))
        string_fields(section, ('heading', 'source_pages'), p, required=True)
        require(section, 'topic', str, p, optional=True, nonempty=True)
        require(section, 'blocks', list, p)
        if not section['blocks']:
            raise ValueError(f'{p}.blocks: expected nonempty list')
        for j, block in enumerate(section['blocks']):
            q = f'{p}.blocks[{j}]'
            object_fields(block, q, ('text', 'insight', 'flow', 'table', 'figure'))
            if len(block) != 1:
                raise ValueError(f'{q}: use exactly one block type')
            kind, value = next(iter(block.items()))
            if kind in ('text', 'insight'):
                require(block, kind, str, q, nonempty=True)
            elif kind == 'flow':
                text_list(value, q + '.flow', minimum=2)
            elif kind == 'table':
                if not isinstance(value, list) or len(value) < 2:
                    raise ValueError(f'{q}.table: expected a header and data rows')
                for k, row in enumerate(value):
                    text_list(row, f'{q}.table[{k}]', minimum=2)
                    if len(row) != len(value[0]):
                        raise ValueError(f'{q}.table[{k}]: inconsistent column count')
            else:
                has_figure = True
                validate_figure(value, q + '.figure')
    if has_figure:
        # Stage the source alongside the JSON. Never interpolate a file path into TeX.
        require(lecture, 'source_pdf', str, path, nonempty=True)
        filename = lecture['source_pdf']
        if (PureWindowsPath(filename).anchor or '..' in PureWindowsPath(filename).parts
                or '\\' in filename or ':' in filename or '\0' in filename
                or Path(filename).suffix.lower() != '.pdf'):
            raise ValueError(f'{path}.source_pdf: expected a relative PDF path under the input directory')
    elif 'source_pdf' in lecture:
        raise ValueError(f'{path}.source_pdf: only used with figure blocks')


def validate_sections(sections, path, doc, section_ids, *, top_level=True):
    if not isinstance(sections, list) or not sections:
        raise ValueError(f'{path}: expected nonempty list')
    prose_fields = ('id', 'heading', 'source_pages', 'brief')
    fields = prose_fields + ('main_idea', 'concept_entries', 'logic_steps', 'subsections')
    if top_level:
        fields += ('synthesis',)
    for i, section in enumerate(sections):
        p = f'{path}[{i}]'
        object_fields(section, p, fields)
        string_fields(section, prose_fields, p, required=True)
        identity = section['id']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', identity):
            raise ValueError(f'{p}.id: use letters, numbers, hyphens or underscores')
        if identity in section_ids:
            raise ValueError(f'{p}.id: duplicate section ID {identity!r}')
        section_ids.add(identity)
        text_list(section.get('main_idea'), p + '.main_idea', minimum=2)
        validate_teaching(section, p, doc)
        if top_level:
            require(section, 'synthesis', str, p, nonempty=True)
            if len(section['synthesis'].strip().splitlines()) != 1:
                raise ValueError(f'{p}.synthesis: write a single paragraph')
        if 'subsections' in section:
            validate_sections(section['subsections'], p + '.subsections', doc, section_ids, top_level=False)


def finite_number(value, path):
    try:
        valid = type(value) in (float, int) and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'{path}: expected finite number')
    return float(value)

def resolve_font_bounds(settings):
    low, high = PROFILES[settings['font_profile']]
    if 'min_font_pt' in settings:
        requested = finite_number(settings['min_font_pt'], '$.settings.min_font_pt')
        if not low <= requested <= high:
            raise ValueError(f'$.settings.min_font_pt: must be between {low} and {high} for the selected profile')
        low = requested
    return low, high

def validate(d):
    object_fields(d, '$', ('mode', 'meta', 'settings', 'lectures', 'cross_lecture_links', 'self_checks'))
    require(d,'mode',str)
    require(d,'lectures',list)
    if not d['lectures']:
        raise ValueError('Must include at least one lecture')
    require(d,'settings',dict)
    require(d,'meta',dict)
    if d['mode'] not in ('summary','cheat'):
        raise ValueError('$.mode: must be summary or cheat')
    summary = d['mode'] == 'summary'
    notes = is_notes(d)
    if summary and d['settings'].get('style', 'guide') not in ('notes', 'guide'):
        raise ValueError('$.settings.style: expected notes or guide')
    object_fields(d['meta'], '$.meta', ('title', 'course', 'course_code', 'subtitle', 'source_note'))
    string_fields(d['meta'], ('title', 'course', 'course_code', 'subtitle', 'source_note'), '$.meta')
    code=d['meta'].get('course_code','')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{1,31}', code) or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])',code):
        raise ValueError('meta.course_code must contain the confirmed course code (e.g. IERG4190)')
    if 'cross_lecture_links' in d:
        if notes:
            raise ValueError('$.cross_lecture_links: put connections next to their topics in blocks')
        if summary:
            raise ValueError('$.cross_lecture_links: include cross-lecture connections in the synthesis prose')
        require(d, 'cross_lecture_links', list)
        for i, link in enumerate(d['cross_lecture_links']):
            if not isinstance(link, str) or not link.strip():
                raise ValueError(f'$.cross_lecture_links[{i}]: expected nonempty string')
    ids = set()
    lecture_fields = ('id', 'title', 'source_name', 'self_checks')
    if summary:
        lecture_fields += ('sections',)
        if notes:
            lecture_fields += ('source_pdf',)
    else:
        lecture_fields += ('core_question', 'overview', 'logic_steps', 'concept_entries')
    for i, lec in enumerate(d['lectures']):
        p = f'$.lectures[{i}]'
        object_fields(lec, p, lecture_fields)
        for k in ('id','title','source_name'):
            require(lec,k,str,p,nonempty=True)
        identity = lec['id'].strip()
        if identity in ids:
            raise ValueError(f'{p}.id: duplicate lecture ID {identity!r}')
        ids.add(identity)
        if summary:
            require(lec, 'sections', list, p)
            if notes:
                validate_note_sections(lec, p)
            else:
                validate_sections(lec['sections'], p + '.sections', d, set())
        else:
            string_fields(lec, ('core_question', 'overview'), p)
            validate_teaching(lec, p, d)
    lecture_scopes(d['lectures'])
    s=d['settings']
    object_fields(s, '$.settings', ('layout', 'style', 'sides', 'orientation', 'columns', 'font_profile', 'language', 'margin_mm', 'min_font_pt'))
    applicable = {'layout', 'language', 'style'} if summary else {'sides', 'orientation', 'columns', 'font_profile', 'language', 'margin_mm', 'min_font_pt'}
    unused = set(s) - applicable
    if unused:
        raise ValueError(f'$.settings: unsupported in {d["mode"]} mode: {", ".join(sorted(unused))}')
    require(s, 'language', str, '$.settings')
    if s['language'] not in LANGUAGES:
        raise ValueError('$.settings.language: must be en, zh or zh-en')
    for key, values in (('layout', ('combined', 'separate')), ('sides', ('single', 'duplex')),
                        ('orientation', ('portrait', 'landscape')), ('font_profile', tuple(PROFILES))):
        if key in s:
            require(s, key, str, '$.settings')
            if s[key] not in values:
                raise ValueError(f'$.settings.{key}: must be one of {", ".join(values)}')
    if 'columns' in s and (type(s['columns']) is not int or s['columns'] not in (2, 3)):
        raise ValueError('$.settings.columns: must be integer 2 or 3')
    if 'margin_mm' in s:
        margin = finite_number(s['margin_mm'], '$.settings.margin_mm')
        if not 2.0 <= margin <= 12.0:
            raise ValueError('$.settings.margin_mm: must be between 2 and 12 mm')
    if 'min_font_pt' in s:
        if 'font_profile' not in s:
            raise ValueError('$.settings.min_font_pt: requires font_profile')
        resolve_font_bounds(s)
    if d['mode']=='cheat':
        if s.get('sides') not in ('single','duplex'):
            raise ValueError('cheat mode requires explicit settings.sides = single|duplex')
        if s.get('orientation') not in ('portrait','landscape'):
            raise ValueError('cheat mode requires explicit settings.orientation = portrait|landscape')
        if s.get('columns') not in (2,3):
            raise ValueError('cheat mode requires explicit settings.columns = 2|3')
        if s.get('font_profile') not in PROFILES:
            raise ValueError('cheat mode requires explicit settings.font_profile = comfortable|dense|ultra')
    elif s.get('layout') not in ('combined','separate'):
        raise ValueError('summary mode requires explicit settings.layout = combined|separate')
    global_checks = d.get('self_checks', [])
    validate_checks(global_checks, '$.self_checks', summary=summary)
    for i, lec in enumerate(d['lectures']):
        path = f'$.lectures[{i}].self_checks'
        checks = lec.get('self_checks', [])
        validate_checks(checks, path, summary=summary)
        if summary and not notes and s['layout'] == 'separate' and not checks:
            raise ValueError(f'{path}: each separate study guide requires self-check questions')
    if summary:
        if s['layout'] == 'separate' and global_checks:
            raise ValueError('summary/separate requires self-checks in lectures[].self_checks')
        if not notes and not (global_checks or any(lec.get('self_checks') for lec in d['lectures'])):
            raise ValueError('summary/combined: the study guide requires self-check questions')
    else:
        items = cheat_items(d)
        if s['sides'] == 'duplex':
            split_two(items)

def cheat_items(d):
    items=[]
    for lec in d['lectures']:
        for entry in lec.get('concept_entries',[]):
            items.append({'lecture':lec['id'], 'topic':entry.get('heading',''), 'text':entry['cheat_text'],
                          'formula':entry.get('formula',''), 'pages':entry.get('source_pages',''),
                          'page':entry.get('page',None)})
    if not items: raise ValueError('No concept entries for cheat sheet')
    return items

def item_weight(item):
    # CJK characters occupy more width; formulas often cost extra line breaks.
    t=item['text']+' '+item['topic']+' '+item['formula']
    han=sum(1 for c in t if '\u3400'<=c<='\u9fff')
    return 55 + 1.3*han + .8*(len(t)-han) + 15*t.count('\n')

def split_two(items):
    user_assigned=[v for v in items if v['page'] is not None]
    if user_assigned:
        for v in user_assigned:
            if v['page'] not in (1,2):raise ValueError('cheat page must be 1 or 2')
        loads = {p: sum(item_weight(v) for v in items if v['page'] == p) for p in (1, 2)}
        pages = {1: [], 2: []}
        for v in items:
            p = v['page']
            if p is None:
                p = min((1, 2), key=lambda face: loads[face])
                loads[p] += item_weight(v)
            pages[p].append(v)
        if not pages[1] or not pages[2]:
            raise ValueError('Duplex requires content on both faces; revise concept_entries[].page assignments')
        return [pages[1],pages[2]]
    if len(items)<2:
        raise ValueError('Duplex requires at least two concept entries; provide content for both faces')
    cumulative=[]; running=0
    for i in items[:-1]:
        running+=item_weight(i);cumulative.append(running)
    half=(running+item_weight(items[-1]))/2
    split=min(range(1,len(items)),key=lambda i:abs(cumulative[i-1]-half))
    return [items[:split],items[split:]]

def numeric_scope_id(identity):
    """Normalize a confirmed source number without changing its content label."""
    match = re.fullmatch(r'(?:[A-Za-z]+[ _-]*)?([0-9]+(?:[._][0-9]+)*)', identity.strip())
    if not match:
        raise ValueError('Lecture ID requires a confirmed numeric hierarchy (e.g. L01, S03_01 or 03.01)')
    return '.'.join(f'{int(part):02d}' for part in re.split(r'[._]', match.group(1)))


def lecture_scopes(lectures):
    scopes = []
    for i, lecture in enumerate(lectures):
        try:
            scopes.append(numeric_scope_id(lecture['id']))
        except ValueError as error:
            raise ValueError(f'$.lectures[{i}].id: {error}') from error
    if not scopes:
        raise ValueError('Must include at least one lecture')
    if len(set(scopes)) != len(scopes):
        raise ValueError('Lecture IDs produce colliding filenames')
    return scopes


def group_scope(scopes):
    if len(scopes) == 1:
        return scopes[0]
    components = [tuple(int(part) for part in scope.split('.')) for scope in scopes]
    numbers = [parts[-1] for parts in components]
    if (all(parts[:-1] == components[0][:-1] for parts in components)
            and numbers == list(range(numbers[0], numbers[0] + len(scopes)))):
        return f'{scopes[0]}-{scopes[-1]}'
    return '+'.join(scopes)


def output_paths(d, output):
    if output.suffix.lower() == '.pdf':
        raise ValueError('--output is the shared Skills repository output directory, not a PDF filename')
    code=d['meta']['course_code']
    scopes=lecture_scopes(d['lectures'])
    if d['mode']=='summary' and d['settings']['layout']=='separate':
        names=[f'{code}__{scope}__StudyGuide.pdf' for scope in scopes]
    else:
        kind='StudyGuide' if d['mode']=='summary' else 'CheatSheet'
        names=[f'{code}__{group_scope(scopes)}__{kind}.pdf']
    return [output/'lecture-review-pdf'/code/name for name in names]

def paths_alias(left, right):
    if left.resolve() == right.resolve():
        return True
    return left.exists() and right.exists() and left.samefile(right)

def preflight_outputs(paths, input_path=None, overwrite=False):
    for target in paths:
        if input_path is not None and paths_alias(target, input_path):
            raise ValueError(f'Output aliases input: {target}; choose a different destination')
        if target.exists():
            if not target.is_file():
                raise ValueError(f'Output is not a regular file: {target}')
            if not overwrite:
                raise ValueError(f'Output already exists: {target}; use --overwrite only to intentionally replace it')
        for parent in target.parents:
            if parent.exists():
                if not parent.is_dir():
                    raise ValueError(f'Output parent is not a directory: {parent}')
                break

def save_pdf(path, content, *, overwrite=False, input_path=None):
    preflight_outputs([path], input_path, overwrite)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('wb' if overwrite else 'xb') as stream:
        stream.write(content)

def font_candidates(low, high):
    font = high
    while font > low + 1e-8:
        yield round(font, 4)
        font = round(font - .2, 4)
    yield low
