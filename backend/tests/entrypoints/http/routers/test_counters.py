"""The Counter and Counter entry endpoints."""

from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from personal.infra.models import User
from tests.harness import ApiClient
from tests.helpers import UNKNOWN_ID


def _counter(post_json: Any, name: str = "Kawa") -> int:
    response = post_json("/api/v1/counters/", {"name": name})
    assert response.status_code == HTTPStatus.CREATED
    counter_id: int = response.json()["id"]
    return counter_id


def _entry(post_json: Any, counter_id: int, **fields: Any) -> dict[str, Any]:
    response = post_json(
        "/api/v1/counter-entries/",
        {"counter": counter_id, "occurred_at": "2026-10-20T08:00:00Z", **fields},
    )
    assert response.status_code == HTTPStatus.CREATED, response.json()
    body: dict[str, Any] = response.json()
    return body


def test_create_counter_starts_empty(post_json: Any, api_client: ApiClient) -> None:
    response = post_json("/api/v1/counters/", {"name": "  Kawa  "})

    assert response.status_code == HTTPStatus.CREATED
    body = response.json()
    assert body["name"] == "Kawa"
    assert body["entry_count"] == 0
    assert body["total"] == 0
    assert body["color"] == "#477c7c"
    assert [c["name"] for c in api_client.get("/api/v1/counters/").json()] == ["Kawa"]


def test_counters_are_listed_by_latest_entry_added(post_json: Any, api_client: ApiClient) -> None:
    kawa = _counter(post_json, "Kawa")
    herbata = _counter(post_json, "Herbata")
    _counter(post_json, "Woda")
    _entry(post_json, kawa)
    # An entry backdated in time still counts as added now.
    _entry(post_json, herbata, occurred_at="2020-01-01T08:00:00Z")

    names = [c["name"] for c in api_client.get("/api/v1/counters/").json()]

    assert names == ["Herbata", "Kawa", "Woda"]


def test_create_counter_with_color(post_json: Any) -> None:
    response = post_json("/api/v1/counters/", {"name": "Kawa", "color": "#D45B3E"})

    assert response.status_code == HTTPStatus.CREATED
    assert response.json()["color"] == "#d45b3e"


def test_counter_color_must_be_a_hex_color(post_json: Any, patch_json: Any) -> None:
    for color in ["red", "#fff", "#12345g", "477c7c", None]:
        response = post_json("/api/v1/counters/", {"name": "Kawa", "color": color})
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, color
    counter_id = _counter(post_json)
    assert patch_json(f"/api/v1/counters/{counter_id}/", {"color": None}).status_code == 422


def test_entries_add_up_to_the_total(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)
    first = _entry(post_json, counter_id)
    _entry(
        post_json,
        counter_id,
        value=5,
        occurred_at="2026-10-20T14:30:00+02:00",
        note=" po obiedzie ",
    )
    _entry(post_json, counter_id, value=-2, occurred_at="2026-10-20T07:15:00Z")

    assert first["value"] == 1
    assert first["note"] == ""
    assert first["counter_id"] == counter_id

    counter = api_client.get(f"/api/v1/counters/{counter_id}/").json()
    assert counter["entry_count"] == 3
    assert counter["total"] == 4

    entries = api_client.get(f"/api/v1/counter-entries/?counter={counter_id}").json()
    # Newest moment first, stored and returned in UTC.
    assert [(e["occurred_at"], e["value"], e["note"]) for e in entries] == [
        ("2026-10-20T12:30:00Z", 5, "po obiedzie"),
        ("2026-10-20T08:00:00Z", 1, ""),
        ("2026-10-20T07:15:00Z", -2, ""),
    ]


def test_entry_value_may_not_be_zero_or_null(post_json: Any, patch_json: Any) -> None:
    counter_id = _counter(post_json)
    response = post_json(
        "/api/v1/counter-entries/",
        {"counter": counter_id, "occurred_at": "2026-10-20T08:00:00Z", "value": 0},
    )
    assert response.status_code == 422

    entry = _entry(post_json, counter_id)
    assert patch_json(f"/api/v1/counter-entries/{entry['id']}/", {"value": None}).status_code == 422


def test_entry_time_needs_a_time_zone(post_json: Any) -> None:
    counter_id = _counter(post_json)
    response = post_json(
        "/api/v1/counter-entries/", {"counter": counter_id, "occurred_at": "2026-10-20T08:00:00"}
    )
    assert response.status_code == 422


def test_edit_entry(post_json: Any, patch_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)
    entry = _entry(post_json, counter_id, note="rano")

    response = patch_json(f"/api/v1/counter-entries/{entry['id']}/", {"value": 3})

    assert response.status_code == HTTPStatus.OK
    assert response.json()["value"] == 3
    assert response.json()["note"] == "rano"
    assert api_client.get(f"/api/v1/counters/{counter_id}/").json()["total"] == 3


def test_delete_entry(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)
    entry = _entry(post_json, counter_id, value=2)
    _entry(post_json, counter_id, value=7)

    response = api_client.delete(f"/api/v1/counter-entries/{entry['id']}/")

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert api_client.get(f"/api/v1/counters/{counter_id}/").json()["total"] == 7


def test_delete_counter_removes_its_entries(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)
    entry = _entry(post_json, counter_id)

    assert api_client.delete(f"/api/v1/counters/{counter_id}/").status_code == 204

    assert api_client.get(f"/api/v1/counters/{counter_id}/").status_code == 404
    assert api_client.get(f"/api/v1/counter-entries/{entry['id']}/").status_code == 404


def test_unknown_counter(post_json: Any, api_client: ApiClient) -> None:
    assert api_client.get(f"/api/v1/counter-entries/?counter={UNKNOWN_ID}").status_code == 404
    response = post_json(
        "/api/v1/counter-entries/", {"counter": UNKNOWN_ID, "occurred_at": "2026-10-20T08:00:00Z"}
    )
    assert response.status_code == 404


def test_another_users_counter_takes_no_entries_and_lists_none(
    post_json: Any,
    client_for: Callable[[User], ApiClient],
    make_user: Callable[..., User],
) -> None:
    counter_id = _counter(post_json)
    _entry(post_json, counter_id)
    other = client_for(make_user("other"))

    listing = other.get(f"/api/v1/counter-entries/?counter={counter_id}")
    response = other.post(
        "/api/v1/counter-entries/", {"counter": counter_id, "occurred_at": "2026-10-20T08:00:00Z"}
    )

    assert listing.status_code == HTTPStatus.NOT_FOUND
    assert response.status_code == HTTPStatus.NOT_FOUND


def test_counter_streak_and_days_since_last_entry(
    post_json: Any, api_client: ApiClient, fixed_clock: Any
) -> None:
    # The fixed clock is 2026-10-14 12:00 UTC.
    counter_id = _counter(post_json)
    created = api_client.get(f"/api/v1/counters/{counter_id}/").json()
    assert created["streak_days"] == 0
    assert created["days_since_last_entry"] is None

    _entry(post_json, counter_id, occurred_at="2026-10-13T08:00:00Z")
    _entry(post_json, counter_id, occurred_at="2026-10-12T08:00:00Z")
    # Already the 14th in Warsaw, still the 13th in UTC.
    _entry(post_json, counter_id, occurred_at="2026-10-13T22:30:00Z")

    in_utc = api_client.get("/api/v1/counters/").json()[0]
    assert (in_utc["streak_days"], in_utc["days_since_last_entry"]) == (2, 1)
    in_warsaw = api_client.get("/api/v1/counters/?tz=Europe/Warsaw").json()[0]
    assert (in_warsaw["streak_days"], in_warsaw["days_since_last_entry"]) == (3, 0)


def test_unknown_time_zone_is_rejected(api_client: ApiClient) -> None:
    assert api_client.get("/api/v1/counters/?tz=Mars/Olympus").status_code == 422


def test_bulk_create_entries(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)

    response = post_json(
        "/api/v1/counter-entries/bulk/",
        {
            "counter": counter_id,
            "entries": [
                {"occurred_at": "2026-10-18T08:00:00Z"},
                {"occurred_at": "2026-10-19T08:00:00Z", "value": 2, "note": " rano "},
            ],
        },
    )

    assert response.status_code == HTTPStatus.CREATED, response.json()
    created = response.json()
    assert [(e["value"], e["note"]) for e in created] == [(1, ""), (2, "rano")]
    assert {e["counter_id"] for e in created} == {counter_id}
    counter = api_client.get(f"/api/v1/counters/{counter_id}/").json()
    assert (counter["entry_count"], counter["total"]) == (2, 3)


def test_one_bad_entry_rejects_the_whole_bulk_create(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)

    response = post_json(
        "/api/v1/counter-entries/bulk/",
        {
            "counter": counter_id,
            "entries": [
                {"occurred_at": "2026-10-18T08:00:00Z"},
                {"occurred_at": "2026-10-19T08:00:00Z", "value": 0},
            ],
        },
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert api_client.get(f"/api/v1/counter-entries/?counter={counter_id}").json() == []


def test_bulk_create_needs_entries(post_json: Any) -> None:
    counter_id = _counter(post_json)

    response = post_json("/api/v1/counter-entries/bulk/", {"counter": counter_id, "entries": []})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_bulk_create_into_another_users_counter_is_not_found(
    post_json: Any,
    client_for: Callable[[User], ApiClient],
    make_user: Callable[..., User],
) -> None:
    counter_id = _counter(post_json)
    other = client_for(make_user("other"))

    response = other.post(
        "/api/v1/counter-entries/bulk/",
        {"counter": counter_id, "entries": [{"occurred_at": "2026-10-20T08:00:00Z"}]},
    )

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_bulk_delete_entries(post_json: Any, api_client: ApiClient) -> None:
    counter_id = _counter(post_json)
    first = _entry(post_json, counter_id)
    second = _entry(post_json, counter_id, value=2)
    kept = _entry(post_json, counter_id, value=5)

    response = post_json(
        "/api/v1/counter-entries/bulk-delete/", {"ids": [first["id"], second["id"]]}
    )

    assert response.status_code == HTTPStatus.NO_CONTENT
    listing = api_client.get(f"/api/v1/counter-entries/?counter={counter_id}").json()
    assert [e["id"] for e in listing] == [kept["id"]]


def test_bulk_delete_with_an_unknown_id_deletes_nothing(
    post_json: Any, api_client: ApiClient
) -> None:
    counter_id = _counter(post_json)
    entry = _entry(post_json, counter_id)

    response = post_json("/api/v1/counter-entries/bulk-delete/", {"ids": [entry["id"], UNKNOWN_ID]})

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert len(api_client.get(f"/api/v1/counter-entries/?counter={counter_id}").json()) == 1


def test_bulk_delete_of_another_users_entry_is_not_found(
    post_json: Any,
    client_for: Callable[[User], ApiClient],
    make_user: Callable[..., User],
) -> None:
    entry = _entry(post_json, _counter(post_json))
    other = client_for(make_user("other"))

    response = other.post("/api/v1/counter-entries/bulk-delete/", {"ids": [entry["id"]]})

    assert response.status_code == HTTPStatus.NOT_FOUND
