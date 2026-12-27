from __future__ import annotations

try:
    from mangum import Mangum
except ImportError as exc:
    raise RuntimeError(
        "Install optional AWS dependencies with `pip install isfitness-api[aws]`"
    ) from exc

from isfitness.main import app

handler = Mangum(app, lifespan="off")
