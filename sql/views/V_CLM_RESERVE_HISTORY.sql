-- DTWCDE.V_CLM_RESERVE_HISTORY: claim reserve history of BOTH claims systems in one view
-- ("Why We Need the Views and Missing Fields": CAR_RESTMT_OS_DET and CLM_RESTMT_OS_DET -> the same view).
-- One row per estimate change. No join inside: the join to V_CLM_DATA is made by the extracts on the checked key
-- (sql/view_checks/01_key_checks.sql). SOURCE_SYSTEM keeps the two systems apart, so the same claim number in both
-- can never be mixed. Columns one system does not have are NULL (TP_SERIAL 0 for general = no third party).
-- If check A shows office / policy type columns in CLM_RESTMT_OS_DET, put them in place of the NULLs below.
CREATE OR REPLACE VIEW DTWCDE.V_CLM_RESERVE_HISTORY AS
SELECT 'MOTOR'                  AS SOURCE_SYSTEM,
       d.CROD_BRANCH            AS BRANCH,
       d.CROD_OFFICE            AS OFFICE_NO,
       d.CROD_CLASS_OF_BUSINESS AS COB,
       d.CROD_POLICY_TYPE       AS POLICY_TYPE,
       d.CROD_CLM_YEAR          AS CLM_YEAR,
       d.CROD_CLM_NO            AS CLM_NO,
       d.CROD_TP_SERIAL         AS TP_SERIAL,
       d.CROD_EST_TYPE          AS EST_TYPE,
       d.CROD_SERIAL            AS CHANGE_SERIAL,
       d.CROD_EVAL_DT           AS EVAL_DATE,
       d.CROD_EST_VAL           AS EST_VALUE
FROM   CARCDE.CAR_RESTMT_OS_DET d
UNION ALL
SELECT 'GENERAL',
       NULL,
       NULL,
       g.CROD_CLASS_OF_BUSINESS,
       NULL,
       g.CROD_CLM_YEAR,
       g.CROD_CLM_NO,
       0,
       g.CROD_EST_TYPE,
       g.CROD_REV_EST_SRL,
       g.CROD_EVAL_DT,
       g.CROD_EST_VAL
FROM   CLMCDE.CLM_RESTMT_OS_DET g;
-- Order of changes: motor by CHANGE_SERIAL; general by EVAL_DATE, then CHANGE_SERIAL (as the extracts do today).
