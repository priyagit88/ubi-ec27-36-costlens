"""Provider A export: loosely imitates the AWS Cost and Usage Report (CUR) CSV layout.

Column names use the CUR "category/ColumnName" style on purpose, so the Silver step has to map a
genuinely different schema to FOCUS. Values are synthetic.
"""

from datetime import timedelta
from pathlib import Path

import pandas as pd

from pipelines.generator.catalog import COST_CENTERS, PROVIDERS
from pipelines.generator.charges import ChargeLine
from pipelines.generator.config import GeneratorConfig
from pipelines.generator.injection import prepare_lines

# Short AWS-style product codes per service category.
PRODUCT_CODE = {
    "compute": "AmazonEC2",
    "database": "AmazonRDS",
    "storage": "AmazonS3",
    "serverless": "AWSLambda",
    "containers": "AmazonEKS",
    "cdn": "AmazonCloudFront",
    "nosql": "AmazonDynamoDB",
    "cache": "AmazonElastiCache",
}

AWS_COLUMNS = [
    "identity/LineItemId",
    "bill/PayerAccountId",
    "lineItem/UsageAccountId",
    "lineItem/LineItemType",
    "lineItem/UsageStartDate",
    "lineItem/UsageEndDate",
    "lineItem/ProductCode",
    "product/ProductName",
    "product/region",
    "lineItem/ResourceId",
    "lineItem/UsageType",
    "lineItem/UsageAmount",
    "pricing/unit",
    "lineItem/UnblendedCost",
    "lineItem/NetUnblendedCost",
    "lineItem/CurrencyCode",
    "resourceTags/user:team",
    "resourceTags/user:environment",
    "resourceTags/user:cost-center",
]

_ISO = "%Y-%m-%dT%H:%M:%SZ"


def _usage_type(line: ChargeLine) -> str:
    """AWS-style usage type, e.g. 'BoxUsage:m5.large' or 'DataTransfer-Out-Bytes'."""
    if line.charge_type == "Usage":
        if line.resource.size:
            return f"BoxUsage:{line.resource.size}"
        return f"{line.resource.service.category}-Usage"
    if line.charge_type == "DataTransfer":
        return "DataTransfer-Out-Bytes"
    if line.charge_type == "Backup":
        return "BackupUsage-ByteHrs"
    return "Requests-Tier1"


def to_aws_rows(
    lines: list[ChargeLine], account_id: str, untagged_ids: frozenset[str] = frozenset()
) -> pd.DataFrame:
    rows = []
    for line in lines:
        r = line.resource
        tagged = r.resource_id not in untagged_ids   # untagged resources get empty tag columns
        rows.append(
            {
                "identity/LineItemId": line.line_id,
                "bill/PayerAccountId": account_id,
                "lineItem/UsageAccountId": account_id,
                "lineItem/LineItemType": "Usage",
                "lineItem/UsageStartDate": line.day.strftime(_ISO),
                "lineItem/UsageEndDate": (line.day + timedelta(days=1)).strftime(_ISO),
                "lineItem/ProductCode": PRODUCT_CODE[r.service.category],
                "product/ProductName": r.service.name,
                "product/region": r.region,
                "lineItem/ResourceId": r.resource_id,
                "lineItem/UsageType": _usage_type(line),
                "lineItem/UsageAmount": line.usage_quantity,
                "pricing/unit": line.usage_unit,
                "lineItem/UnblendedCost": line.billed_cost,
                "lineItem/NetUnblendedCost": line.effective_cost,
                "lineItem/CurrencyCode": "USD",
                "resourceTags/user:team": r.team if tagged else "",
                "resourceTags/user:environment": r.environment if tagged else "",
                "resourceTags/user:cost-center": COST_CENTERS[r.team] if tagged else "",
            }
        )
    return pd.DataFrame(rows, columns=AWS_COLUMNS)


def write_aws_export(cfg: GeneratorConfig, out_dir: Path) -> Path:
    """Generate the provider A billing export CSV and return its path."""
    lines, untagged_ids = prepare_lines("aws", cfg)
    df = to_aws_rows(lines, PROVIDERS["aws"].account_id, untagged_ids)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"aws_cur_{cfg.start_date}_{cfg.end_date}.csv"
    df.to_csv(path, index=False)
    return path
