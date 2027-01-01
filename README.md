# Crop fire feed

Every hour this project collects satellite fire detections and modelled air quality for Pakistan and nearby Indian states and puts a few small files online for the Crop Fire Map app.

- Fires: NASA FIRMS, VIIRS sensors on NOAA-20 and NOAA-21. Detections are heat spots of about 375 m seen from space, not confirmed fires.
- Air quality: CAMS global forecast through Open-Meteo (CC BY 4.0). Modelled values for cells of about 45 km, not ground readings.
- Forecast: the same CAMS forecast for the next days, with wind from NOAA's GFS model, both through Open-Meteo. It covers all particles, not crop smoke alone.
- Farm weather: ECMWF open forecast through Open-Meteo (CC BY 4.0), for squares of about 25 km.

## Where the files are
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/fires.json
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/aqi.json
- https://raw.githubusercontent.com/zabarry-creator/crop-fire-feed/data/forecast.json

- `fine/<lat>_<lon>.json` in the same place: farm weather every three hours for six days on a grid of about 9 km, one file per degree (north and east). From ECMWF IFS through Open-Meteo's open data, CC BY 4.0
- `field.json` in the same place, only for test builds from before 1 January 2027: lowest and highest temperature, rain, gusts and spraying signs for six days
- `seasons.json` in the same place: farmland detections per district for April to May and October to November, every year since 2018, from NOAA-20 only

This is fine for testing. Move the files to a proper host before many people use the app.

## It runs by itself
- Every hour it downloads, checks and publishes. A source that is down is tried twice, then its last good file stays online with its own time, and the app shows how old it is.
- Once a day it saves the day's counts in `history/`. When NASA publishes a finished year, that year replaces the daily counts by itself.
- If NASA's data has been stuck for 12 hours the run is marked failed, and GitHub emails the owner. Nothing needs doing: the next hour tries again.

## Reports and alerts
Both stay off until the secret `FIREBASE_KEY` (the Firebase service account file) is set under Settings, Secrets and variables, Actions. Never put that file in the project itself.
- Reports: people's reports become `reports.json`, with a map square about 5 km wide, the hour, the number of people and a status. Rules are in `feed/build_reports.py`. No accounts are published.
- Alerts: sent to everyone who follows a district, by topic. No list of people is read. Rules are in `feed/alerts.py`.
