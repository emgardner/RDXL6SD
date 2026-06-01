from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Literal, Sequence, TypeVar

from pymodbus.client import AsyncModbusSerialClient


ReadMode = Literal["input", "holding"]
WordOrder = Literal["big", "little"]
T = TypeVar("T")

THERMOCOUPLE_CHANNEL_COUNT = 4
RTD_CHANNEL_COUNT = 2
RTD_CHANNEL_OFFSET = THERMOCOUPLE_CHANNEL_COUNT


class TemperatureUnit(IntEnum):
    CELSIUS = 0
    FAHRENHEIT = 1

    @property
    def symbol(self) -> str:
        return "C" if self is TemperatureUnit.CELSIUS else "F"


class ChannelType(IntEnum):
    TYPE_K = 0
    TYPE_J = 1
    TYPE_T = 2
    TYPE_N = 3
    TYPE_E = 4
    TYPE_R = 5
    TYPE_S = 6
    PT100_2_WIRE = 7
    PT200_2_WIRE = 8
    PT500_2_WIRE = 9
    PT1000_2_WIRE = 10
    PT100_3_WIRE = 11
    PT200_3_WIRE = 12
    PT500_3_WIRE = 13
    PT1000_3_WIRE = 14

    @property
    def label(self) -> str:
        return _CHANNEL_TYPE_LABELS[self]


_CHANNEL_TYPE_LABELS = {
    ChannelType.TYPE_K: "Type K",
    ChannelType.TYPE_J: "Type J",
    ChannelType.TYPE_T: "Type T",
    ChannelType.TYPE_N: "Type N",
    ChannelType.TYPE_E: "Type E",
    ChannelType.TYPE_R: "Type R",
    ChannelType.TYPE_S: "Type S",
    ChannelType.PT100_2_WIRE: "PT100 2-wire",
    ChannelType.PT200_2_WIRE: "PT200 2-wire",
    ChannelType.PT500_2_WIRE: "PT500 2-wire",
    ChannelType.PT1000_2_WIRE: "PT1000 2-wire",
    ChannelType.PT100_3_WIRE: "PT100 3-wire",
    ChannelType.PT200_3_WIRE: "PT200 3-wire",
    ChannelType.PT500_3_WIRE: "PT500 3-wire",
    ChannelType.PT1000_3_WIRE: "PT1000 3-wire",
}


class Register(IntEnum):
    UNFILTERED_TEMPERATURE = 0x1000
    DIFFERENTIAL_TEMPERATURE = 0x100C
    COLD_JUNCTION_TEMPERATURE = 0x1018
    VOLTAGE_UV = 0x1020
    RESISTANCE_MOHM = 0x1028
    MAXIMUM_TEMPERATURE = 0x102C
    MINIMUM_TEMPERATURE = 0x1038
    AVERAGE_TEMPERATURE = 0x1044
    STANDARD_DEVIATION = 0x1050
    ALARM_1_STATUS = 0x105C
    ALARM_2_STATUS = 0x1062
    CHANNEL_TYPE = 0x1068
    UNITS = 0x106E


@dataclass(frozen=True)
class RegisterBlock:
    address: Register
    data_type: Literal["int32", "uint16"]
    array_size: int
    scale: float = 1.0

    @property
    def modbus_count(self) -> int:
        return self.array_size * self.registers_per_value

    @property
    def registers_per_value(self) -> int:
        if self.data_type == "int32":
            return 2
        return 1

    def modbus_address(self, start: int) -> int:
        return int(self.address) + start * self.registers_per_value

    def modbus_count_for(self, length: int) -> int:
        return length * self.registers_per_value


REGISTER_BLOCKS: dict[Register, RegisterBlock] = {
    Register.UNFILTERED_TEMPERATURE: RegisterBlock(
        Register.UNFILTERED_TEMPERATURE, "int32", 6, 0.1
    ),
    Register.DIFFERENTIAL_TEMPERATURE: RegisterBlock(
        Register.DIFFERENTIAL_TEMPERATURE, "int32", 6, 0.1
    ),
    Register.COLD_JUNCTION_TEMPERATURE: RegisterBlock(
        Register.COLD_JUNCTION_TEMPERATURE, "int32", 4, 0.1
    ),
    Register.VOLTAGE_UV: RegisterBlock(Register.VOLTAGE_UV, "int32", 4),
    Register.RESISTANCE_MOHM: RegisterBlock(Register.RESISTANCE_MOHM, "int32", 2),
    Register.MAXIMUM_TEMPERATURE: RegisterBlock(
        Register.MAXIMUM_TEMPERATURE, "int32", 6, 0.1
    ),
    Register.MINIMUM_TEMPERATURE: RegisterBlock(
        Register.MINIMUM_TEMPERATURE, "int32", 6, 0.1
    ),
    Register.AVERAGE_TEMPERATURE: RegisterBlock(
        Register.AVERAGE_TEMPERATURE, "int32", 6, 0.1
    ),
    Register.STANDARD_DEVIATION: RegisterBlock(
        Register.STANDARD_DEVIATION, "int32", 6, 0.001
    ),
    Register.ALARM_1_STATUS: RegisterBlock(Register.ALARM_1_STATUS, "uint16", 6),
    Register.ALARM_2_STATUS: RegisterBlock(Register.ALARM_2_STATUS, "uint16", 6),
    Register.CHANNEL_TYPE: RegisterBlock(Register.CHANNEL_TYPE, "uint16", 6),
    Register.UNITS: RegisterBlock(Register.UNITS, "uint16", 1),
}


@dataclass(frozen=True)
class RDXL6SDSnapshot:
    units: TemperatureUnit
    channel_types: tuple[ChannelType, ...]
    unfiltered_temperature: tuple[float, ...]
    differential_temperature: tuple[float, ...]
    cold_junction_temperature: tuple[float, ...]
    voltage_uv: tuple[int, ...]
    resistance_mohm: tuple[int, ...]
    maximum_temperature: tuple[float, ...]
    minimum_temperature: tuple[float, ...]
    average_temperature: tuple[float, ...]
    standard_deviation: tuple[float, ...]
    alarm_1_status: tuple[bool, ...]
    alarm_2_status: tuple[bool, ...]


class RDXL6SDError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChannelReading:
    channel: int
    channel_type: ChannelType
    units: TemperatureUnit
    unfiltered_temperature: float
    differential_temperature: float
    cold_junction_temperature: float | None
    voltage_uv: int | None
    resistance_mohm: int | None
    maximum_temperature: float
    minimum_temperature: float
    average_temperature: float
    standard_deviation: float
    alarm_1_status: bool
    alarm_2_status: bool


class RDXL6SD:
    def __init__(
        self,
        port: str,
        *,
        device_id: int = 1,
        baudrate: int = 57600,
        timeout: float = 1.0,
        read_mode: ReadMode = "input",
        word_order: WordOrder = "big",
        client: Any | None = None,
    ) -> None:
        self._port = port
        self._device_id = device_id
        self._baudrate = baudrate
        self._timeout = timeout
        self._read_mode = read_mode
        self._word_order = word_order
        self._client = client

    async def __aenter__(self) -> RDXL6SD:
        await self.connect()
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        self.close()

    async def connect(self) -> None:
        if self._client is None:
            self._client = AsyncModbusSerialClient(
                self._port,
                baudrate=self._baudrate,
                bytesize=8,
                parity="N",
                stopbits=2,
                timeout=self._timeout,
            )

        connected = await self._client.connect()
        if not connected:
            raise RDXL6SDError(f"Could not connect to RDXL6SD on {self._port}")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()

    async def read_units(self) -> TemperatureUnit:
        values = await self.read_uint16s(Register.UNITS)
        return TemperatureUnit(values[0])

    async def read_channel_types(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[ChannelType, ...]:
        values = await self.read_uint16s(
            Register.CHANNEL_TYPE, start=start, length=length
        )
        return tuple(ChannelType(value) for value in values)

    async def read_alarm_1_status(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[bool, ...]:
        values = await self.read_uint16s(
            Register.ALARM_1_STATUS, start=start, length=length
        )
        return tuple(bool(value) for value in values)

    async def read_alarm_2_status(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[bool, ...]:
        values = await self.read_uint16s(
            Register.ALARM_2_STATUS, start=start, length=length
        )
        return tuple(bool(value) for value in values)

    async def read_unfiltered_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.UNFILTERED_TEMPERATURE, start=start, length=length
        )

    async def read_differential_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.DIFFERENTIAL_TEMPERATURE, start=start, length=length
        )

    async def read_cold_junction_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.COLD_JUNCTION_TEMPERATURE, start=start, length=length
        )

    async def read_voltage_uv(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[int, ...]:
        return await self.read_raw_int32s(
            Register.VOLTAGE_UV, start=start, length=length
        )

    async def read_resistance_mohm(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[int, ...]:
        return await self.read_raw_int32s(
            Register.RESISTANCE_MOHM, start=start, length=length
        )

    async def read_maximum_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.MAXIMUM_TEMPERATURE, start=start, length=length
        )

    async def read_minimum_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.MINIMUM_TEMPERATURE, start=start, length=length
        )

    async def read_average_temperature(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.AVERAGE_TEMPERATURE, start=start, length=length
        )

    async def read_standard_deviation(
        self, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        return await self.read_scaled_int32s(
            Register.STANDARD_DEVIATION, start=start, length=length
        )

    async def read_scaled_int32s(
        self, register: Register, *, start: int = 0, length: int = 1
    ) -> tuple[float, ...]:
        block = REGISTER_BLOCKS[register]
        if block.data_type != "int32":
            raise ValueError(f"{register.name} is not an int32 block")

        address, count = _resolve_block_range(block, start=start, length=length)
        raw = await self._read_registers(address, count=count)
        values = registers_to_int32s(raw, word_order=self._word_order)
        return tuple(value * block.scale for value in values)

    async def read_raw_int32s(
        self, register: Register, *, start: int = 0, length: int = 1
    ) -> tuple[int, ...]:
        block = REGISTER_BLOCKS[register]
        if block.data_type != "int32":
            raise ValueError(f"{register.name} is not an int32 block")

        address, count = _resolve_block_range(block, start=start, length=length)
        raw = await self._read_registers(address, count=count)
        return registers_to_int32s(raw, word_order=self._word_order)

    async def read_uint16s(
        self, register: Register, *, start: int = 0, length: int = 1
    ) -> tuple[int, ...]:
        block = REGISTER_BLOCKS[register]
        if block.data_type != "uint16":
            raise ValueError(f"{register.name} is not a uint16 block")

        address, count = _resolve_block_range(block, start=start, length=length)
        return await self._read_registers(address, count=count)

    async def read_snapshot(self) -> RDXL6SDSnapshot:
        return RDXL6SDSnapshot(
            units=await self.read_units(),
            channel_types=await self.read_channel_types(),
            unfiltered_temperature=await self.read_unfiltered_temperature(),
            differential_temperature=await self.read_differential_temperature(),
            cold_junction_temperature=await self.read_cold_junction_temperature(),
            voltage_uv=await self.read_voltage_uv(),
            resistance_mohm=await self.read_resistance_mohm(),
            maximum_temperature=await self.read_maximum_temperature(),
            minimum_temperature=await self.read_minimum_temperature(),
            average_temperature=await self.read_average_temperature(),
            standard_deviation=await self.read_standard_deviation(),
            alarm_1_status=await self.read_alarm_1_status(),
            alarm_2_status=await self.read_alarm_2_status(),
        )

    async def read_channels(self) -> list[ChannelReading]:
        channel_count = THERMOCOUPLE_CHANNEL_COUNT + RTD_CHANNEL_COUNT
        units = await self.read_units()
        channel_types = await self.read_channel_types(length=channel_count)
        unfiltered_temperature = await self.read_unfiltered_temperature(
            length=channel_count
        )
        differential_temperature = await self.read_differential_temperature(
            length=channel_count
        )
        cold_junction_temperature = await self.read_cold_junction_temperature(
            length=REGISTER_BLOCKS[Register.COLD_JUNCTION_TEMPERATURE].array_size
        )
        voltage_uv = await self.read_voltage_uv(
            length=REGISTER_BLOCKS[Register.VOLTAGE_UV].array_size
        )
        resistance_mohm = await self.read_resistance_mohm(
            length=REGISTER_BLOCKS[Register.RESISTANCE_MOHM].array_size
        )
        maximum_temperature = await self.read_maximum_temperature(
            length=channel_count
        )
        minimum_temperature = await self.read_minimum_temperature(
            length=channel_count
        )
        average_temperature = await self.read_average_temperature(
            length=channel_count
        )
        standard_deviation = await self.read_standard_deviation(
            length=channel_count
        )
        alarm_1_status = await self.read_alarm_1_status(length=channel_count)
        alarm_2_status = await self.read_alarm_2_status(length=channel_count)

        return [
            ChannelReading(
                channel=index + 1,
                channel_type=channel_types[index],
                units=units,
                unfiltered_temperature=unfiltered_temperature[index],
                differential_temperature=differential_temperature[index],
                cold_junction_temperature=_value_or_none(
                    cold_junction_temperature, _thermocouple_index(index)
                ),
                voltage_uv=_value_or_none(voltage_uv, _thermocouple_index(index)),
                resistance_mohm=_value_or_none(resistance_mohm, _rtd_index(index)),
                maximum_temperature=maximum_temperature[index],
                minimum_temperature=minimum_temperature[index],
                average_temperature=average_temperature[index],
                standard_deviation=standard_deviation[index],
                alarm_1_status=alarm_1_status[index],
                alarm_2_status=alarm_2_status[index],
            )
            for index in range(channel_count)
        ]

    async def _read_registers(self, address: int, *, count: int) -> tuple[int, ...]:
        # The USB adapter only supports single-register reads, so wider values
        # are assembled from adjacent one-register requests.
        values = []
        for offset in range(count):
            values.append(await self._read_register(address + offset))
        return tuple(values)

    async def _read_register(self, address: int) -> int:
        if self._client is None:
            raise RDXL6SDError("No Modbus client connected")

        if self._read_mode == "input":
            result = await self._client.read_input_registers(
                address, count=1, device_id=self._device_id
            )
        elif self._read_mode == "holding":
            result = await self._client.read_holding_registers(
                address, count=1, device_id=self._device_id
            )
        else:
            raise ValueError(f"Unsupported read mode: {self._read_mode}")

        if result.isError():
            raise RDXL6SDError(f"Modbus read failed at 0x{address:04X}: {result}")

        registers = tuple(int(value) for value in result.registers)
        if len(registers) != 1:
            raise RDXL6SDError(
                f"Expected 1 register at 0x{address:04X}, got {len(registers)}"
            )
        return registers[0]


def _resolve_block_range(
    block: RegisterBlock, *, start: int, length: int
) -> tuple[int, int]:
    if start < 0:
        raise ValueError("start must be greater than or equal to 0")
    if length < 1:
        raise ValueError("length must be greater than or equal to 1")
    if start + length > block.array_size:
        raise ValueError(
            f"{block.address.name} only has {block.array_size} values; "
            f"got start={start}, length={length}"
        )

    return block.modbus_address(start), block.modbus_count_for(length)


def _thermocouple_index(channel_index: int) -> int | None:
    if channel_index >= THERMOCOUPLE_CHANNEL_COUNT:
        return None
    return channel_index


def _rtd_index(channel_index: int) -> int | None:
    if channel_index < RTD_CHANNEL_OFFSET:
        return None
    return channel_index - RTD_CHANNEL_OFFSET


def _value_or_none(values: Sequence[T], index: int | None) -> T | None:
    if index is None:
        return None
    if index >= len(values):
        return None
    return values[index]


def registers_to_int32s(
    registers: Sequence[int], *, word_order: WordOrder = "big"
) -> tuple[int, ...]:
    if len(registers) % 2 != 0:
        raise ValueError("Int32 values require an even number of Modbus registers")

    values: list[int] = []
    for index in range(0, len(registers), 2):
        first = registers[index]
        second = registers[index + 1]
        high, low = (first, second) if word_order == "big" else (second, first)
        raw = (high << 16) | low
        if raw & 0x80000000:
            raw -= 0x100000000
        values.append(raw)

    return tuple(values)
