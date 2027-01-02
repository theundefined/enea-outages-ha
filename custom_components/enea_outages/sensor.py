"""Platform for sensor integration."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import TYPE_CHECKING, Any

from enea_outages.models import Outage, OutageType
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MAX_LENGTH_STATE_STATE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_DESCRIPTION,
    ATTR_END_TIME,
    ATTR_LAST_ATTEMPT,
    ATTR_LAST_ERROR,
    ATTR_LAST_UPDATE_OK,
    ATTR_START_TIME,
    CONF_REGION,
    CONF_STREET,
    DOMAIN,
)
from .entity import build_device_info, relevant_outages

if TYPE_CHECKING:
    from . import EneaOutagesOutageTypeCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""

    street = config_entry.data.get(CONF_STREET)

    # Get the dictionary of coordinators for this entry
    entry_coordinators = hass.data[DOMAIN][config_entry.entry_id]
    planned_coordinator = entry_coordinators[OutageType.PLANNED]
    unplanned_coordinator = entry_coordinators[OutageType.UNPLANNED]

    entities = []

    # Planned Outages Count Sensor
    entities.append(
        EneaOutagesCountSensor(
            planned_coordinator,  # Pass the specific coordinator
            config_entry,
            OutageType.PLANNED,
            SensorEntityDescription(
                key=f"{config_entry.entry_id}_planned_outages_count",
                translation_key="planned_outages_count",
                icon="mdi:power-off",
            ),
            street,
        )
    )

    # Unplanned Outages Count Sensor
    entities.append(
        EneaOutagesCountSensor(
            unplanned_coordinator,  # Pass the specific coordinator
            config_entry,
            OutageType.UNPLANNED,
            SensorEntityDescription(
                key=f"{config_entry.entry_id}_unplanned_outages_count",
                translation_key="unplanned_outages_count",
                icon="mdi:power-off",
            ),
            street,
        )
    )

    # Planned Outages Summary Sensor
    entities.append(
        EneaOutagesSummarySensor(
            planned_coordinator,  # Pass the specific coordinator
            config_entry,
            OutageType.PLANNED,
            SensorEntityDescription(
                key=f"{config_entry.entry_id}_planned_outages_summary",
                translation_key="planned_outages_summary",
                icon="mdi:calendar-clock",
            ),
            street,
        )
    )

    # Unplanned Outages Summary Sensor
    entities.append(
        EneaOutagesSummarySensor(
            unplanned_coordinator,  # Pass the specific coordinator
            config_entry,
            OutageType.UNPLANNED,
            SensorEntityDescription(
                key=f"{config_entry.entry_id}_unplanned_outages_summary",
                translation_key="unplanned_outages_summary",
                icon="mdi:alert-outline",
            ),
            street,
        )
    )

    # Last successful update sensors (diagnostic, one per outage type)
    for outage_type in (OutageType.PLANNED, OutageType.UNPLANNED):
        entities.append(
            EneaOutagesLastUpdateSensor(
                entry_coordinators[outage_type],
                config_entry,
                outage_type,
            )
        )

    async_add_entities(entities)


def _summary(when: str, description: str) -> str:
    """Build "when (description)", cutting the description to fit into a state.

    Home Assistant replaces a longer state with "unknown". The full description stays in the
    "outages" attribute.
    """
    summary = f"{when} ({description})"
    if len(summary) <= MAX_LENGTH_STATE_STATE:
        return summary
    return f"{summary[: MAX_LENGTH_STATE_STATE - 2]}…)"


class EneaOutagesLastUpdateSensor(SensorEntity):
    """Report when the Enea data of one outage type was last fetched without an error.

    The regular sensors only write state when the outage list changes, so their
    last_updated attribute lags behind reality (it mostly reflects restarts). This diagnostic
    sensor is fed by the coordinator itself and moves on every successful poll, while the
    attributes show the last attempt and the last error.
    """

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:cloud-check-outline"
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: EneaOutagesOutageTypeCoordinator,
        config_entry: ConfigEntry,
        outage_type: OutageType,
    ) -> None:
        """Initialize the sensor."""
        super().__init__()
        self._coordinator = coordinator
        self._attr_translation_key = f"last_update_{outage_type.name.lower()}"
        self._attr_unique_id = f"{config_entry.entry_id}_last_update_{outage_type.name.lower()}"
        self._attr_device_info = build_device_info(config_entry)

    async def async_added_to_hass(self) -> None:
        """Listen to the coordinator of this outage type."""
        self.async_on_remove(self._coordinator.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> datetime | None:
        """Return the time of the last successful fetch."""
        return self._coordinator.last_success_utc

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the last attempt, whether it succeeded and the error message."""
        last_attempt = self._coordinator.last_attempt_utc
        return {
            ATTR_LAST_ATTEMPT: last_attempt.isoformat() if last_attempt else None,
            ATTR_LAST_UPDATE_OK: self._coordinator.last_error is None,
            ATTR_LAST_ERROR: self._coordinator.last_error,
        }


class EneaOutagesBaseSensor(CoordinatorEntity, SensorEntity):
    """Base class for Enea Outages sensors."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator_for_outage_type,  # This will now be a single coordinator
        config_entry: ConfigEntry,
        outage_type: OutageType,
        entity_description: SensorEntityDescription,
        street: str | None,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator_for_outage_type)  # Pass the coordinator here
        self.entity_description = entity_description
        self._config_entry = config_entry
        self._outage_type = outage_type
        self._street = street
        self._region = config_entry.data[CONF_REGION]

        self._attr_unique_id = f"{config_entry.entry_id}_{entity_description.key}"
        self._attr_device_info = build_device_info(config_entry)

    @property
    def _outages_data(self) -> list[Outage]:
        """Return the relevant outages data from the coordinator.

        Always returns a new list: coordinator.data is shared across every entity/config
        entry for this region (see COORDINATORS in __init__.py), so callers that sort this
        list in place must not mutate the coordinator's cached data.
        """
        return relevant_outages(self.coordinator.data, self._street)

    @property
    def _sorted_outages(self) -> list[Outage]:
        """Return this sensor's outages sorted by relevance for its outage type."""
        outages = self._outages_data
        if self._outage_type == OutageType.PLANNED:
            outages.sort(key=lambda o: o.start_time if o.start_time else datetime.max)
        else:  # Unplanned
            outages.sort(key=lambda o: o.end_time if o.end_time else datetime.max)
        return outages

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the state attributes, limited to the 10 most relevant outages."""
        outages_list = [
            {
                ATTR_DESCRIPTION: outage.description,
                ATTR_START_TIME: outage.start_time.isoformat() if outage.start_time else None,
                ATTR_END_TIME: outage.end_time.isoformat() if outage.end_time else None,
            }
            for outage in self._sorted_outages[:10]
        ]
        return {"outages": outages_list}

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self.async_write_ha_state()


class EneaOutagesCountSensor(EneaOutagesBaseSensor):
    """Sensor to report the count of Enea Outages."""

    @property
    def native_value(self) -> int:
        """Return the number of outages."""
        return len(self._outages_data)


class EneaOutagesSummarySensor(EneaOutagesBaseSensor):
    """Sensor to report a summary of Enea Outages."""

    @property
    def native_value(self) -> str:
        """Return the summary of the next outage."""
        outages = self._sorted_outages

        if not outages:
            return "Brak"

        if self._outage_type == OutageType.PLANNED:
            next_outage = outages[0]
            start_time_str = next_outage.start_time.strftime("%Y-%m-%d %H:%M") if next_outage.start_time else "Nieznany"
            end_time_str = "Nieznany"
            if next_outage.end_time:
                same_day = next_outage.start_time and next_outage.start_time.date() == next_outage.end_time.date()
                end_time_str = next_outage.end_time.strftime("%H:%M" if same_day else "%Y-%m-%d %H:%M")
            return _summary(f"Od: {start_time_str} do: {end_time_str}", next_outage.description)
        else:  # Unplanned
            current_outage = outages[0]
            end_time_str = current_outage.end_time.strftime("%Y-%m-%d %H:%M") if current_outage.end_time else "Nieznany"
            return _summary(f"Do: {end_time_str}", current_outage.description)
