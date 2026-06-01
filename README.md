# RDXL6SD-USB

Async Python driver sketch for the Omega RDXL6SD-USB Modbus RTU interface.

## Serial Settings

The USB interface enumerates as a serial COM port.

| Setting | Value |
| --- | --- |
| Slave address | `1` |
| Baud rate | `57600` |
| Format | 8 data bits, no parity, 2 stop bits |
| Reply delay | 20 ms max |
| Read functions | `0x03` holding registers, `0x04` input registers |

## Register Map

All addresses are Modbus register addresses from the vendor note.

| Address | Field | Type | Values | Scale |
| --- | --- | --- | ---: | ---: |
| `0x1000` | Unfiltered temperature | `Int32` | 6 | `0.1` |
| `0x100C` | Differential temperature | `Int32` | 6 | `0.1` |
| `0x1018` | Cold junction temperature | `Int32` | 4 | `0.1` |
| `0x1020` | Voltage | `Int32` | 4 | microvolts |
| `0x1028` | Resistance | `Int32` | 2 | milliohms |
| `0x102C` | Maximum temperature | `Int32` | 6 | `0.1` |
| `0x1038` | Minimum temperature | `Int32` | 6 | `0.1` |
| `0x1044` | Average temperature | `Int32` | 6 | `0.1` |
| `0x1050` | Standard deviation | `Int32` | 6 | `0.001` |
| `0x105C` | Alarm 1 status | `UInt16` | 6 | `0` false, `1` true |
| `0x1062` | Alarm 2 status | `UInt16` | 6 | `0` false, `1` true |
| `0x1068` | Channel type | `UInt16` | 6 | enum |
| `0x106E` | Units | `UInt16` | 1 | `0` C, `1` F |

The initial implementation assumes normal Modbus 32-bit word order
(`high_word`, `low_word`). Pass `word_order="little"` to `RDXL6SD` if hardware
testing shows the words are swapped.

The USB adapter is treated as single-register-only. Driver methods default to
one logical value, and `Int32` values are assembled from two separate
single-register reads at adjacent addresses. To read a larger block, pass
`length=...`, for example `await device.read_unfiltered_temperature(length=6)`;
that reads each required 16-bit register one request at a time.

## Driver Shape

```python
import asyncio

from rdxl6sd import RDXL6SD


async def main() -> None:
    async with RDXL6SD("/dev/tty.usbserial-0001") as device:
        snapshot = await device.read_snapshot()
        print(snapshot.units.symbol)
        print(snapshot.unfiltered_temperature)

        channels = await device.read_channels()
        for channel in channels:
            print(channel.channel, channel.channel_type.label)


asyncio.run(main())
```

By default the driver reads input registers (`0x04`). If a unit only responds
to holding-register reads, construct it with `read_mode="holding"`.
