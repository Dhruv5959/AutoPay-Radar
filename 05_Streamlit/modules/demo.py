"""Build a standalone bank-month simulation. No external inputs."""
import numpy as np
import pandas as pd

SEED = 80317
ROOTS = "Aster Vela Orin Solis Cobalt Linden Cedar Aurel Atlas Maris Ember Quill Luma Opal".split()
ENDS = ["wick", "haven", "grove", "bay"]


def generate(seed: int = SEED) -> pd.DataFrame:
    """Sample outcomes in integer basis points, with a stable core and rotating list."""
    rng = np.random.default_rng(seed)
    names = [f"{prefix}{end} Bank" for end in ENDS for prefix in ROOTS]
    base = rng.uniform(41, 82, len(names))
    sigma = rng.uniform(.65, 6, len(names))
    tech = rng.uniform(.35, 3.1, len(names))
    drift = rng.uniform(-.36, .42, len(names))
    records = []
    for t, month in enumerate(pd.date_range("2023-01-01", periods=24, freq="MS")):
        shared = 2.2 * np.sin(t * .69) + (4 if 9 <= t < 16 else 0) + rng.normal(0, .8)
        verified = t not in (5, 14)
        for i in [*range(32), *rng.choice(np.arange(32, len(names)), rng.integers(12, 21), replace=False)]:
            approval = int(np.clip(round(100 * (base[i] + drift[i]*(t-12) + shared
                                               + rng.normal(0, sigma[i]))), 1300, 9350))
            td = int(np.clip(round(100*(tech[i] + rng.normal(0, .3) + (t == 18)*1.7)), 4, 540))
            status, issue = "Eligible", ""
            if not verified:
                status, issue = "Quarantined", "Source pending|Period conflict"
            elif i >= 32 and rng.random() < .24:
                status, issue = "Provisional", "Identity review"
            elif i >= 32 and rng.random() < .09:
                status, issue = "Quarantined", "Source conflict"
            records.append((month, names[i], approval/100, (10000-approval-td)/100,
                            td/100, status, verified, issue, False, False))
    return pd.DataFrame(records, columns=["month","bank","approval","business","technical",
                                          "status","verified","issues","volume","publish"])
