import httpx
import pytest

from benchmarks.runner.phase5a import InfrastructureBlocked, Slot
from benchmarks.runner.phase5a_checkpoint import Journal
from benchmarks.runner.phase5a_recovery import ClockGuard, drain_marker, serial_recovery


@pytest.mark.parametrize("wall, monotonic", [(3300, 3300), (3300, 1), (-120, 1)])
def test_clock_gap_detects_suspension_or_clock_disagreement(wall, monotonic):
    clock = ClockGuard(iter((0, wall)).__next__, iter((0, monotonic)).__next__)
    with pytest.raises(InfrastructureBlocked, match="unexpected_clock_gap"):
        clock.check()


def test_stale_marker_is_preserved(tmp_path):
    marker = tmp_path / "ollama.inflight"
    marker.touch()
    with pytest.raises(InfrastructureBlocked, match="persistent_dispatch_marker"):
        drain_marker(marker, iter((0, 16)).__next__)
    assert marker.exists()


def test_interrupted_receipt_resumes_without_posting_again(tmp_path, monkeypatch):
    monkeypatch.setattr("benchmarks.runner.phase5a_recovery.drain_marker", lambda: None)
    ticks = [0]
    counter = []
    request = (Slot(task="a", policy="F"), "/graphs/execute", {})

    def handle(req):
        counter.append(req.method)
        if req.method == "POST":
            ticks[0] += 100
            return httpx.Response(202, json={"graph_id": "original"})
        if req.url.path.endswith("/events"):
            return httpx.Response(200, text="")
        return httpx.Response(200, json={"status": "abstained"})

    journal = Journal(tmp_path / "outcomes.sqlite", "test")
    try:
        with httpx.Client(transport=httpx.MockTransport(handle)) as api:
            for expect_failure in (True, False):
                clock = ClockGuard(lambda: ticks[0], lambda: ticks[0])
                if expect_failure:
                    with pytest.raises(
                        InfrastructureBlocked, match="unexpected_clock_gap"
                    ):
                        serial_recovery(
                            api, journal, [request], "test", lambda: None, clock
                        )
                    assert journal.receipt("F/a") == (202, "original")
                    assert journal.pending().keys() == {"F/a"}
                else:
                    serial_recovery(
                        api, journal, [request], "test", lambda: None, clock
                    )
        assert counter.count("POST") == 1
        outcome = journal.outcomes()["F/a"]
        assert outcome["status"] == "abstained"
        assert "observed_wall_ms" not in outcome
    finally:
        journal.close()


def test_terminal_infrastructure_failure_stops_remaining_slots(tmp_path, monkeypatch):
    monkeypatch.setattr("benchmarks.runner.phase5a_recovery.drain_marker", lambda: None)
    requests = [(Slot(task=task, policy="F"), "/graphs/execute", {}) for task in "ab"]

    def reject(_):
        return httpx.Response(422, json={"error": "graph_route_infeasible"})

    journal = Journal(tmp_path / "outcomes.sqlite", "test")
    try:
        with (
            httpx.Client(transport=httpx.MockTransport(reject)) as api,
            pytest.raises(InfrastructureBlocked, match="terminal_outcome"),
        ):
            serial_recovery(api, journal, requests, "test", lambda: None, ClockGuard())
        assert set(journal.outcomes()) == {"F/a"}
        assert journal.outcomes()["F/a"]["status"] == "pre_dispatch_rejection"
        assert not journal.pending()
    finally:
        journal.close()
