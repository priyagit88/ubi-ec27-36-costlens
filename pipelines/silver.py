"""Silver layer: map both providers' raw Bronze CSVs to one FOCUS-aligned table (FR-M02).

FOCUS (FinOps Open Cost and Usage Specification, https://focus.finops.org/) gives every provider the
same column names. Columns starting with "x_" are our own additions (the FOCUS convention for
custom columns).

Output (decisions.md D-027):
    silver/billing_focus/provider=<p>/period=<start>_<end>/part.parquet
The partition is replaced on every run, so re-running never duplicates rows.

    python -m pipelines.silver --start 2026-09-01 --end 2026-11-29 --providers aws,azure
"""

import argparse
import hashlib
import io
import json
import re
from datetime import date

import pandas as pd

from pipelines.bronze import period_label
from pipelines.log import get_logger, setup_logging
from pipelines.storage import StorageAdapter, get_storage

log = get_logger("silver")

# The FOCUS columns required by the assignment (section 9 / FR-M02) ...
REQUIRED_FOCUS_COLUMNS = [
    "BilledCost", "EffectiveCost", "ServiceName", "ResourceId", "RegionId",
    "ChargePeriodStart", "ChargePeriodEnd", "Tags",
]
# ... plus other FOCUS columns we can fill, and our x_ extensions. This is the Silver schema, in order.
SILVER_COLUMNS = [
    "x_LineItemId",
    "ProviderName", "BillingAccountId", "SubAccountId",
    "ChargePeriodStart", "ChargePeriodEnd", "ChargeCategory", "ChargeDescription",
    "ServiceName", "ServiceCategory", "ResourceId", "RegionId",
    "ConsumedQuantity", "ConsumedUnit",
    "BilledCost", "EffectiveCost", "BillingCurrency",
    "Tags", "x_Team", "x_Environment", "x_CostCenter", "x_SourceFile",
]

UNTAGGED = "untagged"

# Reference data: each provider's service name -> FOCUS ServiceCategory.
SERVICE_CATEGORY = {
    # provider A (AWS-style)
    "Amazon Elastic Compute Cloud": "Compute",
    "Amazon Relational Database Service": "Databases",
    "Amazon Simple Storage Service": "Storage",
    "AWS Lambda": "Compute",
    "Amazon Elastic Kubernetes Service": "Compute",
    "Amazon CloudFront": "Networking",
    "Amazon DynamoDB": "Databases",
    "Amazon ElastiCache": "Databases",
    # provider B (Azure-style)
    "Virtual Machines": "Compute",
    "SQL Database": "Databases",
    "Storage": "Storage",
    "Functions": "Compute",
    "Azure Kubernetes Service": "Compute",
    "Content Delivery Network": "Networking",
    "Azure Cosmos DB": "Databases",
    "Azure Cache for Redis": "Databases",
}


# --- tag helpers -------------------------------------------------------------------------------------

def normalise_tag_key(key: str) -> str:
    """'CostCenter' -> 'cost-center', 'Team' -> 'team', 'cost-center' stays.

    Gives both providers one spelling for every tag key.
    """
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "-", key.strip()).lower()


def _tags_json(tags: dict[str, str]) -> str:
    clean = {normalise_tag_key(k): v.strip() for k, v in tags.items() if v and v.strip()}
    return json.dumps(clean, sort_keys=True)


def _parse_azure_tags(raw: str) -> dict[str, str]:
    """Azure keeps all tags in one JSON string. Bad JSON is treated as 'no tags' (caught later by DQ)."""
    try:
        value = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in value.items()} if isinstance(value, dict) else {}


def _add_tag_columns(df: pd.DataFrame) -> pd.DataFrame:
    tags = df["Tags"].map(json.loads)
    df["x_Team"] = tags.map(lambda t: t.get("team", UNTAGGED))
    df["x_Environment"] = tags.map(lambda t: t.get("environment", UNTAGGED))
    df["x_CostCenter"] = tags.map(lambda t: t.get("cost-center", UNTAGGED))
    return df


# --- provider mappings -------------------------------------------------------------------------------

def map_aws(raw: pd.DataFrame, source_file: str) -> pd.DataFrame:
    """AWS CUR-style columns -> FOCUS. `raw` must be read as text (keeps account id leading zeros)."""
    out = pd.DataFrame(
        {
            "x_LineItemId": raw["identity/LineItemId"],
            "ProviderName": "AWS",
            "BillingAccountId": raw["bill/PayerAccountId"],
            "SubAccountId": raw["lineItem/UsageAccountId"],
            "ChargePeriodStart": pd.to_datetime(raw["lineItem/UsageStartDate"], utc=True, errors="coerce"),
            "ChargePeriodEnd": pd.to_datetime(raw["lineItem/UsageEndDate"], utc=True, errors="coerce"),
            "ChargeCategory": raw["lineItem/LineItemType"],
            "ChargeDescription": raw["lineItem/UsageType"],
            "ServiceName": raw["product/ProductName"],
            "ResourceId": raw["lineItem/ResourceId"],
            "RegionId": raw["product/region"],
            "ConsumedQuantity": pd.to_numeric(raw["lineItem/UsageAmount"], errors="coerce"),
            "ConsumedUnit": raw["pricing/unit"],
            # errors="coerce": a non-numeric cost becomes NaN instead of crashing; the DQ step reports it.
            "BilledCost": pd.to_numeric(raw["lineItem/UnblendedCost"], errors="coerce"),
            "EffectiveCost": pd.to_numeric(raw["lineItem/NetUnblendedCost"], errors="coerce"),
            "BillingCurrency": raw["lineItem/CurrencyCode"],
        }
    )
    # AWS keeps one column per tag; gather them into one dict per row.
    tag_table = pd.DataFrame(
        {
            "team": raw["resourceTags/user:team"],
            "environment": raw["resourceTags/user:environment"],
            "cost-center": raw["resourceTags/user:cost-center"],
        }
    )
    out["Tags"] = [_tags_json(row) for row in tag_table.to_dict("records")]
    return _finish(out, source_file)


def _azure_line_id(row: pd.Series) -> str:
    """Azure has no line-item id. Build a stable one from the fields that identify a charge line."""
    key = "|".join(
        str(row[c]) for c in ("Date", "ResourceId", "MeterSubCategory", "MeterName",
                              "CostInBillingCurrency", "Quantity")
    )
    return "azure-" + hashlib.sha256(key.encode()).hexdigest()[:24]


def map_azure(raw: pd.DataFrame, source_file: str) -> pd.DataFrame:
    """Azure cost-details-style columns -> FOCUS. Dates are MM/DD/YYYY days; tags are one JSON column."""
    start = pd.to_datetime(raw["Date"], format="%m/%d/%Y", errors="coerce").dt.tz_localize("UTC")
    out = pd.DataFrame(
        {
            "x_LineItemId": raw.apply(_azure_line_id, axis=1),
            "ProviderName": "Azure",
            "BillingAccountId": raw["BillingAccountId"],
            "SubAccountId": raw["SubscriptionId"],
            "ChargePeriodStart": start,
            "ChargePeriodEnd": start + pd.Timedelta(days=1),
            "ChargeCategory": raw["ChargeType"],
            "ChargeDescription": raw["MeterName"],
            "ServiceName": raw["MeterCategory"],
            "ResourceId": raw["ResourceId"],
            "RegionId": raw["ResourceLocation"],
            "ConsumedQuantity": pd.to_numeric(raw["Quantity"], errors="coerce"),
            "ConsumedUnit": raw["UnitOfMeasure"],
            "BilledCost": pd.to_numeric(raw["CostInBillingCurrency"], errors="coerce"),
            "EffectiveCost": pd.to_numeric(raw["EffectiveCostInBillingCurrency"], errors="coerce"),
            "BillingCurrency": raw["BillingCurrencyCode"],
        }
    )
    out["Tags"] = raw["Tags"].map(lambda s: _tags_json(_parse_azure_tags(s)))
    return _finish(out, source_file)


def _finish(df: pd.DataFrame, source_file: str) -> pd.DataFrame:
    df["ServiceCategory"] = df["ServiceName"].map(SERVICE_CATEGORY).fillna("Other")
    df["x_SourceFile"] = source_file          # lineage: which Bronze file each row came from
    df = _add_tag_columns(df)
    return df[SILVER_COLUMNS]


MAPPERS = {"aws": map_aws, "azure": map_azure}


# --- run ---------------------------------------------------------------------------------------------

def read_bronze(storage: StorageAdapter, provider: str, period: str) -> tuple[pd.DataFrame, str]:
    keys = [k for k in storage.list(f"bronze/provider={provider}/period={period}") if k.endswith(".csv")]
    if len(keys) != 1:
        raise FileNotFoundError(
            f"expected 1 Bronze CSV for {provider} {period}, found {len(keys)}: run Bronze first"
        )
    # dtype=str + keep_default_na=False: read exactly what the provider sent;
    # all type conversions happen in the mapper.
    raw = pd.read_csv(io.BytesIO(storage.read_bytes(keys[0])), dtype=str, keep_default_na=False)
    return raw, keys[0]


def silver_key(provider: str, period: str) -> str:
    return f"silver/billing_focus/provider={provider}/period={period}/part.parquet"


def build_silver(
    storage: StorageAdapter, start: date, end: date, providers: list[str]
) -> dict[str, pd.DataFrame]:
    period = period_label(start, end)
    results = {}
    for provider in providers:
        raw, source_key = read_bronze(storage, provider, period)
        df = MAPPERS[provider](raw, source_key)
        buffer = io.BytesIO()
        df.to_parquet(buffer, index=False)
        storage.delete_prefix(f"silver/billing_focus/provider={provider}/period={period}")
        storage.write_bytes(silver_key(provider, period), buffer.getvalue())
        results[provider] = df
    return results


def read_silver(storage: StorageAdapter, provider: str, period: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(storage.read_bytes(silver_key(provider, period))))


def main(argv: list[str] | None = None) -> dict[str, pd.DataFrame]:
    parser = argparse.ArgumentParser(description="Map Bronze billing exports to the FOCUS Silver table.")
    parser.add_argument("--start", type=date.fromisoformat, default=date(2026, 9, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date(2026, 11, 29))
    parser.add_argument("--providers", default="aws,azure")
    args = parser.parse_args(argv)
    setup_logging()

    results = build_silver(get_storage(), args.start, args.end, args.providers.split(","))
    period = period_label(args.start, args.end)
    for provider, df in results.items():
        log.info(f"{provider}: {len(df)} rows -> {silver_key(provider, period)}")
    return results


if __name__ == "__main__":
    main()
