"""The one Phoenix location setting. No fallback: a default URL would hide a
missing setting behind requests to a server that is not ours."""

import os


def phoenix_endpoint() -> str:
    endpoint = (os.getenv("PHOENIX_COLLECTOR_ENDPOINT") or "").strip().strip('"').rstrip("/")
    if not endpoint:
        raise ValueError(
            "PHOENIX_COLLECTOR_ENDPOINT is not set. Point it at the self-hosted "
            "Phoenix server, e.g. http://127.0.0.1:6006"
        )
    return endpoint
