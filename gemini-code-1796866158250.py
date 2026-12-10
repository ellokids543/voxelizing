import json
import sys
import math
from collections import deque

def vec_sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]

def vec_add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]

def vec_dot(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]

def vec_cross(a, b):
    return [
        a[1]*b[2] - a[2]*b[1],
        a[2]*b[0] - a[0]*b[2],
        a[0]*b[1] - a[1]*b[0]
    ]

def vec_norm(v):
    length = math.sqrt(vec_dot(v, v))
    return [v[0]/length, v[1]/length, v[2]/length] if length > 1e-9 else [0.0, 0.0, 0.0]

def mat_vec_mul(M, v):
    return [
        M[0][0]*v[0] + M[0][1]*v[1] + M[0][2]*v[2],
        M[1][0]*v[0] + M[1][1]*v[1] + M[1][2]*v[2],
        M[2][0]*v[0] + M[2][1]*v[1] + M[2][2]*v[2],
    ]

def rot_matrix_xyz(rx, ry, rz):
    # Euler XYZ rotation matrix (degrees)
    ax, ay, az = math.radians(rx), math.radians(ry), math.radians(rz)
    cx, sx = math.cos(ax), math.sin(ax)
    cy, sy = math.cos(ay), math.sin(ay)
    cz, sz = math.cos(az), math.sin(az)

    Rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    Ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    Rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]

    def mm(A, B):
        return [[sum(A[i][k]*B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

    return mm(Rz, mm(Ry, Rx))

def transpose(M):
    return [[M[j][i] for j in range(3)] for i in range(3)]

def snap_angle(deg):
    # Minecraft Java 1.21.4+ allows arbitrary angles, while older versions require 22.5 increments.
    # Snapping to 22.5 increments ensures universal compatibility across all Minecraft versions.
    allowed = [-45.0, -22.5, 0.0, 22.5, 45.0]
    while deg > 90: deg -= 180
    while deg < -90: deg += 180
    return min(allowed, key=lambda a: abs(a - deg))

def estimate_dominant_rotation(points):
    """Finds the best single-axis Minecraft-legal rotation (X, Y, or Z) that minimizes bounding volume."""
    if len(points) < 3:
        return ("y", 0.0)

    best_axis = "y"
    best_angle = 0.0
    best_vol = float("inf")

    for axis in ("x", "y", "z"):
        for angle in (-45.0, -22.5, 0.0, 22.5, 45.0):
            rx = angle if axis == "x" else 0.0
            ry = angle if axis == "y" else 0.0
            rz = angle if axis == "z" else 0.0
            R_inv = transpose(rot_matrix_xyz(rx, ry, rz))

            local_pts = [mat_vec_mul(R_inv, p) for p in points]
            xs = [p[0] for p in local_pts]
            ys = [p[1] for p in local_pts]
            zs = [p[2] for p in local_pts]

            dx = max(max(xs) - min(xs), 0.05)
            dy = max(max(ys) - min(ys), 0.05)
            dz = max(max(zs) - min(zs), 0.05)
            vol = dx * dy * dz

            if vol < best_vol:
                best_vol = vol
                best_axis = axis
                best_angle = angle

    return best_axis, best_angle

def find_connected_components(vertices, faces):
    adj = {vid: set() for vid in vertices}
    # Merge vertices at identical positions so split UV seams stay connected
    pos_to_vids = {}
    for vid, pos in vertices.items():
        key = (round(pos[0], 4), round(pos[1], 4), round(pos[2], 4))
        pos_to_vids.setdefault(key, []).append(vid)

    for group in pos_to_vids.values():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                adj[group[i]].add(group[j])
                adj[group[j]].add(group[i])

    for f in faces.values():
        fverts = f.get("vertices", [])
        for i in range(len(fverts)):
            for j in range(i + 1, len(fverts)):
                if fverts[i] in adj and fverts[j] in adj:
                    adj[fverts[i]].add(fverts[j])
                    adj[fverts[j]].add(fverts[i])

    visited = set()
    components = []
    for vid in vertices:
        if vid not in visited:
            comp = []
            q = deque([vid])
            visited.add(vid)
            while q:
                curr = q.popleft()
                comp.append(curr)
                for nxt in adj[curr]:
                    if nxt not in visited:
                        visited.add(nxt)
                        q.append(nxt)
            components.append(comp)
    return components

def convert_bbmodel_to_cuboids(input_path, output_path, texture_ref="plushies:item/warden"):
    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    raw_parts = []
    for el in data.get("elements", []):
        if el.get("type") != "mesh":
            continue
        origin = el.get("origin", [0.0, 0.0, 0.0])
        rot = el.get("rotation", [0.0, 0.0, 0.0])
        R_el = rot_matrix_xyz(rot[0], rot[1], rot[2])

        verts = {}
        for vid, pos in el.get("vertices", {}).items():
            world_pos = vec_add(origin, mat_vec_mul(R_el, pos))
            verts[vid] = world_pos

        comps = find_connected_components(verts, el.get("faces", {}))
        for idx, comp_vids in enumerate(comps):
            pts = [verts[v] for v in comp_vids]
            raw_parts.append((f"{el.get('name', 'part')}_{idx}", pts))

    if not raw_parts:
        print("No mesh elements found in the .bbmodel file.")
        return

    # Normalize & center model into Minecraft's [-16..32] bounds (centered around [8, 0, 8])
    all_pts = [p for _, pts in raw_parts for p in pts]
    min_x = min(p[0] for p in all_pts)
    max_x = max(p[0] for p in all_pts)
    min_y = min(p[1] for p in all_pts)
    max_y = max(p[1] for p in all_pts)
    min_z = min(p[2] for p in all_pts)
    max_z = max(p[2] for p in all_pts)

    span = max(max_x - min_x, max_y - min_y, max_z - min_z, 1e-6)
    scale = 16.0 / span if span > 32.0 or span < 4.0 else 1.0
    cx = (min_x + max_x) / 2.0
    cz = (min_z + max_z) / 2.0

    mc_elements = []
    for name, pts in raw_parts:
        norm_pts = [
            [
                8.0 + (p[0] - cx) * scale,
                (p[1] - min_y) * scale,
                8.0 + (p[2] - cz) * scale,
            ]
            for p in pts
        ]

        axis, angle = estimate_dominant_rotation(norm_pts)
        rx = angle if axis == "x" else 0.0
        ry = angle if axis == "y" else 0.0
        rz = angle if axis == "z" else 0.0
        R = rot_matrix_xyz(rx, ry, rz)
        R_inv = transpose(R)

        # Compute pivot at component center
        px = sum(p[0] for p in norm_pts) / len(norm_pts)
        py = sum(p[1] for p in norm_pts) / len(norm_pts)
        pz = sum(p[2] for p in norm_pts) / len(norm_pts)
        pivot = [px, py, pz]

        local_pts = [mat_vec_mul(R_inv, vec_sub(p, pivot)) for p in norm_pts]
        lx0, lx1 = min(p[0] for p in local_pts), max(p[0] for p in local_pts)
        ly0, ly1 = min(p[1] for p in local_pts), max(p[1] for p in local_pts)
        lz0, lz1 = min(p[2] for p in local_pts), max(p[2] for p in local_pts)

        el_obj = {
            "name": name,
            "from": [round(pivot[0] + lx0, 3), round(pivot[1] + ly0, 3), round(pivot[2] + lz0, 3)],
            "to": [round(pivot[0] + lx1, 3), round(pivot[1] + ly1, 3), round(pivot[2] + lz1, 3)],
            "faces": {
                face: {"uv": [0, 0, 16, 16], "texture": "#0"}
                for face in ("north", "east", "south", "west", "up", "down")
            },
        }
        if angle != 0.0:
            el_obj["rotation"] = {
                "angle": angle,
                "axis": axis,
                "origin": [round(pivot[0], 3), round(pivot[1], 3), round(pivot[2], 3)],
            }
        mc_elements.append(el_obj)

    out_model = {
        "credit": "Converted from Blockbench mesh to tilted cuboids",
        "textures": {
            "0": texture_ref,
            "particle": texture_ref,
        },
        "elements": mc_elements,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(out_model, f, indent=2)

    print(f"Converted {len(mc_elements)} separate mesh parts into tilted cuboids -> {output_path}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python mesh_to_cuboids.py input.bbmodel output.json [texture_path]")
        sys.exit(1)
    tex = sys.argv[3] if len(sys.argv) > 3 else "plushies:item/warden"
    convert_bbmodel_to_cuboids(sys.argv[1], sys.argv[2], tex)