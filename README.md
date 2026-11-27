WIP..
To be added
1. Configuration steps
2. Firmware findings
3. Credits
4. uart logs

# [TXW816 Based Otoscope] — Hardware/Software Reverse Engineering

> Reverse engineering the Taixen TXW816 based MO-Link IP camera otoscope for enabling custom configuration

## Table of Contents
- [Overview](#overview)
- [Device Information](#device-information)
- [Hardware Findings](#hardware-findings)
- [Interface / Debug Logs](#interface--debug-logs)
- [Firmware Extraction Process](#firmware-extraction-process)
- [Firmware Analysis / Decompiled Findings](#firmware-analysis--decompiled-findings)
- [Device Reconfiguration](#device-reconfiguration)
- [Vulnerabilities / Observations](#vulnerabilities--observations)
- [Repository Structure](#repository-structure)
- [Timeline / Changelog](#timeline--changelog)
- [References](#references)
- [Disclaimer](#disclaimer)

---

## Overview

I recently came across these cheap Wi-Fi-based otoscope cameras, which seemed like a bargain purely in terms of hardware performance. Although the actual functionality delivered by the product claims is somewhat underwhelming, its low price point (350–400rs / $3-$4) makes it justifiable.

These cameras are designed for ear wax removal and are intended to be used inside the ear canals. I am not here to judge whether it is safe to put it in your ear or not; I am purely interested in evaluating the hardware and software components.

## Device Information

| Field             | Value                                                  |
| ----------------- | ------------------------------------------------------ |
| brand / model     | AIR-ES (some devices also identify as iTiMo)           |
| Manufacturer      | MoLink Technology                                      |
| Wifi mode         | AP mode (default), STA mode (requires reconfiguration) |
| Hardware version  | 1.0.0                                                  |
| PCB markings      |                                                        |
| Main SoC          | Taixen TXW816                                          |
| Flash/EEPROM chip | built-in SPI flash                                     |
| RAM               |                                                        |
| Connectivity      | Wi-Fi/BLE                                              |
| OS/SDK base       | Rhino? RTOS / hgSDK-v2.5.1.7-31060                     |



## Tools 

**Hardware**
- CP2102 USB-UART for UART interface.
- STM32F103 dev board running cjacker's cklink port (link here)for firmware dumping.
- Pi HQ Camera with 100x lens for close-up captures.

**Software**
- LLM's (Gemini:Argon and Calude:Sonnet 5) to handle most of the debugging, script generation and app creation.
- Ghidra (version 12.2 with CSKY addon) link here

## Hardware Findings and Teardown

I was able to obtain two different versions of these ear cameras. The first unit, labeled "iTiMo", was sacrificed specifically for sensor teardown. Following that, I acquired two more cameras labeled "AIR-ES"—which were even cheaper.

#### Teardown Instructions
- First, pry off the power button as it prevents the internals from sliding out.
- After that, either pry off the bottom cover or push the camera shaft to slide out the internal chassis.
- Some units have screw that holds pcb onto the chassis, unscrew it for debug access.
- Its also good idea to remove the camera flex to prevent any damage to the camera unit.
- You will then be greeted with all the useful debug test points, including UART and C-LINK.
- If you want to go further and remove the camera unit from the metal tube, it can be easy or impossible depending upon the model. Try to remove small drop of hot glue on the bottom of the tube and try pulling the flex carefully. If the module slides down, then your good. If not, it might require extra tools.

itiMo and Air front pic

The AIR-ES version is clearly optimized for cost efficiency, and its hardware reflects those cost reductions in several ways. For example: while the battery connector in iTiMo uses a JST connector, the AIR-ES has tabs on lithium cells welded directly to the PCB. Additionally, iTiMo uses a less common two-sided FFC connector, whereas the AIR-ES utilizes a 23-position single-sided FFC connector. Finally, they employ different accelerometers: iTiMo uses STM's 3x3 mm LIS3DH sensor, while the AIR link uses a different 2x2 mm accelerometer component (possibly SC7A20, according to Claude, based on its I2C address).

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




These are all of the hardware dissimilarities. Both models appear to use the same DVP camera sensor: BYD BF20A6 (I am not 100% certain; this was a guess from Claude based on the I2C address. However, reverse searching the part number reveals multiple Chinese OEM manufacturers advertising otoscopes that use the same sensor, and the silkscreen on iTiMo's FFC also gives some validation).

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


## Interface / Debug Logs

Store raw logs under `/logs/` and summarize key findings here.

### UART Boot Logs 
<details>
<summary><b>Single press </b></summary>

```
[0]40 00 97 00 a8 43 12 a0
03:24:25:020 -> [0]28 e0 00 00 00 00 00 00
03:24:25:020 -> [0]00 00 00 00 00 00 00 00
03:24:25:021 -> [0]08 17 68 09 b6 87 56 47
03:24:25:021 -> [0]86 a5 89 77 64 67 00 00
03:24:25:021 -> [0]80 00 b2 02 a0 1d 00 00
03:24:25:022 -> [0]00 1d 00 00 07 02 00 00
03:24:25:022 -> [0]00 00 00 00 07 10 05 00
03:24:25:022 -> [0]00 00 00 40 00 00 00 00
03:24:25:023 -> [0]00 00 00 00 00 00 00 ee
03:24:25:023 -> [0]fa d1 c1 18 8c 21 00 02
03:24:25:023 -> [0]10 00 02 00 dc 0d 06 07
03:24:25:023 -> [0]02 04 03 03 0f e0 06 08
03:24:25:024 -> [0]08 00 0c 06 08 1f 00 17
03:24:25:024 -> [0]00 02 b0 00 00 00 00 08
03:24:25:024 -> [0]00 00 00 00 00 f1 03 00
03:24:25:025 -> [0]f0 3c 0f
03:24:25:025 -> [0]validity: 1676400d
03:24:25:025 -> [0][OTA_MSG] OTA_NUM:0  ota_version:31060       run_addr:0
03:24:25:026 -> [0]PMUCON7=00000000
03:24:25:026 -> 
03:24:25:026 -> ** hgSDK-v2.5.1.7-31060, app-0, build time:Dec  2 2024 10:00:49 **
03:24:25:027 -> **   libcore v2.5.1.7-31060, build time:Oct 21 2024 15:58:12
03:24:25:027 -> **   libnetutils v2.5.1.7-31060, build time:Oct 21 2024 15:58:27
03:24:25:028 -> **   libcommon v2.5.1.7-31060, build time:Oct 21 2024 15:58:17
03:24:25:029 -> **   libosal v2.5.1.7-31060, build time:Oct 21 2024 15:58:12
03:24:25:029 -> **   libatcmd v2.5.1.7-31060, build time:Oct 21 2024 15:58:18
03:24:25:030 -> **   liblmac v2.5.1.7-31060, build time:Oct 21 2024 15:58:42
03:24:25:031 -> **   libwifi v2.5.1.7-31060, build time:Oct 21 2024 15:58:52
03:24:25:031 -> ------------------------------------------------------------------
03:24:25:032 -> [0] ------- system restart fault -----------
03:24:25:033 -> [0][soft_reset]
03:24:25:033 -> [0] ------- lvd fault -----------
03:24:25:033 -> [0] ---------------------------------------
03:24:25:034 -> [1]freemem:160592
03:24:25:034 -> [1]custom_mem_init:2000da7c
03:24:25:035 -> [1]custom mem sram:73728
03:24:25:035 -> [2]skbpool init, total:43576 (0x200391c8~0x20043c00), max per:80%
03:24:25:036 -> [3]syscfg: invalid magic_num=0, addr=fe000
03:24:25:036 -> [3]syscfg_read OK!
03:24:25:037 -> [3]old cfg_ver:259
03:24:25:037 -> 
03:24:25:037 -> =============================================
03:24:25:038 -> ========== WELCOME TO MOLINK BOARD ==========
03:24:25:038 -> =======   BOARD:899001 VERSION:241202   =======
03:24:25:039 -> =============================================
03:24:25:040 -> MAC:    08:17:68:87:b6:24
03:24:25:040 -> SSID:   MY-CUSTOM-CAM
03:24:25:040 -> KEY:    12345678
03:24:25:040 -> CH:     11
```
</details>
<details>
<summary><b>AP Mode boot log</b></summary>

```
[0]40 00 97 00 a8 43 12 a0
03:26:32:633 -> [0]28 e0 00 00 00 00 00 00
03:26:32:634 -> [0]00 00 00 00 00 00 00 00
03:26:32:634 -> [0]08 17 68 09 b6 87 56 47
03:26:32:634 -> [0]86 a5 89 77 64 67 00 00
03:26:32:635 -> [0]80 00 b2 02 a0 1d 00 00
03:26:32:635 -> [0]00 1d 00 00 07 02 00 00
03:26:32:635 -> [0]00 00 00 00 07 10 05 00
03:26:32:635 -> [0]00 00 00 40 00 00 00 00
03:26:32:636 -> [0]00 00 00 00 00 00 00 ee
03:26:32:636 -> [0]fa d1 c1 18 8c 21 00 02
03:26:32:636 -> [0]10 00 02 00 dc 0d 06 07
03:26:32:637 -> [0]02 04 03 03 0f e0 06 08
03:26:32:637 -> [0]08 00 0c 06 08 1f 00 17
03:26:32:637 -> [0]00 02 b0 00 00 00 00 08
03:26:32:638 -> [0]00 00 00 00 00 f1 03 00
03:26:32:638 -> [0]f0 3c 0f
03:26:32:638 -> [0]validity: 1676400d
03:26:32:638 -> [0][OTA_MSG] OTA_NUM:0  ota_version:31060       run_addr:0
03:26:32:639 -> [0]PMUCON7=00000000
03:26:32:639 -> 
03:26:32:639 -> ** hgSDK-v2.5.1.7-31060, app-0, build time:Dec  2 2024 10:00:49 **
03:26:32:640 -> **   libcore v2.5.1.7-31060, build time:Oct 21 2024 15:58:12
03:26:32:641 -> **   libnetutils v2.5.1.7-31060, build time:Oct 21 2024 15:58:27
03:26:32:641 -> **   libcommon v2.5.1.7-31060, build time:Oct 21 2024 15:58:17
03:26:32:642 -> **   libosal v2.5.1.7-31060, build time:Oct 21 2024 15:58:12
03:26:32:643 -> **   libatcmd v2.5.1.7-31060, build time:Oct 21 2024 15:58:18
03:26:32:643 -> **   liblmac v2.5.1.7-31060, build time:Oct 21 2024 15:58:42
03:26:32:644 -> **   libwifi v2.5.1.7-31060, build time:Oct 21 2024 15:58:52
03:26:32:645 -> ------------------------------------------------------------------
03:26:32:645 -> [0] ------- system restart fault -----------
03:26:32:646 -> [0][soft_reset]
03:26:32:646 -> [0] ------- lvd fault -----------
03:26:32:647 -> [0] ---------------------------------------
03:26:32:647 -> [1]freemem:160592
03:26:32:648 -> [1]custom_mem_init:2000da7c
03:26:32:648 -> [1]custom mem sram:73728
03:26:32:648 -> [2]skbpool init, total:43576 (0x200391c8~0x20043c00), max per:80%
03:26:32:649 -> [3]syscfg: invalid magic_num=0, addr=fe000
03:26:32:650 -> [3]syscfg_read OK!
03:26:32:650 -> [3]old cfg_ver:259
03:26:32:651 -> 
03:26:32:651 -> =============================================
03:26:32:651 -> ========== WELCOME TO MOLINK BOARD ==========
03:26:32:654 -> =======   BOARD:899001 VERSION:241202   =======
03:26:32:654 -> =============================================
03:26:32:654 -> MAC:    08:17:68:87:b6:24
03:26:32:654 -> SSID:   MY-CUSTOM-CAM
03:26:32:654 -> KEY:    12345678
03:26:32:654 -> CH:     11
03:26:32:654 -> 
03:26:33:287 -> [1589]:Lock power now...
03:26:33:287 -> JPG start
03:26:33:287 -> [641]csi_test start,iic init
03:26:33:287 -> [641]iic init finish,sensor reset & set sensor clk into 6M
03:26:33:288 -> hgdvp_set_baudrate:clock:480000000
03:26:33:308 -> [662]set sensor finish ,Auto Check sensor id
03:26:33:309 -> [662]ID: 0xff, 0x9b, 0x42, 0x43, 0x00
03:26:33:310 -> [663]ID: 0xff, 0xa0, 0x42, 0x43, 0x00
03:26:33:311 -> [664]ID: 0xff, 0xbb, 0x66, 0x67, 0xf0
03:26:33:311 -> [665]ID: 0xff, 0x10, 0x42, 0x43, 0xf1
03:26:33:312 -> [665]ID: 0xff, 0x9d, 0x42, 0x43, 0xf0
03:26:33:313 -> [666]preset table num:2
03:26:33:313 -> [667]ID: 0xff, 0xc0, 0x62, 0x63, 0x00
03:26:33:314 -> [668]ID: 0x20, 0x3a, 0xdc, 0xdd, 0xfc
03:26:33:315 -> [668]ID: 0xa6, 0x03, 0xdc, 0xdd, 0xfd
03:26:33:316 -> [669]ID: 0xff, 0x96, 0x60, 0x61, 0x04
03:26:33:316 -> [670]ID: 0x20, 0x20, 0xdc, 0xdd, 0xfc
03:26:33:317 -> [670]id =20 num:9 
03:26:33:317 -> [671]Auto Check sensor id finish
03:26:33:317 -> [671]mclk:24000000MHz
03:26:33:318 -> hgdvp_set_baudrate:clock:480000000
03:26:33:318 -> [672]init:180537a0 u8Addrbytnum:1,u8Databytnum:1
03:26:33:319 -> [672]SENSER....init
03:26:33:366 -> [719]init table num:364
03:26:33:366 -> [720]SENSR ident ok:640*480
03:26:33:367 -> [720]csi init start  --
03:26:33:367 -> [720]csi set size ====>640*480
03:26:33:367 -> [721]csi dvp_size_set
03:26:33:368 -> [721]csi IRQ init
03:26:33:368 -> [721]dvpirq_register:1 18019fc8  18019fc8
03:26:33:368 -> [722]dvpirq_register:0 18019fb4  18019fb4
03:26:33:369 -> [722]vppirq_register:0 18019e1c  18019e1c
03:26:33:369 -> [723]vppirq_register:1 18019e20  18019e20
03:26:33:370 -> [723]vppirq_register:2 18019e18  18019e18
03:26:33:370 -> [724]vppirq_register:3 18019f84  18019f84
03:26:33:370 -> [724]vppirq_register:4 18019f98  18019f98
03:26:33:371 -> [725]vppirq_register:5 18019e08  18019e08
03:26:33:372 -> [725]vppirq_register:6 18019df8  18019df8
03:26:33:372 -> [726]vppirq_register:7 18019de8  18019de8
03:26:33:372 -> [726]csi IRQ init finish,start get data
03:26:33:373 -> [727]ADKEY baud:239
03:26:33:373 -> [727]*** open ADC success!
03:26:33:374 -> [727]*** add success: ADC channel cnt = 1, name:1
03:26:33:374 -> [728]*** add success: ADC channel cnt = 2, name:257
03:26:33:375 -> [ 205]:IMU i2c init:20000484
03:26:33:375 -> [ 216]:IMU init now, check id start...
03:26:33:376 -> IMU ID: ff, 13, 4e, 4f,1
03:26:33:376 -> IMU ID: 11, 11, 32, 33,f
03:26:33:377 -> [ 134]:IMU ID = 11 idx:1 
03:26:33:377 -> 
03:26:33:377 -> [ 269]:USB IN
03:26:33:377 -> [ 450]:key PWR init now...
03:26:33:378 -> [2250]:Start key thread...
03:26:33:476 -> [ 227]:init table num:18
03:26:33:476 -> 
03:26:33:477 -> [ 249]:init pre table num:5
03:26:33:477 -> 
03:26:33:478 -> [831]lmac rx info size:36
03:26:33:478 -> [832]GAP0 : 20034dc8
03:26:33:478 -> [832]GAP1 : 200391c0
03:26:33:479 -> [832]lmac rx buff:20034dd0, size:17392, hw rx buff size:11368, ampdu:7, max subfrm:3
03:26:33:480 -> [833]lmac priv: 20028f04
03:26:33:480 -> [833]lmac tx  : 20029330
03:26:33:480 -> [834]lmac rx  : 2002a4fc
03:26:33:480 -> [834]lmac ble rx: 00000000
03:26:33:481 -> [834]pack:8, bios_id:2
03:26:33:481 -> [835]use AMPM DPD!
03:26:33:482 -> [835]verf:0x7, ibpt:0x4, ibct:0x6, iref:0x6
03:26:33:482 -> [836]verfvco_trim:0x8, verfcp_trim:0x6, verfdiv_trim:0x5
03:26:33:483 -> [836]verfdsm_trim:0x4, verfvcc25_trim:0x1
03:26:33:483 -> [837]da cap:7, da gain:1
03:26:33:485 -> [839]txdcoc from:1, i:7, q:2
03:26:33:486 -> [840]tx imb from:1, pm:81, gm:7
03:26:33:487 -> [840]rx dcoc from:1
03:26:33:487 -> [840]g:0, ana:64, i:-1, q:1
03:26:33:487 -> [841]g:1, ana:0, i:-6, q:0
03:26:33:487 -> [841]g:2, ana:0, i:-6, q:0
03:26:33:488 -> [841]g:3, ana:0, i:-16, q:-6
03:26:33:488 -> [842]g:4, ana:0, i:-16, q:-6
03:26:33:488 -> [842]g:5, ana:0, i:-17, q:-6
03:26:33:489 -> [842]g:6, ana:0, i:-16, q:-6
03:26:33:489 -> [843]g:7, ana:0, i:-18, q:-6
03:26:33:489 -> [843]rx imb from:1
03:26:33:490 -> [843]g:0, 8166, 4073
03:26:33:490 -> [843]g:1, 8168, 4066
03:26:33:490 -> [844]g:2, 8168, 4067
03:26:33:490 -> [844]g:3, 8160, 4062
03:26:33:490 -> [844]g:4, 8172, 4064
03:26:33:491 -> [844]g:5, 8166, 4063
03:26:33:491 -> [845]g:6, 8168, 4063
03:26:33:491 -> [845]g:7, 8160, 4060
03:26:33:492 -> [845]time offset:0, 23
03:26:33:492 -> [846]lmac test: 2002aca8
03:26:33:492 -> [846]set_bss_bw: 20M
03:26:33:493 -> [846]lmac_bgn_lo_freq_set: 2432
03:26:33:494 -> [848]set rts_threshold =2304
03:26:33:494 -> [848]lmac set mac0 addr:08:17:68:87:b6:24
03:26:33:495 -> [848]*** ADC module info: ADC channel repeat!!!
03:26:33:495 -> [849]*** add success: ADC channel cnt = 3, name:258
03:26:33:496 -> [850]*** add success: ADC channel cnt = 4, name:262
03:26:33:497 -> [850]*** delete success: ADC channel cnt = 3
03:26:33:499 -> [853]lmac_bgn_lo_freq_set: 2412
03:26:33:501 -> [854]lmac_bgn_lo_freq_set: 2412
03:26:33:502 -> [856]set rts_threshold =1600
03:26:33:503 -> Tx gain table:97, 97, 97, 92, 88, 83, 78, 74, 97, 97, 92, 88, 83, 78, 74, 74, 97, 97, 97, 97, 
03:26:33:504 -> [857]lmac_bgn_lo_freq_set: 2412
03:26:33:505 -> [859]set ac= 0 aifs= 2 cw_min= 15 cwmax= 1023 txop= 79
03:26:33:506 -> [859]set ac= 1 aifs= 6 cw_min= 15 cwmax= 1023 txop= 79
03:26:33:506 -> [860]set ac= 2 aifs= 1 cw_min= 7 cwmax= 15 txop= 128
03:26:33:507 -> [861]set ac= 3 aifs= 1 cw_min= 3 cwmax= 7 txop= 65
03:26:33:508 -> [861]set ac= 0 aifs= 2 cw_min= 15 cwmax= 1023 txop= 79
03:26:33:508 -> [862]set ac= 1 aifs= 6 cw_min= 15 cwmax= 1023 txop= 79
03:26:33:509 -> [862]set ac= 2 aifs= 1 cw_min= 7 cwmax= 15 txop= 128
03:26:33:510 -> [863]set ac= 3 aifs= 1 cw_min= 3 cwmax= 7 txop= 65
03:26:33:510 -> [ 126]:====> FACTORY MODE, START SCAN NOW...
03:26:33:511 -> [864]inteface1: start scanning ...
03:26:33:511 -> [865]vif1 state WPA_DISCONNECTED -> WPA_SCANNING
03:26:33:512 -> [866]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:33:513 -> [866]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:33:711 -> [1065]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:33:712 -> [1065]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:33:911 -> [1265]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:33:912 -> [1265]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:34:111 -> [1465]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:34:112 -> [1465]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:34:311 -> [1665]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:34:312 -> [1665]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:34:511 -> [1865]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:34:512 -> [1865]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:34:513 -> 
03:26:34:513 -> Array:[0,0,0,]
03:26:34:513 -> 
03:26:34:711 -> [2065]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:34:712 -> [2065]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:34:911 -> [2265]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:34:912 -> [2265]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:35:111 -> [2465]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:35:112 -> [2465]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:35:311 -> [2665]lmac dbg!!!mac addr err:00:00:00:00:00:00
03:26:35:312 -> [2665]Func:lmac_bgn_tx_check Line:806 LR=0x1802afc0
03:26:35:511 -> [2865]lmac_bgn_lo_freq_set: 2412
03:26:35:512 -> [2866]lmac_bgn_lo_freq_set: 2412
03:26:35:514 -> [2867]inteface1: scan done!
03:26:35:523 -> [2877]lmac set mac0 addr:08:17:68:87:b6:24
03:26:35:524 -> [2877]lmac_bgn_lo_freq_set: 2462
03:26:35:525 -> [1159]:error sta ssid or mode !!
03:26:35:526 -> [ 219]:read sta info error.
03:26:35:526 -> [2879]lmac set mac0 addr:08:17:68:87:b6:24
03:26:35:526 -> [2880]lmac_bgn_lo_freq_set: 2462
03:26:35:528 -> [2881]ieee80211_ap_ioctl:164::set channel 11
03:26:35:528 -> [2882]set ac= 0 aifs= 1 cw_min= 1 cwmax= 3 txop= 0
03:26:35:529 -> [2883]set ac= 1 aifs= 1 cw_min= 1 cwmax= 3 txop= 0
03:26:35:530 -> [2883]set ac= 2 aifs= 1 cw_min= 1 cwmax= 3 txop= 0
03:26:35:530 -> [2884]set ac= 3 aifs= 1 cw_min= 1 cwmax= 3 txop= 0
03:26:35:532 -> [2886]hgkey: cipher= 0xfac04 flags= 0x80 keyidx= 1 keylen= 16 key= 0x2002bfb2, addr=08:17:68:87:b6:24
03:26:35:533 -> RSN: added PMKID: 50 54 6d d8 87 eb f7 87 34 22 62 f7 57 8d 58 82 
03:26:35:534 -> [2887]lmac_bgn_set_key: cmd:0, MAC:08:17:68:87:b6:24
03:26:35:535 -> [2888]    CCMP
03:26:35:535 -> [2888]    GTK
03:26:35:535 -> [2888]    key:1
03:26:35:535 -> 50, 54, 6d, d8, 87, eb, f7, 87, 34, 22, 62, f7, 57, 8d, 58, 82, 
03:26:35:536 -> [2889]vif2 state WPA_DISCONNECTED -> WPA_COMPLETED
03:26:35:537 -> [2891]add w0 interface!
03:26:35:538 -> eloop_init:287::start
03:26:35:539 -> user_eloop_run:309::run
03:26:35:543 -> [ 539]:dhcpd start ------------
03:26:35:544 -> [2898]dns sock :2
03:26:35:545 -> [2898]ota num:0 version:31060
03:26:35:545 -> [2899]ip:a00a8c0  freemem:25200
03:26:35:545 -> [ 719]:create cmd socket success:4  9
03:26:35:546 -> [2900]no this event(20005)...
03:26:35:547 -> [2900]scan down.......
03:26:35:547 -> [2901]jpeg_stream_init:780
03:26:35:548 -> [2901]opcode_func:337
03:26:35:548 -> [2901]mj1 open
03:26:35:548 -> [2902]src:2002F234
03:26:35:548 -> [2902]src open_ref:1
03:26:35:548 -> [ 500]:Stream rtp-jpeg opened...
03:26:36:546 -> [3900]freemem:22444, custom mem:16284
03:26:36:547 -> [ 676]: strlen(sys_cfgs.ssid) 13
03:26:36:547 -> [3900]ble_ll: set adv data, len=28
03:26:36:547 -> [3901]ble_ll: set scan_resp data, len=29
03:26:36:548 -> [3901]ble_ll: set adv en:1
03:26:36:548 -> [3902]ble_ll: set coexist en:1, decrease duty cycle:0
03:26:36:838 -> [1273]:State:301, Vol:3438(100%), Cur:3688
03:26:37:177 -> [4531]type 2: drop adv data
03:26:37:546 -> [4900]freemem:22444, custom mem:16284
03:26:38:499 -> --------------------
03:26:38:500 -> local:08:17:68:87:b6:24
03:26:38:500 ->     bios:2, pack:8 
03:26:38:500 ->     pwr idx: 0
03:26:38:500 ->     chip-temperature: 52
03:26:38:500 ->     freq:2462, bg_rssi:-90
03:26:38:501 ->     cca: -70, -60, -62
03:26:38:501 ->     tx: txq:0, ps:0, tx_stat_q:0,
03:26:38:501 ->         tx dma:2, total tx:0, retry:0, tx lost:0, tx err:0
03:26:38:502 ->     rx: frms:4, data:0
03:26:38:503 ->     throughput: tx: 0 bps, rx: 0 bps
03:26:38:503 ->     max gain:7
03:26:38:503 -> --------------------
03:26:38:546 -> [5900]freemem:22444, custom mem:16284
03:26:39:546 -> [6900]freemem:22444, custom mem:16284
03:26:40:546 -> [7900]freemem:22444, custom mem:16284
03:26:41:546 -> [8900]ip:a00a8c0  freemem:22444
03:26:41:546 -> [8900]freemem:22444, custom mem:16284
03:26:41:838 -> [1273]:State:301, Vol:3438(7%), Cur:3688
03:26:42:546 -> [9900]freemem:22444, custom mem:16284
03:26:43:106 -> [10460]type 2: drop adv data
03:26:43:499 -> --------------------
03:26:43:499 -> local:08:17:68:87:b6:24
03:26:43:500 ->     bios:2, pack:8 
03:26:43:500 ->     pwr idx: 0
03:26:43:500 ->     chip-temperature: 54
03:26:43:500 ->     freq:2462, bg_rssi:-89
03:26:43:501 ->     cca: -70, -60, -62
03:26:43:501 ->     tx: txq:0, ps:0, tx_stat_q:0,
03:26:43:501 ->         tx dma:1, total tx:0, retry:0, tx lost:0, tx err:0
03:26:43:502 ->     rx: frms:4, data:0
03:26:43:503 ->     throughput: tx: 0 bps, rx: 0 bps
03:26:43:503 ->     max gain:7
03:26:43:503 -> --------------------
03:26:43:546 -> [10900]freemem:22444, custom mem:16284
03:26:44:546 -> [11900]freemem:22444, custom mem:16284
03:26:45:546 -> [12900]freemem:22444, custom mem:16284
03:26:46:546 -> [13900]freemem:22444, custom mem:16284
03:26:46:838 -> [1273]:State:301, Vol:3438(7%), Cur:3683
03:26:47:546 -> [14900]ip:a00a8c0  freemem:22444
03:26:47:546 -> [14900]freemem:22444, custom mem:16284
03:26:47:897 -> [15251]lmac_bgn_add_sta: if:1, aid1, addr:a6:7c:39:01:21:f7[15252]rc_init: type= 1 mcs_mask= 0xffff0
03:26:47:899 -> 
03:26:47:899 -> [15253]WPA: start authentication
03:26:47:899 -> [15253]hgkey: cipher= 0x0 flags= 0x8 keyidx= 0 keylen= 0 key= 0x2002bf6e, addr=a6:7c:39:01:21:f7
03:26:47:901 -> [15254]lmac_bgn_set_key: cmd:1, MAC:a6:7c:39:01:21:f7
03:26:47:901 -> [15255]    PTK
03:26:47:902 -> [15256]hgkey: cipher= 0xfac04 flags= 0x80 keyidx= 1 keylen= 16 key= 0x2002bf6a, addr=08:17:68:87:b6:24
03:26:47:903 -> RSN: added PMKID: 4c 38 8a ed 6f cf 3f d0 78 7c f9 d6 cc 60 7c da 
03:26:47:904 -> [15258]lmac_bgn_set_key: cmd:0, MAC:08:17:68:87:b6:24
03:26:47:905 -> [15258]    CCMP
03:26:47:905 -> [15259]    GTK
03:26:47:905 -> [15259]    key:1
03:26:47:905 -> 4c, 38, 8a, ed, 6f, cf, 3f, d0, 78, 7c, f9, d6, cc, 60, 7c, da, 
03:26:47:906 -> [15260]WPA: sending 1/4 msg of 4-Way Handshake
03:26:47:920 -> [15274]WPA: received EAPOL-Key frame (2/4 Pairwise)
03:26:47:922 -> [15275]WPA: sending 3/4 msg of 4-Way Handshake
03:26:47:935 -> [15289]WPA: received EAPOL-Key frame (4/4 Pairwise)
03:26:47:936 -> [15290]hgkey: cipher= 0xfac04 flags= 0x8 keyidx= 0 keylen= 16 key= 0x2002bdd6, addr=a6:7c:39:01:21:f7
03:26:47:937 -> RSN: added PMKID: 48 29 6d 04 41 c6 49 c4 45 c0 75 e7 2e 12 47 6c 
03:26:47:938 -> [15292]lmac_bgn_set_key: cmd:0, MAC:a6:7c:39:01:21:f7
03:26:47:939 -> [15292]    CCMP
03:26:47:939 -> [15293]    PTK
03:26:47:939 -> [15293]    key:0
03:26:47:939 -> 48, 29, 6d, 04, 41, c6, 49, c4, 45, c0, 75, e7, 2e, 12, 47, 6c, 
03:26:47:940 -> [15294]inteface2: sta a6:7c:39:01:21:f7 connected
03:26:47:941 -> [15294]WPA: pairwise key handshake completed (RSN)
03:26:47:942 -> [ 744]:
03:26:47:942 -> 
03:26:47:942 -> ====> stop ble now...
03:26:47:942 -> 
03:26:47:942 -> [15296]lmac_bgn_lo_freq_set: 2462
03:26:47:944 -> [15298]user_sta_add 1:a6:7c:39:01:21:f7
03:26:48:469 -> [15823]send DHCP_OFFER ...
03:26:48:470 -> [15823]Next IP: 192.168.0.101
03:26:48:470 -> [15824]Assign IP 192.168.0.100 for a6:7c:39:01:21:f7, flags=0 (next:192.168.0.101)
03:26:48:480 -> [15834]send DHCP_ACK ...
03:26:48:481 -> [15835]Assign IP 192.168.0.100 for a6:7c:39:01:21:f7, flags=0 (next:192.168.0.101)
03:26:48:483 -> [15836]IP Pool:
03:26:48:483 -> [15837]    ip:192.168.0.100 - a6:7c:39:01:21:f7
03:26:48:499 -> --------------------
03:26:48:499 -> local:08:17:68:87:b6:24
03:26:48:500 ->     bios:2, pack:8 
03:26:48:500 ->     pwr idx: 0
03:26:48:500 ->     chip-temperature: 56
03:26:48:500 ->     freq:2462, bg_rssi:-90
03:26:48:501 ->     cca: -66, -61, -56
03:26:48:501 ->     tx: txq:0, ps:0, tx_stat_q:0,
03:26:48:502 ->         tx dma:15, total tx:7, retry:0, tx lost:0, tx err:0
03:26:48:502 ->     rx: frms:21, data:12
03:26:48:503 ->     throughput: tx: 0 bps, rx: 0 bps
03:26:48:503 ->     max gain:7
03:26:48:503 -> sta:a6:7c:39:01:21:f7, aid:1, rssi:-45, evm:-21, tx frm type:*3, tx mcs:*0, sgi:1, freq offset:27732
03:26:48:504 ->     ifidx:1, MAC:08:17:68:87:b6:24
03:26:48:505 -> 
03:26:48:505 -> --------------------
03:26:48:546 -> [15900]freemem:20892, custom mem:16284
03:26:49:546 -> [16900]freemem:20892, custom mem:16284
03:26:49:942 -> [ 223]:add a stream client 0:6400a8c0  21172
03:26:50:499 -> [17853]tx_status: total:177, retry:62, lost:4
03:26:50:546 -> [17900]freemem:20892, custom mem:16284
03:26:51:499 -> [18853]tx_status: total:279, retry:8, lost:0
03:26:51:546 -> [18900]freemem:20892, custom mem:16284
03:26:51:846 -> [1273]:State:701, Vol:3438(7%), Cur:3683
03:26:52:499 -> [19853]tx_status: total:301, retry:13, lost:0
03:26:52:546 -> [19900]freemem:20696, custom mem:16284
03:26:53:499 -> --------------------
03:26:53:499 -> local:08:17:68:87:b6:24
03:26:53:500 ->     bios:2, pack:8 
03:26:53:500 ->     pwr idx: 0
03:26:53:500 ->     chip-temperature: 59
03:26:53:500 ->     freq:2462, bg_rssi:-90
03:26:53:501 ->     cca: -66, -61, -56
03:26:53:501 ->     tx: txq:0, ps:0, tx_stat_q:0,
03:26:53:501 ->         tx dma:1088, total tx:1073, retry:100, tx lost:4, tx err:0
03:26:53:502 ->     rx: frms:150, data:135
03:26:53:502 ->     throughput: tx: 3.14 Mbps, rx: 12.20 Kbps
03:26:53:503 ->     max gain:7
03:26:53:503 -> sta:a6:7c:39:01:21:f7, aid:1, rssi:-49, evm:-21, tx frm type:*3, tx mcs:*5, sgi:1, freq offset:276
03:26:53:504 ->     ifidx:1, MAC:08:17:68:87:b6:24
03:26:53:505 -> 
03:26:53:505 -> --------------------
03:26:53:546 -> [20900]ip:a00a8c0  freemem:20684
03:26:53:547 -> [20900]freemem:20684, custom mem:16284
03:26:54:547 -> [21901]freemem:20892, custom mem:16284
03:26:55:499 -> [22853]tx_status: total:284, retry:19, lost:0
03:26:55:546 -> [22901]freemem:20892, custom mem:16284
03:26:56:499 -> [23853]tx_status: total:291, retry:24, lost:0
03:26:56:546 -> [23901]freemem:20892, custom mem:16284
03:26:56:848 -> [1273]:State:701, Vol:3438(7%), Cur:3683
03:26:57:499 -> [24853]tx_status: total:298, retry:11, lost:0
03:26:57:546 -> [24901]freemem:20892, custom mem:16284
03:26:58:499 -> --------------------
03:26:58:499 -> local:08:17:68:87:b6:24
03:26:58:500 ->     bios:2, pack:8 
03:26:58:500 ->     pwr idx: 0
03:26:58:500 ->     chip-temperature: 60
03:26:58:500 ->     freq:2462, bg_rssi:-90
03:26:58:501 ->     cca: -66, -61, -56
03:26:58:501 ->     tx: txq:0, ps:0, tx_stat_q:0,
03:26:58:501 ->         tx dma:1440, total tx:1440, retry:104, tx lost:0, tx err:0
03:26:58:502 ->     rx: frms:94, data:94
03:26:58:502 ->     throughput: tx: 3.16 Mbps, rx: 5.11 Kbps
03:26:58:503 ->     max gain:7
03:26:58:503 -> sta:a6:7c:39:01:21:f7, aid:1, rssi:-45, evm:-21, tx frm type:*3, tx mcs:*5, sgi:1, freq offset:2444
03:26:58:504 ->     ifidx:1, MAC:08:17:68:87:b6:24
03:26:58:505 -> 
03:26:58:505 -> --------------------
03:26:58:546 -> [25901]freemem:20892, custom mem:16284
---- Closed the serial port /dev/ttyUSB0 ----
```
</details>

<details>
<summary><b>STA Mode boot log (click to expand)</b></summary>
</details>

- File: `logs/uart_long_press_ap_mode.log`
- Baud rate / settings used:
- Notable output (bootloader version, kernel messages, login prompts):

### Network Traffic Captures (if applicable)
- Tool used (Wireshark, tcpdump):
- File: `logs/network_capture_<date>.pcap`
- Summary of relevant traffic:

## Firmware Extraction Process

The current well documented method for extraction and flashing is to use the CK-link debuggers along with the SDK tools. If your using the GUI method, check out this post on elektroda forums(link here).
I used an stm32f103 pcb from one of my old projects to make a hardware debugger, if you got stm32 blue pill, your good to go. Checkout cjacker's cklink-lite-fw-convertor for more info. (link here)

photohere

### 
If you are using linux/macos, use T-head debug server. You can find it in the Xuantie community downloads
If the Debugserver fails to detect your ck-link, try launching it with `sudo`. Launch the server right after the mcu boots, after a while it doesn't respond for debugging.
After sucessfull connection , Debugserver will list the details of the mcu. 

``` sh
sudo ./DebugServerConsole
+---                                                    ---+
|  XuanTie Debugger Server (Build: Jun  3 2026, Linux)      |
   User   Layer Version : 5.18.10 
   Target Layer version : 2.0
|  Copyright (C) 2026 Hangzhou C-SKY MicroSystems Co., Ltd.|
+---                                                    ---+
New firmware of CKLINK is detected, please enter 'y' to update or 'n' to ignore:n

WARNING: CKLINK Upgrading ignored, it may cause function lose or error!!!
XuanTie: CKLink_Lite_V2, App_ver 2.36, Bit_ver null, Clock 2526.316KHz,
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
DebuggerServer$ Get connection from 127.0.0.1 for CPU 0, at 2026-11-16 20:02:54

DebuggerServer$   
  flash dump -al ../Bin/Taixin_TXW81X_FLASH_ALGORITHM.elf -b -a 0x0 -s 0x100000 -o ../Bin/earcam.bin
ERROR: Load Flash Algorithm File: Failed to load algorithm to target.
Can't run FlashAlgorithm to bkpt_label, restore destoryed registers and memory.
Dump failed.

DebuggerServer$ setclk 100k
setclk 100k
Done.

DebuggerServer$ flash dump -al ../Bin/Taixin_TXW81X_FLASH_ALGORITHM.elf -b -a 0x0 -s 0x100000 -o ../Bin/earcam.bin
  flash dump -al ../Bin/Taixin_TXW81X_FLASH_ALGORITHM.elf -b -a 0x0 -s 0x100000 -o ../Bin/earcam.bin
Dump success.
``` 


C-sky GDB (launch immediately after the Debugserver)

``` sh 
./csky-abiv2-elf-gdb -ex "target remote 127.0.0.1:1025"
GNU gdb (Xuantie-800 Tools V3.10.33 Minilibc abiv2) 7.12
Copyright (C) 2016 Free Software Foundation, Inc.
License GPLv3+: GNU GPL version 3 or later <http://gnu.org/licenses/gpl.html>
This is free software: you are free to change and redistribute it.
There is NO WARRANTY, to the extent permitted by law.  Type "show copying"
and "show warranty" for details.
This GDB was configured as "--host=x86_64-linux --target=csky-elfabiv2".
Type "show configuration" for configuration details.
For bug reporting instructions, please see:
<http://www.gnu.org/software/gdb/bugs/>.
Find the GDB manual and other documentation resources online at:
<http://www.gnu.org/software/gdb/documentation/>.
For help, type "help".
Type "apropos word" to search for commands related to "word".
Remote debugging using 127.0.0.1:1025
warning: No executable has been specified and target does not support
determining executable automatically.  Try using the "file" command.
0x180009e2 in ?? ()
(cskygdb) stop
(cskygdb)        
``` 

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

AIR-ES -> hgSDK-v2.5.1.7-31060, app-0, build time:Dec  2 2024 10:00:49
iTiMO  -> hgSDK-v2.5.1.7-31060, app-0, build time:Oct 25 2025 15:17:36

iTiMO has additional syscfg JSON fields, ie; "tx_power": 25, "tx_lvl": 0 and few extra compiled modules (AT+IPERF2 (hgic_lwiperf), AT+PING, AT+ICMPMNTR, uvc_set_resolution). This does reflect in slightly larger code payload of 13.82 KB (0x62E10 vs 0x5F810).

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

1. ***24-Byte Start Command (`0x180105a6`):***
   * `uint16_le` at `[0..1]` = `0x9999`, `uint16_le` at `[2..3]` = `0x2000` (`8192`), remaining 20 bytes `0x00`.
2. ***201-Byte Firmware Header (`0x180105c8`):***
   * Unaligned `uint32_le` at `[1..4]` = `file_size` (`394256` = `0x60410`); `[9..200]` = null-terminated ASCII filename.
3. ***Chunked Data Stream (`0x18010492`):***
   * Repeated packets consisting of an ***8-byte header***(`uint16_le chunk_idx`, `uint16_le total_chunks`, `uint32_le chunk_len <= 1460`) followed immediately by `chunk_len` raw firmware bytes.
4. ***24-Byte Completion Reply (`0x1801060a`):***
   * `uint32_le` at `[8..11]` = **`0x00000000`*** on success (followed by automatic reboot in 1 s via `0x18013bd8`), or `0x0001FFFF` on error.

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

#### ***Reference implementation: [`wifi_provision.py`](./Scripts/wifi_provision.py)***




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

*(Reference implementation: [`wifi_ota.py`](./wifi_ota.py))*

---

## 5. Hardware Recovery & Cloning Matrix

| Scenario                                                       | Recommended Method                                       | Notes                                                                                                                                                                                                                                                                                                   |
| :------------------------------------------------------------- | :------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Update firmware on an operational camera**                   | `wifi_ota.py` (TCP `8060`)                               | Alternates `OTA_NUM` (`0` $\leftrightarrow$ `1`), increments `ota_version`, and preserves `syscfg` and MAC license sectors.                                                                                                                                                                             |
| **Switch between AP and STA Wi-Fi modes**                      | UDP `cmd 0x61` or BLE `0x2B11`                           | Updates `wifi_mode`, `sta_ssid`, and `sta_key` in `0x0FE000` / `0x0FF000`.                                                                                                                                                                                                                              |
| **Reset forgotten STA credentials / unreachable IP (offline)** | **Hold Power button for 6 seconds**                      | Wipes `syscfg` (`0x0FE000`–`0x0FFFFF`) and reboots into default AP mode (`192.168.0.10` / `192.168.10.x`). Preserves OTA banks and MAC license sectors (`0x07D000` & `0x0FD000`). *(Note: On `earcam2.bin`, fallback JSON sets `"factory": true`, requiring `cmd 0x61` to restore `"factory": false`.)* |
| **Recover stream/gyro after a trimmed CK-Link flash**          | `wifi_provision.py` (`cmd 0x64` + `0x61`)                | Regenerates MAC license at `0x07D000` & `0x0FD000` and sets `"factory": false` over Wi-Fi.                                                                                                                                                                                                              |
| **Provision a brand-new / cloned board with unique MAC**       | UDP `cmd 0x5A` $\rightarrow$ `0x64` $\rightarrow$ `0x61` | Syncs silicon eFuse MAC (`0x5A`), burns matching MAC license (`0x64`), and exits factory mode (`0x61`).                                                                                                                                                                                                 |
| **Unbrick a failed boot / invalid CRC flash**                  | CK-Link full 1 MB flash (`0x000000`–`0x0FFFFF`)          | Must flash untrimmed 1 MB image (or recalculate nested CRC-16s at `0x14` & `0x1E` before flashing).                                                                                                                                                                                                     |
---

## Wifi & BLE reference implementation: [`wifi_ble_configurator.py`](./Scripts/wifi_ble_configurator.py)

- `Wifi_ble_configurator.py` can be used to generate the necessary packets for configuring device SSID, Password and Operation Mode. 
- It can generate packets for both Wi-Fi and BLE modes. Sending commands over Wi-Fi is quite easy once you've connected to the camera's AP (or once it has connected to your AP, if it's already operating in mode 2).
- BLE, on the other hand, is a bit harder depending on your setup. If you're on Android/iOS, you can simply use the nRF Connect app and send 20-byte packets over the 0x2B11 UUID. The PC version of nRF Connect, however, relies on an external nRF device for communication rather than the computer's built-in Bluetooth. BlueZ's GATT client (bluetoothd) also failed to write, due to a bug in the camera's firmware — it replies with an error when BlueZ sends opcode 0x03. As a workaround, I had Claude write a Qt application that bypasses BlueZ's GATT client and speaks ATT directly over an L2CAP socket. It answers the device's MTU request, ignores the stray error response, and performs service, characteristic, and descriptor discovery itself.

#### Configuration over WiFi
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
##### Configuration over BLE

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



## Repository Structure

```
project-root/
├── README.md
├── hardware/
│   ├── photos/
│   ├── pinouts/
│   └── schematics/
├── logs/
│   ├── uart/
│   └── network/
├── firmware/
│   ├── dumps/
│   ├── extracted/
│   └── backups/
├── analysis/
│   ├── ghidra_projects/
│   └── notes/
└── references/
    └── datasheets/
```


## References

- Datasheets, forum threads, prior research, vendor documentation
- [Link 1]
- [Link 2]
- https://github.com/Taixin-Semiconductor/XuanTie-CSKY-Toolchains
https://github.com/openshwprojects/FlashTools/tree/main/C-SKY
https://www.xrvm.cn/community/download?versionId=4587994279539970048
https://www.xrvm.cn/community/download?id=4453644425750450176 (Debug-server) https://github.com/Taixin-Semiconductor/XuanTie-DebugServer
https://www.xrvm.cn/community/download?id=4478329920585535488 (CDK)
https://github.com/Taixin-Semiconductor/XuanTie-CSKY-Toolchains/releases/tag/untagged-714ed6e395fc96712ea8 (gcc toolchain)
https://www.elektroda.com/news/news4123724.html (csky program on windows)

## Disclaimer

This project is for educational/research purposes on hardware I legally own. Any vulnerabilities found are documented for defensive/informational purposes and, where applicable, reported through responsible disclosure. This repository does not endorse unauthorized access to devices you do not own or lack permission to test.

