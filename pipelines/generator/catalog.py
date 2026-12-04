"""The fixed "world" the fake bills are made from: teams, environments, providers, services and resources.

Nothing here is real: account/subscription IDs are obviously fake and prices are illustrative only.
Provider A imitates AWS naming and provider B imitates Azure naming, loosely (assignment section 9).
"""

import random
from dataclasses import dataclass

# --- Teams and environments ------------------------------------------------------------------------

TEAMS: list[str] = ["payments", "checkout", "search", "data-platform", "ml-platform", "web-frontend"]

# Finance cost centre each team charges to (third mandatory tag, decisions.md D-022).
COST_CENTERS: dict[str, str] = {team: f"CC-{1001 + i}" for i, team in enumerate(TEAMS)}

# Cost multiplier per environment: staging and dev are smaller copies of prod.
ENVIRONMENTS: dict[str, float] = {"prod": 1.0, "staging": 0.35, "dev": 0.2}

# How many resources each team runs per service, per environment.
RESOURCES_PER_ENV: dict[str, int] = {"prod": 5, "staging": 3, "dev": 2}

# Some teams spend more than others (e.g. ML trains models, web-frontend is light).
TEAM_SCALE: dict[str, float] = {
    "payments": 1.0,
    "checkout": 0.8,
    "search": 1.2,
    "data-platform": 1.5,
    "ml-platform": 1.8,
    "web-frontend": 0.6,
}


# --- Services ----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Service:
    name: str                 # provider's own service name (what appears in the raw bill)
    category: str             # common category, the same for both providers
    base_daily_cost: float    # typical USD per resource per day in prod (illustrative)
    sizes: tuple[tuple[str, float], ...] = ()   # (size name, hourly USD) for resizable services


@dataclass(frozen=True)
class Provider:
    key: str                  # short id used in file names: "aws" or "azure"
    display_name: str
    account_id: str           # fake account / subscription id
    regions: tuple[str, ...]
    services: tuple[Service, ...]


AWS_SIZES = (("t3.medium", 0.0416), ("m5.large", 0.096), ("m5.xlarge", 0.192), ("m5.2xlarge", 0.384))
AZURE_SIZES = (("B2s", 0.0416), ("D2s_v5", 0.096), ("D4s_v5", 0.192), ("D8s_v5", 0.384))

PROVIDERS: dict[str, Provider] = {
    "aws": Provider(
        key="aws",
        display_name="AWS (synthetic)",
        account_id="000000000001",
        regions=("us-east-1", "eu-west-1", "ap-south-1"),
        services=(
            Service("Amazon Elastic Compute Cloud", "compute", 9.0, AWS_SIZES),
            Service("Amazon Relational Database Service", "database", 12.0, AWS_SIZES),
            Service("Amazon Simple Storage Service", "storage", 3.0),
            Service("AWS Lambda", "serverless", 1.5),
            Service("Amazon Elastic Kubernetes Service", "containers", 14.0, AWS_SIZES),
            Service("Amazon CloudFront", "cdn", 2.5),
            Service("Amazon DynamoDB", "nosql", 4.0),
            Service("Amazon ElastiCache", "cache", 6.0, AWS_SIZES),
        ),
    ),
    "azure": Provider(
        key="azure",
        display_name="Azure (synthetic)",
        account_id="00000000-0000-0000-0000-000000000002",
        regions=("eastus", "westeurope", "centralindia"),
        services=(
            Service("Virtual Machines", "compute", 9.0, AZURE_SIZES),
            Service("SQL Database", "database", 12.0, AZURE_SIZES),
            Service("Storage", "storage", 3.0),
            Service("Functions", "serverless", 1.5),
            Service("Azure Kubernetes Service", "containers", 14.0, AZURE_SIZES),
            Service("Content Delivery Network", "cdn", 2.5),
            Service("Azure Cosmos DB", "nosql", 4.0),
            Service("Azure Cache for Redis", "cache", 6.0, AZURE_SIZES),
        ),
    ),
}


# --- Resources ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Resource:
    resource_id: str
    provider: str
    team: str
    environment: str
    service: Service
    region: str
    size: str | None          # instance size for resizable services, else None
    base_daily_cost: float    # this resource's normal daily cost before noise/seasonality


def _resource_id(provider: Provider, service: Service, team: str, env: str, n: int) -> str:
    """Build a fake but provider-looking resource id."""
    slug = f"{team}-{env}-{service.category}-{n:02d}"
    if provider.key == "aws":
        return f"arn:aws:{service.category}:synthetic:{provider.account_id}:{slug}"
    return (
        f"/subscriptions/{provider.account_id}/resourceGroups/rg-{team}-{env}"
        f"/providers/Synthetic.{service.category.capitalize()}/{slug}"
    )


def build_resources(provider_key: str, seed: int) -> list[Resource]:
    """Create every resource for one provider. Same seed -> same list."""
    provider = PROVIDERS[provider_key]
    # Separate random stream per provider so changing one provider never changes the other.
    rng = random.Random(f"{seed}-{provider_key}-resources")
    resources: list[Resource] = []
    for team in TEAMS:
        for env, env_mult in ENVIRONMENTS.items():
            region = rng.choice(provider.regions)   # a team/env mostly lives in one region
            for service in provider.services:
                for n in range(1, RESOURCES_PER_ENV[env] + 1):
                    if service.sizes:
                        size_name, hourly = rng.choice(service.sizes)
                        base = hourly * 24 * (service.base_daily_cost / 9.0)
                    else:
                        size_name, base = None, service.base_daily_cost
                    base *= env_mult * TEAM_SCALE[team] * rng.uniform(0.7, 1.3)
                    resources.append(
                        Resource(
                            resource_id=_resource_id(provider, service, team, env, n),
                            provider=provider_key,
                            team=team,
                            environment=env,
                            service=service,
                            region=region,
                            size=size_name,
                            base_daily_cost=round(base, 4),
                        )
                    )
    return resources
