# Transit board

Show arrivals, moving trains and the city around a station.

[Set up Portal](../README.md#run-an-example) and replace the viewer names below.

```sh
python examples/transit-board/agent.py Kitchen
```

The screen shows Rosslyn station in Arlington, Virginia, using live public data from [WMATA](https://www.wmata.com/). It lists the next trains each way and where the first one stops, moves trains along the tracks as they report their positions, and scrolls service alerts. No API key is needed. The page fetches the data itself through Portal’s `/proxy`, so the agent only has to send it once. Opened as a file, it shows the city without arrivals.

The city is adapted from [Arlington County GIS](https://arlgis.arlingtonva.us/arcgis/rest/services/Open_Data) open data. The page includes the [Inter](https://github.com/rsms/inter) typeface under the SIL Open Font License.

## Use another station

Everything specific to Rosslyn is in `SITE`, at the top of the script. It holds the name, stop code, time zone, feeds, line colors and stop names. Another Metro station also needs its own buildings, streets and tracks in the map data below it. Another agency needs new versions of `parse()`, which reads arrivals, and `acceptReports()`, which reads train locations.

## Try this prompt

> Show the transit board for my station on the hallway screen. Start from this example, replace the settings and map, and read my agency’s live feed.

[Open the HTML](index.html) · [All examples](../README.md)
