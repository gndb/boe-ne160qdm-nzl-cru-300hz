# BOE NE160QDM-NZL · 核显 300 Hz

[![文件与时序校验](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/actions/workflows/validate.yml)

[English](README_EN.md) · [手动参数与恢复](outputs/手动参数与恢复.md) · [下载 R2](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/releases/tag/profile-2026-11-05-r2) · [实验记录](outputs/实验记录.md) · [反馈实测结果](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/issues/new?template=panel-report.yml)

雷神 R16 在 Intel UHD 驱动内屏时，曾经只能选到 240 Hz。调整消隐后，Windows 在这台机器上提供并启用了 **2560 × 1600、300 Hz**。同样的分辨率和刷新率下，像素时钟从原生参考的 1387.200 MHz 降至 **1298.880 MHz**，降幅约 **6.37%**。

![水平消隐从 160 减至 80 像素，垂直消隐从 100 减至 40 行。蓝、橙、绿分别表示前沿、同步与后沿](images/timing-comparison.svg)

**测试环境**　2026-11-05 · i9-13900HX · Intel UHD 32.0.101.7092 · BOE0D55。Windows 已读回 300 Hz，使用者反馈画面有改善。逐帧显示、长期运行、冷启动和睡眠唤醒仍待独立验证。独显直连不在这份配置的测试范围内。

## 选择使用方式

先在 Windows 高级显示中确认内屏由 Intel UHD 输出，再用 [CRU](https://www.monitortests.com/forum/Thread-Custom-Resolution-Utility-CRU) 导出自己的配置，保留可用的回退档位。

| 目的 | 入口 |
|---|---|
| 保留已有配置，只试 300 Hz | [手动填写一条时序](outputs/手动参数与恢复.md#手动填写)，无需下载 BIN |
| 复现整组分辨率和扩展数据 | [导入 512 字节实验文件](outputs/手动参数与恢复.md#整组导入)，300 Hz 在第二个 DisplayID 2.0 中 |
| 对比原生 240 / 300 Hz | [384 字节历史参考](inputs/BOE0D55-native-reference-384.bin)仅供比较，恢复时请用自己的备份 |
| 黑屏、缺少档位或需要撤销 | [恢复操作](outputs/手动参数与恢复.md#恢复) · [检查是否跳帧](outputs/手动参数与恢复.md#显示检查) |

## 下载与校验

在 [R2 下载页](https://github.com/gndb/boe-ne160qdm-nzl-cru-300hz/releases/tag/profile-2026-11-05-r2) 选择 `BOE0D55-current-300Hz-1298.880MHz.bin` 和 `SHA256SUMS.txt`。在下载目录打开 PowerShell，运行以下命令，将输出与清单中同名文件的哈希比对。

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath .\BOE0D55-current-300Hz-1298.880MHz.bin).Hash
```

下载两个 BIN 后，也可在同一目录运行 `sha256sum -c SHA256SUMS.txt`。R2 附件清单只写文件名，[仓库内的清单](outputs/SHA256SUMS.txt)则从仓库根目录读取 `inputs/` 和 `outputs/`。

需要检查自己的导出是否缺块，或核对[公开参数](outputs/profile.json)与 BIN 时，下载完整仓库并解压。在根目录使用 Python 3.11 或更高版本，无需安装依赖。

```console
python analysis/check_backup.py "my-backup.bin"
python analysis/validate_profile.py
```

第一条命令中的文件名换成自己的备份路径。它检查基础结构，无法保证恢复成功。第二条命令只核对本次发布的文件与记录。两者均不会修改显示设置。

[实验对照与计算](outputs/实验记录.md) · [同型号 EDID 和公开资料](outputs/资料来源与验证边界.md) · [离线校验与打包](任务说明.md)
