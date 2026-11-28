#!/usr/bin/env python3
"""Render high-clarity SVG documentation from OmniStick's generated KiCad 9 PCBs:
  - hardware/omnistick/docs/render-top.svg       (Front F.Cu + Silkscreen + Moat)
  - hardware/omnistick/docs/render-bottom.svg    (Back B.Cu mirrored + R_HS0..3 Direct-Mode pads)
  - hardware/omnistick/docs/render-panel-4up.svg (100 x 100 mm 4-up JLCPCB V-cut panel)
  - hardware/omnistick/docs/gabarit-1-1.svg      (Exact 1:1 mm printable fit-check template)
"""
import html
import os

import design as D
import verify as V

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DOCS = os.path.join(ROOT, "docs")


def svg_pad(x, y, pw2, ph2, shape, drill, fill, stroke="#0f172a"):
    rx = 0.25 if shape == "roundrect" else (max(pw2, ph2) if shape == "circle" else 0.08)
    out = []
    if shape == "circle":
        out.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{pw2:.3f}" fill="{fill}" stroke="{stroke}" stroke-width="0.06"/>')
    else:
        out.append(
            f'<rect x="{x - pw2:.3f}" y="{y - ph2:.3f}" width="{2 * pw2:.3f}" height="{2 * ph2:.3f}" '
            f'rx="{rx:.2f}" fill="{fill}" stroke="{stroke}" stroke-width="0.06"/>'
        )
    if drill > 0:
        out.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{drill / 2.0:.3f}" fill="#0b1220"/>')
    return "\n".join(out)


def render_single_view(pcb_path, out_path, side="top"):
    _, pads, segments, vias, _, _ = V.parse_pcb(pcb_path)
    mirror = side == "bottom"
    tx = (lambda x: D.STICK_W - x) if mirror else (lambda x: x)

    layer_name = "F.Cu" if side == "top" else "B.Cu"
    trace_color = "#f87171" if side == "top" else "#38bdf8"
    other_color = "#1e3a5f" if side == "top" else "#3b1d24"
    title = "OmniStick v1.0 — Face Dessus (F.Cu)" if side == "top" else "OmniStick v1.0 — Face Dessous (B.Cu, vue miroir)"

    scale = 7.8
    bx0, by0 = 26.0, 44.0
    bw, bh = D.STICK_W * scale, D.STICK_H * scale
    svg_w, svg_h = 560, int(by0 + bh + 30)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}">',
        '<rect width="100%" height="100%" fill="#0f172a"/>',
        f'<text x="26" y="25" fill="#f8fafc" font-family="ui-sans-serif,system-ui,sans-serif" font-size="16" font-weight="700">{html.escape(title)}</text>',
        f'<text x="{bx0 + bw + 32:.1f}" y="25" fill="#94a3b8" font-family="ui-monospace,monospace" font-size="11">25.0 × 100.0 mm • 2L FR4 1.6mm • 0.15mm JLCPCB DRC</text>',
        f'<g transform="translate({bx0},{by0}) scale({scale})">',
        # Board substrate
        f'<rect x="0" y="0" width="{D.STICK_W}" height="{D.STICK_H}" rx="0.6" fill="#14532d" stroke="#fbbf24" stroke-width="0.22"/>',
        # Galvanic moat band
        f'<rect x="0.3" y="{D.MOAT_Y0}" width="{D.STICK_W - 0.6}" height="{D.MOAT_Y1 - D.MOAT_Y0}" fill="#451a03" fill-opacity="0.55" stroke="#f59e0b" stroke-width="0.12" stroke-dasharray="0.8 0.5"/>',
        f'<text x="{D.STICK_W / 2:.2f}" y="50.45" text-anchor="middle" fill="#fcd34d" font-family="ui-sans-serif,sans-serif" font-size="1.25" font-weight="700">MOAT GALVANIQUE 5.2 mm</text>',
    ]

    # Ghost opposite layer lightly, then main layer
    for pass_lyr, col, op in [(("B.Cu" if side == "top" else "F.Cu"), other_color, "0.35"), (layer_name, trace_color, "0.92")]:
        parts.append(f'<g stroke="{col}" stroke-linecap="round" opacity="{op}">')
        for _, x1, y1, x2, y2, w, lyr in segments:
            if lyr == pass_lyr:
                parts.append(f'<line x1="{tx(x1):.3f}" y1="{y1:.3f}" x2="{tx(x2):.3f}" y2="{y2:.3f}" stroke-width="{w:.3f}"/>')
        parts.append("</g>")

    # Silkscreen module & component outlines
    parts.append('<g fill="none" stroke="#e2e8f0" stroke-width="0.12" stroke-dasharray="0.45 0.35" opacity="0.65">')
    for slot, (ox, oy, rot) in D.SLOTS.items():
        if rot == 0:
            mx, my = ox, oy
        else:
            mx, my = ox - D.MOD_W, oy - D.MOD_H
        parts.append(f'<rect x="{tx(mx + D.MOD_W) if mirror else mx:.2f}" y="{my:.2f}" width="{D.MOD_W}" height="{D.MOD_H}" rx="0.4"/>')
    for u in D.OPTOS:
        parts.append(f'<rect x="{tx(u["x"] + 2.4) if mirror else u["x"] - 2.4:.2f}" y="{u["y"] - 3.2:.2f}" width="4.8" height="6.4" rx="0.25"/>')
    parts.append("</g>")

    # Pads on active side (plus TH pads)
    for net, px, py, _, pw2, ph2, pshape, players, drl, pname in pads:
        if layer_name not in players and drl == 0:
            continue
        fill = "#fbbf24" if drl > 0 else ("#fb923c" if side == "top" else "#7dd3fc")
        parts.append(svg_pad(tx(px), py, pw2, ph2, pshape, drl, fill))

    # Vias
    for _, vx, vy, vdia, vdrl in vias:
        parts.append(f'<circle cx="{tx(vx):.3f}" cy="{vy:.3f}" r="{vdia / 2.0:.3f}" fill="#fde047" stroke="#0f172a" stroke-width="0.04"/>')
        parts.append(f'<circle cx="{tx(vx):.3f}" cy="{vy:.3f}" r="{vdrl / 2.0:.3f}" fill="#0b1220"/>')

    # Silk labels on board
    parts.append('<g fill="#f8fafc" font-family="ui-sans-serif,sans-serif" font-weight="700" text-anchor="middle">')
    parts.append(f'<text x="12.5" y="13.5" font-size="2.1">MOD_A</text>')
    parts.append(f'<text x="12.5" y="16.0" font-size="1.15" fill="#cbd5e1">USB-C ▲</text>')
    parts.append(f'<text x="12.5" y="86.5" font-size="2.1">MOD_B</text>')
    parts.append(f'<text x="12.5" y="89.0" font-size="1.15" fill="#cbd5e1">USB-C ▼</text>')
    if side == "top":
        parts.append('<text x="12.5" y="33.15" font-size="1.0" fill="#cbd5e1">PROTO_A 5×3</text>')
        parts.append('<text x="12.5" y="66.85" font-size="1.0" fill="#cbd5e1">PROTO_B 5×3</text>')
    else:
        for r in D.HS_RESISTORS:
            parts.append(f'<text x="{tx(r["x"]):.2f}" y="{r["y"] + 0.35:.2f}" font-size="0.85" fill="#bae6fd">{r["ref"]}</text>')
    parts.append("</g>")
    parts.append("</g>")  # end board transform

    # Callout annotations on right
    cx = bx0 + bw + 32
    callouts = [
        (13.0, "Slot MOD_A (RP2040-Zero #1)", "USB-C vers le haut • pads 2.54 mm + miroir CMS/THT"),
        (33.0, "Bus latéral A (J_LA / J_RA 1×7)", "5VB, GND, BUS0..3 (SPI0/I2C/UART1/PIO), CHAIN_IN/OUT"),
        (33.0 + 4.5, "Zone PROTO_A (5×3) + Passifs 1206", "Grille 2.54 mm libre • résistances THT/SMD soudure main"),
        (50.0, "Barrière d'isolation 5.2 mm", "4× PC817 (UART A↔B + RUN A↔B) ou R_HS0..3 dessous"),
        (67.0, "Zone PROTO_B (5×3) + Bus latéral B", "Symétrie exacte 180° — chaînage infini sans câble"),
        (86.5, "Slot MOD_B (RP2040-Zero #2)", "USB-C vers le bas • identifiant hardware GP11 = 1"),
    ]
    if side == "bottom":
        callouts[3] = (50.0, "Mode Direct HS (R_HS0..3 1206 B.Cu)", "Souder 4× 220Ω + JP_GND pour SPI1/PIO 10–20 MHz")
    for y_mm, heading, desc in callouts:
        yp = by0 + y_mm * scale
        parts.append(f'<line x1="{bx0 + bw + 4:.1f}" y1="{yp:.1f}" x2="{cx - 8:.1f}" y2="{yp:.1f}" stroke="#475569" stroke-width="1" stroke-dasharray="3 3"/>')
        parts.append(f'<circle cx="{cx - 8:.1f}" cy="{yp:.1f}" r="3" fill="#fbbf24"/>')
        parts.append(f'<text x="{cx:.1f}" y="{yp - 2:.1f}" fill="#f1f5f9" font-family="ui-sans-serif,sans-serif" font-size="13" font-weight="700">{html.escape(heading)}</text>')
        parts.append(f'<text x="{cx:.1f}" y="{yp + 14:.1f}" fill="#94a3b8" font-family="ui-sans-serif,sans-serif" font-size="11">{html.escape(desc)}</text>')

    # Legend at bottom right
    ly = by0 + bh - 48
    leg_items = [
        ("#f87171" if side == "top" else "#38bdf8", f"Pistes {layer_name}"),
        ("#fbbf24", "Pastilles THT & anneaux"),
        ("#fde047", "Vias (Ø0.50 / 0.30 mm)"),
        ("#f59e0b", "Moat sans cuivre"),
    ]
    for i, (col, lbl) in enumerate(leg_items):
        lx = cx + (i % 2) * 145
        yy = ly + (i // 2) * 20
        parts.append(f'<rect x="{lx}" y="{yy - 9}" width="12" height="12" rx="2" fill="{col}"/>')
        parts.append(f'<text x="{lx + 18}" y="{yy + 1}" fill="#cbd5e1" font-family="ui-sans-serif,sans-serif" font-size="11">{html.escape(lbl)}</text>')

    parts.append("</svg>")
    with open(out_path, "w") as f:
        f.write("\n".join(parts))


def render_panel(panel_pcb_path, out_path):
    _, pads, segments, vias, _, _ = V.parse_pcb(panel_pcb_path)
    scale = 6.2
    bx0, by0 = 30.0, 50.0
    pw, ph = D.PANEL_W * scale, D.PANEL_H * scale
    svg_w, svg_h = int(bx0 * 2 + pw), int(by0 + ph + 55)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{svg_w}" height="{svg_h}" viewBox="0 0 {svg_w} {svg_h}">',
        '<rect width="100%" height="100%" fill="#0f172a"/>',
        f'<text x="{bx0}" y="26" fill="#f8fafc" font-family="ui-sans-serif,sans-serif" font-size="16" font-weight="700">Panneau JLCPCB 4-up — 100.0 × 100.0 mm (V-Cut)</text>',
        f'<text x="{bx0}" y="42" fill="#94a3b8" font-family="ui-monospace,monospace" font-size="11">4 × OmniStick (25×100 mm) • Tarif promo 100×100 mm (5 panneaux = 20 cartes) • Pontage 2×7 inter-cartes par cavaliers 2.54 mm</text>',
        f'<g transform="translate({bx0},{by0}) scale({scale})">',
        f'<rect x="0" y="0" width="{D.PANEL_W}" height="{D.PANEL_H}" fill="#14532d" stroke="#fbbf24" stroke-width="0.3"/>',
    ]

    # Moat across panel
    parts.append(f'<rect x="0" y="{D.MOAT_Y0}" width="{D.PANEL_W}" height="{D.MOAT_Y1 - D.MOAT_Y0}" fill="#451a03" fill-opacity="0.5"/>')

    # Traces
    parts.append('<g stroke="#38bdf8" stroke-linecap="round" opacity="0.65">')
    for _, x1, y1, x2, y2, w, lyr in segments:
        if lyr == "B.Cu":
            parts.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke-width="{w:.2f}"/>')
    parts.append("</g>")
    parts.append('<g stroke="#f87171" stroke-linecap="round" opacity="0.85">')
    for _, x1, y1, x2, y2, w, lyr in segments:
        if lyr == "F.Cu":
            parts.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke-width="{w:.2f}"/>')
    parts.append("</g>")

    # Pads
    for _, px, py, _, pw2, ph2, pshape, _, drl, _ in pads:
        if drl > 0:
            parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{max(pw2, ph2):.2f}" fill="#fbbf24"/>')
            parts.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{drl / 2.0:.2f}" fill="#0b1220"/>')

    # V-cut lines + labels
    for k in range(1, 4):
        vx = k * D.STICK_W
        parts.append(f'<line x1="{vx}" y1="-2" x2="{vx}" y2="{D.PANEL_H + 2}" stroke="#22d3ee" stroke-width="0.28" stroke-dasharray="1.4 0.9"/>')
        parts.append(f'<text x="{vx}" y="-3" text-anchor="middle" fill="#22d3ee" font-family="ui-monospace,monospace" font-size="2.3" font-weight="700">V-CUT {int(vx)}mm</text>')
        # Draw visual 2.54mm jumper bridge callouts on seams
        for yj in (D.EDGE_HDR_A_Y0 + 2 * D.PITCH, D.EDGE_HDR_B_Y0 + 3 * D.PITCH):
            parts.append(f'<rect x="{vx - 1.7}" y="{yj - 0.65}" width="3.4" height="1.3" rx="0.3" fill="none" stroke="#a3e635" stroke-width="0.25"/>')

    for k in range(4):
        cx = k * D.STICK_W + D.STICK_W / 2.0
        parts.append(f'<text x="{cx}" y="13.5" text-anchor="middle" fill="#f8fafc" font-family="ui-sans-serif,sans-serif" font-size="2.5" font-weight="700">STICK #{k + 1}</text>')
        parts.append(f'<text x="{cx}" y="50.7" text-anchor="middle" fill="#fcd34d" font-family="ui-sans-serif,sans-serif" font-size="1.6" font-weight="700">MOAT</text>')
    parts.append("</g>")

    parts.append(f'<text x="{bx0}" y="{by0 + ph + 28}" fill="#a3e635" font-family="ui-sans-serif,sans-serif" font-size="12">Les rectangles verts aux coutures V-Cut montrent les ponts 2×7 (pas exact 2.54 mm entre cartes adjacentes, utilisables avant ou après séparation).</text>')
    parts.append("</svg>")
    with open(out_path, "w") as f:
        f.write("\n".join(parts))


def render_gabarit_1_1(pcb_path, out_path):
    _, pads, _, _, _, _ = V.parse_pcb(pcb_path)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="45mm" height="120mm" viewBox="-10 -10 45 120">',
        '<rect x="-10" y="-10" width="45" height="120" fill="#ffffff"/>',
        # Board outline
        f'<rect x="0" y="0" width="{D.STICK_W}" height="{D.STICK_H}" fill="none" stroke="#000000" stroke-width="0.25"/>',
        f'<line x1="0" y1="{D.MOAT_Y0}" x2="{D.STICK_W}" y2="{D.MOAT_Y0}" stroke="#666666" stroke-width="0.15" stroke-dasharray="1 1"/>',
        f'<line x1="0" y1="{D.MOAT_Y1}" x2="{D.STICK_W}" y2="{D.MOAT_Y1}" stroke="#666666" stroke-width="0.15" stroke-dasharray="1 1"/>',
    ]
    # Module outlines
    for _, (ox, oy, rot) in D.SLOTS.items():
        mx, my = (ox, oy) if rot == 0 else (ox - D.MOD_W, oy - D.MOD_H)
        parts.append(f'<rect x="{mx}" y="{my}" width="{D.MOD_W}" height="{D.MOD_H}" fill="none" stroke="#333333" stroke-width="0.15" stroke-dasharray="0.8 0.5"/>')

    # All TH drills & outlines at true 1:1 mm
    for _, px, py, _, pw2, ph2, pshape, _, drl, _ in pads:
        if drl > 0:
            parts.append(f'<circle cx="{px:.3f}" cy="{py:.3f}" r="{drl / 2.0:.3f}" fill="none" stroke="#000000" stroke-width="0.12"/>')
        else:
            parts.append(f'<rect x="{px - pw2:.3f}" y="{py - ph2:.3f}" width="{2 * pw2:.3f}" height="{2 * ph2:.3f}" fill="none" stroke="#888888" stroke-width="0.08"/>')

    # 20 mm calibration bar at bottom
    parts.extend([
        '<line x1="2.5" y1="104" x2="22.5" y2="104" stroke="#000000" stroke-width="0.25"/>',
        '<line x1="2.5" y1="103" x2="2.5" y2="105" stroke="#000000" stroke-width="0.25"/>',
        '<line x1="22.5" y1="103" x2="22.5" y2="105" stroke="#000000" stroke-width="0.25"/>',
        '<text x="12.5" y="107.5" text-anchor="middle" font-family="sans-serif" font-size="2.2" fill="#000000">20.0 mm (Gabarit 1:1 — Imprimer à 100%)</text>',
        '<text x="12.5" y="-3" text-anchor="middle" font-family="sans-serif" font-size="2.4" font-weight="bold" fill="#000000">OmniStick 25 × 100 mm</text>',
        "</svg>",
    ])
    with open(out_path, "w") as f:
        f.write("\n".join(parts))


def main():
    os.makedirs(DOCS, exist_ok=True)
    single = os.path.join(ROOT, "omnistick.kicad_pcb")
    panel = os.path.join(ROOT, "omnistick-panel-4up.kicad_pcb")

    render_single_view(single, os.path.join(DOCS, "render-top.svg"), side="top")
    render_single_view(single, os.path.join(DOCS, "render-bottom.svg"), side="bottom")
    render_panel(panel, os.path.join(DOCS, "render-panel-4up.svg"))
    render_gabarit_1_1(single, os.path.join(DOCS, "gabarit-1-1.svg"))
    print("Generated 4 SVGs in:", DOCS)


if __name__ == "__main__":
    main()
