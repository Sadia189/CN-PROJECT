# 📡 MobileSensorSwarm — Performance Evaluation of Delay Guarantees (`CSE-3634`)

A simplified, reproducible simulation-based evaluation of a two-segment mobile wireless sensor swarm using **OMNeT++ 6.4.0** and **INET 4.7.0**, inspired by Azuaje and Aguiar (*IEEE Open Journal of the Communications Society*, 2024).

* **Course:** CSE-3634 (Computer Network Lab), Department of CSE, IIUC
* **Instructor:** Abdullahil Kafi (Assistant Professor)
* **Team:** The Five Nodes
* **Final Repository:** `https://github.com/Sadia189/CN-PROJECT`

## 🎯 Overview
Evaluates a two-segment sensor–head–sink architecture over IEEE 802.11g ERP-OFDM (`6 Mbps`) with UDP traffic across static node-count scaling ($N = 10\text{--}50$), rigid-cluster mobility ($1\text{--}3\text{ m/s}$), and our custom `TtlPendingQueue` (`FIFO + TTL`) stale-packet expiration extension.

## 📁 Key Files
* `MobileSensorSwarm.ned` & `omnetpp.ini` — Two-segment topology and simulation configurations
* `TtlPendingQueue.ned`, `TtlPendingQueue.h`, `TtlPendingQueue.cc` — Custom TTL queue module
* `analyze_results.py` & `analyze_ttl_results.py` — Metric extraction, CSVs, and plots
* `dashboard.html` & `analysis_output/` — Interactive summary and exported results
