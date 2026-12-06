"""Render UTF-8 report drafts into editable Word files, using only stdlib.

Run from any directory: python3 /absolute/path/to/生成报告.py
The source drafts remain available for review and future editing.
"""

from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT.parent
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
ET.register_namespace("w", W)


def node(parent, tag, text=None, **attributes):
    element = ET.SubElement(
        parent, f"{{{W}}}{tag}",
        {f"{{{W}}}{key}": str(value) for key, value in attributes.items()},
    )
    if text is not None:
        element.text = text
    return element


def paragraph(parent, text, style="Normal"):
    p = node(parent, "p")
    props = node(p, "pPr")
    node(props, "pStyle", val=style)
    run = node(p, "r")
    t = node(run, "t", text)
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return p


def styles_xml():
    styles = ET.Element(f"{{{W}}}styles")
    defaults = node(styles, "docDefaults")
    rprops = node(node(defaults, "rPrDefault"), "rPr")
    node(rprops, "rFonts", ascii="Times New Roman", hAnsi="Times New Roman",
         eastAsia="宋体", cs="Times New Roman")
    node(rprops, "sz", val=24)
    node(rprops, "lang", val="en-US")
    for name in ("Normal", "Title", "Heading1", "Heading2", "Metadata", "Reference"):
        style = node(styles, "style", type="paragraph", styleId=name)
        node(style, "name", val=name)
        if name != "Normal":
            node(style, "basedOn", val="Normal")
        pp = node(style, "pPr")
        node(pp, "widowControl")
        node(pp, "spacing", after=120, line=360, lineRule="auto")
        if name == "Normal":
            node(pp, "jc", val="both")
            node(pp, "ind", firstLine=360)
        else:
            node(pp, "ind", firstLine=0)
            node(pp, "jc", val="center" if name == "Title" else "left")
        if name in ("Title", "Heading1", "Heading2"):
            node(pp, "keepNext")
            node(pp, "keepLines")
            node(pp, "spacing", before=180, after=120, line=300, lineRule="auto")
            rp = node(style, "rPr")
            node(rp, "b")
            node(rp, "sz", val=28 if name == "Title" else 24)
        if name in ("Metadata", "Reference"):
            node(pp, "spacing", after=60, line=240, lineRule="auto")
        if name == "Reference":
            node(node(style, "rPr"), "sz", val=20)
    return ET.tostring(styles, encoding="utf-8", xml_declaration=True)


def render(source):
    text = source.read_text(encoding="utf-8")
    document = ET.Element(f"{{{W}}}document")
    body = node(document, "body")
    in_references = False
    for block in re.split(r"\n\s*\n", text.strip()):
        block = " ".join(block.splitlines())
        if block.startswith("# "):
            paragraph(body, block[2:], "Title")
        elif block.startswith("## "):
            in_references = block[3:].startswith("References")
            paragraph(body, block[3:], "Heading1")
        elif block.startswith("### "):
            paragraph(body, block[4:], "Heading2")
        elif re.match(r"^(Name:|Student ID:|Major:|Report Time:|Report Location:|Report Title:|Reporter:)", block):
            paragraph(body, block, "Metadata")
        else:
            paragraph(body, block, "Reference" if in_references else "Normal")
    section = node(body, "sectPr")
    footer_ref = node(section, "footerReference", type="default")
    footer_ref.set(
        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id",
        "rIdFooter",
    )
    node(section, "pgSz", w=11906, h=16838)
    node(section, "pgMar", top=1440, right=1440, bottom=1440, left=1440,
         header=720, footer=720, gutter=0)
    footer = ET.Element(f"{{{W}}}ftr")
    p = paragraph(footer, "", "Metadata")
    node(p.find(f"{{{W}}}pPr"), "jc", val="center")
    node(node(p, "r"), "t", "Page ")
    node(p, "fldSimple", instr="PAGE")
    package_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    document_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
<Relationship Id="rIdFooter" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>
</Relationships>"""
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>
</Types>"""
    destination = OUTPUT / (source.stem + ".docx")
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as package:
        for name, data in {
            "[Content_Types].xml": content_types,
            "_rels/.rels": package_rels,
            "word/document.xml": ET.tostring(document, encoding="utf-8", xml_declaration=True),
            "word/styles.xml": styles_xml(),
            "word/_rels/document.xml.rels": document_rels,
            "word/footer1.xml": ET.tostring(footer, encoding="utf-8", xml_declaration=True),
        }.items():
            package.writestr(name, data)
    with zipfile.ZipFile(destination) as package:
        assert package.testzip() is None
        for name in package.namelist():
            ET.fromstring(package.read(name))
        paragraphs = [
            "".join(p.itertext())
            for p in ET.fromstring(package.read("word/document.xml")).findall(f".//{{{W}}}p")
        ]
    # The student's name is Chinese; all other report content stays English.
    assert not re.search(
        r"[\u4e00-\u9fff]",
        "\n".join(p for p in paragraphs if p != "Name: 周明宇"),
    )
    assert paragraphs[0] == f"Report No. {source.name[:2]}"
    assert "Name: 周明宇" in paragraphs
    assert "Student ID: 265149" in paragraphs
    assert "Major: Computer Technology" in paragraphs
    main = text.split("### Report Content", 1)[1].split("## B.", 1)[0]
    reflection = text.split("### 1. Report Gain", 1)[1].split("## References", 1)[0]
    reflection = re.sub(r"^### .*$", "", reflection, flags=re.M)
    count = lambda s: len(re.findall(r"\b[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*\b", s))
    a, b = count(main), count(reflection)
    assert 300 <= a <= 500, (source.name, "A", a)
    assert 800 <= b <= 1000, (source.name, "B", b)
    assert 1400 <= a + b <= 1500, (source.name, "total", a + b)
    print(f"{destination.name}: A={a}, B={b}, body={a+b}; XML/ZIP/English checks passed")


if __name__ == "__main__":
    # Preserve existing artifacts while updating chronological report numbers.
    # Explicit old/new names prevent touching templates or unrelated files.
    legacy_names = {
        "01_2026-11-16_GNSS英文讲座报告.docx": "02_2026-11-16_GNSS英文讲座报告.docx",
        "02_2026-11-17_汽车电子英文讲座报告.docx": "03_2026-11-17_汽车电子英文讲座报告.docx",
        "03_2026-11-18_工业软件与AI英文讲座报告.docx": "04_2026-11-18_工业软件与AI英文讲座报告.docx",
    }
    for old_name, new_name in legacy_names.items():
        old, new = OUTPUT / old_name, OUTPUT / new_name
        if old.exists():
            if new.exists():
                raise FileExistsError(f"Both legacy and new report exist: {old}, {new}")
            old.rename(new)
    for draft in sorted(ROOT.glob("*.md")):
        render(draft)
