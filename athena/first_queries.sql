-- First queries on the S3 data. Run them one at a time.

-- 1. How many files (fetches) and hours of demand per area? Expect 5 areas.
SELECT area, count(*) AS fetches, sum(cardinality(rows)) AS rows_in_files
FROM us_power_weather.bronze_eia
GROUP BY area
ORDER BY area;

-- 2. The latest demand hours for one area. UNNEST turns the list of rows into one row each.
SELECT r.period, r.type, r.value
FROM us_power_weather.bronze_eia
CROSS JOIN UNNEST(rows) AS t(r)
WHERE area = 'CISO'
ORDER BY r.period DESC
LIMIT 10;

-- 3. The weather: the two parallel lists become one row per hour.
SELECT area, h AS hour, temperature_2m
FROM us_power_weather.bronze_open_meteo
CROSS JOIN UNNEST(response.hourly.time, response.hourly.temperature_2m) AS t(h, temperature_2m)
WHERE area = 'CISO'
ORDER BY h DESC
LIMIT 10;
