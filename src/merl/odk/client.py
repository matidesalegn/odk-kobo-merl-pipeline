"""A pyodk client that trusts only the local Central's own certificate."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import requests
from pyodk._utils.config import CentralConfig, Config
from pyodk._utils.session import Adapter
from pyodk.client import Client

from merl.config import ROOT, RUN

STATE = ROOT / "central" / ".state"
PROJECT_FILE = RUN / "central_project.json"


class PinnedAdapter(Adapter):
    """The certificate has no alternative name, so pin the certificate instead of the host name."""

    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, assert_hostname=False, **kwargs)


@dataclass
class Credentials:
    url: str
    user: str
    password: str


def credentials(path: Path = STATE / "credentials.env") -> Credentials:
    if not path.exists():
        raise SystemExit("No local Central credentials. Run: make central-up")
    env = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    return Credentials(env["ODK_CENTRAL_URL"], env["ODK_CENTRAL_USER"], env["ODK_CENTRAL_PASSWORD"])


def harden(session: requests.Session) -> requests.Session:
    session.trust_env = False
    session.verify = str(STATE / "cert.pem")
    session.mount("https://", PinnedAdapter(timeout=60))
    return session


def connect(project_id: int | None = None) -> Client:
    cred = credentials()
    config = Config(central=CentralConfig(cred.url, cred.user, cred.password, project_id))
    client = Client(config=config, project_id=project_id, cache_path=STATE / "pyodk_cache.toml")
    harden(client.session)
    return client.open()


def project() -> dict:
    if not PROJECT_FILE.exists():
        raise SystemExit("The Central project is not set up. Run: uv run merl central-setup")
    return json.loads(PROJECT_FILE.read_text())
