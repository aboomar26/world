# World Simulations

Two Python simulations share a browser interface. They run locally from the project folder with no packages to install.

## Run in the browser

```powershell
python world2d.py --mock
python world.py --mock
```

The top-down world opens at http://127.0.0.1:8766/ and the classic world at http://127.0.0.1:8765/. Click a character on the map or in the list to see their details. Use the Pause button or Space to pause and resume. Press Ctrl+C in the terminal to stop the server.

Use `--no-browser` to open the URL yourself, or `--port 9000` to choose a different port. Mock mode uses local action proposals and does not need an API key.

## Control Resource Town

- Open **Resource controls** below the map to set the stock, capacity, and refill of an individual gold, food, or wood site. A refill of zero stops that site's regeneration.
- Select a character and open **Edit character** to change their prompt and six hormone baselines. Changed hormone values take effect immediately and become the new recovery targets. In `--no-hormones` runs, the values stay fixed at 0.5.
- The **Speed** menu defaults to 0.5×. The latest conversation appears above the map, with the second line following the first. The speakers stay at the site while their lines play. Completed exchanges are also saved to the contest log.

Browser edits apply to the current run. To change character defaults across runs, edit `CHARACTERS` in `sim_worlds/topdown/config.py`. A custom prompt is used for the character's next OpenRouter contest. Mock dialogue uses local lines.

## Use OpenRouter

Open `.env` in the project folder alongside `world.py` and `world2d.py` and fill in this line:

```dotenv
OPENROUTER_API_KEY=your_key_here
```

If the file is missing, copy `.env.example` to `.env`. An existing terminal environment variable takes precedence. The Python server reads the key and sends proposal requests to OpenRouter.

```powershell
python world2d.py
```

## Project layout

| Path | Contents |
| --- | --- |
| `world.py`, `world2d.py` | Simulation launch commands |
| `sim_worlds/classic/` | Three-character simulation |
| `sim_worlds/topdown/` | Four-character resource simulation |
| `sim_worlds/web.py`, `sim_worlds/static/` | Local browser server and interface |
| `sim_worlds/openrouter.py` | Shared OpenRouter transport |
| `data/` | Experiment logs and the top-down daily request counter |

The top-down character goals and starting values live in `sim_worlds/topdown/config.py` under `CHARACTERS`.

## Run experiments without a browser

```powershell
python world.py --mock --compare --seed 42
python world2d.py --mock --headless --seed 42
python world2d.py --mock --headless --seed 42 --no-hormones
```

New logs are written to `data/log.jsonl` and `data/log2d.jsonl`. Use `--log` to choose a different path. If a legacy log already exists in the working directory, its default path is kept. The daily counter uses `data/usage2d.sqlite3` unless a counter already exists in the project root.
