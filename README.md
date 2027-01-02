# pijuv2

## Development

```sh
python -m pijuv2.backend
```

## REST API

See <https://app.swaggerhub.com/apis/nwalker/piju/1.0#/>

### API Versions

* 2.0: First version of the API that includes a version identifier in the / response
* 3.0: Add /mp3/trackid route
* 3.1: Add fileformat to Track JSON information
* 4.0: Add /queue/, allowing tracks to be queued
* 4.1: Support DELETE method on /queue/
* 4.2: Add the ability to play from a given index in the queue
* 5.0: Add support for playing tracks from YouTube
* 5.1: Add the ability to retrieve download history
* 6.0: Add support for playing streaming radio
* 6.1: Updates as a result of moving artwork into a separate database table
* 7.0: Use websockets for 'now playing' status updates
* 7.1: Convert the search string in /search/ to a query argument
* 8.0: Use websockets for 'queue'
* 8.1: Enable a queue for browser-based playback
* 8.2: Include server version in / response
* 9.0: Add /display_genre/ returning a grouped collection of genres suitable for display
* 9.1: Include display genres in album responses
* 9.2: Include album counts in the /display_genre/ index
* 9.3: Add the `summary` information level, which gives nested objects without their own nested objects
  (e.g. `/display_genre/<n>?albums=summary` gives albums without their tracks)
* 9.4: Omit genres from /display_genre/<n>, and genres and display_genres from the albums in it
* 9.5: Add `Last-Modified` and `ETag` headers to /display_genre/ and /display_genre/<n>, and respond
  `304 Not Modified` to a conditional request (`If-None-Match` or `If-Modified-Since`) if the library is unchanged
* 9.6: Add `POST /update`, which updates the server to the latest version from its git upstream and restarts it

## Dependencies

Declared in <pyproject.toml>; install them with `pip install -e .` (add `'.[dev]'` for flake8 and pytest)

## Backlog

* Include album disk number to album json in the API
* Refactor/code tidy of the backend code
* Tech debt: Move `set_cross_refs` functionality into `ensure_track_exists` in database layer
* Include track length in /tracks/NNN response
* Add more API endpoints to allow querying the database (e.g. by artist)

### Done

* API: Implement `/tracks` for debugging
* API: Include the genre of an album in `/albums` and `/albums/<albumid>`
* API: Add `/genres` and `/genres/<genrename>` to return a list of albums
* API: Include the artwork URI in `/albums` and `/albums/<albumid>`
* API: Add `/artwork/<id>` and include artwork in `/tracks/<trackid>`
* API: Add image width/height to db, and include it in `/artworkinfo/<id>`
* API: Allow track information to be included when retrieving album
* API: Include album year to album json in the API
* API: (Tech debt) use jsonify or just return a dict, return than json.dumps
* API/Database bug fix: `sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread. The object was created in thread id 6117453824 and this is thread id 6151106560.` when accessing `/tracks` for the first time after scanning has finished.
* Scan: Compute/store an artwork path for an album
* Scan: Compute/store the genres for an album
* Scan: Figure out why duplicate tracks are being created (partially fixed)
* Scan: Figure out where genres are being created with name 13 (etc)
* Scan: Bug fix: duplicate tracks are being created when re-scanning on a different day (dateutil.parser)
* Scan: Bug fix: Cyberpunk 2077 OST is showing as multiple separate albums
* Scan: Detect files being deleted. (POST to /scanner/tidy to trigger it)
* Player: Add remote control of player to play album
* Player: Add ability to specify start index when starting an album
* Player: Add ability to play individual tracks
* Player: Add ability to pause/resume
* Player: Add ability to control volume
* Replica: First version: provide the same /player/ API as the full backend, but cache audio data from a primary backend
* Bug fix: mpyg321 will sometimes crash with a pexpect EOF - seemingly if calls are made too frequently. (Fixed as a side effect of adding MP4 support: each new track gets a new player instance)
* Bug fix: sometimes ending up with multiple Track entries for a single filepath
* Bug fix: Better error handling if attempting to play a missing file
* Bug fix: Changing an album's artist (eg from a compilation to a single artist) was leaving an empty album
* Bug fix: Too many open files under heavy load
* Bug fix: Scanner is finding a lot of tracks without a title

## Credits

* `mpyg321.py` is based on <https://github.com/4br3mm0rd/mpyg321> (v1.4.1), with updates made to record the current track position,
  and also switched to Enum class.
