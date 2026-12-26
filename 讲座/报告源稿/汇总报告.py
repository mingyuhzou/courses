"""Build the editable record sheet and collection without changing single reports."""

from copy import deepcopy
from datetime import date
import xml.etree.ElementTree as ET

from 生成报告 import ROOT, OUTPUT, W, append_report, node, save_document


LECTURES = [
    ("2026-11-04", "企业数字化转型与AI创新", "申永源"),
    ("2026-11-16", "万物智联时代的GNSS——从卫星到端侧的时空智能", "陈飞"),
    ("2026-11-17", "汽车电子智能化趋势", "刘晨曦"),
    ("2026-11-18", "工业软件与AI——AI时代的工业软件开发与应用", "于琪"),
    ("2026-11-25", "从大模型到AI Agent——技术前沿、变革与机会", "杨广信"),
    ("2026-12-23", "具身智能超级入门：Microduck中的物理AI", "张云波\n夏曹俊"),
]


def label(parent, value, align="center", line=312, before=0, after=0, title=False, indent=0):
    p = node(parent, "p")
    props = node(p, "pPr")
    node(props, "spacing", before=before, after=after, line=line, lineRule="exact")
    node(props, "ind", firstLine=0, left=indent)
    node(props, "jc", val=align)
    run = node(p, "r")
    rp = node(run, "rPr")
    node(rp, "rFonts", ascii="Times New Roman", hAnsi="Times New Roman",
         eastAsia="黑体" if title else "宋体")
    node(rp, "sz", val=32 if title else 21)
    for i, text in enumerate(value.split("\n")):
        if i:
            node(run, "br")
        node(run, "t", text).set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def record_sheet(body):
    label(body, "专业讲座记录表", line=480, before=1180, after=130, title=True)
    table = node(body, "tbl")
    props = node(table, "tblPr")
    # Include the internal boundaries of the name and signature fields.
    widths = (710, 2098, 612, 1260, 3428, 1086)
    node(props, "tblW", w=sum(widths), type="dxa")
    node(props, "jc", val="center")
    borders = node(props, "tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        node(borders, edge, val="single", sz=4, color="000000")
    node(props, "tblLayout", type="fixed")
    margins = node(props, "tblCellMar")
    for edge in ("left", "right"):
        node(margins, edge, w=70, type="dxa")
    grid = node(table, "tblGrid")
    for width in widths:
        node(grid, "gridCol", w=width)

    def row(values, height, spans=(1, 1, 3, 1), entry=False, grading=False):
        tr = node(table, "tr")
        node(node(tr, "trPr"), "trHeight", val=height, hRule="atLeast")
        start = 0
        for col, (value, span) in enumerate(zip(values, spans)):
            cell = node(tr, "tc")
            cp = node(cell, "tcPr")
            node(cp, "tcW", w=sum(widths[start:start+span]), type="dxa")
            start += span
            if span > 1:
                node(cp, "gridSpan", val=span)
            node(cp, "vAlign", val="top" if grading else "center")
            if grading:
                label(cell, value, line=460, align="right" if col == 3 else "center")
            else:
                label(cell, value, align="left" if entry and col == 2 else "center")

    row(("学号", "265149", "姓名", "周明宇"), 478, (1, 1, 2, 2))
    row(("序号", "日期", "讲座名称", "报告人"), 478)
    for i, (day, title, speaker) in enumerate(LECTURES, 1):
        d = date.fromisoformat(day)
        row((str(i), f"{d.year} 年 {d.month} 月 {d.day} 日", f"《{title}》", speaker),
            744 if i == 1 else 624, entry=True)
    for i in range(7, 11):
        row((str(i), "", "", ""), 624)
    row(("成\n绩", "", "教\n师\n签\n名", "\n年     月     日   "), 1880,
        (1, 1, 1, 3), grading=True)
    label(body, "说明：听讲报告不少于6次，每次报告要有书面记录和撰写的心得体会。",
          align="left", before=320, indent=800)


def main():
    sheet = ET.Element(f"{{{W}}}document")
    sheet_body = node(sheet, "body")
    record_sheet(sheet_body)
    save_document(sheet, OUTPUT / "265149_周明宇_专业讲座记录表.docx", cover=True)

    # The collection contains the six reports only; the cover stays separate.
    doc = ET.Element(f"{{{W}}}document")
    body = node(doc, "body")
    for i, (day, _, _) in enumerate(LECTURES, 1):
        draft, = ROOT.glob(f"{i:02}_{day}_*.md")
        text = draft.read_text(encoding="utf-8")
        assert text.startswith(f"# Report No. {i:02}\n")
        append_report(body, text, new_page=i > 1)
    node(body, "p")
    save_document(doc, OUTPUT / "265149_周明宇_专业讲座报告汇总.docx")


if __name__ == "__main__":
    main()
