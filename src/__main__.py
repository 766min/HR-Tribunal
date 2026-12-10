import asyncio
import logging
import os
import sys

import uvicorn


def loop_factory():
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()


if __name__ == "__main__":
    if "salary" in sys.argv:
        from src.mcp.servers.salary import salary_server

        server = salary_server("--sse" not in sys.argv)
        server.settings.port = int(os.getenv("HR_SALARY_PORT", "8191"))
        server.settings.host = "127.0.0.1"
        server.run(transport="streamable-http")
    else:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
        config = uvicorn.Config(
            "src.bootstrap:create_app", factory=True, host=os.getenv("HR_HOST", "127.0.0.1"),
            port=int(os.getenv("HR_PORT", "8190")), loop="none",
        )
        asyncio.run(uvicorn.Server(config).serve(), loop_factory=loop_factory)
