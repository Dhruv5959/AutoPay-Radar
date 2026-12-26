from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Immutable inputs and outputs used by the original Phase 05A/B regression checks.
BASELINE = ROOT / "data/backups/pre_05d_20261225"
MONTHS = tuple("january february march april may june july august september october november december".split())
PERIODS = tuple(f"{year}-{month:02}" for year in (2025, 2026)
                for month in range(1, 13) if (year, month) <= (2026, 10))
FIELDS = ("serial", "bank_name", "total_volume", "approval_rate", "bd_rate", "td_rate")
RATES = FIELDS[3:]
RATE_TOLERANCE = 0.0002
