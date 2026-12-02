"""Standard PAGE-XML exporter for Tibetan OCR results."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import xml.etree.ElementTree as ET

from .backends.base import LineOcrResult

PAGE_NS = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"


def write_page_xml(
    out_path: Path,
    image_filename: str,
    width: int,
    height: int,
    lines: list[LineOcrResult],
) -> None:
    """Writes a PAGE-XML document containing detected line coordinates and Unicode text."""
    ET.register_namespace("", PAGE_NS)
    root = ET.Element(f"{{{PAGE_NS}}}PcGts")

    meta = ET.SubElement(root, f"{{{PAGE_NS}}}Metadata")
    ET.SubElement(meta, f"{{{PAGE_NS}}}Creator").text = "tibetan-ocr (TibetanPipeline)"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ET.SubElement(meta, f"{{{PAGE_NS}}}Created").text = now_iso
    ET.SubElement(meta, f"{{{PAGE_NS}}}LastChange").text = now_iso

    page = ET.SubElement(
        root,
        f"{{{PAGE_NS}}}Page",
        imageFilename=image_filename,
        imageWidth=str(width),
        imageHeight=str(height),
    )
    region = ET.SubElement(page, f"{{{PAGE_NS}}}TextRegion", id="r_body", type="paragraph")
    ET.SubElement(
        region,
        f"{{{PAGE_NS}}}Coords",
        points=f"0,0 {width},0 {width},{height} 0,{height}",
    )

    n_lines = max(1, len(lines))
    for idx, ln in enumerate(lines):
        attrs: dict[str, str] = {"id": f"l_{idx + 1:03d}"}
        if ln.role in ("yig_chung", "mchan_bu"):
            attrs["custom"] = f"structure {{type:{ln.role};}}"
        line_el = ET.SubElement(region, f"{{{PAGE_NS}}}TextLine", **attrs)

        if ln.bbox is not None:
            x0, y0, x1, y1 = ln.bbox
        else:
            band_h = max(1, height // n_lines)
            x0, y0, x1, y1 = 0, idx * band_h, width, min(height, (idx + 1) * band_h)
        ET.SubElement(
            line_el,
            f"{{{PAGE_NS}}}Coords",
            points=f"{x0},{y0} {x1},{y0} {x1},{y1} {x0},{y1}",
        )
        te_attrs: dict[str, str] = {}
        if ln.confidence is not None:
            te_attrs["conf"] = f"{ln.confidence:.4f}"
        te = ET.SubElement(line_el, f"{{{PAGE_NS}}}TextEquiv", **te_attrs)
        ET.SubElement(te, f"{{{PAGE_NS}}}Unicode").text = ln.text

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
