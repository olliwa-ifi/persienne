import asyncio
import json
import os
import subprocess

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SKRAFT = r"C:\Program Files\Skraft\skraft.exe"
SKRAFT_ARGS = ["--mcp", "--remote"]

REQUEST_TIMEOUT_S = 30
READY_TIMEOUT_S = 120
POLL_INTERVAL_S = 0.5

NO_RUNNING_ERROR = "no running Skraft"
NO_DOCUMENT_ERROR = "no document open"


def get_text(result):
    for item in result.content or []:
        if getattr(item, "type", None) == "text":
            return item.text
    raise RuntimeError(f"MCP response had no text: {result.content}")


async def call_tool(session, name, arguments):
    try:
        result = await asyncio.wait_for(
            session.call_tool(name, arguments),
            timeout=REQUEST_TIMEOUT_S,
        )
    except asyncio.TimeoutError as exc:
        raise TimeoutError(
            f"MCP call {name!r} exceeded {REQUEST_TIMEOUT_S} seconds."
        ) from exc

    if getattr(result, "isError", getattr(result, "is_error", False)):
        raise RuntimeError(f"{name} failed: {get_text(result)}")

    return result


async def call_json(session, name, arguments):
    text = get_text(await call_tool(session, name, arguments))
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON from {name}: {text}") from exc


async def wait_ready(session, retry_if_not_running=False):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + READY_TIMEOUT_S

    while loop.time() < deadline:
        try:
            state = await call_json(session, "tool_state", {})
        except RuntimeError as exc:
            error_text = str(exc).lower()

            if NO_DOCUMENT_ERROR in error_text:
                # SKraft is responding; a document will be created below.
                return {"status": "no document open"}

            if retry_if_not_running and NO_RUNNING_ERROR.lower() in error_text:
                await asyncio.sleep(POLL_INTERVAL_S)
                continue

            raise

        status = str(state.get("status") or "").lower()
        if not state.get("busy") and "calcul en cours" not in status:
            return state

        await asyncio.sleep(POLL_INTERVAL_S)

    raise TimeoutError(f"SKraft was not ready after {READY_TIMEOUT_S} seconds.")


def launch_skraft():
    env = os.environ.copy()
    env["SKRAFT_CONTROL"] = "1"
    return subprocess.Popen([SKRAFT], env=env)


async def main():
    server = StdioServerParameters(
        command=SKRAFT,
        args=SKRAFT_ARGS,
    )

    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools_result = await session.list_tools()
            print("Available tools:")
            for tool in tools_result.tools:
                schema = json.dumps(
                    tool.input_schema,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
                print(f"- {tool.name}: {schema}")

            try:
                await wait_ready(session)
            except RuntimeError as exc:
                if NO_RUNNING_ERROR.lower() not in str(exc).lower():
                    raise

                print("SKraft is not running; launching it…")
                process = launch_skraft()

                # Keep a reference to the launched process.
                _ = process

                await wait_ready(session, retry_if_not_running=True)

            # Create and show a new document for this modeling run.
            await call_tool(session, "app_docs", {"action": "new"})
            await wait_ready(session)

            # Draw a 600 x 400 x 18 mm cuboid.
            await call_tool(
                session,
                "tool_input",
                {
                    "inputs": [
                        {"tool": "cuboid"},
                        {"click": {"at": [0, 0, 0]}},
                        {"click": {"at": [600, 400, 0]}},
                        {"vcb": "18"},
                        {"tool": "select"},
                    ]
                },
            )

            await wait_ready(session)

            geometry = await call_json(
                session,
                "model_geometry",
                {"volume": False},
            )
            print(
                json.dumps(
                    geometry,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )


if __name__ == "__main__":
    asyncio.run(main())
