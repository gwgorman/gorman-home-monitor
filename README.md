# Gorman Home Monitor

Designed and built by **Greg Gorman with Max (OpenAI Codex)**.

An always-on Raspberry Pi office display: local weather, aircraft with a permanently enabled radar overlay, sky positions, household sensors, cold storage, pool/spa, lake levels and batteries. Fourteen monitoring pages rotate automatically; a weather-alert band appears for active alerts or unavailable alert updates. Monitoring views are read-only. A manually opened Music page offers local Sonos control to devices on the configured home network.

## Features

- Direct local WeatherFlow UDP observations; wind compass and instrument gauges grouped like a weather station, with a locally retained 24-hour pressure history. No weather-station cloud token.
- Independent National Weather Service alerts, 48 hourly forecast periods and five detailed forecast days.
- Local PiAware/SkyAware aircraft tracks and cached Iowa Environmental Mesonet NEXRAD tiles. Radar stays enabled; unavailable or delayed feeds are labeled. The 80 NM scope uses the console square-root range scale to expand nearby airspace. Aircraft, trails, distance rings and weather imagery share that projection; radar tiles are inverse-warped once per image update and cached.
- Skyfield orbital predictions using CelesTrak catalogs, plus planets and bright stars.
- Whole-house SmartThings inventory through the kitchen dashboard's existing credential manager. This avoids competing OAuth refresh tokens. YoLink and iAquaLink readings use the same read-only kitchen API.
- USGS Lewisville and Richland-Chambers lake elevation, seven-day level/rainfall histories, 24-hour/seven-day trends, lake wind and Trinity River flow/stage. USACE dam-release reports retain their own timestamp. Individual gate-position indicators are retired because no current public position feed has been verified.
- Visible report ages, unknown values instead of invented zeroes, and paginated device/battery inventories.
- Compact monitoring interface: grouped house summaries, filled/dark switch symbols, battery indicators and red attention states. Hourly weather shows the next six hours in six chronological rows; the complete five-day outlook remains on one page. Weather station readings, wind compass, pressure history, solar gauges and lightning share one page. Ten detailed aircraft tapes and four overhead satellites and six upcoming passes fit beside their plots. Country flags identify launch origin, matching the original console. House and battery layouts mirror the working console, with 12 house cards per category (Sonos and Thermal & Pool), 24 matching compact cards for On / Off and Security, and 12 segmented battery cards per view. Security emphasizes the primary state and shows temperature as secondary text. Device lists slide every 10 seconds inside each 30-second section, with Previous/Next tile-page arrows for manual navigation, including while paused. Main sections crossfade; tile pages slide across their full width in the direction of navigation, with the pager anchored above the alert/status area, with transitions suppressed for routine refreshes and reduced-motion preferences; radar annotations remain compact. Automatic browser recovery and persistent Wi-Fi power-save fix.

No MQTT dependency, photos, calendars, party controls or GPIO actions. The monitor itself emits no sound; the optional Music page controls existing Sonos speakers. No dependency on the party display application. The kitchen API remains a separate runtime dependency for household devices; weather, aircraft and space collectors run independently.

## Installation

Tested on a Raspberry Pi 4 with 8GB RAM, Raspbian 11 (32-bit armhf userland), Python 3.9, Chromium and a 1920×1080 X11/LXDE display.

```sh
sudo apt-get install python3-venv libopenblas0 curl fonts-noto-color-emoji
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
mkdir -p ~/.config/home-monitor
chmod 700 ~/.config/home-monitor
cp deploy/home-monitor.env.example ~/.config/home-monitor/runtime.env
chmod 600 ~/.config/home-monitor/runtime.env
```

Edit `runtime.env` for your location, trusted LAN subnet, allowed hostnames, aircraft receiver and kitchen API. The example coordinates are neutral placeholders (0, 0); replace them before requesting forecasts. The example LAN permits loopback only; set your trusted subnet explicitly. Personal deployment settings belong outside the repository. Without configuration, HTTP access is restricted to loopback.

Install the checkout as `~/home-monitor`. Then:

```sh
mkdir -p ~/.config/systemd/user
cp deploy/home-monitor.service deploy/home-monitor-kiosk.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now home-monitor.service
```

For a desktop kiosk, back up your existing launcher and have desktop autostart invoke `deploy/start_browser.sh`. It imports the actual X11 session environment, disables screen blanking and starts the supervised Chromium kiosk. The kiosk uses a dedicated profile with extensions disabled, so old tab-rotation/reload extensions cannot alter the new display. Keep a rollback copy of the original launcher. The backend service starts on user login; `sudo loginctl enable-linger "$USER"` also starts it before login.

If Wi-Fi powersave causes interruptions and the adapter is `wlan0`:

```sh
sudo cp deploy/office-wifi-awake.service /etc/systemd/system/
sudo systemctl enable --now office-wifi-awake.service
iw dev wlan0 get power_save
```

The weather station must broadcast UDP port 50222 to the Pi's network. Do not enable a second UDP listener on the same Pi unless broadcast delivery has been tested. Catalog/ephemeris downloads and radar tiles are cached; application data and any credentials stay outside this repository.

## Household integration

`integrations/house_inventory.py` is the read-only inventory adapter added to the kitchen dashboard. It uses that server's existing `SmartThings` instance (`token()` and `fetch()`) and returns display-safe capabilities, component names and source timestamps. Run `inventory(existing_smartthings)` as the kitchen server's `house` worker every five minutes. The office monitor expects the kitchen `/api/dashboard` JSON envelope with `house`, `smartthings`, `sensors` and `aqualink`; no account tokens are copied to the office Pi.

The API is intended for a trusted LAN. It has source-subnet and Host checks, but no login or TLS. Do not forward this port to the internet. Source values may be old even when an API call succeeds; report ages are shown. This display supplements official emergency notifications and cannot guarantee alert delivery during outages.

## Validation and scope

```sh
python3 -m unittest discover -s tests -v
node --check static/app.js
```

See [feature inventory](INVENTORY.md) for coverage and remaining integrations. ERCOT, irrigation history and water-meter usage are not yet implemented; retiring the old screen does not retire those upstream systems or the old MQTT broker.

## Authors

Greg Gorman — project owner, requirements and installation.

Max (OpenAI Codex) — AI engineering collaborator, implementation and validation.

MIT licensed. Collectors were adapted from Greg and Max's Raspberry Pi console work; the office application is independently deployed.

## Display data and graphics

Battery icons use source-reported percentages (green full at 60% or higher, green half from 20%, red below 20%). [YoLink THSensor battery levels](https://doc.yosmart.com/docs/yolinkapi/THSensor/) use their native 0–4 scale, never a claimed percentage. WeatherFlow voltage remains a voltage reading with a neutral battery outline. Sensor alarms, wet leak sensors, offline/error states and low batteries receive red emphasis; recent lightning strikes highlight the lightning panel. No generic temperature alarms are inferred from unlike devices.

Satellite flags show launch country/location, independently of the [CelesTrak owner code](https://celestrak.org/satcat/sources.php); hover details retain both. Local flag artwork is from [Twemoji](https://github.com/jdecked/twemoji), licensed CC BY 4.0 (see static/flags/LICENSE-GRAPHICS). Noto Color Emoji also supports other symbols on the Pi.

Airline/operator banners are stored locally for common ICAO callsign prefixes, sourced from [Jxck-S/airline-logos](https://github.com/Jxck-S/airline-logos/tree/main/fr24_banners). Unrecognized or private callsigns keep their plain identifier. Airline marks remain the property of their owners and are outside the code MIT license; see static/logos/NOTICE.md.

### Shared household orbital hub

The office monitor is the sole orbital producer. Its LAN-only `/api/space` endpoint
serves the same satellite positions, Starlink positions, upcoming passes, planets
and bright stars used by its own display. HTTP reads never trigger provider
requests. DE421 stays in the hub's persistent `space-cache`; clients need neither
Skyfield nor their own ephemeris downloads. All clients use the hub's configured
observer location, so this feed is intended for displays at the same house.

To convert a compatible Star Trek display, back up its `satellite_telemetry.py`,
install `shared_orbits.py` beside it and install
`integrations/startrek_satellite_client.py` as `satellite_telemetry.py`. Set
`HOME_ORBITS_URL=http://office-monitor.local:8780/api/space` in its systemd user
service environment, substituting your hub hostname. Reload systemd and restart
the display. The existing start/stop/snapshot interface remains unchanged.
Add the hub hostname to `HOME_MONITOR_HOSTS` and configure its trusted LAN subnet.
There are no account credentials in this public-data feed.

Only the hub contacts CelesTrak. Each catalog refresh attempt reserves at least a
two-hour cooldown on disk **before** network access, including failed attempts;
longer HTTP Retry-After values extend it. A restart preserves that deadline.
Clients poll the LAN every five seconds and never fall back to CelesTrak. They
retain the last snapshot on disk with its original timestamps, and mark the feed
unavailable and hide frozen sky positions after a brief outage. The hub retains
catalogs for propagation while provider downloads recover. Starlink positions
are calculated in batches, so their timestamp can trail the main sky snapshot.

When migrating an existing installation, copy its public TLE cache with preserved
mtime before starting the hub. Seed `download-schedule.json` in `space-cache` with
`catalog` and `starlink` Unix deadlines at least two hours beyond the last known
upstream attempt (or cutover time if unknown). Retire the old collectors first.
Do not remove the schedule to force a download. See the
[CelesTrak usage policy](https://celestrak.org/usage-policy.php).

### Private device tiles and Meross status

The office monitor can read `device-tiles.json` from its private config directory.
`groups` maps normalized device names to tile labels; `excluded` lists normalized
names to hide, and `notes` stores optional device annotations. Keep household
membership exports outside the public checkout. Existing source readings and
battery metadata are preserved; this configuration supplies organization only.

Install `requirements-meross.txt` into the monitor environment and place the
Meross library's serialized cloud credentials in `meross-credentials.json` in
that same private config directory (mode 0600). The optional collector reads
Big/Small Garage Door status once a minute and replaces the corresponding
Left/Right contacts. It issues no open/close commands. Readings older than three
minutes lose their contact state and display as unavailable. Token expiry is
reported as unavailable and requires reconnecting the account; passwords are
not stored. Meross still requires its cloud connection.

On older ARM Pis, optional Meross compression speedups may require a long build.
The reader also works with `meross-iot` installed using `--no-deps`, plus
`aiohttp`, `requests`, `pycryptodomex`, and `paho-mqtt>=2.1,<3` installed normally.

### Optional read-only Alexa household collector

The `alexa-reader/status.cjs` sidecar discovers enabled, retrievable Alexa endpoints and refreshes their reported states in batches of 16 on five-minute cycles, with 12 seconds between batches and a 15-minute backoff on throttling. Inventory and nested group membership refresh every six hours. Echo statuses, iPhone presence, disabled devices and the existing private exclusion list stay excluded. Queries request state only; the collector never sends device commands or triggers measurements (including WaterGuru cassette tests).

Install the pinned dependency with `cd alexa-reader && npm ci --ignore-scripts`. Keep `alexa-auth.json` (the existing Alexa registration) in `~/.config/home-monitor/`, mode 0600, and enable `deploy/home-monitor-alexa.service` as a user service. This Pi should be the single active owner of that registration; it renews and saves complete credentials. An expired registration requires sign-in using the separate local authentication helper. No Mac process is needed after setup.

The collector exports only allowlisted household status fields; it does not expose raw Alexa responses, credentials or unlock codes. Alexa can return cached reports: original per-field sample timestamps are retained. Missing, unreachable and week-old fields remain unknown; a stopped collector or stale per-device query expires after ten minutes. Healthy direct SmartThings, YoLink and Meross entries retain priority and are not duplicated. Alexa-only values populate the existing device, group, thermal, security and battery views. Some Alexa endpoints expose no retrievable values; those cannot be made live by polling. Auth files, identifiers and runtime snapshots belong outside Git.

### Wine-cellar sensor replacement (November 2026)

The wine-cellar climate reading now comes from YoLink. Retire the SmartThings aliases `wine cellar temp`, `old wine cellar temp` and `old wine cellar temperature` via the private `device-tiles.json` exclusion list, retaining the separate Wine Fridge. Kitchen must include wine-cellar YoLink sensors in its API and use that source for its climate card and attention checks; the source update is preserved in [the kitchen migration patch](deploy/migrations/kitchen-wine-cellar-yolink.patch). Set the replacement device's private YoLink name override to `Wine Cellar` on the kitchen and kiosk hosts. PiDisplay1 inherits the kitchen reading, including its native 0–4 battery level. This changes display monitoring only, not SmartThings app notification settings.

## Local Sonos music dashboard

Open **Music ♫** in the monitor navigation, or `/music.html`. This page is manual
and never enters the unattended monitoring rotation. Dashboard returns to normal
monitoring; playback continues independently on Sonos. Christmas, ’80s and All
Favorites collections use actual Sonos favorites. Missing requested stations stay
disabled, with instructions to save them in Sonos first. SiriusXM credentials and
stream URLs are never supplied by the browser.

Local discovery and commands use [SoCo](https://soco.readthedocs.io/en/stable/).
`office_sonos.py` owns a bounded worker/command queue. HTTP reads use cached
room/favorite/track data; network calls stay out of request handlers. Discovery
repeats every five minutes or by explicit refresh. Only recently viewed rooms
receive four-second playback polling. Commands validate discovered room IDs and
saved favorite IDs; favorites retain their original service metadata server-side.

The last selected room and collection are remembered in this browser. On the
first visit, Office is selected by name when present. A missing saved room is
shown as unavailable rather than silently switching control to another room.
Reopening requests a fresh Sonos playback reading before enabling controls;
periodic room discovery does not refresh an old playback timestamp. The playing
label lists the full current group for playing/paused audio and does not claim
stopped audio is playing. Transport changes on a grouped room ask
for **This room only** (separate it first) or **Current group**. Volume and mute are
room-local. Group rooms and Whole house require confirmation, preserve individual
room volumes and may replace music in rooms being added. No grouping happens on
startup, navigation or discovery. Live-radio skip is deliberately absent.

Music POST actions require the configured trusted LAN/Host and an exact allowed
Origin, plus JSON and a bounded body. They return a queued command ID; UI reports
success or failure from actual completion. This is household LAN control, not an
internet-facing authenticated music service. No changes to existing sensor/API
credentials are required. `HOME_MONITOR_MUSIC_ENABLED=0` disables commands and
discovery; `HOME_MONITOR_MUSIC_CHRISTMAS=0` hides the seasonal collection after a
service restart.

**Stop all music** is a single action independent of room selection. The worker
reads current coordinators, stops each active music group once, and leaves grouping,
queues and room volumes intact. TV and line-in sources are skipped. Reachability
failures do not stop attempts on other groups; the result names any failures
instead of claiming complete success. Opening the page never invokes this action.

### Validation and rollback

```sh
.venv/bin/python -m unittest discover -s tests
node --check static/music.js
```

The Sonos tests cover group scope, topology changes, room-local controls, preserved
volumes, bounded queueing, unknown targets/favorites, stale reads and HTTP Origin
checks. Visual checks at 1920×1080 and 720px width found no horizontal overflow;
whole-house dialog cancellation issued no command. Real read-only discovery found
eight rooms and four saved favorites on initial installation. No requested SiriusXM
stations were saved yet, so station playback remains pending those additions. An
unchanged-volume command completed successfully; whole-house playback was not
tested or started.

Before deployment, preserve the current application (excluding its virtualenv)
with owner-only permissions. Restore those files and restart `home-monitor.service`
for rollback; the optional installed SoCo package can remain unused. Backups and
private deployment inventory belong outside this public repository. Existing
deployed garage warnings were preserved as a separate baseline commit.

## Weather warning lights

`weather_warning_lights.py` is a separate always-on user service. It polls NWS
active alerts for the configured house coordinates every 60 seconds, 24/7, and
requires the house to be inside the warning Polygon/MultiPolygon. Missing
geometry, tests, cancellations, watches, expired and future alerts do not pulse.
Only actual Tornado Warning and Severe Thunderstorm Warning alerts trigger.
Each new alert ID/sent-time pair pulses all LIFX lights red five times, then
restores the previous state using the LIFX effect API. The sequence repeats every
five minutes while that warning remains active and covers the house (subject to
the 60-second poll interval). Overlapping warnings due in one poll share a single
sequence. Durable last-success timestamps prevent intervening polls or service
restarts from repeating early. Expired, cancelled or removed warnings stop
reminders; failed commands retry on the next poll. This is supplementary home automation.

Store `{"lifx_token":"YOUR_TOKEN"}` in the owner-only private configuration
`~/.config/home-monitor/weather-warning-lights.json` (mode 600). Coordinates come
from the existing runtime.env, never from repository files. Install
`deploy/weather-warning-lights.service` under `~/.config/systemd/user/`, then
`systemctl --user daemon-reload` and
`systemctl --user enable --now weather-warning-lights.service`.
Health and recent action timestamps are private in
`weather-warning-lights-state.json`. Govee lighting is not yet implemented.

Sources: [NWS API](https://www.weather.gov/documentation/services-web-api) and
[LIFX pulse effect](https://api.developer.lifx.com/reference/pulse-effect).

### Cloud retry behavior

NWS/forecast failures now use capped exponential backoff instead of 15-second
retries. NEXRAD tile failures preserve the last complete tile set and delay retries
from one minute up to an hour, honoring Retry-After. Each USGS lake and the USACE
report has its own schedule: one failed feed never accelerates healthy feeds.
Normal radar and forecast/lake refresh intervals remain unchanged.

Radar can use the configured home coordinates while the aircraft receiver is
offline, so receiver failure does not suppress weather downloads. Failed aircraft
reads clear tracks and preserve the last successful timestamp instead of appearing fresh.

Radar tiles are fetched over one certificate-verified persistent HTTPS connection
per nine-tile mosaic, rather than nine new TLS handshakes. Each tile has a bounded
read timeout and must be a PNG smaller than 2 MB; HTTP failures preserve status
and Retry-After for the existing backoff. The complete set is published atomically.
This is scoped to the radar transport; no global IPv4/IPv6 or TLS policy is changed.
