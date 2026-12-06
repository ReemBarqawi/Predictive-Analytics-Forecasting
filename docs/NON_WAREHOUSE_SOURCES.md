# Sources outside the data warehouse (checked 2026-11-22)

The manager's rule: the product reads **only the data warehouse (DTWCDE)**. This page lists every table the
extracts read from outside it, the fields used, what depends on them, and the warehouse view that would replace each
one. Checked by searching every `sql/*.sql` file and every pipeline step for schema names.

## Summary

| # | Table outside DTWCDE | Schema | Read by | Used for | Without it |
|---|---|---|---|---|---|
| 1 | `CAR_RESTMT_OS_DET` (motor claim reserve history) | CARCDE (motor system) | `sql/claims_dev_incurred.sql`, `sql/claims_dev_reported.sql` | Motor claim development triangles → claims still to come (step 14), forecast (step 07), GLM exposure, every page's "expected final claims" | Recent motor claims are not developed: the forecast and reserving understate them |
| 2 | `CLM_RESTMT_OS_DET` (other lines' claim reserve history) | CLMCDE (general claims system) | `sql/lines_claims_dev_incurred.sql`, `sql/lines_claims_dev_reported.sql` | FGA / Marine development (`lines_development.py`, steps 20–22, 24) | Other lines' recent claims are not developed: their latest loss ratios are understated |
| 3 | `VCAR_MAX_VEHICLE_ENDT` (motor vehicles per policy) | CARCDE (motor system) | `sql/vehicles.sql` | Renewal rates (step 17), cars per policy and exposure (`exposure.py`), GLM vehicle factors and prior claims (steps 01–04), renewals in the premium forecast (B1) and the optimizer | One car per policy, no vehicle factors, no measured renewal (falls back to the assumed 90%), no renewal / new-business split |

Everything else comes from the warehouse: `DTWCDE.V_UW_DATA` (policies, all lines), `DTWCDE.V_CLM_DATA` (claims,
all lines; also joined inside the three files above). Reinsurance views (`VW_REI_*`) are not used by the model
(since 2026-12-01): they describe reinsurance, not the insurance policies.

**Not extracted, only looked at once:** `tools/profile_renewal.py` (a one-off data profile, not part of the pipeline)
read `CARCDE.CAR_INS_ENDT`, `CARCDE.CAR_RENEWAL_NOTICE` and `MEDCDE.MED_UW_POLICIES` to find a renewal link. Nothing
in the pipeline uses them. The SQL Server results database (`settings_db.py`, `18_load_results_db.py`) is where the
results and settings are written, not a source.

## 1. CARCDE.CAR_RESTMT_OS_DET: motor reserve history

One row per change of a claim's estimate. The warehouse's monthly claim tables that should hold this are empty.

| Field | Meaning | Used as |
|---|---|---|
| `CROD_BRANCH` | Branch | Part of the claim key (for ordering changes) |
| `CROD_OFFICE` | Office | Claim key, join to `V_CLM_DATA.OFFICE_NO` |
| `CROD_CLASS_OF_BUSINESS` | Class | Claim key, join to `COB` |
| `CROD_POLICY_TYPE` | Policy type | Claim key, join to `POLICY_TYPE` |
| `CROD_CLM_YEAR` | Claim year | Claim key, join to `CLM_YEAR` |
| `CROD_CLM_NO` | Claim number | Claim key, join to `CLM_NO` |
| `CROD_TP_SERIAL` | Third-party serial (0 = own damage) | Party: TP or own damage |
| `CROD_EST_TYPE` | Estimate type | Groups changes of the same estimate |
| `CROD_SERIAL` | Change sequence | Order of the changes |
| `CROD_EVAL_DT` | Date of the change | Development quarter; first date = reported date |
| `CROD_EST_VAL` | Estimate after the change | Incurred change = new estimate − previous one |

## 2. CLMCDE.CLM_RESTMT_OS_DET: other lines' reserve history

Same idea as motor's, from the general claims system (Fire, Liabilities, Engineering, General Accident, Marine).

| Field | Meaning | Used as |
|---|---|---|
| `CROD_CLASS_OF_BUSINESS` | Class | Claim key, join to `V_CLM_DATA.COB` |
| `CROD_CLM_YEAR` | Claim year | Claim key |
| `CROD_CLM_NO` | Claim number | Claim key |
| `CROD_EST_TYPE` | Estimate type | Groups changes of the same estimate |
| `CROD_REV_EST_SRL` | Revision serial | Order of the changes (after the date) |
| `CROD_EVAL_DT` | Date of the change | Development quarter; first date = reported date |
| `CROD_EST_VAL` | Estimate after the change | Incurred change |

Known issue (DBA): Cargo and Liabilities cost triangles do not add up to their claims in `V_CLM_DATA` (47.4M vs 28.7M,
27.9M vs 10.6M); counts do.

## 3. CARCDE.VCAR_MAX_VEHICLE_ENDT: motor vehicles

One row per vehicle × endorsement; the extract folds endorsements into one row per vehicle × policy year. Slow
(about 7 minutes for 4 policy years, over an hour for all history).

| Field | Meaning | Used as | Privacy |
|---|---|---|---|
| `VVCL_CHASSIS_NO` | Chassis number | Links a car to its next policy (renewal), prior claims | **Leaves Oracle only as a SHA-1 hash** |
| `VVCL_POL_OFFICE`, `VVCL_DEPT_NO`, `VVCL_CLASS_OF_BUSINESS`, `VVCL_POLICY_TYPE`, `VVCL_SOURCE`, `VVCL_POL_NO` | Policy key parts | Policy number, matched to `V_UW_DATA` (100% match) | |
| `VVCL_POL_YEAR` | Policy year | Year filter, key | |
| `VVCL_INS_ST_DT`, `VVCL_INS_ED_DT` | Car's cover start / end | Car-years exposure, renewal window | |
| `VVCL_STATUS`, `VVCL_STATUS_DT` | Status and its date | Cancelled cars | |
| `VVCL_GROSS_PREM` | Car's gross premium | Premium per car, renewal premium | |
| `VVCL_YEAR_OF_MAKE` | Year of make | Vehicle age factor | |
| `VVCL_CLASS_OF_USE` | Class of use | Built, not rated on (one code is 99%) | |
| `VVCL_VEHICLE_MAKE` | Make | Extracted, not used yet | |
| `VVCL_TYPE_OF_BODY` | Body type | Extracted, not used yet | |
| `VVCL_SI` | Sum insured | Vehicle value (sum-insured band) | |
| `VVCL_CUST_BIRTH_DT` | Driver's birth date | Driver age factor | **Leaves Oracle only as age in whole years** |

## Warehouse views to ask for

Three views in DTWCDE would bring everything inside the warehouse. The extracts would then change only their
`FROM` line; the pipeline after them is unchanged (it reads the extract files by column name).

| Proposed view | Built on | Fields | Notes for the DBA |
|---|---|---|---|
| **`DTWCDE.V_CLM_RESERVE_HISTORY`** | `CARCDE.CAR_RESTMT_OS_DET` ∪ `CLMCDE.CLM_RESTMT_OS_DET` | `SOURCE_SYSTEM` ('MOTOR' / 'GENERAL'), `BRANCH`, `OFFICE_NO`, `COB`, `POLICY_TYPE`, `CLM_YEAR`, `CLM_NO`, `TP_SERIAL` (motor; 0 for general), `EST_TYPE`, `CHANGE_SERIAL` (motor `CROD_SERIAL`, general `CROD_REV_EST_SRL`), `EVAL_DATE`, `EST_VALUE` | One view for both systems. Ideally also add a `RECOVERY` / `PAID` movement if the systems hold them (needed for net claims and paid triangles, plan P1-11). The keys must match `V_CLM_DATA` |
| **`DTWCDE.V_MOTOR_VEHICLE`** | `CARCDE.VCAR_MAX_VEHICLE_ENDT` | `VEHICLE_ID` (hash of the chassis, made in the view), `POLICY_NO` (built as in `policies.sql`), `POLICY_YEAR`, `COVER_START`, `COVER_END`, `STATUS`, `STATUS_DATE`, `GROSS_PREMIUM`, `YEAR_OF_MAKE`, `CLASS_OF_USE`, `VEHICLE_MAKE`, `BODY_TYPE`, `SUM_INSURED`, `DRIVER_AGE` | Endorsements folded to one row per vehicle × policy year, as `sql/vehicles.sql` does. Hashing in the view means chassis numbers and birth dates never leave the motor system. A **materialized view** refreshed nightly would also fix the 7-minute-to-an-hour query time |
| *(optional)* `DTWCDE.V_CLM_TRIANGLE` | the view above | Accident quarter × development quarter × class × policy type × party, incurred change and reported count | Only if the DBA prefers to hand over triangles instead of row-level history. Row-level is better: it allows paid and recovery triangles later |

Also worth asking for at the same time (from the improvement plan, all currently missing everywhere):
claim **report date** and **close date**, **recoveries** per claim, the **FGA 2024 policies** missing from
`V_UW_DATA`, and the **Medical claims** source.

## Until the views exist

The extracts keep reading CARCDE / CLMCDE (allowed for now). If the rule becomes strict before the views exist, the
pipeline still runs: the data contract (step 23) marks these files as optional and the run continues with the losses
listed in the summary table (tested by the "no vehicles" and "no triangles" made-up company scenarios). The figures
would change noticeably: motor 2024 claims would fall by the 189M still to come, and renewal would fall back to 90%.
