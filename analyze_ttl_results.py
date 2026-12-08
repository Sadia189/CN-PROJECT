import glob
import os
import re
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

RESULTS_DIR = "results"
OUT_DIR = "analysis_output"
DEADLINE_MS = 50.0
GOODPUT_WINDOW_SEC = 100.0
T_CRIT_95 = 2.776445  # two-tailed t for n=5 (df=4)

TARGET_CONFIGS = [
    ("Mobility1mps",        1, "FIFO (No TTL)", 0),
    ("Mobility1mps_TTL200", 1, "TTL = 200 ms",  1),
    ("Mobility1mps_TTL100", 1, "TTL = 100 ms",  2),
    ("Mobility1mps_TTL50",  1, "TTL = 50 ms",   3),
    ("Mobility2mps",        2, "FIFO (No TTL)", 0),
    ("Mobility2mps_TTL200", 2, "TTL = 200 ms",  1),
    ("Mobility2mps_TTL100", 2, "TTL = 100 ms",  2),
    ("Mobility2mps_TTL50",  2, "TTL = 50 ms",   3),
    ("Mobility3mps",        3, "FIFO (No TTL)", 0),
    ("Mobility3mps_TTL200", 3, "TTL = 200 ms",  1),
    ("Mobility3mps_TTL100", 3, "TTL = 100 ms",  2),
    ("Mobility3mps_TTL50",  3, "TTL = 50 ms",   3),
]
CFG_META = {c[0]: (c[1], c[2], c[3]) for c in TARGET_CONFIGS}

os.makedirs(OUT_DIR, exist_ok=True)


def parse_vec_delays(vec_path):
    if not os.path.exists(vec_path):
        return []
    vids = set()
    delays_ms = []
    with open(vec_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            p = line.strip().split()
            if not p:
                continue
            if p[0] == "vector" and len(p) >= 4 and "endToEndDelay" in line and "sink" in line:
                vids.add(p[1])
            elif len(p) >= 4 and p[0] in vids:
                try:
                    v = float(p[3])
                    if np.isfinite(v) and v >= 0.0:
                        delays_ms.append(v * 1000.0)
                except ValueError:
                    pass
    return delays_ms


def parse_sca(fp):
    cfg = "Unknown"
    run_num = -1
    seed = -1
    sent = rcvd = rcvd_bytes = expired = missing_tag = 0
    d_mean = d_max = None
    in_stat = False

    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if s.startswith("attr configname "):
                cfg = s.split("attr configname ", 1)[1].strip()
            elif s.startswith("attr runnumber "):
                run_num = int(s.split("attr runnumber ", 1)[1].strip())
            elif s.startswith("attr seedset "):
                seed = int(s.split("attr seedset ", 1)[1].strip())
            elif re.match(r"^scalar MobileSensorSwarm\.sensor\[\d+\]\.app\[0\] packetSent:count\s+", s):
                sent += int(round(float(s.split()[-1])))
            elif s.startswith("scalar MobileSensorSwarm.sink.app[0] packetReceived:count "):
                rcvd = int(round(float(s.split()[-1])))
            elif s.startswith("scalar MobileSensorSwarm.sink.app[0] packetReceived:sum(packetBytes) "):
                rcvd_bytes = int(round(float(s.split()[-1])))
            elif "pendingQueue ttlExpiredCount " in s:
                expired = int(round(float(s.split()[-1])))
            elif "pendingQueue ttlMissingTagCount " in s:
                missing_tag = int(round(float(s.split()[-1])))
            elif s.startswith("statistic MobileSensorSwarm.sink.app[0] endToEndDelay:"):
                in_stat = True
            elif in_stat and s.startswith("field mean "):
                d_mean = float(s.split()[-1]) * 1000.0
            elif in_stat and s.startswith("field max "):
                d_max = float(s.split()[-1]) * 1000.0
                in_stat = False

    if cfg not in CFG_META:
        return None

    speed, policy, pol_order = CFG_META[cfg]
    vec_path = os.path.splitext(fp)[0] + ".vec"
    delays = parse_vec_delays(vec_path)

    if delays:
        p95, p99 = np.percentile(delays, [95, 99])
        on_time = sum(1 for d in delays if d <= DEADLINE_MS)
        late = len(delays) - on_time
        src = "vec"
    else:
        p95 = p99 = np.nan
        on_time = rcvd
        late = 0
        src = "missing"

    other_non_del = sent - rcvd - expired
    pdr_pct = (rcvd / sent * 100.0) if sent > 0 else 0.0
    p_d = (on_time / sent) if sent > 0 else 0.0
    late_pct = (late / sent * 100.0) if sent > 0 else 0.0
    exp_pct = (expired / sent * 100.0) if sent > 0 else 0.0
    other_pct = (other_non_del / sent * 100.0) if sent > 0 else 0.0
    goodput_kbps = (8.0 * rcvd_bytes) / GOODPUT_WINDOW_SEC / 1000.0
    fresh_goodput_kbps = (8.0 * on_time * 1000.0) / GOODPUT_WINDOW_SEC / 1000.0

    return {
        "file": os.path.basename(fp),
        "config": cfg,
        "speed_mps": speed,
        "policy": policy,
        "policy_order": pol_order,
        "run_number": run_num,
        "seedset": seed,
        "N_g_sent": sent,
        "N_r_rcvd": rcvd,
        "N_on_time_50ms": on_time,
        "N_late_gt_50ms": late,
        "N_ttl_expired": expired,
        "N_other_nondel": other_non_del,
        "MissingTag": missing_tag,
        "PDR_pct": round(pdr_pct, 3),
        "p_D_le_50ms": round(p_d, 5),
        "Late_pct": round(late_pct, 3),
        "Expired_pct": round(exp_pct, 3),
        "Other_nondel_pct": round(other_pct, 3),
        "Goodput_kbps": round(goodput_kbps, 3),
        "Fresh_goodput_kbps": round(fresh_goodput_kbps, 3),
        "Delay_mean_ms": round(d_mean, 4) if d_mean is not None else np.nan,
        "Delay_p95_ms": round(float(p95), 4) if np.isfinite(p95) else np.nan,
        "Delay_p99_ms": round(float(p99), 4) if np.isfinite(p99) else np.nan,
        "Delay_max_ms": round(d_max, 4) if d_max is not None else np.nan,
        "Pctl_source": src,
    }


def main():
    rows = []
    for fp in sorted(glob.glob(os.path.join(RESULTS_DIR, "Mobility*.sca"))):
        r = parse_sca(fp)
        if r is not None:
            rows.append(r)

    df = pd.DataFrame(rows).sort_values(["speed_mps", "policy_order", "run_number"]).reset_index(drop=True)
    df.to_csv(os.path.join(OUT_DIR, "ttl_all_runs_metrics.csv"), index=False)

    metrics = [
        "N_g_sent", "N_r_rcvd", "N_on_time_50ms", "N_late_gt_50ms", "N_ttl_expired", "N_other_nondel",
        "PDR_pct", "p_D_le_50ms", "Late_pct", "Expired_pct", "Other_nondel_pct",
        "Goodput_kbps", "Fresh_goodput_kbps", "Delay_mean_ms", "Delay_p95_ms", "Delay_p99_ms", "Delay_max_ms"
    ]

    grp = df.groupby(["config", "speed_mps", "policy", "policy_order"], as_index=False)[metrics].agg(["mean", "std"])
    grp.columns = ["_".join([c for c in col if c]).strip("_") for col in grp.columns.values]

    for m in metrics:
        n_g = df.groupby("config")[m].count().reindex(grp["config"]).values
        grp[f"{m}_ci95"] = T_CRIT_95 * grp[f"{m}_std"].fillna(0).values / np.sqrt(np.maximum(n_g, 1))

    grp = grp.sort_values(["speed_mps", "policy_order"]).reset_index(drop=True)
    grp.to_csv(os.path.join(OUT_DIR, "ttl_comparison_summary.csv"), index=False)

    print(f"Total parsed runs: {len(df)} | MissingTag sum: {df['MissingTag'].sum()} | Pctl_source: {df['Pctl_source'].value_counts().to_dict()}\n")
    print(f"{'Config':20s} | {'PDR%':7s} | {'p_D(<=50)':9s} | {'Late%':6s} | {'Exp%':6s} | {'Other%':6s} | {'Mean(ms)':9s} | {'P95(ms)':9s} | {'P99(ms)':10s} | {'Max(ms)':9s}")
    print("-" * 116)
    for _, r in grp.iterrows():
        print(
            f"{r['config']:20s} | {r['PDR_pct_mean']:6.2f}% | {r['p_D_le_50ms_mean']:9.4f} | "
            f"{r['Late_pct_mean']:5.2f}% | {r['Expired_pct_mean']:5.2f}% | {r['Other_nondel_pct_mean']:5.2f}% | "
            f"{r['Delay_mean_ms_mean']:9.2f} | {r['Delay_p95_ms_mean']:9.2f} | {r['Delay_p99_ms_mean']:10.2f} | {r['Delay_max_ms_mean']:9.2f}"
        )

    # ==========================================================
    # FIGURE 1: Tail Delay Suppression (FIFO vs FIFO + TTL)
    # ==========================================================
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.8), dpi=220, sharey=True)
    policies = ["FIFO\n(No TTL)", "TTL\n200 ms", "TTL\n100 ms", "TTL\n50 ms"]
    x = np.arange(len(policies))

    for idx, spd in enumerate([1, 2, 3]):
        ax = axes[idx]
        sub = grp[grp["speed_mps"] == spd].sort_values("policy_order")
        ax.errorbar(x, sub["Delay_mean_ms_mean"], yerr=sub["Delay_mean_ms_ci95"], marker="o", lw=2, capsize=4, color="#1f77b4", label="Mean Delay")
        ax.errorbar(x, sub["Delay_p95_ms_mean"], yerr=sub["Delay_p95_ms_ci95"], marker="^", lw=2, capsize=4, color="#ff7f0e", label="P95 Delay")
        ax.errorbar(x, sub["Delay_p99_ms_mean"], yerr=sub["Delay_p99_ms_ci95"], marker="s", lw=2, capsize=4, color="#d62728", label="P99 Delay")
        ax.axhline(DEADLINE_MS, color="#333333", linestyle=":", lw=1.6, label="Deadline D = 50 ms")
        ax.set_yscale("log")
        ax.set_ylim(1, 10000)
        ax.set_xticks(x)
        ax.set_xticklabels(policies)
        ax.set_title(f"Mobility Speed = {spd} m/s", fontweight="bold")
        ax.grid(True, which="both", linestyle="--", alpha=0.35)
        if idx == 0:
            ax.set_ylabel("End-to-End Delay (ms, log scale)")
        if idx == 2:
            ax.legend(loc="upper right", fontsize=8.5)

    fig.suptitle("FIFO vs. FIFO + TTL: Tail Delay Suppression Across Mobility Speeds (n = 5 runs, 95% CI)", fontsize=12, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    plt.savefig(os.path.join(OUT_DIR, "ttl_tail_delay_comparison.png"), dpi=220)
    plt.close()

    # ==========================================================
    # FIGURE 2: Reliability, Deadline Success & Packet Fate Trade-off
    # ==========================================================
    fig, axes = plt.subplots(1, 3, figsize=(15.5, 4.9), dpi=220, sharey=True)
    w = 0.21

    for idx, spd in enumerate([1, 2, 3]):
        ax = axes[idx]
        sub = grp[grp["speed_mps"] == spd].sort_values("policy_order")
        b1 = ax.bar(x - 1.5*w, sub["PDR_pct_mean"], width=w, yerr=sub["PDR_pct_ci95"], capsize=2.5, color="#2b8cbe", label="PDR (%)")
        b2 = ax.bar(x - 0.5*w, sub["p_D_le_50ms_mean"]*100.0, width=w, yerr=sub["p_D_le_50ms_ci95"]*100.0, capsize=2.5, color="#31a354", label="On-Time p_D (<=50ms, %)")
        b3 = ax.bar(x + 0.5*w, sub["Expired_pct_mean"], width=w, yerr=sub["Expired_pct_ci95"], capsize=2.5, color="#756bb1", label="TTL Expired (%)")
        b4 = ax.bar(x + 1.5*w, sub["Other_nondel_pct_mean"], width=w, yerr=sub["Other_nondel_pct_ci95"], capsize=2.5, color="#e6550d", label="Other Non-Del. (%)")

        ax.set_xticks(x)
        ax.set_xticklabels(policies)
        ax.set_ylim(0, 105)
        ax.set_title(f"Mobility Speed = {spd} m/s", fontweight="bold")
        ax.grid(True, axis="y", linestyle="--", alpha=0.35)
        if idx == 0:
            ax.set_ylabel("Percentage of Generated Packets (%)")
        if idx == 2:
            ax.legend(loc="upper right", fontsize=8)
        for b in b2:
            h = b.get_height()
            ax.text(b.get_x() + b.get_width()/2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=7, fontweight="bold", color="#1b5e20")

    fig.suptitle("FIFO vs. FIFO + TTL: Reliability, Deadline Compliance & Packet Fate Breakdown (n = 5 runs, 95% CI)", fontsize=12, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 1, 0.94])
    plt.savefig(os.path.join(OUT_DIR, "ttl_reliability_tradeoff.png"), dpi=220)
    plt.close()

    print("\nSaved in analysis_output/: ttl_all_runs_metrics.csv, ttl_comparison_summary.csv, ttl_tail_delay_comparison.png, ttl_reliability_tradeoff.png")


if __name__ == "__main__":
    main()
