"""Render prompts.txt as a PDF sized for the Paper Pro: each prompt in small gray type with a
ruled writing space under it. Copy each line by hand underneath, at normal note speed.
  python copybook/make_pdf.py copybook/prompts.txt copybook/ink-memory-copybook.pdf"""
import sys

MM = 72 / 25.4
W, H = 179.6 * MM, 239.5 * MM  # Paper Pro screen, 1620x2160 px at 229 ppi
mm = MM


def pages_of(path):
    pages = []
    for line in open(path, encoding='utf-8'):
        line = line.rstrip('\n')
        if line.startswith('## '): pages.append((line[3:], []))
        elif line and not line.startswith('#') and pages: pages[-1][1].append(line)
    return pages


def main(src, out):
    from reportlab.pdfgen import canvas  # only needed for drawing; align.py imports this file
    c = canvas.Canvas(out, pagesize=(W, H))
    c.setTitle('Ink memory copybook')
    pages = pages_of(src)
    for n, (title, lines) in enumerate(pages, 1):
        c.setFillGray(0.35); c.setFont('Helvetica', 7)
        c.drawString(12 * mm, H - 9 * mm, f'Ink memory copybook  ·  {title}')
        c.drawRightString(W - 12 * mm, H - 9 * mm, f'{n} / {len(pages)}')
        top, block = H - 16 * mm, (H - 24 * mm) / max(len(lines), 1)
        for i, text in enumerate(lines):
            y = top - i * block
            c.setFillGray(0.4); c.setFont('Helvetica', 8.5)
            c.drawString(12 * mm, y - 3 * mm, text)
            c.setStrokeGray(0.8); c.setLineWidth(0.4)
            c.line(12 * mm, y - block + 3 * mm, W - 12 * mm, y - block + 3 * mm)
        c.showPage()
    c.save()


if __name__ == '__main__':
    main(*sys.argv[1:3])
