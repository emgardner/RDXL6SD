from rdxl6sd import (
    ChannelReading,
    ChannelType,
    RDXL6SD,
    Register,
    TemperatureUnit,
    registers_to_int32s,
)
import asyncio

async def main() -> None:
    reader = RDXL6SD("/dev/tty.usbserial-0102_05633")
    await reader.connect()
    data = await reader.read_channels()
    for ele in data:
        print(ele)

    print((0x10 << 8) + 0x00)




if __name__ == '__main__':
    asyncio.run(main())
