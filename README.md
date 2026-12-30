# Crop fire feed

Every hour this project collects satellite fire detections and modelled air quality for India and Pakistan and puts two small files online for the Crop Fire Map app: `fires.json` and `aqi.json`.

- Fires: NASA FIRMS, VIIRS sensors on NOAA-20 and NOAA-21. Detections are heat spots of about 375 m seen from space, not confirmed fires.
- Air quality: CAMS global forecast through Open-Meteo (CC BY 4.0). Modelled values for cells of about 45 km, not ground readings.

## Switching it on
1. Settings, Pages, Source: choose **GitHub Actions**.
2. Actions, **Update fire feed**, **Run workflow**. After that it runs by itself every hour.

GitHub switches off hourly runs in a public project after 60 days without changes to it. If the data goes stale, open Actions and press **Enable workflow**.

No password or key is needed.
