"""The summary state must fit in Home Assistant's 255 character limit."""

from datetime import datetime
from unittest.mock import patch

import pytest
from enea_outages.models import Outage
from homeassistant.const import MAX_LENGTH_STATE_STATE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.enea_outages.const import CONF_REGION, CONF_STREET, DOMAIN

PREFIXES = {
    "planned": "Od: 2025-12-01 08:00 do: 16:00 (",
    "unplanned": "Do: 2025-12-01 16:00 (",
}


async def _setup(hass: HomeAssistant, descriptions: dict[str, str]) -> None:
    outages = [
        [Outage("Poznań", descriptions["planned"], datetime(2025, 12, 1, 8, 0), datetime(2025, 12, 1, 16, 0))],
        [Outage("Poznań", descriptions["unplanned"], None, datetime(2025, 12, 1, 16, 0))],
    ]
    with patch("enea_outages.client.EneaOutagesClient.get_outages_for_department", side_effect=outages):
        entry = MockConfigEntry(domain=DOMAIN, data={CONF_REGION: "Poznań", CONF_STREET: ""}, unique_id="Poznań_")
        entry.add_to_hass(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def _state(hass: HomeAssistant, kind: str):
    return hass.states.get(f"sensor.enea_outages_poznan_{kind}_outages_summary")


@pytest.mark.parametrize("kind", PREFIXES)
async def test_long_summary_is_shortened_and_full_description_kept(hass: HomeAssistant, kind: str) -> None:
    """A long street list is cut in the state but stays complete in the attributes."""
    description = "ulica Testowa 1, " * 40
    await _setup(hass, {"planned": description, "unplanned": description})

    state = _state(hass, kind)
    assert state.state.startswith(PREFIXES[kind] + "ulica Testowa 1, ")
    assert state.state.endswith("…)")
    assert len(state.state) == MAX_LENGTH_STATE_STATE
    assert state.attributes["outages"][0]["description"] == description


@pytest.mark.parametrize("kind", PREFIXES)
@pytest.mark.parametrize("length", [MAX_LENGTH_STATE_STATE, MAX_LENGTH_STATE_STATE + 1])
async def test_summary_length_limit(hass: HomeAssistant, kind: str, length: int) -> None:
    """A summary that fits exactly is left alone, one character more is shortened."""
    descriptions = {k: "x" * (length - len(prefix) - 1) for k, prefix in PREFIXES.items()}
    await _setup(hass, descriptions)

    state = _state(hass, kind).state
    assert len(state) == MAX_LENGTH_STATE_STATE
    assert state.endswith("…)") is (length > MAX_LENGTH_STATE_STATE)
