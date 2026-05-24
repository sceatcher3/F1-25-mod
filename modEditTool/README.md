# F1 25 Mod Editor 🏎️

基于官方游戏数据，通过倍率调整引擎/ERS/TC/ABS/抓地力等参数，一键生成 F1 25 性能模组 (Mod) ZIP 包。

![界面截图](screenshot.png)
> 截图为示例，首次使用前请自行运行 GUI 查看实际界面。

---

## 功能特点

| 功能 | 说明 |
|---|---|
| **引擎功率** | RevsPowerSpline y值倍率调整，支持任意倍率 |
| **ERS混动** | 部署功率/回收限值/储能容量/回收效率 独立调优 |
| **DRS** | 打开速度、旋转角度可调 |
| **车身阻力** | BodyDragCoeffMin 倍率，降低直道阻力 |
| **油耗** | 燃油消耗倍率 |
| **底盘质量** | 底盘重量 + MOI自动重算 |
| **后轮抓地力** | GripMultiplier 倍率，改善出弯牵引 |
| **ATC牵引力控制** | 干地/湿地强度、峰值滑移、抓地系数、去激活速率 |
| **ABS防抱死** | 抓地系数、前后峰值滑移、制动力标量 |
| **碰撞损伤** | 轮胎碰撞损伤倍率 |
| **TC预设** | stock / better (ThrottleMap 5-8 优化) |
| **player-only模式** | 仅修改指定车队，AI保持原始 |
| **配置文件** | JSON 预设保存/加载，一键切换不同调校 |
| **ERP注入** | PowerShell引擎直接修改 .erp 二进制文件 |
| **ZIP打包** | 自动生成可直接使用的安装包 |

---

## 目录结构

```
F1-25-Mod-Editor/
├── modEditTool/
│   ├── modder_gui.py          # 图形界面版（推荐）
│   └── modder.py              # 命令行版
├── fresh_base/
│   └── teams/
│       ├── ferrari/wep/        # 14支车队XML模板
│       ├── haas/wep/
│       └── ...                 # (.erp文件不纳入版本控制)
├── Tools/
│   └── EgoERPArchiver/
│       └── Ego Erp Archiver/
│           ├── EgoEngineLibrary.dll   # ERP读写核心库
│           ├── BCnEncoder.dll         # 依赖库
│           ├── CommunityToolkit.Diagnostics.dll
│           ├── K4os.Compression.LZ4.dll
│           ├── Newtonsoft.Json.dll
│           ├── ZstdSharp.dll
│           └── ...                    # 其他运行时依赖
├── inject_erp.ps1             # PowerShell ERP注入脚本
├── build_mods.py              # 旧版构建脚本（保留参考）
├── README.md
├── LICENSE
└── .gitignore
```

---

## 环境要求

- **Python 3.8+**（标准库即可，无需 pip 额外包）
- **Windows 10/11**（需要 .NET 6 运行时 用于 ERP注入）
- **PowerShell 7+ (pwsh)**（.NET 6 需 pwsh，用于 ERP注入）
- **F1 25 游戏**（仅构建时需要 .erp 源文件，编辑XML无需游戏）

> 若不需要 ERP 注入（即仅生成 XML 配置），则无需 .NET 6 和 pwsh，
> 使用 `--no-erp` 模式或勾选"跳过ERP注入"即可。

---

## 快速开始

### 1. 下载 / 克隆

```bash
git clone https://github.com/你的用户名/F1-25-Mod-Editor.git
cd F1-25-Mod-Editor
```

### 2. 配置游戏路径

编辑 `modEditTool/modder_gui.py` 或 `modder.py`，修改：

```python
_DEFAULT_GAME = r"C:\你的游戏安装路径\F1 25"
```

或者设置环境变量（推荐，升级不影响配置）：

```cmd
setx F1_25_PATH "D:\Steam\steamapps\common\F1 25"
```

### 3. 运行 GUI

```bash
python modEditTool/modder_gui.py
```

### 4. 调整参数 → 构建Mod

调整参数 → 构建Mod

1. 在左侧调整各项参数（支持 +/- 步进按钮或直接输入）
2. 右侧输入模组名称、选择目标车队
3. 点击 **「构建Mod → ZIP」**
4. 生成的 `.zip` 文件在 `modEditTool/` 目录下
5. 将 ZIP 解压到 F1 25 游戏根目录即可

---

## 参数参考

| 参数 | 中文名 | 默认值 | 说明 |
|---|---|---|---|
| `engine_power` | 引擎功率倍率 | 1.0 | 1.45 ≈ 800kW |
| `ers_power` | ERS部署功率倍率 | 1.0 | 2.0 ≈ 252kW |
| `ers_harvest` | ERS回收限值倍率 | 1.0 | 原始2.0e6J |
| `ers_deploy` | ERS部署限值倍率 | 1.0 | 原始4.0e6J |
| `ers_store` | ERS储能容量倍率 | 1.0 | 原始4.0e6J |
| `ers_harvest_eff` | ERS回收效率倍率 | 1.0 | 原始0.95 |
| `drs_speed` | DRS打开速度 | 13 km/h | 越小越早打开 |
| `drs_angle` | DRS旋转角度 | 0.646 rad | 越大减阻越多 |
| `body_drag` | 车身阻力系数倍率 | 1.0 | 0.90 ≈ -10% |
| `fuel_mult` | 油耗倍率 | 1.0 | <1 = 更省油 |
| `chassis_mass` | 底盘质量 | 0(原始) kg | 620 ≈ 轻量化 |
| `rear_grip` | 后轮抓地力倍率 | 1.0 | 1.08 ≈ +8% |
| `tc_strength_dry` | ATC干地强度倍率 | 1.0 | <1 = 更少干预 |
| `tc_strength_wet` | ATC湿地强度倍率 | 1.0 | <1 = 更少干预 |
| `tc_peak_slip` | ATC峰值滑移倍率 | 1.0 | 越大允许打滑越多 |
| `tc_grip_factor` | ATC抓地系数倍率 | 1.0 | 原始0.994 |
| `tc_deact_rate` | ATC去激活速率 | 0.033 | 越大TC退出越快 |
| `abs_grip` | ABS抓地系数倍率 | 1.0 | 原始0.990 |
| `abs_peak_slip_front` | ABS前轮峰值滑移倍率 | 1.0 | 原始1.55 |
| `abs_peak_slip_rear` | ABS后轮峰值滑移倍率 | 1.0 | 原始0.90 |
| `abs_brake_scalar` | ABS制动力标量倍率 | 1.0 | 原始1.00 |
| `collision_damage` | 碰撞轮胎损伤倍率 | 1.0 | 0 = 无损伤 |
| `throttle_maps_mode` | ThrottleMap预设 | stock | stock/better |

---

## CLI 版本用法

```bash
# Booster级加速
python modEditTool/modder.py build --name "Booster" ^
  --engine-power 1.45 --ers-power 2.0 ^
  --drs-speed 8 --drs-angle 0.775 --body-drag 0.90 ^
  --throttle-maps-mode better

# 仅Haas车队
python modEditTool/modder.py build --name "HaasLight" ^
  --engine-power 1.20 --player-team haas

# Better TC+ABS
python modEditTool/modder.py build --name "BetterTCABS" ^
  --throttle-maps-mode better

# 保存/加载配置
python modEditTool/modder.py save-config my_preset.json ^
  --engine-power 1.30 --ers-power 1.5
python modEditTool/modder.py build --name "MyMod" ^
  --load-config my_preset.json --player-team mclaren

# 查看所有参数
python modEditTool/modder.py list-params
```

---

## 工作原理

```
fresh_base/*.vtf.xml  (XML模板)
         │
         ▼
  Python 修改引擎 → 按倍率调整所有数值
         │
         ▼
  修改后的 XML  +  游戏原始 .erp
         │
         ▼
  inject_erp.ps1 (EgoEngineLibrary.dll)
         │
         ▼
  修改后的 .erp 文件
         │
         ▼
  ZIP 打包 (F1 25/2025_asset_groups/...)
         │
         ▼
  解压到游戏目录 → 生效
```

### ERP注入技术

ERP 文件是 EA 的专有打包格式，内含二进制 XML (BxmlLittle) 格式的车辆数据。
注入过程通过 `EgoEngineLibrary.dll` 完成：

1. 打开 .erp → 找到 VTF 资源 → 读取二进制 XML
2. 加载二进制 XML 为 `XmlFile`（保留完整根节点结构）
3. 将修改后的 DOM 节点导入原始 `XmlFile`
4. `XmlFile.Write(stream, BxmlLittle)` 重新序列化
5. `ErpFragment.SetData(byte[])` 直接注入（绕过 ImportResource）
6. `ErpFile.Write(stream)` 保存修改后的 .erp

---

## 快速预设

| 预设 | 说明 | 等效命令 |
|---|---|---|
| **Booster** | 引擎×1.45, ERS×2, DRS优化, 减阻10% | 见上方 CLI 示例 |
| **Better TC+ABS** | 油门响应优化 + ABS平衡 | `--throttle-maps-mode better` |

---

## 开发

### 构建数据 (fresh_base)

`fresh_base` 中的 `.vtf.xml` 文件是通过 Ego ERP Archiver 从游戏 .erp 文件提取的：

```powershell
# 提取命令参考（需要 Ego ERP Archiver GUI）
# 1. 用 Ego ERP Archiver 打开 teams/<team>/wep/<team>.erp
# 2. 导出 VTF 资源为 XML
# 3. 存入 fresh_base/teams/<team>/wep/<team>!!!temp000.vtf.xml
```

> ⚠️ `.erp` 文件为游戏版权数据，不包含在本仓库内。
> 克隆后请将游戏目录下 `2025_asset_groups/f1_2025_vehicle_package/teams/`
> 中的 .erp 文件软链接或复制到对应位置，或直接设置 `F1_25_PATH` 环境变量指向游戏目录。

---

## 致谢

- **[Ego ERP Archiver](https://github.com/yourboi8me/Ego-ERP-Archiver)** — .erp 文件读写核心库
- **Codemasters / EA Sports** — F1 25 游戏

---

## 许可证

本项目采用 MIT 许可证。详见 [LICENSE](LICENSE) 文件。

> 免责声明：本工具仅供学习研究使用。游戏数据文件（.erp）版权归 EA Sports 所有。
> 使用本工具生成的模组仅可用于您合法拥有的 F1 25 游戏副本。
