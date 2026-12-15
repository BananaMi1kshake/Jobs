import asyncio
import json
from pathlib import Path

import httpx

from connectors import ADAPTERS, Feed
from health import Breaker
from models import Employer, Session, SourceCheck
from policy import eligible
from priority import priority
from verify import check


async def activate(path):
    Path(path).parent.mkdir(exist_ok=True, parents=True)
    breaker = Breaker()
    rows = []
    with Session() as db:
        ids = [
            e.id
            for e in sorted(db.query(Employer), key=lambda x: -priority(x)["score"])
            if not e.enabled
            and eligible(e)
            and e.source in ADAPTERS
            and e.source != "hh"
            and e.identifier
            and e.verification != "unavailable"
            and e.name != "d3t"
        ]
    async with httpx.AsyncClient(timeout=20) as client:
        for eid in ids:
            with Session.begin() as db:
                e = db.get(Employer, eid)
                row = await check(e, Feed(client, asyncio.Lock(), breaker), True)
                rows.append(row)
                db.add(
                    SourceCheck(
                        employer_id=eid,
                        details=json.loads(json.dumps(row, default=str)),
                    )
                )
                print(e.name, row["outcome"], row["count"], flush=True)
            Path(path).write_text(json.dumps(rows, default=str, indent=2))


if __name__ == "__main__":
    asyncio.run(activate("reports/activation.json"))
