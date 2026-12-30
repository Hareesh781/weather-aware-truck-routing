# Why it works this way

The brief leaves some questions open. These are the answers this app uses, and the reasons.

## Risk

**The worst condition decides a checkpoint's level.** Light rain does not make a 50 mph wind safer, so
levels are never averaged at a point.

**No Travel miles are compared before Severe miles.** The brief's order starts with Severe miles. A route
with No Travel conditions cannot be driven at all, so it must never beat one that can. If every route has
some, the app says not to travel instead of naming a "least bad" one.

**A value on a boundary goes to the higher level.** The brief lists 0.25 in/hr under both Moderate and
High. For a safety tool the cautious reading is better. Exactly 1.00 in/hr of rain and 3.0 in/hr of snow
stay Severe, because the brief says No Travel is *above* them.

**Sustained wind sets the risk, and gusts are shown for information.** The brief gives one wind figure and
does not mention gusts. Using gusts would quietly make every threshold stricter.

## Checkpoints and arrival times

**Weather is read for the time the truck arrives.** A storm at the destination now may be gone in 12
hours. Each ETA follows the speed of the roads before it, not one average speed.

**Each checkpoint speaks for the road halfway to its neighbours.** The ranking needs miles at each level,
but weather is known only at points. Halfway splits count every mile exactly once.

**Rain and snow use the hour in progress, while wind is interpolated.** The forecast gives rain and snow as
totals for the past hour, and wind as an instant value. Treating them the same would shift rain by up to
an hour.

**Missing forecast data is an error.** Treating a gap as clear weather would be dangerous.

**Times are local.** Departure is in the origin's time zone. Each ETA is in the checkpoint's own zone.

## Routes

**Three routes, even when the routing service returns one.** For the rest, the app asks for a route through
a main highway to one side of the direct line. It rejects any that share more than 80% of another route,
take more than 1.6 times as long as the fastest, or drive out and back on the same road.

**All three come from the same routing engine.** Engines estimate speed differently, so mixing them would
make the travel times unfair to compare.

**A truck profile is used where possible.** Valhalla takes the truck's gross weight into account. Its
public server refuses very long trips, so OSRM covers those.

## Speed

**Planning starts before the button is pressed.** Once the form is complete, the request is sent in the
background. The button uses the same request.

**The slider never waits for the network.** One reply holds all 49 forecast hours. The heatmap works out
once which forecasts affect each pixel, so each slider step is a small redraw.

**Nearby points share a forecast.** Weather models are several miles wide, so asking for every point adds
cost without adding detail.

## Left out on purpose

- **Driver rest breaks.** They change ETAs on long trips, but need the driver's hours so far. This would be
  the first thing to add.
- **Accounts and saved trips.** The brief asks for correctness and clarity over extra features, so there is
  no database.
