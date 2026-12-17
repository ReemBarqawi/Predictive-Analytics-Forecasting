-- P1-26 (b): [Policies in force] in Power BI must match this count.
-- Motor policies written in the priced year (2024 for the demo), counted the way pipeline step 01 keeps them:
-- one row per policy key + year (the policies.sql key), cover dates present and possible, premium after
-- commission above zero ([business] premium_basis = "after_commission"; for "before_commission" drop "- comm").
-- Expected on the 2026-12-09 files: 421,394 (= fact_scenario_results.book_policy_count, Motor, and Power BI's
-- [Policies in force]). Step 01 keeps 421,443 policies for 2024; the 49 with premium after commission <= 0 are
-- left out of the priced book.
WITH pol AS (
    SELECT u.VUW_OFFICE || '-' || u.VUW_DEPT_NO || '-' || u.VUW_CLASS || '-' || u.VUW_POL_TYPE
               || '-' || u.VUW_SOURCE || '-' || u.VUW_POL_NO   AS POLICY_NO,
           u.VUW_POL_YEAR                                       AS POLICY_YEAR,
           MIN(u.VUW_EFFECTIVE_DT)                              AS eff,
           MAX(u.VUW_EXP_DT)                                    AS expd,
           SUM(u.VUW_TOTAL_PREM)                                AS prem,
           NVL(SUM(u.VUW_AGENT_COMM_LAMT), 0)                   AS comm
    FROM   DTWCDE.V_UW_DATA u
    WHERE  u.VUW_DEPT_DESC = 'Motor'
      AND  u.VUW_POL_YEAR = 2024
    GROUP  BY u.VUW_OFFICE, u.VUW_DEPT_NO, u.VUW_CLASS, u.VUW_POL_TYPE,
              u.VUW_SOURCE, u.VUW_POL_NO, u.VUW_POL_YEAR
)
SELECT COUNT(*)                       AS policy_rows,
       COUNT(DISTINCT POLICY_NO)      AS policies_in_force
FROM   pol
WHERE  eff IS NOT NULL AND expd IS NOT NULL
  AND  EXTRACT(YEAR FROM eff) BETWEEN POLICY_YEAR - 1 AND POLICY_YEAR + 1
  AND  expd - eff > 0 AND expd - eff <= 732
  AND  prem - comm > 0
