"""Start Hookline on port 8000 and a pretend customer website on port 5500.

    python run.py               real geo providers
    python run.py --mock-geo    local stand-ins that can be switched off, see scripts/mock_geo.py
    python run.py --fail-email  every notification email breaks, submissions must not
    python run.py --api-only    only the API and dashboard, for a real server
"""
import argparse
import copy
import os

import uvicorn

from app.config import Settings
from app.main import create_app
from scripts import customer_site, mock_geo


def main() -> None:
    parser = argparse.ArgumentParser(description="Start Hookline.")
    parser.add_argument("--mock-geo", action="store_true", help="use local geo providers with an off switch")
    parser.add_argument("--fail-email", action="store_true", help="make every notification email fail")
    parser.add_argument("--api-only", action="store_true", help="do not start the pretend customer website")
    options = parser.parse_args()

    if options.mock_geo:
        mock_geo.make_server().start_in_background()
        os.environ["GEO_PROVIDER_A_URL"] = f"http://127.0.0.1:{mock_geo.PORT}/a/{{ip}}"
        os.environ["GEO_PROVIDER_B_URL"] = f"http://127.0.0.1:{mock_geo.PORT}/b/{{ip}}"
        os.environ["GEO_LOCAL_TEST_IP"] = "8.8.8.8"

    if options.fail_email:
        os.environ["EMAIL_MODE"] = "fail"

    settings = Settings.from_env()
    app = create_app(settings)
    if not options.api_only:
        customer_site.make_server().start_in_background()
        print(
            f"\n  API            http://localhost:{settings.port}/docs"
            f"\n  Dashboard      http://localhost:{settings.port}/dashboard"
            f"\n  Customer site  http://localhost:{customer_site.PORT}\n",
            flush=True,
        )

    # The standard access log starts with the visitor's IP address. Ours leaves it out.
    log_config = copy.deepcopy(uvicorn.config.LOGGING_CONFIG)
    log_config["formatters"]["access"]["fmt"] = '%(levelprefix)s "%(request_line)s" %(status_code)s'
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_config=log_config,
        # The rate limits live in memory, so there must be exactly one process. Without this line
        # uvicorn follows a WEB_CONCURRENCY variable, which some hosts set.
        workers=1,
        # uvicorn believes X-Forwarded-For from localhost by default, which would let a script pick
        # its own IP and dodge the rate limit. We read headers ourselves, see CLIENT_IP_HEADER.
        proxy_headers=False,
        server_header=False,
    )
    app.state.db.close()


if __name__ == "__main__":
    main()
