"""Export de la persienne en .skp avec Hew (https://hew3d.com), sans interface.

Le modèle est construit par hew-cli, l'outil en ligne de commande installé
avec l'application Hew. Aucun paquet Python n'est nécessaire.

Utilisation directe :  python skp_exporter.py [persienne.skp]
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path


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


def _find_hew_cli():
    """Localise hew-cli : variable HEW_CLI, PATH, puis dossiers habituels."""
    candidates = [os.environ.get("HEW_CLI"), shutil.which("hew-cli")]

    if sys.platform == "darwin":
        candidates.append("/Applications/Hew.app/Contents/MacOS/hew-cli")
    elif sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(str(Path(local) / "Hew" / "hew-cli.exe"))

    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate

    raise RuntimeError(
        "hew-cli est introuvable. Installez Hew (https://hew3d.com) ou "
        "indiquez le chemin de hew-cli dans la variable HEW_CLI."
    )


def _cm_to_m(point_cm):
    """Convertit un point de centimètres en mètres (unité de Hew)."""
    return [coordinate / 100.0 for coordinate in point_cm]


def _build_commands(parts):
    """Traduit les pièces en commandes Hew, exécutées en une transaction."""
    commands = []
    components = {}  # nom de pièce -> étiquette de la commande de définition

    for number, (name, vertices_cm, _faces, translation_cm) in enumerate(parts):
        translation = _cm_to_m(translation_cm)

        if name in components:
            x, y, z = translation
            commands.append({
                "method": "hew.component.place",
                "params": {
                    "component": {"$ref": f"{components[name]}#/component"},
                    "pose": {"translation": [x, y, z]},
                },
            })
            continue

        # La première moitié des sommets est le profil, dans le plan x = 0.
        profile = [_cm_to_m(v) for v in vertices_cm[: len(vertices_cm) // 2]]
        length = (vertices_cm[-1][0] - vertices_cm[0][0]) / 100.0
        draw, solid, component = (f"{k}{number}" for k in ("d", "s", "c"))

        commands += [
            {
                "as": draw,
                "method": "hew.sketch.draw_line",
                "params": {
                    "plane": {"origin": [0, 0, 0], "normal": [1, 0, 0]},
                    "detached": True,
                    "points": profile + profile[:1],
                },
            },
            {
                "as": solid,
                "method": "hew.solid.extrude",
                "params": {
                    "region": {"$ref": f"{draw}#/region_id"},
                    "distance": length,
                },
            },
            {
                "as": component,
                "method": "hew.component.create",
                "params": {"members": [{"$ref": f"{solid}#/object_id"}]},
            },
            {
                "method": "hew.entity.rename",
                "params": {
                    "id": {"$ref": f"{component}#/component"},
                    "name": name,
                },
            },
            {
                "method": "hew.entity.move",
                "params": {
                    "ids": [{"$ref": f"{component}#/instance"}],
                    "translation": translation,
                },
            },
        ]
        components[name] = component

    return commands


def _run_hew(requests):
    """Exécute les requêtes JSON-RPC avec hew-cli et lève toute erreur."""
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / "persienne.jsonl"
        script.write_text(
            "".join(
                json.dumps(
                    {"jsonrpc": "2.0", "id": i, "method": method, "params": params}
                ) + "\n"
                for i, (method, params) in enumerate(requests)
            ),
            encoding="utf-8",
        )
        result = subprocess.run(
            [_find_hew_cli(), "run", str(script)],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )

    for line in result.stdout.splitlines():
        error = json.loads(line).get("error")
        if error:
            detail = error.get("data", {}).get("explanation") or error["message"]
            raise RuntimeError(f"Hew a refusé la commande : {detail}")

    if result.returncode != 0:
        raise RuntimeError(f"hew-cli a échoué : {result.stderr.strip()}")


def export_skp(louver, file_path: str | Path, version: str = "skp2017") -> Path:
    """
    Exporte l'assemblage avec une définition réutilisée pour les lames.

    version : "skp2017" (SketchUp Make 2017 et plus récent), "skp2021",
    "skp2026", etc.
    """
    path = Path(file_path)

    if path.suffix.lower() != ".skp":
        raise ValueError("Le fichier doit avoir l'extension .skp.")

    path.parent.mkdir(parents=True, exist_ok=True)

    parts = _make_parts(louver)

    _run_hew([
        ("hew.meta.hello", {"protocol": 1}),
        ("hew.doc.new", {}),
        ("hew.doc.transact", {
            "label": "Persienne",
            "commands": _build_commands(parts),
        }),
        ("hew.doc.save", {
            "path": str(path.resolve()),
            "format": version,
            "units": "cm",
        }),
    ])
    return path


if __name__ == "__main__":
    from logic import Louver

    louver = Louver({
        "origin_x": 60.0,
        "origin_y": 60.0,
        "origin_z": 60.0,
        "blade_length": 30.0,
        "blade_thickness": 1.2,
        "blade_angle": 48.192,
        "stile_depth": 3.5,
        "rail_height": 10.0,
        "max_height": 67.5,
        "overlap": 0.7,
        "integrate_blades": True,
    })
    output = sys.argv[1] if len(sys.argv) > 1 else "persienne.skp"
    print(f"Fichier enregistré : {export_skp(louver, output).resolve()}")
