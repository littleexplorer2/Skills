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
FORBIDDEN_MATH = re.compile(r'\\(?:input|include|write\w*|open\w*|read|catcode|csname|def|gdef|edef|let|usepackage|documentclass|special|directlua|immediate|endinput)\b')

def esc(value):
    result=[]
    for c in str(value or ''):
        if c in UNICODE_MATH:result.append(r'\ensuremath{'+UNICODE_MATH[c]+'}')
        elif '₀' <= c <= '₉':result.append(r'\ensuremath{_{'+str(ord(c)-ord('₀'))+'}}')
        elif c in '⁰¹²³⁴⁵⁶⁷⁸⁹':result.append(r'\ensuremath{^{'+str('⁰¹²³⁴⁵⁶⁷⁸⁹'.index(c))+'}}')
        else:result.append(ESCAPES.get(c,c))
    return ''.join(result)

def rich(value, *, compact=False):
    """Escape prose, preserve explicit LaTeX math, reject incomplete delimiters."""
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
\newcommand{\topic}[3]{%
  \par\Needspace{6\baselineskip}\vspace{5pt}%
  {\fontsize{#1}{18}\selectfont\color{accent}\bfseries #2}%
  \quad{\fontsize{8}{10}\selectfont\color{black!65}#3}\par\nobreak\vspace{1pt}}
\newcommand{\reviewheading}[1]{%
  \par\Needspace{3\baselineskip}\smallskip
  {\fontsize{11.2}{15}\selectfont\color{accent}\bfseries #1\par}\nobreak}
\newcommand{\parttitle}[1]{%
  \par\Needspace{7\baselineskip}\vspace{8pt}{\Large\bfseries\color{accent}#1}%
  \par\nobreak\vspace{3pt}\hrule\vspace{6pt}}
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


def preamble(d,font=10.15):
    cheat=d['mode']=='cheat';s=d['settings'];margin=s.get('margin_mm',DEFAULT_CHEAT_MARGIN_MM) if cheat else 17
    landscape=',landscape' if cheat and s['orientation']=='landscape' else ''
    leading=font*(1.14 if cheat else 1.48)
    # Cheat subscripts retain the chosen floor instead of being silently reduced.
    mathsize=(rf'\DeclareMathSizes{{{font}}}{{{font}}}{{{font}}}{{{font}}}' if cheat else '')
    compact=(r'''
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
''' if cheat else '')
    return r'''\documentclass[UTF8,fontset=fandol,10pt,a4paper]{ctexart}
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
\fancyhead[L]{\fontsize{8}{10}\selectfont '''+esc(d['meta']['course_code'])+r'''}
\fancyhead[R]{\fontsize{8}{10}\selectfont '''+esc(d['meta'].get('title','Lecture Review'))+r'''}
\fancyfoot[C]{\fontsize{8}{10}\selectfont\thepage}
\renewcommand{\headrulewidth}{0.3pt}
'''+mathsize+(SUMMARY_STYLES if not cheat else '')+'\n'+r'\begin{document}'+'\n'+rf'\fontsize{{{font}}}{{{leading:.3f}}}\selectfont'+'\n'+compact

def review_heading(title):
    return r'\reviewheading{'+esc(title)+'}'


def labeled_paragraph(label, text):
    return r'\textbf{'+esc(label)+r'}\enspace '+rich(text)+r'\par'


def sourced_paragraph(heading, pages, text):
    source = r'{\small\color{black!65}['+esc(pages)+']}'
    return r'\textbf{'+esc(heading)+r'}\enspace '+source+r'\enspace '+rich(text)+r'\par'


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
        r'\maprow{0}{}{\fontsize{11.2}{15}\selectfont\bfseries\color{accent} '+esc(title)+r'}{\mapchildstem}',
    ]
    for number, section, branches in entries:
        stems = ''.join(r'\mapstem' if continues else r'\mapgap' for continues in branches[:-1])
        depth = len(branches)
        elbow = r'\dp\maplabelbox' if branches[-1] else '-.35em'
        style = r'\bfseries ' if depth == 1 else ''
        child_stem = r'\mapchildstem' if section.get('subsections') else ''
        parts.append(
            rf'\maprow{{{depth}}}{{{stems}\mapelbow{{{elbow}}}}}'
            + '{'+style+linked_section_title(number, section)+'}{'+child_stem+'}'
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
            parts.append(r'{\small\textbf{'+esc(labels['keywords'])+r'}\enspace '+keywords+r'\par}')
        for field in ('example', 'caution'):
            if entry.get(field):
                parts.append(labeled_paragraph(labels[field], entry[field]))
        if entry.get('priority'):
            parts.append(r'{\small '+esc(labels['priority'])+r'\enspace '+esc(entry['priority'])+r'\par}')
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

    parts.extend([r'\clearpage', r'{\large\bfseries\color{accent}'+esc(labels['answers'])+r'}\par\nobreak',
                  r'\begin{enumerate}[leftmargin=*,itemsep=8pt]'])
    for check in ordered:
        parts.append(r'\item '+labeled_paragraph(labels['answer'], check['answer']))
        parts.append(labeled_paragraph(labels['explanation'], check['explanation']))
        if 'pitfall' in check:
            parts.append(r'{\color{accent}\bfseries '+labeled_paragraph(labels['trap'], check['pitfall'])+'}')
    parts.append(r'\end{enumerate}')
    return parts


def summary_tex(d, lectures):
    meta = d['meta']
    labels = LABELS[d['settings']['language']]
    parts = [
        preamble(d),
        r'\clubpenalty=10000 \widowpenalty=10000 \displaywidowpenalty=10000',
        r'{\LARGE\bfseries\color{accent}'+esc(meta.get('title', labels['title']))+r'}\par\vspace{4pt}',
    ]
    if meta.get('subtitle'):
        parts.append(esc(meta['subtitle'])+r'\par')
    if meta.get('source_note'):
        parts.append(r'{\small '+rich(meta['source_note'])+r'\par}')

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
                r'\noindent\textbf{'+linked_section_title(number, section)+r'}\par\nobreak',
                rich(section['brief'].strip()) + r'\par\endgroup',
            ])

    parts.append(review_heading(labels['synthesis']))
    for _, lecture, _ in groups:
        parts.extend(rich(section['synthesis'].strip()) + r'\par' for section in lecture['sections'])

    parts.extend([r'\clearpage', r'\parttitle{'+esc(labels['ideas'])+'}'])
    for title, lecture, entries in groups:
        parts.append(r'\topic{13.5}{'+esc(title)+'}{'+esc(lecture['source_name'])+'}')
        for number, section, branches in entries:
            section_title = esc(f'{number} · {section["heading"]}')
            anchor = r'\hypertarget{detail-'+number+'}{}'
            size = '12.8' if len(branches) == 1 else '12'
            parts.append(r'\topic{'+size+'}{'+anchor+section_title+'}{'+esc(section['source_pages'])+'}')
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
            body=rich(x['text'],compact=True).rstrip()
            if x['formula'] and x['formula'] not in x['text']:
                body+='\n'+rich(x['formula'],compact=True).lstrip()
            p.append(body)
        p.append(r'\end{multicols}')
    return '\n'.join(p)+'\n\\end{document}\n'

def find_engine(explicit=None):
    from runtime_paths import find_xelatex
    return find_xelatex(explicit)


def compile_tex(source,folder,engine=None):
    folder.mkdir(parents=True,exist_ok=True);tex=folder/'main.tex';tex.write_text(source,encoding='utf-8')
    exe=find_engine(engine)
    engine_env=os.environ.copy()
    engine_env['PATH']=str(Path(exe).parent)+os.pathsep+engine_env.get('PATH','')
    for run in range(2):
        proc=subprocess.run([exe,'-no-shell-escape','-interaction=nonstopmode','-halt-on-error','-file-line-error','main.tex'],cwd=folder,capture_output=True,timeout=120,env=engine_env)
        (folder/f'compile-{run+1}.txt').write_bytes(proc.stdout+proc.stderr)
        if proc.returncode:raise RuntimeError(f'XeLaTeX failed; inspect {folder}/compile-{run+1}.txt')
    log=(folder/'main.log').read_text(errors='replace')
    overflow=[float(x) for x in re.findall(r'Overfull \\[hv]box \(([\d.]+)pt too (?:wide|high)\)',log)]
    if any(x>1 for x in overflow):raise RuntimeError(f'LaTeX overflow {max(overflow):.2f}pt; fix source/layout, see {folder}/main.log')
    if 'Missing character:' in log:raise RuntimeError(f'Missing LaTeX font glyph; see {folder}/main.log')
    return (folder/'main.pdf').read_bytes()

def inspect_rendered(content,**settings):
    from check_pdf import inspect_pdf
    return inspect_pdf(content,**settings)

def build(d,output,*,temp_root=None,engine=None,overwrite=False,input_path=None):
    paths=output_paths(d,output);preflight_outputs(paths,input_path,overwrite)
    scratch=Path(temp_root) if temp_root else output.parent/'.tmp'/'lecture-review-pdf'
    scratch.mkdir(parents=True,exist_ok=True)
    job=Path(tempfile.mkdtemp(prefix=d['meta']['course_code']+'-',dir=scratch))
    pending=[]
    if d['mode']=='summary':
        groups=[d['lectures']] if d['settings']['layout']=='combined' else [[x] for x in d['lectures']]
        for target,group in zip(paths,groups):
            content=compile_tex(summary_tex(d,group),job/target.stem,engine)
            report=inspect_rendered(content,mode='summary',orientation='portrait',min_font=SUMMARY_MIN_FONT_PT)
            if report['errors']:raise RuntimeError('PDF check failed: '+'; '.join(report['errors']))
            pending.append((target,content))
    else:
        low,high=resolve_font_bounds(d['settings']);attempts=[]
        for font in font_candidates(low,high):
            try:
                content=compile_tex(cheat_tex(d,font),job/f'font-{font:.3f}',engine)
                report=inspect_rendered(content,mode='cheat',sides=d['settings']['sides'],orientation=d['settings']['orientation'],min_font=low,margin_mm=d['settings'].get('margin_mm',DEFAULT_CHEAT_MARGIN_MM))
                if not report['errors']:pending.append((paths[0],content));break
                attempts.append((font,report['errors']))
            except RuntimeError as exc:
                if 'overflow' not in str(exc):raise
                attempts.append((font,str(exc)))
        if not pending:raise RuntimeError(f'Cheat cannot fit within approved constraints: {attempts}; ask user before reducing coverage, floor or changing sides.')
    preflight_outputs(paths,input_path,overwrite)
    for target,content in pending:save_pdf(target,content,overwrite=overwrite,input_path=input_path);print(f'CREATED: {target}')
    print(f'LATEX SOURCES AND LOGS: {job}')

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
