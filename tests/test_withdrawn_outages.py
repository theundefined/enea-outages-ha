"""Tests for cancelled, resolved and multi-day outages."""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from enea_outages.models import Outage, OutageType
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.enea_outages.const import CONF_REGION, DOMAIN, ENEA_TIME_ZONE

NOW = datetime.now(ENEA_TIME_ZONE).replace(microsecond=0, tzinfo=None)


def make_outage(description: str, start: datetime | None, end: datetime, **flags: bool) -> Outage:
    """Build an outage; flags are set as attributes, since enea-outages 0.6.1 doesn't have them."""
    outage = Outage(region="Poznań", description=description, start_time=start, end_time=end)
    for name, value in flags.items():
        setattr(outage, name, value)
    return outage


async def setup_with(hass: HomeAssistant, planned: list[Outage], unplanned: list[Outage]) -> None:
    """Set up the integration with the given outages."""
    data = {OutageType.PLANNED: planned, OutageType.UNPLANNED: unplanned}
    config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_REGION: "Poznań"}, unique_id="Poznań")
    config_entry.add_to_hass(hass)
    with patch(
        "enea_outages.client.EneaOutagesClient.get_outages_for_department",
        autospec=True,
        side_effect=lambda client, region, outage_type, **kwargs: data[outage_type],
    ):
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()


async def test_withdrawn_outages_are_ignored(hass: HomeAssistant) -> None:
    """Test that cancelled and resolved outages don't count, even if they would be active now."""
    hour = timedelta(hours=1)
    await setup_with(
        hass,
        planned=[
            make_outage("Cancelled", NOW - hour, NOW + hour, cancelled=True, resolved=False),
            make_outage("Later", NOW + 24 * hour, NOW + 25 * hour, cancelled=False, resolved=False),
        ],
        unplanned=[make_outage("Resolved", None, NOW + hour, cancelled=False, resolved=True)],
    )

    assert hass.states.get("binary_sensor.enea_outages_poznan_outage_active").state == "off"

    planned = hass.states.get("sensor.enea_outages_poznan_planned_outages_count")
    assert planned.state == "1"
    assert [outage["description"] for outage in planned.attributes["outages"]] == ["Later"]
    assert "(Later)" in hass.states.get("sensor.enea_outages_poznan_planned_outages_summary").state

    assert hass.states.get("sensor.enea_outages_poznan_unplanned_outages_count").state == "0"
    assert hass.states.get("sensor.enea_outages_poznan_unplanned_outages_summary").state == "Brak"


async def test_active_outage_without_flags_is_reported(hass: HomeAssistant) -> None:
    """Test outages from a library version without the cancelled/resolved flags."""
    await setup_with(hass, planned=[], unplanned=[make_outage("Active", None, NOW + timedelta(hours=1))])
    assert hass.states.get("binary_sensor.enea_outages_poznan_outage_active").state == "on"


@pytest.mark.parametrize(
    ("end", "expected"),
    [
        (datetime(2026, 10, 20, 17, 0), "Od: 2026-10-20 08:30 do: 17:00 (Works)"),
        (datetime(2026, 10, 23, 17, 0), "Od: 2026-10-20 08:30 do: 2026-10-23 17:00 (Works)"),
    ],
)
async def test_summary_shows_end_date_of_multi_day_outage(hass: HomeAssistant, end: datetime, expected: str) -> None:
    """Test that the end date is shown only if it differs from the start date."""
    await setup_with(hass, planned=[make_outage("Works", datetime(2026, 10, 20, 8, 30), end)], unplanned=[])
    assert hass.states.get("sensor.enea_outages_poznan_planned_outages_summary").state == expected
