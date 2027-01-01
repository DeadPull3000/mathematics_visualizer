"""Run the API server with ``python -m mde`` (or the ``mde-server`` script).

Host, port, reload and log level come from the settings in ``mde.config``.
"""

import uvicorn

from mde.config import settings


def main() -> None:
    uvicorn.run(
        "mde.app:app",
        host=settings.host,
        port=settings.port,
        reload=settings.reload,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
