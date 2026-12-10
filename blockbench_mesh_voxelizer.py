import json
import math
import sys

def voxelize_bbmodel(input_path, output_path, resolution=1.0):
    """
    Reads a complete Blockbench (.bbmodel) file containing a mesh,
    voxelizes the vertex/face bounds into Minecraft-compatible cubes,
    and exports a standard Minecraft Item/Block JSON model.
    
    Args:
        input_path (str): Path to the complete .bbmodel file.
        output_path (str): Path to save the voxelized .json model.
        resolution (float): Size of each voxel in Minecraft units (1.0 = 1/16th of a block).
    """
    try:
        with open(input_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        print(f"Error: The input file is not valid JSON (it may be truncated). Details: {e}")
        return
    except FileNotFoundError:
        print(f"Error: Could not find file '{input_path}'.")
        return

    voxels = set()

    # Iterate through all elements in the Blockbench project
    for element in data.get("elements", []):
        if element.get("type") == "mesh":
            vertices = element.get("vertices", {})
            faces = element.get("faces", {})
            
            # 1. Snap all existing vertices to the voxel grid
            for v_id, coords in vertices.items():
                vx = math.floor(coords[0] / resolution) * resolution
                vy = math.floor(coords[1] / resolution) * resolution
                vz = math.floor(coords[2] / resolution) * resolution
                voxels.add((vx, vy, vz))
                
            # 2. Interpolate points across faces to fill surface gaps
            for f_id, face_data in faces.items():
                f_verts = face_data.get("vertices", [])
                if len(f_verts) >= 3:
                    pts = [vertices[vid] for vid in f_verts if vid in vertices]
                    # Subdivide edges and face centers for denser voxel coverage
                    for i in range(len(pts)):
                        p1 = pts[i]
                        p2 = pts[(i + 1) % len(pts)]
                        dist = math.dist(p1, p2)
                        steps = max(1, int(math.ceil(dist / (resolution * 0.5))))
                        for s in range(steps + 1):
                            t = s / steps
                            ix = p1[0] + (p2[0] - p1[0]) * t
                            iy = p1[1] + (p2[1] - p1[1]) * t
                            iz = p1[2] + (p2[2] - p1[2]) * t
                            voxels.add((
                                math.floor(ix / resolution) * resolution,
                                math.floor(iy / resolution) * resolution,
                                math.floor(iz / resolution) * resolution
                            ))

    if not voxels:
        print("No mesh vertices found to voxelize.")
        return

    # Convert voxel coordinates into Minecraft JSON 'elements' (cubes)
    mc_elements = []
    # Offset X and Z by +8 because Blockbench centers at 0, whereas Minecraft models span 0 to 16
    offset_x = 8.0
    offset_z = 8.0

    for (vx, vy, vz) in sorted(voxels):
        x1 = round(vx + offset_x, 4)
        y1 = round(vy, 4)
        z1 = round(vz + offset_z, 4)
        
        x2 = round(x1 + resolution, 4)
        y2 = round(y1 + resolution, 4)
        z2 = round(z1 + resolution, 4)

        cube = {
            "from": [x1, y1, z1],
            "to": [x2, y2, z2],
            "faces": {
                "north": {"uv": [0, 0, 16, 16], "texture": "#0"},
                "east":  {"uv": [0, 0, 16, 16], "texture": "#0"},
                "south": {"uv": [0, 0, 16, 16], "texture": "#0"},
                "west":  {"uv": [0, 0, 16, 16], "texture": "#0"},
                "up":    {"uv": [0, 0, 16, 16], "texture": "#0"},
                "down":  {"uv": [0, 0, 16, 16], "texture": "#0"}
            }
        }
        mc_elements.append(cube)

    # Construct final Minecraft Item/Block JSON structure
    mc_model = {
        "credit": "Voxelized for Minecraft Plushies Resource Pack",
        "textures": {
            "0": "plushies:item/creeper",
            "particle": "plushies:item/creeper"
        },
        "elements": mc_elements,
        "display": {
            "thirdperson_righthand": {
                "rotation": [75, 45, 0],
                "translation": [0, 2.5, 0],
                "scale": [0.375, 0.375, 0.375]
            },
            "gui": {
                "rotation": [30, 225, 0],
                "translation": [0, 0, 0],
                "scale": [0.625, 0.625, 0.625]
            },
            "head": {
                "rotation": [0, 0, 0],
                "translation": [0, 0, 0],
                "scale": [1, 1, 1]
            }
        }
    }

    with open(output_path, 'w', encoding='utf-8') as out:
        json.dump(mc_model, out, indent=2)
    
    print(f"Success! Generated {len(mc_elements)} voxels in '{output_path}'.")

if __name__ == "__main__":
    # Usage: python voxelize_bbmodel.py input.bbmodel creeper.json
    in_file = sys.argv[1] if len(sys.argv) > 1 else "model.bbmodel"
    out_file = sys.argv[2] if len(sys.argv) > 2 else "creeper.json"
    # resolution=0.5 gives finer detail (32x32x32 grid), 1.0 gives standard 16x16x16 pixel scale
    voxelize_bbmodel(in_file, out_file, resolution=0.5)