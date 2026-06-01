import asyncio
import unittest

from rdxl6sd import (
    ChannelReading,
    ChannelType,
    RDXL6SD,
    Register,
    TemperatureUnit,
    registers_to_int32s,
)


def int32_registers(*values):
    registers = []
    for value in values:
        raw = value & 0xFFFFFFFF
        registers.extend([raw >> 16, raw & 0xFFFF])
    return registers


def register_responses(start, words):
    return {int(start) + offset: [word] for offset, word in enumerate(words)}


def response_map(*entries):
    responses = {}
    for start, words in entries:
        responses.update(register_responses(start, words))
    return responses


class Response:
    def __init__(self, registers, error=False):
        self.registers = registers
        self._error = error

    def isError(self):
        return self._error


class FakeClient:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []
        self.closed = False

    async def connect(self):
        return True

    def close(self):
        self.closed = True

    async def read_input_registers(self, address, *, count, device_id):
        self.calls.append(("input", address, count, device_id))
        return Response(self.responses[address])

    async def read_holding_registers(self, address, *, count, device_id):
        self.calls.append(("holding", address, count, device_id))
        return Response(self.responses[address])


class RegisterDecodeTests(unittest.TestCase):
    def test_registers_to_int32s_decodes_signed_big_word_order(self):
        self.assertEqual(registers_to_int32s([0x0000, 0x0001]), (1,))
        self.assertEqual(registers_to_int32s([0xFFFF, 0xFFFF]), (-1,))

    def test_registers_to_int32s_can_swap_words(self):
        self.assertEqual(
            registers_to_int32s([0x0001, 0x0000], word_order="little"),
            (1,),
        )

    def test_reads_units_from_input_register_by_default(self):
        client = FakeClient(
            register_responses(Register.UNITS, [TemperatureUnit.FAHRENHEIT.value])
        )
        device = RDXL6SD("unused", client=client)

        units = asyncio.run(device.read_units())

        self.assertEqual(units, TemperatureUnit.FAHRENHEIT)
        self.assertEqual(client.calls, [("input", int(Register.UNITS), 1, 1)])

    def test_scaled_temperature_uses_two_single_register_reads(self):
        client = FakeClient(
            register_responses(Register.UNFILTERED_TEMPERATURE, int32_registers(250))
        )
        device = RDXL6SD("unused", client=client)

        values = asyncio.run(device.read_unfiltered_temperature())

        self.assertEqual(values, (25.0,))
        self.assertEqual(
            client.calls,
            [
                ("input", int(Register.UNFILTERED_TEMPERATURE), 1, 1),
                ("input", int(Register.UNFILTERED_TEMPERATURE) + 1, 1, 1),
            ],
        )

    def test_can_read_more_than_one_logical_value_when_requested(self):
        client = FakeClient(
            register_responses(
                Register.UNFILTERED_TEMPERATURE, int32_registers(250, 260)
            )
        )
        device = RDXL6SD("unused", client=client)

        values = asyncio.run(device.read_unfiltered_temperature(length=2))

        self.assertEqual(values, (25.0, 26.0))
        self.assertEqual(
            client.calls,
            [
                ("input", int(Register.UNFILTERED_TEMPERATURE), 1, 1),
                ("input", int(Register.UNFILTERED_TEMPERATURE) + 1, 1, 1),
                ("input", int(Register.UNFILTERED_TEMPERATURE) + 2, 1, 1),
                ("input", int(Register.UNFILTERED_TEMPERATURE) + 3, 1, 1),
            ],
        )

    def test_snapshot_applies_scale_factors_to_measurements(self):
        client = FakeClient(
            response_map(
                (Register.UNITS, [TemperatureUnit.CELSIUS.value]),
                (Register.CHANNEL_TYPE, [ChannelType.TYPE_K.value]),
                (Register.UNFILTERED_TEMPERATURE, int32_registers(250)),
                (Register.DIFFERENTIAL_TEMPERATURE, int32_registers(10)),
                (Register.COLD_JUNCTION_TEMPERATURE, int32_registers(251)),
                (Register.VOLTAGE_UV, int32_registers(1000)),
                (Register.RESISTANCE_MOHM, int32_registers(2000)),
                (Register.MAXIMUM_TEMPERATURE, int32_registers(300)),
                (Register.MINIMUM_TEMPERATURE, int32_registers(100)),
                (Register.AVERAGE_TEMPERATURE, int32_registers(225)),
                (Register.STANDARD_DEVIATION, int32_registers(1234)),
                (Register.ALARM_1_STATUS, [0]),
                (Register.ALARM_2_STATUS, [1]),
            )
        )
        device = RDXL6SD("unused", client=client)

        snapshot = asyncio.run(device.read_snapshot())

        self.assertEqual(snapshot.unfiltered_temperature, (25.0,))
        self.assertEqual(snapshot.differential_temperature, (1.0,))
        self.assertEqual(snapshot.cold_junction_temperature, (25.1,))
        self.assertEqual(snapshot.maximum_temperature, (30.0,))
        self.assertEqual(snapshot.minimum_temperature, (10.0,))
        self.assertEqual(snapshot.average_temperature, (22.5,))
        self.assertAlmostEqual(snapshot.standard_deviation[0], 1.234)
        self.assertEqual(snapshot.voltage_uv, (1000,))
        self.assertEqual(snapshot.resistance_mohm, (2000,))
        self.assertTrue(all(call[2] == 1 for call in client.calls))

    def test_read_channels_returns_per_channel_readings(self):
        client = FakeClient(
            response_map(
                (Register.UNITS, [TemperatureUnit.CELSIUS.value]),
                (Register.CHANNEL_TYPE, [0, 1, 2, 3, 7, 10]),
                (
                    Register.UNFILTERED_TEMPERATURE,
                    int32_registers(250, 260, 270, 280, 290, 300),
                ),
                (
                    Register.DIFFERENTIAL_TEMPERATURE,
                    int32_registers(10, 20, 30, 40, 50, 60),
                ),
                (
                    Register.COLD_JUNCTION_TEMPERATURE,
                    int32_registers(200, 201, 202, 203),
                ),
                (Register.VOLTAGE_UV, int32_registers(1000, 2000, 3000, 4000)),
                (Register.RESISTANCE_MOHM, int32_registers(5000, 6000)),
                (
                    Register.MAXIMUM_TEMPERATURE,
                    int32_registers(300, 310, 320, 330, 340, 350),
                ),
                (
                    Register.MINIMUM_TEMPERATURE,
                    int32_registers(100, 110, 120, 130, 140, 150),
                ),
                (
                    Register.AVERAGE_TEMPERATURE,
                    int32_registers(200, 210, 220, 230, 240, 250),
                ),
                (
                    Register.STANDARD_DEVIATION,
                    int32_registers(1000, 1100, 1200, 1300, 1400, 1500),
                ),
                (Register.ALARM_1_STATUS, [0, 1, 0, 1, 0, 1]),
                (Register.ALARM_2_STATUS, [1, 0, 1, 0, 1, 0]),
            )
        )
        device = RDXL6SD("unused", client=client)

        channels = asyncio.run(device.read_channels())

        self.assertEqual(len(channels), 6)
        self.assertIsInstance(channels[0], ChannelReading)
        self.assertEqual(channels[0].channel, 1)
        self.assertEqual(channels[0].channel_type, ChannelType.TYPE_K)
        self.assertEqual(channels[0].units, TemperatureUnit.CELSIUS)
        self.assertEqual(channels[0].unfiltered_temperature, 25.0)
        self.assertEqual(channels[0].differential_temperature, 1.0)
        self.assertEqual(channels[0].cold_junction_temperature, 20.0)
        self.assertEqual(channels[0].voltage_uv, 1000)
        self.assertIsNone(channels[0].resistance_mohm)
        self.assertEqual(channels[0].maximum_temperature, 30.0)
        self.assertEqual(channels[0].minimum_temperature, 10.0)
        self.assertEqual(channels[0].average_temperature, 20.0)
        self.assertEqual(channels[0].standard_deviation, 1.0)
        self.assertFalse(channels[0].alarm_1_status)
        self.assertTrue(channels[0].alarm_2_status)

        self.assertEqual(channels[3].channel, 4)
        self.assertEqual(channels[3].cold_junction_temperature, 20.3)
        self.assertEqual(channels[3].voltage_uv, 4000)
        self.assertIsNone(channels[3].resistance_mohm)

        self.assertEqual(channels[4].channel, 5)
        self.assertEqual(channels[4].channel_type, ChannelType.PT100_2_WIRE)
        self.assertIsNone(channels[4].cold_junction_temperature)
        self.assertIsNone(channels[4].voltage_uv)
        self.assertEqual(channels[4].resistance_mohm, 5000)
        self.assertEqual(channels[5].channel, 6)
        self.assertEqual(channels[5].channel_type, ChannelType.PT1000_2_WIRE)
        self.assertIsNone(channels[5].cold_junction_temperature)
        self.assertIsNone(channels[5].voltage_uv)
        self.assertEqual(channels[5].resistance_mohm, 6000)
        self.assertTrue(all(call[2] == 1 for call in client.calls))


if __name__ == "__main__":
    unittest.main()
