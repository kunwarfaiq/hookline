"""Token-bucket rate limiting, kept in memory."""
import ipaddress
import math
import threading
import time
from collections import OrderedDict

from ..errors import RateLimited


class RateLimiter:
    """Each key may do `burst` actions at once, and earns `per_second` new ones as time passes.

    A bucket suits forms better than "N per minute": after a flood stops, the same visitor is
    welcome again within seconds instead of being shut out until the next full minute.
    """

    def __init__(self, burst: int, per_second: float, clock=time.monotonic, max_keys: int = 50_000):
        self.burst = burst
        self.per_second = per_second
        self.clock = clock
        self.max_keys = max_keys
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()  # key -> (tokens, time)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        """Use up one action, or raise RateLimited."""
        with self._lock:
            now = self.clock()
            tokens, since = self._buckets.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - since) * self.per_second)
            allowed = tokens >= 1
            self._buckets[key] = (tokens - 1 if allowed else tokens, now)
            self._buckets.move_to_end(key)
            # Forget the quietest keys, so an attacker with many addresses cannot fill our memory.
            if len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
        if not allowed:
            raise RateLimited(math.ceil((1 - tokens) / self.per_second))


def ip_key(ip: str) -> str:
    """The part of an address one visitor controls. An IPv6 user usually owns a whole /64."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return ip
