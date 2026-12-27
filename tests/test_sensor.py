"""Tests for the Enea Outages sensors."""

from datetime import datetime
from unittest.mock import patch

import pytest
from enea_outages.models import Outage, OutageType
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.enea_outages.const import CONF_REGION, CONF_STREET, DOMAIN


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
                Outage(
                    region="Poznań",
                    description="Planned outage street Testowa 2",
                    start_time=datetime(2025, 12, 2, 8, 0),
                    end_time=datetime(2025, 12, 2, 16, 0),
                ),
                Outage(
                    region="Poznań",
                    description="Planned outage street Inna 1",
                    start_time=datetime(2025, 12, 1, 9, 0),
                    end_time=datetime(2025, 12, 1, 17, 0),
                ),
            ],
            # Unplanned outages
            [
                Outage(
                    region="Poznań",
                    description="Unplanned outage street Testowa 1",
                    start_time=None,
                    end_time=datetime(2025, 12, 1, 14, 0),
                ),
                Outage(
                    region="Poznań",
                    description="Unplanned outage street Inna 1",
                    start_time=None,
                    end_time=datetime(2025, 12, 1, 15, 0),
                ),
            ],
        ]
        yield mock_get_outages


@pytest.mark.asyncio
async def test_sensors_no_street(hass: HomeAssistant, mock_get_outages_for_department) -> None:
    """Test sensors when no street is configured."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_REGION: "Poznań", CONF_STREET: ""},
        entry_id="test-no-street",
        unique_id="Poznań_",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # Planned Count Sensor
    planned_count_sensor = hass.states.get("sensor.enea_outages_poznan_planned_outages_count")
    assert planned_count_sensor.state == "3"
    assert "outages" in planned_count_sensor.attributes
    assert len(planned_count_sensor.attributes["outages"]) == 3  # All 3 planned outages

    # Unplanned Count Sensor
    unplanned_count_sensor = hass.states.get("sensor.enea_outages_poznan_unplanned_outages_count")
    assert unplanned_count_sensor.state == "2"
    assert "outages" in unplanned_count_sensor.attributes
    assert len(unplanned_count_sensor.attributes["outages"]) == 2  # All 2 unplanned outages

    # Planned Summary Sensor
    planned_summary_sensor = hass.states.get("sensor.enea_outages_poznan_planned_outages_summary")
    assert planned_summary_sensor.state == "Od: 2025-12-01 08:00 do: 16:00 (Planned outage street Testowa 1)"
    assert "outages" in planned_summary_sensor.attributes
    assert len(planned_summary_sensor.attributes["outages"]) == 3  # All 3 planned outages

    # Unplanned Summary Sensor
    unplanned_summary_sensor = hass.states.get("sensor.enea_outages_poznan_unplanned_outages_summary")
    assert unplanned_summary_sensor.state == "Do: 2025-12-01 14:00 (Unplanned outage street Testowa 1)"
    assert "outages" in unplanned_summary_sensor.attributes
    assert len(unplanned_summary_sensor.attributes["outages"]) == 2  # All 2 unplanned outages


@pytest.mark.asyncio
async def test_sensors_with_street(hass: HomeAssistant, mock_get_outages_for_department) -> None:
    """Test sensors when a street is configured."""
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_REGION: "Poznań", CONF_STREET: "Testowa"},
        entry_id="test-with-street",
        unique_id="Poznań_Testowa",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    # Planned Count Sensor
    planned_count_sensor = hass.states.get("sensor.enea_outages_poznan_testowa_planned_outages_count")
    assert planned_count_sensor.state == "2"  # Only Testowa outages
    assert "outages" in planned_count_sensor.attributes
    assert len(planned_count_sensor.attributes["outages"]) == 2

    # Unplanned Count Sensor
    unplanned_count_sensor = hass.states.get("sensor.enea_outages_poznan_testowa_unplanned_outages_count")
    assert unplanned_count_sensor.state == "1"  # Only Testowa outages
    assert "outages" in unplanned_count_sensor.attributes
    assert len(unplanned_count_sensor.attributes["outages"]) == 1

    # Planned Summary Sensor
    planned_summary_sensor = hass.states.get("sensor.enea_outages_poznan_testowa_planned_outages_summary")
    assert planned_summary_sensor.state == "Od: 2025-12-01 08:00 do: 16:00 (Planned outage street Testowa 1)"
    assert "outages" in planned_summary_sensor.attributes
    assert len(planned_summary_sensor.attributes["outages"]) == 2

    # Unplanned Summary Sensor
    unplanned_summary_sensor = hass.states.get("sensor.enea_outages_poznan_testowa_unplanned_outages_summary")
    assert unplanned_summary_sensor.state == "Do: 2025-12-01 14:00 (Unplanned outage street Testowa 1)"
    assert "outages" in unplanned_summary_sensor.attributes
    assert len(unplanned_summary_sensor.attributes["outages"]) == 1


@pytest.mark.asyncio
async def test_sensors_no_outages(hass: HomeAssistant) -> None:
    """Test sensors when no outages are found."""
    # Mocking client to return no outages at all
    with patch("enea_outages.client.EneaOutagesClient.get_outages_for_department", return_value=[]):
        config_entry = MockConfigEntry(
            domain=DOMAIN,
            data={CONF_REGION: "Poznań", CONF_STREET: "NoOutagesStreet"},
            entry_id="test-no-outages",
            unique_id="Poznań_NoOutagesStreet",
        )
        config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()

        # Planned Count Sensor
        planned_count_sensor = hass.states.get("sensor.enea_outages_poznan_nooutagesstreet_planned_outages_count")
        assert planned_count_sensor.state == "0"
        assert "outages" in planned_count_sensor.attributes
        assert len(planned_count_sensor.attributes["outages"]) == 0

        # Unplanned Count Sensor
        unplanned_count_sensor = hass.states.get("sensor.enea_outages_poznan_nooutagesstreet_unplanned_outages_count")
        assert unplanned_count_sensor.state == "0"
        assert "outages" in unplanned_count_sensor.attributes
        assert len(unplanned_count_sensor.attributes["outages"]) == 0

        # Planned Summary Sensor
        planned_summary_sensor = hass.states.get("sensor.enea_outages_poznan_nooutagesstreet_planned_outages_summary")
        assert planned_summary_sensor.state == "Brak"
        assert "outages" in planned_summary_sensor.attributes
        assert len(planned_summary_sensor.attributes["outages"]) == 0

        # Unplanned Summary Sensor
        unplanned_summary_sensor = hass.states.get(
            "sensor.enea_outages_poznan_nooutagesstreet_unplanned_outages_summary"
        )
        assert unplanned_summary_sensor.state == "Brak"
        assert "outages" in unplanned_summary_sensor.attributes
        assert len(unplanned_summary_sensor.attributes["outages"]) == 0


LAST_UPDATE_SENSORS = {
    OutageType.PLANNED: "sensor.enea_outages_poznan_planned_outages_last_update",
    OutageType.UNPLANNED: "sensor.enea_outages_poznan_unplanned_outages_last_update",
}


@pytest.mark.asyncio
async def test_last_update_sensors(hass: HomeAssistant, freezer) -> None:
    """Test the last update sensors through successful polls and a series of failures."""
    with patch(
        "enea_outages.client.EneaOutagesClient.get_outages_for_department", autospec=True, return_value=[]
    ) as mock_get_outages:
        freezer.move_to("2025-12-01T08:00:00+00:00")
        config_entry = MockConfigEntry(domain=DOMAIN, data={CONF_REGION: "Poznań"}, entry_id="test-last-update")
        config_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        coordinators = hass.data[DOMAIN][config_entry.entry_id]

        async def poll(time: str, outage_type: OutageType, error: Exception | None = None):
            freezer.move_to(f"2025-12-01T{time}+00:00")
            mock_get_outages.side_effect = error
            await coordinators[outage_type].async_refresh()
            await hass.async_block_till_done()
            return hass.states.get(LAST_UPDATE_SENSORS[outage_type])

        for outage_type, entity_id in LAST_UPDATE_SENSORS.items():
            state = hass.states.get(entity_id)
            assert state.state == "2025-12-01T08:00:00+00:00"
            assert state.attributes["last_attempt"] == "2025-12-01T08:00:00+00:00"
            assert state.attributes["last_update_ok"] is True
            assert state.attributes["last_error"] is None
            assert er.async_get(hass).async_get(entity_id).entity_category is EntityCategory.DIAGNOSTIC

        # The time moves on every successful poll, also when the outage list stays the same.
        state = await poll("08:10:00", OutageType.UNPLANNED)
        assert state.state == "2025-12-01T08:10:00+00:00"

        # Every failure in a series is reported, not only the first one.
        for time, message in (("08:20:00", "first"), ("08:30:00", "second"), ("08:40:00", "third")):
            state = await poll(time, OutageType.UNPLANNED, ValueError(message))
            assert state.state == "2025-12-01T08:10:00+00:00"
            assert state.attributes["last_attempt"] == f"2025-12-01T{time}+00:00"
            assert state.attributes["last_update_ok"] is False
            assert state.attributes["last_error"] == message

        # An error without a message is reported by its class name.
        state = await poll("08:50:00", OutageType.UNPLANNED, TimeoutError())
        assert state.attributes["last_error"] == "TimeoutError"

        # The other outage type is not affected.
        state = hass.states.get(LAST_UPDATE_SENSORS[OutageType.PLANNED])
        assert state.state == "2025-12-01T08:00:00+00:00"
        assert state.attributes["last_update_ok"] is True

        state = await poll("09:00:00", OutageType.UNPLANNED)
        assert state.state == "2025-12-01T09:00:00+00:00"
        assert state.attributes["last_update_ok"] is True
        assert state.attributes["last_error"] is None
