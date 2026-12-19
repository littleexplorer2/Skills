"""Keep the PDF and its editable XeLaTeX project on the same course and revision."""
from contextlib import ExitStack
from pathlib import Path
import re
import shutil
import tempfile

from content_model import preflight_outputs


def latex_root(output):
    return output.parent / 'latex' / 'lecture-review-pdf'


def project_for(output, pdf):
    """Mirror the course, optional archive and complete PDF stem, including dotted scopes."""
    return latex_root(output) / pdf.relative_to(output / 'lecture-review-pdf').parent / pdf.stem


def source_file(project):
    return project / (project.name + '.tex')


def preflight_projects(output, paths, *, inputs=(), overwrite=False):
    for pdf in paths:
        project = project_for(output, pdf)
        for path in (project, project.parent, latex_root(output), latex_root(output).parent,
                     project.parent / 'archive', pdf.parent / 'archive', pdf):
            if path.is_symlink():
                raise ValueError(f'Refusing to publish through a symlink: {path}')
        if any(p.resolve().is_relative_to(project.resolve()) for p in inputs):
            raise ValueError(f'LaTeX project would move input or build directory: {project}')
        if project.exists():
            if not project.is_dir() or not source_file(project).is_file() or source_file(project).is_symlink():
                raise ValueError(f'Unrecognized LaTeX project: {project}')
            if not overwrite:
                raise ValueError(f'LaTeX project already exists: {project}')


def next_revision(pdf, project):
    """Skip numbers already used by either archive, even when an older PDF has no source."""
    versions = [0]
    for directory, suffix in ((pdf.parent / 'archive', '.pdf'), (project.parent / 'archive', '')):
        if directory.is_dir():
            pattern = re.compile(re.escape(pdf.stem) + r'__r([0-9]+)' + re.escape(suffix))
            for path in directory.iterdir():
                match = pattern.fullmatch(path.name)
                if match:
                    versions.append(int(match[1]))
    stem = f'{pdf.stem}__r{max(versions)+1:02d}'
    return pdf.parent / 'archive' / (stem + '.pdf'), project.parent / 'archive' / stem


def _move(source, destination, undo):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    source.rename(destination)
    undo.callback(destination.rename, source)


def publish(output, pending, *, input_path=None, inputs=(), overwrite=False):
    """Publish only checked documents. Undo earlier moves if a later document cannot be saved."""
    paths = [pdf for pdf, _, _ in pending]
    preflight_outputs(paths, input_path, overwrite)
    preflight_projects(output, paths, inputs=inputs, overwrite=overwrite)
    with ExitStack() as staging, ExitStack() as undo:
        for pdf, content, compiled in pending:
            project = project_for(output, pdf)
            if not (compiled / (pdf.stem + '.tex')).is_file():
                raise FileNotFoundError(f'No source for {pdf.name} in {compiled}')
            project.parent.mkdir(parents=True, exist_ok=True)
            # A custom --temp-root can live on another drive.
            if compiled.stat().st_dev != project.parent.stat().st_dev:
                local = Path(staging.enter_context(tempfile.TemporaryDirectory(dir=project.parent)))
                compiled = shutil.copytree(compiled, local / pdf.stem)
            if pdf.exists() or project.exists():
                old_pdf, old_project = next_revision(pdf, project)
                if pdf.exists():
                    _move(pdf, old_pdf, undo)
                if project.exists():
                    _move(project, old_project, undo)
                    _move(old_project / (pdf.stem + '.tex'), source_file(old_project), undo)
            _move(compiled, project, undo)
            pdf.parent.mkdir(parents=True, exist_ok=True)
            with pdf.open('xb') as stream:
                undo.callback(pdf.unlink)
                stream.write(content)
        undo.pop_all()
