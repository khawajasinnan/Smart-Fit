"""The admin panel's "Retrain now" on the services (22 Nov 2026): one background run at a time,
with --force (the job still promotes a model only if it is at least as good)."""

import asyncio

from fastapi.testclient import TestClient

from services.scoring import main as scoring
from shared import retrain_scheduler


def test_retrain_now_starts_one_forced_run_and_shows_it(monkeypatch):
    calls: list[tuple] = []
    release = asyncio.Event()

    async def fake_job(module, *args, **_):
        calls.append((module, args))
        await release.wait()
        return 0

    monkeypatch.setattr(retrain_scheduler, "run_job", fake_job)
    monkeypatch.setattr(scoring.settings, "auto_retrain_hours", 0)  # no scheduled run in the test
    monkeypatch.setattr(scoring, "_manual_retrain", retrain_scheduler.ManualRetrain("services.scoring.feedback_retrain"))
    with TestClient(scoring.app) as c:
        first = c.post("/ml/retrain")
        second = c.post("/ml/retrain")
        assert first.status_code == 202 and first.json() == {"started": True, "running": True}
        assert second.json() == {"started": False, "running": True}  # never two at once
        assert c.get("/ml/status").json()["retrain_running"] is True
        assert calls == [("services.scoring.feedback_retrain", ("--force",))]
        c.portal.call(release.set)
