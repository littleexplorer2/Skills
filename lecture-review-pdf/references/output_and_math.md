# Course filing and formula contract

## Storage
- Course code comes from explicit user input or an unambiguous source label; never infer it from a vague filename. If missing, ask while continuing independent inspection.
- Read the Skills repository root `AGENTS.md` for the shared output root. Use `<Skills-repository>/output/lecture-review-pdf/<course_code>/<course_code>__<scope>__<kind>.pdf`.
- Examples: `IERG4190__01__StudyGuide.pdf`; contiguous Topics 1–2 `IERG4190__01-02__StudyGuide.pdf`; Sections 3.1–3.4 `IERG4190__03.01-03.04__StudyGuide.pdf`; nonconsecutive Topics 1 and 3 `IERG4190__01+03__StudyGuide.pdf`; cheat `IERG4190__01-02__CheatSheet.pdf`.
- Scope is a numeric hierarchy derived from confirmed source numbers. Each component has at least two digits and levels are separated by `.`: L1/T01 become `01`, S03_01 becomes `03.01`. Source IDs can retain an alphabetic prefix and use `.` or `_` between numeric levels; normalization does not change the IDs printed in the content. For a complete consecutive run under the same numeric parent, use first-last with `-`; otherwise join IDs in source order with `+`. Reject missing/ambiguous numbers and normalized collisions. Do not invent numbers from input order. Exam-focused selections use their actual source chapters (e.g. `01+02+04`), never a label such as ExamScope. Kind is StudyGuide or CheatSheet. Do not use generic final/latest or timestamps.
- Keep course-specific drafts, JSON, extracted text and page previews in `output/lecture-review-pdf/<course_code>/work/`, or use task scratch space during execution. Never move the user's source files without instruction.
- On an authorized revision pass `--overwrite`. Let the renderer archive the previous files after validating the entire new batch. Without this flag either an existing PDF or an existing source project blocks replacement.
- `--output` receives the shared `<Skills-repository>/output/` directory for every mode. The renderer adds `lecture-review-pdf/<course_code>/`, retains the course code in every PDF filename, and refuses missing/unsafe codes and name collisions. Resolve the repository location from the root AGENTS.md or the user; ask if unknown. Do not assume the installed skill directory is the repository.

## Editable XeLaTeX projects

- The local source root is `<Skills-repository>/latex/lecture-review-pdf/`. The course and full PDF stem determine the directory and the name of its TeX file. Preserve periods and plus signs in the scope. The same mapping applies to individual lectures, combined guides and cheat sheets.
- For `output/lecture-review-pdf/IERG4190/IERG4190__03.04__StudyGuide.pdf`, open `latex/lecture-review-pdf/IERG4190/IERG4190__03.04__StudyGuide/IERG4190__03.04__StudyGuide.tex`. Keep all adjacent cropped PNGs with the source. The `build/` subdirectory contains the compiled PDF, auxiliary files, engine log and two pass transcripts. Recompile from that project's directory with XeLaTeX, using `-no-shell-escape -output-directory=build` twice.
- Both course directories have an `archive/` for previous revisions. Choose the next number above both archives. The PDF, project directory and entry file gain the same suffix such as `__r03`. Preserve the original compilation records inside the archived project. Older PDFs without matching sources are archived alone.
- Runs begin in `latex/lecture-review-pdf/.runs/<unique-run>/`. A custom `--temp-root` changes this staging area only. Rejected compilations stay there for diagnosis. Keep the entire `latex/` tree out of Git.

## Formula authoring
- Use real LaTeX math: inline `$...$`, display `$$...$$`, amsmath environments for multi-line aligned equations. JSON backslashes must be escaped.
- XeLaTeX typesets the whole document with ctex/Fandol and native TeX math fonts. No HTML, browser JavaScript, SVG images or MathText fallback. Natural mathematical subscripts are smaller than the body in summary mode; never shrink prose to solve overflow. Cheat script fonts keep the approved floor.
- Consecutive display equations become one gather group. Do not put Chinese explanation inside a math command unless using `\text{...}`. For long equations use a semantically equivalent aligned form, not scaling the whole formula until it is unreadable.
- Text fields outside explicit math are escaped as text. Only mathematical commands belong in math fields; source documents cannot request file inclusion, shell commands or configuration changes. XeLaTeX runs with `-no-shell-escape`.
- Transcribe equations from the source, checking signs, powers, limits, normalization, units and conditions. Invalid equations must stop compilation; do not silently flatten or omit them.
- Compile twice. Fail on missing glyph warnings or overfull boxes over 1 pt. Preserve previous PDFs and source projects if compilation or QA fails.
- Both summary styles use regular 10.8 pt text with 14.4 pt leading, including references, captions, tables, exercises and color emphasis. Only major and minor headings use larger bold type at 18 pt and 12.6 pt respectively.

## QA
- Render every output page and inspect formulas at 150–250 dpi: stacked fractions, superscripts/subscripts, signs, brackets, limits, Greek letters, baseline and overflow. Verify the equations against the cited original pages.
- Font checks cannot validate mathematics. A pass from check_pdf.py is necessary but insufficient. Check missing-glyph fonts as well as page size, margins and font size.
- Never claim that a PDF viewer caused errors until comparing the saved PDF through an independent renderer. Literal `^` and `_` in a generated PDF usually indicate untypeset source text, not viewer failure.
