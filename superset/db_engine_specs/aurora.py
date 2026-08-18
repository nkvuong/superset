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
from superset.db_engine_specs.base import DatabaseCategory
from superset.db_engine_specs.mysql import MySQLEngineSpec
from superset.db_engine_specs.postgres import PostgresEngineSpec

AURORA_CATEGORIES = [
    DatabaseCategory.CLOUD_AWS,
    DatabaseCategory.TRADITIONAL_RDBMS,
    DatabaseCategory.HOSTED_OPEN_SOURCE,
]
AURORA_HOMEPAGE_URL = "https://aws.amazon.com/rds/aurora/"
AURORA_LOGO = "aws-aurora.jpg"
AURORA_DATA_API_PACKAGES = ["preset-sqlalchemy-aurora-data-api"]
AURORA_DATA_API_PARAMETERS = {
    "aws_access_id": "AWS Access Key ID",
    "aws_secret_access_key": "AWS Secret Access Key",
    "database_name": "Aurora database name",
    "aurora_cluster_arn": "ARN of the Aurora cluster",
    "secret_arn": "ARN of the Secrets Manager secret holding the credentials",
    "region_name": "AWS region of the cluster, e.g. us-east-1",
}


class AuroraMySQLDataAPI(MySQLEngineSpec):
    """Amazon Aurora MySQL via the Data API.

    Note: Documentation is in MySQLEngineSpec's compatible_databases section.
    This spec exists for runtime support of the auroradataapi driver.
    """

    engine = "mysql"
    default_driver = "auroradataapi"
    engine_name = "Aurora MySQL (Data API)"
    sqlalchemy_uri_placeholder = (
        "mysql+auroradataapi://{aws_access_id}:{aws_secret_access_key}@/"
        "{database_name}?"
        "aurora_cluster_arn={aurora_cluster_arn}&"
        "secret_arn={secret_arn}&"
        "region_name={region_name}"
    )

    metadata = {
        "description": (
            "Amazon Aurora MySQL accessed through the RDS Data API, which proxies "
            "queries over HTTPS instead of a database connection."
        ),
        "logo": AURORA_LOGO,
        "homepage_url": AURORA_HOMEPAGE_URL,
        "categories": AURORA_CATEGORIES,
        "pypi_packages": AURORA_DATA_API_PACKAGES,
        "connection_string": (
            "mysql+auroradataapi://{aws_access_id}:{aws_secret_access_key}@/"
            "{database_name}?aurora_cluster_arn={aurora_cluster_arn}&"
            "secret_arn={secret_arn}&region_name={region_name}"
        ),
        "default_port": 3306,
        "parameters": AURORA_DATA_API_PARAMETERS,
        "notes": (
            "The Data API requires no port or host: the cluster is addressed by ARN. "
            "Documentation is consolidated in the MySQL spec."
        ),
        "warnings": [
            "Requires the RDS Data API to be enabled on the Aurora cluster.",
        ],
    }


class AuroraPostgresDataAPI(PostgresEngineSpec):
    """Amazon Aurora PostgreSQL via the Data API.

    Note: Documentation is in PostgresEngineSpec's compatible_databases section.
    This spec exists for runtime support of the auroradataapi driver.
    """

    engine = "postgresql"
    default_driver = "auroradataapi"
    engine_name = "Aurora PostgreSQL (Data API)"
    sqlalchemy_uri_placeholder = (
        "postgresql+auroradataapi://{aws_access_id}:{aws_secret_access_key}@/"
        "{database_name}?"
        "aurora_cluster_arn={aurora_cluster_arn}&"
        "secret_arn={secret_arn}&"
        "region_name={region_name}"
    )

    metadata = {
        "description": (
            "Amazon Aurora PostgreSQL accessed through the RDS Data API, which "
            "proxies queries over HTTPS instead of a database connection."
        ),
        "logo": AURORA_LOGO,
        "homepage_url": AURORA_HOMEPAGE_URL,
        "categories": AURORA_CATEGORIES,
        "pypi_packages": AURORA_DATA_API_PACKAGES,
        "connection_string": (
            "postgresql+auroradataapi://{aws_access_id}:{aws_secret_access_key}@/"
            "{database_name}?aurora_cluster_arn={aurora_cluster_arn}&"
            "secret_arn={secret_arn}&region_name={region_name}"
        ),
        "default_port": 5432,
        "parameters": AURORA_DATA_API_PARAMETERS,
        "notes": (
            "The Data API requires no port or host: the cluster is addressed by ARN. "
            "Documentation is consolidated in the PostgreSQL spec."
        ),
        "warnings": [
            "Requires the RDS Data API to be enabled on the Aurora cluster.",
        ],
    }


class AuroraMySQLEngineSpec(MySQLEngineSpec):
    """
    Aurora MySQL engine spec.

    IAM authentication is handled by the parent MySQLEngineSpec via
    the aws_iam config in encrypted_extra.
    """

    engine = "mysql"
    engine_name = "Aurora MySQL"
    default_driver = "mysqldb"

    metadata = {
        "description": (
            "Amazon Aurora MySQL is a fully managed, MySQL-compatible relational "
            "database built for the cloud."
        ),
        "logo": AURORA_LOGO,
        "homepage_url": AURORA_HOMEPAGE_URL,
        "categories": AURORA_CATEGORIES,
        "pypi_packages": ["mysqlclient"],
        "connection_string": ("mysql://{username}:{password}@{host}:{port}/{database}"),
        "default_port": 3306,
        "notes": (
            "Uses the MySQL driver. IAM authentication is configured through the "
            "aws_iam key in the database's encrypted extra."
        ),
    }


class AuroraPostgresEngineSpec(PostgresEngineSpec):
    """
    Aurora PostgreSQL engine spec.

    IAM authentication is handled by the parent PostgresEngineSpec via
    the aws_iam config in encrypted_extra.
    """

    engine = "postgresql"
    engine_name = "Aurora PostgreSQL"
    default_driver = "psycopg2"

    metadata = {
        "description": (
            "Amazon Aurora PostgreSQL is a fully managed, PostgreSQL-compatible "
            "relational database built for the cloud."
        ),
        "logo": AURORA_LOGO,
        "homepage_url": AURORA_HOMEPAGE_URL,
        "categories": AURORA_CATEGORIES,
        "pypi_packages": ["psycopg2-binary"],
        "connection_string": (
            "postgresql://{username}:{password}@{host}:{port}/{database}"
        ),
        "default_port": 5432,
        "notes": (
            "Uses the PostgreSQL driver. IAM authentication is configured through "
            "the aws_iam key in the database's encrypted extra."
        ),
    }
