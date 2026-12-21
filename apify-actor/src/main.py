"""Apify Actor entry point: repair broken JSON from language models, one result per text."""

from __future__ import annotations

from apify import Actor

from .logic import process, read_options

EVENT = "text-repaired"
CHUNK = 50


async def main() -> None:
    async with Actor:
        try:
            texts, indent = read_options(await Actor.get_input())
        except ValueError as exc:
            await Actor.fail(status_message=str(exc))
            return

        done = repaired = failed = 0
        for start in range(0, len(texts), CHUNK):
            records = [process(i, t, indent) for i, t in enumerate(texts[start:start + CHUNK], start)]
            good = [r for r in records if r["ok"]]
            bad = [r for r in records if not r["ok"]]
            if bad:
                await Actor.push_data(bad)  # a text that could not be repaired is never charged
            limit_reached = False
            if good:
                charge = await Actor.push_data(good, charged_event_name=EVENT)
                limit_reached = charge.event_charge_limit_reached
            done += len(records)
            repaired += len(good)
            failed += len(bad)
            await Actor.set_status_message("Processed %d of %d texts" % (done, len(texts)))
            if limit_reached:
                await Actor.set_status_message(
                    "Stopped after %d of %d texts: the spending limit for this run was reached." % (done, len(texts)),
                    is_terminal=True,
                )
                return
        await Actor.set_status_message(
            "Done: %d repaired, %d could not be repaired." % (repaired, failed), is_terminal=True
        )
