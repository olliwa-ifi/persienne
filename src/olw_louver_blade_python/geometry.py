import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def _make_prism(profile_yz, x_start, x_end, translation, rotate_x=False):
    """Crée les sommets et faces d'un prisme extrudé selon X."""
    x, y_offset, z_offset = translation
    vertices = []

    for local_x in (x_start, x_end):
        for local_y, local_z in profile_yz:
            if rotate_x:
                # Rotation de pi autour de l'axe X.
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
    ax,
    profile_yz,
    x_start,
    x_end,
    translation,
    color,
    rotate_x=False,
):
    """Ajoute un prisme à l'axe 3D et renvoie ses sommets."""
    vertices, faces = _make_prism(
        profile_yz,
        x_start,
        x_end,
        translation,
        rotate_x=rotate_x,
    )

    polygons = [
        [vertices[index] for index in face]
        for face in faces
    ]

    collection = Poly3DCollection(
        polygons,
        facecolor=color,
        edgecolor="#333333",
        linewidth=0.5,
        alpha=0.95,
    )
    ax.add_collection3d(collection)

    return vertices


def draw_louver(ax, louver):
    """Dessine les traverses et les lames à partir d'un objet Louver."""
    params = louver.params
    calc = louver.calc
    all_vertices = []

    origin = params.origin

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

    # Les traverses vont de origin.x à origin.x + blade_length.
    rails = [
        ("Traverse basse", 0, 0, False, "#6b8e23"),
        ("Traverse haute", calc.rail_bevel, 1, True, "#6b8e23"),
    ]

    for _name, reduction, index, rotate_x, color in rails:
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

        vertices = _add_prism(
            ax,
            rail_profile,
            0,
            params.blade_length,
            translation,
            color,
            rotate_x=rotate_x,
        )
        all_vertices.append(vertices)

    # Lames. Elles sont alignées avec les traverses sur l'axe X.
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

        vertices = _add_prism(
            ax,
            blade_profile,
            0,
            params.blade_length,
            translation,
            "#c9a66b",
        )
        all_vertices.append(vertices)

    if not all_vertices:
        raise ValueError("Aucune pièce n'a été créée pour l'aperçu 3D.")

    # Ajuste les limites de la vue au modèle.
    points = np.vstack(all_vertices)
    minimum = points.min(axis=0)
    maximum = points.max(axis=0)
    center = (minimum + maximum) / 2

    spans = maximum - minimum
    radius = max(float(spans.max()) / 2, 1.0)

    ax.set_xlim(center[0] - radius, center[0] + radius)
    ax.set_ylim(center[1] - radius, center[1] + radius)
    ax.set_zlim(minimum[2] - 1, maximum[2] + 1)
    ax.set_box_aspect((1, 1, 1))

    ax.set_xlabel("X (cm)")
    ax.set_ylabel("Y (cm)")
    ax.set_zlabel("Z (cm)")
    ax.set_title("Persienne — aperçu 3D")


def show_louver_3d(parent, louver):
    """Affiche l'aperçu 3D, les résultats et les boutons d'export."""
    window = tk.Toplevel(parent)
    window.title("Persienne — aperçu 3D et résultats")
    window.geometry("1100x700")
    window.minsize(850, 550)

    content = ttk.Frame(window, padding=10)
    content.pack(fill=tk.BOTH, expand=True)

    view_frame = ttk.Frame(content)
    view_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    results_frame = ttk.LabelFrame(
        content,
        text="Résultats des calculs",
        padding=12,
    )
    results_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))

    figure = Figure(figsize=(8, 6), dpi=100)
    ax = figure.add_subplot(111, projection="3d")

    try:
        draw_louver(ax, louver)
    except Exception as exc:
        window.destroy()
        messagebox.showerror(
            "Erreur d'affichage 3D",
            str(exc),
            parent=parent,
        )
        return None

    canvas = FigureCanvasTkAgg(figure, master=view_frame)
    canvas.draw()
    canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    calc = louver.calc
    results = [
        ("Angle utilisé", f"{math.degrees(calc.angle_rad):.3f}°"),
        ("Biseau d'une lame", f"{calc.blade_bevel:.2f} cm"),
        ("Profondeur inclinée", f"{calc.sloped_depth:.2f} cm"),
        ("Biseau de traverse", f"{calc.rail_bevel:.2f} cm"),
        ("Espacement vertical", f"{calc.vertical_spacing:.2f} cm"),
        ("Lames prévues", str(calc.num_blades)),
        ("Lames à générer", str(louver.real_blade_count)),
    ]

    for row, (label, value) in enumerate(results):
        ttk.Label(
            results_frame,
            text=f"{label} :",
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=row, column=0, sticky="w", pady=5)

        ttk.Label(
            results_frame,
            text=value,
        ).grid(row=row, column=1, sticky="e", padx=(10, 0), pady=5)

    buttons = ttk.Frame(window, padding=(10, 0, 10, 10))
    buttons.pack(fill=tk.X)

    def export_glb():
        path = filedialog.asksaveasfilename(
            parent=window,
            title="Exporter la persienne en GLB",
            defaultextension=".glb",
            filetypes=[("Fichier GLB", "*.glb")],
            initialfile="persienne.glb",
        )
        if not path:
            return

        try:
            # Import local pour que l'aperçu fonctionne même si
            # le module d'export est momentanément absent.
            from glb_exporter import export_glb as write_glb

            write_glb(louver, path)

            messagebox.showinfo(
                "Export terminé",
                f"Fichier GLB enregistré :\n{path}",
                parent=window,
            )
        except Exception as exc:
            messagebox.showerror(
                "Erreur d'export GLB",
                str(exc),
                parent=window,
            )



    def export_skraft():
        try:
            from skraft_exporter import export_skraft as write_skraft
            write_skraft(louver)
            messagebox.showinfo(
                "Export terminé",
                "La persienne a été envoyée à SKraft.",
                parent=window,
            )
        except Exception as exc:
            messagebox.showerror(
                "Erreur d'export SKraft",
                str(exc),
                parent=window,
            )


    def export_step():
        path = filedialog.asksaveasfilename(
            parent=window,
            title="Exporter la persienne en STEP",
            defaultextension=".step",
            filetypes=[
                ("Fichier STEP", "*.step"),
                ("Fichier STEP", "*.stp"),
            ],
            initialfile="persienne.step",
        )
        if not path:
            return

        try:
            from step_exporter import export_step as write_step

            saved_path = write_step(louver, path)

            messagebox.showinfo(
                "Export terminé",
                f"Fichier STEP enregistré :\n{saved_path}",
                parent=window,
            )
        except Exception as exc:
            messagebox.showerror(
                "Erreur d'export STEP",
                str(exc),
                parent=window,
            )

    def export_skp():
        path = filedialog.asksaveasfilename(
            parent=window,
            title="Exporter la persienne en SketchUp",
            defaultextension=".skp",
            filetypes=[("Fichier SketchUp", "*.skp")],
            initialfile="persienne.skp",
        )
        if not path:
            return

        try:
            from skp_exporter import export_skp as write_skp

            saved_path = write_skp(louver, path)

            messagebox.showinfo(
                "Export terminé",
                f"Fichier SKP enregistré :\n{saved_path}",
                parent=window,
            )
        except Exception as exc:
            messagebox.showerror(
                "Erreur d'export SKP",
                str(exc),
                parent=window,
            )

    def visu3d_web():
        try:
            from web_visualizer import open_louver_web_view

            open_louver_web_view(louver)
        except Exception as exc:
            messagebox.showerror(
                "Erreur de visualisation web",
                str(exc),
                parent=window,
            )



    ttk.Button(
        buttons,
        text="Exporter en GLB…",
        command=export_glb,
    ).pack(side=tk.LEFT)

    ttk.Button(
        buttons,
        text="Exporter vers SKraft...",
        command=export_skraft,        
    ).pack(side=tk.LEFT, padx=(8, 0))

    ttk.Button(
        buttons,
        text="Exporter en STEP…",
        command=export_step,
    ).pack(side=tk.LEFT, padx=(8, 0))

    ttk.Button(
        buttons,
        text="Exporter en SKP…",
        command=export_skp,
    ).pack(side=tk.LEFT, padx=(8, 0))

    ttk.Button(
        buttons,
        text="Visu3D web",
        command=visu3d_web,
    ).pack(side=tk.LEFT, padx=(8, 0))

    return window
