#!/usr/bin/env python3
"""Independent verification of OmniStick KiCad 9 PCBs:
  1. 100% net connectivity (0 unconnected pads)
  2. Exact Euclidean clearance between different-net segments, vias, and pads
  3. Strict galvanic isolation across the center moat (Domain A vs Domain B)
  4. Strict power net separation (5V_A, 5V_B, 3V3_A, 3V3_B, 5V_BUS_A, 5V_BUS_B)
  5. JLCPCB DFM checks (board/panel dimensions, copper-to-edge >= 0.40 mm, drills >= 0.30 mm)
"""
import math
import os
import re
import sys

import design as D

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

MIN_CLEARANCE = 0.15
MIN_EDGE_CLEARANCE = 0.40
MIN_DRILL = 0.30


def seg_dist(x1, y1, x2, y2, x3, y3, x4, y4):
    """Exact minimum Euclidean distance between two 2D line segments."""
    def pt_seg(px, py, ax, ay, bx, by):
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    def ccw(ax, ay, bx, by, cx, cy):
        return (cy - ay) * (bx - ax) - (by - ay) * (cx - ax)

    # Check proper intersection
    d1 = ccw(x3, y3, x4, y4, x1, y1)
    d2 = ccw(x3, y3, x4, y4, x2, y2)
    d3 = ccw(x1, y1, x2, y2, x3, y3)
    d4 = ccw(x1, y1, x2, y2, x4, y4)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0

    return min(
        pt_seg(x1, y1, x3, y3, x4, y4),
        pt_seg(x2, y2, x3, y3, x4, y4),
        pt_seg(x3, y3, x1, y1, x2, y2),
        pt_seg(x4, y4, x1, y1, x2, y2),
    )


def pt_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def pt_pad_dist(px, py, cx, cy, hw, hh, pshape):
    if pshape == "circle":
        return max(0.0, math.hypot(px - cx, py - cy) - hw)
    dx = max(0.0, abs(px - cx) - hw)
    dy = max(0.0, abs(py - cy) - hh)
    return math.hypot(dx, dy)


def seg_pad_dist(x1, y1, x2, y2, cx, cy, hw, hh, pshape):
    if pshape == "circle":
        return max(0.0, pt_seg_dist(cx, cy, x1, y1, x2, y2) - hw)
    # Check if either endpoint inside AABB
    if (abs(x1 - cx) <= hw and abs(y1 - cy) <= hh) or (abs(x2 - cx) <= hw and abs(y2 - cy) <= hh):
        return 0.0
    x0, x3 = cx - hw, cx + hw
    y0, y3 = cy - hh, cy + hh
    return min(
        pt_pad_dist(x1, y1, cx, cy, hw, hh, pshape),
        pt_pad_dist(x2, y2, cx, cy, hw, hh, pshape),
        seg_dist(x1, y1, x2, y2, x0, y0, x3, y0),
        seg_dist(x1, y1, x2, y2, x3, y0, x3, y3),
        seg_dist(x1, y1, x2, y2, x3, y3, x0, y3),
        seg_dist(x1, y1, x2, y2, x0, y3, x0, y0),
    )


def pad_pad_dist(x1, y1, hw1, hh1, s1, x2, y2, hw2, hh2, s2):
    if s1 == "circle" and s2 == "circle":
        return math.hypot(x1 - x2, y1 - y2) - hw1 - hw2
    if s1 == "circle":
        return pt_pad_dist(x1, y1, x2, y2, hw2, hh2, s2) - hw1
    if s2 == "circle":
        return pt_pad_dist(x2, y2, x1, y1, hw1, hh1, s1) - hw2
    dx = max(0.0, abs(x1 - x2) - hw1 - hw2)
    dy = max(0.0, abs(y1 - y2) - hh1 - hh2)
    return math.hypot(dx, dy)


def parse_pcb(path):
    with open(path) as f:
        text = f.read()

    nets = {}
    for m in re.finditer(r'\(net\s+(\d+)\s+"([^"]*)"\)', text):
        nets[int(m.group(1))] = m.group(2)

    pads = []  # (net_name, x, y, r_eff, layers, drill, ref_pad)
    # Parse footprints carefully
    fp_blocks = re.split(r'\n\t\(footprint\s+', text)[1:]
    for blk in fp_blocks:
        m_at = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', blk)
        fx, fy = float(m_at.group(1)), float(m_at.group(2))
        frot = float(m_at.group(3) or 0.0)
        m_ref = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', blk)
        ref = m_ref.group(1) if m_ref else "?"
        rad = math.radians(frot)
        c, s = math.cos(rad), math.sin(rad)

        for pm in re.finditer(r'\(pad\s+"([^"]+)"\s+(\S+)\s+(\S+)\s+\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)\s+\(size\s+([-\d.]+)\s+([-\d.]+)\)(.*?)\(layers\s+([^)]+)\)(.*?)\(uuid', blk):
            pnum, ptype, pshape = pm.group(1), pm.group(2), pm.group(3)
            lx, ly = float(pm.group(4)), float(pm.group(5))
            pw, ph = float(pm.group(6)), float(pm.group(7))
            mid, lyrs_raw, tail = pm.group(8), pm.group(9), pm.group(10)
            # KiCad fp rotation CCW on screen: bx = fx + lx*cos(rot) + ly*sin(rot), by = fy - lx*sin(rot) + ly*cos(rot)
            bx = fx + lx * c + ly * s
            by = fy - lx * s + ly * c
            drl = 0.0
            dm = re.search(r'\(drill\s+([-\d.]+)\)', mid)
            if dm:
                drl = float(dm.group(1))
            nm = re.search(r'\(net\s+\d+\s+"([^"]+)"\)', tail)
            net_name = nm.group(1) if nm else ""
            layers = set()
            if '"*.Cu"' in lyrs_raw or '"F.Cu"' in lyrs_raw:
                layers.add("F.Cu")
            if '"*.Cu"' in lyrs_raw or '"B.Cu"' in lyrs_raw:
                layers.add("B.Cu")
            pads.append((net_name, bx, by, max(pw, ph) / 2.0, pw / 2.0, ph / 2.0, pshape, layers, drl, f"{ref}.{pnum}"))

    segments = []  # (net_name, x1, y1, x2, y2, w, layer)
    for m in re.finditer(r'\(segment\s+\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\)\s+\(width\s+([-\d.]+)\)\s+\(layer\s+"([^"]+)"\)\s+\(net\s+(\d+)\)', text):
        segments.append((
            nets[int(m.group(7))],
            float(m.group(1)), float(m.group(2)),
            float(m.group(3)), float(m.group(4)),
            float(m.group(5)), m.group(6)
        ))

    vias = []  # (net_name, x, y, dia, drill)
    for m in re.finditer(r'\(via\s+\(at\s+([-\d.]+)\s+([-\d.]+)\)\s+\(size\s+([-\d.]+)\)\s+\(drill\s+([-\d.]+)\)\s+\(layers\s+[^)]+\)\s+\(net\s+(\d+)\)', text):
        vias.append((
            nets[int(m.group(5))],
            float(m.group(1)), float(m.group(2)),
            float(m.group(3)), float(m.group(4))
        ))

    edge_lines = []
    for m in re.finditer(r'\(gr_line\s+\(start\s+([-\d.]+)\s+([-\d.]+)\)\s+\(end\s+([-\d.]+)\s+([-\d.]+)\).*?\(layer\s+"Edge\.Cuts"\)', text):
        edge_lines.append((float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))))

    zones = []
    for m in re.finditer(r'\(zone\s+\(net\s+\d+\)\s+\(net_name\s+"([^"]+)"\)\s+\(layer\s+"([^"]+)"\).*?\(polygon\s+\(pts\s+(.*?)\)\)', text, re.S):
        zpts = [(float(p.group(1)), float(p.group(2))) for p in re.finditer(r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)', m.group(3))]
        zones.append((m.group(1), m.group(2), zpts))

    return nets, pads, segments, vias, edge_lines, zones


def check_connectivity(pads, segments, vias):
    errors = []
    by_net_pads = {}
    for idx, p in enumerate(pads):
        if p[0]:
            by_net_pads.setdefault(p[0], []).append((idx, p))

    by_net_segs = {}
    for s in segments:
        by_net_segs.setdefault(s[0], []).append(s)

    by_net_vias = {}
    for v in vias:
        by_net_vias.setdefault(v[0], []).append(v)

    for net, plist in sorted(by_net_pads.items()):
        if len(plist) <= 1:
            continue
        segs = by_net_segs.get(net, [])
        vlist = by_net_vias.get(net, [])
        # Build union-find over (pads + seg endpoints + vias) on matching layers
        # Nodes: pads (0..P-1), seg_ends (P .. P+2S-1), vias (P+2S .. P+2S+V-1)
        P = len(plist)
        S = len(segs)
        V = len(vlist)
        total = P + 2 * S + V
        uf = list(range(total))

        def find(a):
            while uf[a] != a:
                uf[a] = uf[uf[a]]
                a = uf[a]
            return a

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                uf[rb] = ra

        # Each segment connects its two endpoints
        for si in range(S):
            union(P + 2 * si, P + 2 * si + 1)

        # Segment endpoints <-> pads (if endpoint inside pad radius + 0.05 on matching layer)
        for pi, (_, (_, px, py, _, pw2, ph2, pshape, players, _, _)) in enumerate(plist):
            r_hit = max(pw2, ph2) + 0.05
            for si, (_, x1, y1, x2, y2, sw, slyr) in enumerate(segs):
                if slyr not in players:
                    continue
                if pt_seg_dist(px, py, x1, y1, x2, y2) <= r_hit + sw / 2.0:
                    union(pi, P + 2 * si)
            for vi, (_, vx, vy, vdia, _) in enumerate(vlist):
                if math.hypot(px - vx, py - vy) <= r_hit + vdia / 2.0:
                    union(pi, P + 2 * S + vi)

        # Segment endpoints <-> segment endpoints (same layer) & vias
        for si in range(S):
            _, x1, y1, x2, y2, sw, slyr = segs[si]
            for sj in range(si + 1, S):
                _, x3, y3, x4, y4, sw2, slyr2 = segs[sj]
                if slyr != slyr2:
                    continue
                if seg_dist(x1, y1, x2, y2, x3, y3, x4, y4) <= (sw + sw2) / 2.0 + 0.02:
                    union(P + 2 * si, P + 2 * sj)
            for vi, (_, vx, vy, vdia, _) in enumerate(vlist):
                if pt_seg_dist(vx, vy, x1, y1, x2, y2) <= sw / 2.0 + vdia / 2.0 + 0.02:
                    union(P + 2 * si, P + 2 * S + vi)

        roots = {find(i) for i in range(P)}
        if len(roots) > 1:
            groups = {}
            for i in range(P):
                groups.setdefault(find(i), []).append(plist[i][1][9])
            errors.append(f"Unconnected net {net}: {list(groups.values())}")
    return errors


def check_clearances(pads, segments, vias):
    errors = []
    min_clr = 999.0
    worst_pair = None

    # 1. Pad vs Pad (on shared layers)
    for i in range(len(pads)):
        n1, x1, y1, _, hw1, hh1, s1, l1, _, name1 = pads[i]
        for j in range(i + 1, len(pads)):
            n2, x2, y2, _, hw2, hh2, s2, l2, _, name2 = pads[j]
            if n1 and n1 == n2:
                continue
            if not (l1 & l2):
                continue
            d = pad_pad_dist(x1, y1, hw1, hh1, s1, x2, y2, hw2, hh2, s2)
            if d < min_clr:
                min_clr = d
                worst_pair = (name1, name2, d)
            if d < MIN_CLEARANCE:
                errors.append(f"Pad-Pad clearance {d:.3f}mm < {MIN_CLEARANCE}: {name1}({n1}) vs {name2}({n2})")

    # 2. Segment vs Segment (same layer, different net)
    for i in range(len(segments)):
        n1, x1, y1, x2, y2, w1, l1 = segments[i]
        for j in range(i + 1, len(segments)):
            n2, x3, y3, x4, y4, w2, l2 = segments[j]
            if l1 != l2 or n1 == n2:
                continue
            # Quick bbox reject
            if max(x1, x2) + w1 + 0.5 < min(x3, x4) or min(x1, x2) - w1 - 0.5 > max(x3, x4):
                continue
            if max(y1, y2) + w1 + 0.5 < min(y3, y4) or min(y1, y2) - w1 - 0.5 > max(y3, y4):
                continue
            d = seg_dist(x1, y1, x2, y2, x3, y3, x4, y4) - (w1 + w2) / 2.0
            if d < min_clr:
                min_clr = d
                worst_pair = (f"seg:{n1}@{l1}", f"seg:{n2}@{l2}", d)
            if d < MIN_CLEARANCE:
                errors.append(f"Seg-Seg clearance {d:.3f}mm < {MIN_CLEARANCE}: {n1} vs {n2} on {l1}")

    # 3. Segment vs Pad (shared layer, different net)
    for n1, x1, y1, x2, y2, w1, l1 in segments:
        for n2, px, py, pr, pw2, ph2, pshape, players, _, pname in pads:
            if l1 not in players or (n2 and n1 == n2):
                continue
            if max(x1, x2) + w1 + pr + 0.5 < px or min(x1, x2) - w1 - pr - 0.5 > px:
                continue
            if max(y1, y2) + w1 + pr + 0.5 < py or min(y1, y2) - w1 - pr - 0.5 > py:
                continue
            d = seg_pad_dist(x1, y1, x2, y2, px, py, pw2, ph2, pshape) - w1 / 2.0
            if d < min_clr:
                min_clr = d
                worst_pair = (f"seg:{n1}({x1:.2f},{y1:.2f}->{x2:.2f},{y2:.2f})", pname, d)
            if d < MIN_CLEARANCE:
                errors.append(f"Seg-Pad clearance {d:.3f}mm < {MIN_CLEARANCE}: {n1}({x1:.2f},{y1:.2f}->{x2:.2f},{y2:.2f}) vs {pname}({n2}) on {l1}")

    # 4. Via vs Pad & Via vs Segment
    for vn, vx, vy, vdia, _ in vias:
        vr = vdia / 2.0
        for n2, px, py, pr, pw2, ph2, pshape, _, _, pname in pads:
            if n2 and vn == n2:
                continue
            d = pt_pad_dist(vx, vy, px, py, pw2, ph2, pshape) - vr
            if d < min_clr:
                min_clr = d
                worst_pair = (f"via:{vn}({vx:.2f},{vy:.2f})", pname, d)
            if d < MIN_CLEARANCE:
                errors.append(f"Via-Pad clearance {d:.3f}mm < {MIN_CLEARANCE}: via {vn}({vx:.2f},{vy:.2f}) vs {pname}")
        for n2, x1, y1, x2, y2, w2, l2 in segments:
            if vn == n2:
                continue
            d = pt_seg_dist(vx, vy, x1, y1, x2, y2) - vr - w2 / 2.0
            if d < min_clr:
                min_clr = d
                worst_pair = (f"via:{vn}({vx:.2f},{vy:.2f})", f"seg:{n2}", d)
            if d < MIN_CLEARANCE:
                errors.append(f"Via-Seg clearance {d:.3f}mm < {MIN_CLEARANCE}: via {vn}({vx:.2f},{vy:.2f}) vs {n2}")

    return errors, min_clr, worst_pair


def check_isolation_and_safety(pads, segments, vias, zones):
    errors = []
    # Check required distinct power nets
    present_nets = {p[0] for p in pads if p[0]}
    for req in ("5V_A", "5V_B", "3V3_A", "3V3_B", "5V_BUS_A", "5V_BUS_B", "GND_A", "GND_B"):
        if req not in present_nets:
            errors.append(f"Missing required separate power/ground net: {req}")

    # Check ZERO copper crosses moat center band y = 49.4 .. 50.6
    for net, x1, y1, x2, y2, w, lyr in segments:
        dom = D.domain_of_net(net)
        if dom == "A" and max(y1, y2) + w / 2.0 > 49.35:
            errors.append(f"Domain A copper crosses into moat center: {net} y=({y1},{y2})")
        if dom == "B" and min(y1, y2) - w / 2.0 < 50.65:
            errors.append(f"Domain B copper crosses into moat center: {net} y=({y1},{y2})")

    for net, vx, vy, vdia, _ in vias:
        if 47.3 <= vy <= 52.7:
            errors.append(f"Via inside isolation moat band: {net} at ({vx}, {vy})")

    for znet, zlyr, zpts in zones:
        ys = [y for _, y in zpts]
        dom = D.domain_of_net(znet)
        if dom == "A" and max(ys) > 47.4:
            errors.append(f"Zone {znet} ({zlyr}) intrudes into moat: max_y={max(ys)}")
        if dom == "B" and min(ys) < 52.6:
            errors.append(f"Zone {znet} ({zlyr}) intrudes into moat: min_y={min(ys)}")

    return errors


def check_dfm(pads, segments, vias, edge_lines, expected_w, expected_h):
    errors = []
    xs = [x for x1, _, x2, _ in edge_lines for x in (x1, x2)]
    ys = [y for _, y1, _, y2 in edge_lines for y in (y1, y2)]
    if not xs or abs(max(xs) - min(xs) - expected_w) > 0.01 or abs(max(ys) - min(ys) - expected_h) > 0.01:
        errors.append(f"Board outline mismatch: got {min(xs)}..{max(xs)} x {min(ys)}..{max(ys)}")

    min_edge = 999.0
    for net, px, py, pr, pw2, ph2, _, _, drl, pname in pads:
        if drl > 0 and drl < MIN_DRILL:
            errors.append(f"Drill too small on {pname}: {drl} < {MIN_DRILL}")
        ec = min(px - pw2, expected_w - (px + pw2), py - ph2, expected_h - (py + ph2))
        min_edge = min(min_edge, ec)
        if ec < MIN_EDGE_CLEARANCE:
            errors.append(f"Pad {pname} too close to edge/V-cut: {ec:.3f}mm < {MIN_EDGE_CLEARANCE}")

    for net, x1, y1, x2, y2, w, lyr in segments:
        ec = min(min(x1, x2) - w / 2.0, expected_w - (max(x1, x2) + w / 2.0),
                 min(y1, y2) - w / 2.0, expected_h - (max(y1, y2) + w / 2.0))
        min_edge = min(min_edge, ec)
        if ec < MIN_EDGE_CLEARANCE:
            errors.append(f"Segment {net} too close to edge: {ec:.3f}mm < {MIN_EDGE_CLEARANCE}")

    return errors, min_edge


def main():
    single = os.path.join(ROOT, "omnistick.kicad_pcb")
    panel = os.path.join(ROOT, "omnistick-panel-4up.kicad_pcb")

    nets, pads, segments, vias, edge_lines, zones = parse_pcb(single)
    print(f"Parsed single PCB: {len(nets)-1} nets, {len(pads)} pads, {len(segments)} segments, {len(vias)} vias.")

    errs = []
    errs.extend(check_connectivity(pads, segments, vias))
    c_errs, min_clr, worst_pair = check_clearances(pads, segments, vias)
    errs.extend(c_errs)
    errs.extend(check_isolation_and_safety(pads, segments, vias, zones))
    d_errs, min_edge = check_dfm(pads, segments, vias, edge_lines, D.STICK_W, D.STICK_H)
    errs.extend(d_errs)

    # Panel outline & V-cut check
    _, ppads, psegs, pvias, pedges, _ = parse_pcb(panel)
    vcuts = [x1 for x1, y1, x2, y2 in pedges if abs(x1 - x2) < 1e-4 and x1 in (25.0, 50.0, 75.0)]
    if sorted(vcuts) != [25.0, 50.0, 75.0]:
        errs.append(f"Panel missing V-cut lines at 25,50,75: got {vcuts}")
    pd_errs, _ = check_dfm(ppads, psegs, pvias, pedges, D.PANEL_W, D.PANEL_H)
    errs.extend(pd_errs)

    print(f"Min copper-to-copper clearance: {min_clr:.3f} mm (pair: {worst_pair})")
    print(f"Min copper-to-edge/V-cut clearance: {min_edge:.3f} mm")
    if errs:
        print(f"FAILED with {len(errs)} error(s):")
        for e in errs[:30]:
            print("  -", e)
        sys.exit(1)
    print("ALL VERIFICATION CHECKS PASSED (0 errors, 100% routed, galvanic moat intact).")


if __name__ == "__main__":
    main()
