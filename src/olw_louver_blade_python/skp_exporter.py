from collections import defaultdict
from pathlib import Path

from openskp import create


def _signed_area_yz(profile_yz):
    """Calcule l'aire signée du profil dans le plan YZ."""
    area = 0.0

    for i, (y1, z1) in enumerate(profile_yz):
        y2, z2 = profile_yz[(i + 1) % len(profile_yz)]
        area += y1 * z2 - y2 * z1

    return area / 2.0


def _ensure_ccw(profile_yz):
    """
    Retourne le profil orienté dans le sens antihoraire
    dans le plan YZ.
    """
    profile = list(profile_yz)

    if len(profile) < 3:
        raise ValueError("Un profil doit contenir au moins 3 points.")

    area = _signed_area_yz(profile)

    if abs(area) < 1e-12:
        raise ValueError("Le profil est dégénéré : son aire est nulle.")

    if area < 0:
        profile.reverse()

    return profile


def _check_closed_oriented_mesh(faces):
    """
    Vérifie que chaque arête apparaît deux fois,
    avec des directions opposées dans les faces adjacentes.

    Retourne une liste d'erreurs. Une liste vide indique que
    le maillage est fermé et que son orientation est cohérente.
    """
    edge_uses = defaultdict(list)

    for face_index, face in enumerate(faces):
        if len(face) < 3:
            return [f"La face {face_index} contient moins de 3 sommets."]

        for i, start in enumerate(face):
            end = face[(i + 1) % len(face)]

            if start == end:
                return [
                    f"La face {face_index} contient une arête dégénérée."
                ]

            # L'identifiant de l'arête est indépendant de sa direction.
            edge_key = (min(start, end), max(start, end))

            # Direction relative à la représentation canonique de l'arête.
            direction = 1 if start < end else -1
            edge_uses[edge_key].append((face_index, direction))

    errors = []

    for edge, uses in edge_uses.items():
        if len(uses) != 2:
            errors.append(
                f"Arête {edge} utilisée {len(uses)} fois au lieu de 2."
            )
            continue

        if uses[0][1] == uses[1][1]:
            errors.append(
                f"Arête {edge} parcourue dans le même sens "
                "par ses deux faces."
            )

    return errors


def _prism_vertices_faces(
    profile_yz,
    x_start,
    x_end,
    translation,
    rotate_x=False,
):
    """Construit les sommets et les faces d'un prisme extrudé selon X."""
    if x_end <= x_start:
        raise ValueError("x_end doit être supérieur à x_start.")

    profile_yz = _ensure_ccw(profile_yz)

    x_offset, y_offset, z_offset = translation
    vertices = []

    for local_x in (x_start, x_end):
        for local_y, local_z in profile_yz:
            if rotate_x:
                # Rotation de 180° autour de X.
                local_y = -local_y
                local_z = -local_z

            vertices.append((
                x_offset + local_x,
                y_offset + local_y,
                z_offset + local_z,
            ))

    n = len(profile_yz)

    # Le cap de départ pointe vers -X, celui d'arrivée vers +X.
    faces = [
        list(reversed(range(n))),
        list(range(n, 2 * n)),
    ]

    # Faces latérales.
    for i in range(n):
        next_i = (i + 1) % n
        faces.append([i, next_i, n + next_i, n + i])

    errors = _check_closed_oriented_mesh(faces)
    if errors:
        details = "\n".join(errors)
        raise ValueError(f"Prisme non fermé ou mal orienté :\n{details}")

    return vertices, faces


def _cm_to_inches(points_cm):
    """Convertit une liste de points XYZ de centimètres en pouces."""
    return [
        (x / 2.54, y / 2.54, z / 2.54)
        for x, y, z in points_cm
    ]


def _make_parts(louver):
    """
    Construit les définitions de pièces locales et leurs translations.

    Chaque élément retourné est :
    (nom, sommets locaux en cm, faces, translation en cm)
    """
    params = louver.params
    calc = louver.calc
    origin = params.origin
    parts = []

    depth = calc.sloped_depth

    blade_profile = [
        (0, 0),
        (0, calc.blade_bevel),
        (
            depth * calc.cos_a,
            calc.blade_bevel + depth * calc.sin_a,
        ),
        (
            depth * calc.cos_a,
            depth * calc.sin_a,
        ),
    ]

    rails = [
        ("traverse_basse", 0, 0, False),
        ("traverse_haute", calc.rail_bevel, 1, True),
    ]

    # Les traverses sont elles aussi construites à l'origine.
    for name, reduction, index, rotate_x in rails:
        offset = calc.blade_bevel if params.integrated_blades else 0

        top_z = (
            -calc.blade_bevel
            + params.stile_height
            - reduction
            + offset
        )

        rail_profile = [
            (0, 0),
            (params.stile_depth, 0),
            (
                params.stile_depth,
                top_z + params.stile_depth * calc.tan_a,
            ),
            (0, top_z),
        ]

        # Coordonnées locales : aucune translation n'est intégrée
        # aux sommets de la définition.
        vertices, faces = _prism_vertices_faces(
            profile_yz=rail_profile,
            x_start=0,
            x_end=params.blade_length,
            translation=(0, 0, 0),
            rotate_x=rotate_x,
        )

        translation = (
            origin.x,
            origin.y + index * params.stile_depth,
            origin.z
            + index * (params.max_height + 2 * params.stile_height),
        )

        parts.append((name, vertices, faces, translation))

    if params.integrated_blades:
        blade_indices = range(1, calc.num_blades - 1)
    else:
        blade_indices = range(calc.num_blades)

    start_z = params.stile_height - calc.blade_bevel

    # Une seule définition locale de lame, répétée par ses instances.
    blade_vertices, blade_faces = _prism_vertices_faces(
        profile_yz=blade_profile,
        x_start=0,
        x_end=params.blade_length,
        translation=(0, 0, 0),
    )

    for index in blade_indices:
        translation = (
            origin.x,
            origin.y,
            origin.z + start_z + index * calc.vertical_spacing,
        )

        parts.append(
            ("lame", blade_vertices, blade_faces, translation)
        )

    if not parts:
        raise ValueError("Aucune pièce n'a été créée pour l'export SKP.")

    return parts


def export_skp(louver, file_path: str | Path) -> Path:
    """Exporte l'assemblage avec une définition réutilisée pour les lames."""
    path = Path(file_path)

    if path.suffix.lower() != ".skp":
        raise ValueError("Le fichier doit avoir l'extension .skp.")

    path.parent.mkdir(parents=True, exist_ok=True)

    parts = _make_parts(louver)
    builder = create()

    # Une définition par nom de pièce. Toutes les lames partagent
    # donc la même définition "lame".
    definition_by_name = {}
    placements = []

    with builder.definitions():
        for name, vertices_cm, faces, translation_cm in parts:
            if name not in definition_by_name:
                vertices_inches = _cm_to_inches(vertices_cm)

                with builder.add_component_definition(name) as component:
                    for face in faces:
                        points = [
                            vertices_inches[index]
                            for index in face
                        ]
                        component.add_face(points)

                definition_by_name[name] = component

            placements.append((name, translation_cm))

    # Chaque occurrence devient une instance de sa définition.
    with builder.instances():
        for name, translation_cm in placements:
            translation_inches = tuple(
                coordinate / 2.54
                for coordinate in translation_cm
            )

            builder.add_instance(
                definition_by_name[name],
                translation=translation_inches,
            )

    builder.save(str(path))
    return path
