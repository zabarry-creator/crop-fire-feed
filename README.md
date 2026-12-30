# Crop fire feed

Every hour this project collects satellite fire detections and modelled air quality for Pakistan and nearby Indian states and puts three small files online for the Crop Fire Map app: `fires.json`, `aqi.json` and `forecast.json`.

- Fires: NASA FIRMS, VIIRS sensors on NOAA-20 and NOAA-21. Detections are heat spots of about 375 m seen from space, not confirmed fires.
- Air quality: CAMS global forecast through Open-Meteo (CC BY 4.0). Modelled values for cells of about 45 km, not ground readings.
- Forecast: the same CAMS forecast for the next days, with wind from NOAA's GFS model, both through Open-Meteo. It covers all particles, not crop smoke alone.

## Where the files are
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/fires.json
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/aqi.json
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/forecast.json

This is fine for testing. Move the files to a proper host before many people use the app.

## Running it
It runs by itself every hour. To run it now: Actions, **Update fire feed**, **Run workflow**.

GitHub switches off hourly runs in a public project after 60 days without changes to it. If the data goes stale, open Actions and press **Enable workflow**.

No password or key is needed.
