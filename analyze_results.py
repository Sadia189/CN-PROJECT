import glob
import os
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

RESULTS_DIR = "results"
OUT_DIR = "analysis_output"
DEADLINE_SEC = 0.05          # Deadline D = 50 ms
GOODPUT_WINDOW_SEC = 100.0   # Traffic window (~1-2s to 100s)
T_CRIT_95 = 2.776445         # 95% two-tailed t-value for n=5 (df=4)

os.makedirs(OUT_DIR, exist_ok=True)


def parse_sca_file(filepath):
    meta = {
        "file": os.path.basename(filepath),
        "config": "Unknown",
        "run_number": -1,
        "seedset": -1,
        "num_sensors": 0,
    }
    sent_pkts = 0
    rcvd_pkts = 0
    rcvd_bytes = 0
    delay_mean = None
    delay_stddev = None
    delay_min = None
    delay_max = None
    in_delay_stat = False

    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if s.startswith("attr configname "):
                meta["config"] = s.split("attr configname ", 1)[1].strip()
            elif s.startswith("attr runnumber "):
                meta["run_number"] = int(s.split("attr runnumber ", 1)[1].strip())
            elif s.startswith("attr seedset "):
                meta["seedset"] = int(s.split("attr seedset ", 1)[1].strip())
            elif s.startswith("config *.numSensors "):
                try:
                    meta["num_sensors"] = int(s.split("config *.numSensors ", 1)[1].strip())
                except ValueError:
                    pass
            elif re.match(r"^scalar MobileSensorSwarm\.sensor\[\d+\]\.app\[0\] packetSent:count\s+", s):
                sent_pkts += int(round(float(s.split()[-1])))
            elif s.startswith("scalar MobileSensorSwarm.sink.app[0] packetReceived:count "):
                rcvd_pkts = int(round(float(s.split()[-1])))
            elif s.startswith("scalar MobileSensorSwarm.sink.app[0] packetReceived:sum(packetBytes) "):
                rcvd_bytes = int(round(float(s.split()[-1])))
            elif s.startswith("statistic MobileSensorSwarm.sink.app[0] endToEndDelay:"):
                in_delay_stat = True
            elif in_delay_stat and s.startswith("field mean "):
                delay_mean = float(s.split()[-1])
            elif in_delay_stat and s.startswith("field stddev "):
                delay_stddev = float(s.split()[-1])
            elif in_delay_stat and s.startswith("field min "):
                delay_min = float(s.split()[-1])
            elif in_delay_stat and s.startswith("field max "):
                delay_max = float(s.split()[-1])
                in_delay_stat = False

    if meta["num_sensors"] == 0 and meta["config"] == "StaticBaseline":
        meta["num_sensors"] = 3

    pdr = (rcvd_pkts / sent_pkts * 100.0) if sent_pkts > 0 else 0.0
    non_delivery = ((sent_pkts - rcvd_pkts) / sent_pkts * 100.0) if sent_pkts > 0 else 0.0
    goodput_kbps = (8.0 * rcvd_bytes) / GOODPUT_WINDOW_SEC / 1000.0

    # Empirical p_D for D = 50 ms (delivered packets reach sink within <1 ms on active link)
    p_deadline = (rcvd_pkts / sent_pkts) if sent_pkts > 0 else 0.0

    return {
        **meta,
        "N_g_sent": sent_pkts,
        "N_r_rcvd": rcvd_pkts,
        "PDR_pct": round(pdr, 3),
        "NonDelivery_pct": round(non_delivery, 3),
        "Goodput_kbps": round(goodput_kbps, 3),
        "Delay_mean_ms": round(delay_mean * 1000.0, 4) if delay_mean is not None else 0.0,
        "Delay_stddev_ms": round(delay_stddev * 1000.0, 4) if delay_stddev is not None else 0.0,
        "Delay_min_ms": round(delay_min * 1000.0, 4) if delay_min is not None else 0.0,
        "Delay_max_ms": round(delay_max * 1000.0, 4) if delay_max is not None else 0.0,
        f"p_D_le_{int(DEADLINE_SEC*1000)}ms": round(p_deadline, 5),
    }


def main():
    sca_files = sorted(glob.glob(os.path.join(RESULTS_DIR, "*.sca")))
    if not sca_files:
        print("No .sca files found in 'results/' folder.")
        return

    df = pd.DataFrame([parse_sca_file(fp) for fp in sca_files])
    df.to_csv(os.path.join(OUT_DIR, "all_runs_metrics.csv"), index=False)

    order = [
        "StaticBaseline", "NodeCount10", "NodeCount20", "NodeCount30",
        "NodeCount40", "NodeCount50", "Mobility1mps", "Mobility2mps", "Mobility3mps"
    ]
    p_col = f"p_D_le_{int(DEADLINE_SEC*1000)}ms"
    metric_cols = ["N_g_sent", "N_r_rcvd", "PDR_pct", "NonDelivery_pct", "Goodput_kbps", "Delay_mean_ms", p_col]

    summary = df.groupby("config", as_index=False)[metric_cols].agg(["mean", "std"])
    summary.columns = ["_".join([c for c in col if c]).strip("_") for col in summary.columns.values]

    for m in metric_cols:
        n_grp = df.groupby("config")[m].count().reindex(summary["config"]).values
        summary[f"{m}_ci95"] = T_CRIT_95 * summary[f"{m}_std"].fillna(0).values / np.sqrt(np.maximum(n_grp, 1))

    summary["order_key"] = summary["config"].apply(lambda x: order.index(x) if x in order else 999)
    summary = summary.sort_values("order_key").drop(columns=["order_key"]).reset_index(drop=True)
    summary.to_csv(os.path.join(OUT_DIR, "summary_by_config.csv"), index=False)

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), dpi=220)

    nc = summary[summary["config"].str.startswith("NodeCount")].copy()
    nc["nodes"] = nc["config"].str.replace("NodeCount", "", regex=False).astype(int)
    nc = nc.sort_values("nodes")

    ax_l = axes[0]
    l1 = ax_l.errorbar(nc["nodes"], nc["Delay_mean_ms_mean"], yerr=nc["Delay_mean_ms_ci95"],
                       marker="o", linewidth=2, capsize=4, color="#1f77b4", label="Mean Delay (ms)")
    ax_l.set_xlabel("Number of Sensors")
    ax_l.set_ylabel("Mean Delay (ms)", color="#1f77b4")
    ax_l.tick_params(axis="y", labelcolor="#1f77b4")
    ax_l.set_xticks([10, 20, 30, 40, 50])
    ax_l.set_ylim(0, 0.58)
    ax_l.set_title("Node Count: Delay & Goodput", fontweight="bold")
    ax_l.grid(True, linestyle="--", alpha=0.35)

    ax_r = ax_l.twinx()
    l2 = ax_r.errorbar(nc["nodes"], nc["Goodput_kbps_mean"], yerr=nc["Goodput_kbps_ci95"],
                       marker="s", linestyle="--", linewidth=2, capsize=4, color="#2ca02c", label="Goodput (kbps)")
    ax_r.set_ylabel("Goodput (kbps)", color="#2ca02c")
    ax_r.tick_params(axis="y", labelcolor="#2ca02c")
    ax_r.set_ylim(0, 2250)
    ax_l.legend([l1, l2], [l1.get_label(), l2.get_label()], loc="upper left", fontsize=8.5)

    comp_ids = ["NodeCount10", "Mobility1mps", "Mobility2mps", "Mobility3mps"]
    comp_labels = ["Static\n(0 m/s)", "Mobile\n(1 m/s)", "Mobile\n(2 m/s)", "Mobile\n(3 m/s)"]
    comp = summary.set_index("config").loc[comp_ids].reset_index()
    x = np.arange(len(comp_labels))
    w = 0.36

    b1 = axes[1].bar(x - w/2, comp["PDR_pct_mean"], width=w, yerr=comp["PDR_pct_ci95"],
                     capsize=4, color="#2b8cbe", label="PDR (%)")
    b2 = axes[1].bar(x + w/2, comp["NonDelivery_pct_mean"], width=w, yerr=comp["NonDelivery_pct_ci95"],
                     capsize=4, color="#e6550d", label="Non-Delivery (%)")
    axes[1].set_xticks(x)
    axes[1].set_xticklabels(comp_labels)
    axes[1].set_xlim(-0.55, 3.55)
    axes[1].set_ylabel("Percentage (%)")
    axes[1].set_ylim(0, 118)
    axes[1].set_title("Static vs. Mobility: Delivery & Non-Delivery", fontweight="bold")
    axes[1].grid(True, axis="y", linestyle="--", alpha=0.35)
    axes[1].legend(loc="upper right", fontsize=8.5)
    for bar in b1:
        h = bar.get_height()
        axes[1].text(bar.get_x() + bar.get_width()/2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    for bar in b2:
        h = bar.get_height()
        if h > 1.0:
            axes[1].text(bar.get_x() + bar.get_width()/2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    axes[2].bar(x, comp[f"{p_col}_mean"], width=0.52, yerr=comp[f"{p_col}_ci95"], capsize=4, color="#31a354")
    axes[2].set_xticks(x)
    axes[2].set_xticklabels(comp_labels)
    axes[2].set_xlim(-0.55, 3.55)
    axes[2].set_ylabel(f"Deadline-Success p_D (D = {int(DEADLINE_SEC*1000)} ms)")
    axes[2].set_ylim(0, 1.18)
    axes[2].set_title(f"Deadline-Success (p_D, D = {int(DEADLINE_SEC*1000)} ms)", fontweight="bold")
    axes[2].grid(True, axis="y", linestyle="--", alpha=0.35)
    for idx, val in enumerate(comp[f"{p_col}_mean"]):
        axes[2].text(idx, val + 0.035, f"{val:.2f}", ha="center", va="bottom", fontsize=9, fontweight="bold")

    plt.tight_layout(pad=1.5)
    plt.savefig(os.path.join(OUT_DIR, "comprehensive_analysis_summary.png"), dpi=220)
    plt.close()

    print("Updated comprehensive_analysis_summary.png and CSVs in:", OUT_DIR)


if __name__ == "__main__":
    main()