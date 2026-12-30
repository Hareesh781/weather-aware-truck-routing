# Weather-aware truck routing

**Live app:** https://weather-aware-truck-routing-ebon.vercel.app

A React and Django app that compares three truck routes and recommends the safest one, using the
weather forecast for the time the truck reaches each point, the load weight and the travel time.

- Three distinct routes on a map, with checkpoints every 10, 25 or 50 miles
- Weather at each checkpoint for the truck's estimated arrival time there
- Risk levels and load rules from the brief, and a recommendation that says why it won
- A heatmap along the trip corridor with a 0-48 hour slider, playback, and wind, rain and snow layers

No API keys are needed.

## Run it

You need Python 3.12+ and Node 20+.

```bash
# Terminal 1: API on http://localhost:8000
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DJANGO_DEBUG=true         # PowerShell: $env:DJANGO_DEBUG = "true"
python manage.py runserver

# Terminal 2: site on http://localhost:5173
cd frontend
npm install
npm run dev
```

Tests: `python manage.py test` in `backend`, `npm test` in `frontend`.

To deploy, import this repository in Vercel. `vercel.json` builds the site and runs Django as a function
for `/api/*`. No environment variables are needed.

## How a trip is planned

| Step | Code (`backend/planner`) |
|---|---|
| 1. Get three distinct routes | `routing.py` |
| 2. Place checkpoints and work out each ETA | `geometry.py`, `service.py` |
| 3. Fetch forecasts and read them at each ETA | `weather.py` |
| 4. Classify risk, then apply the load rules | `risk.py` |
| 5. Total the miles per level and rank | `ranking.py` |
| 6. Score the corridor for every hour of the heatmap | `corridor.py`, `service.py` |

### Risk rules

| | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind (mph) | < 25 | 25-34 | 35-44 | 45-54 | >= 55 |
| Rain (in/hr) | < 0.10 | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | > 3.0 |

Load rules: 45-54 mph with more than 30,000 lb is No Travel. 35-44 mph with more than 40,000 lb is
Severe. A checkpoint takes the level of its worst condition.

### Ranking

Routes are compared by Severe miles, then High miles, then average risk, then travel time. Miles in
No Travel conditions are compared before all of these, because such a route cannot be driven. If every
route has some, the app says not to travel.

Average risk is weighted by miles, from 0 (all Low) to 4 (all No Travel).

## Decisions where the brief was open

The reasons are in [docs/DECISIONS.md](docs/DECISIONS.md). In short:

- **Values on a boundary** go to the higher level, so 0.25 in/hr of rain is High and 34.6 mph is still
  Moderate. The exceptions are the limits the brief writes with ">": exactly 1.00 in/hr of rain and
  3.0 in/hr of snow stay Severe.
- **Each checkpoint speaks for the road halfway to its neighbours.** That is how a level at a point
  becomes miles at that level.
- **Sustained wind** sets the risk. Gusts are shown for information only.
- **Rain and snow** use the hourly total for the hour the truck is in. Wind is interpolated.
- **Departure** is read in the origin's time zone, and each ETA is shown in the checkpoint's own zone.
- **The slider counts hours from departure**, so hour 0 is when the truck leaves.
- **ETAs assume continuous driving.** Rest breaks required by hours-of-service rules are not added.

## Performance

- Each plan makes one `/api/plan` request holding all 49 forecast hours, so the slider never waits
  on the network.
- The heatmap works out once which forecasts affect each pixel. Each slider step is then a weighted
  sum on a small canvas that MapLibre scales up on the GPU.
- Nearby points share a forecast. The sharing distance starts at about 7 miles and grows on very long
  trips to stay inside the free request limit. The app shows the distance used.
- Planning starts in the background as soon as the form is complete, so the button mostly shows a
  result that is already on its way.
- Routing requests run side by side over connections that stay open. Routes and forecasts are cached
  for an hour, so changing the date, load or spacing is quick.
- Major US cities are suggested instantly from a built-in list while the full search runs.

## Services used

| Service | Use |
|---|---|
| [Valhalla](https://valhalla1.openstreetmap.de) | Routes with a truck profile, including gross weight |
| [OSRM](https://project-osrm.org) | Trips too long for the public Valhalla server, or where it finds fewer than three routes |
| [Open-Meteo](https://open-meteo.com) | Hourly forecasts |
| [Photon](https://photon.komoot.io) | Place search |
| [GeoNames](https://www.geonames.org) (CC BY 4.0) | Coordinates in the built-in city list |
| [OpenFreeMap](https://openfreemap.org) | Base map |

## Limits

- OSRM uses a car profile, so on those trips low bridges and weight limits are not checked.
- Routing APIs often return one or two routes. The others are made by routing through a highway to one
  side of the direct route. Where no separate road exists, the app shows fewer than three and says so.
- Departures can be up to about 11 days ahead.
- Open-Meteo allows 10,000 free forecasts a day. A new trip uses about 150-450, so roughly 25-60 new
  trips a day. Repeated trips use the cache.
- These are shared public servers. When one is busy, the app says so and asks the user to try again.
