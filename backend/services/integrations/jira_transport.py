"""HTTP transport that pins Jira connections to validated public addresses."""

import time
from typing import Iterable, Optional

import httpx
from httpcore import AnyIOBackend, ConnectError, ConnectTimeout


class _PinnedNetworkBackend(AnyIOBackend):
    """Connect only to addresses that already passed the SSRF guard."""

    def __init__(self, addresses: Iterable[str]):
        self._addresses = tuple(addresses)
        if not self._addresses:
            raise ValueError("At least one validated address is required")

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: Optional[float] = None,
        local_address: Optional[str] = None,
        socket_options=None,
    ):
        """Try each validated address without consulting DNS again.

        The overall budget is the connect timeout passed by httpcore, so a
        dual-stack host with one broken address cannot multiply the wait.
        """
        deadline = (
            time.monotonic() + timeout if timeout is not None else None
        )
        last_error: Optional[BaseException] = None
        for index, address in enumerate(self._addresses):
            remaining = (
                deadline - time.monotonic() if deadline is not None else None
            )
            if remaining is not None and remaining <= 0:
                break
            # Divide the remaining budget across the addresses left so one
            # black-holed family cannot consume the whole connect timeout.
            attempts_left = len(self._addresses) - index
            attempt_timeout = (
                remaining / attempts_left if remaining is not None else None
            )
            try:
                return await super().connect_tcp(
                    address,
                    port,
                    timeout=attempt_timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except (OSError, TimeoutError, ConnectError, ConnectTimeout) as exc:
                last_error = exc
        raise last_error or OSError("No validated Jira address is reachable")


class PinnedPublicTransport(httpx.AsyncHTTPTransport):
    """An httpx transport that cannot be redirected by a second DNS answer.

    The request origin and TLS SNI stay on the user-supplied hostname, while the
    TCP connection is made to an address that passed the public-address guard.
    """

    def __init__(self, *, addresses: Iterable[str], **kwargs):
        super().__init__(trust_env=False, **kwargs)
        # httpx does not expose the network backend as a constructor argument.
        # requirements.txt pins httpx<0.29; the wiring test catches changes.
        self._pool._network_backend = _PinnedNetworkBackend(addresses)
