from datetime import date

from pipelines.generator.catalog import ENVIRONMENTS, PROVIDERS, RESOURCES_PER_ENV, TEAMS, build_resources
from pipelines.generator.config import GeneratorConfig


def test_default_config_covers_agreed_period():
    cfg = GeneratorConfig()
    assert cfg.start_date == date(2026, 9, 1)
    assert cfg.end_date == date(2026, 11, 29)
    assert cfg.rows_per_provider == 50_000


def test_catalog_has_agreed_shape():
    assert len(TEAMS) == 6
    assert set(ENVIRONMENTS) == {"prod", "staging", "dev"}
    assert set(PROVIDERS) == {"aws", "azure"}
    for provider in PROVIDERS.values():
        assert len(provider.services) == 8
    # both providers cover the same 8 categories, so they can be compared after FOCUS mapping
    categories = [{s.category for s in p.services} for p in PROVIDERS.values()]
    assert categories[0] == categories[1]


def test_resource_count_per_provider():
    expected = len(TEAMS) * 8 * sum(RESOURCES_PER_ENV.values())
    for key in PROVIDERS:
        assert len(build_resources(key, seed=42)) == expected


def test_same_seed_gives_identical_resources():
    assert build_resources("aws", seed=42) == build_resources("aws", seed=42)
    assert build_resources("aws", seed=42) != build_resources("aws", seed=7)


def test_resource_ids_unique_and_fake():
    for key, provider in PROVIDERS.items():
        resources = build_resources(key, seed=42)
        ids = [r.resource_id for r in resources]
        assert len(ids) == len(set(ids))
        assert all(provider.account_id in rid for rid in ids)
        assert all(r.base_daily_cost > 0 for r in resources)


def test_only_resizable_services_have_sizes():
    for r in build_resources("azure", seed=42):
        assert (r.size is not None) == bool(r.service.sizes)
