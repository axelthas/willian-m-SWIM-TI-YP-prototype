"""
Copyright 2019 EUROCONTROL
==========================================

Redistribution and use in source and binary forms, with or without modification, are permitted provided that the
following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this list of conditions and the following
   disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following
   disclaimer in the documentation and/or other materials provided with the distribution.
3. Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products
   derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES,
INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE
USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

==========================================

Editorial note: this license is an instance of the BSD license template as provided by the Open Source Initiative:
http://opensource.org/licenses/BSD-3-Clause

Details on EUROCONTROL: http://www.eurocontrol.int
"""
import logging
import time

import requests
from requests.auth import AuthBase

__author__ = "EUROCONTROL (SWIM)"

_logger = logging.getLogger(__name__)


class TokenManager:
    """
    Handles the OpenSky Network OAuth2 `client_credentials` flow.

    Since 2026-03-18 the OpenSky REST API only accepts OAuth2 bearer tokens (basic auth was removed).
    A token is fetched from the token endpoint and cached until shortly before it expires (tokens live
    for ~30 minutes), so a single long-running publisher keeps re-using it and only refreshes when
    needed.
    """

    def __init__(self, token_url: str, client_id: str, client_secret: str, refresh_margin_sec: int = 30):
        """
        :param token_url: the OpenSky OpenID-Connect token endpoint
        :param client_id: API client id created in the OpenSky account
        :param client_secret: API client secret created in the OpenSky account
        :param refresh_margin_sec: how many seconds before expiry to proactively refresh the token
        """
        self._token_url = token_url
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_margin_sec = refresh_margin_sec

        self._token = None
        self._expires_at = 0.0

    def token(self) -> str:
        """
        Returns a valid access token, refreshing it if it is missing or about to expire.
        """
        if self._token is None or time.time() >= self._expires_at - self._refresh_margin_sec:
            self._refresh()

        return self._token

    def _refresh(self) -> None:
        response = requests.post(
            self._token_url,
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            },
            timeout=30,
        )
        response.raise_for_status()

        payload = response.json()
        self._token = payload["access_token"]
        # default to the documented ~30 minutes if the server omits expires_in
        self._expires_at = time.time() + payload.get("expires_in", 1800)

        _logger.info("Obtained new OpenSky access token (expires in %ss)", payload.get("expires_in", 1800))


class BearerAuth(AuthBase):
    """
    A `requests` auth handler that injects a fresh `Authorization: Bearer <token>` header on every
    request, pulling the current token from a :class:`TokenManager`.

    This is attached to the OpenSky client's underlying ``requests.Session`` so authentication is added
    without modifying (forking) the pinned ``opensky-network-client`` dependency.
    """

    def __init__(self, token_manager: TokenManager):
        self._token_manager = token_manager

    def __call__(self, request):
        request.headers["Authorization"] = f"Bearer {self._token_manager.token()}"
        return request
