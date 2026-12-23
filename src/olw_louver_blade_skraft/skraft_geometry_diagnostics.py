"""Rapport de comparaison entre géométrie attendue et résultat SKraft."""
from skraft_profiles import CM_TO_MM, profile_area_cm2

TOLERANCE_MM = 1e-3
VOLUME_RELATIVE_TOLERANCE = 1e-6


def print_geometry_report(
    data: dict,
    parts_before: int,
    name: str,
    profile_yz_cm,
    length_cm: float,
) -> None:
    parts = data.get("parts", [])
    expected_count = parts_before + 1

    print(f"\n[GEOMETRY] {name}")
    print(
        f" Nombre de pièces : avant={parts_before}, "
        f"après={len(parts)}, attendu={expected_count}"
    )

    if len(parts) != expected_count:
        print(
            "[ERREUR] Nombre inattendu de pièces ; "
            "impossible d’identifier sûrement la nouvelle pièce."
        )
        print(data)
        return

    part = parts[parts_before]
    print(
        f" Pièce inspectée : index={parts_before}, "
        f"part_id={part.get('part')}, nom={part.get('name')!r}"
    )

    bounds = (part.get("bounds") or {}).get("world") or {}
    actual_min = bounds.get("min")
    actual_max = bounds.get("max")

    ys = [float(point[0]) for point in profile_yz_cm]
    zs = [float(point[1]) for point in profile_yz_cm]

    expected_min = [
        0.0,
        min(ys) * CM_TO_MM,
        min(zs) * CM_TO_MM,
    ]
    expected_max = [
        length_cm * CM_TO_MM,
        max(ys) * CM_TO_MM,
        max(zs) * CM_TO_MM,
    ]

    print(f" Bornes monde réelles : min={actual_min}, max={actual_max}")
    print(f" Bornes monde prévues : min={expected_min}, max={expected_max}")
    print(f" Volume rapporté : {part.get('volume')} mm³")

    if actual_min is None or actual_max is None:
        print("[ERREUR] Bornes monde absentes de la réponse SKraft.")
        return

    for axis, label in enumerate(("X", "Y", "Z")):
        min_error = float(actual_min[axis]) - expected_min[axis]
        max_error = float(actual_max[axis]) - expected_max[axis]
        print(
            f" Axe {label} : écart min={min_error:+.6f} mm, "
            f"écart max={max_error:+.6f} mm"
        )

    bounds_match = all(
        abs(float(actual) - float(expected)) <= TOLERANCE_MM
        for actual_vector, expected_vector in (
            (actual_min, expected_min),
            (actual_max, expected_max),
        )
        for actual, expected in zip(actual_vector, expected_vector)
    )
    print(f" Bornes conformes : {'oui' if bounds_match else 'NON'}")

    transform = part.get("transform") or {}
    print(" Repère de la pièce :")
    print(f" Translation : {transform.get('translation')}")
    print(f" Axe X local : {transform.get('x_axis')}")
    print(f" Axe Y local : {transform.get('y_axis')}")
    print(f" Axe Z local : {transform.get('z_axis')}")

    expected_volume = (
        profile_area_cm2(profile_yz_cm)
        * CM_TO_MM**2
        * length_cm
        * CM_TO_MM
    )
    actual_volume = part.get("volume")

    print(f" Volume prévu : {expected_volume:.3f} mm³")

    if actual_volume is None:
        print("[ERREUR] Volume absent de la réponse SKraft.")
        return

    actual_volume = float(actual_volume)
    relative_error = (
        abs(actual_volume - expected_volume) / expected_volume
        if expected_volume > 0
        else float("inf")
    )

    print(
        f" Écart volume : {actual_volume - expected_volume:+.3f} mm³ "
        f"({relative_error:.6%})"
    )
    print(
        " Volume cohérent : "
        f"{'oui' if relative_error <= VOLUME_RELATIVE_TOLERANCE else 'NON'}"
    )
