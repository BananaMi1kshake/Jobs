"""HeadHunter search produces a local review file only, never closure evidence."""

import argparse
import asyncio
import json
from pathlib import Path

import httpx

from connectors import Feed
from sources import hh_search


async def run(args):
    async with httpx.AsyncClient(timeout=25) as client:
        feed = Feed(client, asyncio.Lock())
        feed.kind = "hh"
        jobs = await hh_search(
            feed,
            text=args.query,
            employer=args.employer,
            areas=args.area,
            remote=args.remote,
        )
        Path(args.output).write_text(
            json.dumps(
                [j.model_dump(mode="json") for j in jobs], ensure_ascii=False, indent=2
            )
        )
        print(len(jobs), "review leads")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--query", default="gamedev OR геймдев OR разработка игр")
    p.add_argument("--area", action="append", default=[])
    p.add_argument("--remote", action="store_true")
    p.add_argument("--employer")
    p.add_argument("--output", default="hh-results.json")
    asyncio.run(run(p.parse_args()))
