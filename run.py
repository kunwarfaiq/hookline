"""Start Hookline: python run.py"""
import uvicorn

from app.config import Settings
from app.main import create_app


def main() -> None:
    settings = Settings.from_env()
    # uvicorn believes X-Forwarded-For from localhost by default, which would let a local proxy or
    # script pick its own IP and dodge the rate limit. We read that header ourselves, and only
    # when TRUST_PROXY_HEADERS is on.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, proxy_headers=False, server_header=False)


if __name__ == "__main__":
    main()
