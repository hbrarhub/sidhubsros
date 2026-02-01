from __future__ import annotations
import json, os, math
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

def _ensure_fonts():
    # Calibri-like metrics
    try:
        reg="/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf"
        bold="/usr/share/fonts/truetype/crosextra/Carlito-Bold.ttf"
        if os.path.exists(reg) and "Carlito" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("Carlito", reg))
        if os.path.exists(bold) and "Carlito-Bold" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("Carlito-Bold", bold))
    except Exception:
        pass

def _load_template():
    here = os.path.dirname(__file__)
    with open(os.path.join(here, "static", "template", "template.json"), "r", encoding="utf-8") as f:
        return json.load(f)

def excel_col_width_to_px(width: float) -> float:
    return math.floor(width * 7 + 5)

def excel_points_to_px(points: float) -> float:
    return points * (96.0 / 72.0)

def px_to_pt(px: float) -> float:
    return px * 72.0 / 96.0

def _build_grid(tpl: dict):
    cols = ["A","B","C","D","E","F","G"]
    x=[0.0]
    for c in cols:
        x.append(x[-1] + excel_col_width_to_px(float(tpl["col_widths"][c])))
    y=[0.0]
    for r in range(1, 25):
        y.append(y[-1] + excel_points_to_px(float(tpl["row_heights"].get(str(r), 15.0))))
    return x,y

def build_invoice_pdf_bytes(inv) -> bytes:
    _ensure_fonts()
    tpl = _load_template()

    W,H = A4
    ml, mt = 12*mm, 12*mm

    xpx, ypx = _build_grid(tpl)
    x = [ml + px_to_pt(v) for v in xpx]
    ytop = [H - mt - px_to_pt(v) for v in ypx]  # top edges

    merges = tpl.get("merges", [])
    merged_map = {rng.split(":")[0]: rng for rng in merges}

    def cell_box(coord: str):
        col = ord(coord[0]) - ord("A") + 1
        row = int(coord[1:])
        x0=x[col-1]; x1=x[col]
        yt=ytop[row-1]; yb=ytop[row]
        return x0,yb,x1,yt

    def range_box(rng: str):
        s,e=rng.split(":")
        sc=ord(s[0])-ord("A")+1; sr=int(s[1:])
        ec=ord(e[0])-ord("A")+1; er=int(e[1:])
        x0=x[sc-1]; x1=x[ec]
        yt=ytop[sr-1]; yb=ytop[er]
        return x0,yb,x1,yt

    reg = "Carlito" if "Carlito" in pdfmetrics.getRegisteredFontNames() else "Helvetica"
    bld = "Carlito-Bold" if "Carlito-Bold" in pdfmetrics.getRegisteredFontNames() else "Helvetica-Bold"

    # Dynamic mapping to your Excel template cells (adjust if your template differs)
    dyn = {
        "A1": (f"PAN NO:    {(getattr(inv, 'pan_no', '') or '').strip()}".rstrip()).upper(),
        "A2": (inv.customer_name or "").upper(),

        "B6": inv.bill_no,
        "C6": f"ACC NO: {inv.account_no}".strip() if inv.account_no else "ACC NO: ",
        "F6": f"DATE: {inv.invoice_date}",

        # TO name from settings snapshot
        "C8": getattr(inv, "to_name", "Sidhu Brothers").upper(),

        # Fixed values (snapshot)
        "C9": inv.customer_address or "".upper(),
        "C10": inv.customer_gstin or "".upper(),
        "E10": inv.hsn_code or "".upper(),
    }

    items = list(inv.items) if getattr(inv, "items", None) else []

    # Fill line items into the same cells as the Excel template
    start_row, max_rows = 13, 8  # rows 13-20
    for i,it in enumerate(items[:max_rows]):
        r = start_row + i
        dyn[f"A{r}"] = str(it.s_no or (i+1))
        dyn[f"B{r}"] = it.particulars or ""
        dyn[f"D{r}"] = f"{(it.qty_qtl or 0):.3f}"
        dyn[f"E{r}"] = f"{(it.rate or 0):.2f}"
        dyn[f"F{r}"] = f"{(it.amount or 0):.2f}"

    # Total amount cell in template is F21 (Excel formula); write computed total
    dyn["F21"] = f"{(inv.total_amount or 0):.2f}"
    start_row, max_rows = 13, 8
    for i in range(max_rows):
        r = start_row + i
        if i < len(items):
            it = items[i]
            dyn[f"A{r}"] = str(it.s_no)
            dyn[f"B{r}"] = it.particulars
            dyn[f"D{r}"] = f"{float(it.qty_qtl):.3f}"
            dyn[f"E{r}"] = f"{float(it.rate):.2f}"
            dyn[f"F{r}"] = f"{float(it.amount):.2f}"

    dyn["F21"] = f"{float(inv.total_amount):.2f}"

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)

    # borders
    c.setLineWidth(0.6)
    for coord,info in tpl["cells"].items():
        x0,yb,x1,yt = cell_box(coord)
        b = info.get("border") or {}
        def has(side):
            s=b.get(side)
            return bool(s and s.get("style"))
        if has("top"): c.line(x0,yt,x1,yt)
        if has("bottom"): c.line(x0,yb,x1,yb)
        if has("left"): c.line(x0,yb,x0,yt)
        if has("right"): c.line(x1,yb,x1,yt)

    # text
    for coord,info in tpl["cells"].items():
        val = dyn.get(coord, info.get("value"))
        if val is None:
            continue
        if isinstance(val,str) and val.startswith("="):
            continue
        if isinstance(val,str) and val.strip()=="":
            continue

        if coord in merged_map:
            x0,yb,x1,yt = range_box(merged_map[coord])
        else:
            x0,yb,x1,yt = cell_box(coord)

        f = info.get("font") or {}
        size = float(f.get("size") or 11)
        bold = bool(f.get("bold"))
        font = bld if bold else reg
        align = (info.get("alignment") or {}).get("horizontal") or "left"

        pad = 2.5
        y = (yb+yt)/2 - (size*0.35)
        c.setFont(font, size)
        s = str(val)

        if align == "center":
            c.drawCentredString((x0+x1)/2, y, s)
        elif align == "right":
            c.drawRightString(x1-pad, y, s)
        else:
            c.drawString(x0+pad, y, s)

    c.showPage()
    c.save()
    return buf.getvalue()