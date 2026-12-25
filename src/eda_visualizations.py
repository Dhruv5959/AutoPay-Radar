"""Phase 05B chart specifications and reproducible local PNG exports."""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np
import pandas as pd
import seaborn as sns

from .business_analysis import FIGURES, MONTH

NAVY, BLUE, TEAL, AMBER, RED = "#142B49", "#3274A1", "#168579", "#D68B29", "#CE5050"
BG, INK = "#F5F7FA", "#243447"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May"]
PERIOD = "Jan–May 2025"
# slug, question/title, population, inputs, rendering details, observed result, limitation
CHARTS = [
    (
        "eligibility",
        "Which records can support a rate comparison?",
        "Jan 2025–Oct 2026 inventory  •  1,100 active rows",
        "Q03 validation_status, records",
        "barh, three statuses, origin 0",
        "229 rows qualify for internal rate analysis (20.82%).",
        "File dates include unresolved periods.",
    ),
    (
        "monthly_coverage",
        "Verified rates end in May 2025",
        "Jan 2025–Oct 2026  •  22 file months × 50 records",
        "Q02 filename_month and status counts",
        "stacked bar, 50 slots per file",
        "Seventeen file months have no eligible rates.",
        "A file label does not confirm the reporting date.",
    ),
    (
        "availability",
        "Where does eligible coverage break?",
        "48 banks  •  229 of 240 possible bank-months",
        "Q05 bank_name, reporting_month, present",
        "Seaborn heatmap, binary cells, sorted by coverage",
        "39 banks have all five observations. Eleven slots are absent.",
        "Gaps do not imply zero activity.",
    ),
    (
        "approval_histogram",
        "Most reported approval rates fall below 25%",
        "229 eligible bank-months  •  repeated banks",
        "Q09 approval_rate",
        "Seaborn histplot, five-point bins from 0 to 50%",
        "The pooled median is 18.92%.",
        "Banks with more months appear more often.",
    ),
    (
        "approval_boxplot",
        "Where does the monthly approval distribution shift?",
        "229 eligible rows  •  monthly counts shown below",
        "Q09 approval_rate, reporting_month",
        "Seaborn boxplot, 1.5 × IQR whiskers, visible outliers",
        "The median rises from 18.79% in April to 27.00% in May.",
        "The set of eligible banks changes.",
    ),
    (
        "panel_heatmap",
        "Approval varies across banks and months",
        "39 matched banks  •  195 eligible observations",
        "Q09 approval_rate, bank_name, reporting_month and Q15 bank_id",
        "Seaborn heatmap, 0–50% scale, rows ordered by mean",
        "The panel includes widely separated approval levels.",
        "Rounded cells show reported rates, not customer probabilities.",
    ),
    (
        "approval_trend",
        "Approval rises across the fixed panel",
        "39 banks per month  •  195 observations",
        "Q20 reporting_month, cohort_mean",
        "line with points, zero baseline, equal banks",
        "Mean approval rises from 18.39% to 25.76% in May.",
        "The reporting basis still needs confirmation.",
    ),
    (
        "business_decline_trend",
        "Business declines fall in May",
        "39 banks per month  •  195 observations",
        "Q20 reporting_month, cohort_bd",
        "line with points, 0–100% scale",
        "Mean BD falls by 7.14 percentage points in May.",
        "BD does not establish insufficient funds.",
    ),
    (
        "technical_decline_trend",
        "Technical decline rates stay below 1% on average",
        "39 banks per month  •  195 observations",
        "Q20 reporting_month, cohort_td",
        "line with points, 0–1% scale",
        "Mean TD falls from 0.70% in April to 0.48% in May.",
        "The reporting category does not locate a fault.",
    ),
    (
        "highest_approval",
        "Highest five-month mean approval rates",
        "Top 8 of 39 banks  •  five eligible months each",
        "Q15 bank_name, mean_approval",
        "barh, descending, 0–45% scale",
        "The highest bank mean is 40.25%.",
        "Rates alone cannot establish service quality.",
    ),
    (
        "lowest_approval",
        "Lowest five-month mean approval rates",
        "Bottom 8 of 39 banks  •  five eligible months each",
        "Q15 bank_name, mean_approval",
        "barh, ascending, 0–45% scale",
        "The lowest bank mean is approximately 0.023%.",
        "Investigate reporting scope before judging performance.",
    ),
    (
        "paired_approval",
        "Every matched bank reports higher May approval",
        "April–May 2025  •  39 paired banks",
        "Q10 prior_approval, approval_rate, in_balanced_cohort",
        "Seaborn scatterplot, equal axes and identity line",
        "All 39 points lie above parity, one by only 0.01 pp.",
        "The smallest shift is one reporting increment.",
    ),
    (
        "may_changes",
        "How concentrated was the May increase?",
        "April–May 2025  •  39 paired banks",
        "Q10 approval_pp, in_balanced_cohort",
        "histplot, one-point bins, median reference",
        "29 of 39 increases exceed seven percentage points.",
        "Similar movements do not identify a cause.",
    ),
    (
        "variability",
        "Low variation can coexist with low approval",
        "39 banks  •  five eligible rates each",
        "Q15 mean_approval, sd_approval",
        "Seaborn scatterplot, population SD, zero baselines",
        "The median within-bank SD is 3.375 percentage points.",
        "Five months include a common May shift.",
    ),
    (
        "decline_mix",
        "What share of declines is technical?",
        "39 banks per month  •  mean of bank decline shares",
        "Q18 reporting_month, td_share, bd_share",
        "bar, technical share with complementary BD labels",
        "TD accounts for less than 1% of the average decline mix each month.",
        "Shares use total declines as denominator.",
    ),
    (
        "cohort_comparison",
        "Changing membership affects the approval benchmark",
        "48 eligible banks across 229 rows  •  39 fixed banks across 195 rows",
        "Q20 reporting_month, all_mean, cohort_mean",
        "two lines, distinct markers, zero baseline",
        "The fixed mean exceeds the all-bank mean in every month.",
        "The groups overlap. This is a sensitivity check.",
    ),
    (
        "rolling_approval",
        "The three-month average smooths the May jump",
        "39 banks  •  117 complete rolling windows",
        "Q16 approval_3m, reporting_month, bank_id and Q20 cohort_mean",
        "two lines, incomplete rolling windows left blank",
        "The March–May trailing average reaches 20.81%.",
        "Overlapping windows are dependent.",
    ),
]


def panel_pairs(frames):
    pairs = frames["Q10"]
    return pairs[pairs.in_balanced_cohort.eq(1) & pairs[MONTH].eq("2025-05-01")]


def draw(number: int, frames: dict, directory: Path = FIGURES, dpi: int = 220) -> Path:
    """Render one chart with context in the image itself and no reliance on notebook state."""
    slug, title, population, _, _, finding, caution = CHARTS[number - 1]
    if number not in (1, 2, 12, 13):
        population = PERIOD + "  •  " + population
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
        ax.set_xticks(range(5), MONTHS)
        ax.set_xlabel("Reporting month in 2025")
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
        ax.bar_label(bars, labels=[f"{n}   ({n/1100:.2%})" for n in v.records], padding=7)
        ax.set(xlim=(0, 665), xlabel="Active observations")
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
        matrix.columns = MONTHS
        labels = (
            np.where(matrix == 1, "Yes", "Gap") if available else matrix.map(lambda x: f"{x:.2%}")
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
            vmax=1 if available else 0.50,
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
        ax.set(xlabel="Reporting month in 2025", ylabel="")
    elif number == 4:
        sns.histplot(e, x="approval_rate", bins=np.linspace(0, 0.5, 11), color=TEAL, alpha=1, ax=ax)
        ax.set(xlabel="Approval rate", ylabel="Eligible bank-months", xlim=(0, 0.50))
        percent("x")
    elif number == 5:
        sns.boxplot(
            data=e,
            x=e[MONTH].dt.strftime("%b"),
            y="approval_rate",
            order=MONTHS,
            color="#9BCDC9",
            width=0.56,
            whis=1.5,
            ax=ax,
        )
        ax.set_xticks(range(5), [f"{m}  (n={n})" for m, n in zip(MONTHS, summary.banks)])
        ax.set(xlabel="Reporting month in 2025", ylabel="Approval rate", ylim=(0, 0.51))
        percent()
    elif number in (7, 8, 9):
        field, color, top, label = {
            7: ("cohort_mean", TEAL, 0.33, "Mean approval rate"),
            8: ("cohort_bd", AMBER, 1, "Mean business decline rate"),
            9: ("cohort_td", RED, 0.0105, "Mean technical decline rate"),
        }[number]
        y = summary[field]
        ax.plot(range(5), y, "o-", lw=3, color=color, ms=8)
        for i, v in enumerate(y):
            ax.annotate(
                f"{v:.2%}",
                (i, v),
                xytext=(0, 12),
                textcoords="offset points",
                ha="center",
                color=NAVY,
            )
        ax.set(ylim=(0, top), xlim=(-0.35, 4.35))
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
        ax.set(xlabel="Mean approval rate", xlim=(0, 0.45))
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
            xlabel="Five-month mean approval",
            ylabel="Approval SD (percentage points)",
            xlim=(-0.005, 0.43),
            ylim=(-0.15, 11),
        )
        percent("x")
    elif number == 15:
        shares = frames["Q18"]
        bars = ax.bar(range(5), shares.td_share, color=RED, width=0.6)
        ax.bar_label(
            bars,
            labels=[f"TD {t:.2%}\nBD {b:.2%}" for t, b in zip(shares.td_share, shares.bd_share)],
            padding=4,
            fontsize=10,
        )
        ax.set_ylim(0, 0.0125)
        time_axis("Technical share of declines")
        percent(decimals=1)
    else:
        trend = frames["Q16"]
        rolling = trend[trend.bank_id.isin(stats.bank_id)].groupby(MONTH).approval_3m.mean()
        second = summary.all_mean if number == 16 else rolling
        ax.plot(range(5), summary.cohort_mean, color=TEAL, lw=2.5, marker="o", label="Fixed panel")
        ax.plot(
            range(5),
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
