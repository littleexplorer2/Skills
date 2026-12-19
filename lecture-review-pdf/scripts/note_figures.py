"""Render only the cited rectangle of a local course PDF into the build directory."""
from pathlib import Path

from content_model import paths_alias


def figure_name(lecture, section, block):
    return f'figure-{lecture}-{section}-{block}.png'


def prepare_figures(lectures, input_path, folder, targets):
    for i, lecture in enumerate(lectures, 1):
        if 'source_pdf' not in lecture:
            continue
        if input_path is None:
            raise ValueError('An input JSON path is required for source PDF crops')
        root = Path(input_path).resolve().parent
        source = (root / lecture['source_pdf']).resolve()
        if not source.is_relative_to(root) or not source.is_file():
            raise ValueError(f'{lecture["id"]}: source_pdf must be a file inside the JSON directory')
        if any(paths_alias(source, target) for target in targets):
            raise ValueError('Output aliases source_pdf')
        import pymupdf
        folder.mkdir(parents=True, exist_ok=True)
        with pymupdf.open(source) as pdf:
            if not pdf.is_pdf or pdf.needs_pass:
                raise ValueError(f'{source.name}: expected a readable PDF')
            for j, section in enumerate(lecture['sections'], 1):
                for k, block in enumerate(section['blocks'], 1):
                    if 'figure' not in block:
                        continue
                    figure = block['figure']
                    number = figure['page']
                    if number > len(pdf):
                        raise ValueError(f'{source.name}: PDF page {number} exceeds {len(pdf)} pages')
                    page = pdf[number - 1]
                    # Normalized coordinates refer to the visible page after rotation.
                    x0, y0, x1, y1 = figure['crop']
                    w, h = page.rect.width, page.rect.height
                    clip = pymupdf.Rect(w*x0, h*y0, w*x1, h*y1)
                    if clip.is_empty:
                        raise ValueError(f'{source.name}: empty crop on PDF page {number}')
                    # Aim for 300 dpi at print size, capping work on tiny or tall crops.
                    scale = min(8, 2100 * figure.get('width', .5) / clip.width, 1800 / clip.height)
                    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False)
                    if not pix.width or not pix.height or pix.is_unicolor:
                        raise ValueError(f'{source.name}: empty crop on PDF page {number}')
                    pix.save(folder / figure_name(i, j, k))
