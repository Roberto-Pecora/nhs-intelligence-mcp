# Data reference

Snapshot: `nhs_intel.db` (SQLite, opened read-only), downloaded to `~/.cache/nhs-waiting-times/` from the weekly GitHub release. Use `--db PATH` for a local copy.

## Tables

### `planned_care`: NHS My Planned Care, weekly

| Column | Meaning |
|---|---|
| `region` | NHS England region (7) |
| `provider` | Trust name as published (may contain backticks for apostrophes, e.g. ``King`s``) |
| `specialty` | My Planned Care specialty name (74) |
| `metric` | `first_outpatient_appointment` or `treatment` |
| `average_wait_weeks` | Average wait, whole weeks; `NULL` = not published |
| `patients_seen_within_weeks` | 8 in 10 patients seen within N weeks |
| `page_last_updated` | Snapshot date (ISO); one row per trust/specialty/metric per week |
| `source_url` | Trust's My Planned Care page |

### `rtt`: NHS England Referral to Treatment, monthly

| Column | Meaning |
|---|---|
| `provider_code` | ODS trust code (e.g. `RJ1`) |
| `specialty` | RTT treatment-function group (e.g. `Cardiology Service`) |
| `weeks` | Median wait of incomplete pathways, weeks |
| `as_of` | First day of the reporting month |

Suppressed cells (small numbers) are excluded rather than stored as zero.

### `identity`: trust code → name → CQC rating

| Column | Meaning |
|---|---|
| `provider_code` | ODS code (joins to `rtt`) |
| `provider_name` | Official trust name (joins to `planned_care.provider` by name; the CLI handles spelling differences) |
| `cqc_provider_id` | Usually empty in this snapshot |
| `overall_rating` | CQC overall rating: Outstanding / Good / Requires improvement / Inadequate |

## Specialty mapping (My Planned Care → RTT)

| My Planned Care | RTT |
|---|---|
| Cardiology | Cardiology Service |
| Cardiac Surgery, Cardiothoracic Surgery, Thoracic Surgery | Cardiothoracic Surgery Service |
| Dermatology | Dermatology Service |
| Ear, Nose and Throat | Ear Nose and Throat Service |
| Elderly Medicine | Elderly Medicine Service |
| Gastroenterology | Gastroenterology Service |
| General Medicine | General Internal Medicine Service |
| General Surgery | General Surgery Service |
| Gynaecology | Gynaecology Service |
| Neurology | Neurology Service |
| Neurosurgery | Neurosurgical Service |
| Ophthalmology | Ophthalmology Service |
| Oral Surgery | Oral Surgery Service |
| Orthopaedics | Trauma and Orthopaedic Service |
| Plastic Surgery | Plastic Surgery Service |
| Respiratory | Respiratory Medicine Service |
| Rheumatology | Rheumatology Service |
| Urology | Urology Service |

All other specialties fall into RTT's "Other - …" groups and have no trust-level monthly series.

## Example SQL

```sql
-- Regional average first-appointment wait for a specialty, latest week
SELECT region, ROUND(AVG(average_wait_weeks), 1) AS avg_weeks, COUNT(*) AS trusts
FROM planned_care
WHERE specialty = 'Orthopaedics' AND metric = 'first_outpatient_appointment'
  AND page_last_updated = (SELECT MAX(page_last_updated) FROM planned_care)
GROUP BY region ORDER BY avg_weeks;

-- Trusts rated Outstanding with their latest Cardiology wait
SELECT i.provider_name, p.average_wait_weeks
FROM identity i JOIN planned_care p ON p.provider = i.provider_name
WHERE i.overall_rating = 'Outstanding' AND p.specialty = 'Cardiology'
  AND p.metric = 'first_outpatient_appointment'
  AND p.page_last_updated = (SELECT MAX(page_last_updated) FROM planned_care);
```

The direct name join in the second query misses trusts whose names differ between sources. Use the CLI's `trusts` output when completeness matters.
