# Licensed to the Apache Software Foundation (ASF) under one
# or more contributor license agreements.  See the NOTICE file
# distributed with this work for additional information
# regarding copyright ownership.  The ASF licenses this file
# to you under the Apache License, Version 2.0 (the
# "License"); you may not use this file except in compliance
# with the License.  You may obtain a copy of the License at
#
#   http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing,
# software distributed under the License is distributed on an
# "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY
# KIND, either express or implied.  See the License for the
# specific language governing permissions and limitations
# under the License.

"""Metadata completeness assertions for all DB engine specs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from superset.db_engine_specs.base import DatabaseCategory
from superset.db_engine_specs.lint_metadata import (
    analyze_spec,
    get_all_engine_specs_ast,
    REQUIRED_FIELDS,
)

LOGO_DIR = (
    Path(__file__).parents[3] / "docs" / "static" / "img" / "databases"
).resolve()

# Specs whose metadata was added for upstream issue #42980
FIXED_SPECS = [
    "Aurora MySQL",
    "Aurora MySQL (Data API)",
    "Aurora PostgreSQL",
    "Aurora PostgreSQL (Data API)",
    "Azure Data Explorer (KQL)",
    "ClickHouse (sqlalchemy)",
    "Databricks (legacy)",
    "Databricks Interactive Cluster",
    "Databricks SQL Endpoint",
    "IBM Db2 for i",
    "ODPS (MaxCompute)",
    "OpenSearch (OpenDistro)",
]


def _spec_classes() -> dict[str, type]:
    from superset.db_engine_specs.aurora import (
        AuroraMySQLDataAPI,
        AuroraMySQLEngineSpec,
        AuroraPostgresDataAPI,
        AuroraPostgresEngineSpec,
    )
    from superset.db_engine_specs.clickhouse import ClickHouseEngineSpec
    from superset.db_engine_specs.databricks import (
        DatabricksHiveEngineSpec,
        DatabricksNativeEngineSpec,
        DatabricksODBCEngineSpec,
    )
    from superset.db_engine_specs.elasticsearch import OpenDistroEngineSpec
    from superset.db_engine_specs.ibmi import IBMiEngineSpec
    from superset.db_engine_specs.kusto import KustoKqlEngineSpec
    from superset.db_engine_specs.odps import OdpsEngineSpec

    return {
        spec.engine_name: spec
        for spec in (
            AuroraMySQLEngineSpec,
            AuroraMySQLDataAPI,
            AuroraPostgresEngineSpec,
            AuroraPostgresDataAPI,
            KustoKqlEngineSpec,
            ClickHouseEngineSpec,
            DatabricksHiveEngineSpec,
            DatabricksODBCEngineSpec,
            DatabricksNativeEngineSpec,
            IBMiEngineSpec,
            OdpsEngineSpec,
            OpenDistroEngineSpec,
        )
    }


def test_every_engine_spec_has_metadata() -> None:
    reports = [analyze_spec(spec) for spec in get_all_engine_specs_ast()]

    without_metadata = [r.engine_name for r in reports if not r.has_metadata]
    missing_required = {
        r.engine_name: sorted(r.missing_required) for r in reports if r.missing_required
    }

    assert without_metadata == []
    assert missing_required == {}
    assert len(reports) == sum(1 for r in reports if r.has_metadata)


def test_fixed_specs_are_discovered_with_complete_metadata() -> None:
    reports = {r.engine_name: r for r in map(analyze_spec, get_all_engine_specs_ast())}

    for engine_name in FIXED_SPECS:
        report = reports[engine_name]
        assert report.has_metadata, engine_name
        assert report.missing_required == set(), engine_name
        assert report.completeness_score >= 60, engine_name


@pytest.mark.parametrize("engine_name", FIXED_SPECS)
def test_fixed_spec_metadata_is_meaningful(engine_name: str) -> None:
    metadata: dict[str, Any] = _spec_classes()[engine_name].metadata  # type: ignore[attr-defined]

    assert set(REQUIRED_FIELDS) <= set(metadata)

    assert metadata["description"].strip().endswith(".")
    assert len(metadata["description"]) > 40

    known_categories = {
        value
        for name, value in vars(DatabaseCategory).items()
        if not name.startswith("_") and isinstance(value, str)
    }
    assert metadata["categories"]
    assert set(metadata["categories"]) <= known_categories
    assert len(set(metadata["categories"])) == len(metadata["categories"])

    assert metadata["pypi_packages"]
    assert all(package == package.strip() for package in metadata["pypi_packages"])

    assert "://" in metadata["connection_string"]

    assert metadata["homepage_url"].startswith("https://")
    if "docs_url" in metadata:
        assert metadata["docs_url"].startswith("https://")


@pytest.mark.parametrize("engine_name", FIXED_SPECS)
def test_fixed_spec_logo_asset_exists(engine_name: str) -> None:
    metadata: dict[str, Any] = _spec_classes()[engine_name].metadata  # type: ignore[attr-defined]

    if logo := metadata.get("logo"):
        assert (LOGO_DIR / logo).is_file(), logo


def test_fixed_spec_connection_string_matches_engine_scheme() -> None:
    for engine_name, spec in _spec_classes().items():
        metadata: dict[str, Any] = spec.metadata  # type: ignore[attr-defined]
        scheme = metadata["connection_string"].split("://")[0]
        drivers = {spec.engine, *(spec.drivers or {})}  # type: ignore[attr-defined]
        assert any(part in drivers for part in scheme.split("+")), engine_name


def test_metadata_is_not_inherited_from_parent_spec() -> None:
    """Each fixed spec must define its own metadata, not reuse a parent's."""
    for engine_name, spec in _spec_classes().items():
        assert "metadata" in vars(spec), engine_name
