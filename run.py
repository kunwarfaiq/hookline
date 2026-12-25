"""Start Hookline.

    python run.py               real geo providers
    python run.py --mock-geo    local stand-ins that can be switched off, see scripts/mock_geo.py
"""
import argparse
import os

import uvicorn

from app.config import Settings
from app.main import create_app
from scripts import mock_geo


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Hookline.")
    parser.add_argument("--mock-geo", action="store_true", help="use local geo providers with an off switch")
    options = parser.parse_args()

    if options.mock_geo:
        mock_geo.make_server().start_in_background()
        os.environ["GEO_PROVIDER_A_URL"] = f"http://127.0.0.1:{mock_geo.PORT}/a/{{ip}}"
        os.environ["GEO_PROVIDER_B_URL"] = f"http://127.0.0.1:{mock_geo.PORT}/b/{{ip}}"
        os.environ["GEO_LOCAL_TEST_IP"] = "8.8.8.8"

    settings = Settings.from_env()
    # uvicorn believes X-Forwarded-For from localhost by default, which would let a local proxy or
    # script pick its own IP and dodge the rate limit. We read that header ourselves, and only
    # when TRUST_PROXY_HEADERS is on.
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port, proxy_headers=False, server_header=False)


if __name__ == "__main__":
    main()
