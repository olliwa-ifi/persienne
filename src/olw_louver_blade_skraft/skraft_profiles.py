"""Profils de la persienne dans le plan YZ, en cm, normale orientée vers +X."""
from typing import Iterable

Point = tuple[float, float]
CM_TO_MM = 10.0

def profile_area_cm2(profile: list[Point]) -> float:
    """Aire absolue du profil en cm²."""
    return abs(signed_area(profile))

def signed_area(profile: list[Point]) -> float:
    """Aire signée (formule du lacet) : positive = normale vers +X."""
    closed = profile[1:] + profile[:1]
    return sum(y1 * z2 - y2 * z1 for (y1, z1), (y2, z2) in zip(profile, closed)) / 2.0


def oriented(profile: list[Point]) -> list[Point]:
    """Réordonne les sommets pour que la normale soit vers +X."""
    if abs(signed_area(profile)) < 1e-12:
        raise ValueError("Profil dégénéré : aire nulle.")
    return profile if signed_area(profile) > 0 else profile[::-1]


def _to_world(points: list[Point], y0: float, z0: float) -> list[Point]:
    return [(y0 + y, z0 + z) for y, z in points]


def _rail(params, calc, reduction: float, rotated: bool) -> list[Point]:
    """Profil d'une traverse. Si rotated, rotation de 180° autour de X avec recalage en Y."""
    d = params.stile_depth
    offset = calc.blade_bevel if params.integrated_blades else 0.0
    top_z = -calc.blade_bevel + params.stile_height - reduction + offset

    points = [
        (0.0, 0.0),
        (d, 0.0),
        (d, top_z + d * calc.tan_a),
        (0.0, top_z),
    ]
    if rotated:
        # (y, z) -> (-y, -z) puis recalage de +d : la pièce reste dans Y ∈ [0, d].
        points = [(d - y, -z) for y, z in points]
    return points


def iter_prism_parts(louver) -> Iterable[tuple[str, list[Point]]]:
    """Produit (nom, profil YZ en cm). X reste à zéro : SKraft extrude ensuite sur X."""
    params, calc = louver.params, louver.calc
    origin = params.origin
    pitch = params.max_height + 2 * params.stile_height

    rails = (
        ("traverse_basse", 0.0, 0, False),
        ("traverse_haute", calc.rail_bevel, 1, True),
    )
    for name, reduction, index, rotated in rails:
        points = _rail(params, calc, reduction, rotated)
        yield name, oriented(_to_world(points, origin.y, origin.z + index * pitch))

    d = calc.sloped_depth
    blade = [
        (0.0, 0.0),
        (0.0, calc.blade_bevel),
        (d * calc.cos_a, calc.blade_bevel + d * calc.sin_a),
        (d * calc.cos_a, d * calc.sin_a),
    ]
    indices = (
        range(1, calc.num_blades - 1)
        if params.integrated_blades
        else range(calc.num_blades)
    )
    start_z = params.stile_height - calc.blade_bevel
    for i in indices:
        z0 = origin.z + start_z + i * calc.vertical_spacing
        yield f"lame_{i + 1:03d}", oriented(_to_world(blade, origin.y, z0))


def show_louver_profiles_2d(louver) -> None:
    """Affiche les traverses et la première lame, avec leurs coordonnées YZ en cm."""
    import matplotlib.pyplot as plt

    parts = list(iter_prism_parts(louver))
    rails = [(n, p) for n, p in parts if n.startswith("traverse")]
    first_blade = [(n, p) for n, p in parts if n.startswith("lame")][:1]
    selected = rails + first_blade

    fig, axes = plt.subplots(1, len(selected), figsize=(max(8, 4 * len(selected)), 5), squeeze=False)

    for ax, (name, profile) in zip(axes[0], selected):
        closed = profile + [profile[0]]
        ax.plot([p[0] for p in closed], [p[1] for p in closed], marker="o")
        ax.set_title(f"{name}\nAire signée = {signed_area(profile):.3f} cm²")
        ax.set_xlabel("Y (cm)")
        ax.set_ylabel("Z (cm)")
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(True)
        for i, (y, z) in enumerate(profile):
            ax.annotate(f"P{i}\n({y:.1f}, {z:.1f})", (y, z), xytext=(5, 5), textcoords="offset points")

    fig.tight_layout()
    plt.show()
