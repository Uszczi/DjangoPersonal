"""Health and metrics endpoints."""

from http import HTTPStatus

import pytest
from prometheus_client import REGISTRY
from sqlalchemy import URL

from personal.entrypoints.http.app import create_app, report_build
from personal.infra import schema
from personal.infra.db import Database
from personal.settings import Settings
from tests import postgres
from tests.entrypoints.http.probe import PROBE_PREFIX
from tests.harness import ApiClient, FastAPITransport


def test_liveness_reports_ok_on_the_real_app(anon_client: ApiClient) -> None:
    response = anon_client.get("/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


def test_readiness_confirms_the_database_on_the_real_app(anon_client: ApiClient) -> None:
    response = anon_client.get("/health/ready")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok", "database": "ok"}


def test_liveness_reports_ok(probe_client: ApiClient) -> None:
    response = probe_client.get("/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


def test_readiness_confirms_the_database(probe_client: ApiClient) -> None:
    response = probe_client.get("/health/ready")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok", "database": "ok"}


def test_readiness_reports_an_unreachable_database(settings: Settings) -> None:
    # Nothing listens on port 1.
    unreachable = settings.model_copy(update={"postgres_port": 1})
    probe_client = ApiClient(FastAPITransport(create_app(unreachable)))

    response = probe_client.get("/health/ready")

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == {"status": "unavailable", "database": "error"}


def test_requests_are_counted_by_route_template(probe_client: ApiClient) -> None:
    labels = {"method": "PATCH", "route": f"{PROBE_PREFIX}/projects/{{id}}/", "status": "200"}
    before = REGISTRY.get_sample_value("app_http_requests_total", labels) or 0.0
    probes_before = REGISTRY.get_sample_value(
        "app_http_requests_total", {**labels, "method": "GET", "route": "/health"}
    )

    probe_client.patch(f"{PROBE_PREFIX}/projects/7/", {})
    probe_client.get("/health")
    metrics = probe_client.get("/metrics")

    assert REGISTRY.get_sample_value("app_http_requests_total", labels) == before + 1
    assert probes_before is None
    assert (
        REGISTRY.get_sample_value(
            "app_http_requests_total", {**labels, "method": "GET", "route": "/health"}
        )
        is None
    )
    assert metrics.status_code == HTTPStatus.OK
    assert "app_http_request_duration_seconds_bucket" in metrics.text


def test_the_build_and_a_schema_mismatch_are_reported(
    empty_database_url: URL, caplog: pytest.LogCaptureFixture
) -> None:
    settings = postgres.settings_for(empty_database_url, app_version="abc1234")

    report_build(settings, Database(settings))

    code = schema.code_revision()
    labels = {"version": "abc1234", "code_schema": code, "db_schema": schema.UNKNOWN}
    assert REGISTRY.get_sample_value("app_build_info", labels) == 1
    assert f"schema_mismatch version=abc1234 code_schema={code} db_schema=unknown" in caplog.text
