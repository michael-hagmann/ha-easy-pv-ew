"""Entity representations for the Easy PV integration."""

from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EasyPVCoordinator
from .model import PVDevice, PVEntity, PVPanel, PVStation


class EasyPVEntity[T](CoordinatorEntity[EasyPVCoordinator]):
    """
    Base representation of an Easy PV entity.

    Live measurements (power, voltage, current, ...) set ``_requires_online``:
    while the cloud reports the station or inverter offline or faulty, their
    last values are stale and the entity is unavailable. Energy counters stay
    available, their values remain valid.
    """

    _requires_online = False

    def __init__(self, coordinator: EasyPVCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)

    @property
    def _data(self) -> T | None:
        raise NotImplementedError("_data not implemented in subclasses")

    @property
    def _is_online(self) -> bool:
        """Return False if the cloud reports the source offline."""
        return True

    @property
    def _id(self) -> str | None:
        return self._data.entity_id if isinstance(self._data, PVEntity) else None

    @property
    def _name(self) -> str | None:
        return self._data.entity_name if isinstance(self._data, PVEntity) else None

    @property
    def _device_info_fields(self) -> dict[str, Any] | None:
        """Return device fields besides identifiers and name, None for no device."""
        return {}

    @property
    def device_info(self) -> DeviceInfo | None:  # type: ignore[override]
        """
        Return information to link this entity with the correct device.

        All fields are passed as keywords: from HA 2026.12 DeviceInfo is a
        dataclass and dict-style access is deprecated (removed in 2027.12).
        """
        fields = self._device_info_fields
        if fields is None:
            return None

        if self._id is not None:
            fields["identifiers"] = {(DOMAIN, self._id)}

        if self._name is not None:
            fields["name"] = self._name

        return DeviceInfo(**fields)

    @property
    def available(self) -> bool:  # type: ignore[override]
        """
        Return True if the last update succeeded and data for this entity exists.

        The coordinator bridges short cloud outages itself (STALE_DATA_GRACE),
        so a failed update here means the outage lasted longer.
        """
        return (
            super().available
            and self.coordinator.is_logged_in
            and self._data is not None
            and (not self._requires_online or self._is_online)
        )

    def _handle_update(self) -> None:
        pass

    @callback
    def _handle_coordinator_update(self) -> None:
        self._handle_update()
        self.async_write_ha_state()


class EasyPVStationEntity(EasyPVEntity[PVStation]):
    """Representation of a PV station entity."""

    @property
    def _data(self) -> PVStation | None:
        return self.coordinator.get_station(self._station_id)

    @property
    def _is_online(self) -> bool:
        station = self._data
        return station is not None and station.is_online

    def __init__(
        self,
        coordinator: EasyPVCoordinator,
        station_id: str,
    ) -> None:
        """Initialize the sensor."""
        self._station_id = station_id

        super().__init__(coordinator)


class EasyPVDeviceEntity(EasyPVEntity[PVDevice]):
    """Representation of a PV device entity."""

    @property
    def _data(self) -> PVDevice | None:
        return self.coordinator.get_device(self._station_id, self._device_id)

    @property
    def _is_online(self) -> bool:
        device = self._data
        return device is not None and device.is_online

    @property
    def _device_info_fields(self) -> dict[str, Any] | None:
        if not self._data:
            return None

        return {
            "manufacturer": "Electronic Way Technology",
            "model": self._data.product_code,
            "serial_number": self._data.device_serial,
            "sw_version": self._data.app_fw,
        }

    def __init__(
        self,
        coordinator: EasyPVCoordinator,
        station_id: str,
        device_id: str,
    ) -> None:
        """Initialize the sensor."""
        self._station_id = station_id
        self._device_id = device_id

        super().__init__(coordinator)


class EasyPVPanelEntity(EasyPVEntity[PVPanel]):
    """Representation of a PV panel entity."""

    @property
    def _data(self) -> PVPanel | None:
        return self.coordinator.get_panel(
            self._station_id, self._device_id, self._panel_number
        )

    @property
    def _is_online(self) -> bool:
        device = self.coordinator.get_device(self._station_id, self._device_id)
        return device is not None and device.is_online

    @property
    def _device_info_fields(self) -> dict[str, Any] | None:
        if not self._data:
            return None

        parent = self.coordinator.get_device(self._station_id, self._device_id)

        return {
            "translation_key": "panel",
            "translation_placeholders": {
                "connected_inverter": parent.entity_name if parent else "",
                "panel_number": str(self._panel_number + 1),
            },
        }

    def __init__(
        self,
        coordinator: EasyPVCoordinator,
        station_id: str,
        device_id: str,
        panel_number: int,
    ) -> None:
        """Initialize the sensor."""
        self._station_id = station_id
        self._device_id = device_id
        self._panel_number = panel_number

        super().__init__(coordinator)
