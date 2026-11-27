"""Client de l'espace client BRIVAL / Veolia (plateforme monespace)."""
from __future__ import annotations

import time

import aiohttp

from .const import BASE_URL, CLIENT_ID, POOL_ID

COGNITO_URL = f"https://cognito-idp.{POOL_ID.split('_')[0]}.amazonaws.com/"


class BrivalAuthError(Exception):
    """Identifiants refusés ou jeton invalide."""


class BrivalApi:
    """Connexion Cognito (USER_PASSWORD_AUTH) + appels JSON à l'API."""

    def __init__(self, hass, session, email: str, password: str) -> None:
        self.hass = hass
        self.session = session
        self.email = email
        self.password = password
        self._id_token = None
        self._access_token = None
        self._refresh_token = None
        self._expire = 0.0
        self._header_mode = None

    async def _initiate_auth(self, flow: str, params: dict) -> dict:
        async with self.session.post(
            COGNITO_URL,
            json={"AuthFlow": flow, "ClientId": CLIENT_ID, "AuthParameters": params},
            headers={
                "Content-Type": "application/x-amz-json-1.1",
                "X-Amz-Target": "AWSCognitoIdentityProviderService.InitiateAuth",
            },
        ) as resp:
            data = await resp.json(content_type=None)
            if resp.status != 200:
                raise BrivalAuthError(
                    f"{data.get('__type', resp.status)} : {data.get('message', '')}"
                )
        if "AuthenticationResult" not in data:
            raise BrivalAuthError(
                f"Étape supplémentaire demandée par BRIVAL : {data.get('ChallengeName')}"
            )
        return data["AuthenticationResult"]

    async def _tokens(self) -> None:
        if self._id_token and time.time() < self._expire:
            return
        result = None
        if self._refresh_token:
            try:
                result = await self._initiate_auth(
                    "REFRESH_TOKEN_AUTH", {"REFRESH_TOKEN": self._refresh_token}
                )
            except BrivalAuthError:
                result = None
        if result is None:
            result = await self._initiate_auth(
                "USER_PASSWORD_AUTH",
                {"USERNAME": self.email, "PASSWORD": self.password},
            )
        self._id_token = result["IdToken"]
        self._access_token = result["AccessToken"]
        self._refresh_token = result.get("RefreshToken", self._refresh_token)
        self._expire = time.time() + int(result.get("ExpiresIn", 3600)) - 300

    def _headers_candidates(self):
        modes = [
            ("id_bearer", f"Bearer {self._id_token}"),
            ("access_bearer", f"Bearer {self._access_token}"),
            ("id_raw", self._id_token),
            ("access_raw", self._access_token),
        ]
        if self._header_mode:
            modes.sort(key=lambda m: m[0] != self._header_mode)
        return modes

    async def get(self, path: str, params: dict | None = None):
        await self._tokens()
        last = None
        for mode, header in self._headers_candidates():
            async with self.session.get(
                BASE_URL + path,
                params=params,
                headers={"Authorization": header, "Accept": "application/json"},
            ) as resp:
                if resp.status in (401, 403):
                    last = resp.status
                    continue
                self._header_mode = mode
                if resp.status == 204:
                    return None
                resp.raise_for_status()
                return await resp.json(content_type=None)
        self._id_token = None
        raise BrivalAuthError(f"Accès refusé par l'API (HTTP {last})")

    async def sonde(self, path: str, params: dict) -> tuple[int, str]:
        """Appel brut (diagnostic) : renvoie le code HTTP et le début du corps."""
        await self._tokens()
        hdr = dict(self._headers_candidates())[self._header_mode or "id_bearer"]
        async with self.session.get(
            BASE_URL + path,
            params=params,
            headers={"Authorization": hdr, "Accept": "application/json"},
        ) as resp:
            return resp.status, (await resp.text())[:700]

    async def facturation(self, abonnement: str) -> dict:
        return await self.get(f"/abonnements/{abonnement}/facturation") or {}

    async def journalieres(self, abonnement, pds, debut, annee, mois) -> list:
        params = {
            "mois": str(mois),
            "annee": str(annee),
            "numero-pds": pds,
            "date-debut-abonnement": debut,
        }
        try:
            data = await self.get(
                f"/consommations/{abonnement}/journalieres", params
            )
        except aiohttp.ClientResponseError as err:
            # Mois sans relevé journalier (avant la télérelève) : on l'ignore.
            if 400 <= err.status < 500:
                return []
            raise
        return data if isinstance(data, list) else []
