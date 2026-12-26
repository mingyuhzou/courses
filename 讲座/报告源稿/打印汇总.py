"""Typeset the collection on macOS without automating a running Word session."""

from pathlib import Path
import re

import fitz
from docx import Document

from 汇总报告 import LECTURES, OUTPUT

BASE = OUTPUT / "265149_周明宇_专业讲座报告汇总.docx"
FONT_DIR = Path("/System/Library/Fonts/Supplemental")
ROMAN, BOLD = [fitz.Font(fontfile=str(FONT_DIR / f"Times New Roman{suffix}.ttf"))
               for suffix in ("", " Bold")]
CN = fitz.Font("china-s")


def write(page, x, y, text, font=ROMAN, size=12, center=False):
    if center:
        x -= font.text_length(text, fontsize=size) / 2
    writer = fitz.TextWriter(page.rect)
    writer.append((x, y), text, font=font, fontsize=size)
    writer.write_text(page)


def clean(text):
    # Times New Roman maps these pairs to the same glyph when embedded.
    return re.sub(r"\s+", "", text.replace("\xad", "-").replace("\u037e", ";"))


def cover():
    pdf = fitz.open()
    with fitz.open(OUTPUT / "专业讲座记录表（封面）.pdf") as sample:
        pdf.insert_pdf(sample, from_page=0, to_page=0, links=False, annots=False)
    p = pdf[0]
    for x0, x1 in [(105, 206), (304, 525)]:
        p.add_redact_annot((x0, 136, x1, 157), fill=False)
    p.apply_redactions(graphics=0)
    write(p, 155.75, 150.3, "265149", ROMAN, 10.5, True)
    write(p, 414.65, 150.3, "周明宇", CN, 10.5, True)
    text = clean(p.get_text())
    assert "265149" in text and "周明宇" in text
    for _, title, speaker in LECTURES:
        assert clean(title) in text and all(name in text for name in speaker.splitlines())
    path = OUTPUT / "265149_周明宇_专业讲座记录表.pdf"
    pdf.save(path, garbage=4, deflate=True)
    pdf.close()
    # Reopen after compaction so subsequent fonts use fresh object references.
    return fitz.open(path)


def layout(paragraphs, size):
    lines = []
    y = 0
    for para in paragraphs:
        style = para.style.style_id
        font = BOLD if style == "Heading2" else ROMAN
        pt = 10 if style == "Reference" else size
        x = 83 if style == "Normal" else 59
        line = ""
        for word in para.text.split():
            candidate = (line + " " + word).strip()
            if line and font.text_length(candidate, fontsize=pt) > 536 - x:
                y += pt * 1.33
                lines.append((x, y, line, font, pt))
                x, line = 59, word
            else:
                line = candidate
        y += pt * 1.33
        lines.append((x, y, line, font, pt))
        y += 4
    return lines


def report_page(pdf, paragraphs, number, heading="", first_page=1):
    page = pdf.new_page(width=595.3, height=841.9)
    top = 46
    if number:
        write(page, 297.65, 61, f"Report No. {number:02}", BOLD, 16, True)
        write(page, 115, 83, "Name:", ROMAN, 10.5)
        write(page, 146, 83, "周明宇", CN, 10.5)
        write(page, 199, 83, "Student ID: 265149          Major: Computer Technology", ROMAN, 10.5)
        top = 92
    if heading:
        write(page, 50, top + 12, heading, BOLD)
        top += 20
    pt = 11
    lines = layout(paragraphs, pt)
    factor = min(1.16, (789 - top - 17) / lines[-1][1])
    assert factor >= 0.90, (page.number, factor)
    bottom = top + lines[-1][1] * factor + 17
    page.draw_rect((50, top, 545.3, bottom), width=0.5)
    writer = fitz.TextWriter(page.rect)
    for x, y, line, font, size in lines:
        assert x + font.text_length(line, fontsize=size) <= 537, line
        writer.append((x, top + y * factor + 5), line, font=font, fontsize=size)
    writer.write_text(page)
    write(page, 297.65, 814, f"Page {page.number + first_page}", ROMAN, 11, True)
    content = page.get_text(clip=fitz.Rect(50, top, 545.3, bottom))
    assert clean(content) == clean("".join(p.text for p in paragraphs)), page.number
    print(f"Page {page.number}: {len(lines)} lines, {pt} pt, bottom {bottom:.1f}")


def main():
    doc = Document(BASE)
    pdf = fitz.open()
    toc = []
    headings = [p.text for p in doc.paragraphs if p.text.startswith(("A. ", "B. "))]
    for i, (_, title, _) in enumerate(LECTURES, 1):
        toc.append([1, f"{i:02}  {title}", len(pdf) + 1])
        a, b = [t.cell(0, 0).paragraphs for t in doc.tables[2*i-2:2*i]]
        split = next(j for j, p in enumerate(b) if p.text == "2. Extended Learning")
        report_page(pdf, a, i, headings[2*i-2])
        report_page(pdf, b[:split], None, headings[2*i-1])
        report_page(pdf, b[split:], None)
    pdf.set_toc(toc)
    pdf.save(BASE.with_suffix(".pdf"), garbage=2, deflate=True)
    with fitz.open(BASE.with_suffix(".pdf")) as saved:
        assert len(saved) == 18 and saved.get_toc() == toc
        for i in range(6):
            pages = []
            for j in range(3):
                page = saved[3*i + j]
                box, = [d["rect"] for d in page.get_drawings()
                        if d["rect"].width > 480 and d["rect"].height > 300]
                pages.append(clean(page.get_text(clip=box)))
                if j == 0:
                    assert f"ReportNo.{i+1:02}" in clean(page.get_text())
                    assert "周明宇" in page.get_text()
                assert f"Page{3*i+j+1}" in clean(page.get_text())
            expected = [clean(t.cell(0, 0).text) for t in doc.tables[2*i:2*i+2]]
            assert [pages[0], pages[1] + pages[2]] == expected, i+1


if __name__ == "__main__":
    main()
