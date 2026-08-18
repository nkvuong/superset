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

"""Unit tests for the DB engine spec metadata linter."""

from __future__ import annotations

import ast
import urllib.error
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from superset.db_engine_specs import lint_metadata
from superset.db_engine_specs.lint_metadata import (
    _eval_ast_dict,
    _eval_ast_value,
    analyze_spec,
    check_pypi_package,
    generate_markdown_report,
    get_all_engine_specs_ast,
    main,
    MetadataReport,
    OPTIONAL_FIELDS,
    print_report,
    RECOMMENDED_FIELDS,
    REQUIRED_FIELDS,
    validate_pypi_packages,
)
from superset.utils import json


@pytest.fixture(autouse=True)
def clear_pypi_cache() -> Any:
    lint_metadata._pypi_cache.clear()
    yield
    lint_metadata._pypi_cache.clear()


def _complete_metadata() -> dict[str, Any]:
    return {
        "description": "A database.",
        "categories": ["DatabaseCategory.TRADITIONAL_RDBMS"],
        "pypi_packages": ["some-driver"],
        "connection_string": "some://{host}:{port}/{database}",
        "logo": "some.svg",
        "homepage_url": "https://example.com/",
        "default_port": 1234,
    }


def test_analyze_spec_without_metadata() -> None:
    report = analyze_spec({"class_name": "FooEngineSpec", "module": "foo"})

    assert report.engine_name == "FooEngineSpec"
    assert report.module == "foo"
    assert report.has_metadata is False
    assert report.present_fields == set()
    assert report.missing_required == set(REQUIRED_FIELDS)
    assert report.missing_recommended == set(RECOMMENDED_FIELDS)
    assert report.missing_optional == set(OPTIONAL_FIELDS)
    assert report.completeness_score == 0.0
    assert report.limitations is None


def test_analyze_spec_with_required_and_recommended_fields() -> None:
    report = analyze_spec(
        {
            "class_name": "FooEngineSpec",
            "engine_name": "Foo",
            "module": "foo",
            "metadata": _complete_metadata(),
        }
    )

    assert report.engine_name == "Foo"
    assert report.has_metadata is True
    assert report.missing_required == set()
    assert report.missing_recommended == set()
    # required (60) + recommended (30), no optional fields present
    assert report.completeness_score == 90.0


def test_analyze_spec_score_is_weighted_by_field_importance() -> None:
    metadata = {field: "x" for field in REQUIRED_FIELDS}
    report = analyze_spec({"engine_name": "Foo", "metadata": metadata})

    assert report.completeness_score == 60.0
    assert report.missing_recommended == set(RECOMMENDED_FIELDS)
    assert report.module == "unknown"


def test_analyze_spec_treats_unparseable_metadata_as_missing() -> None:
    report = analyze_spec(
        {
            "engine_name": "Foo",
            "metadata": {"_unparseable": True, "description": "ignored"},
        }
    )

    assert report.has_metadata is False
    assert report.missing_required == set(REQUIRED_FIELDS)
    assert report.completeness_score == 0.0


def test_analyze_spec_extracts_limitations() -> None:
    metadata = _complete_metadata() | {"limitations": ["No JOINs"]}
    report = analyze_spec({"engine_name": "Foo", "metadata": metadata})

    assert report.limitations == ["No JOINs"]
    assert "limitations" in report.present_fields


def test_analyze_spec_validates_pypi_packages_only_when_requested() -> None:
    spec = {"engine_name": "Foo", "metadata": _complete_metadata()}

    with patch.object(lint_metadata, "validate_pypi_packages") as validate:
        assert analyze_spec(spec).invalid_packages is None
        validate.assert_not_called()

        validate.return_value = ([], ["some-driver"])
        report = analyze_spec(spec, check_pypi=True)

    assert report.invalid_packages == ["some-driver"]


def test_metadata_report_to_dict_omits_empty_optional_keys() -> None:
    report = MetadataReport(
        engine_name="Foo",
        module="foo",
        has_metadata=True,
        present_fields={"description", "categories"},
        missing_required={"pypi_packages"},
        missing_recommended=set(),
        missing_optional=set(),
        completeness_score=42.0,
    )

    result = report.to_dict()

    assert result["present_fields"] == ["categories", "description"]
    assert result["missing_required"] == ["pypi_packages"]
    assert "invalid_packages" not in result
    assert "limitations" not in result

    report.invalid_packages = ["nope"]
    report.limitations = ["No JOINs"]
    assert report.to_dict()["invalid_packages"] == ["nope"]
    assert report.to_dict()["limitations"] == ["No JOINs"]


def test_check_pypi_package_strips_version_specifiers_and_extras() -> None:
    response = MagicMock()
    response.status = 200
    response.__enter__ = MagicMock(return_value=response)
    response.__exit__ = MagicMock(return_value=False)

    with patch("urllib.request.urlopen", return_value=response) as urlopen:
        assert check_pypi_package("shillelagh[gsheetsapi]>=1.2.10") is True

    url = urlopen.call_args[0][0].full_url
    assert url == "https://pypi.org/pypi/shillelagh/json"
    assert lint_metadata._pypi_cache == {"shillelagh": True}


def test_check_pypi_package_uses_cache_for_repeated_lookups() -> None:
    lint_metadata._pypi_cache["cached-driver"] = False

    with patch("urllib.request.urlopen") as urlopen:
        assert check_pypi_package("cached-driver==1.0") is False

    urlopen.assert_not_called()


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("no network"),
        urllib.error.HTTPError("url", 404, "Not Found", {}, None),  # type: ignore[arg-type]
        TimeoutError("too slow"),
    ],
)
def test_check_pypi_package_returns_false_on_network_errors(
    error: Exception,
) -> None:
    with patch("urllib.request.urlopen", side_effect=error):
        assert check_pypi_package("missing-driver") is False

    assert lint_metadata._pypi_cache == {"missing-driver": False}


def test_validate_pypi_packages_splits_valid_and_invalid() -> None:
    with patch.object(
        lint_metadata, "check_pypi_package", side_effect=[True, False, True]
    ):
        valid, invalid = validate_pypi_packages(["a", "b", "c"])

    assert valid == ["a", "c"]
    assert invalid == ["b"]


def test_eval_ast_value_handles_literals_and_constants() -> None:
    def value(source: str) -> Any:
        return _eval_ast_value(ast.parse(source, mode="eval").body)

    assert value("'text'") == "text"
    assert value("5432") == 5432
    assert value("['a', 'b']") == ["a", "b"]
    assert value("('a', 1)") == ("a", 1)
    assert value("{'a': 1}") == {"a": 1}
    assert value("DatabaseCategory.TRADITIONAL_RDBMS") == (
        "DatabaseCategory.TRADITIONAL_RDBMS"
    )
    assert value("SOME_CONSTANT") == "SOME_CONSTANT"
    assert value("'a' + 'b'") == "ab"
    assert value("f'{x}://host'") == "<f-string>"


def test_eval_ast_value_returns_none_for_unsupported_nodes() -> None:
    def value(source: str) -> Any:
        return _eval_ast_value(ast.parse(source, mode="eval").body)

    assert value("some_function()") is None
    assert value("1 + 'a'") is None
    assert value("1 * 2") is None


def test_eval_ast_dict_skips_unpacking_and_unparseable_keys() -> None:
    node = ast.parse("{'a': 1, **other, some_call(): 2}", mode="eval").body
    assert _eval_ast_dict(node) == {"a": 1}

    assert _eval_ast_dict(ast.parse("[1]", mode="eval").body) == {}


def test_get_all_engine_specs_ast_discovers_specs_with_metadata() -> None:
    specs = get_all_engine_specs_ast()

    modules = {spec["module"] for spec in specs}
    assert "base" not in modules
    assert "lint_metadata" not in modules
    assert not any("Mixin" in spec["class_name"] for spec in specs)

    by_name = {spec["engine_name"]: spec for spec in specs}
    postgres = by_name["PostgreSQL"]
    assert postgres["module"] == "postgres"
    assert postgres["metadata"]["default_port"] == 5432
    assert "postgresql://" in postgres["metadata"]["connection_string"]

    # sorted by engine name
    assert [spec["engine_name"] for spec in specs] == sorted(
        spec["engine_name"] for spec in specs
    )


def test_get_all_engine_specs_ast_warns_on_unparseable_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "broken.py").write_text("class Foo(BaseEngineSpec: pass")
    (tmp_path / "good.py").write_text(
        "class GoodEngineSpec(BaseEngineSpec):\n"
        "    engine = 'good'\n"
        "    engine_name = 'Good'\n"
        "    metadata = {'description': 'ok'}\n"
    )

    with patch.object(lint_metadata, "__file__", str(tmp_path / "lint_metadata.py")):
        specs = get_all_engine_specs_ast()

    assert [spec["engine_name"] for spec in specs] == ["Good"]
    assert "Could not parse broken.py" in capsys.readouterr().err


def test_get_all_engine_specs_ast_marks_invalid_metadata_unparseable(
    tmp_path: Path,
) -> None:
    (tmp_path / "weird.py").write_text(
        "class WeirdEngineSpec(BaseEngineSpec):\n"
        "    engine = 'weird'\n"
        "    engine_name = 'Weird'\n"
        "    metadata = build_metadata()\n"
    )

    with patch.object(lint_metadata, "__file__", str(tmp_path / "lint_metadata.py")):
        specs = get_all_engine_specs_ast()

    # non-dict metadata assignments evaluate to an empty dict, not a crash
    assert specs[0]["metadata"] == {}
    assert analyze_spec(specs[0]).has_metadata is False


def test_get_all_engine_specs_ast_skips_abstract_base_classes(
    tmp_path: Path,
) -> None:
    (tmp_path / "mydb.py").write_text(
        "class MyBaseEngineSpec(BaseEngineSpec):\n"
        "    engine = ''\n"
        "\n"
        "class ProductBaseEngineSpec(BaseEngineSpec):\n"
        "    engine = 'product'\n"
        "    engine_name = 'Product'\n"
        "\n"
        "class NotASpec:\n"
        "    pass\n"
    )

    with patch.object(lint_metadata, "__file__", str(tmp_path / "lint_metadata.py")):
        specs = get_all_engine_specs_ast()

    assert [spec["class_name"] for spec in specs] == ["ProductBaseEngineSpec"]


def test_print_report_groups_specs_by_completeness(
    capsys: pytest.CaptureFixture[str],
) -> None:
    reports = [
        analyze_spec({"engine_name": "Complete", "metadata": _complete_metadata()}),
        analyze_spec(
            {
                "engine_name": "Partial",
                "metadata": {"description": "d", "categories": []},
            }
        ),
        analyze_spec({"engine_name": "Empty", "module": "empty"}),
    ]
    reports[1].invalid_packages = ["ghost-driver"]

    print_report(reports, verbose=True)
    out = capsys.readouterr().out

    assert "Total engine specs:     3" in out
    assert "With metadata:          2 (66%)" in out
    assert "✅ COMPLETE (1 specs" in out
    assert "⚠️  NEEDS WORK (2 specs)" in out
    assert "missing required: connection_string, pypi_packages" in out
    assert "❌ NO METADATA (1 specs)" in out
    assert "Empty (empty.py)" in out
    assert "ghost-driver" in out
    assert "Optional fields:" in out


def test_print_report_hides_optional_coverage_without_verbose(
    capsys: pytest.CaptureFixture[str],
) -> None:
    print_report([analyze_spec({"engine_name": "Foo", "metadata": {"logo": "f.svg"}})])
    out = capsys.readouterr().out

    assert "Recommended fields:" in out
    assert "Optional fields:" not in out


def test_generate_markdown_report_lists_complete_and_incomplete_specs() -> None:
    reports = [
        analyze_spec({"engine_name": "Complete", "metadata": _complete_metadata()}),
        analyze_spec(
            {"engine_name": "Partial", "module": "partial", "metadata": {"logo": "p"}}
        ),
    ]

    markdown = generate_markdown_report(reports)

    assert "Licensed to the Apache Software Foundation" in markdown
    assert "- **Total engine specs:** 2" in markdown
    assert "- **With metadata:** 2 (100%)" in markdown
    assert "- **All required fields:** 1 (50%)" in markdown
    assert "- Complete (90%)" in markdown
    assert (
        "| Partial | partial.py | 10% | categories, connection_string, description, "
        "pypi_packages | default_port, homepage_url |" in markdown
    )
    for field in REQUIRED_FIELDS:
        assert f"- `{field}`" in markdown


def test_main_json_output_reports_summary(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with patch.object(lint_metadata.sys, "argv", ["lint_metadata.py", "--json"]):
        assert main() == 0

    payload = json.loads(capsys.readouterr().out)

    assert payload["summary"]["total"] == len(payload["reports"])
    assert payload["summary"]["with_metadata"] == payload["summary"]["total"]
    assert payload["schema"]["required"] == REQUIRED_FIELDS
    assert all(report["has_metadata"] for report in payload["reports"])


def test_main_writes_output_to_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "report.md"
    argv = ["lint_metadata.py", "--markdown", "--output", str(target)]

    with patch.object(lint_metadata.sys, "argv", argv):
        assert main() == 0

    assert "# Database Metadata Completeness Report" in target.read_text()
    assert f"Report written to {target}" in capsys.readouterr().err


def test_main_returns_error_when_no_specs_found(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with (
        patch.object(lint_metadata, "get_all_engine_specs_ast", return_value=[]),
        patch.object(lint_metadata.sys, "argv", ["lint_metadata.py"]),
    ):
        assert main() == 1

    assert "No engine specs found" in capsys.readouterr().err


def test_main_strict_mode_passes_for_current_specs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    argv = ["lint_metadata.py", "--strict"]
    with patch.object(lint_metadata.sys, "argv", argv):
        assert main() == 0

    assert "STRICT MODE" not in capsys.readouterr().err


def test_main_strict_mode_fails_on_incomplete_metadata(
    capsys: pytest.CaptureFixture[str],
) -> None:
    specs = [{"engine_name": "Partial", "metadata": {"description": "d"}}]
    argv = ["lint_metadata.py", "--strict"]

    with (
        patch.object(lint_metadata, "get_all_engine_specs_ast", return_value=specs),
        patch.object(lint_metadata.sys, "argv", argv),
    ):
        assert main() == 1

    assert "1 specs missing required fields" in capsys.readouterr().err


def test_main_strict_mode_ignores_specs_without_metadata() -> None:
    specs = [{"engine_name": "Legacy", "metadata": {}}]
    argv = ["lint_metadata.py", "--strict"]

    with (
        patch.object(lint_metadata, "get_all_engine_specs_ast", return_value=specs),
        patch.object(lint_metadata.sys, "argv", argv),
    ):
        assert main() == 0


def test_main_strict_mode_fails_on_invalid_pypi_packages(
    capsys: pytest.CaptureFixture[str],
) -> None:
    specs = [
        {
            "engine_name": "Ghost",
            "metadata": _complete_metadata() | {"pypi_packages": ["ghost-driver"]},
        }
    ]
    argv = ["lint_metadata.py", "--strict", "--check-pypi"]

    with (
        patch.object(lint_metadata, "get_all_engine_specs_ast", return_value=specs),
        patch.object(lint_metadata, "check_pypi_package", return_value=False),
        patch.object(lint_metadata.sys, "argv", argv),
    ):
        assert main() == 1

    err = capsys.readouterr().err
    assert "Validating PyPI packages" in err
    assert "1 specs have invalid packages" in err
