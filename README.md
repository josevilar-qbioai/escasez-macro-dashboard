# ⚡ Scarcity & Resilience Thesis — Dashboard

🌐 **Language / Idioma:** English | [Español](README_ES.md)

**[→ View live dashboard](https://josevilar-qbioai.github.io/escasez-macro-dashboard/)**

Macro validation dashboard for the *Scarcity and Resilience* investment thesis, updated automatically with Yahoo Finance data.

---

## What it shows

### ⚡ SCARCITY Score
Composite indicator 0–100% calculated from **12 binary signals** grouped by thesis pillar. Measures in real time whether the macro environment is favourable to the investment hypothesis.

| Status | Score | Meaning |
|--------|-------|---------|
| 🟢 THESIS RUNNING | ≥ 65% | All pillars aligned |
| 🟡 MIXED SIGNALS | 40–64% | Partially favourable environment |
| 🔴 WEAK THESIS | < 40% | Defensive mode |

### 🔴🟢 SOX / Copper Correlation
Technological paradigm-shift detector. Compares the monthly momentum of semiconductors (SOX) with copper:

| Status | Condition | Action |
|--------|-----------|--------|
| 🟢 CONSTRUCTION ERA | SOX ↑ and Copper ↑ | Full thesis running |
| 🔴 DIVERGENCE · ALERT | SOX ↑ / Copper ↓ | AI miniaturising — reduce metals |
| 🟡 PHYSICAL SCARCITY | SOX ↓ / Copper ↑ | Strong metals, wait for SOX rebound |
| 🔴 CONTRACTION | SOX ↓ and Copper ↓ | Defensive mode |

### 📊 Signals by pillar

**AI Self-Replication**
- 📡 SOX Semiconductors — proxy K and γ, forward AI capex
- 💻 NASDAQ Tech — global tech momentum
- 🤖 ROBO Robotics — Wave 2: physical automation
- ⚛ QTUM Quantum Computing — Wave 3/4: post-silicon

**Digital Scarcity**
- ₿ BTC momentum — programmed store of value
- ₿ BTC vs NASDAQ — Bitcoin relative strength

**Energy / Grid**
- ⚛️ Uranium (Cameco) — firm 24/7 energy for AI
- ⚡ XLU Utilities — PPAs with hyperscalers

**Physical Scarcity**
- 🟠 Copper — electrification and robotics
- 🥇 Gold — hedge against fiat debasement

**Resilience**
- 📈 Spread 10Y−13W — yield curve health
- 😰 VIX — implied market volatility

---

## Mathematical model

```
V(t) = Capital × (1+r)ᵗ × Φ_L(t) / Φ_L(0)

Φ_L(t) = 1 + K / (1 + e^(−γ·(t−t₀)))
```

Where `Φ_L(t)` is the logistic technology-adoption function that captures the non-linear growth acceleration when AI enters the self-replication phase.

---

## Model parameters

The dashboard said whether the environment was favourable; it did not say what the data imply for the model's parameters. The **Model parameters** card compares the **implied r** (the SOX 12-month change divided by 100, as in the paper) with each scenario's r, and shows the detector state with how many observations it has held, the assumed t₀ and the series coverage.

γ and K are not measured there: γ is calibrated from model release cadence and K is a scenario.

## Shift towards energy capital

Three new monthly FRED series:

| Key | FRED series | What it measures |
|-----|-------------|------------------|
| `ELECPROD` | `IPUTIL` | Industrial production of electric and gas utilities |
| `ELECPRICE` | `APU000072610` | Average US price per kWh |
| `COMPUTEPPI` | `WPU3811` | Data processing price (PPI) |

If cognitive work gets cheaper while electricity rises in output and in price, the shift shows up there. These are US, monthly and lag by weeks: they show direction, not timing.

The recorder also stores the **12-month change** for every market indicator (it previously downloaded only 35 days of history).

## Historical series

`historico/macro_snapshot.json` only holds the current snapshot: every run overwrites the previous one. So the generator also appends one row per day to **`historico/serie.jsonl`** (one JSON line per data date, not per run; if the same day is run again, the row is replaced).

Each row carries the data date, the Score, the SOX/Copper detector state, the 12 signals, each indicator's value and monthly change, and which sources failed to respond. That is what backtesting the score, dating the detector states and calibrating K and t₀ require.

## Data warnings

The workflow uses `continue-on-error`, so a failing source does not break the run. To keep that from going unnoticed, the dashboard shows the age of the data next to its date and, where relevant, a warning:

- **Data older than 4 days** — the daily workflow is probably stopped. GitHub disables scheduled jobs after 60 days without repository activity.
- **Sources that did not respond** — Yahoo Finance, FRED, LME/Westmetall or Yellowcake, with the missing keys. Signals that depend on those sources are not reliable that day.

## Updates

The dashboard is regenerated automatically on every push via GitHub Actions. Macro data is downloaded from Yahoo Finance.

---

*Jose Vilar · UOC Data Science · 2026*
