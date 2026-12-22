# skraft_exporter.py
import asyncio
import json
from typing import Iterable

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Connexion SKraft
SKRAFT = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

# Paramètres et unités
CM_TO_MM = 10.0
READY_TIMEOUT = 60.0
POLL_INTERVAL_S = 0.5
TOLERANCE_MM = 1e-3
VOLUME_RELATIVE_TOLERANCE = 1e-6

# Le test validé utilise "right" pour sélectionner l'axe X.
PRISM_AXIS_KEY = "right"
EXPECTED_AXIS = 0


def _get_result_text(result) -> str:
    for item in result.content or []:
        if getattr(item, "type", None) == "text":
            return item.text

    raise RuntimeError(f"Réponse MCP sans texte : {result.content}")


async def _call_tool(session, name: str, arguments: dict):
    result = await session.call_tool(name, arguments)

    is_error = getattr(result, "is_error", getattr(result, "isError", False))
    if is_error:
        raise RuntimeError(f"Échec de l'outil {name} : {_get_result_text(result)}")

    return result


async def _call_json(session, name: str, arguments: dict) -> dict:
    result = await _call_tool(session, name, arguments)
    text = _get_result_text(result)

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Réponse JSON invalide de {name} : {text}"
        ) from exc


async def _get_state(session) -> dict:
    return await _call_json(session, "tool_state", {})


async def _get_geometry(session) -> dict:
    return await _call_json(
        session,
        "model_geometry",
        {"volume": True},
    )


async def _wait_until_ready(
    session,
    *,
    context: str = "SKraft",
    timeout: float = READY_TIMEOUT,
) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    last_state = None

    while loop.time() < deadline:
        state = await _get_state(session)
        last_state = state

        status = str(state.get("status") or "").lower()
        busy = bool(state.get("busy"))

        if not busy and "calcul en cours" not in status:
            return state

        await asyncio.sleep(POLL_INTERVAL_S)

    raise TimeoutError(
        f"{context} : SKraft n'est pas prêt après {timeout:.0f} s. "
        f"Dernier état : {last_state!r}"
    )


async def _send_input(
    session,
    item: dict,
    *,
    name: str,
    stage: str,
) -> None:
    """Envoie une entrée MCP et situe précisément l'étape en cas d'erreur."""
    print(f"[INPUT] {name} | {stage} | {item!r}")

    try:
        await _call_tool(session, "tool_input", {"inputs": [item]})
    except Exception as exc:
        raise RuntimeError(
            f"{name} : échec pendant l'étape « {stage} ». "
            f"Entrée={item!r}. Erreur={exc}"
        ) from exc


def _prism_parts(
    louver,
) -> Iterable[tuple[str, list[tuple[float, float]]]]:
    """
    Produit les profils des pièces sous forme de coordonnées (Y, Z), en cm.

    Les profils sont envoyés à SKraft avec X = 0. L'extrusion du prisme
    s'effectue ensuite sur l'axe X.
    """
    params = louver.params
    calc = louver.calc
    origin = params.origin

    # Profil local des lames dans le plan YZ.
    depth = calc.sloped_depth
    blade_profile_yz = [
        (0.0, 0.0),
        (0.0, calc.blade_bevel),
        (
            depth * calc.cos_a,
            calc.blade_bevel + depth * calc.sin_a,
        ),
        (
            depth * calc.cos_a,
            depth * calc.sin_a,
        ),
    ]

    # Profils locaux des traverses.
    rails = [
        ("traverse_basse", 0.0, 0, False),
        ("traverse_haute", calc.rail_bevel, 1, True),
    ]

    for name, reduction, index, rotate_x in rails:
        offset = calc.blade_bevel if params.integrated_blades else 0.0

        top_z = (
            -calc.blade_bevel
            + params.stile_height
            - reduction
            + offset
        )

        rail_profile_yz = [
            (0.0, 0.0),
            (params.stile_depth, 0.0),
            (
                params.stile_depth,
                top_z + params.stile_depth * calc.tan_a,
            ),
            (0.0, top_z),
        ]

        # Rotation de 180° autour de X :
        # dans le plan YZ, (Y, Z) devient (-Y, -Z).
        if rotate_x:
            rail_profile_yz = [
                (-y, -z)
                for y, z in rail_profile_yz
            ]

        z_offset = index * (
            params.max_height + 2 * params.stile_height
        )

        profile_yz_cm = [
            (
                origin.y + y,
                origin.z + z + z_offset,
            )
            for y, z in rail_profile_yz
        ]

        yield name, profile_yz_cm

    # Profils des lames.
    if params.integrated_blades:
        blade_indices = range(1, calc.num_blades - 1)
    else:
        blade_indices = range(calc.num_blades)

    start_z = params.stile_height - calc.blade_bevel

    for index in blade_indices:
        z_offset = start_z + index * calc.vertical_spacing

        profile_yz_cm = [
            (
                origin.y + y,
                origin.z + z + z_offset,
            )
            for y, z in blade_profile_yz
        ]

        yield f"lame_{index + 1:03d}", profile_yz_cm


def _profile_area_cm2(profile_yz_cm) -> float:
    """Calcule l'aire du profil YZ en cm² avec la formule du lacet."""
    if len(profile_yz_cm) < 3:
        return 0.0

    total = 0.0

    for i, (y1, z1) in enumerate(profile_yz_cm):
        y2, z2 = profile_yz_cm[(i + 1) % len(profile_yz_cm)]
        total += y1 * z2 - y2 * z1

    return abs(total) / 2.0


def _log_profile(
    name: str,
    profile_yz_cm,
    length_cm: float,
) -> None:
    """Affiche les coordonnées des sommets avant leur envoi à SKraft."""
    print(f"\n[PROFILE] {name}")
    print(
        f"  Longueur d'extrusion X : {length_cm:.6f} cm "
        f"({length_cm * CM_TO_MM:.3f} mm)"
    )

    if not profile_yz_cm:
        print("  [ERREUR] Aucun sommet dans le profil.")
        return

    for index, point in enumerate(profile_yz_cm):
        if len(point) != 2:
            print(f"  [ERREUR] Sommet P{index} invalide : {point!r}")
            continue

        y_cm = float(point[0])
        z_cm = float(point[1])

        print(
            f"  P{index}: "
            f"Y={y_cm:.6f} cm ({y_cm * CM_TO_MM:.3f} mm), "
            f"Z={z_cm:.6f} cm ({z_cm * CM_TO_MM:.3f} mm)"
        )

    if len(profile_yz_cm) < 3:
        print(
            f"  [ERREUR] Le profil contient seulement "
            f"{len(profile_yz_cm)} sommet(s)."
        )
        return

    ys = [float(point[0]) for point in profile_yz_cm]
    zs = [float(point[1]) for point in profile_yz_cm]
    area = _profile_area_cm2(profile_yz_cm)

    print(
        f"  Étendue Y : [{min(ys):.6f}, {max(ys):.6f}] cm "
        f"({(max(ys) - min(ys)) * CM_TO_MM:.3f} mm)"
    )
    print(
        f"  Étendue Z : [{min(zs):.6f}, {max(zs):.6f}] cm "
        f"({(max(zs) - min(zs)) * CM_TO_MM:.3f} mm)"
    )
    print(f"  Aire du profil : {area:.6f} cm²")

    if area <= 1e-9:
        print(
            "  [ERREUR] Aire presque nulle : profil possiblement dégénéré "
            "(sommets colinéaires ou répétés)."
        )


def _print_geometry_report(
    data: dict,
    parts_before: int,
    name: str,
    profile_yz_cm,
    length_cm: float,
) -> None:
    """Compare la pièce nouvellement créée aux dimensions calculées."""
    parts = data.get("parts", [])
    expected_count = parts_before + 1

    print(f"\n[GEOMETRY] {name}")
    print(
        f"  Nombre de pièces : avant={parts_before}, "
        f"après={len(parts)}, attendu={expected_count}"
    )

    if len(parts) != expected_count:
        print(
            f"  [ERREUR] Le nombre de pièces après export est inattendu. "
            f"Impossible d'identifier sûrement la nouvelle pièce."
        )
        print(
            "  Données reçues :\n"
            + json.dumps(data, indent=2, ensure_ascii=False)
        )
        return

    # Les pièces précédentes peuvent rester dans le modèle.
    # La pièce nouvellement ajoutée est à l'index parts_before.
    part = parts[parts_before]

    print(
        f"  Pièce inspectée : index={parts_before}, "
        f"part_id={part.get('part')}, "
        f"nom={part.get('name')!r}"
    )

    bounds = (part.get("bounds") or {}).get("world") or {}
    actual_min = bounds.get("min")
    actual_max = bounds.get("max")

    if len(profile_yz_cm) < 3:
        print("  [ERREUR] Impossible de calculer les attentes : profil incomplet.")
        return

    ys = [float(point[0]) for point in profile_yz_cm]
    zs = [float(point[1]) for point in profile_yz_cm]

    # Cette comparaison suppose que SKraft conserve le repère monde tel quel :
    # X démarre à 0, et les coordonnées Y/Z du profil sont des coordonnées monde.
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

    print(f"  Bornes monde réelles : min={actual_min}, max={actual_max}")
    print(f"  Bornes monde prévues : min={expected_min}, max={expected_max}")
    print(f"  Dimensions rapportées : {part.get('dims')}")
    print(f"  Volume rapporté : {part.get('volume')} mm³")

    if actual_min is None or actual_max is None:
        print("  [ERREUR] Bornes monde absentes de la réponse SKraft.")
    else:
        actual_size = [
            float(hi) - float(lo)
            for lo, hi in zip(actual_min, actual_max)
        ]
        expected_size = [
            hi - lo
            for lo, hi in zip(expected_min, expected_max)
        ]

        print(f"  Dimensions réelles depuis les bornes : {actual_size}")
        print(f"  Dimensions prévues : {expected_size}")

        for axis, label in enumerate(("X", "Y", "Z")):
            min_error = float(actual_min[axis]) - expected_min[axis]
            max_error = float(actual_max[axis]) - expected_max[axis]

            print(
                f"  Axe {label} : "
                f"écart min={min_error:+.6f} mm, "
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

        print(
            f"  Bornes conformes : "
            f"{'oui' if bounds_match else 'NON'}"
        )

    transform = part.get("transform") or {}

    print("  Repère de la pièce :")
    print(f"    Translation : {transform.get('translation')}")
    print(f"    Axe X local : {transform.get('x_axis')}")
    print(f"    Axe Y local : {transform.get('y_axis')}")
    print(f"    Axe Z local : {transform.get('z_axis')}")

    expected_volume_mm3 = (
        _profile_area_cm2(profile_yz_cm)
        * CM_TO_MM**2
        * length_cm
        * CM_TO_MM
    )

    actual_volume = part.get("volume")
    print(f"  Volume prévu : {expected_volume_mm3:.3f} mm³")

    if actual_volume is None:
        print("  [ERREUR] Volume absent de la réponse SKraft.")
    else:
        actual_volume = float(actual_volume)
        volume_error = actual_volume - expected_volume_mm3

        if expected_volume_mm3 > 0:
            relative_error = abs(volume_error) / expected_volume_mm3
        else:
            relative_error = float("inf")

        print(
            f"  Écart volume : {volume_error:+.3f} mm³ "
            f"({relative_error:.6%})"
        )
        print(
            f"  Volume cohérent : "
            f"{'oui' if relative_error <= VOLUME_RELATIVE_TOLERANCE else 'NON'}"
        )


def show_louver_profiles_2d(louver):
    """Affiche les profils locaux avec les coordonnées des sommets."""
    import matplotlib.pyplot as plt

    params = louver.params
    calc = louver.calc

    depth = calc.sloped_depth
    blade_profile = [
        (0.0, 0.0),
        (0.0, calc.blade_bevel),
        (
            depth * calc.cos_a,
            calc.blade_bevel + depth * calc.sin_a,
        ),
        (
            depth * calc.cos_a,
            depth * calc.sin_a,
        ),
    ]

    rail_profiles = []

    for name, reduction, rotate_x in [
        ("Traverse basse", 0.0, False),
        ("Traverse haute", calc.rail_bevel, True),
    ]:
        offset = calc.blade_bevel if params.integrated_blades else 0.0

        top_z = (
            -calc.blade_bevel
            + params.stile_height
            - reduction
            + offset
        )

        profile = [
            (0.0, 0.0),
            (params.stile_depth, 0.0),
            (
                params.stile_depth,
                top_z + params.stile_depth * calc.tan_a,
            ),
            (0.0, top_z),
        ]

        if rotate_x:
            profile = [
                (-y, -z)
                for y, z in profile
            ]

        rail_profiles.append((name, profile))

    fig, axes = plt.subplots(1, 2, figsize=(11, 5))

    def draw_profile(ax, profile, label, color):
        if not profile:
            return

        closed = profile + [profile[0]]
        ys = [point[0] for point in closed]
        zs = [point[1] for point in closed]

        ax.plot(ys, zs, marker="o", color=color, label=label)

        for i, (y, z) in enumerate(profile):
            ax.annotate(
                f"P{i} ({y:.3f}, {z:.3f})",
                (y, z),
                xytext=(6, 6),
                textcoords="offset points",
                fontsize=8,
            )

        ax.set_xlabel("Y local (cm)")
        ax.set_ylabel("Z local (cm)")
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(True)
        ax.legend()

    draw_profile(
        axes[0],
        blade_profile,
        "Profil lame",
        "#c9a66b",
    )
    axes[0].set_title("Lame — profil local")

    draw_profile(
        axes[1],
        rail_profiles[0][1],
        "Traverse basse",
        "#6b8e23",
    )
    draw_profile(
        axes[1],
        rail_profiles[1][1],
        "Traverse haute",
        "#8fbc8f",
    )
    axes[1].set_title("Traverses — profils locaux")

    fig.tight_layout()
    plt.show()


async def _create_prism(
    session,
    name: str,
    profile_cm: list[tuple[float, float]],
    length_cm: float,
) -> None:
    """Crée un prisme à partir d'un profil YZ en cm, extrudé sur X."""
    if len(profile_cm) < 3:
        raise ValueError(
            f"{name} : le profil doit avoir au moins 3 sommets."
        )

    _log_profile(name, profile_cm, length_cm)

    await _wait_until_ready(session, context=f"{name}, avant activation")

    # Active l'outil Prism.
    await _send_input(
        session,
        {"tool": "prism"},
        name=name,
        stage="activation de l'outil prism",
    )
    await _wait_until_ready(session, context=f"{name}, après activation prism")

    # Déverrouille puis sélectionne l'axe X.
    await _send_input(
        session,
        {"key": {"name": "down"}},
        name=name,
        stage="déverrouillage de l'axe",
    )
    await _send_input(
        session,
        {"key": {"name": PRISM_AXIS_KEY}},
        name=name,
        stage="sélection de l'axe X",
    )

    state = await _wait_until_ready(
        session,
        context=f"{name}, après sélection de l'axe",
    )
    actual_axis = state.get("axis_lock")

    print(
        f"[STATE] {name} : axis_lock={actual_axis!r}, "
        f"axe attendu={EXPECTED_AXIS}"
    )

    if actual_axis != EXPECTED_AXIS:
        raise RuntimeError(
            f"{name} : axis_lock reçu {actual_axis!r}, "
            f"axe X attendu ({EXPECTED_AXIS}). "
            f"État complet : {state!r}"
        )

    # Les sommets sont des coordonnées YZ ; X reste fixé à zéro.
    for index, (y_cm, z_cm) in enumerate(profile_cm):
        point_mm = [
            0.0,
            float(y_cm) * CM_TO_MM,
            float(z_cm) * CM_TO_MM,
        ]

        await _send_input(
            session,
            {"click": {"at": point_mm}},
            name=name,
            stage=f"envoi du sommet P{index}",
        )

    await _send_input(
        session,
        {"key": {"name": "enter"}},
        name=name,
        stage="validation du profil",
    )

    # Laisse SKraft enregistrer le profil avant de saisir la longueur.
    await asyncio.sleep(0.2)

    length_mm = float(length_cm) * CM_TO_MM
    print(
        f"[INPUT] {name} : longueur VCB "
        f"{length_cm:.6f} cm = {length_mm:.3f} mm"
    )

    await _send_input(
        session,
        {"vcb": str(length_mm)},
        name=name,
        stage="saisie de la longueur VCB",
    )

    state = await _wait_until_ready(
        session,
        context=f"{name}, après extrusion",
    )
    print(f"[STATE] {name} : état après extrusion = {state!r}")
    print(f"[DONE] {name} : export terminé")


async def _export_async(louver) -> None:
    params = louver.params
    parts = list(_prism_parts(louver))

    if not parts:
        raise ValueError("Aucune pièce à exporter.")

    print(f"[EXPORT] {len(parts)} pièce(s) à exporter.")
    print(f"[EXPORT] Longueur des pièces : {params.blade_length} cm.")

    server = StdioServerParameters(
        command=SKRAFT,
        args=SKRAFT_ARGS,
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("[MCP] Session initialisée.")

            for index, (name, profile_yz_cm) in enumerate(parts, start=1):
                print(f"\n[EXPORT] Pièce {index}/{len(parts)} : {name}")

                geometry_before = await _get_geometry(session)
                parts_before = len(geometry_before.get("parts", []))

                print(
                    f"[STATE] {name} : {parts_before} pièce(s) "
                    f"déjà présentes avant export."
                )

                await _create_prism(
                    session=session,
                    name=name,
                    profile_cm=profile_yz_cm,
                    length_cm=params.blade_length,
                )

                geometry_after = await _get_geometry(session)

                _print_geometry_report(
                    data=geometry_after,
                    parts_before=parts_before,
                    name=name,
                    profile_yz_cm=profile_yz_cm,
                    length_cm=params.blade_length,
                )


def export_skraft(louver, show_profiles: bool = True) -> None:
    """Connecte SKraft via MCP et exporte les pièces de la persienne."""
    if show_profiles:
        show_louver_profiles_2d(louver)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(_export_async(louver))
    else:
        raise RuntimeError(
            "export_skraft() ne peut pas être appelé depuis une boucle "
            "asyncio déjà active."
        )
