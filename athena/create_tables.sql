-- Two Athena tables over the raw JSON files in S3 (the bronze layer).
-- Nothing is copied: the tables only describe how to read the files.
--
-- Each bronze file is ONE line of JSON, and Athena reads one line as one record.
-- So one record = one file = one fetch, with the list of rows inside it.
--
-- Replace __BUCKET__ with the name of the bronze bucket
-- (terraform output -raw bronze_bucket) before running.
-- Run each statement on its own, in the workgroup us-power-weather.

-- EIA demand: the file has source, area, fetched_at and a list of rows.
CREATE EXTERNAL TABLE IF NOT EXISTS us_power_weather.bronze_eia (
  source     string,
  area       string,
  fetched_at string,
  rows       array<struct<period:string, respondent:string, `type`:string, value:string>>
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://__BUCKET__/bronze/eia/';

-- Open-Meteo weather: the answer holds two parallel lists, hours and temperatures.
CREATE EXTERNAL TABLE IF NOT EXISTS us_power_weather.bronze_open_meteo (
  source     string,
  area       string,
  fetched_at string,
  response   struct<hourly:struct<time:array<string>, temperature_2m:array<double>>>
)
ROW FORMAT SERDE 'org.openx.data.jsonserde.JsonSerDe'
LOCATION 's3://__BUCKET__/bronze/open-meteo/';
