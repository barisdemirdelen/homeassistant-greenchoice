import datetime
import logging

import pytest

from custom_components.greenchoice.api import GreenchoiceApi, NotFoundError
from custom_components.greenchoice.model import MeterReadings, Rates


@pytest.mark.asyncio
async def test_update_request(
    mock_api,
):
    mock_api(has_gas=True, has_rates=True)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.model_dump() == {
        "electricity_consumption_off_peak": 60000.0,
        "electricity_consumption_normal": 50000.0,
        "electricity_consumption_total": 110000.0,
        "electricity_feed_in_off_peak": 6000.0,
        "electricity_feed_in_normal": 5000.0,
        "electricity_feed_in_total": 11000.0,
        "electricity_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "electricity_price_single": 0.25,
        "electricity_price_off_peak": 0.2,
        "electricity_price_normal": 0.3,
        "electricity_feed_in_compensation": 0.08,
        "electricity_feed_in_cost": 0.01,
        "gas_consumption": 10000.0,
        "gas_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "gas_price": 0.8,
    }


@pytest.mark.asyncio
async def test_update_request_without_gas(mock_api):
    mock_api(has_gas=False)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.model_dump() == {
        "electricity_consumption_off_peak": 60000.0,
        "electricity_consumption_normal": 50000.0,
        "electricity_consumption_total": 110000.0,
        "electricity_feed_in_off_peak": 6000.0,
        "electricity_feed_in_normal": 5000.0,
        "electricity_feed_in_total": 11000.0,
        "electricity_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "electricity_price_single": 0.25,
        "electricity_price_off_peak": 0.2,
        "electricity_price_normal": 0.3,
        "electricity_feed_in_compensation": 0.08,
        "electricity_feed_in_cost": 0.01,
        "gas_consumption": None,
        "gas_reading_date": None,
        "gas_price": None,
    }


@pytest.mark.asyncio
async def test_update_request_without_rates(mock_api):
    mock_api(has_rates=False)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.model_dump() == {
        "electricity_consumption_off_peak": 60000.0,
        "electricity_consumption_normal": 50000.0,
        "electricity_consumption_total": 110000.0,
        "electricity_feed_in_off_peak": 6000.0,
        "electricity_feed_in_normal": 5000.0,
        "electricity_feed_in_total": 11000.0,
        "electricity_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "electricity_price_single": None,
        "electricity_price_off_peak": None,
        "electricity_price_normal": None,
        "electricity_feed_in_compensation": None,
        "electricity_feed_in_cost": None,
        "gas_consumption": 10000.0,
        "gas_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "gas_price": None,
    }


@pytest.mark.asyncio
async def test_update_request_with_agreement_id(
    mock_api,
):
    mock_api()

    async with GreenchoiceApi(
        "fake_user", "fake_password", customer_number=2222, agreement_id=1111
    ) as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.model_dump() == {
        "electricity_consumption_off_peak": 60000.0,
        "electricity_consumption_normal": 50000.0,
        "electricity_consumption_total": 110000.0,
        "electricity_feed_in_off_peak": 6000.0,
        "electricity_feed_in_normal": 5000.0,
        "electricity_feed_in_total": 11000.0,
        "electricity_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "electricity_price_single": 0.25,
        "electricity_price_off_peak": 0.2,
        "electricity_price_normal": 0.3,
        "electricity_feed_in_compensation": 0.08,
        "electricity_feed_in_cost": 0.01,
        "gas_consumption": 10000.0,
        "gas_reading_date": datetime.datetime(2022, 5, 6, 0, 0),
        "gas_price": 0.8,
    }


def _meter_readings(year: int, *rows: tuple[str, int | None, int | None]) -> dict:
    """A meter-readings response; *rows* are (date, normal consumption, gas)."""
    readings = [
        {
            "readingDate": f"{day}T00:00:00",
            "normalConsumption": normal,
            "offPeakConsumption": None,
            "normalFeedIn": None,
            "offPeakFeedIn": None,
            "gas": gas,
        }
        for day, normal, gas in rows
    ]
    return {
        "year": year,
        "hasElectricity": True,
        "hasGas": True,
        "months": [{"month": 1, "readings": readings}] if readings else [],
    }


@pytest.mark.asyncio
async def test_meter_readings_follow_the_dutch_calendar_year(mock_api, freezer):
    """At 00:30 on 1 January in the Netherlands, UTC is still in the old year."""
    freezer.move_to("2026-12-31T23:30:00Z")
    mock_api(
        meter_readings={
            2026: _meter_readings(2026, ("2026-12-31", 100, 10)),
            2027: _meter_readings(2027, ("2027-01-01", 105, 12)),
        }
    )

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.electricity_consumption_normal == 105
    assert result.electricity_reading_date == datetime.datetime(2027, 1, 1)
    assert result.gas_consumption == 12
    assert result.gas_reading_date == datetime.datetime(2027, 1, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "new_year", [_meter_readings(2027), None], ids=["no readings", "404"]
)
async def test_last_years_readings_stay_until_the_new_year_has_any(
    mock_api, freezer, new_year
):
    """Readings arrive a day or two late, so a new year starts without them."""
    freezer.move_to("2027-01-01T12:00:00Z")
    mock_api(
        meter_readings={
            2026: _meter_readings(2026, ("2026-12-30", 99, 9), ("2026-12-31", 100, 10)),
            2027: new_year,
        }
    )

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.electricity_consumption_normal == 100
    assert result.electricity_reading_date == datetime.datetime(2026, 12, 31)
    assert result.gas_consumption == 10
    assert result.gas_reading_date == datetime.datetime(2026, 12, 31)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("normal", "gas"), [(105, None), (None, 12)], ids=["electricity", "gas"]
)
async def test_one_fuel_is_enough_to_move_to_the_new_year(
    mock_api, freezer, normal, gas
):
    """A single-fuel agreement must not stay on last year's readings."""
    freezer.move_to("2027-01-03T12:00:00Z")
    mock_api(
        meter_readings={
            2026: _meter_readings(2026, ("2026-12-31", 100, 10)),
            2027: _meter_readings(2027, ("2027-01-01", normal, gas)),
        }
    )

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.electricity_consumption_normal == normal
    assert result.gas_consumption == gas


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "this_year", [_meter_readings(2027), None], ids=["no readings", "404"]
)
async def test_missing_meter_readings_leave_the_prices_working(
    mock_api, freezer, this_year
):
    """A new customer has no readings yet, and none last year either."""
    freezer.move_to("2027-01-01T12:00:00Z")
    mock_api(meter_readings={2026: None, 2027: this_year})

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.electricity_consumption_normal is None
    assert result.gas_consumption is None
    assert result.gas_price == 0.8


@pytest.mark.asyncio
async def test_update_request_gas_only(mock_api):
    """A gas-only agreement still reports a gas price.

    Regression test: Greenchoice moved the rates to
    ``/api/v3/.../rate-details``. The retired v2 ``contracts/current`` answered
    404, which the client turned into ``{}``, and the resulting ValidationError
    was swallowed — leaving gas_price silently ``unknown``.
    """
    mock_api(has_gas=True, has_rates=True, has_electricity=False)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price == 0.8
    assert result.gas_consumption == 10000.0
    assert result.electricity_price_single is None
    assert result.electricity_price_normal is None
    assert result.electricity_price_off_peak is None
    assert result.electricity_feed_in_compensation is None
    assert result.electricity_feed_in_cost is None


@pytest.mark.asyncio
async def test_update_request_rates_without_any_rates_warns(mock_api, caplog):
    """A rate response with no gas and no electricity must be logged, not dropped."""
    mock_api(has_gas=True, has_rates=True, empty_rates=True)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price is None
    assert result.electricity_price_single is None
    assert "contain no gas and no electricity rates" in caplog.text


@pytest.mark.asyncio
async def test_rate_details_404_on_ended_supply_is_not_a_warning(mock_api, caplog):
    """An ended agreement has no current rates — that is normal, not an anomaly.

    Greenchoice serves rate-details for any date inside a contract period and
    404s outside one, so a terminated agreement 404s forever. Reporting that as
    a shape anomaly hides the real one: an endpoint retirement.
    """
    caplog.set_level(logging.INFO)
    mock_api(has_rates=False, supply_ended=True)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price is None
    assert result.electricity_price_single is None
    assert "1111" in caplog.text
    assert "2026-03-08" in caplog.text
    assert "contain no gas and no electricity rates" not in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.asyncio
async def test_rate_details_404_on_undated_ended_supply_is_not_a_warning(
    mock_api, caplog
):
    """A "Past" supply with no end date is still an ended supply, not an anomaly."""
    caplog.set_level(logging.INFO)
    mock_api(has_rates=False, supply_ended=True, supply_ended_dated=False)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price is None
    assert "reports its energy supply as ended" in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


@pytest.mark.asyncio
async def test_rate_details_404_on_active_supply_still_warns(mock_api, caplog):
    """A 404 for an agreement the account still supplies is an API problem."""
    caplog.set_level(logging.INFO)
    mock_api(has_rates=False)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price is None
    assert [r.levelno for r in caplog.records if r.levelno >= logging.WARNING] == [
        logging.WARNING
    ]
    assert "energy supply is active" in caplog.text


def test_live_rate_details_response_parses_electricity_and_gas_rates(
    rate_details_live_response,
):
    """Lock the electricity field names against a real Greenchoice response.

    The electricity mapping was originally guessed from the portal's frontend
    because the development account had no electricity contract. This fixture
    is an actual in-contract response; the expected numbers below are read off
    it by hand, so a renamed or re-nested field fails here.
    """

    rates = Rates.model_validate(rate_details_live_response)

    assert rates.start == datetime.date(2025, 9, 11)
    electricity = rates.electricity
    assert electricity is not None
    assert electricity.delivery_single is not None
    assert electricity.delivery_single.all_in_rate_including_vat == 0.19326
    assert electricity.delivery_normal is not None
    assert electricity.delivery_normal.all_in_rate_including_vat == 0.20445
    assert electricity.delivery_low is not None
    assert electricity.delivery_low.all_in_rate_including_vat == 0.17955
    # A bare number, not a nested rate object — the other original guess.
    assert electricity.feed_in_compensation == 0.08
    assert electricity.feed_in_costs is None
    assert rates.gas is not None
    assert rates.gas.delivery is not None
    assert rates.gas.delivery.all_in_rate_including_vat == 0.93097


@pytest.mark.asyncio
async def test_unparseable_electricity_still_reports_gas(mock_api, caplog):
    """A wrong electricity shape must not blank the gas price.

    Gas and electricity are independent sections of one response; validating
    them together would let an unexpected electricity shape discard a valid
    gas rate. Relevant because the electricity mapping is inferred from the
    portal frontend rather than an observed response.
    """
    mock_api(has_gas=True, has_rates=True, bad_electricity=True)

    async with GreenchoiceApi("fake_user", "fake_password") as greenchoice_api:
        result = await greenchoice_api.update()

    assert result.gas_price == 0.8
    assert result.electricity_price_single is None
    assert result.electricity_feed_in_compensation is None
    assert "Ignoring unparseable electricity_rates" in caplog.text


@pytest.mark.asyncio
async def test_unparseable_period_still_reports_rates(mock_api, rate_details_response):
    """start/end only label log lines, so a bad one must not cost us a rate."""
    payload = dict(rate_details_response, start="not-a-date")
    rates = Rates.model_validate(payload)

    assert rates.start is None
    assert rates.gas is not None
    assert rates.gas.delivery is not None
    assert rates.gas.delivery.all_in_rate_including_vat == 0.8


@pytest.mark.asyncio
async def test_consumptions_404_raises_not_found(mock_api):
    """A 404 is reported to the caller, not dressed up as an empty day.

    Days without data come back as 200 with empty products; collapsing a 404
    into that hid the v2 endpoint's retirement behind validation errors.
    """
    mock_api(consumptions={"2026-09-29": None})

    async with GreenchoiceApi(
        "fake_user", "fake_password", customer_number=2222, agreement_id=1111
    ) as greenchoice_api:
        with pytest.raises(NotFoundError):
            await greenchoice_api.get_consumptions(
                interval="Hour", start=datetime.date(2026, 9, 29)
            )


def test_combined_meter_readings_yield_electricity_and_gas():
    """Greenchoice now sends electricity and gas together in one reading."""
    readings = MeterReadings.model_validate(
        {
            "year": 2026,
            "hasElectricity": True,
            "hasGas": True,
            "months": [
                {
                    "month": 9,
                    "readings": [
                        {
                            "readingDate": "2026-09-30T00:00:00",
                            "normalConsumption": 12365,
                            "offPeakConsumption": 11542,
                            "normalFeedIn": 0,
                            "offPeakFeedIn": 0,
                            "gas": 2612,
                        }
                    ],
                }
            ],
        }
    )

    assert readings.last_electricity_reading is not None
    assert readings.last_electricity_reading.normal_consumption == 12365
    assert readings.last_gas_reading is not None
    assert readings.last_gas_reading.gas == 2612
