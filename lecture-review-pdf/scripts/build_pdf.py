#!/usr/bin/env python3
"""Compile validated lecture JSON with XeLaTeX. No HTML or SVG math backend."""
from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from content_model import *
from latex_files import latex_root, preflight_projects, project_for, publish, source_file
from note_figures import figure_name, prepare_figures

UNICODE_MATH = {
 'ω':r'\omega','Ω':r'\Omega','π':r'\pi','δ':r'\delta','τ':r'\tau',
 'α':r'\alpha','φ':r'\phi','θ':r'\theta','λ':r'\lambda','ρ':r'\rho',
 'ℓ':r'\ell','Σ':r'\Sigma','∑':r'\sum','∫':r'\int','∞':r'\infty',
 '→':r'\to','↔':r'\leftrightarrow','≤':r'\leq','≥':r'\geq','≠':r'\ne',
 '≈':r'\approx','×':r'\times','÷':r'\div','−':'-','½':r'\frac{1}{2}',
 '′':r'{}^{\prime}','⟨':r'\langle','⟩':r'\rangle',
}
ESCAPES={'\\':r'\textbackslash{}','{':r'\{','}':r'\}','%':r'\%','&':r'\&',
 '#':r'\#','_':r'\_','^':r'\textasciicircum{}','~':r'\textasciitilde{}','$':r'\$'}
MATH_RE = re.compile(r'(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)')
FORBIDDEN_MATH = re.compile(r'\\(?:input|include|includegraphics|write\w*|open\w*|read|catcode|csname|def|gdef|edef|let|usepackage|documentclass|special|directlua|immediate|endinput)\b')

def esc(value):
    result=[]
    for c in str(value or ''):
        if c in UNICODE_MATH:result.append(r'\ensuremath{'+UNICODE_MATH[c]+'}')
        elif '₀' <= c <= '₉':result.append(r'\ensuremath{_{'+str(ord(c)-ord('₀'))+'}}')
        elif c in '⁰¹²³⁴⁵⁶⁷⁸⁹':result.append(r'\ensuremath{^{'+str('⁰¹²³⁴⁵⁶⁷⁸⁹'.index(c))+'}}')
        else:result.append(ESCAPES.get(c,c))
    return ''.join(result)

def rich(value, *, compact=False, cheat=False):
    """Escape prose, preserve explicit LaTeX math, reject incomplete delimiters."""
    if not cheat and '**' in str(value or ''):
        return note_rich(value, compact=compact)
    result=[]
    for part in MATH_RE.split(str(value or '')):
        if MATH_RE.fullmatch(part):
            display=part.startswith('$$');tex=part[2:-2] if display else part[1:-1]
            if FORBIDDEN_MATH.search(tex):raise ValueError('Only mathematical LaTeX is allowed in math fields')
            result.append(('\n\\[\n'+tex+'\n\\]\n') if display else r'\('+tex+r'\)')
        else:
            if '$' in part:raise ValueError('Unmatched or multiline inline math delimiter')
            bits=re.split(r'(\*\*.+?\*\*)',part,flags=re.S)
            text=''.join(r'\textbf{'+esc(x[2:-2])+'}' if x.startswith('**') and x.endswith('**') else esc(x) for x in bits)
            result.append(text.replace('\n', '\n\\par\n'))
    joined=''.join(result)
    # Consecutive display expressions share a gather environment and one spacing block.
    joined=re.sub(r'\\\]\s*(?:\\par\s*)?\\\[', lambda m:r'\\', joined)
    joined=joined.replace(r'\[',r'\begin{gather*}').replace(r'\]',r'\end{gather*}')
    if compact:
        # Authoring newlines around a display are layout boundaries, not empty
        # prose paragraphs. Retain normal paragraph breaks elsewhere.
        joined=re.sub(r'(?:\s*\\par\s*)?(\\begin\{gather\*\})', lambda m:'\n'+m[1], joined)
        joined=re.sub(r'(\\end\{gather\*\})(?:\s*\\par\s*)?', lambda m:m[1]+'\n', joined)
    return joined

SUMMARY_STYLES = r"""
% Three text styles shared by notes, long guides and their exercises.
\linespread{1}
\renewcommand{\familydefault}{\sfdefault}
\newcommand{\reviewbody}{\normalfont\sffamily\mdseries\fontsize{10.8}{14.4}\selectfont}
\newcommand{\reviewmajor}{\sffamily\bfseries\fontsize{18}{21}\selectfont}
\newcommand{\reviewminor}{\sffamily\bfseries\fontsize{12.6}{15.4}\selectfont}
\definecolor{focus}{HTML}{C72329}
\newcommand{\topic}[2]{%
  \par\Needspace{6\baselineskip}\vspace{5pt}%
  {\reviewminor\color{accent}#1\quad{\reviewbody\color{black!65}#2}\par}\nobreak\vspace{1pt}}
\newcommand{\reviewheading}[1]{%
  \par\Needspace{3\baselineskip}\smallskip
  {\reviewminor\color{accent}#1\par}\nobreak}
\newcommand{\parttitle}[1]{%
  \par\Needspace{7\baselineskip}\vspace{8pt}{\reviewmajor\color{accent}#1\par}%
  \nobreak\vspace{3pt}\hrule\vspace{6pt}}
\newlength{\mapstep}
\newsavebox{\maplabelbox}
\colorlet{mapline}{accent!62}
% The connector heights follow the label box, including any wrapped lines.
\newcommand{\mapstem}{%
  \makebox[\mapstep][l]{\hspace*{.5\mapstep}\color{mapline}%
  \vrule width .55pt height \ht\maplabelbox depth \dp\maplabelbox}}
\newcommand{\mapgap}{\hspace*{\mapstep}}
\newcommand{\mapelbow}[1]{%
  \makebox[\mapstep][l]{\hspace*{.5\mapstep}\color{mapline}%
  \rlap{\vrule width .55pt height \ht\maplabelbox depth #1\relax}%
  \raisebox{.35em}[0pt][0pt]{\rule{.5\mapstep}{.55pt}}}}
\newcommand{\mapchildstem}{%
  \rlap{\hspace*{.5\mapstep}\color{mapline}%
  \raisebox{\dimexpr-\dp\maplabelbox\relax}[0pt][0pt]{\rule{.55pt}{3pt}}}}
\newcommand{\maprow}[4]{%
  \par\begingroup\setlength{\parskip}{0pt}%
  \sbox{\maplabelbox}{\parbox[t]{\dimexpr\linewidth-#1\mapstep\relax}{%
    \raggedright\strut#3\strut\par\vspace{3pt}}}%
  \Needspace{\dimexpr\ht\maplabelbox+\dp\maplabelbox\relax}%
  \nointerlineskip\noindent#2#4\usebox{\maplabelbox}\par\endgroup}
"""


NOTE_STYLES = r"""
\usepackage{graphicx,tabularx,colortbl}
\setlength{\mathindent}{0pt}
\definecolor{ink}{HTML}{192838}
\definecolor{secondary}{HTML}{526477}
\definecolor{hairline}{HTML}{CDD6DE}
\definecolor{panel}{HTML}{EDF1F5}
\definecolor{insight}{HTML}{1264B4}
\colorlet{accent}{focus}
\newcommand{\notemeta}{\reviewbody\color{secondary}}
\newcommand{\notechapter}[3]{%
  {\reviewmajor\color{ink}%
    {\color{focus}#1}\hspace{.55em}#2\par}\nobreak
  \vspace{2pt}{\color{ink}#3\par}\nobreak
  \vspace{5pt}{\color{hairline}\hrule height .6pt}\nobreak}
\newcommand{\notetopic}[4]{%
  \par\Needspace{4\baselineskip}\addvspace{7pt}%
  \hypertarget{note-#1}{}{\reviewminor\color{ink}%
    {\color{focus}#2}\hspace{.65em}#3\hfill\allowbreak\quad{\notemeta #4}\par}%
  \nobreak\vspace{1.5pt}}
\newcommand{\noteflowstep}[1]{%
  \colorbox{panel}{\hspace{3pt}\strut #1\hspace{3pt}}}
\newcounter{notegraphic}
\newcommand{\noteimage}[2]{%
  \includegraphics[width=#1\linewidth,height=.38\textheight,keepaspectratio]{#2}}
\newsavebox{\noteplot}
\newsavebox{\notecopy}
\newlength{\notecolumn}
\newif\ifnotefits
\newcommand{\notecheck}[1]{%
  \sbox{\notecopy}{#1}%
  \ifdim\wd\notecopy>\notecolumn\notefitsfalse\fi}
\newcommand{\noteside}[1]{%
  \begin{minipage}[t]{\notecolumn}\vspace{0pt}\raggedright
  \reviewbody\setlength{\parskip}{1.4pt}#1\par\end{minipage}}
% Check unbreakable content before typesetting a trial column. Even a discarded
% trial can trigger an overfull box for a formula that needs the full page width.
\newcommand{\notepair}[4]{%
  \begingroup\sbox{\noteplot}{#1}%
  \setlength{\notecolumn}{\dimexpr\linewidth-\wd\noteplot-12pt\relax}%
  \notefitstrue #4%
  \ifnotefits
    \sbox{\notecopy}{\noteside{#2#3}}%
    \ifdim\dimexpr\ht\notecopy+\dp\notecopy\relax>\ht\noteplot\notefitsfalse\fi
  \fi
  \nointerlineskip\noindent\begin{minipage}[t]{\wd\noteplot}\vspace{0pt}\usebox{\noteplot}\end{minipage}\hfill%
  \ifnotefits
    \usebox{\notecopy}\par
  \else
    \noteside{#2}\par #3%
  \fi\endgroup}
"""


def preamble(d,font=None):
    cheat=d['mode']=='cheat';s=d['settings'];margin=s.get('margin_mm',DEFAULT_CHEAT_MARGIN_MM) if cheat else 17
    landscape=',landscape' if cheat and s['orientation']=='landscape' else ''
    notes=is_notes(d)
    options=',fleqn' if notes else ''
    # Cheat subscripts retain the chosen floor instead of being silently reduced.
    mathsize=(rf'\DeclareMathSizes{{{font}}}{{{font}}}{{{font}}}{{{font}}}' if cheat else '')
    document_start = (rf'\fontsize{{{font}}}{{{font*1.14:.3f}}}\selectfont' + r'''
\xeCJKsetup{PunctStyle=plain}
\setlength{\parskip}{0.5pt}
\setlength{\abovedisplayskip}{1.5pt}
\setlength{\belowdisplayskip}{1.5pt}
\setlength{\abovedisplayshortskip}{0.5pt}
\setlength{\belowdisplayshortskip}{0.5pt}
\setlength{\jot}{1pt}
\setlength{\columnsep}{3mm}
\setlength{\columnseprule}{0.2pt}
\setlength{\multicolsep}{0pt}
\raggedcolumns
''' if cheat else r'''
\reviewbody
\setlength{\parskip}{1.4pt}
\setlength{\abovedisplayskip}{2.5pt}\setlength{\belowdisplayskip}{2.5pt}
\setlength{\abovedisplayshortskip}{1pt}\setlength{\belowdisplayshortskip}{1pt}\setlength{\jot}{2pt}
\setlength{\headheight}{16pt}
\fancyhead[L]{\reviewbody '''+esc(d['meta']['course_code'])+r'''}
\fancyhead[R]{\reviewbody '''+esc(d['meta'].get('title','Lecture Review'))+r'''}
\fancyfoot[C]{\reviewbody\thepage}
''')
    return r'''\documentclass[UTF8,fontset=fandol,10pt,a4paper'''+options+r''']{ctexart}
\usepackage{amsmath,amssymb,geometry,xcolor,needspace,enumitem,multicol,fancyhdr,hyperref}
\geometry{margin='''+str(margin)+'mm'+landscape+r'''}
\definecolor{accent}{HTML}{185D4A}
\hypersetup{hidelinks}
\setlength{\parindent}{0pt}
\setlength{\parskip}{'''+('1.1pt' if cheat else '3pt')+r'''}
\setlength{\emergencystretch}{2em}
\setlength{\abovedisplayskip}{5pt}
\setlength{\belowdisplayskip}{5pt}
\setlength{\abovedisplayshortskip}{3pt}
\setlength{\belowdisplayshortskip}{3pt}
\allowdisplaybreaks[1]
\raggedbottom
\setlength{\headheight}{14pt}
\pagestyle{'''+('empty' if cheat else 'fancy')+r'''}
\fancyhf{}
\renewcommand{\headrulewidth}{0.3pt}
'''+mathsize+(SUMMARY_STYLES if not cheat else '')+(NOTE_STYLES if notes else '')+'\n'+r'\begin{document}'+'\n'+document_start

def review_heading(title):
    return r'\reviewheading{'+esc(title)+'}'


def labeled_paragraph(label, text):
    return esc(label)+r'\enspace '+rich(text)+r'\par'


def sourced_paragraph(heading, pages, text):
    source = r'{\color{black!65}['+esc(pages)+']}'
    return r'{\color{accent}'+esc(heading)+r'}\enspace '+source+r'\enspace '+rich(text)+r'\par'


def numbered_sections(sections, parent, siblings=()):
    for index, section in enumerate(sections, 1):
        number = f'{parent}.{index}'
        branches = (*siblings, index < len(sections))
        yield number, section, branches
        yield from numbered_sections(section.get('subsections', []), number, branches)


def linked_section_title(number, section):
    return r'\hyperlink{detail-'+number+'}{'+esc(f'{number} · {section["heading"]}')+'}'


def mind_map_tex(title, entries):
    max_depth = max(len(branches) for _, _, branches in entries)
    parts = [
        rf'\setlength{{\mapstep}}{{\dimexpr\linewidth/3/{max_depth}\relax}}',
        r'\ifdim\mapstep>16pt\setlength{\mapstep}{16pt}\fi',
        r'\par\Needspace{4\baselineskip}\smallskip',
        r'\maprow{0}{}{\reviewminor\color{accent} '+esc(title)+r'}{\mapchildstem}',
    ]
    for number, section, branches in entries:
        stems = ''.join(r'\mapstem' if continues else r'\mapgap' for continues in branches[:-1])
        depth = len(branches)
        elbow = r'\dp\maplabelbox' if branches[-1] else '-.35em'
        child_stem = r'\mapchildstem' if section.get('subsections') else ''
        parts.append(
            rf'\maprow{{{depth}}}{{{stems}\mapelbow{{{elbow}}}}}'
            + '{'+linked_section_title(number, section)+'}{'+child_stem+'}'
        )
    return parts


def teaching_tex(content, labels):
    parts = []
    entries = content['concept_entries']
    if entries:
        parts.append(review_heading(labels['concepts']))
    for entry in entries:
        parts.append(sourced_paragraph(entry['heading'], entry['source_pages'], entry['details']))
        if entry.get('formula'):
            parts.append(rich(entry['formula'])+r'\par')
        if entry.get('keywords'):
            keywords = esc(' / '.join(entry['keywords']))
            parts.append(esc(labels['keywords'])+r'\enspace '+keywords+r'\par')
        for field in ('example', 'caution'):
            if entry.get(field):
                parts.append(labeled_paragraph(labels[field], entry[field]))
        if entry.get('priority'):
            parts.append(esc(labels['priority'])+r'\enspace '+esc(entry['priority'])+r'\par')
    parts.append(review_heading(labels['main_idea']))
    parts.extend(rich(paragraph.strip()) + r'\par' for paragraph in content['main_idea'])
    parts.append(review_heading(labels['logic']))
    for step in content['logic_steps']:
        parts.append(sourced_paragraph(step['heading'], step['source_pages'], step['detail']))
    return parts


def checks_tex(checks, labels):
    parts = [r'\clearpage', r'\parttitle{'+esc(labels['self_checks'])+'}']
    ordered = []
    for category in CHECK_CATEGORIES:
        group = [check for check in checks if check['category'] == category]
        if not group:
            continue
        parts.append(review_heading(labels[category]))
        parts.append(r'\begin{enumerate}[leftmargin=*,itemsep=5pt,start='+str(len(ordered)+1)+']')
        parts.extend(r'\item '+rich(check['question']) for check in group)
        parts.append(r'\end{enumerate}')
        ordered.extend(group)

    parts.extend([r'\clearpage', r'\parttitle{'+esc(labels['answers'])+'}',
                  r'\begin{enumerate}[leftmargin=*,itemsep=5pt]'])
    for check in ordered:
        parts.append(r'\item '+labeled_paragraph(labels['answer'], check['answer']))
        parts.append(labeled_paragraph(labels['explanation'], check['explanation']))
        if 'pitfall' in check:
            parts.append(r'{\color{focus}'+labeled_paragraph(labels['trap'], check['pitfall'])+'}')
    parts.append(r'\end{enumerate}')
    return parts


def note_rich(value, *, blue=False, inline=False, compact=True):
    """Summary emphasis can wrap a complete inline formula as well as prose."""
    if inline and ('$$' in value or '\n' in value):
        raise ValueError('Use single-line text and inline math in flows, tables and captions')
    pieces = value.split('**')
    if len(pieces) % 2 == 0 or any(not p.strip() for p in pieces[1::2]):
        raise ValueError('Use paired ** around a nonempty key phrase or complete formula')
    emphasis = '{' if blue else r'{\color{focus}'
    return ''.join(emphasis + rich(p, compact=compact) + '}' if n % 2 else rich(p, compact=compact)
                   for n, p in enumerate(pieces))


def note_table(rows):
    # Start the cell paragraph before switching colour, even for a lone formula.
    columns = r'>{\raggedright\arraybackslash\leavevmode}X' * len(rows[0])
    parts = [r'\par\addvspace{3pt}\begingroup\reviewbody',
             r'\renewcommand{\arraystretch}{1.1}\setlength{\tabcolsep}{6pt}',
             r'\setlength{\extrarowheight}{1pt}\arrayrulecolor{hairline}\setlength{\arrayrulewidth}{.35pt}',
             r'\begin{tabularx}{\linewidth}{' + columns + '}']
    for index, row in enumerate(rows):
        cells = [note_rich(cell, inline=True) for cell in row]
        if not index:
            parts.append(r'\rowcolor{panel}')
            cells = [r'{\color{ink}' + cell + '}' for cell in cells]
        parts.append(' & '.join(cells) + r'\tabularnewline\hline')
    parts.append(r'\end{tabularx}\par\endgroup\addvspace{3pt}')
    return '\n'.join(parts)


def note_figure(figure, filename, language, following=()):
    width = figure.get('width', .5)
    label = 'Fig.' if language == 'en' else '图'
    credit = (r'{\notemeta ' + label + r'~\thenotegraphic\enspace'
              + r'{\color{hairline}\textbar}\enspace PDF p. ' + str(figure['page']) + '}')
    caption = (r'{\reviewbody\color{ink}'
               + note_rich(figure['caption'], inline=True) + r'\par}')
    image = rf'\noteimage{{{width:.5f}}}{{{filename}}}'
    if width <= .65:
        prose = '\n'.join(note_rich(text) + r'\par' for text in following)
        checks = []
        for text in following:
            for part in MATH_RE.split(text):
                tokens = [part] if MATH_RE.fullmatch(part) else re.findall(r'[a-zA-Z0-9_./-]{12,}', part)
                checks.extend(r'\notecheck{' + rich(token) + '}' for token in tokens)
        pair = (r'\notepair{' + image + '}{' + credit + r'\par ' + caption
                + '}{' + prose + '}{' + ''.join(checks) + '}')
    else:
        pair = (r'\noindent\begin{minipage}{\linewidth}\raggedright ' + image
                + r'\par\vspace{2pt}' + credit + r'\quad ' + caption + r'\end{minipage}\par')
    return r'\par\addvspace{3pt}\stepcounter{notegraphic}' + pair + r'\addvspace{3pt}'


def note_block(block, language):
    kind, value = next(iter(block.items()))
    if kind == 'text':
        return note_rich(value) + r'\par'
    if kind == 'insight':
        label = 'Insight' if language == 'en' else '理解'
        return (r'\par\addvspace{2pt}{\color{insight}' + label + r'\enspace '
                + note_rich(value, blue=True) + r'\par}')
    if kind == 'flow':
        boxes = [r'\noteflowstep{' + note_rich(step, inline=True) + '}' for step in value]
        return (r'\par\addvspace{2pt}{\setlength{\fboxsep}{2pt}\color{ink}'
                + r'\allowbreak\hspace{3pt}{\color{secondary}\(\rightarrow\)}\nobreak\hspace{3pt}'.join(boxes)
                + r'\par}\addvspace{2pt}')
    if kind == 'table':
        return note_table(value)
    raise ValueError(f'Unknown note block {kind!r}')


def note_blocks(blocks, chapter, section, language):
    parts = []
    index = 0
    while index < len(blocks):
        block = blocks[index]
        index += 1
        if 'figure' in block:
            filename = figure_name(chapter, section, index)
            figure = block['figure']
            following = []
            # Only try adjacent prose. Tables, display math and new topics stay full width.
            if figure.get('width', .5) <= .65:
                for other in blocks[index:index+2]:
                    text = other.get('text', '')
                    if not text or '$$' in text or r'\begin' in text:
                        break
                    # Keep a lead-in and its separate equation together below the figure.
                    if index+1 < len(blocks) and blocks[index+1].get('text', '').lstrip().startswith('$$'):
                        break
                    following.append(text)
                    index += 1
            parts.append(note_figure(figure, filename, language, following))
        else:
            rendered = note_block(block, language).strip()
            # An empty paragraph before display math would add an entire baseline.
            if (rendered.startswith(r'\begin{gather*}') and index > 1
                    and 'text' in blocks[index-2] and parts[-1].endswith(r'\par')):
                parts[-1] = parts[-1].removesuffix(r'\par').rstrip()
            parts.append(rendered)
    return parts


def notes_tex(d, lectures):
    meta, settings = d['meta'], d['settings']
    lang = settings['language']
    labels = LABELS[lang]
    parts = [preamble(d), r'\raggedright',
             r'\fancyhf{}\renewcommand{\headrulewidth}{0pt}\setlength{\headsep}{10pt}\setlength{\footskip}{21pt}',
             r'\fancyhead[L]{\notemeta ' + esc(meta['course_code']) + '}',
             r'\fancyhead[R]{\notemeta ' + esc(meta.get('title', labels['title'])) + '}',
             r'\fancyfoot[R]{\notemeta\thepage}',
             r'\clubpenalty=10000 \widowpenalty=10000']
    for i, lecture in enumerate(lectures, 1):
        if i > 1:
            parts.append(r'\clearpage')
        links = [rf'\hyperlink{{note-{i}-{j}}}{{{{\color{{secondary}}{j:02d}}}\enspace '
                 + esc(s.get('topic', s['heading'])) + '}'
                 for j, s in enumerate(lecture['sections'], 1)]
        topics = r'\hspace{1.5em}\allowbreak '.join(links)
        parts.append(r'\fancyfoot[L]{\notemeta ' + esc(lecture['source_name']) + '}')
        parts.append(r'\notechapter{' + esc(lecture['id']) + '}{' + esc(lecture['title']) + '}{' + topics + '}')
        if i == 1:
            if meta.get('subtitle'):
                parts.append(esc(meta['subtitle']) + r'\par')
            if meta.get('source_note'):
                parts.append(note_rich(meta['source_note']) + r'\par')
        for j, section in enumerate(lecture['sections'], 1):
            parts.append(rf'\notetopic{{{i}-{j}}}{{{j:02d}}}{{' + esc(section['heading'])
                         + '}{' + esc(section['source_pages']) + '}')
            parts.extend(note_blocks(section['blocks'], i, j, lang))
    checks = [check for lecture in lectures for check in lecture.get('self_checks', [])]
    if settings['layout'] == 'combined':
        checks.extend(d.get('self_checks', []))
    if checks:
        heading = {'en': 'Self Check', 'zh': '习题自测', 'zh-en': '习题自测 / Self Check'}[lang]
        extra = checks_tex(checks, dict(labels, self_checks=heading))
        extra.insert(1, r'\fancyfoot[L]{}')
        parts.extend(extra)
    return '\n'.join(parts) + '\n\\end{document}\n'


def summary_tex(d, lectures):
    if is_notes(d):
        return notes_tex(d, lectures)
    meta = d['meta']
    labels = LABELS[d['settings']['language']]
    parts = [
        preamble(d),
        r'\clubpenalty=10000 \widowpenalty=10000 \displaywidowpenalty=10000',
        r'{\reviewmajor\color{accent}'+esc(meta.get('title', labels['title']))+r'\par}\vspace{4pt}',
    ]
    if meta.get('subtitle'):
        parts.append(esc(meta['subtitle'])+r'\par')
    if meta.get('source_note'):
        parts.append(rich(meta['source_note'])+r'\par')

    groups = []
    for index, lecture in enumerate(lectures, 1):
        title = f'{index} · {lecture["id"]} · {lecture["title"]}'
        groups.append((title, lecture, list(numbered_sections(lecture['sections'], str(index)))))

    parts.extend([r'\parttitle{'+esc(labels['overall'])+'}', review_heading(labels['mind_map'])])
    for title, _, entries in groups:
        parts.extend(mind_map_tex(title, entries))

    parts.append(review_heading(labels['outline']))
    for title, _, entries in groups:
        parts.append(review_heading(title))
        for number, section, branches in entries:
            indent = (min(len(branches), 7) - 1) * 1.2
            parts.extend([
                rf'\par\Needspace{{3\baselineskip}}\begingroup\leftskip={indent:.1f}em\relax',
                r'\noindent{\color{accent}'+linked_section_title(number, section)+r'}\par\nobreak',
                rich(section['brief'].strip()) + r'\par\endgroup',
            ])

    parts.append(review_heading(labels['synthesis']))
    for _, lecture, _ in groups:
        parts.extend(rich(section['synthesis'].strip()) + r'\par' for section in lecture['sections'])

    parts.extend([r'\clearpage', r'\parttitle{'+esc(labels['ideas'])+'}'])
    for title, lecture, entries in groups:
        parts.append(r'\topic{'+esc(title)+'}{'+esc(lecture['source_name'])+'}')
        for number, section, branches in entries:
            section_title = esc(f'{number} · {section["heading"]}')
            anchor = r'\hypertarget{detail-'+number+'}{}'
            parts.append(r'\topic{'+anchor+section_title+'}{'+esc(section['source_pages'])+'}')
            parts.extend(teaching_tex(section, labels))

    checks = [check for lecture in lectures for check in lecture.get('self_checks', [])]
    if d['settings']['layout'] == 'combined':
        checks.extend(d.get('self_checks', []))
    parts.extend(checks_tex(checks, labels))
    return '\n'.join(parts)+'\n\\end{document}\n'


def cheat_tex(d,font):
    items=cheat_items(d)
    faces=split_two(items) if d['settings']['sides']=='duplex' else [items]
    p=[preamble(d,font)]
    for i,face in enumerate(faces):
        if i:p.append(r'\clearpage')
        # Source mapping remains in the validated JSON, not on exam paper.
        p.append(r'\begin{multicols}{'+str(d['settings']['columns'])+'}')
        for x in face:
            p.append(r'\par\Needspace{3\baselineskip}\textbf{'+esc(x['topic'])+r'}\par\nobreak'+'\n')
            # Keep a display attached to its preceding paragraph: a blank
            # paragraph here adds a baseline of whitespace before the formula.
            body=rich(x['text'],compact=True,cheat=True).rstrip()
            if x['formula'] and x['formula'] not in x['text']:
                body+='\n'+rich(x['formula'],compact=True,cheat=True).lstrip()
            p.append(body)
        p.append(r'\end{multicols}')
    return '\n'.join(p)+'\n\\end{document}\n'

def find_engine(explicit=None):
    from runtime_paths import find_xelatex
    return find_xelatex(explicit)


def compile_tex(source,folder,engine=None,*,stem='main'):
    build_dir = folder / 'build'
    build_dir.mkdir(parents=True, exist_ok=True)
    tex = folder / (stem + '.tex')
    tex.write_text(source, encoding='utf-8')
    exe=find_engine(engine)
    engine_env=os.environ.copy()
    engine_env['PATH']=str(Path(exe).parent)+os.pathsep+engine_env.get('PATH','')
    args = [exe, '-no-shell-escape', '-interaction=nonstopmode', '-halt-on-error',
            '-file-line-error', '-output-directory=build', tex.name]
    for run in range(2):
        proc=subprocess.run(args,cwd=folder,capture_output=True,timeout=120,env=engine_env)
        transcript = build_dir / f'compile-{run+1}.txt'
        transcript.write_bytes(proc.stdout+proc.stderr)
        if proc.returncode:raise RuntimeError(f'XeLaTeX failed; inspect {transcript}')
    log_path = build_dir / (stem + '.log')
    log = log_path.read_text(errors='replace')
    overflow=[float(x) for x in re.findall(r'Overfull \\[hv]box \(([\d.]+)pt too (?:wide|high)\)',log)]
    if any(x>1 for x in overflow):raise RuntimeError(f'LaTeX overflow {max(overflow):.2f}pt; fix source/layout, see {log_path}')
    if 'Missing character:' in log:raise RuntimeError(f'Missing LaTeX font glyph; see {log_path}')
    return (build_dir / (stem+'.pdf')).read_bytes()

def inspect_rendered(content,**settings):
    from check_pdf import inspect_pdf
    return inspect_pdf(content,**settings)

def build(d,output,*,temp_root=None,engine=None,overwrite=False,input_path=None):
    paths=output_paths(d,output);preflight_outputs(paths,input_path,overwrite)
    scratch=Path(temp_root) if temp_root else latex_root(output)/'.runs'
    inputs = [scratch]
    if input_path is not None:
        inputs.append(input_path)
        inputs.extend(input_path.resolve().parent / lec['source_pdf']
                      for lec in d['lectures'] if 'source_pdf' in lec)
    preflight_projects(output, paths, inputs=inputs, overwrite=overwrite)
    scratch.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix=d['meta']['course_code']+'-',dir=scratch))
    pending=[]
    if d['mode']=='summary':
        groups=[d['lectures']] if d['settings']['layout']=='combined' else [[x] for x in d['lectures']]
        for target,group in zip(paths,groups):
            if is_notes(d):
                prepare_figures(group, input_path, job/target.stem, paths)
            content=compile_tex(summary_tex(d,group),job/target.stem,engine,stem=target.stem)
            report=inspect_rendered(content,mode='summary',orientation='portrait',min_font=SUMMARY_MIN_FONT_PT)
            if report['errors']:raise RuntimeError('PDF check failed: '+'; '.join(report['errors']))
            pending.append((target,content,job/target.stem))
    else:
        low,high=resolve_font_bounds(d['settings']);attempts=[]
        for font in font_candidates(low,high):
            try:
                trial=job/f'font-{font:.3f}'
                content=compile_tex(cheat_tex(d,font),trial,engine,stem=paths[0].stem)
                report=inspect_rendered(content,mode='cheat',sides=d['settings']['sides'],orientation=d['settings']['orientation'],min_font=low,margin_mm=d['settings'].get('margin_mm',DEFAULT_CHEAT_MARGIN_MM))
                if not report['errors']:pending.append((paths[0],content,trial));break
                attempts.append((font,report['errors']))
            except RuntimeError as exc:
                if 'overflow' not in str(exc):raise
                attempts.append((font,str(exc)))
        if not pending:raise RuntimeError(f'Cheat cannot fit within approved constraints: {attempts}; ask user before reducing coverage, floor or changing sides.')
    publish(output, pending, input_path=input_path, inputs=inputs, overwrite=overwrite)
    if not any(job.iterdir()):
        job.rmdir()
    for target in paths:
        print(f'CREATED: {target}')
        print(f'LATEX: {source_file(project_for(output, target))}')

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--validate-only',action='store_true');p.add_argument('--overwrite',action='store_true')
    p.add_argument('--temp-root',type=Path);p.add_argument('--engine')
    a=p.parse_args(argv)
    if a.validate_only and (a.output or a.overwrite or a.temp_root or a.engine):p.error('--validate-only cannot be combined with generation options')
    if not a.validate_only and a.output is None:p.error('--output is required')
    d=json.loads(a.input.read_text(encoding='utf-8-sig'));validate(d)
    if a.validate_only:print('VALID: schema only');return
    build(d,a.output,temp_root=a.temp_root,engine=a.engine,overwrite=a.overwrite,input_path=a.input)
if __name__=='__main__':
    try:main()
    except (ValueError,RuntimeError,OSError,subprocess.TimeoutExpired) as exc:print('ERROR:',exc,file=sys.stderr);sys.exit(2)
