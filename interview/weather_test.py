from typing import Any

import pytest

from . import weather

SNAPSHOT = {"type": "control", "command": "snapshot"}
RESET = {"type": "control", "command": "reset"}


def sample(station: str, timestamp: int, temperature: float) -> dict[str, Any]:
    return {
        "type": "sample",
        "stationName": station,
        "timestamp": timestamp,
        "temperature": temperature,
    }


def run(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return list(weather.process_events(events))


def test_samples_alone_produce_no_output() -> None:
    assert not run([sample("Foster", 1, 37.1), sample("Foster", 2, 32.5)])


def test_snapshot_reports_high_and_low_per_station() -> None:
    assert run([
        sample("Foster", 1672531200000, 37.1),
        sample("Oak Street", 1672531201000, 40.0),
        sample("Foster", 1672531202000, 32.5),
        sample("Foster", 1672531203000, 35.0),
        SNAPSHOT,
    ]) == [{
        "type": "snapshot",
        "asOf": 1672531203000,
        "stations": {
            "Foster": {"high": 37.1, "low": 32.5},
            "Oak Street": {"high": 40.0, "low": 40.0},
        },
    }]


def test_snapshots_are_independent_of_later_samples() -> None:
    first, second = run([
        sample("Foster", 1, 37.1),
        SNAPSHOT,
        sample("Foster", 2, 50.0),
        SNAPSHOT,
    ])
    assert first == {"type": "snapshot", "asOf": 1,
                     "stations": {"Foster": {"high": 37.1, "low": 37.1}}}
    assert second == {"type": "snapshot", "asOf": 2,
                      "stations": {"Foster": {"high": 50.0, "low": 37.1}}}


def test_reset_drops_all_station_data() -> None:
    assert run([
        sample("Foster", 1, 37.1),
        sample("Oak Street", 2, 40.0),
        RESET,
        sample("Foster", 3, 20.0),
        SNAPSHOT,
    ]) == [
        {"type": "reset", "asOf": 2},
        {"type": "snapshot", "asOf": 3, "stations": {"Foster": {"high": 20.0, "low": 20.0}}},
    ]


@pytest.mark.parametrize("control", [SNAPSHOT, RESET])
def test_control_messages_ignored_without_data(control: dict[str, Any]) -> None:
    assert not run([control])
    assert run([sample("Foster", 1, 37.1), RESET, control]) == [{"type": "reset", "asOf": 1}]


@pytest.mark.parametrize("event, match", [
    ({"type": "forecast"}, "Unknown message type 'forecast'"),
    ({"stationName": "Foster"}, "Unknown message type None"),
    ({"type": "control", "command": "rewind"}, "Unknown control command 'rewind'"),
])
def test_unknown_messages_raise(event: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match) as error:
        run([event])
    assert "Please verify input." in str(error.value)


def test_events_are_processed_lazily() -> None:
    def events():
        yield sample("Foster", 1, 37.1)
        yield SNAPSHOT
        raise AssertionError("input consumed past the first snapshot")

    outputs = weather.process_events(events())
    assert next(outputs)["asOf"] == 1
