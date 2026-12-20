-- DSSCDE.DSS_CONFIG: company-wide thresholds and settings (tracker UW-02)
-- Run as DSSCDE in PL/SQL Developer (SQL Window, F8). Ends with COMMIT and a check query.
-- Safe to run again: each MERGE updates the row with that CF_KEY, or inserts it if missing.
--
-- Columns: CF_KEY (unique number), CF_NAME, CF_LOB, CF_VALUE, CF_DESC
-- CF_LOB empty = the whole company. To give one line of business its own value, add a row with the
-- same CF_NAME, a new CF_KEY (10, 11, ...) and the line of business exactly as the warehouse writes it.
-- The pipeline looks a value up by CF_NAME + CF_LOB; a line of business with no row of its own
-- uses the company row.
-- Values: ratios as decimals (0.95 = 95.00%), flags 1 = on / 0 = off, sensitivities as percents (4.90 = 4.90%).

MERGE INTO DSSCDE.DSS_CONFIG t
USING (
  SELECT 1 k, 'TARGET_COMBINED_RATIO' n, 0.95 v,
         'The company''s target combined ratio. Every page, price and alert is judged against it; the safe-zone colours follow it (green up to target, yellow up to 100%, red above).' d FROM dual
  UNION ALL SELECT 2, 'RETENTION_FLOOR', 0.89,
         'A price change must keep at least this share of a segment''s renewing customers (0.89 = keep 89%). This limits how far a recommended price can move.' FROM dual
  UNION ALL SELECT 3, 'PORTFOLIO_RETENTION_FLOOR', 0.94,
         'The same retention limit for the whole book: the recommended prices together must keep at least this share of renewing customers.' FROM dual
  UNION ALL SELECT 4, 'INCLUDE_COMMISSION', 0,
         '1 = commission is included in every calculation and page (full premium, commission as a cost). 0 = left out everywhere (premium after commission). Commission amounts come from the data.' FROM dual
  UNION ALL SELECT 5, 'INCLUDE_GENERAL_EXPENSES', 0,
         '1 = general expenses are included in every calculation and page, at GENERAL_EXPENSE_RATE. 0 = left out everywhere.' FROM dual
  UNION ALL SELECT 6, 'GENERAL_EXPENSE_RATE', CAST(NULL AS NUMBER),
         'General expenses as a share of premium (0.10 = 10%). The company enters it; empty = 0 (commission is then the only expense on the combined basis).' FROM dual
  UNION ALL SELECT 7, 'SENSITIVITY_LOW', 2.96,
         'Weak customer reaction (low case): % of renewing customers lost when the price rises 10% (2.96 = 2.96%). Management''s assumption: there is no quote data to measure it.' FROM dual
  UNION ALL SELECT 8, 'SENSITIVITY_BASE', 4.90,
         'Normal customer reaction (base case): % of renewing customers lost when the price rises 10%. Management''s assumption.' FROM dual
  UNION ALL SELECT 9, 'SENSITIVITY_HIGH', 7.73,
         'Strong customer reaction (high case): % of renewing customers lost when the price rises 10%; also the limit for testing whether a price cut pays off. Management''s assumption.' FROM dual
  -- UW-04 2026-12-20 (demo defaults, manager to set): Path to Profitability action caps, in percent; 100 = no cap
  UNION ALL SELECT 21, 'PTP_CAP_FREQUENCY', 10,
         'Path to Profitability: the largest change one company action on claim frequency may count, in percent (10 = at most -10%). A larger size is counted at the cap; the page shows the result without caps beside it. 100 = no cap.' FROM dual
  UNION ALL SELECT 22, 'PTP_CAP_SEVERITY', 10,
         'Path to Profitability: the largest change one company action on claim cost (severity) may count, in percent. 100 = no cap.' FROM dual
  UNION ALL SELECT 23, 'PTP_CAP_VOLUME', 50,
         'Path to Profitability: the largest volume change (restrict, exit, grow) one company action may count, in percent. 100 = no cap (a full exit).' FROM dual
  UNION ALL SELECT 24, 'PTP_CAP_EXPENSE', 20,
         'Path to Profitability: the largest change one company action on expenses may count, in percent. 100 = no cap.' FROM dual
) s
ON (t.CF_KEY = s.k)
WHEN MATCHED THEN UPDATE SET t.CF_NAME = s.n, t.CF_LOB = NULL, t.CF_VALUE = s.v, t.CF_DESC = s.d
WHEN NOT MATCHED THEN INSERT (CF_KEY, CF_NAME, CF_LOB, CF_VALUE, CF_DESC)
                      VALUES (s.k, s.n, NULL, s.v, s.d);

COMMIT;

-- Check: 13 rows (9 settings + 4 action caps)
SELECT CF_KEY, CF_NAME, CF_LOB, CF_VALUE, CF_DESC
FROM   DSSCDE.DSS_CONFIG
ORDER  BY CF_KEY;
