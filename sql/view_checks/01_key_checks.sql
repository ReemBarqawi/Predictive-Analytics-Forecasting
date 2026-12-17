-- 01_key_checks.sql: checks to run BEFORE building the three DTWCDE views (docs/NON_WAREHOUSE_SOURCES.md).
-- Read-only. Run each block on its own in SQL Developer and note the result next to it.
-- Rule: a join is safe only if the side we join TO has exactly one row per join key (else rows multiply).
--
-- Full claim key in V_CLM_DATA (sql/claims.sql), 8 parts:
--   OFFICE_NO, DEPARTMENT_NO, COB, POLICY_TYPE, SOURCE_NO, POLICY_NO, CLM_YEAR, CLM_NO
-- Today the motor reserve join uses 5 of them, the general reserve join only 3.

------------------------------------------------------------------------------------------------
-- A. What columns the source tables really have (are office / policy columns there to join on?)
------------------------------------------------------------------------------------------------
SELECT owner, table_name, column_id, column_name, data_type, nullable
FROM   all_tab_columns
WHERE  (owner, table_name) IN (('CARCDE','CAR_RESTMT_OS_DET'),
                               ('CLMCDE','CLM_RESTMT_OS_DET'),
                               ('CARCDE','VCAR_MAX_VEHICLE_ENDT'))
ORDER  BY owner, table_name, column_id;

-- A2. Primary / unique keys the system itself declares (if any)
SELECT c.owner, c.table_name, c.constraint_type, cc.position, cc.column_name
FROM   all_constraints c
JOIN   all_cons_columns cc ON cc.owner = c.owner AND cc.constraint_name = c.constraint_name
WHERE  c.constraint_type IN ('P','U')
  AND  (c.owner, c.table_name) IN (('CARCDE','CAR_RESTMT_OS_DET'),
                                   ('CLMCDE','CLM_RESTMT_OS_DET'),
                                   ('DTWCDE','V_CLM_DATA'))
ORDER  BY c.owner, c.table_name, c.constraint_name, cc.position;

------------------------------------------------------------------------------------------------
-- B. Grain of V_CLM_DATA on each join key. ROWS = KEYS means one row per key (safe).
------------------------------------------------------------------------------------------------
-- B1. Motor join key (5 parts)
SELECT COUNT(*) AS rows_, COUNT(DISTINCT OFFICE_NO||'|'||COB||'|'||POLICY_TYPE||'|'||CLM_YEAR||'|'||CLM_NO) AS keys_
FROM   DTWCDE.V_CLM_DATA WHERE DEPARTMENT_NAME = 'Motor';

-- B2. General join key (3 parts) per department
SELECT DEPARTMENT_NAME, COUNT(*) AS rows_, COUNT(DISTINCT COB||'|'||CLM_YEAR||'|'||CLM_NO) AS keys_3,
       COUNT(DISTINCT OFFICE_NO||'|'||DEPARTMENT_NO||'|'||COB||'|'||POLICY_TYPE||'|'||SOURCE_NO||'|'||POLICY_NO
                      ||'|'||CLM_YEAR||'|'||CLM_NO) AS keys_8
FROM   DTWCDE.V_CLM_DATA WHERE DEPARTMENT_NAME <> 'Motor'
GROUP  BY DEPARTMENT_NAME ORDER BY 1;
-- keys_3 < keys_8: the same (class, year, claim no) belongs to two different claims -> the 3-part join mixes them.
-- rows_ > keys_8: V_CLM_DATA has several rows per claim (e.g. per party or transaction) -> any join multiplies.

-- B3. The duplicated keys themselves (look at a few to see WHY they repeat)
SELECT COB, CLM_YEAR, CLM_NO, COUNT(*) AS n,
       COUNT(DISTINCT OFFICE_NO) AS offices, COUNT(DISTINCT POLICY_NO) AS policies
FROM   DTWCDE.V_CLM_DATA WHERE DEPARTMENT_NAME <> 'Motor'
GROUP  BY COB, CLM_YEAR, CLM_NO HAVING COUNT(*) > 1
ORDER  BY n DESC FETCH FIRST 20 ROWS ONLY;

------------------------------------------------------------------------------------------------
-- C. Totals before and after the join. If "after" > "before", the join is multiplying rows.
--    (Known symptom: Cargo 47.4M vs 28.7M, Liabilities 27.9M vs 10.6M while counts agree.)
------------------------------------------------------------------------------------------------
-- C1. General lines: latest estimate per claim x estimate type, without and with the join
WITH last_est AS (
  SELECT d.CROD_CLASS_OF_BUSINESS cob, d.CROD_CLM_YEAR yr, d.CROD_CLM_NO no, d.CROD_EST_TYPE et,
         MAX(d.CROD_EST_VAL) KEEP (DENSE_RANK LAST ORDER BY d.CROD_EVAL_DT, d.CROD_REV_EST_SRL) est
  FROM   CLMCDE.CLM_RESTMT_OS_DET d
  GROUP  BY d.CROD_CLASS_OF_BUSINESS, d.CROD_CLM_YEAR, d.CROD_CLM_NO, d.CROD_EST_TYPE)
SELECT 'before join' AS step, SUM(est) AS total, COUNT(*) AS rows_ FROM last_est
UNION ALL
SELECT 'after join', SUM(l.est), COUNT(*)
FROM   last_est l JOIN DTWCDE.V_CLM_DATA c
  ON   c.COB = l.cob AND c.CLM_YEAR = l.yr AND c.CLM_NO = l.no
WHERE  c.DEPARTMENT_NAME <> 'Motor';

-- C2. Motor: the same test on the 5-part key
WITH last_est AS (
  SELECT d.CROD_BRANCH br, d.CROD_OFFICE off, d.CROD_CLASS_OF_BUSINESS cob, d.CROD_POLICY_TYPE pt,
         d.CROD_CLM_YEAR yr, d.CROD_CLM_NO no, d.CROD_TP_SERIAL tp, d.CROD_EST_TYPE et,
         MAX(d.CROD_EST_VAL) KEEP (DENSE_RANK LAST ORDER BY d.CROD_SERIAL) est
  FROM   CARCDE.CAR_RESTMT_OS_DET d
  GROUP  BY d.CROD_BRANCH, d.CROD_OFFICE, d.CROD_CLASS_OF_BUSINESS, d.CROD_POLICY_TYPE,
            d.CROD_CLM_YEAR, d.CROD_CLM_NO, d.CROD_TP_SERIAL, d.CROD_EST_TYPE)
SELECT 'before join' AS step, SUM(est) AS total, COUNT(*) AS rows_ FROM last_est
UNION ALL
SELECT 'after join', SUM(l.est), COUNT(*)
FROM   last_est l JOIN DTWCDE.V_CLM_DATA c
  ON   c.OFFICE_NO = l.off AND c.COB = l.cob AND c.POLICY_TYPE = l.pt
 AND   c.CLM_YEAR = l.yr AND c.CLM_NO = l.no
WHERE  c.DEPARTMENT_NAME = 'Motor';

-- C3. Motor: does BRANCH matter? (it is in the change order but not in the join)
SELECT COUNT(*) AS claims_in_more_than_one_branch FROM (
  SELECT CROD_OFFICE, CROD_CLASS_OF_BUSINESS, CROD_POLICY_TYPE, CROD_CLM_YEAR, CROD_CLM_NO
  FROM   CARCDE.CAR_RESTMT_OS_DET
  GROUP  BY CROD_OFFICE, CROD_CLASS_OF_BUSINESS, CROD_POLICY_TYPE, CROD_CLM_YEAR, CROD_CLM_NO
  HAVING COUNT(DISTINCT CROD_BRANCH) > 1);

------------------------------------------------------------------------------------------------
-- D. Orphans: reserve claims with no claim in V_CLM_DATA (lost by the join), and the other way
------------------------------------------------------------------------------------------------
SELECT 'motor reserve, no claim' AS what, COUNT(*) AS n FROM (
  SELECT DISTINCT CROD_OFFICE, CROD_CLASS_OF_BUSINESS, CROD_POLICY_TYPE, CROD_CLM_YEAR, CROD_CLM_NO
  FROM CARCDE.CAR_RESTMT_OS_DET) r
WHERE NOT EXISTS (SELECT 1 FROM DTWCDE.V_CLM_DATA c
                  WHERE c.OFFICE_NO = r.CROD_OFFICE AND c.COB = r.CROD_CLASS_OF_BUSINESS
                    AND c.POLICY_TYPE = r.CROD_POLICY_TYPE AND c.CLM_YEAR = r.CROD_CLM_YEAR
                    AND c.CLM_NO = r.CROD_CLM_NO)
UNION ALL
SELECT 'general reserve, no claim', COUNT(*) FROM (
  SELECT DISTINCT CROD_CLASS_OF_BUSINESS, CROD_CLM_YEAR, CROD_CLM_NO FROM CLMCDE.CLM_RESTMT_OS_DET) r
WHERE NOT EXISTS (SELECT 1 FROM DTWCDE.V_CLM_DATA c
                  WHERE c.COB = r.CROD_CLASS_OF_BUSINESS AND c.CLM_YEAR = r.CROD_CLM_YEAR
                    AND c.CLM_NO = r.CROD_CLM_NO AND c.DEPARTMENT_NAME <> 'Motor');

------------------------------------------------------------------------------------------------
-- E. Vehicles: one row per vehicle x policy x year after folding, and the policy match to V_UW_DATA
------------------------------------------------------------------------------------------------
-- E1. Policy key grain in V_UW_DATA (rows > keys = several rows per policy: never join vehicles to it unfolded)
SELECT COUNT(*) AS rows_,
       COUNT(DISTINCT VUW_OFFICE||'|'||VUW_DEPT_NO||'|'||VUW_CLASS||'|'||VUW_POL_TYPE||'|'||VUW_SOURCE
                      ||'|'||VUW_POL_NO||'|'||VUW_POL_YEAR) AS keys_
FROM   DTWCDE.V_UW_DATA;

-- E2. Vehicle policy keys (last policy year only, the view is slow) with no policy in V_UW_DATA
SELECT COUNT(*) AS vehicle_policies, SUM(CASE WHEN u.k IS NULL THEN 1 ELSE 0 END) AS no_match
FROM  (SELECT DISTINCT VVCL_POL_OFFICE||'|'||VVCL_DEPT_NO||'|'||VVCL_CLASS_OF_BUSINESS||'|'||VVCL_POLICY_TYPE
                       ||'|'||VVCL_SOURCE||'|'||VVCL_POL_NO||'|'||VVCL_POL_YEAR AS k
       FROM CARCDE.VCAR_MAX_VEHICLE_ENDT
       WHERE VVCL_POL_YEAR = (SELECT MAX(VVCL_POL_YEAR) FROM CARCDE.VCAR_MAX_VEHICLE_ENDT)) v
LEFT JOIN (SELECT DISTINCT VUW_OFFICE||'|'||VUW_DEPT_NO||'|'||VUW_CLASS||'|'||VUW_POL_TYPE||'|'||VUW_SOURCE
                           ||'|'||VUW_POL_NO||'|'||VUW_POL_YEAR AS k
           FROM DTWCDE.V_UW_DATA) u ON u.k = v.k;
