# test_single_blade.py
import asyncio
import json
import math

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


# Connexion SKraft
SKRAFT_PATH = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

# Paramètres du test
CM_TO_MM = 10.0
WAIT_TIMEOUT_S = 60.0
POLL_INTERVAL_S = 0.5
TOLERANCE_MM = 1e-3

PRISM_AXIS_KEY = "right"
EXPECTED_AXIS = 0  # X

# Profil quadrilatéral dans le plan YZ, en cm.
PROFILE_YZ_CM = [
    (0.0, 0.0),
    (0.0, 18.0),
    (35.0, 57.14),
    (35.0, 39.13),
]

# Longueur d'extrusion sur X, en cm.
EXTRUSION_LENGTH_CM = 200.0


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
        raise RuntimeError(f"Réponse JSON invalide de {name}: {text}") from exc


async def _get_state(session) -> dict:
    return await _call_json(session, "tool_state", {})


async def _wait_until_ready(session, timeout: float = WAIT_TIMEOUT_S) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout

    while loop.time() < deadline:
        state = await _get_state(session)
        status = str(state.get("status") or "").lower()
        busy = bool(state.get("busy"))

        if not busy and "calcul en cours" not in status:
            return state

        await asyncio.sleep(POLL_INTERVAL_S)

    raise TimeoutError(f"SKraft calcule toujours après {timeout:.0f} s.")


async def _send_input(session, item: dict) -> None:
    await _call_tool(session, "tool_input", {"inputs": [item]})


async def _get_geometry(session) -> dict:
    return await _call_json(session, "model_geometry", {"volume": True})


def _expected_world_bounds_mm():
    ys = [point[0] for point in PROFILE_YZ_CM]
    zs = [point[1] for point in PROFILE_YZ_CM]

    return (
        [0.0, min(ys) * CM_TO_MM, min(zs) * CM_TO_MM],
        [
            EXTRUSION_LENGTH_CM * CM_TO_MM,
            max(ys) * CM_TO_MM,
            max(zs) * CM_TO_MM,
        ],
    )


def _profile_area_cm2(profile) -> float:
    """Aire du polygone avec la formule du lacet."""
    total = 0.0
    for i, (y1, z1) in enumerate(profile):
        y2, z2 = profile[(i + 1) % len(profile)]
        total += y1 * z2 - y2 * z1
    return abs(total) / 2.0


def _print_geometry_report(data: dict, parts_before: int) -> None:
    parts = data.get("parts", [])
    expected_count = parts_before + 1

    print("\nRéponse complète de model_geometry :")
    print(json.dumps(data, indent=2))

    if len(parts) != expected_count:
        print(
            f"\nERREUR : {len(parts)} pièce(s) trouvée(s), "
            f"{expected_count} attendue(s)."
        )
        return

    part = parts[-1]
    bounds = (part.get("bounds") or {}).get("world") or {}
    actual_min = bounds.get("min")
    actual_max = bounds.get("max")

    expected_min, expected_max = _expected_world_bounds_mm()

    print("\nVérification des dimensions (mm) :")
    print(f"  Min réel      : {actual_min}")
    print(f"  Min attendu   : {expected_min}")
    print(f"  Max réel      : {actual_max}")
    print(f"  Max attendu   : {expected_max}")
    print(f"  Dimensions API: {part.get('dims')}")
    print(f"  Volume réel   : {part.get('volume')} mm³")

    if actual_min and actual_max:
        actual_size = [
            float(hi) - float(lo)
            for lo, hi in zip(actual_min, actual_max)
        ]
        print(f"  Encombrement monde : {actual_size} mm")

        bounds_match = all(
            abs(float(actual) - float(expected)) <= TOLERANCE_MM
            for actual_vector, expected_vector in (
                (actual_min, expected_min),
                (actual_max, expected_max),
            )
            for actual, expected in zip(actual_vector, expected_vector)
        )

        if bounds_match:
            print("  Résultat : bornes monde conformes.")
        else:
            print("  ALERTE : bornes monde différentes des bornes attendues.")

    # Examine l'orientation du repère local dans le monde.
    transform = part.get("transform") or {}
    x_axis = transform.get("x_axis")
    y_axis = transform.get("y_axis")
    z_axis = transform.get("z_axis")
    translation = transform.get("translation")

    print("\nRepère local de la pièce :")
    print(f"  Translation : {translation}")
    print(f"  Axe X local : {x_axis}")
    print(f"  Axe Y local : {y_axis}")
    print(f"  Axe Z local : {z_axis}")

    if x_axis and y_axis and z_axis:
        # L'extrusion attendue sur X devrait correspondre à l'axe Z local,
        # puisque le rapport montre que SKraft représente le prisme ainsi.
        extrusion_alignment = abs(float(z_axis[0]))
        print(
            "  Alignement de l'axe Z local avec X monde : "
            f"{extrusion_alignment:.6f}"
        )

        # Rotation du plan du profil autour de X, d'après l'axe X local.
        angle_deg = math.degrees(
            math.atan2(float(x_axis[2]), float(x_axis[1]))
        )
        print(
            "  Rotation du profil dans le plan YZ : "
            f"{angle_deg:.3f}°"
        )

        profile_aligned = (
            abs(float(x_axis[1]) - 1.0) <= TOLERANCE_MM
            and abs(float(x_axis[2])) <= TOLERANCE_MM
            and abs(float(y_axis[1])) <= TOLERANCE_MM
            and abs(float(y_axis[2]) - 1.0) <= TOLERANCE_MM
        )

        if profile_aligned:
            print("  Orientation du profil : alignée sur les axes YZ.")
        else:
            print(
                "  ALERTE : le plan du profil est tourné par rapport "
                "au repère monde YZ."
            )

    # Vérifie aussi que le volume est cohérent avec le profil et l'extrusion.
    expected_volume_mm3 = (
        _profile_area_cm2(PROFILE_YZ_CM)
        * CM_TO_MM**2
        * EXTRUSION_LENGTH_CM
        * CM_TO_MM
    )
    actual_volume = part.get("volume")

    print(f"\nVolume attendu : {expected_volume_mm3:.3f} mm³")
    if actual_volume is not None:
        volume_ok = (
            abs(float(actual_volume) - expected_volume_mm3)
            <= max(TOLERANCE_MM, expected_volume_mm3 * 1e-6)
        )
        print(f"Volume cohérent : {'oui' if volume_ok else 'non'}")


async def _create_prism(session) -> None:
    if len(PROFILE_YZ_CM) != 4:
        raise ValueError("Le profil doit contenir exactement 4 sommets.")

    await _wait_until_ready(session)

    # Active l'outil Prism.
    await _send_input(session, {"tool": "prism"})
    await _wait_until_ready(session)

    # Déverrouille puis verrouille l'axe X.
    await _send_input(session, {"key": {"name": "down"}})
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

    # Envoie les quatre sommets dans le plan YZ.
    for y_cm, z_cm in PROFILE_YZ_CM:
        point_mm = [
            0.0,
            y_cm * CM_TO_MM,
            z_cm * CM_TO_MM,
        ]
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
            print(f"Nombre de sommets envoyés : {len(PROFILE_YZ_CM)}")

            await _create_prism(session)

            geometry_after = await _get_geometry(session)
            _print_geometry_report(geometry_after, parts_before)


async def main() -> None:
    try:
        await run_test()
    except Exception as exc:
        print(f"\nÉchec du test MCP : {exc}")


if __name__ == "__main__":
    asyncio.run(main())
