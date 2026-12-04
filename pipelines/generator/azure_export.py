"""Provider B export: loosely imitates an Azure cost-details CSV export.

It is deliberately different from provider A, so the Silver step has real mapping work to do:
- different column names (MeterCategory vs product/ProductName, CostInBillingCurrency vs UnblendedCost)
- US date format MM/DD/YYYY with only a day, no start/end timestamps
- all tags in ONE JSON column with capitalised keys ({"Team": ..., "Environment": ..., "CostCenter": ...})
- no line-item id column (Silver has to build its own key)
Values are synthetic.
"""

import json
from pathlib import Path

import pandas as pd

from pipelines.generator.catalog import COST_CENTERS, PROVIDERS
from pipelines.generator.charges import ChargeLine, build_charge_lines

AZURE_COLUMNS = [
    "BillingAccountId",
    "SubscriptionId",
    "Date",
    "ChargeType",
    "MeterCategory",
    "MeterSubCategory",
    "MeterName",
    "ResourceId",
    "ResourceGroup",
    "ResourceLocation",
    "Quantity",
    "UnitOfMeasure",
    "CostInBillingCurrency",
    "EffectiveCostInBillingCurrency",
    "BillingCurrencyCode",
    "Tags",
]

BILLING_ACCOUNT = "synthetic-billing-account-0002"


def _meter(line: ChargeLine) -> tuple[str, str]:
    """(MeterSubCategory, MeterName) in Azure style, e.g. ('D4s_v5 Series', 'D4s_v5')."""
    r = line.resource
    if line.charge_type == "Usage":
        if r.size:
            return f"{r.size} Series", r.size
        return f"{r.service.category.capitalize()} Standard", "Standard Usage"
    if line.charge_type == "DataTransfer":
        return "Bandwidth", "Data Transfer Out"
    if line.charge_type == "Backup":
        return "Backup Storage", "LRS Data Stored"
    return "Operations", "Transactions"


def to_azure_rows(lines: list[ChargeLine], subscription_id: str) -> pd.DataFrame:
    rows = []
    for line in lines:
        r = line.resource
        sub_category, meter_name = _meter(line)
        rows.append(
            {
                "BillingAccountId": BILLING_ACCOUNT,
                "SubscriptionId": subscription_id,
                "Date": line.day.strftime("%m/%d/%Y"),
                "ChargeType": "Usage",
                "MeterCategory": r.service.name,
                "MeterSubCategory": sub_category,
                "MeterName": meter_name,
                "ResourceId": r.resource_id,
                "ResourceGroup": f"rg-{r.team}-{r.environment}",
                "ResourceLocation": r.region,
                "Quantity": line.usage_quantity,
                "UnitOfMeasure": line.usage_unit,
                "CostInBillingCurrency": line.billed_cost,
                "EffectiveCostInBillingCurrency": line.effective_cost,
                "BillingCurrencyCode": "USD",
                "Tags": json.dumps(
                    {"Team": r.team, "Environment": r.environment, "CostCenter": COST_CENTERS[r.team]}
                ),
            }
        )
    return pd.DataFrame(rows, columns=AZURE_COLUMNS)


def write_azure_export(cfg, out_dir: Path) -> Path:
    """Generate the provider B billing export CSV and return its path."""
    df = to_azure_rows(build_charge_lines("azure", cfg), PROVIDERS["azure"].account_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"azure_costdetails_{cfg.start_date}_{cfg.end_date}.csv"
    df.to_csv(path, index=False)
    return path
