"""Daily utilisation metrics for resizable resources (compute, database, containers, cache).

The Optimisation Agent's get_resource_usage tool reads this to decide whether a resource is
idle (stop it), oversized (resize it down) or healthy (leave it). Each resource gets one hidden
profile; only the numbers are written, never the profile name, so the agent has to judge from data.

Profiles (seeded): ~10% idle (CPU avg 1-5%), ~15% oversized (CPU avg 5-25%), rest healthy (40-75%).
"""

import random
from datetime import timedelta
from pathlib import Path

import pandas as pd

from pipelines.generator.catalog import PROVIDERS, Resource, build_resources
from pipelines.generator.config import GeneratorConfig

IDLE_SHARE = 0.10
OVERSIZED_SHARE = 0.15

# (cpu average range, memory average range) per profile, in percent
PROFILES = {
    "idle": ((1.0, 5.0), (5.0, 15.0)),
    "oversized": ((5.0, 25.0), (15.0, 35.0)),
    "healthy": ((40.0, 75.0), (45.0, 80.0)),
}

USAGE_COLUMNS = [
    "date", "provider", "resource_id", "service_category", "size",
    "cpu_avg_pct", "cpu_p95_pct", "memory_avg_pct", "hours_running",
]


def resizable_resources(provider_key: str, cfg: GeneratorConfig) -> list[Resource]:
    return [r for r in build_resources(provider_key, cfg.seed) if r.size is not None]


def assign_profiles(provider_key: str, cfg: GeneratorConfig) -> dict[str, str]:
    """resource_id -> 'idle' | 'oversized' | 'healthy' (hidden truth, used by tests and evaluation)."""
    resources = resizable_resources(provider_key, cfg)
    rng = random.Random(f"{cfg.seed}-{provider_key}-profiles")
    shuffled = resources[:]
    rng.shuffle(shuffled)
    n_idle = round(len(resources) * IDLE_SHARE)
    n_over = round(len(resources) * OVERSIZED_SHARE)
    profiles = {}
    for i, r in enumerate(shuffled):
        profiles[r.resource_id] = "idle" if i < n_idle else "oversized" if i < n_idle + n_over else "healthy"
    return profiles


def build_usage(provider_key: str, cfg: GeneratorConfig) -> pd.DataFrame:
    profiles = assign_profiles(provider_key, cfg)
    rng = random.Random(f"{cfg.seed}-{provider_key}-usage")
    rows = []
    for r in resizable_resources(provider_key, cfg):
        (cpu_lo, cpu_hi), (mem_lo, mem_hi) = PROFILES[profiles[r.resource_id]]
        cpu_level = rng.uniform(cpu_lo, cpu_hi)        # this resource's typical CPU
        mem_level = rng.uniform(mem_lo, mem_hi)
        for d in range(cfg.days):
            day = cfg.start_date + timedelta(days=d)
            cpu = min(max(cpu_level * rng.uniform(0.85, 1.15), 0.1), 100.0)
            rows.append(
                {
                    "date": day.isoformat(),
                    "provider": provider_key,
                    "resource_id": r.resource_id,
                    "service_category": r.service.category,
                    "size": r.size,
                    "cpu_avg_pct": round(cpu, 2),
                    "cpu_p95_pct": round(min(cpu * rng.uniform(1.3, 1.8), 100.0), 2),
                    "memory_avg_pct": round(min(mem_level * rng.uniform(0.9, 1.1), 100.0), 2),
                    "hours_running": 24.0,
                }
            )
    return pd.DataFrame(rows, columns=USAGE_COLUMNS)


def write_usage(cfg: GeneratorConfig, providers: list[str], out_dir: Path) -> Path:
    df = pd.concat([build_usage(p, cfg) for p in providers if p in PROVIDERS], ignore_index=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "resource_usage.csv"
    df.to_csv(path, index=False)
    return path
