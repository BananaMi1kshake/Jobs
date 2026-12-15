import asyncio
import json
from pathlib import Path

from connectors import ADAPTERS
from models import Employer, Session
from policy import eligible
from priority import priority
from verify import verify_locked
from writers import writer


async def activate(path):
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    with writer(Session):
        rows = await activate_locked(Session)
        Path(path).write_text(json.dumps(rows, default=str, indent=2))


async def activate_locked(session, transport=None, progress=None):
    with session() as db:
        ids = [
            e.id
            for e in sorted(db.query(Employer), key=lambda x: -priority(x)["score"])
            if not e.enabled
            and eligible(e)
            and e.business in ("video_games", "technology")
            and not (e.industries or "").lower().startswith("mixed")
            and e.source in ADAPTERS
            and e.source != "hh"
            and e.identifier
            and e.verification != "unavailable"
            and e.name != "d3t"
        ]
    return await verify_locked(
        session=session,
        transport=transport,
        targets=ids,
        progress=progress,
        activate=True,
    )


if __name__ == "__main__":
    asyncio.run(activate("reports/activation.json"))
