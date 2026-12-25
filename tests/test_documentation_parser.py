import pytest
import sys
import os
from pathlib import Path
import documentation_parser

# Add the parent directory to the Python path so we can import the modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from bs4 import BeautifulSoup
from documentation_parser import (
    parse_has_project_id_scope,
    parse_required_role,
    parse_table_name,
    update_column_list,
    extract_partitioning_key,
    fetch_html,
    generate_yml,
    parse_columns,
)
from sql_generator import (
    build_columns_str,
    build_columns_with_empty_values,
    generate_sql,
    sql_type_for_null_cast,
)
from config import DBT_DEFAULT_MATERIALIZATION, pages_to_process

# Get the root directory (parent of tests)
ROOT_DIR = Path(__file__).parent.parent
TESTS_DIR = Path(__file__).parent


def test_parse_required_role():
    # Test case: Required role is present
    with open(ROOT_DIR / "html_content.html", "r") as file:
        html_content = file.read()
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_required_role(soup)
    with open(TESTS_DIR / "html_content_expected.sql", "r") as file:
        expected = file.read()
        assert result == expected

    # Test case: Required role is present (second case)
    with open(ROOT_DIR / "html_content_2.html", "r") as file:
        html_content = file.read()
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_required_role(soup)
    with open(TESTS_DIR / "html_content_2_expected.sql", "r") as file:
        expected = file.read()
        assert result == expected

    # Test case: Required role is not present
    html_content = """
    <h2 id="other_role" data-text="Other role" tabindex="-1" role="presentation">
        <span class="devsite-heading" role="heading" aria-level="2">Other role</span>
        <button type="button" class="devsite-heading-link button-flat material-icons" aria-label="Copy link to this section: Other role" data-title="Copy link to this section: Other role" data-id="other_role"></button>
    </h2>
    <p>
        This is some other role.
    </p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    assert parse_required_role(soup) is None


def test_parse_required_role_accepts_plural_and_singular_headings():
    html_content = """
    <h2 data-text="Required roles">Required roles</h2>
    <p>BigQuery Resource Viewer (roles/bigquery.resourceViewer) on the project.</p>
    <div>
      <h2 data-text="Schema">Schema</h2>
      <p>column table</p>
    </div>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_required_role(soup)
    assert "roles/bigquery.resourceViewer" in result
    assert "Schema" not in result
    assert "column table" not in result

    html_content = """
    <h2 data-text="Required permission">Required permission</h2>
    <p>bigquery.reservations.list on the project.</p>
    <h2 data-text="Schema">Schema</h2>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_required_role(soup)
    assert result.strip() == "bigquery.reservations.list on the project."


def test_parse_required_role_keeps_text_before_a_nested_next_heading():
    # From information-schema-jobs-by-folder: the last <p> of the section is never
    # closed, so it also contains the next heading. The exact permission comes right
    # before that heading and used to be dropped with it.
    html_content = """
    <h2 id="required_role" data-text="Required role">Required role</h2>
    <p>Ask your administrator to grant you the
    <a href="/iam/docs/roles-permissions/bigquery#bigquery.resourceViewer">BigQuery Resource Viewer</a>
    (<code>roles/bigquery.resourceViewer</code>) IAM role on your parent folder.
    </p>
    <p>
      This predefined role contains the
      <code>bigquery.jobs.listAll</code><!-- generated --> permission,
      which is required to query the view.
      <h2 id="schema" data-text="Schema">Schema</h2>
      The underlying data is partitioned by the <code>creation_time</code> column.
    """
    result = parse_required_role(BeautifulSoup(html_content, "html.parser"))
    assert "roles/bigquery.resourceViewer" in result
    assert "bigquery.jobs.listAll" in result
    assert "which is required to query the view." in result
    assert "generated" not in result
    assert "Schema" not in result
    assert "partitioned" not in result


SCOPE_TABLE = """
<table>
  <tr><th>View name</th><th>Resource scope</th><th>Region scope</th></tr>
  <tr><td><code>INFORMATION_SCHEMA.SCHEMATA</code></td><td>Project level</td><td>REGION</td></tr>
</table>
"""


@pytest.mark.parametrize(
    "header",
    [
        "<th>Column name</th><th>Data type</th><th>Value</th>",
        "<th>Column Name</th><th>Data Type</th><th>Description</th>",
        "<th>Column</th><th>Type</th><th>Meaning</th>",
    ],
)
def test_parse_columns_reads_the_schema_table(header):
    html_content = f"""
    {SCOPE_TABLE}
    <table>
      <thead><tr>{header}</tr></thead>
      <tbody>
        <tr>
          <td><code>folder_<wbr>numbers</code></td>
          <td><code>REPEATED INTEGER</code></td>
          <td>Number IDs of folders.</td>
        </tr>
      </tbody>
    </table>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    assert parse_columns(soup, "https://example.com") == [
        {
            "name": "folder_numbers",
            "type": "ARRAY<INTEGER>",
            "description": "Number IDs of folders.",
        }
    ]


@pytest.mark.parametrize(
    "html_content, message",
    [
        ("<h1>404 Not Found</h1>", "Could not find the schema table"),
        (SCOPE_TABLE, "Could not find the schema table"),
        (
            "<table><tr><th>Column name</th><th>Data type</th><th>Value</th></tr></table>",
            "schema table is empty",
        ),
        (
            "<table><tr><th>Column name</th><th>Data type</th><th>Value</th></tr>"
            "<tr><td>catalog_name</td><td>STRING</td></tr></table>",
            "Unexpected row",
        ),
    ],
)
def test_parse_columns_raises_when_the_schema_cannot_be_read(html_content, message):
    soup = BeautifulSoup(html_content, "html.parser")
    with pytest.raises(ValueError, match=message):
        parse_columns(soup, "https://example.com")


def test_fetch_html_raises_on_http_error(monkeypatch):
    # The docs answer a missing page with a 404 and a complete HTML body
    response = documentation_parser.requests.Response()
    response.status_code = 404
    response._content = b"<html><body><h1>Page not found</h1></body></html>"
    monkeypatch.setattr(
        documentation_parser.requests, "get", lambda _url, timeout: response
    )
    with pytest.raises(documentation_parser.requests.HTTPError):
        fetch_html("https://example.com")


def test_generate_all_reports_every_failure_after_the_last_page(monkeypatch):
    generated = []

    def fake_generate_files(filename, *_args):
        if filename.startswith("broken"):
            raise ValueError("no schema table")
        generated.append(filename)

    page = {"dir": "tables", "url": "https://example.com"}
    monkeypatch.setattr(
        documentation_parser,
        "pages_to_process",
        {"broken_1": page, "tables": page, "broken_2": page, "columns": page},
    )
    monkeypatch.setattr(documentation_parser, "generate_files", fake_generate_files)

    with pytest.raises(RuntimeError, match="2 of 4 models") as error:
        documentation_parser.generate_all()

    assert generated == ["tables", "columns"]
    assert "broken_1: no schema table" in str(error.value)
    assert "broken_2: no schema table" in str(error.value)


def test_generate_for_key_raises_on_unknown_key():
    with pytest.raises(ValueError, match="not_a_view"):
        documentation_parser.generate_for_key("not_a_view")


def test_generate_files_writes_nothing_when_the_page_has_no_view_name(
    monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        documentation_parser, "fetch_html", lambda _url: "<h1>Overview</h1>"
    )
    with pytest.raises(ValueError, match="Could not find the table name"):
        documentation_parser.generate_files(
            "broken", "tables", "https://example.com", None, None, None, None
        )
    assert not (tmp_path / "output").exists()


def test_parse_table_name():
    # Test case: Table name is present
    with open(ROOT_DIR / "html_content.html", "r") as file:
        html_content = file.read()
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_table_name(soup)
    expected = "OBJECT_PRIVILEGES"
    assert result == expected

    # Test case: Table name is not present
    html_content = """
  <td>
    <code>RANDOM_STRING.COLUMNS</code>
  </td>
  """
    soup = BeautifulSoup(html_content, "html.parser")
    result = parse_table_name(soup)
    assert result is None


def test_parse_table_name_prefers_page_heading_over_optional_suffix():
    # Scope tables write RECOMMENDATIONS[_BY_ORGANIZATION]. The last code cell
    # only matches the short name, but the page title is the view to query.
    html_content = """
    <h1 data-text="INFORMATION_SCHEMA.RECOMMENDATIONS_BY_ORGANIZATION view">
      INFORMATION_SCHEMA.RECOMMENDATIONS_BY_ORGANIZATION view
    </h1>
    <td><code>INFORMATION_SCHEMA.RECOMMENDATIONS_BY_ORGANIZATION</code></td>
    <td><code>INFORMATION_SCHEMA.RECOMMENDATIONS[_BY_ORGANIZATION]</code></td>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    assert parse_table_name(soup) == "RECOMMENDATIONS_BY_ORGANIZATION"


def test_parse_has_project_id():
    # Test case: PROJECT_ID is present
    html_content = """
    <p>Optional: <code translate="no" dir="ltr"><var translate="no">PROJECT_ID</var></code>: the ID of your
    Google Cloud project. If not specified, the default project is used.

    </p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    assert parse_has_project_id_scope(soup) is True

    # Test case: PROJECT_ID is not present
    html_content = """
    <ul><li><code translate="no" dir="ltr"><var translate="no">REGION</var></code>: any <a href="/bigquery/docs/locations">dataset region name</a>. For example, <code translate="no" dir="ltr">US</code>, or <code translate="no" dir="ltr">us-west2</code>.</li></ul>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    assert parse_has_project_id_scope(soup) is False


def test_update_column_list():
    # Test case: Columns with exclude_columns
    columns = [
        {
            "name": "column1",
            "type": "STRING",
            "description": "Column 1",
            "experimental": False,
        },
        {"name": "column2", "type": "INTEGER", "description": "Column 2"},
        {
            "name": "column4.subcolumn1",
            "type": "STRING",
            "description": "Subcolumn 1 of Column 4",
        },
        {
            "name": "column3.subcolumn1",
            "type": "STRING",
            "description": "Subcolumn 1 of Column 3",
        },
        {
            "name": "column3.subcolumn2",
            "type": "INTEGER",
            "description": "Subcolumn 2 of Column 3",
        },
    ]
    exclude_columns = ["column2", "column3.subcolumn1"]
    result = update_column_list(columns, exclude_columns)
    expected_columns = [
        {
            "name": "column1",
            "type": "STRING",
            "description": "Column 1",
            "experimental": False,
        },
        {
            "name": "column3",
            "type": "RECORD",
            "description": "column3.subcolumn1 : Subcolumn 1 of Column 3\ncolumn3.subcolumn2 : Subcolumn 2 of Column 3",
            "experimental": False,
        },
        {
            "name": "column4",
            "type": "RECORD",
            "description": "column4.subcolumn1 : Subcolumn 1 of Column 4",
            "experimental": False,
        },
    ]
    assert result == expected_columns

    # Test case: Columns without exclude_columns
    columns = [
        {
            "name": "column1",
            "type": "STRING",
            "description": "Column 1",
            "experimental": False,
        },
        {
            "name": "column2",
            "type": "INTEGER",
            "description": "Column 2",
            "experimental": False,
        },
        {
            "name": "column3.subcolumn1",
            "type": "STRING",
            "description": "Subcolumn 1 of Column 3",
        },
        {
            "name": "column3.subcolumn2",
            "type": "INTEGER",
            "description": "Subcolumn 2 of Column 3",
        },
    ]
    exclude_columns = []
    result = update_column_list(columns, exclude_columns)
    expected_columns = [
        {
            "name": "column1",
            "type": "STRING",
            "description": "Column 1",
            "experimental": False,
        },
        {
            "name": "column2",
            "type": "INTEGER",
            "description": "Column 2",
            "experimental": False,
        },
        {
            "name": "column3",
            "type": "RECORD",
            "description": "column3.subcolumn1 : Subcolumn 1 of Column 3\ncolumn3.subcolumn2 : Subcolumn 2 of Column 3",
            "experimental": False,
        },
    ]
    assert result == expected_columns

    # Test case: Columns with exclude_columns (second case)
    columns = [
        {"name": "column1", "type": "STRING", "description": "Column 1"},
        {"name": "column2", "type": "INTEGER", "description": "Column 2"},
        {
            "name": "column3.subcolumn1",
            "type": "STRING",
            "description": "Subcolumn 1 of Column 3",
        },
        {
            "name": "column3.subcolumn2",
            "type": "INTEGER",
            "description": "Subcolumn 2 of Column 3",
        },
    ]
    exclude_columns = ["column1", "column2"]
    result = update_column_list(columns, exclude_columns)
    expected_columns = [
        {
            "name": "column3",
            "type": "RECORD",
            "description": "column3.subcolumn1 : Subcolumn 1 of Column 3\ncolumn3.subcolumn2 : Subcolumn 2 of Column 3",
            "experimental": False,
        },
    ]
    assert result == expected_columns


def test_generate_sql_table():
    # Test generate_sql function
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
    )
    with open(TESTS_DIR / "test_generate_sql_table_expected.sql", "r") as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_table_no_project_id():
    # Test generate_sql function
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=False,
    )
    with open(
        TESTS_DIR / "test_generate_sql_table_no_project_id_expected.sql", "r"
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_dataset():
    # Test generate_sql function
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "dataset",
        has_project_id_scope=True,
    )
    with open(TESTS_DIR / "test_generate_sql_dataset_expected.sql", "r") as file:
        expected = file.read()
    assert result == expected




def test_sql_type_for_null_cast_expands_bare_struct_types():
    assert sql_type_for_null_cast("STRUCT") == "STRUCT<>"
    assert sql_type_for_null_cast("RECORD") == "STRUCT<>"
    assert sql_type_for_null_cast("ARRAY<STRUCT>") == "ARRAY<STRUCT<>>"
    assert sql_type_for_null_cast("ARRAY<RECORD>") == "ARRAY<STRUCT<>>"
    assert sql_type_for_null_cast("ARRAY<STRING>") == "ARRAY<STRING>"
    assert sql_type_for_null_cast("INT64") == "INT64"


def test_build_columns_with_empty_values_casts_bare_struct_as_empty_struct():
    columns = [
        {"name": "analyzer", "data_type": "STRING"},
        {"name": "last_index_alteration_info", "data_type": "STRUCT"},
    ]

    result = build_columns_with_empty_values(columns)

    assert (
        "CAST(NULL AS STRING) AS analyzer, "
        "CAST(NULL AS STRUCT<>) AS last_index_alteration_info"
    ) in result


def test_organization_configuration_views_are_enabled_without_config() -> None:
    for key in ("organization_options", "organization_options_changes"):
        page = pages_to_process[key]
        assert page["dir"] == "configuration"
        sql = generate_sql(
            page["url"],
            [{"name": "option_name", "data_type": "STRING"}],
            key.upper(),
            "",
            "table",
            False,
            materialization=page.get("materialization"),
            enabled=page.get("enabled"),
            tags=page.get("tags"),
        )
        assert "config(" not in sql
        assert sql.startswith("{# More details about base table in ")


@pytest.mark.parametrize("table_type", ["table", "dataset"])
def test_dbt_default_materialization_keeps_the_other_configs(table_type: str) -> None:
    sql = generate_sql(
        "https://example.com",
        [{"name": "option_name", "data_type": "STRING"}],
        "SOME_VIEW",
        "",
        table_type,
        False,
        materialization=DBT_DEFAULT_MATERIALIZATION,
        enabled=False,
        tags=["some-tag"],
    )
    assert sql.startswith('{{ config(enabled=false, tags=["some-tag"]) }}\n')


def test_views_that_can_fail_a_default_run_are_disabled():
    # Preview views, and views that need more roles than the package asks for
    for key in (
        "ai_indexes",
        "ai_index_columns",
        "failover_history",
        "row_access_policies",
        "search_index_storage_usage_timeline_by_folder",
    ):
        assert pages_to_process[key]["enabled"] is False
    for key in ("ai_indexes", "ai_index_columns"):
        assert pages_to_process[key]["type"] == "dataset"


def test_project_configuration_views_use_the_configuration_materialization():
    for key in (
        "effective_project_options",
        "project_options",
        "project_options_changes",
    ):
        sql = generate_sql(
            "https://example.com",
            [{"name": "option_name", "data_type": "STRING"}],
            "PROJECT_OPTIONS",
            "",
            "table",
            True,
            materialization=pages_to_process[key]["materialization"],
        )
        assert sql.startswith(
            "{{ config(materialized=dbt_bigquery_monitoring_configuration_materialization()) }}\n"
        )


def test_update_column_list_keeps_structs_with_a_common_prefix_apart():
    columns = [
        {"name": "query_info.hash", "type": "STRING", "description": "Hash"},
        {"name": "query_info_v2.hash", "type": "STRING", "description": "New hash"},
    ]
    result = update_column_list(columns, [])
    assert [(column["name"], column["description"]) for column in result] == [
        ("query_info", "query_info.hash : Hash"),
        ("query_info_v2", "query_info_v2.hash : New hash"),
    ]


def test_configured_views_include_property_graphs_and_failover_history():
    assert pages_to_process["property_graphs"]["dir"] == "graphs"
    assert pages_to_process["property_graphs"]["url"].endswith(
        "information-schema-property-graphs"
    )
    assert pages_to_process["failover_history"]["dir"] == "reservations"
    assert pages_to_process["failover_history"]["url"].endswith(
        "information-schema-failover-history"
    )
    for key in (
        "jobs",
        "jobs_by_project",
        "jobs_by_user",
        "jobs_by_folder",
        "jobs_by_organization",
        "jobs_timeline",
        "jobs_timeline_by_user",
        "jobs_timeline_by_folder",
        "jobs_timeline_by_organization",
    ):
        assert "reservation_group_path" in pages_to_process[key]["experimental_columns"]


def test_build_columns_str_uses_jinja_var_override_for_experimental():
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
        {
            "name": "reservation_group_path",
            "data_type": "STRING",
            "experimental": True,
        },
    ]

    result = build_columns_str(columns)

    assert (
        result
        == "field1\n"
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        ",job_principal_subject{%- endif %}\n"
        "{%- if dbt_bigquery_monitoring_variable_enable_reservation_group_path() %}"
        ",reservation_group_path{%- endif %}"
    )


def test_build_columns_with_empty_values_uses_jinja_var_override_for_experimental():
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
        {
            "name": "reservation_group_path",
            "data_type": "STRING",
            "experimental": True,
        },
    ]

    result = build_columns_with_empty_values(columns)

    assert (
        result
        == "CAST(NULL AS STRING) AS field1 "
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        ", CAST(NULL AS STRING) AS job_principal_subject{%- endif %} "
        "{%- if dbt_bigquery_monitoring_variable_enable_reservation_group_path() %}"
        ", CAST(NULL AS STRING) AS reservation_group_path{%- endif %}"
    )


@pytest.mark.parametrize("jinja_var", [None, ""])
def test_build_columns_str_falls_back_to_column_name_when_jinja_var_empty_or_none(
    jinja_var,
):
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": jinja_var,
        },
    ]

    result = build_columns_str(columns)

    assert "dbt_bigquery_monitoring_variable_enable_job_principal_subject()" in result
    assert "dbt_bigquery_monitoring_variable_enable_None()" not in result


@pytest.mark.parametrize("jinja_var", [None, ""])
def test_build_columns_with_empty_values_falls_back_to_column_name_when_jinja_var_empty_or_none(
    jinja_var,
):
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": jinja_var,
        },
    ]

    result = build_columns_with_empty_values(columns)

    assert "dbt_bigquery_monitoring_variable_enable_job_principal_subject()" in result
    assert "dbt_bigquery_monitoring_variable_enable_None()" not in result


def test_build_columns_str_keeps_valid_commas_when_experimental_is_in_middle():
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
        {"name": "field3", "data_type": "INT64"},
    ]

    result = build_columns_str(columns)

    assert (
        result
        == "field1,\n"
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        "job_principal_subject,{%- endif %}\n"
        "field3"
    )


def test_build_columns_with_empty_values_keeps_valid_commas_with_middle_experimental():
    columns = [
        {"name": "field1", "data_type": "STRING"},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
        {"name": "field3", "data_type": "INT64"},
    ]

    result = build_columns_with_empty_values(columns)

    assert (
        result
        == "CAST(NULL AS STRING) AS field1, "
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        "CAST(NULL AS STRING) AS job_principal_subject, {%- endif %}"
        " CAST(NULL AS INT64) AS field3"
    )


def test_build_columns_str_all_experimental_avoids_leading_comma_when_first_disabled():
    columns = [
        {"name": "field1", "data_type": "STRING", "experimental": True},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
    ]

    result = build_columns_str(columns)

    assert (
        result
        == "{%- set has_columns = namespace(value=false) %}\n"
        "{%- if dbt_bigquery_monitoring_variable_enable_field1() %}"
        "{%- if has_columns.value %},{%- endif %}field1"
        "{%- set has_columns.value = true %}{%- endif %}\n"
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        "{%- if has_columns.value %},{%- endif %}job_principal_subject"
        "{%- set has_columns.value = true %}{%- endif %}"
    )


def test_build_columns_with_empty_values_all_experimental_avoids_leading_comma_when_first_disabled():
    columns = [
        {"name": "field1", "data_type": "STRING", "experimental": True},
        {
            "name": "job_principal_subject",
            "data_type": "STRING",
            "experimental": True,
            "jinja_var": "principal_subject",
        },
    ]

    result = build_columns_with_empty_values(columns)

    assert (
        result
        == "{%- set has_columns = namespace(value=false) %} "
        "{%- if dbt_bigquery_monitoring_variable_enable_field1() %}"
        "{%- if has_columns.value %}, {%- endif %}CAST(NULL AS STRING) AS field1"
        "{%- set has_columns.value = true %}{%- endif %} "
        "{%- if dbt_bigquery_monitoring_variable_enable_principal_subject() %}"
        "{%- if has_columns.value %}, {%- endif %}"
        "CAST(NULL AS STRING) AS job_principal_subject"
        "{%- set has_columns.value = true %}{%- endif %}"
    )


def test_extract_partitioning_key():
    # Test case 1: Partitioning key and clustering in paragraph format (working case)
    html_content = """
    <p>The underlying data is partitioned by the <code translate="no" dir="ltr">creation_time</code> column and clustered
    by <code translate="no" dir="ltr">project_id</code> and <code translate="no" dir="ltr">user_email</code>.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key == "creation_time"
    assert clustering_columns == ["project_id", "user_email"]

    # Test case 2: Partitioning key and clustering (different partition key)
    html_content = """
    <p>The underlying data is partitioned by the <code translate="no" dir="ltr">job_creation_time</code> column and clustered
    by <code translate="no" dir="ltr">project_id</code> and <code translate="no" dir="ltr">user_email</code>.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key == "job_creation_time"
    assert clustering_columns == ["project_id", "user_email"]

    # Test case 3: Only clustering, no partitioning (working case)
    html_content = """
    <p>The underlying data is clustered by <code translate="no" dir="ltr">project_id</code> and <code translate="no" dir="ltr">user_email</code>.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key is None
    assert clustering_columns == ["project_id", "user_email"]

    # Test case 4: Single clustering column (working case)
    html_content = """
    <p>The underlying data is clustered by <code translate="no" dir="ltr">project_id</code>.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key is None
    assert clustering_columns == ["project_id"]

    # Test case 5: No partitioning or clustering mentioned
    html_content = """
    <p>This is just some regular text without any partitioning or clustering information.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key is None
    assert clustering_columns == []

    # Test case 6: Special pattern matching for creation_time with project_id and user_email
    html_content = """
    <p>The table includes creation_time, project_id, and user_email columns.</p>
    <p>The underlying data is partitioned by the <code translate="no" dir="ltr">creation_time</code> column.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key == "creation_time"
    assert clustering_columns == ["project_id", "user_email"]

    # Test case 7: Special pattern matching for job_creation_time with project_id and user_email
    html_content = """
    <p>The table includes job_creation_time, project_id, and user_email columns.</p>
    <p>The underlying data is partitioned by the <code translate="no" dir="ltr">job_creation_time</code> column.</p>
    """
    soup = BeautifulSoup(html_content, "html.parser")
    partitioning_key, clustering_columns = extract_partitioning_key(soup)
    assert partitioning_key == "job_creation_time"
    assert clustering_columns == ["project_id", "user_email"]


def test_generate_sql_table_with_partitioning_key():
    # Test generate_sql function with partitioning key
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    partitioning_key = "creation_time"
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        partitioning_key=partitioning_key,
        enabled=True,
        tags=["test"],
    )
    with open(
        TESTS_DIR / "test_generate_sql_table_with_partitioning_key_expected.sql", "r"
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_table_with_custom_materialization():
    # Test generate_sql function with custom materialization and no project scoping
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=False,
        partitioning_key=None,
        materialization="view",
    )
    with open(
        TESTS_DIR / "test_generate_sql_table_with_custom_materialization_expected.sql",
        "r",
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_table_with_custom_materialization_and_project_scope():
    # Test generate_sql function with custom materialization and project scoping
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        partitioning_key=None,
        materialization="incremental",
    )
    with open(
        TESTS_DIR
        / "test_generate_sql_table_with_custom_materialization_and_project_scope_expected.sql",
        "r",
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_table_with_custom_materialization_and_partitioning():
    # Test generate_sql function with custom materialization, project scoping, and partitioning
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "data_type": "STRING", "description": "Field 3"},
    ]
    partitioning_key = "creation_time"
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        partitioning_key=partitioning_key,
        materialization="table",
    )
    with open(
        TESTS_DIR
        / "test_generate_sql_table_with_custom_materialization_and_partitioning_expected.sql",
        "r",
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_sql_table_with_enabled_false():
    # Test generate_sql function with enabled=false
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
        {"name": "field2", "data_type": "INTEGER", "description": "Field 2"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        enabled=False,
    )
    expected_config = "{{ config(materialized=dbt_bigquery_monitoring_materialization(), enabled=false) }}"
    assert expected_config in result


def test_generate_sql_table_with_tags_only():
    # Test generate_sql function with tags only
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        tags=["monitoring", "bigquery"],
    )
    expected_config = 'tags=["monitoring", "bigquery"]'
    assert expected_config in result


def test_generate_sql_table_with_enabled_and_tags():
    # Test generate_sql function with both enabled and tags
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        enabled=True,
        tags=["test", "development"],
    )
    # Check that both enabled and tags are in the config
    assert "enabled=true" in result
    assert 'tags=["test", "development"]' in result


def test_generate_sql_table_no_project_scope_with_enabled_tags():
    # Test that enabled and tags still work even without project scope
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=False,
        enabled=False,
        tags=["basic"],
    )
    # Should have a config block even without project scope
    assert "{{ config(" in result
    assert "enabled=false" in result
    assert 'tags=["basic"]' in result


def test_generate_yml():
    # Test generate_yml function with simple columns
    columns = [
        {"name": "field1", "type": "STRING", "description": "Field 1"},
        {"name": "field2", "type": "INTEGER", "description": "Field 2"},
        {"name": "field3", "type": "STRING", "description": "Field 3"},
    ]
    result = generate_yml("information_schema_test_table", columns)
    with open(TESTS_DIR / "test_generate_yml_expected.yml", "r") as file:
        expected = file.read()
        assert result == expected


def test_generate_yml_with_complex_columns():
    # Test generate_yml function with complex columns (including RECORD types)
    columns = [
        {"name": "column1", "type": "STRING", "description": "Column 1"},
        {
            "name": "column3",
            "type": "RECORD",
            "description": "column3.subcolumn1 : Subcolumn 1 of Column 3\ncolumn3.subcolumn2 : Subcolumn 2 of Column 3",
            "experimental": False,
        },
        {
            "name": "column4",
            "type": "RECORD",
            "description": "column4.subcolumn1 : Subcolumn 1 of Column 4",
            "experimental": False,
        },
    ]
    result = generate_yml("information_schema_test_table_with_complex_columns", columns)
    with open(
        TESTS_DIR / "test_generate_yml_with_complex_columns_expected.yml", "r"
    ) as file:
        expected = file.read()
        assert result == expected


def test_generate_yml_empty_columns():
    # Test generate_yml function with no columns
    columns = []
    result = generate_yml("information_schema_empty_table", columns)
    expected = """version: 2
models:
- name: information_schema_empty_table
  columns: []
"""
    assert result == expected


def test_generate_yml_special_characters_in_description():
    # Test generate_yml function with special characters in descriptions
    columns = [
        {
            "name": "special_field",
            "type": "STRING",
            "description": 'This field contains special characters: @#$%^&*()_+ and "quotes"',
        },
        {
            "name": "multiline_field",
            "type": "STRING",
            "description": "This is a\nmultiline description\nwith line breaks",
        },
    ]
    result = generate_yml("information_schema_special_table", columns)

    # Check that the result is valid YAML
    import yaml

    parsed = yaml.safe_load(result)
    assert parsed["version"] == 2
    assert len(parsed["models"]) == 1
    assert parsed["models"][0]["name"] == "information_schema_special_table"
    assert len(parsed["models"][0]["columns"]) == 2

    # Check specific field values
    columns_dict = {col["name"]: col for col in parsed["models"][0]["columns"]}
    assert (
        columns_dict["special_field"]["description"]
        == 'This field contains special characters: @#$%^&*()_+ and "quotes"'
    )
    assert (
        columns_dict["multiline_field"]["description"]
        == "This is a\nmultiline description\nwith line breaks"
    )


def test_generate_yml_integration_with_generate_files():
    # Test that generate_files creates proper YAML files
    # This is a mock test that doesn't actually make HTTP requests

    # Mock data that would normally come from parsing HTML
    test_columns = [
        {"name": "test_field1", "type": "STRING", "description": "Test field 1"},
        {"name": "test_field2", "type": "INTEGER", "description": "Test field 2"},
    ]

    # Test the generate_yml function with the same structure used in generate_files
    model_name = "information_schema_test_integration"
    result = generate_yml(model_name, test_columns)

    # Verify the structure
    import yaml

    parsed = yaml.safe_load(result)

    assert parsed["version"] == 2
    assert len(parsed["models"]) == 1

    model = parsed["models"][0]
    assert model["name"] == model_name
    assert len(model["columns"]) == 2

    # Verify column structure
    columns = {col["name"]: col for col in model["columns"]}
    assert "test_field1" in columns
    assert "test_field2" in columns
    assert columns["test_field1"]["data_type"] == "STRING"
    assert columns["test_field1"]["description"] == "Test field 1"
    assert columns["test_field2"]["data_type"] == "INTEGER"
    assert columns["test_field2"]["description"] == "Test field 2"


def test_yml_indentation_format():
    # Test that the YAML output has proper indentation (2 spaces)
    columns = [
        {"name": "field1", "type": "STRING", "description": "Field 1"},
        {"name": "field2", "type": "INTEGER", "description": "Field 2"},
    ]
    result = generate_yml("test_model", columns)

    lines = result.split("\n")

    # Check specific indentation patterns
    assert lines[0] == "version: 2"  # No indentation for top level
    assert lines[1] == "models:"  # No indentation for top level
    assert lines[2] == "- name: test_model"  # No leading spaces for list item
    assert lines[3] == "  columns:"  # 2 spaces
    assert lines[4] == "  - name: field1"  # 2 spaces for nested list item
    assert lines[5] == "    description: Field 1"  # 4 spaces for nested content
    assert lines[6] == "    data_type: STRING"  # 4 spaces for nested content


def test_yml_special_characters_handling():
    # Test that YAML properly handles special characters and multiline descriptions
    columns = [
        {
            "name": "special_chars",
            "type": "STRING",
            "description": 'Field with special chars: @#$%^&*()_+ and "quotes"',
        },
        {
            "name": "multiline_desc",
            "type": "STRING",
            "description": "Line 1\nLine 2\nLine 3",
        },
    ]
    result = generate_yml("test_special", columns)

    # Parse the YAML to ensure it's valid
    import yaml

    parsed = yaml.safe_load(result)

    # Verify the special characters and multiline content are preserved
    columns_dict = {col["name"]: col for col in parsed["models"][0]["columns"]}

    assert (
        columns_dict["special_chars"]["description"]
        == 'Field with special chars: @#$%^&*()_+ and "quotes"'
    )
    assert columns_dict["multiline_desc"]["description"] == "Line 1\nLine 2\nLine 3"


def test_generate_sql_config_parameter_order():
    # Test that config parameters appear in the expected order:
    # materialized, enabled, tags, partition_by, partition_expiration_days
    columns = [
        {"name": "field1", "data_type": "STRING", "description": "Field 1"},
    ]
    result = generate_sql(
        "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        columns,
        "jobs",
        "jobs.admin",
        "table",
        has_project_id_scope=True,
        partitioning_key="creation_time",
        enabled=True,
        tags=["test", "monitoring"],
    )

    # Find the config line
    config_line = None
    for line in result.split("\n"):
        if line.strip().startswith("{{ config("):
            config_line = line.strip()
            break

    assert config_line is not None
    # Check that the parameters appear in the expected order
    materialized_pos = config_line.find("materialized=")
    enabled_pos = config_line.find("enabled=")
    tags_pos = config_line.find("tags=")
    partition_pos = config_line.find("partition_by=")

    # All should be found
    assert materialized_pos != -1
    assert enabled_pos != -1
    assert tags_pos != -1
    assert partition_pos != -1

    # Check order: materialized < enabled < tags < partition_by
    assert materialized_pos < enabled_pos
    assert enabled_pos < tags_pos
    assert tags_pos < partition_pos


def test_update_column_list_with_field_mappings():
    # Test field mappings work correctly
    columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
        },
        {
            "name": "secondaryLocation",
            "type": "STRING",
            "description": "Secondary location",
        },
        {
            "name": "originalPrimaryLocation",
            "type": "STRING",
            "description": "Original primary location",
        },
        {"name": "normalColumn", "type": "STRING", "description": "A normal column"},
    ]

    field_mappings = {
        "primaryLocation": "primary_location",
        "secondaryLocation": "secondary_location",
        "originalPrimaryLocation": "original_primary_location",
    }

    result = update_column_list(
        columns, exclude_columns=[], field_mappings=field_mappings
    )

    expected_columns = [
        {
            "name": "primary_location",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "secondary_location",
            "type": "STRING",
            "description": "Secondary location",
            "experimental": False,
        },
        {
            "name": "original_primary_location",
            "type": "STRING",
            "description": "Original primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]

    assert result == expected_columns


def test_update_column_list_with_field_mappings_and_exclusions():
    # Test field mappings work with column exclusions
    columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
        },
        {"name": "excludeMe", "type": "STRING", "description": "Column to exclude"},
        {"name": "normalColumn", "type": "STRING", "description": "A normal column"},
    ]

    field_mappings = {
        "primaryLocation": "primary_location",
    }

    exclude_columns = ["excludeme"]  # Note: exclusion is case-insensitive

    result = update_column_list(
        columns, exclude_columns=exclude_columns, field_mappings=field_mappings
    )

    expected_columns = [
        {
            "name": "primary_location",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]

    assert result == expected_columns


def test_update_column_list_with_field_mappings_and_struct_columns():
    # Test field mappings work with struct columns (nested columns)
    columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
        },
        {
            "name": "struct_col.sub1",
            "type": "STRING",
            "description": "Struct subcolumn 1",
        },
        {
            "name": "struct_col.sub2",
            "type": "INTEGER",
            "description": "Struct subcolumn 2",
        },
        {"name": "normalColumn", "type": "STRING", "description": "A normal column"},
    ]

    field_mappings = {
        "primaryLocation": "primary_location",
    }

    result = update_column_list(
        columns, exclude_columns=[], field_mappings=field_mappings
    )

    expected_columns = [
        {
            "name": "primary_location",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
        {
            "name": "struct_col",
            "type": "RECORD",
            "description": "struct_col.sub1 : Struct subcolumn 1\nstruct_col.sub2 : Struct subcolumn 2",
            "experimental": False,
        },
    ]

    assert result == expected_columns


def test_update_column_list_struct_column_sets_experimental_and_jinja_var_override():
    columns = [
        {
            "name": "struct_col.sub1",
            "type": "STRING",
            "description": "Struct subcolumn 1",
        },
        {
            "name": "struct_col.sub2",
            "type": "INTEGER",
            "description": "Struct subcolumn 2",
        },
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        experimental_columns=["struct_col"],
        experimental_variable_overrides={"STRUCT_COL": "struct_var"},
    )

    assert result == [
        {
            "name": "struct_col",
            "type": "RECORD",
            "description": "struct_col.sub1 : Struct subcolumn 1\nstruct_col.sub2 : Struct subcolumn 2",
            "experimental": True,
            "jinja_var": "struct_var",
        }
    ]


def test_update_column_list_field_mappings_none():
    # Test that None field_mappings parameter works correctly (backward compatibility)
    columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]

    result = update_column_list(columns, exclude_columns=[], field_mappings=None)

    # Without field mappings, column names should remain unchanged
    expected_columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]

    assert result == expected_columns


def test_update_column_list_field_mappings_empty():
    # Test that empty field_mappings dict works correctly
    columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
        },
        {"name": "normalColumn", "type": "STRING", "description": "A normal column"},
    ]

    result = update_column_list(columns, exclude_columns=[], field_mappings={})

    # With empty field mappings, column names should remain unchanged
    expected_columns = [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]

    assert result == expected_columns


def test_update_column_list_with_field_mappings_case_insensitive():
    columns = [
        {"name": "PrimaryLocation", "type": "STRING", "description": "Primary location"},
        {"name": "normalColumn", "type": "STRING", "description": "A normal column"},
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        field_mappings={"primarylocation": "primary_location"},
    )

    assert result == [
        {
            "name": "primary_location",
            "type": "STRING",
            "description": "Primary location",
            "experimental": False,
        },
        {
            "name": "normalColumn",
            "type": "STRING",
            "description": "A normal column",
            "experimental": False,
        },
    ]


def test_update_column_list_does_not_mutate_input_columns():
    columns = [
        {"name": "primaryLocation", "type": "STRING", "description": "Primary location"},
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        field_mappings={"PRIMARYLOCATION": "primary_location"},
        type_overrides={"PRIMARY_LOCATION": "GEOGRAPHY"},
    )

    assert columns == [
        {
            "name": "primaryLocation",
            "type": "STRING",
            "description": "Primary location",
        }
    ]
    assert result == [
        {
            "name": "primary_location",
            "type": "GEOGRAPHY",
            "description": "Primary location",
            "experimental": False,
        }
    ]


def test_update_column_list_with_type_overrides_case_insensitive():
    columns = [
        {"name": "columnOne", "type": "STRING", "description": "Column one"},
        {"name": "columnTwo", "type": "INTEGER", "description": "Column two"},
    ]

    type_overrides = {
        "COLUMNONE": "BYTES",
        "columntwo": "NUMERIC",
    }

    result = update_column_list(columns, exclude_columns=[], type_overrides=type_overrides)

    assert result == [
        {
            "name": "columnOne",
            "type": "BYTES",
            "description": "Column one",
            "experimental": False,
        },
        {
            "name": "columnTwo",
            "type": "NUMERIC",
            "description": "Column two",
            "experimental": False,
        },
    ]


def test_update_column_list_with_type_overrides_after_field_mappings():
    columns = [
        {"name": "primaryLocation", "type": "STRING", "description": "Primary location"},
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        field_mappings={"primaryLocation": "primary_location"},
        type_overrides={"PRIMARY_LOCATION": "GEOGRAPHY"},
    )

    assert result == [
        {
            "name": "primary_location",
            "type": "GEOGRAPHY",
            "description": "Primary location",
            "experimental": False,
        }
    ]


def test_update_column_list_sets_jinja_var_from_experimental_override():
    columns = [
        {
            "name": "job_principal_subject",
            "type": "STRING",
            "description": "Principal subject",
        },
        {
            "name": "non_experimental",
            "type": "STRING",
            "description": "Not experimental",
        },
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        experimental_columns=["job_principal_subject"],
        experimental_variable_overrides={"job_principal_subject": "principal_subject"},
    )

    assert result[0]["experimental"] is True
    assert result[0]["jinja_var"] == "principal_subject"
    assert result[1]["experimental"] is False
    assert "jinja_var" not in result[1]


def test_update_column_list_experimental_override_case_insensitive():
    columns = [
        {
            "name": "Job_Principal_Subject",
            "type": "STRING",
            "description": "Principal subject",
        }
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        experimental_columns=["job_principal_subject"],
        experimental_variable_overrides={"JOB_PRINCIPAL_SUBJECT": "principal_subject"},
    )

    assert result[0]["experimental"] is True
    assert result[0]["jinja_var"] == "principal_subject"


def test_update_column_list_sets_experimental_from_experimental_columns():
    columns = [
        {
            "name": "Job_Principal_Subject",
            "type": "STRING",
            "description": "Principal subject",
        },
        {
            "name": "regular_column",
            "type": "STRING",
            "description": "Regular",
        },
    ]

    result = update_column_list(
        columns,
        exclude_columns=[],
        experimental_columns=["job_principal_subject"],
        experimental_variable_overrides={"JOB_PRINCIPAL_SUBJECT": "principal_subject"},
    )

    assert result[0]["experimental"] is True
    assert result[0]["jinja_var"] == "principal_subject"
    assert result[1]["experimental"] is False
    assert "jinja_var" not in result[1]


def test_generate_all_passes_type_overrides(monkeypatch):
    captured_calls = []

    def fake_generate_files(*args):
        captured_calls.append(args)

    monkeypatch.setattr(
        documentation_parser,
        "pages_to_process",
        {
            "test_key": {
                "dir": "test_dir",
                "url": "https://example.com",
                "type_overrides": {"column_name": "NUMERIC"},
            }
        },
    )
    monkeypatch.setattr(documentation_parser, "generate_files", fake_generate_files)

    documentation_parser.generate_all()

    assert len(captured_calls) == 1
    assert captured_calls[0][-1] == {"column_name": "NUMERIC"}


def test_generate_all_passes_experimental_columns_and_overrides(monkeypatch):
    captured_calls = []

    def fake_generate_files(
        filename,
        dir,
        url,
        exclude_columns,
        experimental_columns,
        override_table_name,
        type,
        materialization=None,
        enabled=None,
        tags=None,
        field_mappings=None,
        experimental_variable_overrides=None,
        type_overrides=None,
    ):
        captured_calls.append(
            {
                "experimental_columns": experimental_columns,
                "experimental_variable_overrides": experimental_variable_overrides,
            }
        )

    monkeypatch.setattr(
        documentation_parser,
        "pages_to_process",
        {
            "test_key": {
                "dir": "test_dir",
                "url": "https://example.com",
                "experimental_columns": ["job_principal_subject"],
                "experimental_variable_overrides": {
                    "job_principal_subject": "principal_subject"
                },
            }
        },
    )
    monkeypatch.setattr(documentation_parser, "generate_files", fake_generate_files)

    documentation_parser.generate_all()

    assert len(captured_calls) == 1
    assert captured_calls[0]["experimental_columns"] == ["job_principal_subject"]
    assert captured_calls[0]["experimental_variable_overrides"] == {
        "job_principal_subject": "principal_subject"
    }


def test_generate_for_key_passes_type_overrides(monkeypatch):
    captured_calls = []

    def fake_generate_files(*args):
        captured_calls.append(args)

    monkeypatch.setattr(
        documentation_parser,
        "pages_to_process",
        {
            "test_key": {
                "dir": "test_dir",
                "url": "https://example.com",
                "type_overrides": {"column_name": "BIGNUMERIC"},
            }
        },
    )
    monkeypatch.setattr(documentation_parser, "generate_files", fake_generate_files)

    documentation_parser.generate_for_key("test_key")

    assert len(captured_calls) == 1
    assert captured_calls[0][-1] == {"column_name": "BIGNUMERIC"}


def test_generate_for_key_passes_experimental_columns_and_overrides(monkeypatch):
    captured_calls = []

    def fake_generate_files(
        filename,
        dir,
        url,
        exclude_columns,
        experimental_columns,
        override_table_name,
        type,
        materialization=None,
        enabled=None,
        tags=None,
        field_mappings=None,
        experimental_variable_overrides=None,
        type_overrides=None,
    ):
        captured_calls.append(
            {
                "experimental_columns": experimental_columns,
                "experimental_variable_overrides": experimental_variable_overrides,
            }
        )

    monkeypatch.setattr(
        documentation_parser,
        "pages_to_process",
        {
            "test_key": {
                "dir": "test_dir",
                "url": "https://example.com",
                "experimental_columns": ["reservation_group_path"],
                "experimental_variable_overrides": {
                    "reservation_group_path": "reservation_path"
                },
            }
        },
    )
    monkeypatch.setattr(documentation_parser, "generate_files", fake_generate_files)

    documentation_parser.generate_for_key("test_key")

    assert len(captured_calls) == 1
    assert captured_calls[0]["experimental_columns"] == ["reservation_group_path"]
    assert captured_calls[0]["experimental_variable_overrides"] == {
        "reservation_group_path": "reservation_path"
    }


def test_generate_files_passes_experimental_to_generate_sql(
    monkeypatch, tmp_path
):
    captured_kwargs = {}

    class MockResponse:
        def __init__(self, text):
            self.text = text

        def raise_for_status(self):
            pass

    def fake_get(_url, timeout):
        return MockResponse(
            """
<html><body>
<table>
  <tr><th>Name</th><th>Type</th><th>Description</th></tr>
  <tr><td>field1</td><td>STRING</td><td>Field 1</td></tr>
  <tr><td>experimental_field</td><td>INT64</td><td>Experimental field</td></tr>
</table>
<td><code>region-us.INFORMATION_SCHEMA.TEST_TABLE</code></td>
</body></html>
"""
        )

    def fake_generate_sql(*args):
        captured_kwargs["columns"] = args[1]
        return "SELECT 1"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(documentation_parser.requests, "get", fake_get)
    monkeypatch.setattr(documentation_parser, "generate_sql", fake_generate_sql)

    documentation_parser.generate_files(
        filename="test_file",
        dir="test_dir",
        url="https://example.com",
        exclude_columns=[],
        experimental_columns=["experimental_field"],
        override_table_name=None,
        type="table",
    )

    assert captured_kwargs["columns"][1]["experimental"] is True
