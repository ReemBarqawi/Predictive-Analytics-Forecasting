-- DSSCDE.DSS_CONFIG: the three price-sensitivity rows in their new meaning (2026-12-14).
-- SENSITIVITY_* is now the % of renewing customers lost when the price rises 10%. 2.96 / 4.90 / 7.73 give the same
-- customer reaction as the old 3 / 5 / 8 at the company's average renewal, so prices stay as they were.
-- Run as DSSCDE in PL/SQL Developer (SQL Window, F8). Changes only these three rows; ends with COMMIT and a check.

UPDATE DSSCDE.DSS_CONFIG SET CF_VALUE = 2.96,
       CF_DESC = 'Weak customer reaction (low case): % of renewing customers lost when the price rises 10% (2.96 = 2.96%). Management''s assumption: there is no quote data to measure it.'
 WHERE CF_NAME = 'SENSITIVITY_LOW' AND CF_LOB IS NULL;
UPDATE DSSCDE.DSS_CONFIG SET CF_VALUE = 4.90,
       CF_DESC = 'Normal customer reaction (base case): % of renewing customers lost when the price rises 10%. Management''s assumption.'
 WHERE CF_NAME = 'SENSITIVITY_BASE' AND CF_LOB IS NULL;
UPDATE DSSCDE.DSS_CONFIG SET CF_VALUE = 7.73,
       CF_DESC = 'Strong customer reaction (high case): % of renewing customers lost when the price rises 10%; also the limit for testing whether a price cut pays off. Management''s assumption.'
 WHERE CF_NAME = 'SENSITIVITY_HIGH' AND CF_LOB IS NULL;

COMMIT;

-- Check: 3 rows, 2.96 / 4.9 / 7.73
SELECT CF_KEY, CF_NAME, CF_VALUE, CF_DESC FROM DSSCDE.DSS_CONFIG WHERE CF_NAME LIKE 'SENSITIVITY%' ORDER BY CF_KEY;
