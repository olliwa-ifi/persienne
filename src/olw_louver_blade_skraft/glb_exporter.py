import numpy as np
import trimesh


def _make_prism(profile_yz, x_start, x_end, translation, rotate_x=False):
    """Crée les sommets et faces d'un prisme extrudé selon X."""
    x, y_offset, z_offset = translation
    vertices = []

    for local_x in (x_start, x_end):
        for local_y, local_z in profile_yz:
            if rotate_x:
                local_y = -local_y
                local_z = -local_z

            vertices.append([
                x + local_x,
                y_offset + local_y,
                z_offset + local_z,
            ])

    n = len(profile_yz)
    faces = [
        list(range(n)),
        list(range(n, 2 * n)),
    ]

    for i in range(n):
        next_i = (i + 1) % n
        faces.append([i, next_i, n + next_i, n + i])

    return np.asarray(vertices), faces


def _triangulate_faces(faces):
    """Convertit les faces polygonales en triangles pour trimesh."""
    triangles = []
    for face in faces:
        for i in range(1, len(face) - 1):
            triangles.append([face[0], face[i], face[i + 1]])
    return triangles


def build_trimesh_scene(louver):
    """Construit une scène trimesh à partir de l'objet Louver."""
    params = louver.params
    calc = louver.calc
    scene = trimesh.Scene()

    def add_part(
        name,
        profile,
        x_start,
        x_end,
        translation,
        rotate_x=False,
        color=(201, 166, 107, 255),
    ):
        vertices, polygon_faces = _make_prism(
            profile,
            x_start,
            x_end,
            translation,
            rotate_x=rotate_x,
        )

        mesh = trimesh.Trimesh(
            vertices=vertices,
            faces=_triangulate_faces(polygon_faces),
            process=False,
        )
        mesh.visual.face_colors = color
        scene.add_geometry(mesh, node_name=name)

    # Traverses
    rails = [
        ("Traverse basse", 0, 0, False, (107, 142, 35, 255)),
        (
            "Traverse haute",
            calc.rail_bevel,
            1,
            True,
            (143, 188, 143, 255),
        ),
    ]

    for name, reduction, index, rotate_x, color in rails:
        offset = calc.blade_bevel if params.integrated_blades else 0
        top_z = (
            -calc.blade_bevel
            + params.stile_height
            - reduction
            + offset
        )

        profile = [
            (0, 0),
            (params.stile_depth, 0),
            (
                params.stile_depth,
                top_z + params.stile_depth * calc.tan_a,
            ),
            (0, top_z),
        ]

        translation = (
            params.origin.x,
            params.origin.y + index * params.stile_depth,
            params.origin.z
            + index * (params.max_height + 2 * params.stile_height),
        )

        add_part(
            name,
            profile,
            0,
            params.blade_length,
            translation,
            rotate_x=rotate_x,
            color=color,
        )

    # Lames
    depth = calc.sloped_depth
    blade_profile = [
        (0, 0),
        (0, calc.blade_bevel),
        (
            depth * calc.cos_a,
            calc.blade_bevel + depth * calc.sin_a,
        ),
        (depth * calc.cos_a, depth * calc.sin_a),
    ]

    blade_indices = (
        range(1, calc.num_blades - 1)
        if params.integrated_blades
        else range(calc.num_blades)
    )
    start_z = params.stile_height - calc.blade_bevel

    for index in blade_indices:
        translation = (
            params.origin.x,
            params.origin.y,
            params.origin.z + start_z + index * calc.vertical_spacing,
        )

        add_part(
            f"Lame {index + 1}",
            blade_profile,
            0,
            params.blade_length,
            translation,
        )

    return scene


def export_glb(louver, file_path):
    """Construit et enregistre la scène au format GLB."""
    scene = build_trimesh_scene(louver)
    scene.export(file_path, file_type="glb")
