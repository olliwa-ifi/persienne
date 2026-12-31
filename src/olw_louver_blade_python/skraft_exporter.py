"""Export de la persienne vers SKraft via MCP."""
import asyncio
import json
import traceback
from datetime import datetime
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from skraft_profiles import (
    CM_TO_MM,
    iter_prism_parts,
    show_louver_profiles_2d,
    signed_area,
)
from skraft_geometry_diagnostics import print_geometry_report


SKRAFT = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

READY_TIMEOUT = 60.0
POLL_INTERVAL_S = 0.5
INPUT_TIMEOUT_S = 120.0

JSON_LOG_FILE = Path("skraft_json.log")

PRISM_AXIS_KEY = "right"
EXPECTED_AXIS = 0
EXPECTED_VERTEX_COUNT = 4

FRAME_CAMERA = False


def _log_json(direction: str, name: str, payload) -> None:
    """Affiche et ajoute une entrée JSON au fichier de journal."""
    entry = {
        "time": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "direction": direction,
        "tool": name,
        "json": payload,
    }
    line = json.dumps(entry, ensure_ascii=False, indent=2, default=str)

    print(line, flush=True)
    with JSON_LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _text(result) -> str:
    for item in result.content or []:
        if getattr(item, "type", None) == "text":
            return item.text
    raise RuntimeError(f"Réponse MCP sans texte : {result.content}")


async def _call(session, name: str, arguments: dict):
    _log_json("request", name, arguments)

    try:
        with anyio.fail_after(INPUT_TIMEOUT_S):
            result = await session.call_tool(name, arguments)
    except Exception as exc:
        _log_json("error", name, {"error": repr(exc)})
        raise

    response = {
        "isError": getattr(
            result,
            "isError",
            getattr(result, "is_error", False),
        ),
        "content": [
            {
                "type": getattr(item, "type", None),
                "text": getattr(item, "text", None),
            }
            for item in (result.content or [])
        ],
    }
    _log_json("response", name, response)

    if response["isError"]:
        raise RuntimeError(f"Échec de l'outil {name} : {_text(result)}")

    return result


async def _call_json(session, name: str, arguments: dict) -> dict:
    text = _text(await _call(session, name, arguments))
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"JSON invalide de {name} : {text}") from exc


async def _wait_ready(session, context: str) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + READY_TIMEOUT

    while loop.time() < deadline:
        state = await _call_json(session, "tool_state", {})
        status = str(state.get("status") or "").lower()

        if not state.get("busy") and "calcul en cours" not in status:
            return state

        await asyncio.sleep(POLL_INTERVAL_S)

    raise TimeoutError(
        f"{context} : SKraft non prêt après {READY_TIMEOUT:.0f} s."
    )


async def _input(session, item: dict, name: str, stage: str) -> None:
    try:
        text = _text(
            await _call(
                session,
                "tool_input",
                {"inputs": [item]},
            )
        )
    except Exception as exc:
        raise RuntimeError(
            f"{name} : échec à l'étape « {stage} » "
            f"({item!r}) : {exc}"
        ) from exc

    try:
        reply = json.loads(text)
    except json.JSONDecodeError:
        return

    if isinstance(reply, dict) and reply.get("refused"):
        raise RuntimeError(
            f"{name} : entrée refusée à l'étape « {stage} » : "
            f"{reply.get('refused')}"
        )


def _check_profile(name: str, profile_cm) -> list[tuple[float, float]]:
    """Valide le profil avant tout envoi. Retourne les sommets (Y, Z) en cm."""
    if len(profile_cm) != EXPECTED_VERTEX_COUNT:
        raise ValueError(
            f"{name} : {len(profile_cm)} sommets, "
            f"{EXPECTED_VERTEX_COUNT} attendus."
        )

    pts = [(float(y), float(z)) for y, z in profile_cm]
    closed = pts[1:] + pts[:1]

    for i, (a, b) in enumerate(zip(pts, closed)):
        if a == b:
            raise ValueError(
                f"{name} : sommets P{i} et "
                f"P{(i + 1) % len(pts)} identiques."
            )

    area = signed_area(pts)
    if abs(area) <= 1e-9:
        raise ValueError(
            f"{name} : aire nulle, profil dégénéré ({area:.3f} cm²)."
        )

    return pts


async def _frame_camera(session, points_mm_list, name: str) -> None:
    """Cadre la caméra sur la pièce."""
    xs = [p[0] for p in points_mm_list]
    ys = [p[1] for p in points_mm_list]
    zs = [p[2] for p in points_mm_list]

    lo = [min(xs), min(ys), min(zs)]
    hi = [max(xs), max(ys), max(zs)]
    target = [(a + b) / 2 for a, b in zip(lo, hi)]

    size = max(b - a for a, b in zip(lo, hi))
    distance = max(4.0 * size, 50.0)
    eye = [
        target[0] + distance,
        target[1] - distance,
        target[2] + distance / 2,
    ]

    await _call(
        session,
        "view_camera",
        {"eye": eye, "target": target},
    )


async def _create_prism(
    session,
    name: str,
    profile_cm,
    length_cm: float,
    origin_x_cm: float,
) -> None:
    points = _check_profile(name, profile_cm)

    x_mm = origin_x_cm * CM_TO_MM
    points_mm = [
        [x_mm, y_cm * CM_TO_MM, z_cm * CM_TO_MM]
        for y_cm, z_cm in points
    ]

    await _wait_ready(session, f"{name}, avant activation")

    await _input(
        session,
        {"tool": "prism"},
        name,
        "activation de prism",
    )
    await _wait_ready(session, f"{name}, après activation")

    # Fixe le décalage de l'outil Prism à zéro avant de tracer.
    await _input(
        session,
        {
            "option": {
                "key": "offset",
                "value": {"length": 0},
            }
        },
        name,
        "réglage du décalage à zéro",
    )

    state = await _wait_ready(
        session,
        f"{name}, après réglage du décalage",
    )

    offset_option = next(
        (
            option
            for option in state.get("options", [])
            if option.get("key") == "offset"
        ),
        None,
    )

    if offset_option is None:
        raise RuntimeError(
            f"{name} : l'option 'offset' n'apparaît pas "
            "dans l'état de l'outil Prism."
        )

    offset_value = offset_option.get("value", {})
    offset_length = (
        offset_value.get("length")
        if isinstance(offset_value, dict)
        else None
    )

    if offset_length != 0:
        raise RuntimeError(
            f"{name} : le décalage n'est pas à zéro après réglage : "
            f"{offset_option!r}"
        )

    print(f"[OPTIONS] {name} : offset={offset_length}", flush=True)

    await _input(
        session,
        {"key": {"name": PRISM_AXIS_KEY}},
        name,
        "sélection de l'axe X",
    )
    state = await _wait_ready(session, f"{name}, après sélection de l'axe")

    if state.get("axis_lock") != EXPECTED_AXIS:
        raise RuntimeError(
            f"{name} : axis_lock={state.get('axis_lock')!r}, "
            f"attendu {EXPECTED_AXIS}."
        )

    if FRAME_CAMERA:
        await _frame_camera(session, points_mm, name)

    # Points monde exacts, sans accrochage.
    for index, point_mm in enumerate(points_mm):
        await _input(
            session,
            {"click": {"at": point_mm, "snap": False}},
            name,
            f"sommet P{index} {point_mm}",
        )

    await _input(
        session,
        {"key": {"name": "enter"}},
        name,
        "validation du profil",
    )
    await asyncio.sleep(0.2)

    await _input(
        session,
        {"vcb": str(length_cm * CM_TO_MM)},
        name,
        "longueur VCB",
    )

    await _wait_ready(session, f"{name}, après extrusion")


def _part_key(part: dict) -> str:
    return json.dumps(part.get("path"), sort_keys=True)


async def _export_async(louver) -> None:
    params = louver.params
    parts = list(iter_prism_parts(louver))

    if not parts:
        raise ValueError("Aucune pièce à exporter.")

    reports = []

    server = StdioServerParameters(
        command=SKRAFT,
        args=SKRAFT_ARGS,
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            for index, (name, profile_cm) in enumerate(parts, start=1):
                print(f"[EXPORT] {index}/{len(parts)} : {name}", flush=True)

                before = await _call_json(
                    session,
                    "model_geometry",
                    {"volume": True},
                )
                keys_before = {
                    _part_key(part)
                    for part in before.get("parts", [])
                }

                await _create_prism(
                    session,
                    name,
                    profile_cm,
                    params.blade_length,
                    params.origin.x,
                )

                after = await _call_json(
                    session,
                    "model_geometry",
                    {"volume": True},
                )
                new_parts = [
                    part
                    for part in after.get("parts", [])
                    if _part_key(part) not in keys_before
                ]

                if len(new_parts) != 1:
                    raise RuntimeError(
                        f"{name} : {len(new_parts)} nouvelle(s) pièce(s) "
                        f"détectée(s), 1 attendue "
                        f"({len(keys_before)} → "
                        f"{len(after.get('parts', []))}). "
                        "Vérifiez les sommets envoyés dans la console "
                        "et la page de guide de prism."
                    )

                reports.append(
                    (name, after, len(keys_before), profile_cm)
                )

    # Rapports après fermeture de la session.
    for name, data, parts_before, profile_cm in reports:
        print_geometry_report(
            data=data,
            parts_before=parts_before,
            name=name,
            profile_yz_cm=profile_cm,
            length_cm=params.blade_length,
        )


def export_skraft(louver, show_profiles: bool = True) -> None:
    """Exporte les pièces de la persienne vers SKraft."""
    if show_profiles:
        show_louver_profiles_2d(louver)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        pass
    else:
        raise RuntimeError(
            "export_skraft() ne peut pas être appelé "
            "depuis une boucle asyncio active."
        )

    try:
        asyncio.run(_export_async(louver))
    except Exception as exc:
        for sub in getattr(exc, "exceptions", [exc]):
            traceback.print_exception(sub)
        raise
