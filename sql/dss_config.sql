-- Company thresholds and settings (tracker UW-02). Step 00 saves it as <raw_dir>/dss_config.parquet and
-- pipeline/settings.py applies it over config.toml on every oracle run. Loaded by sql/config/dss_config_load.sql.
-- The extract user needs: GRANT SELECT ON DSSCDE.DSS_CONFIG TO DTWCDE;  (run as DSSCDE)
SELECT CF_KEY, CF_NAME, CF_LOB, CF_VALUE, CF_DESC
FROM   DSSCDE.DSS_CONFIG
