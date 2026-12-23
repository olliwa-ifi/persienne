# test_two_blades.py
import asyncio
import json
import math

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Connexion SKraft
SKRAFT_PATH = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

# Paramètres
CM_TO_MM = 10.0
WAIT_TIMEOUT_S = 60.0
POLL_INTERVAL_S = 0.5
TOLERANCE_MM = 1e-3

PRISM_AXIS_KEY = "right"
EXPECTED_AXIS = 0  # X

# Profil quadrilatéral dans le plan YZ, en cm.
PROFILE_YZ_CM = [
    (0.0, 0.0),
    (0.0, 1.80),
    (3.50, 5.714),
    (3.50, 3.913),
]

# Longueur d'extrusion sur X, en cm.
EXTRUSION_LENGTH_CM = 20.0

# Décalage de la deuxième lame vers le haut, en mm.
SECOND_BLADE_Z_OFFSET_MM = 50.0


def _text_of(result) -> str:
    for item in result.content or []:
        if getattr(item, "type", None) == "text":
            return item.text
    raise RuntimeError(f"Réponse MCP sans texte : {result.content}")


async def _call_tool(session, name: str, arguments: dict):
    result = await session.call_tool(name, arguments)

    is_error = getattr(result, "is_error", getattr(result, "isError", False))
    if is_error:
        raise RuntimeError(f"Échec de {name} : {_text_of(result)}")

    return result


async def _call_json(session, name: str, arguments: dict) -> dict:
    result = await _call_tool(session, name, arguments)
    text = _text_of(result)

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Réponse JSON invalide de {name}: {text}"
        ) from exc


async def _get_state(session) -> dict:
    return await _call_json(session, "tool_state", {})


async def _wait_until_ready(
    session,
    timeout: float = WAIT_TIMEOUT_S,
) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    while loop.time() < deadline:
        state = await _get_state(session)
        status = str(state.get("status") or "").lower()
        busy = bool(state.get("busy"))

        if not busy and "calcul en cours" not in status:
            return state

        await asyncio.sleep(POLL_INTERVAL_S)

    raise TimeoutError(
        f"SKraft calcule toujours après {timeout:.0f} s."
    )


async def _send_input(session, item: dict) -> None:
    await _call_tool(session, "tool_input", {"inputs": [item]})


async def _get_geometry(session) -> dict:
    return await _call_json(
        session,
        "model_geometry",
        {"volume": True},
    )


def _profile_points_mm(z_offset_mm: float = 0.0) -> list[list[float]]:
    """Convertit le profil YZ de cm en mm, avec un décalage Z optionnel."""
    return [
        [
            0.0,
            y_cm * CM_TO_MM,
            z_cm * CM_TO_MM + z_offset_mm,
        ]
        for y_cm, z_cm in PROFILE_YZ_CM
    ]


def _expected_world_bounds_mm(z_offset_mm: float = 0.0):
    ys = [point[0] for point in PROFILE_YZ_CM]
    zs = [point[1] for point in PROFILE_YZ_CM]

    return (
        [
            0.0,
            min(ys) * CM_TO_MM,
            min(zs) * CM_TO_MM + z_offset_mm,
        ],
        [
            EXTRUSION_LENGTH_CM * CM_TO_MM,
            max(ys) * CM_TO_MM,
            max(zs) * CM_TO_MM + z_offset_mm,
        ],
    )


def _profile_area_cm2(profile) -> float:
    """Aire du polygone calculée avec la formule du lacet."""
    total = 0.0

    for i, (y1, z1) in enumerate(profile):
        y2, z2 = profile[(i + 1) % len(profile)]
        total += y1 * z2 - y2 * z1

    return abs(total) / 2.0


def _print_part_report(part: dict, index: int, z_offset_mm: float) -> None:
    bounds = (part.get("bounds") or {}).get("world") or {}
    actual_min = bounds.get("min")
    actual_max = bounds.get("max")

    expected_min, expected_max = _expected_world_bounds_mm(z_offset_mm)

    print(f"\n--- Lame {index} ---")
    print(f"Bornes monde réelles — min : {actual_min}")
    print(f"Bornes monde réelles — max : {actual_max}")
    print(f"Bornes monde attendues — min : {expected_min}")
    print(f"Bornes monde attendues — max : {expected_max}")
    print(f"Dimensions API : {part.get('dims')}")
    print(f"Volume réel : {part.get('volume')} mm³")

    if actual_min is not None and actual_max is not None:
        bounds_match = all(
            abs(float(actual) - float(expected)) <= TOLERANCE_MM
            for actual_vector, expected_vector in (
                (actual_min, expected_min),
                (actual_max, expected_max),
            )
            for actual, expected in zip(actual_vector, expected_vector)
        )

        print(
            "Bornes conformes aux bornes globales attendues : "
            f"{'oui' if bounds_match else 'non'}"
        )

    transform = part.get("transform") or {}
    x_axis = transform.get("x_axis")
    y_axis = transform.get("y_axis")
    z_axis = transform.get("z_axis")

    print("Repère local de la pièce :")
    print(f"  Translation : {transform.get('translation')}")
    print(f"  Axe X local : {x_axis}")
    print(f"  Axe Y local : {y_axis}")
    print(f"  Axe Z local : {z_axis}")

    # Dans ce relevé, X local correspond à l'extrusion.
    if x_axis is not None:
        extrusion_alignment = abs(float(x_axis[0]))
        print(
            "Alignement de X local avec X monde : "
            f"{extrusion_alignment:.6f}"
        )

    # Mesure la rotation du profil dans le plan YZ à partir de Y local.
    if y_axis is not None:
        profile_rotation_deg = math.degrees(
            math.atan2(float(y_axis[2]), float(y_axis[1]))
        )
        print(
            "Rotation du profil dans le plan YZ : "
            f"{profile_rotation_deg:.3f}°"
        )

    expected_volume_mm3 = (
        _profile_area_cm2(PROFILE_YZ_CM)
        * CM_TO_MM**2
        * EXTRUSION_LENGTH_CM
        * CM_TO_MM
    )
    actual_volume = part.get("volume")

    print(f"Volume attendu : {expected_volume_mm3:.3f} mm³")

    if actual_volume is not None:
        volume_ok = (
            abs(float(actual_volume) - expected_volume_mm3)
            <= max(TOLERANCE_MM, expected_volume_mm3 * 1e-6)
        )
        print(f"Volume cohérent : {'oui' if volume_ok else 'non'}")


async def _create_prism(
    session,
    z_offset_mm: float = 0.0,
) -> None:
    if len(PROFILE_YZ_CM) != 4:
        raise ValueError("Le profil doit contenir exactement 4 sommets.")

    await _wait_until_ready(session)

    # Active l'outil Prism.
    await _send_input(session, {"tool": "prism"})
    await _wait_until_ready(session)

    # Verrouille l'axe X. Pas de touche "down".
    await _send_input(
        session,
        {"key": {"name": PRISM_AXIS_KEY}},
    )

    state = await _wait_until_ready(session)
    actual_axis = state.get("axis_lock")

    if actual_axis != EXPECTED_AXIS:
        raise RuntimeError(
            f"axis_lock incorrect : reçu {actual_axis!r}, "
            f"attendu {EXPECTED_AXIS}."
        )

    # Envoie les quatre sommets du profil.
    # Pour la deuxième lame, chaque sommet est décalé de 50 mm en Z.
    for point_mm in _profile_points_mm(z_offset_mm):
        await _send_input(session, {"click": {"at": point_mm}})

    # Valide le profil et saisit la longueur d'extrusion.
    await _send_input(session, {"key": {"name": "enter"}})
    await asyncio.sleep(0.2)

    length_mm = EXTRUSION_LENGTH_CM * CM_TO_MM
    await _send_input(session, {"vcb": str(length_mm)})
    await _wait_until_ready(session)


async def run_test() -> None:
    server = StdioServerParameters(
        command=SKRAFT_PATH,
        args=SKRAFT_ARGS,
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            geometry_before = await _get_geometry(session)
            parts_before = len(geometry_before.get("parts", []))

            print(f"Pièces présentes avant le test : {parts_before}")
            print(f"Nombre de sommets par lame : {len(PROFILE_YZ_CM)}")
            print(
                "Décalage entre les lames : "
                f"{SECOND_BLADE_Z_OFFSET_MM} mm sur Z"
            )

            # Première lame, position d'origine.
            await _create_prism(session, z_offset_mm=0.0)

            # Deuxième lame, même profil décalé de 50 mm en Z.
            await _create_prism(
                session,
                z_offset_mm=SECOND_BLADE_Z_OFFSET_MM,
            )

            geometry_after = await _get_geometry(session)
            parts_after = geometry_after.get("parts", [])
            expected_count = parts_before + 2

            print("\nRéponse complète de model_geometry :")
            print(json.dumps(geometry_after, indent=2))

            print(
                f"\nPièces après le test : {len(parts_after)} "
                f"(attendu : {expected_count})"
            )

            if len(parts_after) != expected_count:
                print(
                    "ERREUR : le nombre de pièces n'est pas celui attendu. "
                    "Les rapports ci-dessous portent sur les deux dernières "
                    "pièces disponibles."
                )

            if len(parts_after) >= 2:
                _print_part_report(
                    parts_after[-2],
                    index=1,
                    z_offset_mm=0.0,
                )
                _print_part_report(
                    parts_after[-1],
                    index=2,
                    z_offset_mm=SECOND_BLADE_Z_OFFSET_MM,
                )


async def main() -> None:
    try:
        await run_test()
    except Exception as exc:
        print(f"\nÉchec du test MCP : {exc}")


if __name__ == "__main__":
    asyncio.run(main())
