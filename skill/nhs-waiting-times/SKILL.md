---
name: nhs-waiting-times
description: Answer questions about NHS England hospital waiting times and trust quality. Covers current waits for a first appointment or treatment at a named trust, which trusts have the shortest or longest waits for a specialty (nationally or by region), whether waits are improving or worsening, and CQC ratings. Use when the user asks about NHS waiting lists, referral-to-treatment (RTT) times, choosing an NHS hospital, comparing trusts, or how long they will wait for a specialty at a hospital. England only. Official open data, refreshed weekly, no API keys.
---

# NHS waiting times

Answers come from a read-only SQLite snapshot of three official sources, queried with `scripts/nhs.py` (Python 3.9+, standard library only). Every command prints JSON.

**Network use (disclosed):** on first run, and when the cached copy is over 7 days old, the script downloads `nhs_intel.db` (~17 MB) and its SHA-256 checksum from the public GitHub release `https://github.com/Roberto-Pecora/nhs-intelligence-mcp/releases/latest/download/`, verifies it, and caches it at `~/.cache/nhs-waiting-times/`. It makes no other network calls, sends nothing, and reads no credentials or environment variables. If the download fails it uses the cached copy and adds a `warning` to the output. Pass `--db /path/to/nhs_intel.db` to work fully offline.

```bash
python3 scripts/nhs.py <command> [options]
```

## Workflow

1. **Run `info` once per conversation** and tell the user the snapshot dates (My Planned Care `latest`, RTT `latest_month`). Never present a figure without its `as_of` date.
2. **Resolve names loosely.** `--trust` takes an RTT provider code (`RJ1`), a full name, or a fragment (`"kings college"`). On `found: false` with `candidates`, pick the obvious one or ask the user; with no match, run `trusts --search`.
3. **Pick the command** from the table below.
4. **Answer in plain English**, quoting weeks and dates, and add the attribution line from `info` when presenting data in a document or report.

| Question | Command |
|---|---|
| "How long is the wait for X at Y?" | `wait --trust Y --specialty X` |
| All specialties at one trust | `wait --trust Y` |
| "Shortest/longest waits for X (in London)?" | `rank --specialty X [--region London] [--shortest] [--limit 10]` |
| "Are waits getting better at Y?" | `trend --trust Y --specialty X` |
| Full picture of one trust | `profile --trust Y --specialty X` |
| Which trusts exist / in a region | `trusts [--search text] [--region R]` |
| Valid specialty names | `specialties` |
| Anything else | `sql "SELECT ..."` (read-only; schema in `references/data.md`) |

`--metric first|treatment` (on `rank`, `trend`, `profile`) switches between waiting for a **first outpatient appointment** (default) and waiting for **treatment**.

## Reading the numbers

- `average_wait_weeks`: typical wait reported by the trust on My Planned Care (weekly).
- `eight_in_ten_within_weeks`: 8 in 10 patients were seen within this many weeks. It's a better "worst realistic case" than the average.
- `monthly_rtt_median`: NHS England's official median wait for **everyone still on the list** (incomplete pathways), monthly, about 2 months behind.
- The weekly and monthly series measure different things and can move in opposite directions. A trust can be clearing new referrals faster (weekly improving) while long-waiters still accumulate (RTT median worsening). If they disagree, report both and say why.
- `direction` is `flat` when the change is under 5% of the starting wait.
- `weeks: null` in a ranking means the trust lists the specialty but publishes no figure. Say so; never treat it as zero.

## Rules

- **Never invent a figure.** On `found: false` or `null`, say the data isn't held and give the `reason`.
- Coverage: 131 acute trusts on My Planned Care (74 specialties), ~150 trusts in RTT, ~170 with CQC ratings. Mental-health and community trusts usually have RTT and CQC data but no My Planned Care page.
- Some specialties (e.g. Paediatrics, Breast) have no RTT equivalent, so only the weekly trend exists.
- CQC: the snapshot holds the **overall** rating only. For per-domain ratings or a newer inspection, point the user to cqc.org.uk.
- This is published statistics, not clinical advice. Individual waits depend on clinical urgency and referral route. For an urgent concern, tell the user to contact their GP or NHS 111. Patients in England have a legal right to choose where they're referred for a first outpatient appointment. Mention it when the user is comparing trusts.

## References

- `references/data.md`: tables, columns, specialty mapping, example SQL.
- `NOTICE.md`: sources and licence.
