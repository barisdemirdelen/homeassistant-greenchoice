# Agent notes

Home Assistant custom integration for the Greenchoice customer portal API (`custom_components/greenchoice/`).

## Tools

- Version bumps: set the version in `pyproject.toml` and `custom_components/greenchoice/manifest.json`, run `uv lock`, and commit all three files.
- Live API probing: open `GreenchoiceApi(username, password)` from `api.py` and fetch raw responses via `api._auth.session.get(BASE_URL + path)`.
- Verify API claims against the live API before trusting fixtures or reporter descriptions.

## Checks

CI (`.github/workflows/checks.yaml`) runs these on every push and pull request; run them before committing:

```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check custom_components tests
uv run pytest -q
```

## Greenchoice API

- Base `https://mijn.greenchoice.nl`. Each endpoint's model in `model.py` has a nested `Request.build_url()`.
- Endpoints: `v2/account`, `v2/.../meter-readings/{year}/`, `v3/.../rate-details?Start=&End=`, `v3/.../consumptions?interval=Hour&start=&end=` (always a one-day range).
- A refused login is a 200 from `sso.greenchoice.nl/api/login` with `validationProblemDetails.errors.Credentials`; only that raises `InvalidCredentialsError` and asks the user for a new password. Past login failures with 400, 404 and 500 were outages or API changes.
- `request()` turns a 404 into `{}` unless called with `raise_not_found=True`, which raises `NotFoundError`. Rate-details, consumptions and meter readings use `raise_not_found`.
- Consumptions:
  - A day without data is a 200 with 24 periods and `products: []`.
  - `consumedOn` carries a UTC offset.
  - Per product, `consumptionCost + feedInCompensation + fixedCost + variableCost == totalCost`. `variableCost` is the feed-in cost (`VariableFeedIn`). Feed-in quantities and compensation are negative.
  - An hourly range containing the 25-hour DST day returns 500.
- Meter readings: one object per day carries electricity and gas fields together. They arrive 1-2 days late, so `get_meter_readings()` falls back to the previous year while the current one has none.
- Rate-details returns 404 for any date no agreement covers, e.g. after the supply ended. The integration logs that at INFO.

## Recorder statistics

- `async_add_external_statistics` queues the write on the recorder thread; seed reads (`statistic_during_period`) see only committed rows.
- The recorder holds its queue until Home Assistant has started, and the first backfill runs inside `async_setup_entry`. Within a run, seeds chain in memory; the recorder is read only for statistics the run has not written yet. Awaiting the recorder (`async_block_till_done`) from setup stalls bootstrap until its 300 s stage timeout.
- Test `hass` is already started; real-recorder tests reproduce startup by holding the queue (`_recorder_queue_held` in `tests/test_hourly_statistics.py`).

## Tests

- Fixtures live in `tests/test_data/`. `*_live.json` fixtures are real captures from the live API; new API response fixtures are captured the same way.
- `mock_api` in `tests/conftest.py` mocks every endpoint; `consumptions={date: payload}` per day, `None` for a 404, an int for that HTTP status; `meter_readings={year: payload}` per year, `None` for a 404.
