-- lines_policies_bordereau.sql: FGA policies from the reinsurance production bordereau, one row per policy-year,
-- in the same columns and 6-part key as lines_policies.sql. A second source for FGA: pipeline/20_lines_quality.py
-- adds these policies only to the class-years that V_UW_DATA leaves incomplete, and only when the two sources agree
-- on the complete years (docs/OTHER_LINES_CHECKS.md, finding 3: in 2024 about three quarters of FGA premium is
-- missing from V_UW_DATA but present here; for 2019-2023 the two agree within a few percent).
-- The bordereau has one row per reinsurance slip (endorsement x risk), and its premium is not repeated across
-- rows: summing POLICY_PREM per policy matches V_UW_DATA's total premium in the complete years.
-- Policy dates are filled on about 40% of rows: REI_START (the reinsurance effective date) is the fallback for
-- the start; step 20 fills a missing end from the class's usual term.
SELECT
    b.POL_OFFICE_NO || '-' || b.DEPT_NO || '-' || b.CLASS_OF_BUSINESS_NO || '-' || b.POLICY_TYPE_NO
        || '-' || b.SOURCE_NO || '-' || b.POL_NO                AS POLICY_NO,
    b.POL_YEAR                              AS POLICY_YEAR,
    MAX(b.POL_NO)                           AS POLICY_NUMBER,
    MAX(b.DEPT_NAME)                        AS DEPARTMENT,
    MAX(b.CLASS_OF_BUSINESS_NO)             AS CLASS_NO,
    MAX(b.CLASS_OF_BUSINESS)                AS CLASS_DESC,
    MAX(b.POLICY_TYPE)                      AS POLICY_TYPE_DESC,
    MAX(b.SOURCE)                           AS SOURCE_DESC,
    MAX(b.POL_OFFICE)                       AS OFFICE_NAME,
    MIN(b.POLICY_EFF_DATE)                  AS POLICY_EFFECTIVE_DATE,
    MAX(b.POLICY_EXP_DATE)                  AS POLICY_EXPIRY_DATE,
    MIN(b.REI_EFFC_DT)                      AS REI_START,
    SUM(b.POLICY_PREM)                      AS TOTAL_PREMIUM,
    SUM(b.POLICY_PREM)                      AS GROSS_PREMIUM,
    SUM(b.POLICY_PREM)                      AS NET_PREMIUM,
    SUM(b.AGENT_COMM_AMT)                   AS COMMISSION,   -- repeated per reinsurance row: not used (step 20 applies the class's rate)
    MAX(b.POLICY_SI)                        AS SUM_INSURED,
    MAX(b.CLIENT_NO)                        AS CLIENT_NO,
    MAX(b.CUSTOMER_NO)                      AS CUST_NO,
    COUNT(*)                                AS ROWS_IN_SOURCE
FROM   DTWCDE.VW_REI_PRODUCTION_BORDEREAUX_FGA b
WHERE  b.POL_YEAR >= {first_policy_year}   -- [oracle] first_policy_year in config.toml (0 = all history); same as lines_policies.sql
GROUP  BY b.POL_OFFICE_NO, b.DEPT_NO, b.CLASS_OF_BUSINESS_NO, b.POLICY_TYPE_NO,
          b.SOURCE_NO, b.POL_NO, b.POL_YEAR
