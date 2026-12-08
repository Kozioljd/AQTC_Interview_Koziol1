from typing import Any, Iterable, Generator

SAMPLE_FIELDS = frozenset({"stationName", "timestamp", "temperature"})


def process_events(events: Iterable[dict[str, Any]]) -> Generator[dict[str, Any], None, None]:
    """Aggregate weather samples and answer control messages, one event at a time.

    Only the latest timestamp and a running high/low per station are kept, so memory
    use grows with the number of stations rather than the number of samples.
    """
    stations: dict[str, dict[str, float]] = {}
    as_of: int | None = None

    for event in events:
        message_type = event.get("type")

        if message_type == "sample":
            missing = SAMPLE_FIELDS - event.keys()
            if missing:
                raise ValueError(
                    f"Sample message {event!r} is missing fields {sorted(missing)}. "
                    "Please verify input."
                )
            name = event["stationName"]
            temperature = event["temperature"]
            as_of = event["timestamp"]
            station = stations.get(name)
            if station is None:
                stations[name] = {"high": temperature, "low": temperature}
            else:
                station["high"] = max(station["high"], temperature)
                station["low"] = min(station["low"], temperature)

        elif message_type == "control":
            command = event.get("command")
            if command not in ("snapshot", "reset"):
                raise ValueError(
                    f"Unknown control command {command!r} in message {event!r}. "
                    "Please verify input."
                )
            if not stations:
                # No sample data since start or the last reset: nothing to report.
                continue
            if command == "snapshot":
                yield {
                    "type": "snapshot",
                    "asOf": as_of,
                    "stations": {name: dict(hl) for name, hl in stations.items()},
                }
            else:
                stations.clear()
                yield {"type": "reset", "asOf": as_of}

        else:
            raise ValueError(
                f"Unknown message type {message_type!r} in message {event!r}. "
                "Please verify input."
            )
