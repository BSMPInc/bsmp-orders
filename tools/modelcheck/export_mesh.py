"""Export the model that is open in SolidWorks as a small JSON mesh for the QC 3D photo overlay.

  python export_mesh.py <out.json>          (the helper serves the same thing at GET /mesh)

Reads the ACTIVE document (part or assembly) over COM. Read-only: nothing is saved, rebuilt or changed.
Output, in inches, in the model's own coordinates:
  parts:  [{name, tris:[x,y,z, ...9 per triangle]}]      one entry per component (or the part itself)
  snaps:  [{p:[x,y,z], kind:'hole'|'arc'|'corner', r, part}]  points an operator can match to the photo
"""
import json, math, sys
import pythoncom
import win32com.client.dynamic

M2IN = 39.37007874


def val(x):
    """pywin32 late binding turns no-argument methods into properties on some builds: accept both."""
    return x() if (callable(x) and not hasattr(x, '_oleobj_')) else x      # a COM object is 'callable' too: leave it


def xf_of(comp):
    """Component transform as (3x3 rotation rows, translation in metres). Identity for a part."""
    if comp is None:
        return ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.0, 0.0, 0.0)
    a = comp.Transform2.ArrayData
    return ((a[0], a[1], a[2]), (a[3], a[4], a[5]), (a[6], a[7], a[8])), (a[9], a[10], a[11])


def apply(xf, p, vec=False):
    r, t = xf
    # SolidWorks MathTransform: p' = p * R + T (row vector)
    x = p[0] * r[0][0] + p[1] * r[1][0] + p[2] * r[2][0]
    y = p[0] * r[0][1] + p[1] * r[1][1] + p[2] * r[2][1]
    z = p[0] * r[0][2] + p[1] * r[1][2] + p[2] * r[2][2]
    if vec:
        return (x, y, z)
    return ((x + t[0]) * M2IN, (y + t[1]) * M2IN, (z + t[2]) * M2IN)


def bodies_of(doc, comp):
    if comp is not None:
        # GetBodies3 needs a by-ref "body info" argument that late-bound pywin32 can't pass; GetBodies2 has none.
        return list(comp.GetBodies2(0) or [])          # 0 = solid bodies
    return list(doc.GetBodies2(0, True) or [])


def export_body(body, xf, name, tris, snaps):
    for f in (val(body.GetFaces) or []):
        t = f.GetTessTriangles(True)
        if not t:
            continue
        for i in range(0, len(t), 3):
            tris.extend(round(v, 4) for v in apply(xf, (t[i], t[i + 1], t[i + 2])))
    for e in (val(body.GetEdges) or []):
        c = val(e.GetCurve)
        if c is None or not val(c.IsCircle):
            continue
        cp = val(c.CircleParams)              # cx,cy,cz, ax,ay,az, r
        p = val(e.GetCurveParams3)
        sweep = abs(p.UMaxValue - p.UMinValue)
        full = sweep > 2 * math.pi - 0.01
        snaps.append({'p': [round(v, 4) for v in apply(xf, cp[0:3])],
                      'n': [round(v, 4) for v in apply(xf, cp[3:6], True)],
                      'r': round(cp[6] * M2IN, 4), 'kind': 'hole' if full else 'arc', 'part': name})
    for v in (val(body.GetVertices) or []):
        snaps.append({'p': [round(x, 4) for x in apply(xf, val(v.GetPoint))], 'kind': 'corner', 'part': name})


def export_active():
    """The active SolidWorks document as a dict (see the top of this file). Raises RuntimeError with a plain message."""
    # Late binding on purpose: compare.py builds early-bound wrappers (gencache), and with those the
    # by-ref and no-argument calls below behave differently. A dynamic Dispatch is the same either way.
    try:
        sw = win32com.client.dynamic.Dispatch(pythoncom.GetActiveObject('SldWorks.Application').QueryInterface(pythoncom.IID_IDispatch))
    except Exception:
        raise RuntimeError('SolidWorks is not running on this computer.')
    doc = sw.ActiveDoc
    if doc is None:
        raise RuntimeError('No part or assembly is open in SolidWorks.')
    if val(doc.GetType) not in (1, 2):
        raise RuntimeError('Open the part or the assembly itself in SolidWorks, not a drawing.')
    path = val(doc.GetPathName) or val(doc.GetTitle)
    parts, snaps = [], []
    if val(doc.GetType) == 2:      # assembly
        for comp in (doc.GetComponents(False) or []):
            if val(comp.IsSuppressed) or comp.Visible == 0:
                continue
            tris = []
            name = comp.Name2
            for b in bodies_of(doc, comp):
                export_body(b, xf_of(comp), name, tris, snaps)
            if tris:
                parts.append({'name': name, 'tris': tris})
    else:
        tris = []
        name = (path.replace('\\', '/').rsplit('/', 1)[-1].rsplit('.', 1)[0]) or 'part'
        for b in bodies_of(doc, None):
            export_body(b, xf_of(None), name, tris, snaps)
        parts.append({'name': name, 'tris': tris})
    # one snap per place: an arc and a full circle at the same centre, or stacked duplicates, collapse
    seen, uniq = {}, []
    rank = {'hole': 0, 'arc': 1, 'corner': 2}
    for s in sorted(snaps, key=lambda s: rank[s['kind']]):
        k = tuple(round(v, 2) for v in s['p'])
        if k in seen:
            continue
        seen[k] = 1
        uniq.append(s)
    if not parts:
        raise RuntimeError('The open model has no solid bodies to show.')
    allp = [parts[i]['tris'][j:j + 3] for i in range(len(parts)) for j in range(0, len(parts[i]['tris']), 3)]
    lo = [min(p[k] for p in allp) for k in range(3)]
    hi = [max(p[k] for p in allp) for k in range(3)]
    return {'name': path.replace('\\', '/').rsplit('/', 1)[-1], 'units': 'in', 'bbox': [lo, hi], 'parts': parts, 'snaps': uniq}


def main(out):
    data = export_active()
    parts, uniq, lo, hi = data['parts'], data['snaps'], data['bbox'][0], data['bbox'][1]
    with open(out, 'w') as fh:
        json.dump(data, fh, separators=(',', ':'))
    print(data['name'], 'bbox', [round(v, 3) for v in lo], [round(v, 3) for v in hi])
    for p in parts:
        print(' ', p['name'], len(p['tris']) // 9, 'triangles')
    from collections import Counter
    print('  snaps', dict(Counter(s['kind'] for s in uniq)))


if __name__ == '__main__':
    main(sys.argv[1])
