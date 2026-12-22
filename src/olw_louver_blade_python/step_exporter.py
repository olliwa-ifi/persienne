from pathlib import Path

import cadquery as cq
from cadquery import exporters


def _make_prism(profile_yz, x_start, x_end, translation, rotate_x=False):
    """
    Construit un prisme à partir d'un profil YZ, extrudé le long de X.

    Les coordonnées et dimensions sont en centimètres, comme dans le modèle.
    """
    x_offset, y_offset, z_offset = translation
    extrusion_length = x_end - x_start

    if extrusion_length <= 0:
        raise ValueError("La longueur d'extrusion doit être positive.")

    points = [(float(y), float(z)) for y, z in profile_yz]

    # Workplane YZ : coordonnées locales (y, z), extrusion selon +X.
    solid = (
        cq.Workplane("YZ")
        .polyline(points)
        .close()
        .extrude(extrusion_length)
        .val()
    )

    # Le prisme est d'abord construit depuis X=0, puis placé.
    if rotate_x:
        solid = solid.rotate((0, 0, 0), (1, 0, 0), 180)

    return solid.translate((x_offset + x_start, y_offset, z_offset))


def _build_parts(louver):
    """Reconstruit les traverses et les lames en solides CadQuery."""
    params = louver.params
    calc = louver.calc
    origin = params.origin

    parts = []

    # Profil des lames dans le plan YZ.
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

    # Traverses basse et haute.
    rails = [
        (0, 0, False),                         # Traverse basse
        (calc.rail_bevel, 1, True),            # Traverse haute
    ]

    for reduction, index, rotate_x in rails:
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

        translation = (
            origin.x,
            origin.y + index * params.stile_depth,
            origin.z
            + index * (params.max_height + 2 * params.stile_height),
        )

        parts.append(
            _make_prism(
                rail_profile,
                0,
                params.blade_length,
                translation,
                rotate_x=rotate_x,
            )
        )

    # Lames : les lames intégrées aux extrémités sont omises,
    # comme dans draw_louver().
    if params.integrated_blades:
        blade_indices = range(1, calc.num_blades - 1)
    else:
        blade_indices = range(calc.num_blades)

    start_z = params.stile_height - calc.blade_bevel

    for index in blade_indices:
        translation = (
            origin.x,
            origin.y,
            origin.z + start_z + index * calc.vertical_spacing,
        )

        parts.append(
            _make_prism(
                blade_profile,
                0,
                params.blade_length,
                translation,
            )
        )

    if not parts:
        raise ValueError("Aucune pièce n'a été créée pour l'export STEP.")

    return parts


def export_step(louver, file_path):
    """
    Exporte l'assemblage en STEP.

    Les unités géométriques internes de ce projet sont les centimètres.
    CadQuery n'applique pas automatiquement une conversion en millimètres :
    le STEP contient donc les valeurs géométriques telles qu'elles sont
    construites ici.
    """
    path = Path(file_path)

    if path.suffix.lower() not in {".step", ".stp"}:
        path = path.with_suffix(".step")

    path.parent.mkdir(parents=True, exist_ok=True)

    parts = _build_parts(louver)
    assembly = cq.Compound.makeCompound(parts)

    exporters.export(assembly, str(path), exportType=exporters.ExportTypes.STEP)
    return path
