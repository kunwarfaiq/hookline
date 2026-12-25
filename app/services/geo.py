"""Turns an IP address into a rough location. Tries provider A, then B, then goes without."""
import asyncio
import ipaddress
import logging
from collections.abc import Callable
from dataclasses import dataclass

import httpx

log = logging.getLogger("hookline.geo")
# httpx logs every URL it calls, and our URLs contain the visitor's IP address.
logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass(frozen=True)
class Location:
    country: str | None = None
    country_code: str | None = None
    city: str | None = None
    geo_provider: str | None = None


@dataclass(frozen=True)
class Provider:
    name: str
    url: str  # with {ip} in it
    read: Callable[[dict], dict]


def read_ip_api(answer: dict) -> dict:
    if answer.get("status") != "success":
        raise ValueError("lookup refused")
    return {"country": answer.get("country"), "country_code": answer.get("countryCode"), "city": answer.get("city")}


def read_ipapi_co(answer: dict) -> dict:
    if answer.get("error"):
        raise ValueError("lookup refused")
    return {"country": answer.get("country_name"), "country_code": answer.get("country_code"), "city": answer.get("city")}


class GeoLookup:
    def __init__(self, providers: list[Provider], timeout: float, local_test_ip: str = "", transport=None):
        self.providers = providers
        self.timeout = timeout
        self.local_test_ip = local_test_ip
        self.client = httpx.AsyncClient(transport=transport)

    async def locate(self, ip: str) -> Location:
        """Never raises. An empty Location means the submission is stored without geo data."""
        ip = self._lookup_ip(ip)
        if not ip:
            return Location()
        for provider in self.providers:
            try:
                # One limit for the whole call. httpx's own timeout restarts with every chunk, so a
                # provider that drips out its answer could hold the visitor far longer.
                async with asyncio.timeout(self.timeout):
                    response = await self.client.get(provider.url.format(ip=ip), timeout=None)
                response.raise_for_status()
                return self._location(provider, response.json())
            except Exception as error:  # whatever goes wrong here must not lose the submission
                log.warning("geo provider %s failed (%s), trying the next one", provider.name, type(error).__name__)
        log.warning("no geo provider answered, storing without a location")
        return Location()

    def _lookup_ip(self, ip: str) -> str:
        """Private addresses have no location. In development, look up a stand-in address instead."""
        try:
            if ipaddress.ip_address(ip).is_global:
                return ip
        except ValueError:
            pass
        return self.local_test_ip

    @staticmethod
    def _location(provider: Provider, answer: dict) -> Location:
        found = {k: v[:100] if isinstance(v, str) and v else None for k, v in provider.read(answer).items()}
        if not found["country"]:
            raise ValueError("no country in the answer")
        return Location(**found, geo_provider=provider.name)

    async def close(self) -> None:
        await self.client.aclose()
