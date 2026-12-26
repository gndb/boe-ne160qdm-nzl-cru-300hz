# BOE NE160QDM-NZL · 300 Hz on Intel UHD

[![Profile checks](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/actions/workflows/validate.yml)

[简体中文](README.md) · [Download R2](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/releases/tag/profile-2026-11-05-r2) · [Report a result](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/issues/new?template=panel-report.yml)

On one THUNDEROBOT R16, Windows initially offered up to 240 Hz on the Intel graphics path. With the custom timing below, Windows reported **2560 × 1600 at 300 Hz**. Reducing blanking lowered the pixel clock by **6.37%** compared with the native 300 Hz timing.

![Horizontal blanking falls from 160 to 80 pixels and vertical blanking from 100 to 40 lines.](images/timing-comparison.svg)

**Captured on 2026-11-05** with an i9-13900HX, Intel UHD driver 32.0.101.7092 and BOE0D55 panel. The owner reported an improvement. Frame delivery, sustained operation, cold boot and wake from sleep still need independent testing. The snapshot covers the Intel display path only.

## Before editing

In Windows Advanced display, check which GPU drives the internal panel. In [CRU](https://www.monitortests.com/forum/Thread-Custom-Resolution-Utility-CRU), select the active BOE0D55 panel, **Export** your own configuration and keep a working fallback mode. On hybrid graphics, unreadable extensions may appear as **Default extension block**. Preserve those placeholders.

One export on this machine contained 256 bytes although its header declared 384. To check your own raw EDID backup, run `python analysis/check_backup.py "my-backup.bin"` from the full repository. A structural check cannot guarantee recovery.

## Manual timing

To keep your other modes, add or edit only the 300 Hz entry under **Extension blocks → DisplayID 2.0 → Detailed resolutions**. Choose **Manual** and leave **Interlaced** unchecked.

| Field | Horizontal | Vertical |
|---|---:|---:|
| Active | 2560 | 1600 |
| Front porch | 48 | 6 |
| Sync width | 32 | 6 |
| Back porch | 0 | 28 |
| Blanking | 80 | 40 |
| Total | 2640 | 1640 |
| Sync polarity | − | − |

Set **300.000 Hz** and check for **1298.880 MHz** and **492.000 kHz**. The zero horizontal back porch is intentional in this capture. Manufacturer limits for this value remain unknown.

## Importing the full profile

Use this option only if you want the whole set of resolutions and extension data. CRU does not automatically merge it with your custom modes.

1. Download the 512-byte `BOE0D55-current-300Hz-1298.880MHz.bin` and `SHA256SUMS.txt` from [R2](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/releases/tag/profile-2026-11-05-r2). The 384-byte file is historical reference data. Use your own backup for recovery.
2. Run the PowerShell command below in the download folder and compare its output with the matching row in the checksum list. With both BINs downloaded, `sha256sum -c SHA256SUMS.txt` also works.
3. Import the 512-byte file. In this profile, the **second DisplayID 2.0** contains the 290.365 Hz and 300 Hz entries.

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath .\BOE0D55-current-300Hz-1298.880MHz.bin).Hash
```

![CRU extension map for the published 512-byte profile](images/cru-map.svg)

## Apply, verify and recover

- Save with **OK** in the main CRU window, run the interactive `restart64.exe` from CRU and then select 300 Hz in Windows Advanced display. Keep the change only if the picture is usable.
- Check [TestUFO](https://www.testufo.com/frameskipping) at a steady 300 fps with `READY` visible. Take several still photos at 1/10 s or longer and inspect the sequence for gaps. Screenshots and ordinary slow-motion clips cannot establish frame delivery.
- If the Windows confirmation screen goes blank, wait for automatic rollback. If the interactive driver restart leaves the screen blank for about 15 seconds, press **F8** to temporarily unload all overrides.
- To restore previous custom modes, import your verified backup, save and reload the driver. To remove the selected panel’s override entirely, use the **top Delete** button and reboot. In Safe Mode, `reset-all.exe` clears overrides for **all** displays. Reboot afterwards.

## Offline checks

Download and extract the source ZIP or clone the repository. Run `python analysis/validate_profile.py` from its root with Python 3.11+ and the standard library. It verifies both BINs, the repository checksum list, [timings and recorded test status](outputs/profile.json). It does not read your live display.

[Timing comparisons](outputs/实验记录.md) and [primary sources](outputs/资料来源与验证边界.md) are annotated in Chinese.
