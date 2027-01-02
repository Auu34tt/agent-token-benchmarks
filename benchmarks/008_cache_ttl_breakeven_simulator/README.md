# Prompt Cache TTL Break-Even Simulator: Claude Code (5m vs. 1h) & OpenAI Codex API (30m vs. 12h)

Extended prompt cache TTLs look like free insurance until you run the write-multiplier math. On late-2026 coding agent APIs, pinning a longer cache lifetime increases every cache write from **1.25x** to **2.0x** (Claude Code `1h`) or **2.5x** (OpenAI Codex API `12h`), while cache reads sit at **0.05x** (or **0.025x** on Claude Fable 5.2).

This zero-dependency Python 3.11 simulator models turn-by-turn prefix growth, sliding vs. fixed TTL clocks, idle pauses, and mid-session prefix busts across **5 real developer session archetypes** and **20 total runs** (`0` token-accounting errors / `0.0%` drift).

![Prompt Cache TTL Break-Even Chart](chart.svg)

## Analytical Break-Even Formula (Constant Prefix)

For a stable prefix of $P$ tokens with short-TTL write multiplier $W_{\text{short}}$, long-TTL write multiplier $W_{\text{long}}$, and cache read multiplier $R$, the exact number of short-TTL expirations $k^*$ that the long TTL must prevent to break even is:

$$k^* = \frac{W_{\text{long}} - W_{\text{short}}}{W_{\text{short}} - R}$$

| Provider / Tier Configuration | Short Write | Long Write | Read Mult | Exact $k^*$ | Prevented Expirations Needed to Win |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Claude Opus / Sonnet 5.5** (`5m` vs `1h`) | `1.25x` | `2.00x` | `0.05x` | `0.6250` | **>= 1** |
| **Claude Fable 5.2** (`5m` vs `1h`) | `1.25x` | `2.00x` | `0.025x` | `0.6122` | **>= 1** |
| **Claude Standard API** (`5m` vs `1h`) | `1.25x` | `2.00x` | `0.10x` | `0.6522` | **>= 1** |
| **OpenAI Codex API** (`30m` vs `12h`) | `1.25x` | `2.50x` | `0.05x` | `1.0417` | **>= 2** |
| **OpenAI GPT-6 Luna** (`30m` vs `12h`) | `1.25x` | `2.50x` | `0.10x` | `1.0870` | **>= 2** |

## Multi-Turn Session Simulation Results

Pricing basis: **Claude Code `Opus 5.5`** (`$4.00 / 1M` base input; `5m` sliding `1.25x` write vs `1h` sliding `2.0x` write; `0.05x` read) and **OpenAI Codex API `GPT-6.2 Sol`** (`$2.00 / 1M` base input; `30m` sliding `1.25x` write vs `12h` fixed `2.5x` write; `0.05x` read).

| Session Archetype | Claude `5m` | Claude `1h` | Claude `1h` Delta | Codex `30m` | Codex `12h` | Codex `12h` Delta |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Tight Bugfix Sprint** (`20t`, `45s` gaps, `0` pauses) | `$0.7808` | `$1.0988` | **+40.73%** (`5m` wins) | `$0.3904` | `$0.6554` | **+67.88%** (`30m` wins) |
| **PR Review Loop** (`20t`, `2x 12m` diff pauses) | `$1.6358` | `$1.2509` | **-23.53%** (`1h` wins) | `$0.4447` | `$0.7460` | **+67.74%** (`30m` wins) |
| **Deep Refactor (3h)** (`24t`, `2x 45m` + `1x 15m`) | `$2.6040` | `$1.6770` | **-35.60%** (`1h` wins) | `$1.0740` | `$0.9935` | **-7.50%** (`12h` wins) |
| **Hourly Cron Agent** (`10x 65m` wakes, `40K` prefix) | `$2.0000` | `$3.2000` | **+60.00%** (`5m` wins*) | `$1.0000` | `$0.2360` | **-76.40%** (`12h` wins) |
| **Edge Case: 12m Pause + Mid-Session Bust** (`20t`, `/model` bust at T11) | `$1.5494` | `$1.8749` | **+21.01%** (`5m` wins) | `$0.6367` | `$1.1380` | **+78.73%** (`30m` wins) |

*\*In the `65m` cron workload, both Claude `5m` (`$2.00`) and Claude `1h` (`$3.20`) miss on every wake and cost more than `$1.60` uncached.*

## When Extended TTL Loses Money

1. **Fast iterative sprints with zero pauses:** Every newly appended turn writes at `2.0x`–`2.5x` instead of `1.25x`, adding **+40.73%** (Claude `1h`) to **+67.88%** (Codex `12h`) in wasted input spend.
2. **Mid-session prefix busts (`/model`, volatile timestamps, or tool-list edits):** A single mid-session prefix invalidation at Turn 11 forces a full re-write of the accumulated context at the higher multiplier, flipping Claude `1h` from a `-23.53%` win into a **+21.01% loss** (and Codex `12h` into a **+78.73% loss**).
3. **Cron intervals just past the TTL boundary:** Waking a Claude `1h` agent every `65m` expires the cache 5 minutes before every run, paying `2.0x` write on every turn (**+60.00%** vs `5m`, **+100.0%** vs uncached).
4. **Fixed vs. sliding clock asymmetry:** Codex `12h` reads do not restart the 12-hour clock, and upgrading from `30m` to `12h` mid-session grants zero credit for the prior write.

## Reproduce Locally

```bash
python3 benchmarks/008_cache_ttl_breakeven_simulator/bench.py
```

- **Script:** [`bench.py`](bench.py)
- **Raw Data:** [`results.json`](results.json) (20 runs, `0` accounting errors)
- **Chart:** [`chart.svg`](chart.svg)
