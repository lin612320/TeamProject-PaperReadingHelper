"""Render isolated ResNet block locations; this is not proof of historical paperId=59 identity."""
import json
import subprocess
import sys
from pathlib import Path

import pymupdf


def main(pdf_path, output_dir):
    output = Path(output_dir)
    # Refuse to replace existing evidence.
    targets = [output / ("page%d.png" % page) for page in (2, 3, 4)]
    manifest = output / "block-positions.json"
    if manifest.exists() or any(path.exists() for path in targets):
        raise FileExistsError("Output already exists")
    sql = ("select distinct b.page,b.reading_order,b.bbox_x0,b.bbox_y0,b.bbox_x1,b.bbox_y1 "
           "from chunk_block b join chunks c on c.id=b.chunk_id "
           "where c.paper_id=7 and b.page in (2,3,4) "
           "order by b.page,b.reading_order")
    data = subprocess.check_output(["docker", "exec", "papermind-rc-test-db", "psql", "-U", "rc_test", "-d", "rc_test", "-At", "-F", "|", "-c", sql], text=True)
    rows = []
    for line in data.splitlines():
        page, order, *bbox = line.split("|")
        rows.append({"page": int(page), "readingOrder": int(order), "bbox": [float(v) for v in bbox]})
    with pymupdf.open(pdf_path) as doc:
        for page_number, target in zip((2, 3, 4), targets):
            page = doc[page_number - 1]
            width, height = page.rect.width, page.rect.height
            for row in rows:
                if row["page"] != page_number:
                    continue
                x0, y0, x1, y1 = row["bbox"]
                rect = pymupdf.Rect(x0 * width, y0 * height, x1 * width, y1 * height)
                page.draw_rect(rect, color=(1, 0, 0), width=0.45, overlay=True)
            page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).save(str(target))
    with manifest.open("x", encoding="utf-8") as f:
        json.dump({"note": "Isolated paper 7; public ResNet, not verified as historical paperId=59.", "blocks": rows}, f, indent=2)
    print("Counts:", {page: sum(row["page"] == page for row in rows) for page in (2, 3, 4)})


if __name__ == "__main__":
    main(*sys.argv[1:])
