"""Géométrie PyVista et lancement du serveur Trame."""

import threading
import webbrowser

import numpy as np
import pyvista as pv


TRAME_HOST = "127.0.0.1"
TRAME_PORT = 8080
TRAME_URL = f"http://{TRAME_HOST}:{TRAME_PORT}/"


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

    return np.asarray(vertices, dtype=float), faces


def _add_prism(
    plotter,
    profile_yz,
    x_start,
    x_end,
    translation,
    color,
    name,
    rotate_x=False,
):
    """Ajoute un prisme et retourne ses données d'inspection."""
    vertices, faces = _make_prism(
        profile_yz,
        x_start,
        x_end,
        translation,
        rotate_x=rotate_x,
    )

    vtk_faces = np.hstack([
        np.insert(np.asarray(face, dtype=np.int64), 0, len(face))
        for face in faces
    ])

    mesh = pv.PolyData(vertices, vtk_faces).triangulate()

    actor = plotter.add_mesh(
        mesh,
        color=color,
        show_edges=False,
        opacity=1.0,
        smooth_shading=True,
    )

    dimensions = vertices.max(axis=0) - vertices.min(axis=0)

    return {
        "name": name,
        "actor": actor,
        "vertices": vertices,
        "color": color,
        "dimensions": dimensions,
    }


def _build_louver(plotter, louver):
    """Construit les traverses et les lames de la persienne."""
    params = louver.params
    calc = louver.calc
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
        ("Traverse basse", 0, 0, False),
        ("Traverse haute", calc.rail_bevel, 1, True),
    ]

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

        translation = (
            params.origin.x,
            params.origin.y + index * params.stile_depth,
            params.origin.z
            + index * (params.max_height + 2 * params.stile_height),
        )

        parts.append(
            _add_prism(
                plotter,
                rail_profile,
                0,
                params.blade_length,
                translation,
                "#6b8e23",
                name,
                rotate_x=rotate_x,
            )
        )

    if params.integrated_blades:
        blade_indices = range(1, calc.num_blades - 1)
    else:
        blade_indices = range(calc.num_blades)

    start_z = params.stile_height - calc.blade_bevel

    for blade_number, index in enumerate(blade_indices, start=1):
        translation = (
            params.origin.x,
            params.origin.y,
            params.origin.z + start_z + index * calc.vertical_spacing,
        )

        parts.append(
            _add_prism(
                plotter,
                blade_profile,
                0,
                params.blade_length,
                translation,
                "#c9a66b",
                f"Lame {blade_number}",
            )
        )

    if not parts:
        raise ValueError("Aucune pièce n'a été créée pour l'aperçu 3D.")

    return parts


def _run_louver_web_view(louver):
    """Crée PyVista, l'interface Trame et le serveur dans un même thread."""
    plotter = None

    try:
        # Import local : tout le travail VTK/PyVista reste dans ce thread.
        from web_ui import create_web_ui

        plotter = pv.Plotter(off_screen=True)
        parts = _build_louver(plotter, louver)

        plotter.set_background("#f4f4f4")
        plotter.add_axes()

        all_points = np.vstack([part["vertices"] for part in parts])
        minimum = all_points.min(axis=0)
        maximum = all_points.max(axis=0)
        center = (minimum + maximum) / 2
        span = max(float((maximum - minimum).max()), 1.0)

        plotter.camera_position = [
            center + np.array([2 * span, 2 * span, 1.5 * span]),
            center,
            (0, 0, 1),
        ]
        plotter.reset_camera()
        plotter.render()

        server = create_web_ui(plotter, parts)

        # Ouvre le navigateur sans bloquer Tkinter ni le démarrage du serveur.
        threading.Timer(
            1.0,
            lambda: webbrowser.open(TRAME_URL),
        ).start()

        # Le serveur tourne dans ce thread daemon, pas dans Tkinter.
        server.start(
            host=TRAME_HOST,
            port=TRAME_PORT,
            open_browser=False,
        )

    except Exception as exc:
        print(f"[ERREUR] Impossible de démarrer la visualisation 3D : {exc}")

    finally:
        if plotter is not None:
            try:
                plotter.close()
            except Exception as exc:
                print(f"[AVERTISSEMENT] Fermeture du Plotter : {exc}")


def open_louver_web_view(louver):
    """Démarre la visualisation sans bloquer la boucle Tkinter."""
    thread = threading.Thread(
        target=_run_louver_web_view,
        args=(louver,),
        name="louver-trame-server",
        daemon=True,
    )
    thread.start()
    return thread
