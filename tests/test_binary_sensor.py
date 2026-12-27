"""Tests for the Enea Outages binary sensor."""

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from enea_outages.models import Outage, OutageType
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.enea_outages.const import CONF_REGION, CONF_STREET, DOMAIN, ENEA_TIME_ZONE

# Outage.start_time/end_time are naive Poland local time (see ENEA_TIME_ZONE); build fixture
# times the same way the integration reads "now", so tests don't depend on the CI/OS time zone.
_ENEA_NOW = datetime.now(ENEA_TIME_ZONE).replace(microsecond=0, tzinfo=None)


@pytest.fixture
def mock_get_outages_for_department():
    """Fixture to mock EneaOutagesClient.get_outages_for_department."""
    with patch("enea_outages.client.EneaOutagesClient.get_outages_for_department", autospec=True) as mock_get_outages:
        # Default return values for planned and unplanned
        mock_get_outages.side_effect = [
            # Planned outages
            [
                Outage(
                    region="Poznań",
                    description="Planned outage street Testowa 1",
                    start_time=datetime(2025, 12, 1, 8, 0),
                    end_time=datetime(2025, 12, 1, 16, 0),
                ),
                Outage(  # Active planned outage
                    region="Poznań",
                    description="Planned outage street Testowa 2 (active)",
                    start_time=_ENEA_NOW - timedelta(hours=1),
                    end_time=_ENEA_NOW + timedelta(hours=1),
                ),
            ],
            # Unplanned outages
            [
                Outage(
                    region="Poznań",
                    description="Unplanned outage street Testowa 1",
                    start_time=None,
                    end_time=_ENEA_NOW + timedelta(minutes=30),  # Active unplanned outage
                ),
            ],
        ]
        yield mock_get_outages


@pytest.mark.asyncio
async def test_binary_sensor_active(hass: HomeAssistant, mock_get_outages_for_department) -> None:
    """Test the binary sensor is active when outages are present."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_REGION: "Poznań", CONF_STREET: "Testowa"},
        entry_id="test-binary-active",
        unique_id="Poznań_Testowa",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    binary_sensor = hass.states.get("binary_sensor.enea_outages_poznan_testowa_outage_active")
    assert binary_sensor.state == "on"


@pytest.mark.asyncio
async def test_binary_sensor_inactive(hass: HomeAssistant) -> None:
    """Test the binary sensor is inactive when no outages are present."""
    # Mocking client to return no outages at all
    with patch("enea_outages.client.EneaOutagesClient.get_outages_for_department", return_value=[]):
        config_entry = MockConfigEntry(
            domain=DOMAIN,
            data={CONF_REGION: "Poznań", CONF_STREET: "NoOutagesStreet"},
            entry_id="test-binary-inactive",
            unique_id="Poznań_NoOutagesStreet",
        )
        config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

        binary_sensor = hass.states.get("binary_sensor.enea_outages_poznan_nooutagesstreet_outage_active")
        assert binary_sensor.state == "off"


@pytest.mark.parametrize("failing_type", [OutageType.PLANNED, OutageType.UNPLANNED])
async def test_binary_sensor_unavailable_when_either_update_fails(hass: HomeAssistant, failing_type) -> None:
    """Test that stale data of one outage type makes the sensor unavailable until it recovers."""
    failing = False

    def get_outages(client, region, outage_type, **kwargs):
        if failing and outage_type == failing_type:
            raise TimeoutError("timeout")
        return []

    async def refresh() -> str:
        for coordinator in hass.data[DOMAIN]["test-availability"].values():
            await coordinator.async_refresh()
        await hass.async_block_till_done()
        return hass.states.get("binary_sensor.enea_outages_poznan_outage_active").state

    with patch(
        "enea_outages.client.EneaOutagesClient.get_outages_for_department", autospec=True, side_effect=get_outages
    ):
        config_entry = MockConfigEntry(
            domain=DOMAIN, data={CONF_REGION: "Poznań"}, entry_id="test-availability", unique_id="Poznań"
        )
        config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

        assert await refresh() == "off"
        failing = True
        assert await refresh() == "unavailable"
        failing = False
        assert await refresh() == "off"
