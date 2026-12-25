# Generates the model without materialized=, so that dbt picks its default (a view)
DBT_DEFAULT_MATERIALIZATION = "dbt_default"

pages_to_process = {
    # Access Control
    "object_privileges": {
        "dir": "access_control",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-object-privileges",
        "exclude_columns": ["privlege_type"],
        "materialization": "ephemeral",
    },
    # needs roles that the package doesn't ask for (data owner, admin or security admin)
    "row_access_policies": {
        "dir": "access_control",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-row-access-policies",
        "enabled": False,
    },
    # AI indexes (preview, dataset qualifier only)
    "ai_indexes": {
        "type": "dataset",
        "enabled": False,
        "dir": "ai_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-ai-indexes",
        "type_overrides": {
            "index_status": "STRUCT<index_state STRING, message STRING>"
        },
    },
    "ai_index_columns": {
        "type": "dataset",
        "enabled": False,
        "dir": "ai_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-ai-index-columns",
    },
    # BI Engine
    "bi_capacities": {
        "dir": "bi_engine",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-bi-capacities",
    },
    "bi_capacity_changes": {
        "dir": "bi_engine",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-bi-capacity-changes",
    },
    # configuration
    "effective_project_options": {
        "dir": "configuration",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-effective-project-options",
        "materialization": "dbt_bigquery_monitoring_configuration_materialization()",
    },
    # Organization views are not project-scoped: the package's project mode must not
    # rewrite them to `project.region-*.INFORMATION_SCHEMA`.
    "organization_options": {
        "dir": "configuration",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-organization-options",
        "materialization": DBT_DEFAULT_MATERIALIZATION,
    },
    "organization_options_changes": {
        "dir": "configuration",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-organization-options-changes",
        "materialization": DBT_DEFAULT_MATERIALIZATION,
    },
    "project_options": {
        "dir": "configuration",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-project-options",
        "materialization": "dbt_bigquery_monitoring_configuration_materialization()",
    },
    "project_options_changes": {
        "dir": "configuration",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-project-options-changes",
        "materialization": "dbt_bigquery_monitoring_configuration_materialization()",
    },
    # datasets
    "schemata_options": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-datasets-schemata-options",
    },
    "schemata": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-datasets-schemata",
    },
    "schemata_links": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-datasets-schemata-links",
        "type_overrides": {"linked_schema_catalog_number": "INT64"},
    },
    "shared_dataset_usage": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-shared-dataset-usage",
        "experimental_columns": ["job_principal_subject"],
        "experimental_variable_overrides": {
            "job_principal_subject": "principal_subject",
        },
    },
    "schemata_replicas": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-schemata-replicas",
    },
    "schemata_replicas_by_failover_reservation": {
        "dir": "datasets",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-schemata-replicas-by-failover-reservation",
    },
    # Graphs
    "property_graphs": {
        "dir": "graphs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-property-graphs",
    },
    # Jobs
    "jobs": {
        "dir": "jobs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_by_project": {
        "dir": "jobs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs",
        "override_table_name": "JOBS_BY_PROJECT",
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_by_user": {
        "dir": "jobs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-by-user",
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "jobs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-by-folder",
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "jobs",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-by-organization",
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query",
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    # jobs timeline
    "jobs_timeline": {
        "dir": "jobs_timeline",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-timeline",
        "type_overrides": {"period_shuffle_ram_usage_ratio": "FLOAT64"},
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_timeline_by_user": {
        "dir": "jobs_timeline",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-timeline-by-user",
        "type_overrides": {"period_shuffle_ram_usage_ratio": "FLOAT64"},
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_timeline_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "jobs_timeline",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-timeline-by-folder",
        "type_overrides": {"period_shuffle_ram_usage_ratio": "FLOAT64"},
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    "jobs_timeline_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "jobs_timeline",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-jobs-timeline-by-organization",
        "type_overrides": {"period_shuffle_ram_usage_ratio": "FLOAT64"},
        "experimental_columns": [
            "total_services_sku_slot_ms",
            "principal_subject",
            "materialized_view_statistics",
            "reservation_group_path",
        ],
        "exclude_columns": [
            "query_info.resource_warning",
            "query_info.query_hashes.normalized_literals",
            "query_info.performance_insights",
            "query_info.optimization_details",
            "folder_numbers",
        ],
    },
    # recommendations and insights
    "insights": {
        "dir": "recommendations_and_insights",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-insights",
        "type_overrides": {
            "target_resources": "ARRAY<STRING>",
            "associated_recommendation_ids": "ARRAY<STRING>",
        },
    },
    "recommendations": {
        "dir": "recommendations_and_insights",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-recommendations",
        "type_overrides": {
            "target_resources": "ARRAY<STRING>",
            "associated_insight_ids": "ARRAY<STRING>",
        },
    },
    "recommendations_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "recommendations_and_insights",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-recommendations-by-org",
        "type_overrides": {
            "target_resources": "ARRAY<STRING>",
            "associated_insight_ids": "ARRAY<STRING>",
        },
    },
    # reservations
    "assignments": {
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-assignments",
    },
    "assignment_changes": {
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-assignments-changes",
    },
    "capacity_commitments": {
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-capacity-commitments",
    },
    "capacity_commitment_changes": {
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-capacity-commitment-changes",
    },
    # preview, not available in every region
    "failover_history": {
        "enabled": False,
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-failover-history",
    },
    "reservations": {
        "field_mappings": {
            "primaryLocation": "primary_location",
            "secondaryLocation": "secondary_location",
            "originalPrimaryLocation": "original_primary_location",
        },
        "experimental_columns": ["reservation_group_path"],
        "type_overrides": {"reservation_group_path": "ARRAY<STRING>"},
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-reservations",
    },
    "reservation_changes": {
        "field_mappings": {
            "primaryLocation": "primary_location",
            "secondaryLocation": "secondary_location",
            "originalPrimaryLocation": "original_primary_location",
        },
        "experimental_columns": ["reservation_group_path"],
        "type_overrides": {"reservation_group_path": "ARRAY<STRING>"},
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-reservation-changes",
    },
    "reservations_timeline": {
        "experimental_columns": ["reservation_group_path"],
        "type_overrides": {"reservation_group_path": "ARRAY<STRING>"},
        "dir": "reservations",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-reservation-timeline",
    },
    # Routines
    "parameters": {
        "dir": "routines",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-parameters",
        "type_overrides": {"ordinal_position": "INT64"},
    },
    "routines": {
        "dir": "routines",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-routines",
        "project-prefix": False,
    },
    "routine_options": {
        "dir": "routines",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-routine-options",
    },
    # search indexes
    "search_indexes": {
        "type": "dataset",
        "dir": "search_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-indexes",
    },
    "search_index_columns": {
        "type": "dataset",
        "dir": "search_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-index-columns",
    },
    "search_index_column_options": {
        "type": "dataset",
        "dir": "search_indexes",
        "field_mappings": {
            "column_name": "index_column_name",
        },
        "url": "https://cloud.google.com/bigquery/docs/information-schema-index-column-options",
    },
    "search_index_options": {
        "type": "dataset",
        "dir": "search_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-index-options",
    },
    "search_indexes_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "search_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-indexes-by-organization",
    },
    # preview
    "search_index_storage_usage_timeline_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "search_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-search-index-storage-usage-by-folder",
    },
    # sessions
    "sessions_by_project": {
        "dir": "sessions",
        "experimental_columns": ["principal_subject"],
        "url": "https://cloud.google.com/bigquery/docs/information-schema-sessions-by-project",
    },
    "sessions_by_user": {
        "dir": "sessions",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-sessions-by-user",
        "experimental_columns": ["principal_subject"],
    },
    # streaming
    "streaming_timeline": {
        "dir": "streaming",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-streaming",
    },
    "streaming_timeline_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "streaming",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-streaming-by-folder",
    },
    "streaming_timeline_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "streaming",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-streaming-by-organization",
    },
    # tables
    "columns": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-columns",
    },
    "column_field_paths": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-column-field-paths",
    },
    "constraint_column_usage": {
        "type": "dataset",
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-constraint-column-usage",
    },
    "key_column_usage": {
        "type": "dataset",
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-key-column-usage",
    },
    # partitions is per dataset
    "partitions": {
        "type": "dataset",
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-partitions",
    },
    "tables": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-tables",
    },
    "table_options": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-options",
    },
    "table_constraints": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-constraints",
    },
    "table_snapshots": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-snapshots",
    },
    "table_storage": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage",
    },
    "table_storage_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage-by-folder",
    },
    "table_storage_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage-by-organization",
    },
    "table_storage_usage_timeline": {
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage-usage",
    },
    "table_storage_usage_timeline_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage-usage-by-folder",
    },
    "table_storage_usage_timeline_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "tables",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-table-storage-usage-by-organization",
    },
    # vector indexes
    "vector_indexes": {
        "dir": "vector_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-vector-indexes",
    },
    "vector_index_columns": {
        "dir": "vector_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-vector-index-columns",
    },
    "vector_index_options": {
        "dir": "vector_indexes",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-vector-index-options",
    },
    # views
    "views": {
        "dir": "views",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-views",
    },
    "materialized_views": {
        "dir": "views",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-materialized-views",
    },
    # Write API
    "write_api_timeline": {
        "dir": "write_api",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-write-api",
    },
    "write_api_timeline_by_folder": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-folder"],
        "enabled": False,
        "dir": "write_api",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-write-api-by-folder",
    },
    "write_api_timeline_by_organization": {
        "tags": ["dbt-bigquery-monitoring-information-schema-by-organization"],
        "enabled": False,
        "dir": "write_api",
        "url": "https://cloud.google.com/bigquery/docs/information-schema-write-api-by-organization",
    },
}
