import glob
import os
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

RESULTS_DIR = "results"
OUT_DIR = "analysis_output"
DEADLINE_SEC = 0.05           # Deadline D = 50 ms
GOODPUT_WINDOW_SEC = 100.0    # Nominal traffic window (100 s)
PER_NODE_OFFERED_KBPS = 40.0  # 1000B / exp(0.2s) = 40 kbps per sensor
T_CRIT_95 = 2.776445          # 95% two-tailed t-value for n=5 (df=4)

CONFIG_SENSOR_MAP = {
    "StaticBaseline": 3,
    "NodeCount10": 10,
    "NodeCount20": 20,
    "NodeCount30": 30,
    "NodeCount40": 40,
    "NodeCount50": 50,
    "Mobility1mps": 10,
    "Mobility2mps": 10,
    "Mobility3mps": 10,
}

os.makedirs(OUT_DIR, exist_ok=True)


def parse_vec_delays(vec_filepath):
    """Extract all delivered end-to-end delays (in ms) from sink vector in .vec file."""
    if not vec_filepath or not os.path.exists(vec_filepath):
        return []

    target_vec_ids = set()
    delays_ms = []

    with open(vec_filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.strip().split()
            if not parts:
                continue
            if parts[0] == "vector" and len(parts) >= 4:
                vec_id = parts[1]
                if "endToEndDelay" in line and "sink" in line:
                    target_vec_ids.add(vec_id)
            elif len(parts) >= 4 and parts[0] in target_vec_ids:
                try:
                    val_sec = float(parts[3])
                    if np.isfinite(val_sec) and val_sec >= 0.0:
                        delays_ms.append(val_sec * 1000.0)
                except ValueError:
                    pass

    return delays_ms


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
            elif s.startswith("par MobileSensorSwarm numSensors "):
                try:
                    meta["num_sensors"] = int(s.split("par MobileSensorSwarm numSensors ", 1)[1].strip())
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

    # Keep only the 9 baseline configurations (exclude *_TTL* runs)
    if meta["config"] not in CONFIG_SENSOR_MAP:
        return None

    if meta["num_sensors"] <= 0:
        meta["num_sensors"] = CONFIG_SENSOR_MAP[meta["config"]]

    pdr = (rcvd_pkts / sent_pkts * 100.0) if sent_pkts > 0 else 0.0
    non_delivery = ((sent_pkts - rcvd_pkts) / sent_pkts * 100.0) if sent_pkts > 0 else 0.0
    goodput_kbps = (8.0 * rcvd_bytes) / GOODPUT_WINDOW_SEC / 1000.0
    offered_load_kbps = PER_NODE_OFFERED_KBPS * meta["num_sensors"]
    goodput_eff_pct = (goodput_kbps / offered_load_kbps * 100.0) if offered_load_kbps > 0 else 0.0

    vec_path = os.path.splitext(filepath)[0] + ".vec"
    delays_ms = parse_vec_delays(vec_path)

    if delays_ms:
        p95, p99 = np.percentile(delays_ms, [95, 99])
        p95_ms = round(float(p95), 4)
        p99_ms = round(float(p99), 4)
        n_within_deadline = sum(1 for d in delays_ms if d <= DEADLINE_SEC * 1000.0)
        p_deadline = (n_within_deadline / sent_pkts) if sent_pkts > 0 else 0.0
        pctl_source = "vec"
    else:
        p95_ms = np.nan
        p99_ms = np.nan
        p_deadline = (rcvd_pkts / sent_pkts) if sent_pkts > 0 else 0.0
        pctl_source = "missing"

    return {
        **meta,
        "N_g_sent": sent_pkts,
        "N_r_rcvd": rcvd_pkts,
        "PDR_pct": round(pdr, 3),
        "NonDelivery_pct": round(non_delivery, 3),
        "Offered_load_kbps": round(offered_load_kbps, 3),
        "Goodput_kbps": round(goodput_kbps, 3),
        "Goodput_efficiency_pct": round(goodput_eff_pct, 2),
        "Delay_mean_ms": round(delay_mean * 1000.0, 4) if delay_mean is not None else 0.0,
        "Delay_p95_ms": p95_ms,
        "Delay_p99_ms": p99_ms,
        "Delay_stddev_ms": round(delay_stddev * 1000.0, 4) if delay_stddev is not None else 0.0,
        "Delay_min_ms": round(delay_min * 1000.0, 4) if delay_min is not None else 0.0,
        "Delay_max_ms": round(delay_max * 1000.0, 4) if delay_max is not None else 0.0,
        f"p_D_le_{int(DEADLINE_SEC*1000)}ms": round(p_deadline, 5),
        "Pctl_source": pctl_source,
    }


def main():
    sca_files = sorted(glob.glob(os.path.join(RESULTS_DIR, "*.sca")))
    if not sca_files:
        print("No .sca files found in 'results/' folder.")
        return

    rows = [parse_sca_file(fp) for fp in sca_files]
    df = pd.DataFrame([r for r in rows if r is not None])

    order = list(CONFIG_SENSOR_MAP.keys())
    df["order_key"] = df["config"].apply(lambda x: order.index(x) if x in order else 999)
    df = df.sort_values(["order_key", "run_number"]).drop(columns=["order_key"]).reset_index(drop=True)
    df.to_csv(os.path.join(OUT_DIR, "all_runs_metrics.csv"), index=False)

    p_col = f"p_D_le_{int(DEADLINE_SEC*1000)}ms"
    metric_cols = [
        "num_sensors", "N_g_sent", "N_r_rcvd", "PDR_pct", "NonDelivery_pct",
        "Offered_load_kbps", "Goodput_kbps", "Goodput_efficiency_pct",
        "Delay_mean_ms", "Delay_p95_ms", "Delay_p99_ms", "Delay_max_ms", p_col
    ]

    summary = df.groupby("config", as_index=False)[metric_cols].agg(["mean", "std"])
    summary.columns = ["_".join([c for c in col if c]).strip("_") for col in summary.columns.values]

    for m in metric_cols:
        n_grp = df.groupby("config")[m].count().reindex(summary["config"]).values
        summary[f"{m}_ci95"] = T_CRIT_95 * summary[f"{m}_std"].fillna(0).values / np.sqrt(np.maximum(n_grp, 1))

    summary["order_key"] = summary["config"].apply(lambda x: order.index(x) if x in order else 999)
    summary = summary.sort_values("order_key").drop(columns=["order_key"]).reset_index(drop=True)
    summary.to_csv(os.path.join(OUT_DIR, "summary_by_config.csv"), index=False)

    nc = summary[summary["config"].str.startswith("NodeCount")].copy()
    nc["nodes"] = nc["config"].str.replace("NodeCount", "", regex=False).astype(int)
    nc = nc.sort_values("nodes")

    comp_ids = ["NodeCount10", "Mobility1mps", "Mobility2mps", "Mobility3mps"]
    comp_labels = ["Static\n(0 m/s)", "Mobile\n(1 m/s)", "Mobile\n(2 m/s)", "Mobile\n(3 m/s)"]
    comp = summary.set_index("config").loc[comp_ids].reset_index()
    x = np.arange(len(comp_labels))

    # FIGURE 1: 3-Panel Comprehensive Summary
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8), dpi=220)

    ax_l = axes[0]
    l1 = ax_l.errorbar(nc["nodes"], nc["Delay_mean_ms_mean"], yerr=nc["Delay_mean_ms_ci95"],
                       marker="o", linewidth=2, capsize=4, color="#1f77b4", label="Mean Delay (ms)")
    ax_l.set_xlabel("Number of Sensors")
    ax_l.set_ylabel("Mean Delay (ms)", color="#1f77b4")
    ax_l.tick_params(axis="y", labelcolor="#1f77b4")
    ax_l.set_xticks([10, 20, 30, 40, 50])
    ax_l.set_ylim(0, max(4.0, (nc["Delay_mean_ms_mean"] + nc["Delay_mean_ms_ci95"]).max() * 1.15))
    ax_l.set_title("Node Count: Delay & Goodput", fontweight="bold")
    ax_l.grid(True, linestyle="--", alpha=0.35)

    ax_r = ax_l.twinx()
    l2 = ax_r.errorbar(nc["nodes"], nc["Goodput_kbps_mean"], yerr=nc["Goodput_kbps_ci95"],
                       marker="s", linestyle="--", linewidth=2, capsize=4, color="#2ca02c", label="Goodput (kbps)")
    ax_r.set_ylabel("Goodput (kbps)", color="#2ca02c")
    ax_r.tick_params(axis="y", labelcolor="#2ca02c")
    ax_r.set_ylim(0, max(2250, (nc["Goodput_kbps_mean"] + nc["Goodput_kbps_ci95"]).max() * 1.15))
    ax_l.legend([l1, l2], [l1.get_label(), l2.get_label()], loc="upper left", fontsize=8.5)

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

    # FIGURE 2: Node Count Scaling
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.7), dpi=220)
    nodes = nc["nodes"].values

    ax = axes[0]
    ax.errorbar(nodes, nc["Delay_mean_ms_mean"], yerr=nc["Delay_mean_ms_ci95"], marker="o", lw=2, capsize=4, color="#1f77b4", label="Mean Delay")
    ax.errorbar(nodes, nc["Delay_p95_ms_mean"], yerr=nc["Delay_p95_ms_ci95"], marker="^", lw=2, capsize=4, color="#ff7f0e", label="P95 Delay")
    ax.errorbar(nodes, nc["Delay_p99_ms_mean"], yerr=nc["Delay_p99_ms_ci95"], marker="s", lw=2, capsize=4, color="#d62728", label="P99 Delay")
    ax.set_title("Node Count Scaling: End-to-End Delay Distribution\n(n = 5 runs, error bars = 95% CI)", fontweight="bold")
    ax.set_xlabel("Number of Sensor Nodes (N)")
    ax.set_ylabel("End-to-End Delay (ms)")
    ax.set_xticks(nodes)
    ax.set_ylim(0, max(10.2, (nc["Delay_p99_ms_mean"] + nc["Delay_p99_ms_ci95"]).max() * 1.15))
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper left")

    ax = axes[1]
    bars = ax.bar(nodes, nc["Goodput_kbps_mean"], width=5.5, yerr=nc["Goodput_kbps_ci95"], capsize=4, color="#2ca02c", alpha=0.85, label="Measured Goodput (T = 100 s)")
    ax.plot(nodes, nc["Offered_load_kbps_mean"], "k--o", lw=1.6, markersize=5, label="Nominal Offered Load (40N kbps)")
    ax.set_title("Node Count Scaling: Application Goodput vs. Offered Load\n(n = 5 runs, error bars = 95% CI)", fontweight="bold")
    ax.set_xlabel("Number of Sensor Nodes (N)")
    ax.set_ylabel("Throughput / Load (kbps)")
    ax.set_xticks(nodes)
    ax.set_ylim(0, 2350)
    ax.grid(True, axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper left")
    for b, eff in zip(bars, nc["Goodput_efficiency_pct_mean"]):
        ax.text(b.get_x() + b.get_width()/2, b.get_height() + 45, f"{eff:.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")

    plt.tight_layout(pad=1.5)
    plt.savefig(os.path.join(OUT_DIR, "node_count_analysis.png"), dpi=220)
    plt.close()

    # FIGURE 3: Mobility Analysis
    fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.8), dpi=220)
    w3 = 0.26

    ax = axes[0]
    b1 = ax.bar(x - w3, comp["PDR_pct_mean"], width=w3, yerr=comp["PDR_pct_ci95"], capsize=3, color="#2b8cbe", label="PDR (%)")
    b2 = ax.bar(x, comp[f"{p_col}_mean"] * 100.0, width=w3, yerr=comp[f"{p_col}_ci95"] * 100.0, capsize=3, color="#31a354", label="Deadline Success p_D (<=50 ms, %)")
    b3 = ax.bar(x + w3, comp["NonDelivery_pct_mean"], width=w3, yerr=comp["NonDelivery_pct_ci95"], capsize=3, color="#e6550d", label="Non-Delivery (%)")
    ax.set_title("Static vs. Mobility (N = 10): Reliability & Deadline Compliance\n(n = 5 runs, error bars = 95% CI)", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(comp_labels)
    ax.set_ylabel("Percentage of Generated Packets (%)")
    ax.set_ylim(0, 118)
    ax.grid(True, axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=8.5)
    for grp in [b1, b2, b3]:
        for b in grp:
            h = b.get_height()
            if h > 0.5:
                ax.text(b.get_x() + b.get_width()/2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    ax = axes[1]
    speeds = [0, 1, 2, 3]
    ax.errorbar(speeds, comp["Delay_mean_ms_mean"], yerr=comp["Delay_mean_ms_ci95"], marker="o", lw=2, capsize=4, color="#1f77b4", label="Mean Delay (ms)")
    ax.errorbar(speeds, comp["Delay_p95_ms_mean"], yerr=comp["Delay_p95_ms_ci95"], marker="^", lw=2, capsize=4, color="#ff7f0e", label="P95 Delay (ms)")
    ax.errorbar(speeds, comp["Delay_p99_ms_mean"], yerr=comp["Delay_p99_ms_ci95"], marker="s", lw=2, capsize=4, color="#d62728", label="P99 Delay (ms)")
    ax.axhline(DEADLINE_SEC * 1000.0, color="#333333", linestyle=":", lw=1.6, label=f"Deadline D = {int(DEADLINE_SEC*1000)} ms")
    ax.set_yscale("log")
    ax.set_title("Mobility Speed vs. Tail Delay Escalation (Log Scale)\n(n = 5 runs, error bars = 95% CI)", fontweight="bold")
    ax.set_xlabel("Cluster Mobility Speed (m/s)")
    ax.set_ylabel("End-to-End Delay (ms, log scale)")
    ax.set_xticks(speeds)
    ax.set_xticklabels(["0 (Static)", "1", "2", "3"])
    ax.set_ylim(1, 10000)
    ax.grid(True, which="both", linestyle="--", alpha=0.35)
    ax.legend(loc="upper left", fontsize=8.5)

    plt.tight_layout(pad=1.5)
    plt.savefig(os.path.join(OUT_DIR, "mobility_analysis.png"), dpi=220)
    plt.close()

    print(f"Baseline parsed runs: {len(df)} | Generated CSVs and 3 PNGs in: {OUT_DIR}")


if __name__ == "__main__":
    main()
