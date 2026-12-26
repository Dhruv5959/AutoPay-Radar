"""Phase 05D chart specifications and reproducible local PNG exports."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np
import pandas as pd
import seaborn as sns

from .business_analysis import MONTH
from .config import ROOT

FIGURES = ROOT / "reports/figures/05d"

NAVY, BLUE, TEAL, AMBER, RED = "#142B49", "#3274A1", "#168579", "#D68B29", "#CE5050"
BG, INK = "#F5F7FA", "#243447"
CHARTS = [
    ("eligibility", "Which observations support rate comparisons?",
     "Provisional rows still need identity evidence."),
    ("monthly_coverage", "Seven file months have no verified rates",
     "A filename alone cannot establish a reporting date."),
    ("availability", "Which banks have complete coverage?",
     "Each column is a verified month. Light cells mark missing observations."),
    ("approval_histogram", "Distribution of eligible approval rates",
     "Banks with more eligible months appear more often."),
    ("approval_boxplot", "Approval distributions by observed month",
     "The eligible bank list changes. Counts appear below each month."),
    ("panel_heatmap", "Approval across the expanded cohort",
     "Columns show observed periods only. Darker cells indicate higher rates."),
    ("approval_trend", "Mean approval across the expanded cohort",
     "Line breaks show unverified months. Each bank has equal weight."),
    ("business_decline_trend", "Business decline rates across the expanded cohort",
     "Reported categories cannot identify the cause of a decline."),
    ("technical_decline_trend", "Technical decline rates across the expanded cohort",
     "The reporting category does not locate a fault."),
    ("highest_approval", "Highest mean approval rates in the expanded cohort",
     "Rates alone cannot establish service quality."),
    ("lowest_approval", "Lowest mean approval rates in the expanded cohort",
     "Verify reporting scope before interpreting differences."),
    ("paired_approval", "Every original panel bank reported higher approval in May",
     "The smallest increase is a single reporting increment."),
    ("may_changes", "Distribution of the April to May changes",
     "Similar movements do not identify a cause."),
    ("variability", "Approval and within-bank variation",
     "The standard deviation includes common shifts across months."),
    ("decline_mix", "Technical share of combined declines",
     "Each bank contributes one share. Business decline accounts for the remainder."),
    ("cohort_comparison", "How does membership affect the approval benchmark?",
     "Both groups contain the expanded panel banks."),
    ("rolling_approval", "Rolling approval requires three adjacent months",
     "Breaks indicate missing months or incomplete windows. Overlapping windows are dependent."),
]


def panel_pairs(frames):
    pairs = frames["Q10"]
    e = frames["eligible"]
    original = e[e[MONTH].between("2025-01-01", "2025-05-01")]
    ids = original.groupby("bank_id")[MONTH].nunique()
    return pairs[pairs.bank_id.isin(ids[ids.eq(5)].index) & pairs[MONTH].eq("2025-05-01")]


def captions(n, frames):
    e, stats, trend = frames["Q09"], frames["Q15"], frames["Q20"]
    banks, periods = len(stats), len(trend)
    active = int(frames["Q03"].records.sum())
    population = f"{banks} complete banks  /  {periods} observed months  /  {banks * periods} observations"
    if n in (1, 2):
        population = f"{active:,} active rows  /  January 2025 to October 2026 inventory"
    if n in (3, 4, 5, 16):
        population = f"{len(e):,} eligible rows  /  {e.bank_id.nunique()} banks  /  {periods} observed months"
    if n in (12, 13):
        population = f"April to May 2025  /  {len(panel_pairs(frames))} original panel banks"
    findings = [
        f"{len(e)} records qualify for internal comparisons ({len(e)/active:.2%}).",
        f"{periods} reporting months have eligible rates.",
        f"{banks} banks have eligible rows in every observed month.",
        f"The pooled median approval rate is {e.approval_rate.median():.2%}.",
        "Compare medians within the observed months only.",
        "Rows are ordered by bank mean across all observed months.",
        f"Monthly means range from {trend.cohort_mean.min():.2%} to {trend.cohort_mean.max():.2%}.",
        f"Mean business decline ranges from {trend.cohort_bd.min():.2%} to {trend.cohort_bd.max():.2%}.",
        f"The highest mean technical decline rate is {trend.cohort_td.max():.2%}.",
        f"The highest bank mean is {stats.mean_approval.max():.2%}.",
        f"The lowest bank mean is {stats.mean_approval.min():.2%}.",
        f"Mean paired approval increased by {frames['Q12'].mean_pp.item():.2f} percentage points.",
        f"The median increase was {frames['Q12'].median_pp.item():.2f} percentage points.",
        f"Median within-bank SD is {100 * stats.sd_approval.median():.2f} percentage points.",
        f"Technical declines account for up to {frames['Q18'].td_share.max():.2%} of the mean decline mix.",
        f"The changing list exceeds the expanded mean in {trend.gap_pp.gt(0).sum()} observed months.",
        f"{frames['Q16'].groupby(MONTH).complete.sum().gt(0).sum()} months have complete windows.",
    ]
    return population, findings[n - 1]


def draw(number: int, frames: dict, directory: Path = FIGURES, dpi: int = 220) -> Path:
    """Render one chart with context in the image itself and no reliance on notebook state."""
    slug, title, caution = CHARTS[number - 1]
    population, finding = captions(number, frames)
    dates = pd.DatetimeIndex(frames["Q20"][MONTH])
    calendar = pd.date_range(dates.min(), dates.max(), freq="MS")
    labels_observed = dates.strftime("%b %y")
    x = np.arange(len(calendar))
    sns.set_theme(
        style="white",
        font="DejaVu Sans",
        rc={
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.color": INK,
            "ytick.color": INK,
            "axes.spines.top": False,
            "axes.spines.right": False,
        },
    )
    tall = number in (3, 6)
    height = 15.5 if tall else 9.4 if number == 12 else 6.8
    fig = plt.figure(figsize=(12, height), facecolor=BG)
    left = 0.37 if tall else 0.29 if number in (10, 11) else 0.18 if number == 1 else 0.115
    ax = fig.add_axes(
        [left, 1.88 / height, 0.95 - left, (height - 3.24) / height], facecolor="white"
    )

    def note(y, txt, size, color=INK, weight="normal"):
        fig.text(0.052, y, txt, fontsize=size, color=color, fontweight=weight, va="center")

    note(
        1 - 0.27 / height,
        f"AUTOPAY RADAR     /     {number:02}     •     INTERNAL ANALYSIS",
        10,
        TEAL,
        "bold",
    )
    note(1 - 0.64 / height, title, 19, NAVY, "bold")
    note(1 - 1.03 / height, population, 11)
    note(0.69 / height, finding, 12, NAVY, "bold")
    note(0.34 / height, caution, 10)
    ax.tick_params(labelsize=10)
    ax.set_axisbelow(True)
    if not tall:
        ax.grid(axis="x" if number in (1, 10, 11) else "y", color="#E2E8EF", lw=0.7)
        sns.despine(ax=ax, left=True, bottom=True)
    e = frames["Q09"]
    stats = frames["Q15"]
    panel = e[e.bank_id.isin(stats.bank_id)]
    summary = frames["Q20"]

    def percent(axis="y", decimals=0):
        getattr(ax, axis + "axis").set_major_formatter(PercentFormatter(1, decimals=decimals))

    def time_axis(label):
        ax.set_xticks(x, calendar.strftime("%b %y"), rotation=45, ha="right")
        ax.tick_params(axis="x", labelsize=9)
        ax.set_ylabel(label)
        percent()

    if number == 1:
        v = (
            frames["Q03"]
            .set_index("validation_status")
            .loc[["validated", "provisional", "quarantined"]]
        )
        bars = ax.barh(
            ["Rate eligible", "Provisional", "Quarantined"],
            v.records,
            color=[TEAL, AMBER, RED],
            height=0.58,
        )
        ax.invert_yaxis()
        ax.bar_label(bars, labels=[f"{n}   ({n/v.records.sum():.2%})" for n in v.records], padding=7)
        ax.set(xlim=(0, v.records.max()*1.35), xlabel="Active observations")
    elif number == 2:
        c = frames["Q02"]
        bottom = np.zeros(len(c))
        for col, label, color in zip(
            ["rate_eligible_rows", "provisional_rows", "quarantined_rows"],
            ["Rate eligible", "Provisional", "Quarantined"],
            [TEAL, AMBER, RED],
        ):
            ax.bar(range(len(c)), c[col], bottom=bottom, color=color, label=label)
            bottom += c[col]
        ax.set_xticks(
            range(22),
            pd.to_datetime(c.filename_month).dt.strftime("%b %y"),
            rotation=50,
            ha="right",
        )
        ax.set(ylabel="Active observations", ylim=(0, 61), xlim=(-0.8, 21.8))
        ax.legend(ncol=3, loc="upper center", frameon=False, fontsize=10)
    elif tall:
        available = number == 3
        source = frames["Q05"] if available else panel
        matrix = source.pivot(
            index="bank_name", columns=MONTH, values="present" if available else "approval_rate"
        )
        matrix = matrix.loc[matrix.mean(axis=1).sort_values(ascending=False, kind="stable").index]
        matrix.columns = labels_observed
        labels = (
            np.where(matrix == 1, "Y", "-") if available else matrix.map(lambda x: f"{x:.0%}")
        )
        sns.heatmap(
            matrix,
            ax=ax,
            cbar=False,
            annot=labels,
            fmt="",
            linewidths=0.8,
            yticklabels=True,
            cmap=(
                ListedColormap(["#F3D7C0", TEAL])
                if available
                else sns.light_palette(NAVY, as_cmap=True)
            ),
            vmin=0,
            vmax=1 if available else 0.60,
            annot_kws={"fontsize": 9},
        )
        # Choose the higher-contrast text colour per annotated cell.
        for text, rgba in zip(ax.texts, ax.collections[0].get_facecolors(), strict=True):
            rgb = np.asarray(rgba[:3])
            luminance = np.dot(
                np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4),
                [0.2126, 0.7152, 0.0722],
            )
            text.set_color("black" if luminance > 0.179 else "white")
        ax.tick_params(axis="y", rotation=0, labelsize=10)
        ax.tick_params(axis="x", rotation=55, labelsize=8)
        ax.set(xlabel="", ylabel="")
    elif number == 4:
        sns.histplot(e, x="approval_rate", bins=np.linspace(0, 0.6, 13), color=TEAL, alpha=1, ax=ax)
        ax.set(xlabel="Approval rate", ylabel="Eligible bank-months", xlim=(0, 0.60))
        percent("x")
    elif number == 5:
        sns.boxplot(
            data=e,
            x=e[MONTH].dt.strftime("%b %y"),
            y="approval_rate",
            order=labels_observed.tolist(),
            color="#9BCDC9",
            width=0.56,
            whis=1.5,
            ax=ax,
        )
        ax.set_xticks(range(len(dates)), [f"{m}\nn={n}" for m, n in zip(labels_observed, summary.banks)], fontsize=8)
        ax.set(xlabel="Observed reporting month", ylabel="Approval rate", ylim=(0, 0.65))
        percent()
    elif number in (7, 8, 9):
        field, color, top, label = {
            7: ("cohort_mean", TEAL, 0.33, "Mean approval rate"),
            8: ("cohort_bd", AMBER, 1, "Mean business decline rate"),
            9: ("cohort_td", RED, 0.0105, "Mean technical decline rate"),
        }[number]
        y = summary.set_index(MONTH)[field].reindex(calendar)
        ax.plot(x, y, "o-", lw=2.4, color=color, ms=6)
        ax.set(ylim=(0, max(top, y.max()*1.12)), xlim=(-0.5, len(x)-0.5))
        time_axis(label)
        if number == 9:
            percent(decimals=1)
    elif number in (10, 11):
        sub = stats.sort_values("mean_approval", ascending=number == 11).head(8)
        bars = ax.barh(
            sub.bank_name, sub.mean_approval, color=TEAL if number == 10 else BLUE, height=0.66
        )
        ax.bar_label(
            bars,
            labels=[f"{v:.3%}" if v < 0.001 else f"{v:.2%}" for v in sub.mean_approval],
            padding=5,
            fontsize=10,
        )
        ax.invert_yaxis()
        ax.set(xlabel="Mean approval rate", xlim=(0, 0.58))
        percent("x")
    elif number == 12:
        ax.plot([0, 0.5], [0, 0.5], "--", c=BLUE, label="Unchanged", lw=1.5)
        sns.scatterplot(
            panel_pairs(frames), x="prior_approval", y="approval_rate", color=TEAL, s=55, ax=ax
        )
        ax.set(
            xlim=(-0.01, 0.51),
            ylim=(-0.01, 0.51),
            xlabel="April approval",
            ylabel="May approval",
            aspect="equal",
        )
        ax.legend(loc="lower right", fontsize=9)
        percent("x")
        percent()
    elif number == 13:
        delta = panel_pairs(frames).approval_pp
        sns.histplot(delta, bins=np.arange(11), ax=ax, color=BLUE, alpha=1)
        ax.axvline(
            delta.median(), color=NAVY, ls="--", lw=2, label=f"Median  {delta.median():.2f} pp"
        )
        ax.legend(loc="upper left")
        ax.set(
            xlabel="May minus April approval (percentage points)",
            ylabel="Banks",
            xticks=range(11),
            xlim=(0, 10),
        )
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    elif number == 14:
        sns.scatterplot(
            data=stats, x="mean_approval", y=100 * stats.sd_approval, color=BLUE, s=75, ax=ax
        )
        ax.set(
            xlabel="Mean approval across observed months",
            ylabel="Approval SD (percentage points)",
            xlim=(-0.005, 0.51),
            ylim=(-0.15, 8.5),
        )
        percent("x")
    elif number == 15:
        shares = frames["Q18"].set_index(MONTH).reindex(calendar)
        ax.bar(x, shares.td_share, color=RED, width=0.65)
        ax.set_ylim(0, shares.td_share.max() * 1.15)
        time_axis("Technical share of declines")
        percent(decimals=1)
    else:
        trend = frames["Q16"]
        rolling = trend[trend.bank_id.isin(stats.bank_id)].groupby(MONTH).approval_3m.mean()
        summary = summary.set_index(MONTH).reindex(calendar)
        second = summary.all_mean if number == 16 else rolling.reindex(calendar)
        ax.plot(x, summary.cohort_mean, color=TEAL, lw=2.5, marker="o", label="Expanded panel")
        ax.plot(
            x,
            second,
            color=NAVY,
            ls="--",
            marker="s",
            lw=2,
            label="All eligible" if number == 16 else "Trailing three months",
        )
        ax.set_ylim(0, 0.315)
        ax.legend(loc="lower left", frameon=False, ncol=2)
        time_axis("Mean approval rate")
    directory.mkdir(exist_ok=True, parents=True)
    path = directory / f"{number:02}_{slug}.png"
    fig.savefig(path, dpi=dpi)
    plt.close(fig)
    return path
