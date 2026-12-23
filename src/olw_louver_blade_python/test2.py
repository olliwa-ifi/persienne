# test_two_blades.py
import asyncio
import json

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SKRAFT_PATH = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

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

EXTRUSION_LENGTH_CM = 20.0
SECOND_BLADE_Z_OFFSET_MM = 50.0

# 1.0 = taille d'origine. 0.1 = pièces 10 fois plus petites, pour tester
# la dégénérescence sans modifier le profil en cm.
SCALE = 1.0

# Cadre la caméra sur la lame avant de la dessiner (utile pour voir et sélectionner).
FRAME_CAMERA = True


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
    text = _text_of(await _call_tool(session, name, arguments))
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Réponse JSON invalide de {name} : {text}") from exc


async def _get_state(session) -> dict:
    return await _call_json(session, "tool_state", {})


async def _wait_until_ready(session, timeout: float = WAIT_TIMEOUT_S) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        state = await _get_state(session)
        status = str(state.get("status") or "").lower()
        if not state.get("busy") and "calcul en cours" not in status:
            return state
        await asyncio.sleep(POLL_INTERVAL_S)
    raise TimeoutError(f"SKraft calcule toujours après {timeout:.0f} s.")


async def _send_input(session, item: dict) -> None:
    await _call_tool(session, "tool_input", {"inputs": [item]})


async def _get_geometry(session) -> dict:
    return await _call_json(session, "model_geometry", {"volume": True})


def _part_key(part: dict) -> str:
    return json.dumps(part.get("path"), sort_keys=True)


def _length_mm() -> float:
    return EXTRUSION_LENGTH_CM * CM_TO_MM * SCALE


def _profile_points_mm(z_offset_mm: float = 0.0) -> list[list[float]]:
    """Sommets du profil en mm, à l'échelle SCALE, décalés en Z."""
    return [
        [0.0, y_cm * CM_TO_MM * SCALE, z_cm * CM_TO_MM * SCALE + z_offset_mm]
        for y_cm, z_cm in PROFILE_YZ_CM
    ]


def _expected_bounds_mm(z_offset_mm: float = 0.0):
    ys = [y for y, _ in PROFILE_YZ_CM]
    zs = [z for _, z in PROFILE_YZ_CM]
    lo = [0.0, min(ys) * CM_TO_MM * SCALE, min(zs) * CM_TO_MM * SCALE + z_offset_mm]
    hi = [_length_mm(), max(ys) * CM_TO_MM * SCALE, max(zs) * CM_TO_MM * SCALE + z_offset_mm]
    return lo, hi


def _profile_area_cm2(profile) -> float:
    total = 0.0
    for i, (y1, z1) in enumerate(profile):
        y2, z2 = profile[(i + 1) % len(profile)]
        total += y1 * z2 - y2 * z1
    return abs(total) / 2.0


def _expected_volume_mm3() -> float:
    return _profile_area_cm2(PROFILE_YZ_CM) * (CM_TO_MM * SCALE) ** 2 * _length_mm()


def _z_range_mm(z_offset_mm: float = 0.0):
    lo, hi = _expected_bounds_mm(z_offset_mm)
    return lo[2], hi[2]


async def _frame_camera(session, z_offset_mm: float) -> None:
    lo, hi = _expected_bounds_mm(z_offset_mm)
    target = [(a + b) / 2 for a, b in zip(lo, hi)]
    size = max(b - a for a, b in zip(lo, hi))
    distance = max(4.0 * size, 50.0)
    eye = [target[0] + distance, target[1] - distance, target[2] + distance / 2]
    await _call_tool(session, "view_camera", {"eye": eye, "target": target})


async def _create_prism(session, z_offset_mm: float = 0.0) -> None:
    if len(PROFILE_YZ_CM) != 4:
        raise ValueError("Le profil doit contenir exactement 4 sommets.")

    await _wait_until_ready(session)
    await _send_input(session, {"tool": "prism"})
    await _wait_until_ready(session)

    await _send_input(session, {"key": {"name": PRISM_AXIS_KEY}})
    state = await _wait_until_ready(session)
    if state.get("axis_lock") != EXPECTED_AXIS:
        raise RuntimeError(
            f"axis_lock incorrect : reçu {state.get('axis_lock')!r}, "
            f"attendu {EXPECTED_AXIS}."
        )

    if FRAME_CAMERA:
        await _frame_camera(session, z_offset_mm)

    # Points monde exacts : snap explicitement désactivé.
    for point_mm in _profile_points_mm(z_offset_mm):
        await _send_input(session, {"click": {"at": point_mm, "snap": False}})

    await _send_input(session, {"key": {"name": "enter"}})
    await asyncio.sleep(0.2)
    await _send_input(session, {"vcb": str(_length_mm())})
    await _wait_until_ready(session)


def _report_part(part: dict, label: str, z_offset_mm: float) -> bool:
    bounds = (part.get("bounds") or {}).get("world") or {}
    actual_min, actual_max = bounds.get("min"), bounds.get("max")
    expected_min, expected_max = _expected_bounds_mm(z_offset_mm)

    print(f"\n--- {label} (path {part.get('path')}) ---")
    print(f"Bornes réelles   : {actual_min} -> {actual_max}")
    print(f"Bornes attendues : {expected_min} -> {expected_max}")
    print(f"Dimensions API   : {part.get('dims')}")

    ok = True
    if actual_min is None or actual_max is None:
        print("Bornes absentes de la réponse : non vérifiées.")
        return False

    bounds_ok = all(
        abs(float(a) - float(e)) <= TOLERANCE_MM
        for av, ev in ((actual_min, expected_min), (actual_max, expected_max))
        for a, e in zip(av, ev)
    )
    print(f"Bornes conformes : {'oui' if bounds_ok else 'non'}")
    ok &= bounds_ok

    expected_volume = _expected_volume_mm3()
    actual_volume = part.get("volume")
    if actual_volume is None:
        print("Volume absent de la réponse : non vérifié.")
        ok = False
    else:
        volume_ok = abs(float(actual_volume) - expected_volume) <= max(
            TOLERANCE_MM, expected_volume * 1e-6
        )
        print(f"Volume réel {actual_volume} mm³, attendu {expected_volume:.3f} mm³")
        print(f"Volume cohérent : {'oui' if volume_ok else 'non'}")
        ok &= volume_ok

    return ok


async def run_test() -> None:
    server = StdioServerParameters(command=SKRAFT_PATH, args=SKRAFT_ARGS)

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            before = await _get_geometry(session)
            keys_before = {_part_key(p) for p in before.get("parts", [])}
            print(f"Pièces avant : {len(keys_before)}")
            print(f"SCALE = {SCALE} ; longueur d'extrusion = {_length_mm()} mm")

            z1_min, z1_max = _z_range_mm(0.0)
            z2_min, z2_max = _z_range_mm(SECOND_BLADE_Z_OFFSET_MM * SCALE)
            overlap = z2_min < z1_max
            if overlap:
                print(
                    f"AVERTISSEMENT : les lames se chevauchent en Z "
                    f"({z2_min:.3f} < {z1_max:.3f} mm)."
                )

            await _create_prism(session, z_offset_mm=0.0)
            await _create_prism(session, z_offset_mm=SECOND_BLADE_Z_OFFSET_MM * SCALE)

            after = await _get_geometry(session)
            new_parts = [p for p in after.get("parts", []) if _part_key(p) not in keys_before]
            expected_new = 2

            print(f"\nNouvelles pièces : {len(new_parts)} (attendu : {expected_new})")
            count_ok = len(new_parts) == expected_new
            if not count_ok:
                print("ERREUR : le nombre de nouvelles pièces n'est pas celui attendu.")

            if len(new_parts) >= 1:
                ok1 = _report_part(new_parts[0], "Lame 1", 0.0)
            else:
                ok1 = False
            if len(new_parts) >= 2:
                ok2 = _report_part(new_parts[1], "Lame 2", SECOND_BLADE_Z_OFFSET_MM * SCALE)
            else:
                ok2 = False

            print("\n=== Résultat ===")
            print(f"Compte de pièces : {'oui' if count_ok else 'non'}")
            print(f"Lame 1 : {'oui' if ok1 else 'non'}")
            print(f"Lame 2 : {'oui' if ok2 else 'non'}")
            if overlap:
                print("Les lames se chevauchent : le test ne valide pas la séparation des pièces.")


async def main() -> None:
    try:
        await run_test()
    except Exception as exc:
        print(f"\nÉchec du test MCP : {exc}")


if __name__ == "__main__":
    asyncio.run(main())
