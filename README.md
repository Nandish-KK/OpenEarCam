# [TXW816 Based Otoscope] — Hardware/Software Reverse Engineering

> Reverse engineering the Taixin TXW816 based MO-Link IP camera otoscope for enabling custom configuration

## Table of Contents
- [Overview](#overview)
- [Device Information](#device-information)
- [Tools](#hardware-findings)
- [Hardware Findings and Teardown](#interface--debug-logs)
- [UART logs](#uart-boot-logs)
- [Firmware Extraction Process](#firmware-extraction-process)
- [Firmware Analysis / Decompiled Findings](#firmware-analysis--decompiled-findings)
  - [AT Command Reference](#at-command-reference)
  - [Binary / Decompiled Findings](#binary--decompiled-findings)
- [Device Reconfiguration](#device-reconfiguration)
  - [WiFi Reference Implementation](#configuration-over-wifi)
  - [BLE Reference Implementation](#configuration-over-ble)
  - [OTA Firmware Update](#wifi-ota-update-wifi_otapy)
- [Vulnerabilities / Observations](#security--practical-risk-assessment)
- [Android App and Demo clips](#android-app-usage)
- [Disclaimer](#disclaimer)

---

## Overview

I recently came across these cheap Wi-Fi-based otoscope cameras, which seemed like a bargain purely in terms of hardware performance. Although the actual functionality delivered by the product claims is somewhat underwhelming, its low price point (350-400rs / $3-$4) makes it justifiable.

These cameras are designed for ear wax removal and are intended to be used inside the ear canals. I am not here to judge whether it is safe to put it in your ear or not; I am purely interested in evaluating the hardware and software components. 

## Device Information

| Field             | Value                                                  |
| ----------------- | ------------------------------------------------------ |
| brand / model     | AIR-ES (some devices also identify as iTiMo)           |
| Manufacturer      | MoLink Technology                                      |
| Wifi mode         | AP mode (default), STA mode (requires reconfiguration) |
| PCB markings      | ES V1.1 (2025-05-18) , iTiMo XJY-Y25A-3H (2025-2-24)   |  |
| Main SoC          | Taixin TXW816                                          |
| Flash/EEPROM chip | built-in SPI flash (1MB)                               |
| Connectivity      | Wi-Fi/BLE                                              |
| OS/SDK base       | Rhino RTOS? / hgSDK-v2.5.1.7-31060                     |

## Tools 

**Hardware**
- CP2102 USB-UART for UART interface.
- STM32F103 dev board running cjacker's [cklink port](https://github.com/cjacker/cklink-lite-fw-convertor) for firmware dumping and flashing.
- Pi HQ Camera with 100x lens for close-up captures.
 
**Software**
- LLM's (Gemini:Argon and Claude:Sonnet 5) to handle most of the decompilation, debugging, script generation and app creation.
- Ghidra (version 12.2 with CSKY addon) for cross verifying llm decompilation.
- Network Analyzer, PCAPdroid and Wireshark for analyzing ip address, ports and packets.

## Hardware Findings and Teardown

I was able to obtain two different versions of these ear cameras. The first unit, labeled "iTiMo," was damaged while I was trying to remove the camera module. Following that, I acquired two more cameras labeled "AIR-ES," which were even cheaper.

#### Teardown Instructions

- First, pry off the power button, as it prevents the internal chassis from sliding out.
- After that, either pry off the bottom cover or push the camera shaft to slide the internal chassis out.
- Some units have a screw holding the PCB onto the chassis — unscrew it for debug access.
- It's also a good idea to remove the camera flex to prevent any damage to the camera unit.
- You'll then be greeted with all the useful debug test points, including UART and C-LINK at the back of the PCB.
- If you want to go further and remove the camera unit from the metal tube, it can be easy or impossible, depending on the model. Try removing the small drop of hot glue on the bottom of the tube, then try pulling the flex carefully. If the module slides out, you're good. If not, it might require extra tools.

The AIR-ES version is clearly optimized for cost efficiency, and its hardware reflects those cost reductions in several ways. For example, while the battery connector in the iTiMo uses a JST connector, the AIR-ES has tabs on lithium cells welded directly to the PCB. Additionally, the iTiMo uses a less common two-sided FFC, whereas the AIR-ES utilizes a 23-position single-sided FFC. Finally, they employ different accelerometers: the iTiMo uses STM's 3x3mm LIS3DH sensor, while the AIR-ES uses a different 2x2mm accelerometer component (possibly the SC7A20, according to Claude, based on its I2C address).

<p float = "left">
  <img src="./Pics/pcb_back_side.png" width = "49%" style="margin-right: 10px;" />
  <img src="./Pics/pcb_front.png" width="49%" />
   iTiMo on Top and AIR-ES at Bottom
</p>


<p float = "left">
  <img src="./Pics/DSH3_Accel.png" width = "49%" style="margin-right: 10px;" />
  <img src="./Pics/SC70A_Accel.png" width="49%" />
   Accelerometers: LISD3H" from iTiMo on left and "SC7A20"(guess) from AIR-ES on right
</p>




These are all of the hardware dissimilarities. Both models appear to use the same DVP camera sensor: BYD BF20A6 (I'm not 100% certain — this was a guess from Claude based on the I2C address. However, reverse-searching the part number reveals multiple Chinese OEM manufacturers advertising otoscopes that use the same sensor, and the silkscreen on the iTiMo's FFC also lends some validation).

<p float = "left">
  <img src="./Pics/otoscope_sensor.png" width = "32%" style="margin-right: 10px;" />
  <img src="./Pics/sensor_close_up.png" width = "32%" style="margin-right: 10px;" />
   <img src="./Pics/itimo_cam_sensor_flex.png" width="32%" />
   Camera module close-ups
</p>

<p float = "left">
  <img src="./Pics/otoscope_cmos_front.png" width = "49%" style="margin-right: 10px;" />
  <img src="./Pics/otoscope_cmos_back_base.png" width="49%" />
  BGA-20 2mm x 2.5mm DVP VGA Sensor (probably BYD BF20A6)
</p>



### Testpoints

| Function   | Pad Silkscreen                 |
| ---------- | ------------------------------ |
| UART       | RX, TX (Baud rate: 921600)     |
| SWD/C-link | TMS, TCK, Chip_Enable          |
| Power      | USB Vin, BAT, 3.3V, GND        |
| Other      | PA8, KEY (connected to button) |



## UART Boot Logs 

These UART logs are captured with device running AIR-ES firmware with custom configuration.

\-  [`Single press log`](./logs/uart_single_press.log)

\-  [`AP mode long press`](./logs/uart_long_press_ap_mode.log)

\- [`STA mode long press`](./logs/uart_long_press_sta_mode.log)

\- [`OTA update log`](./logs/ota.log)

- Baud rate: 921600
- Notable output : [OTA_MSG] OTA_NUM:1  ota_version:31061; OTA_NUM ping-pongs (0,1) with each OTA while ota_version increments.

## Firmware Extraction Process

The current well-documented method for extraction and flashing is to use CK-Link debuggers along with the Debug Server. If you're using the GUI method, check out this post on the [Elektroda](https://www.elektroda.com/news/news4123724.html) forums.

I initially had an STM32F103C6 board, which turned out to be incompatible, and had to swap the controller for a C8 variant I had on hand (see Common Issues below for why) — if you have an STM32 Blue Pill, you're good to go. Check out cjacker's [`cklink-lite-fw-convertor`](https://github.com/cjacker/cklink-lite-fw-convertor/tree/main) for more info. Optionally you can find latest patched ck-link-lite firmware on this repo as well.

![flash_setup](./Pics/firmware_setup.png)

### Command-line Method (Linux/macOS)

If you're on Linux/macOS, use the T-Head/XuanTie Debug Server. You can find it in the XuanTie community downloads or on this GitHub repo.

If you are on linux/macos, use T-head/Xuantie_Debug server. You can find it in the Xuantie community downloads or on this github repo.

``` sh
sudo ./DebugServerConsole -flash-algorithm Taixin_TXW81X_FLASH_ALGORITHM.elf
+---                                                    ---+
|  XuanTie Debugger Server (Build: Jun  3 2026, Linux)      |
   User   Layer Version : 5.18.10 
   Target Layer version : 2.0
|  Copyright (C) 2026 Hangzhou C-SKY MicroSystems Co., Ltd.|
+---                                                    ---+
XuanTie: CKLink_Lite_V2, App_ver 3.7, Bit_ver null, Clock 2526.316KHz,
       2-wire, With DDC, Cache Flush On, SN CKLink_Lite_V2-T0000000305545395841894.
+--  Debug Arch is CKHAD.  --+
+--  CPU 0  --+
XuanTie CPU Info:
	WORD[0]: 0x04901073
	WORD[1]: 0x11000000
	WORD[2]: 0x21400417
	WORD[3]: 0x30c00006
Target Chip Info:
	CPU Type is CK803SG, in LITTLE Endian.
	L1ICache size 32KByte.
	Bus type is AHB32.
	Signoff date is 04/0107.
	HWBKPT number is 9, HWWP number is 2.

GDB connection command for CPUs(CPU0):
	target remote 127.0.0.1:1025
	target remote 192.168.0.200:1025

****************  DebuggerServer Commands List **************
print target 
	Show target info(Get L2 Cache info for CPUs used CPUIDv6).
help/h
	Show help information for all supported commands.
*************************************************************
DebuggerServer$ nreset halt
nreset halt
DebuggerServer$ setclk 50k
setclk 50k
Done.
DebuggerServer$ flash dump -b -a 0x0 -s 0x100 -o /tmp/warmup.bin
flash dump -b -a 0x0 -s 0x100 -o /tmp/warmup.bin
Dump success.
DebuggerServer$ setclk 1200k
setclk 1200k
Done.
DebuggerServer$ flash dump -b -a 0x0 -s 0x100000 -o ../Bin/earcam.bin
flash dump -b -a 0x0 -s 0x100000 -o ../Bin/earcam.bin
Dump success.
DebuggerServer$ flash program -b -f ../Bin/earcam.bin -a 0x0 -v
flash program -b -f ../Bin/earcam.bin -a 0x0 -v
Program success.
DebuggerServer$ 

``` 

#### Common Issues While Flashing/Extraction

- The stock firmware on the earcam tends to lower its clock shortly after boot, likely as part of a power-saving routine. This interferes with the CK-Link interface when running at higher clock speeds like 1200kHz. The workaround is to first read a small chunk of data at a slower clock (around 50k) — this is enough to load the algorithm into SRAM and run its init routine, which raises the chip's clock speed back up. After that, you can increase the debug clock and perform the actual flash/dump operations reliably. Note that this resets each time you disconnect, so you'll need to repeat the warm-up step on reconnect.
- If you're unsure whether you're hitting this clock issue or something else, you can verify directly: halt the target, write a known test value to the algorithm's RAM region (e.g. `set *0x20000000=0x12345678`), then read it back (`print /x *0x20000000`). At a bad clock speed the readback comes back corrupted (e.g. `0x00000000` instead of what you wrote) — confirming the link can't reliably write/read that memory at the current speed, which is what causes the dump/erase/program operation to fail with the following error  `ERROR: Load Flash Algorithm File: Failed to load algorithm to target.
Can't run FlashAlgorithm to bkpt_label, restore destoryed registers and memory.`

- As a rough benchmark: at 50kHz, expect around 30 minutes to read 1MB; at a stable 1200kHz this drops to roughly 1–2 minutes.
- Sometimes keeping the device awake (e.g. holding down the power button) during the flashing/dumping operation also works, and tends to be more reliable when using the Windows GUI debugger.
- If you're making your own CK-Link with an STM32 Blue Pill, watch out for incompatible/fake STM32F103 chips. Some boards use the lower-density C6 variant instead of C8, which doesn't have enough flash to hold the firmware. Others labeled as STM32F103C8 are actually re-branded HK32F103 controllers — these accept the firmware but fail to enumerate over USB due to register mismatches.
- Both the GUI and command-line versions rely on flash algorithms provided by the manufacturer. For the TXW816, this is part of the SDK provided by Taixin. Alternatively, you can get access to the SDK via this repo: [`divadiow/txw81xcam`](https://github.com/divadiow/txw81xcam/tree/main).
- If you install the Linux DebugServer via the shell script, it tends to place a CK-Link config file (often a symlink) inside `/etc/ld.so.conf.d`. This conflicts with MTP and often results in MTP devices (e.g. Android File Transfer) not being recognized by the PC. The fix is to remove the file and run `sudo ldconfig`. Verify it worked by running `mtp-detect` — this should list the connected device(s).

## Firmware Analysis / Decompiled Findings

### AT Command Reference


The extracted binary contains all the AT commands used by the device; these can be easily viewed by enabling ASCII view in your hex editor. For convenience, I have grouped every AT command found in the AIR-ES binary with its corresponding function.



<details>
<summary ><b>System & Boot Control </b></summary>


| Command          | Description                                                                |
| :--------------- | :------------------------------------------------------------------------- |
| `AT+RST`         | Reboots/resets the module.                                                 |
| `AT+GOTOBOOT`    | Reboots the device directly into bootloader mode for flashing or recovery. |
| `AT+LOADDEF`     | Restores factory default settings.                                         |
| `AT+SYSCFG`      | Configures or queries core system parameters.                              |
| `AT+FWUPG`       | Initiates a firmware upgrade (OTA or UART).                                |
| `AT+REBOOT_TEST` | Runs an automated reboot stress-test loop.                                 |


</details>

<details>
<summary ><b>Wi-Fi Configuration & Connection</b></summary>


| Command       | Description                                                                                |
| :------------ | :----------------------------------------------------------------------------------------- |
| `AT+WIFIMODE` | Sets the Wi-Fi operating mode (e.g., Station, SoftAP, or AP+STA).                          |
| `AT+HWMODE`   | Sets the Wi-Fi hardware standard (e.g., 802.11b/g/n/ah).                                   |
| `AT+SSID`     | Sets or queries the Wi-Fi network name (SSID).                                             |
| `AT+KEY`      | Sets or queries the Wi-Fi password/passphrase.                                             |
| `AT+ENCRYPT`  | Sets the Wi-Fi security/encryption protocol (e.g., Open, WPA2, WPA3).                      |
| `AT+CHANNEL`  | Sets or queries the operating Wi-Fi frequency channel.                                     |
| `AT+BSS_BW`   | Sets the Basic Service Set channel bandwidth (e.g., 20MHz, 40MHz, or Sub-1GHz 1/2/4/8MHz). |
| `AT+APHIDE`   | Enables or disables SSID broadcasting (hidden network) in AP mode.                         |
| `AT+SCAN`     | Scans for nearby available Wi-Fi networks.                                                 |
| `AT+PAIR`     | Initiates wireless pairing (such as WPS or SmartConfig).                                   |
| `AT+MAC_ADDR` | Reads or writes the device's MAC address.                                                  |


</details>

<details>
<summary ><b>Bluetooth (BLE) & Coexistence</b></summary>


| Command          | Description                                                                         |
| :--------------- | :---------------------------------------------------------------------------------- |
| `AT+BLENC`       | Enables, disables, or configures Bluetooth Low Energy (BLE) functions.              |
| `AT+BLE_COEXIST` | Configures RF coexistence parameters between Wi-Fi and BLE to prevent interference. |


</details>


<details>
<summary ><b>Network & Throughput Diagnostics</b></summary>



| Command       | Description                                                         |
| :------------ | :------------------------------------------------------------------ |
| `AT+PING`     | Sends ICMP echo requests to test network reachability and latency.  |
| `AT+ICMPMNTR` | Enables or disables ICMP traffic monitoring.                        |
| `AT+IPERF2`   | Runs an `iperf2` network bandwidth and throughput performance test. |


</details>



<details>
<summary ><b>RF, PHY & Production Testing (TX/RX)</b></summary>


| Command              | Description                                                                            |
| :------------------- | :------------------------------------------------------------------------------------- |
| `AT+TEST_START`      | Enters or exits RF factory test mode.                                                  |
| `AT+TEST_ADDR`       | Sets the target MAC address used during RF packet testing.                             |
| `AT+TX_START`        | Starts or stops continuous RF packet transmission.                                     |
| `AT+TX_CONT`         | Enables continuous wave (CW) or continuous packet transmission mode.                   |
| `AT+TX_TRIG`         | Triggers a single or burst RF transmission test.                                       |
| `AT+TX_TYPE`         | Configures the RF transmission test mode/type.                                         |
| `AT+TX_FRM_TYPE`     | Sets the 802.11 frame type (e.g., data, management, control) for TX testing.           |
| `AT+TX_MCS`          | Sets the Modulation and Coding Scheme (data rate) for transmission.                    |
| `AT+TX_RF_PWR`       | Sets the target RF transmit output power.                                              |
| `AT+TX_GAIN`         | Adjusts the digital/analog transmit gain.                                              |
| `AT+SET_TX_DPD_GAIN` | Configures Digital Pre-Distortion (DPD) gain for power amplifier linearity.            |
| `AT+TX_PHA_AMP`      | Adjusts TX IQ phase and amplitude imbalance calibration.                               |
| `AT+TX_DELAY`        | Sets the inter-frame delay/interval during TX testing.                                 |
| `AT+TX_STEP`         | Configures step increments for automated TX power/rate sweeps.                         |
| `AT+LO_FREQ`         | Sets or calibrates the Local Oscillator (LO) carrier frequency.                        |
| `AT+SET_XOSC`        | Tunes the crystal oscillator (XOSC) load capacitance for frequency offset calibration. |
| `AT+TEMP_EN`         | Enables temperature compensation for RF power and frequency stability.                 |
| `AT+CFG_RX_AGC`      | Configures Receiver Automatic Gain Control (AGC) parameters.                           |
| `AT+GET_RX_CNT`      | Reads the count of received packets (CRC pass/fail) during RX testing.                 |
| `AT+CLR_RX_CNT`      | Resets the received packet counters to zero.                                           |
| `AT+WAVE_DUMP`       | Captures and dumps raw baseband IQ waveform data for analysis.                         |

</details>


<details>
<summary ><b>MAC Layer & Regulatory Compliance </b></summary>


| Command        | Description                                                                            |
| :------------- | :------------------------------------------------------------------------------------- |
| `AT+CCA`       | Configures Clear Channel Assessment (energy detection/carrier sense) thresholds.       |
| `AT+CCA_CERT`  | Enables specific CCA behavior required for regulatory certification testing.           |
| `AT+SRRC`      | Configures RF parameters to comply with China's SRRC wireless certification standards. |
| `AT+EDCA_AIFS` | Sets the Arbitration Inter-Frame Space (AIFS) for Wi-Fi QoS (EDCA).                    |
| `AT+EDCA_CW`   | Sets the Contention Window (CWmin/CWmax) parameters for Wi-Fi QoS.                     |
| `AT+EDCA_TXOP` | Sets the Transmission Opportunity (TXOP) duration limit for Wi-Fi QoS.                 |
| `AT+MAX_TXCNT` | Sets the maximum number of MAC layer retransmission retries.                           |
| `AT+PCF_EN`    | Enables or disables Point Coordination Function (PCF) polling mode.                    |
</details>

<details>
<summary ><b>Multimedia & Storage (Audio/Video)</b></summary>


| Command         | Description                                               |
| :-------------- | :-------------------------------------------------------- |
| `AT+SAVE_AUDIO` | Records and saves an audio stream to storage.             |
| `AT+SAVE_PHOTO` | Captures and saves a still image snapshot.                |
| `AT+SAVE_AVI`   | Records and saves video/audio into an AVI container file. |

</details>

<details>

<summary ><b>Hardware Debugging & Registers</b></summary>

| Command           | Description                                                         |
| :---------------- | :------------------------------------------------------------------ |
| `AT+SYSDBG`       | Queries or toggles internal system debug states.                    |
| `AT+DBG_LEVEL`    | Sets the verbosity level of serial debug logs.                      |
| `AT+PRINT_PERIOD` | Sets the interval (in ms/seconds) for periodic status log printing. |
| `AT+REG_RD`       | Reads a raw value from a specific hardware/memory register address. |
| `AT+REG_WT`       | Writes a raw value to a specific hardware/memory register address.  |
| `AT+JTAG`         | Enables or disables the hardware JTAG debugging interface pins.     |

</details>



### Binary / Decompiled Findings

The following findings are based on the AIR-ES binary dump. Later, I was able to extract the diff from the AIR-ES and iTiMo and contrary to my previous assumption in the hardware teardown section, the AIR-ES seems to be running a 10-month older build compared to the iTiMo.

`AIR-ES -> hgSDK-v2.5.1.7-31060, app-0, build time:Dec  2 2024 10:00:49`

`iTiMO  -> hgSDK-v2.5.1.7-31060, app-0, build time:Oct 25 2025 15:17:36`

iTiMo has additional syscfg JSON fields, ie; "tx_power": 25, "tx_lvl": 0 and few extra compiled modules (AT+IPERF2 (hgic_lwiperf), AT+PING, AT+ICMPMNTR, uvc_set_resolution). This does reflect in slightly larger code payload of 13.82 KB (0x62E10 vs 0x5F810).

Anyway, the below analysis will still apply despite small differences.. 

#### Taixin TXW816 (`hgSDK-v2.5.1.7-31060`) Firmware & Protocol Reference

**Target Hardware:** MoLink Board `899001` (Taixin TXW816 SoC)  
**Firmware Build:** `hgSDK-v2.5.1.7-31060` (`Dec 2 2024 10:00:49`)  
**Binary Reference:** `earcam2.bin` (1 MB full SPI flash dump)

---

#### 1. Architecture & Memory Mapping

* **CPU Core & ABI:** C-SKY v2 (`csky:LE:32:abiv2`, Little-Endian)
* **Total SPI Flash Capacity:** 1 MB (`0x100000` bytes / `1,048,576` bytes)
* **XIP Execution Base:** The hardware XIP controller maps the active code payload (starting at offset `0x0C00` of the active bank) to Virtual Memory Address **`0x18000000`**.
* **VMA Conversion Formula (OTA Bank 0):**
```
  VMA = 0x17FFF400 + File Offset
  File Offset = VMA - 0x17FFF400
```

##### 1 MB SPI Flash Layout

| Flash Offset Range      | Size                  | Mapped VMA                  | Region & Function                                                                                                         |
| :---------------------- | :-------------------- | :-------------------------- | :------------------------------------------------------------------------------------------------------------------------ |
| `0x000000` – `0x000BFF` | 3,072 B (`0x0C00`)    | `0x17FFF400` – `0x17FFFFFF` | **OTA Bank 0 Boot Header (`0x5A69`)**: Magic, load/entry addresses, payload length, CRC-16s, SPI/FW metadata.             |
| `0x000C00` – `0x06040F` | 391,184 B (`0x5F810`) | `0x18000000` – `0x1805F80F` | **OTA Bank 0 Code Payload (`run_addr: 0x0`)**: Active XIP application firmware.                                           |
| `0x07D000` – `0x07DFFF` | 4,096 B (`0x1000`)    | —                           | **Factory License Sector 1**: Stores 32-byte MAC-derived XOR license string.                                              |
| `0x080000` – `0x0E040F` | 394,256 B (`0x60410`) | `0x18000000` – `0x1805F80F` | **OTA Bank 1 (`run_addr: 0x80000`)**: Dual-bank ping-pong mirror slot; XIP remaps `0x080000` to `0x18000000` when active. |
| `0x0FD000` – `0x0FDFFF` | 4,096 B (`0x1000`)    | —                           | **Factory License Sector 2**: Mirror 12-byte/32-byte MAC license string (e.g., `"b816a8ecdd5d"`).                         |
| `0x0FE000` – `0x0FEFFF` | 4,096 B (`0x1000`)    | —                           | **`syscfg` Ping-Pong Sector A**: Binary `sys_config` header + persistent JSON configuration.                              |
| `0x0FF000` – `0x0FFFFF` | 4,096 B (`0x1000`)    | —                           | **`syscfg` Ping-Pong Sector B**: Alternating wear-leveled copy of `syscfg` (`"factory": false`, MAC, Wi-Fi credentials).  |

---

#### 2. Boot Header (`0x5A69`) & Checksum Structure

Located at file offset `0x000000` (and mirrored at `0x080000` following an OTA update):

| Offset | Size | Example Value            | Field & Validation Rule                                                                                               |
| :----- | :--- | :----------------------- | :-------------------------------------------------------------------------------------------------------------------- |
| `0x00` | 2 B  | `0x5A69` (`69 5a`)       | Taixin Boot / OTA Magic (`23145`).                                                                                    |
| `0x04` | 4 B  | `0x18000000`             | XIP Load Address.                                                                                                     |
| `0x08` | 4 B  | `0x18000000`             | XIP Entry Point.                                                                                                      |
| `0x0C` | 4 B  | `0x00000C00` (3,072 B)   | Boot header length (`hdr_len`).                                                                                       |
| `0x10` | 4 B  | `0x0005F810` (391,184 B) | Code payload length (`code_len`). Total image size = `hdr_len + code_len` = **`0x60410` (394,256 B)**.                |
| `0x14` | 2 B  | `0x6D0D` (`0d 6d`)       | **Code Payload CRC-16**: Modbus CRC-16 (`init=0xFFFF`, `poly=0xA001`) over `[0x0C00 : 0x60410]`.                      |
| `0x1B` | 1 B  | `0x00`                   | Encryption flag (`bit 2`): `0` = unencrypted (`"Not encrypt firmware"`), bypassing OTP customer-ID decryption.        |
| `0x1E` | 2 B  | `0x9971` (`71 99`)       | **Boot Header CRC-16**: Modbus CRC-16 over header bytes `[0x00 : 0x1E]` (must be computed *after* `0x14` is updated). |
| `0x20` | 1 B  | `0x01`                   | SPI Info header marker (checked by `0x1802a66c`).                                                                     |
| `0x6A` | 1 B  | `0x02`                   | Firmware Info header marker (checked by `0x1802a66c`).                                                                |
| `0x78` | 2 B  | `0x8410` (33,808)        | `ota_version` counter; ROM boots whichever bank (`0x000000` or `0x080000`) has the higher valid `ota_version`.        |

---

#### 3. Decompiled Firmware Subroutines

| VMA          | File Offset | Symbol / Role              | Behavior & Implementation Details                                                                                                                                                                                                                                    |
| :----------- | :---------- | :------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `0x18004908` | `0x005508`  | `ota_flash_init`           | Reads total flash size (`0x100000`) from `flash0` (`0x20000180 + 0x20`), shifts right by 1 (`0x80000`), and defines Partition 0 (`0x000000`) and Partition 1 (`0x080000`).                                                                                           |
| `0x18004920` | `0x005520`  | `factory_mode_scan`        | Executes at boot when JSON `"factory": true`; pauses normal camera startup and scans 50 times for factory router `"ML_2.4G"`.                                                                                                                                        |
| `0x18004b84` | `0x005784`  | `wifi_mac_apply`           | Reads 6-byte MAC from `syscfg` RAM (`0x2000077e`); if non-zero, overrides the hardware eFuse MAC.                                                                                                                                                                    |
| `0x18004d00` | `0x005900`  | `calc_mac_license`         | Takes 6-byte MAC (`r0[0..5]`), runs a 140-round XOR/add/sub byte-scrambling loop (`0x18004d26`–`0x18004d5e`), and formats a 12-char hex license string.                                                                                                              |
| `0x18004d90` | `0x005990`  | `verify_mac_license`       | Reads flash `0x07D000` (`250 << 11`) and `0x0FD000` (`253 << 12`), compares against `calc_mac_license`, and returns `1` (valid) or `0` (locked) at `0x18004e04` (`03 64` = `mvcv r0`). Patching `0x005A04` to `01 30` (`movi r0, 1`) bypasses the check permanently. |
| `0x18004e10` | `0x005A10`  | `provision_mac_license`    | Self-healing provisioner: computes license from `0x2000077e`, writes 32 bytes to `0x07D000` and `0x0FD000`, and clears the stream-lock flag (`bit 2` of `0x200036cc`).                                                                                               |
| `0x18004fcc` | `0x005BCC`  | `set_board_info_save`      | Updates cJSON tree at `0x20003e08`, serializes to `0x20000815`, and commits `syscfg` to `0x0FE000` / `0x0FF000`.                                                                                                                                                     |
| `0x18005148` | `0x005D48`  | `sync_efuse_mac`           | Reads silicon eFuse MAC (`0x18025c64`) into `0x2000077e` and updates JSON `"mac"`.                                                                                                                                                                                   |
| `0x1801053c` | `0x01113C`  | `ota_upgrade` (TCP `8060`) | Persistent TCP server accepting OTA handshakes and streaming chunks to `libota_write_fw`.                                                                                                                                                                            |
| `0x18010654` | `0x011254`  | `ota_server_init`          | Binds TCP socket on port **`8060`** (`0x1F7C`) and spawns the `ota_upgrade` task.                                                                                                                                                                                    |
| `0x18010778` | `0x011378`  | `jpeg_stream_init`         | Reads `syscfg` parameters, initializes DVP/CSI (`640x480`), and opens `rtp-jpeg` (`mj1`) on UDP `8032`.                                                                                                                                                              |
| `0x18017bfc` | `0x0187FC`  | `set_camera_resolution`    | Maps `(width, height)` presets (`640x480 -> 3`, `1280x720 -> 4`, etc.) and calls `csi_dvp_size_set` (`0x1800f060`).                                                                                                                                                  |
| `0x18025530` | `0x026130`  | `ota_inc_version_crc`      | Increments `ota_version` (`+0x78`), updates header fields `+0x70..+0x73`, and recomputes FW Info CRC-16 (`+0x81..+0x82`).                                                                                                                                            |
| `0x1802a6f0` | `0x02B2F0`  | `fwinfo_check_customer_id` | Validates `0x5A69` header (`+0x00` or `+0x100`) and checks `byte[0x1B] & 4` encryption flag.                                                                                                                                                                         |
| `0x1802a8d0` | `0x02B4D0`  | `libota_write_fw`          | Erases target bank, writes chunks with 256-byte page read-back verification (`memcmp`), and commits the `0x5A69` magic only after the final byte is verified (power-loss protection).                                                                                |

---

#### 4. Network Protocols & Control Commands

##### Wi-Fi OTA Protocol (TCP Port `8060`)

- **24-Byte Start Command (`0x180105a6`):**
   * `uint16_le` at `[0..1]` = `0x9999`, `uint16_le` at `[2..3]` = `0x2000` (`8192`), remaining 20 bytes `0x00`.
- **201-Byte Firmware Header (`0x180105c8`):**
   * Unaligned `uint32_le` at `[1..4]` = `file_size` (`394256` = `0x60410`); `[9..200]` = null-terminated ASCII filename.
- **Chunked Data Stream (`0x18010492`):**
   * Repeated packets consisting of an **8-byte header** (`uint16_le chunk_idx`, `uint16_le total_chunks`, `uint32_le chunk_len <= 1460`) followed immediately by `chunk_len` raw firmware bytes.
- **24-Byte Completion Reply (`0x1801060a`):**
   * `uint32_le` at `[8..11]` = **`0x00000000`** on success (followed by automatic reboot in 1 s via `0x18013bd8`), or `0x0001FFFF` on error.

##### Control & Provisioning Commands (UDP Port `50000`)

All UDP control packets use a 24-byte header (`99 99 <cmd> 10 d4 04 ...`) with an 8-bit XOR checksum (`0x18013c34`) for variable-length JSON payloads:

| Command ID        | Header Prefix | Handler VMA  | Function                                                                                                                                            |
| :---------------- | :------------ | :----------- | :-------------------------------------------------------------------------------------------------------------------------------------------------- |
| `0x02` (`0x1002`) | `99 99 02 10` | `0x180123ce` | Returns hardcoded XIP constants `0x0003AE32` (`[8..11]`) and `0x000DB7B9` (`[16..19]`).                                                             |
| `0x08` (`0x1008`) | `99 99 08 10` | `0x1801219c` | Sets camera sensor DVP resolution via `0x18017bfc`.                                                                                                 |
| `0x16` (`0x1016`) | `99 99 16 10` | —            | LED brightness control; setting bytes `[16..19] = 0` (`saveToFlash = false`) updates GPIO in RAM without stalling XIP flash.                        |
| `0x17` (`0x1017`) | `99 99 17 10` | `0x18012526` | Polls device telemetry (battery mV/%, temperature, status flags).                                                                                   |
| `0x5A` (`0x105A`) | `99 99 5A 10` | `0x18012572` | Reads hardware silicon eFuse MAC into `syscfg` and saves to flash (`0x18005148` + `0x18004980`).                                                    |
| `0x60` (`0x1060`) | `99 99 60 10` | `0x1801257c` | `CMD_GET_BOARD_INFO`: Returns current `syscfg` JSON string.                                                                                         |
| `0x61` (`0x1061`) | `99 99 61 10` | `0x18012478` | `CMD_SET_BOARD_INFO`: Accepts JSON payload (`[8..11]` = XOR checksum, `[12..15]` = length), updates `syscfg`, and saves to `0x0FE000` / `0x0FF000`. |
| `0x64` (`0x1064`) | `99 99 64 10` | `0x18012758` | Provisions MAC license sectors (`0x07D000` & `0x0FD000`) and unlocks UDP `8032` video/gyro streaming (`0x18004e10`).                                |

---

#### 5. Hardware Peripherals & Boot Defaults

* **Image Sensor:** **BYD `BF20A6`** (I2C ID `0x20`, preset table index `9`, `640x480` @ `24 MHz` MCLK, 364 init registers at `0x180537a0`).
* **IMU (Gyro/Accelerometer):** I2C device ID `0x11` (index `1`, 18 init registers), packed into the 24-byte `0x66` header of UDP port `8032` MJPEG packets.
* **Wireless:** 2.4 GHz Wi-Fi (AP default `192.168.0.10`, Channel 11, SSID `AIR-ES-<last6mac>`) + BLE advertising (`has_ble: true`).
* **Ghidra Import Settings:** Language `csky:LE:32:abiv2`, Base Address `0x17FFF400`, Length `0x60410` (or File Offset `0x0C00`, Length `0x5F810`, Base Address `0x18000000`).


## Device Reconfiguration

These earcams seem to run a unified RTOS which can be reconfigured to be operated on multiple devices like Smart cameras, Baby monitors, Kids camera etc.. 
By default, there is no way to reconfigure the device inside the provided android/ios apps. It simply connects to the camera's AP and listens to the video stream on a hardcoded UDP port. The following section will reveal all the hidden configuration and explains how to reconfigure your device.

---

### 1. Non-Volatile Configuration Storage (`syscfg` & License Sectors)

Device settings, wireless credentials, and hardware activation flags reside in the upper sectors of the 1 MB (`0x100000`) SPI flash, completely isolated from the firmware code partitions (`0x000000` and `0x080000`):

| Flash Offset            | Size | Purpose                                                                                          | Persistence Across OTA |
| :---------------------- | :--- | :----------------------------------------------------------------------------------------------- | :--------------------- |
| `0x07D000` – `0x07DFFF` | 4 KB | **Factory License Sector 1**: 32-byte MAC-derived XOR license block.                             | Preserved              |
| `0x0FD000` – `0x0FDFFF` | 4 KB | **Factory License Sector 2**: Mirror 12-byte/32-byte MAC license block (e.g., `"b816a8ecdd5d"`). | Preserved              |
| `0x0FE000` – `0x0FEFFF` | 4 KB | **`syscfg` Ping-Pong Sector A**: Binary `sys_config` header (`0x53B71234`) + active JSON config. | Preserved              |
| `0x0FF000` – `0x0FFFFF` | 4 KB | **`syscfg` Ping-Pong Sector B**: Wear-leveled alternating copy of `syscfg`.                      | Preserved              |

#### Key `syscfg` JSON Parameters

* `"factory"` (`bool`): When `true`, pauses normal startup and scans 50 times for factory test router `"ML_2.4G"`. Must be `false` for normal camera/gyro streaming.
* `"wifi_mode"` (`int`): `0` = AP Mode (`192.168.0.10`, SSID `AIR-ES-<last6mac>`), `2` = STA Mode (connects to external router).
* `"sta_ssid"` / `"sta_key"` (`string`): Target router SSID and WPA2 passphrase when `"wifi_mode": 2`.
* `"mac"` (`string`): 12-character hex MAC address overriding the silicon eFuse MAC if non-zero.
* `"has_ble"` (`bool`): Enables BLE advertising (`0x2B11` GATT service) alongside Wi-Fi.
* `"cam_brightness"` (`int`): Camera sensor exposure/brightness level (`-1` = auto/default, `0`–`100` = manual).

---

### 2. Method A: Reconfiguration via Wi-Fi UDP (Port `50000`)

All UDP control packets target `<DEVICE_IP>:50000` (default `192.168.0.10` in AP mode) and begin with a **24-byte command header** (`99 99 <cmd_lo> 10 d4 04 ...`). Variable-length JSON payloads are appended starting at byte offset `24`, validated by an **8-bit XOR checksum** (`0x18013c34`) stored at header offset `8..11` and payload byte length stored at `12..15`.

#### UDP Control & Provisioning Command Map

| Command           | Header Prefix | Handler VMA  | Operation                                                                                                                          |
| :---------------- | :------------ | :----------- | :--------------------------------------------------------------------------------------------------------------------------------- |
| `0x08` (`0x1008`) | `99 99 08 10` | `0x1801219c` | Sets DVP camera capture resolution (`640x480`, `1280x720`, etc.).                                                                  |
| `0x16` (`0x1016`) | `99 99 16 10` | —            | LED control; setting bytes `[16..19] = 0` (`saveToFlash = false`) updates GPIO in RAM without stalling XIP flash.                  |
| `0x5A` (`0x105A`) | `99 99 5A 10` | `0x18012572` | Reads hardware silicon eFuse MAC (`0x18025c64`) into `syscfg` and saves to flash.                                                  |
| `0x60` (`0x1060`) | `99 99 60 10` | `0x1801257c` | **`CMD_GET_BOARD_INFO`**: Reads and returns the active `syscfg` JSON string.                                                       |
| `0x61` (`0x1061`) | `99 99 61 10` | `0x18012478` | **`CMD_SET_BOARD_INFO`**: Parses appended JSON payload, updates cJSON tree, and commits `syscfg` to `0x0FE000`/`0x0FF000`.         |
| `0x64` (`0x1064`) | `99 99 64 10` | `0x18012758` | **`PROVISION_LICENSE`**: Computes MAC license (`0x18004d00`), writes to `0x07D000` & `0x0FD000`, and unlocks UDP `8032` streaming. |

#### Wi-Fi Provisioning & Reconfiguration Flow

1. **Sync Hardware eFuse MAC (`cmd 0x5A` — optional for cloned boards):** Reads the chip's unique silicon MAC into `syscfg` (`0x2000077e`) and updates the `"mac"` field.
2. **Generate & Burn MAC License (`cmd 0x64`):** Computes the scrambled XOR license key from the active MAC address, writes 32 bytes to `0x07D000` and `0x0FD000`, and clears the stream-lock bitflag (`bit 2` of `0x200036cc`) to enable UDP port `8032` video/gyro transmission.
3. **Update `syscfg` Parameters (`cmd 0x61`):** Sends a null-terminated JSON string (e.g., `{"factory":false,"has_ble":true,"cam_brightness":-1}` or `{"wifi_mode":2,"sta_ssid":"...","sta_key":"..."}`) along with its 8-bit XOR checksum and length in the 24-byte header, committing the updated configuration to `0x0FE000` / `0x0FF000`.
4. **Verify Configuration (`cmd 0x60`):** Queries `CMD_GET_BOARD_INFO` to confirm the persisted JSON state.





---

### 3. Method B: Reconfiguration via Bluetooth Low Energy (BLE)

When `"has_ble": true` is active in `syscfg`, the TXW816 exposes a vendor GATT service used for out-of-band Wi-Fi provisioning (switching between AP and STA modes) and device diagnostics without requiring an active Wi-Fi connection.

#### BLE GATT Service & Framing Specification

* **Write Characteristic UUID:** `0x2B11` (Write Without Response / Write)
* **Notify Characteristic UUID:** `0x2B10` (Device responses & status notifications)
* **MTU Chunking Protocol:** Because the default BLE ATT MTU is 23 bytes (20-byte payload limit), larger commands (such as STA SSID/password payloads) are split into sequential 20-byte frames by the client and reassembled in the firmware's BLE RX buffer before passing to the command parser.
* **Frame Structure & Checksum:**
  * Uses the same `0x99 0x99` command framing and **8-bit XOR checksum** (`0x18013c34`) as the UDP dispatcher.
  * When provisioning Wi-Fi STA credentials over BLE (`cmd 0x61` with `{"wifi_mode":2,"sta_ssid":"...","sta_key":"..."}`), the firmware saves the updated `syscfg` to `0x0FE000` / `0x0FF000` and triggers a soft reboot (`0x18013bd8`) to associate with the target router.
---

### 4. Method C: Firmware & Default Template Updates via Wi-Fi TCP OTA (Port `8060`)

When modifying firmware instructions or default fallback templates in `earcam2.bin`, the dual-bank OTA server (`0x1801053c`) allows wireless flashing to the inactive bank (`0x000000` or `0x080000`) while preserving `syscfg` and license sectors:

1. **Image Preparation & Nested CRC-16:** Slice the binary to exact `hdr_len + code_len` (`0x60410` / `394,256` bytes). If any byte in `[0x0C00 : 0x60410]` was patched, recalculate the Code Payload Modbus CRC-16 (`0x14`) first, then recalculate the Boot Header Modbus CRC-16 (`0x1E`) over `[0x00 : 0x1E]`.
2. **Handshake & Streaming (`TCP 8060`):** Send the 24-byte start command (`99 99 00 20 ...`), the 201-byte firmware header (containing total byte length and filename), and sequential `<= 1460`-byte chunks prefixed with an 8-byte chunk header (`chunk_idx`, `total_chunks`, `chunk_len`).
3. **Atomic Commit & Reboot:** Once the final chunk passes 256-byte read-back verification, the firmware increments `ota_version`, writes the `0x5A69` magic header to the alternate bank, returns status `0x00000000`, and reboots after 1 second.



---

### 5. Hardware Recovery & Cloning Matrix

| Scenario                                                       | Recommended Method                                       | Notes                                                                                                                                                                                                                                                                                                   |
| :------------------------------------------------------------- | :------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Update firmware on an operational camera**                   | `wifi_ota.py` (TCP `8060`)                               | Alternates `OTA_NUM` (`0` $\leftrightarrow$ `1`), increments `ota_version`, and preserves `syscfg` and MAC license sectors.                                                                                                                                                                             |
| **Switch between AP and STA Wi-Fi modes**                      | UDP `cmd 0x61` or BLE `0x2B11`                           | Updates `wifi_mode`, `sta_ssid`, and `sta_key` in `0x0FE000` / `0x0FF000`.                                                                                                                                                                                                                              |
| **Reset forgotten STA credentials / unreachable IP (offline)** | **Hold Power button for 6 seconds**                      | Wipes `syscfg` (`0x0FE000`–`0x0FFFFF`) and reboots into default AP mode (`192.168.0.10` / `192.168.10.x`). Preserves OTA banks and MAC license sectors (`0x07D000` & `0x0FD000`). *(Note: On `earcam2.bin`, fallback JSON sets `"factory": true`, requiring `cmd 0x61` to restore `"factory": false`.)* |
| **Recover stream/gyro after a trimmed CK-Link flash**          | `wifi_provision.py` (`cmd 0x64` + `0x61`)                | Regenerates MAC license at `0x07D000` & `0x0FD000` and sets `"factory": false` over Wi-Fi.                                                                                                                                                                                                              |
| **Provision a brand-new / cloned board with unique MAC**       | UDP `cmd 0x5A` $\rightarrow$ `0x64` $\rightarrow$ `0x61` | Syncs silicon eFuse MAC (`0x5A`), burns matching MAC license (`0x64`), and exits factory mode (`0x61`).                                                                                                                                                                                                 |
| **Unbrick a failed boot / invalid CRC flash**                  | CK-Link full 1 MB flash (`0x000000`–`0x0FFFFF`)          | Must flash untrimmed 1 MB image (or recalculate nested CRC-16s at `0x14` & `0x1E` before flashing).                                                                                                                                                                                                     |
---

## Reference Implementation 

### Configuration via Wifi & BLE: [`wifi_ble_configurator.py`](./Scripts/wifi_ble_configurator.py)

- `Wifi_ble_configurator.py` can be used to generate the necessary packets for configuring device SSID, Password and Operation Mode. 
- It can generate packets for both Wi-Fi and BLE modes. Sending commands over Wi-Fi is quite easy once you've connected to the camera's AP (or once it has connected to your AP, if it's already operating in mode 2).
- BLE, on the other hand, is a bit harder depending on your setup. If you're on Android/iOS, you can simply use the nRF Connect app and send 20-byte packets over the 0x2B11 UUID. The PC version of nRF Connect, however, relies on an external nRF device for communication rather than the computer's built-in Bluetooth. BlueZ's GATT client (bluetoothd) also failed to write, due to a bug in the camera's firmware — it replies with an error when BlueZ sends opcode 0x03. As a workaround, I had Claude write a Qt application that bypasses BlueZ's GATT client and speaks ATT directly over an L2CAP socket. It answers the device's MTU request, ignores the stray error response, and performs service, characteristic, and descriptor discovery itself.

#### Configuration over Wifi
For Wifi, The script generates a one-liner python code that can be directly copy-pasted into the terminal for configuration. Use argument `-h` for help/examples.
```sh
python3 wifi_ble_configurator.py udp --wifi-mode 2 --sta-ssid "Test_router_2_4G" --sta-key "test@1234" --ip 192.168.0.10
=== UDP Port 50000 (cmd 0x61 CMD_SET_BOARD_INFO) ===
JSON Payload  : {"wifi_mode":2,"sta_ssid":"Test_router_2_4G","sta_key":"test@1234"}
XOR Checksum  : 0x48 (72)
---------------------------------------------------------
1. Send Config One-Liner:
   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex("99996110d40400004800000043000000e2b817c9652163727b22776966695f6d6f6465223a322c227374615f73736964223a22546573745f726f757465725f325f3447222c227374615f6b6579223a22746573744031323334227d00"), ("192.168.0.10", 50000)); print(s.recvfrom(1024)[0].hex())'

2. Reboot Camera One-Liner (cmd 0x58, or power-cycle manually):
   python3 -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.sendto(bytes.fromhex("99995810d40400000200000000000000e2b817c965216372"), ("192.168.0.10", 50000))'

```
#### Configuration over BLE

Configuration via BLE makes sense when the user does not want to disconnect from their router and connect to the camera's AP. Sending configuration over BLE will change the default AP mode to STA mode, letting the camera connect to your router's access point.

```sh
python wifi_ble_configurator.py ble --ssid "Test_router_2_4G" --password test@1234 --mode 2
=== BLE Characteristic 0x2B11 (Handle 8) Provisioning ===
Mode          : 2 (WPA2 STA)
ASCII Payload : 0,Test_router_2_4G,test@1234
XOR Checksum  : 0x41
Inner Length  : 32 bytes (2 BLE writes)
---------------------------------------------------------
NOTE: If a previous write failed mid-way, write '00FF' first to reset offset=0.

Packet #1 (20 bytes) -> Paste in nRF Connect (0x2B11):
  200020011C302C546573745F726F757465725F32
Packet #2 (16 bytes) -> Paste in nRF Connect (0x2B11):
  20125F34472C74657374403132333441

```

![BLE_ATT_GUI](./Pics/Bluetooth_ATT_GUI_Screenshot.png)
[`BLE_ATT_GUI.py`](./BLE_ATT_GUI/ble_client2.py)

### wifi OTA Update: [`wifi_ota.py`](./Scripts/./wifi_ota.py)

```sh
python wifi_ota.py ../Firmware_dump/airlook_patched_ota.bin 
[*] Input dump size   : 394256 bytes (385.0 KB)
[*] Header Magic      : 0x5A69 (expect 0x5A69)
[*] Header + Code Len : 0xC00 (3072 B) + 0x5F810 (391184 B) = 0x60410 (394256 B)
[*] Flags             : byte[0x20]=1 (expect 1), byte[0x6A]=2 (expect 2), encrypted=False, ver=33808
[*] Header CRC16      : 0xBD77 (expected 0xBD77)
[*] Code Payload CRC16: 0xDAF8 (expected 0xDAF8)
[+] Image verified! Sliced exact 394256 bytes (0x000000..0x060410) for OTA.
[*] Connecting to 192.168.0.10:8060 (TCP)...
[1/3] Sending 24-byte OTA Start Command (99 99 00 20 ...)...
[2/3] Sending 201-byte Firmware Header (size=394256, name='airlook_patched_ota.bin')...
[3/3] Streaming 394256 bytes in 271 chunks (1460B max)...
    -> Chunk 271/271 (394256/394256 B, 100.0%)
[*] All chunks sent in 5.9s. Waiting for 24-byte completion status...
[+] Camera reply: 999900200000000000000000000000000000000000000000 (status=0x00000000)
[+] Camera reply: 999900200000000000000000000000000000000000000000 (status=0x00000000)
[+] SUCCESS! Camera reported 'OTA: Upgrade ok ###' (status=0x00000000) and is rebooting in 1s!

```
## Security & Practical Risk Assessment

While reverse-engineering the TXW816 firmware reveals several unauthenticated network interfaces, the **practical real-world risk is low** when the device is used as intended—a short-duration, battery-powered local otoscope operating in its default Access Point (AP) mode.

### Key Observations (Default AP Operation)

* **Open Local Wi-Fi & Stream (`UDP 8032` / `50000`):** In default AP mode (`wifi_mode: 0`), the hotspot (`AIR-ES-xxxxxx` / `iTiMO-xxxxxx`) is unencrypted and streams cleartext MJPEG frames over UDP port `8032`. For an ear-inspection camera, passive sniffing carries negligible privacy impact.
* **Unauthenticated OTA & Config (`TCP 8060` / `UDP 50000`):** Both the firmware update socket (`TCP 8060`) and board configuration commands (`UDP 50000`) lack authentication, relying only on CRC-16 and 8-bit XOR checksums. While convenient for development and custom modding, a nearby attacker could theoretically alter settings or flash modified firmware during the brief window the AP is active.
* **Persistent BLE Provisioning (`0x2B11`):** BLE advertising remains active even if the user switches the camera into Station (STA) mode (`wifi_mode: 2`). In STA mode, an adjacent attacker could use unauthenticated BLE writes (`0x2B11`) or UDP `cmd 0x60` (`CMD_GET_BOARD_INFO`) on the local LAN to extract stored router credentials (`sta_ssid` / `sta_key`) or hijack the Wi-Fi connection.

### Optional Hardening (If Using STA Mode)

For standard AP usage, no changes are necessary. If connecting the camera to a home router via STA mode (`wifi_mode: 2`), disable BLE (`{"has_ble":false}` via `cmd 0x61`) after provisioning and place the device on an isolated guest/IoT Wi-Fi network so local LAN clients cannot query `cmd 0x60` for router credentials.

## Android App Usage
The Android app is a simple Kotlin implementation based on all the findings above. It doesn't require any sensitive permissions and is quite flexible for reconfiguration.

### Features
- No location or network permission required.
- Editable IP address, ports, and packet headers for cross-compatibility.
- Accelerometer and LED control.
- Includes telemetry info.
- Supports both rectangular (full-screen) and circular (cropped) views.
- Allows recording and image capture at native resolution (640 x 480).

### Usage
- To use the app, the minimum requirement is knowing the camera's IP address. By default, in AP mode, these cameras will have either 192.168.0.10 or 192.168.1.10. To be certain, you can use an Android app like Network Analyzer to find the camera's IP — it's normally listed as an `lwip` device.
- Click the Cfg button to open the settings, change the default IP in the Camera IP Address field, then scroll down and press Save.
- The app should start streaming along with telemetry stats. If not, it means other settings need tweaking. You can identify the UDP ports using tools like PCAPdroid.
- If you're comfortable with hardware hacking, you can flash the provided binaries, and the default app settings will work. (This assumes the hardware is identical — make sure to check the UART logs to identify the camera's I2C address, and always back up the device firmware before flashing.)

<p float = "left">
  <a href="https://youtu.be/y-1sKfKt5oQ">  <img src="./Pics/App_demo_screenshot.png" width = "49%" style="margin-right: 20px;" /></a>
  <a href="https://youtu.be/TexEsqElvrM"> <img src="./Pics/App_capture_demo.png" width="40%" /></a> 
  <i>&nbsp &nbsp &nbsp &nbsp &nbsp &nbsp App usage and Native capture demo clips</i>.
</p>

## TODO: Make camera work with OpenTXW81x 
Currently the device can run the opentxw81x firmware but needs to look into the camera support

## References

- Elektroda forum posts
  - https://www.elektroda.com/rtvforum/viewtopic.php?p=21600275#21600275 (Taixen TXW816-810 based Otoscopes: UART Logs, PCB Pinout, Firmware dump)
  - https://www.elektroda.com/rtvforum/topic4033757.html#20946310 (using mini 1080p wifi camera without the app)
  - https://www.elektroda.com/news/news4123724.html (guide on windows Debugserver for csky devices)
  - https://www.elektroda.com/rtvforum/topic4120455.html (stm32 blue-pill ck-link guide)

- Git repos
  - https://github.com/divadiow/txw81xcam/tree/main (contains taixin 81x sdk along with algorithm files)
  - https://github.com/Taixin-Semiconductor/XuanTie-CSKY-Toolchains (csky toolchain contains debug server and tools for analysing csky elf files)
  - https://github.com/openshwprojects/FlashTools/tree/main/C-SKY (contains flash tools)
  - https://github.com/Taixin-Semiconductor/XuanTie-DebugServer (Xuantie-Debug server)
  - https://github.com/openshwprojects/OpenBK7231T_App (OpenTXW81x)

- Xuantie community downloads (needs login)
  - https://www.xrvm.cn/community/download?id=4453644425750450176 (Debug-server)
  - https://www.xrvm.cn/community/download?id=4478329920585535488 (CDK)


## Disclaimer

This project is for educational/research purposes on hardware I legally own. Any vulnerabilities found are documented for defensive/informational purposes. This repository does not endorse unauthorized access to devices you do not own or lack permission to test.

