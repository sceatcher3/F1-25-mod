#!/usr/bin/env python3
"""
F1 25 Mod Editor Tool
=====================
基于官方游戏原始数据(.erp)，通过倍率调整引擎/ERS/TC/ABS/抓地力等参数，
自动生成可直接使用的Mod ZIP包。

用法:
  # 构建Mod (所有车队)
  python modder.py build --name "My Mod" --engine-power 1.45 --ers-power 2.0

  # 仅修改玩家车队 (AI保持原始)
  python modder.py build --name "My Mod" --engine-power 1.45 --player-team haas

  # 查看所有可调参数及当前默认值
  python modder.py list-params

  # 保存/加载配置预设
  python modder.py save-config preset.json --name "Light Boost" --engine-power 1.2
  python modder.py build --name "Light" --load-config preset.json

  # 使用TC预设
  python modder.py build --name "Better TC" --throttle-maps-mode better

  # 快速构建(等价于build_mods.py的booster)
  python modder.py build --name "Booster" --engine-power 1.45 --ers-power 2.0 --drs-speed 8 --drs-angle 0.775 --body-drag 0.90

车队名(用于--player-team):
  ferrari, force_india, haas, lotus, mclaren, mercedes,
  myteam_ferrari, myteam_honda, myteam_mercedes, myteam_renault,
  redbull, sauber, toro_rosso, williams
"""

import os, sys, re, json, shutil, glob, zipfile, subprocess
from datetime import datetime

# ============================================================
# 路径配置 (与现有项目一致)
# ============================================================
BASE_DIR       = os.path.dirname(os.path.abspath(__file__))
FRESH_BASE     = os.path.join(BASE_DIR, "fresh_base", "teams")

# 游戏目录 - 修改为你自己的路径，或设置环境变量 F1_25_PATH
_DEFAULT_GAME  = r"C:\Game\Steam\steamapps\common\F1 25"
GAME_DIR       = os.environ.get("F1_25_PATH", _DEFAULT_GAME)
GAME_ERP       = os.path.join(GAME_DIR, "2025_asset_groups",
                              "f1_2025_vehicle_package", "teams")
PS_INJECT      = os.path.join(BASE_DIR, "inject_erp.ps1")

# ============================================================
# 默认参数（倍率 = 1.0 表示不做修改）
# ============================================================
DEFAULT_PARAMS = {
    # ---- 引擎 ----
    "engine_power": 1.0,        # RevsPowerSpline y 值倍率 (>1 = 更强)
    # ---- ERS ----
    "ers_power": 1.0,           # MaxDeployPower 倍率 (原始 126.3e3)
    "ers_harvest": 1.0,         # HarvestLimitMGUK 倍率 (原始 2.0e6)
    "ers_deploy": 1.0,          # DeployLimitMGUK 倍率 (原始 4.0e6)
    "ers_store": 1.0,           # EnergyStoreCapacity 倍率 (原始 4.0e6)
    "ers_harvest_eff": 1.0,     # 回收效率倍率 (原始 0.95)
    # ---- DRS ----
    "drs_speed": 13.0,          # DRS打开速度 (原始 13 km/h)
    "drs_angle": 0.646,         # DRS旋转角度弧度 (原始 0.646)
    # ---- 空气动力 ----
    "body_drag": 1.0,           # BodyDragCoeffMin 倍率 (<1 = 更低阻力)
    # ---- 燃油 ----
    "fuel_mult": 1.0,           # 油耗倍率 (>1 = 更耗油, <1 = 更省油)
    # ---- 底盘 ----
    "chassis_mass": 0,          # 底盘质量kg (0 = 保持原始)
    # ---- 轮胎 ----
    "rear_grip": 1.0,           # 后轮抓地力倍率 (原始 1.0)
    # ---- TC ----
    "tc_strength_dry": 1.0,     # ATC干地强度倍率 (原始曲线中点0.48)
    "tc_strength_wet": 1.0,     # ATC湿地强度倍率 (原始曲线中点0.49)
    "tc_peak_slip": 1.0,        # ATC峰值滑移倍率
    "tc_grip_factor": 1.0,      # ATC抓地系数倍率 (原始 0.994)
    "tc_deact_rate": 0.033,     # ATC去激活速率 (原始 0.033)
    # ---- ABS ----
    "abs_grip": 1.0,            # ABS抓地系数倍率 (原始 0.990)
    "abs_peak_slip_front": 1.0, # ABS前轮峰值滑移倍率
    "abs_peak_slip_rear": 1.0,  # ABS后轮峰值滑移倍率
    "abs_brake_scalar": 1.0,    # ABS最大制动力标量倍率
    # ---- 碰撞 ----
    "collision_damage": 1.0,    # 碰撞轮胎损伤倍率
    # ---- ThrottleMap TC预设 ----
    "throttle_maps_mode": "stock",  # stock | better | custom
    "throttle_custom_map": {     # 仅 throttle_maps_mode=custom 时生效
        5: {}, 6: {}, 7: {}, 8: {}
    },
}

# ============================================================
# 参数描述（用于 list-params）
# ============================================================
PARAM_DESCRIPTIONS = {
    "engine_power":       "引擎功率倍率      (y值倍率, 1.45≈800kW)",
    "ers_power":          "ERS最大部署功率    (倍率, 1.0=126.3kW, 2.0≈252.6kW)",
    "ers_harvest":        "ERS回收限值倍率    (原始2.0e6J)",
    "ers_deploy":         "ERS部署限值倍率    (原始4.0e6J)",
    "ers_store":          "ERS储能容量倍率    (原始4.0e6J)",
    "ers_harvest_eff":    "ERS回收效率倍率    (原始0.95, 2.0=1.90)",
    "drs_speed":          "DRS打开速度        (km/h, 原始13, 越小越快开)",
    "drs_angle":          "DRS旋转角度        (弧度, 原始0.646, 越大减阻越多)",
    "body_drag":          "车身阻力系数倍率   (<1=更低阻力, 0.90≈减10%)",
    "fuel_mult":          "油耗倍率           (>1=更耗油, 0.7=省30%)",
    "chassis_mass":       "底盘质量           (kg, 0=保持原始, 620=轻量)",
    "rear_grip":          "后轮抓地力倍率     (原始1.0, 1.08≈+8%)",
    "tc_strength_dry":    "ATC干地强度倍率    (曲线y值倍率)",
    "tc_strength_wet":    "ATC湿地强度倍率    (曲线y值倍率)",
    "tc_peak_slip":       "ATC峰值滑移倍率    (y值倍率)",
    "tc_grip_factor":     "ATC抓地系数倍率    (原始0.994)",
    "tc_deact_rate":      "ATC去激活速率      (原始0.033, 越大TC退出越快)",
    "abs_grip":           "ABS抓地系数倍率    (原始0.990)",
    "abs_peak_slip_front":"ABS前轮峰值滑移倍率(原始1.55)",
    "abs_peak_slip_rear": "ABS后轮峰值滑移倍率(原始0.90)",
    "abs_brake_scalar":   "ABS制动力标量倍率  (原始1.00)",
    "collision_damage":   "碰撞轮胎损伤倍率   (0=无损伤)",
    "throttle_maps_mode": "ThrottleMap预设    (stock|better|custom)",
}

# ============================================================
# ThrottleMap预设
# ============================================================
THROTTLE_PRESETS = {
    "better": {
        # Better TC and ABS: 油门响应优化 (maps 5-8)
        5:  {0.066: 0.09, 0.156: 0.19, 0.23: 0.29, 0.332: 0.39,
             0.443: 0.5, 0.547: 0.6, 0.674: 0.71, 0.8: 0.81, 0.89: 0.91},
        6:  {0.065: 0.085, 0.146: 0.185, 0.216: 0.285, 0.313: 0.385,
             0.418: 0.49, 0.518: 0.59, 0.64: 0.7, 0.775: 0.8, 0.875: 0.9},
        7:  {0.06: 0.08, 0.135: 0.18, 0.202: 0.28, 0.296: 0.38,
             0.398: 0.48, 0.496: 0.58, 0.616: 0.69, 0.745: 0.79, 0.865: 0.89},
        8:  {0.056: 0.075, 0.127: 0.175, 0.192: 0.275, 0.285: 0.375,
             0.385: 0.475, 0.485: 0.575, 0.605: 0.68, 0.73: 0.78, 0.86: 0.88},
    },
}

# ============================================================
# 工具函数
# ============================================================

def parse_y(val_str):
    """将 y 值字符串转为 float"""
    try:
        return float(val_str.strip().strip('"'))
    except (ValueError, AttributeError):
        return None


def load_params_from_args(args):
    """将命令行参数转为参数字典（只包含显式设置的）"""
    param_map = {
        "engine_power":       args.engine_power,
        "ers_power":          args.ers_power,
        "ers_harvest":        args.ers_harvest,
        "ers_deploy":         args.ers_deploy,
        "ers_store":          args.ers_store,
        "ers_harvest_eff":    args.ers_harvest_eff,
        "drs_speed":          args.drs_speed,
        "drs_angle":          args.drs_angle,
        "body_drag":          args.body_drag,
        "fuel_mult":          args.fuel_mult,
        "chassis_mass":       args.chassis_mass,
        "rear_grip":          args.rear_grip,
        "tc_strength_dry":    args.tc_strength_dry,
        "tc_strength_wet":    args.tc_strength_wet,
        "tc_peak_slip":       args.tc_peak_slip,
        "tc_grip_factor":     args.tc_grip_factor,
        "tc_deact_rate":      args.tc_deact_rate,
        "abs_grip":           args.abs_grip,
        "abs_peak_slip_front":args.abs_peak_slip_front,
        "abs_peak_slip_rear": args.abs_peak_slip_rear,
        "abs_brake_scalar":   args.abs_brake_scalar,
        "collision_damage":   args.collision_damage,
        "throttle_maps_mode": args.throttle_maps_mode,
    }
    # 只保留非默认值的参数
    params = {}
    for k, v in param_map.items():
        default_k = k if k != "throttle_maps_mode" else "stock"
        if v is not None and v != DEFAULT_PARAMS.get(k):
            params[k] = v
    return params


def load_params_from_file(path):
    """从JSON文件加载参数"""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_params_to_file(params, path):
    """保存参数到JSON文件"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(params, f, indent=2, ensure_ascii=False)
    print(f"  配置已保存: {path}")


# ============================================================
# XML 修改函数
# ============================================================

def modify_revs_power(content, multiplier):
    """引擎功率倍率: RevsPowerSpline 所有 y 值 ×multiplier"""
    pattern = r'(<RevsPowerSpline[^>]*>.*?</RevsPowerSpline>)'
    m = re.search(pattern, content, re.DOTALL)
    if not m:
        return content, 0

    def scale_y(m2):
        prefix = m2.group(1)
        y_str = m2.group(2)
        suffix = m2.group(4)
        y_val = float(y_str)
        new_y = int(y_val * multiplier)
        return f'{prefix}{new_y}{suffix}'

    section = m.group(1)
    new_section = re.sub(
        r'(<SplineElement x="[^"]*" y=")(\d+)(\.?\d*)(" op=)',
        scale_y, section
    )
    content = content.replace(section, new_section)
    n = section.count('<SplineElement')
    return content, n


def modify_ers_values(content, params):
    """ERS参数批量修改"""
    changes = 0

    if "ers_power" in params and params["ers_power"] != 1.0:
        m = re.search(r'(<MaxDeployPower value=")([^"]+)(" />)', content)
        if m:
            old_v = float(m.group(2))
            new_v = int(old_v * params["ers_power"])
            content = content.replace(m.group(0),
                f'<MaxDeployPower value="{new_v}" />')
            changes += 1

    for param_key, tag, old_default in [
        ("ers_harvest", "HarvestLimitMGUK", 2.0e6),
        ("ers_deploy", "DeployLimitMGUK", 4.0e6),
        ("ers_store", "EnergyStoreCapacity", 4.0e6),
    ]:
        if param_key in params and params[param_key] != 1.0:
            pattern = rf'(<{tag} value=")([^"]+)(" />)'
            m = re.search(pattern, content)
            if m:
                old_val = float(m.group(2))
                new_val = old_val * params[param_key]
                content = content.replace(m.group(0),
                    f'<{tag} value="{new_val:.1e}" />')
                changes += 1

    if "ers_harvest_eff" in params and params["ers_harvest_eff"] != 1.0:
        mult = params["ers_harvest_eff"]
        for tag in ["EnergyHarvestEfficencyMGUK", "EnergyHarvestEfficencyMGUH"]:
            pattern = rf'(<{tag} value=")([^"]+)(" />)'
            m = re.search(pattern, content)
            if m:
                old_v = float(m.group(2))
                new_v = old_v * mult
                content = content.replace(m.group(0),
                    f'<{tag} value="{new_v:.2f}" />')
                changes += 1

    return content, changes


def modify_drs(content, params):
    """DRS参数修改"""
    changes = 0

    if "drs_speed" in params:
        pattern = r'(<DRSOpenCloseSpeed value=")([^"]+)(" />)'
        m = re.search(pattern, content)
        if m:
            content = content.replace(m.group(0),
                f'<DRSOpenCloseSpeed value="{params["drs_speed"]}" />')
            changes += 1

    if "drs_angle" in params:
        pattern = r'(<DRSRotationAngleRadians value=")([^"]+)(" />)'
        m = re.search(pattern, content)
        if m:
            content = content.replace(m.group(0),
                f'<DRSRotationAngleRadians value="{params["drs_angle"]}" />')
            changes += 1

    return content, changes


def modify_body_drag(content, multiplier):
    """车身阻力系数倍率"""
    def scale_drag(m):
        prefix = m.group(1)
        val = float(m.group(2))
        rest = m.group(3)
        new_val = val * multiplier
        return f'{prefix}{new_val:.6f}{rest}'

    new_content, n = re.subn(
        r'(<BodyDragCoeffMin value=")([^"]+)(" />)',
        scale_drag, content
    )
    return new_content, n


def modify_fuel(content, multiplier):
    """油耗倍率: FuelBsfcMin/Max ×multiplier"""
    changes = 0
    for tag in ["FuelBsfcMin", "FuelBsfcMax"]:
        pattern = rf'(<{tag} value=")([^"]+)(" />)'
        def scale_fuel(m, _tag=tag):
            prefix = m.group(1)
            val = float(m.group(2))
            rest = m.group(3)
            new_val = val * multiplier
            return f'{prefix}{new_val:.3E}{rest}'
        new_content, n = re.subn(pattern, scale_fuel, content, count=1)
        if n:
            content = new_content
            changes += 1
    return content, changes


def modify_chassis(content, mass_kg):
    """底盘质量修改"""
    if mass_kg <= 0:
        return content, 0

    pattern = (r'(<Chassis>\s*<Mass value=")(\d+)(" />'
               r'\s*<MOIX value=")(\d+)(" />'
               r'\s*<MOIY value=")(\d+)(" />'
               r'\s*<MOIZ value=")(\d+)')
    m = re.search(pattern, content)
    if not m:
        return content, 0

    old_mass = float(m.group(2))
    ratio = (mass_kg / old_mass) ** 2

    old_moi_x = float(m.group(4))
    old_moi_y = float(m.group(6))
    old_moi_z = float(m.group(8))

    new_moi_x = max(100, int(old_moi_x * ratio))
    new_moi_y = max(100, int(old_moi_y * ratio))
    new_moi_z = max(10, int(old_moi_z * ratio))

    old_block = m.group(0)
    new_block = (
        f'<Chassis>\n'
        f'    <Mass value="{mass_kg}" />\n'
        f'    <MOIX value="{new_moi_x}" />\n'
        f'    <MOIY value="{new_moi_y}" />\n'
        f'    <MOIZ value="{new_moi_z}"'
    )

    content = content.replace(old_block, new_block, 1)
    return content, 1


def modify_rear_grip(content, multiplier):
    """后轮抓地力倍率"""
    pattern = (r'(<TyreWidth value="0\.456" />\s*<TyreRadius value="[^"]*" />'
               r'\s*<AlloyRadius value="[^"]*" />'
               r'\s*<MinGripMultiplier value=")([^"]+)'
               r'(" />\s*<MaxGripMultiplier value="[^"]*" />'
               r'\s*<GripMultiplier value=")([^"]+)')

    def scale_grip(m):
        return (m.group(1) + str(round(float(m.group(2)) * multiplier, 2)) +
                m.group(3) + str(round(float(m.group(4)) * multiplier, 3)))

    new_content, n = re.subn(pattern, scale_grip, content, count=1)
    return new_content, n


def modify_abs(content, params):
    """ABS参数修改"""
    changes = 0

    if "abs_grip" in params and params["abs_grip"] != 1.0:
        mult = params["abs_grip"]
        for tag in ["ABSOnGripFactorPlayer", "ABSOnGripFactorPlayerWet"]:
            pattern = rf'(<{tag} value=")([^"]+)(" />)'
            m = re.search(pattern, content)
            if m:
                old_v = float(m.group(2))
                new_v = old_v * mult
                content = content.replace(m.group(0),
                    f'<{tag} value="{new_v:.3f}" />')
                changes += 1

    if "abs_peak_slip_front" in params and params["abs_peak_slip_front"] != 1.0:
        mult = params["abs_peak_slip_front"]
        pattern = r'(<SpeedABSPeakSlipFactorSplineFront[^>]*>.*?</SpeedABSPeakSlipFactorSplineFront>)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            section = m.group(1)
            def scale_y(m2):
                p = m2.group(1)
                y = float(m2.group(2))
                r = m2.group(3)
                return f'{p}{y * mult:.2f}{r}'
            new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
            content = content.replace(section, new_section)
            changes += 1

    if "abs_peak_slip_rear" in params and params["abs_peak_slip_rear"] != 1.0:
        mult = params["abs_peak_slip_rear"]
        pattern = r'(<SpeedABSPeakSlipFactorSplineRear[^>]*>.*?</SpeedABSPeakSlipFactorSplineRear>)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            section = m.group(1)
            def scale_y(m2):
                p = m2.group(1)
                y = float(m2.group(2))
                r = m2.group(3)
                return f'{p}{y * mult:.2f}{r}'
            new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
            content = content.replace(section, new_section)
            changes += 1

    if "abs_brake_scalar" in params and params["abs_brake_scalar"] != 1.0:
        mult = params["abs_brake_scalar"]
        pattern = r'(<SpeedABSMaxBrakingScalarSpline[^>]*>.*?</SpeedABSMaxBrakingScalarSpline>)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            section = m.group(1)
            def scale_y(m2):
                p = m2.group(1)
                y = float(m2.group(2))
                r = m2.group(3)
                return f'{p}{y * mult:.2f}{r}'
            new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
            content = content.replace(section, new_section)
            changes += 1

    return content, changes


def modify_tc_values(content, params):
    """ATC/TC参数修改"""
    changes = 0

    if "tc_grip_factor" in params and params["tc_grip_factor"] != 1.0:
        mult = params["tc_grip_factor"]
        for tag in ["ATCMediumGripFactorPlayer", "ATCMediumGripFactorPlayerWet"]:
            pattern = rf'(<{tag} value=")([^"]+)(" />)'
            m = re.search(pattern, content)
            if m:
                old_v = float(m.group(2))
                new_v = old_v * mult
                content = content.replace(m.group(0),
                    f'<{tag} value="{new_v:.3f}" />')
                changes += 1

    if "tc_deact_rate" in params and params["tc_deact_rate"] != DEFAULT_PARAMS["tc_deact_rate"]:
        pattern = r'(<ATCDeActivationRate value=")([^"]+)(" />)'
        m = re.search(pattern, content)
        if m:
            content = content.replace(m.group(0),
                f'<ATCDeActivationRate value="{params["tc_deact_rate"]}" />')
            changes += 1

    if "tc_strength_dry" in params and params["tc_strength_dry"] != 1.0:
        mult = params["tc_strength_dry"]
        pattern = r'(<ATCStrengthThrottleFactorSpline[^>]*>.*?</ATCStrengthThrottleFactorSpline>)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            section = m.group(1)
            def scale_y(m2):
                p = m2.group(1)
                y = float(m2.group(2))
                r = m2.group(3)
                return f'{p}{y * mult:.2f}{r}'
            new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
            content = content.replace(section, new_section)
            changes += 1

    if "tc_strength_wet" in params and params["tc_strength_wet"] != 1.0:
        mult = params["tc_strength_wet"]
        pattern = r'(<ATCStrengthThrottleFactorSplineWet[^>]*>.*?</ATCStrengthThrottleFactorSplineWet>)'
        m = re.search(pattern, content, re.DOTALL)
        if m:
            section = m.group(1)
            def scale_y(m2):
                p = m2.group(1)
                y = float(m2.group(2))
                r = m2.group(3)
                return f'{p}{y * mult:.2f}{r}'
            new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
            content = content.replace(section, new_section)
            changes += 1

    if "tc_peak_slip" in params and params["tc_peak_slip"] != 1.0:
        mult = params["tc_peak_slip"]
        for tag in ["SpeedATCPeakSlipFactorSpline", "SpeedATCPeakSlipFactorSplineWet"]:
            pattern = rf'(<{tag}[^>]*>.*?</{tag}>)'
            m = re.search(pattern, content, re.DOTALL)
            if m:
                section = m.group(1)
                def scale_y(m2):
                    p = m2.group(1)
                    y = float(m2.group(2))
                    r = m2.group(3)
                    return f'{p}{y * mult:.2f}{r}'
                new_section = re.sub(r'(y=")([^"]+)(" )', scale_y, section)
                content = content.replace(section, new_section)
                changes += 1

    return content, changes


def modify_throttle_maps(content, mode, custom_map=None):
    """ThrottleMap修改"""
    if mode == "stock":
        return content, 0

    presets = THROTTLE_PRESETS.get(mode)
    if not presets and mode == "custom":
        presets = custom_map
    if not presets:
        return content, 0

    changes = 0
    copy_to_9_14 = presets.pop("_copy_to_9_14", False) if isinstance(presets, dict) else False

    for map_num, replacements in presets.items():
        if not isinstance(map_num, int):
            continue
        lines = content.split('\n')
        in_target = False
        new_lines = []
        found = False

        for line in lines:
            stripped = line.strip()
            if f'<ThrottleMap{map_num} ' in stripped and 'numVertices' in stripped:
                in_target = True
                new_lines.append(line)
                continue
            if in_target:
                if '<SplineElement' in stripped:
                    modified = line
                    for old_y, new_y in replacements.items():
                        old_str = f'y="{old_y}"'
                        new_str = f'y="{new_y}"'
                        if old_str in modified:
                            modified = modified.replace(old_str, new_str, 1)
                            found = True
                            break
                    new_lines.append(modified)
                elif '</ThrottleMap' in stripped:
                    in_target = False
                    new_lines.append(line)
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)

        if found:
            content = '\n'.join(new_lines)
            changes += 1

    # 复制 5-8 到 9-14（旧版best预设兼容，当前better预设不使用）
    if copy_to_9_14:
        def get_tmap_y_vals(content, map_num):
            pattern = rf'<ThrottleMap{map_num}\s+numVertices="(\d+)".*?</ThrottleMap{map_num}>'
            m = re.search(pattern, content, re.DOTALL)
            if not m:
                return None, []
            section = m.group(0)
            y_vals = re.findall(r'y="([^"]+)"', section)
            return int(m.group(1)), y_vals

        nv, y_vals_5 = get_tmap_y_vals(content, 5)
        if y_vals_5:
            for dest_map in range(9, 15):
                nv_dest, _ = get_tmap_y_vals(content, dest_map)
                if nv_dest and nv_dest == nv:
                    pattern = rf'<ThrottleMap{dest_map}\s+numVertices="{nv_dest}"(.*?)</ThrottleMap{dest_map}>'
                    m = re.search(pattern, content, re.DOTALL)
                    if m:
                        x_vals = re.findall(r'x="([^"]+)"', m.group(1))
                        new_lines = [f'    <ThrottleMap{dest_map} numVertices="{nv}">']
                        for i in range(nv):
                            new_lines.append(
                                f'      <SplineElement x="{x_vals[i]}" y="{y_vals_5[i]}" op="=" />'
                            )
                        new_lines.append(f'    </ThrottleMap{dest_map}>')
                        content = content.replace(m.group(0), '\n'.join(new_lines))
                        changes += 1

    return content, changes


def modify_collision(content, multiplier):
    """碰撞轮胎损伤倍率"""
    pattern = r'(<CollisionSpeedTyreDamageRateSpline[^>]*>.*?</CollisionSpeedTyreDamageRateSpline>)'

    def scale_y(m):
        section = m.group(1)

        def scale_val(m2):
            p = m2.group(1)
            y = float(m2.group(2))
            r = m2.group(3)
            new_y = min(1.0, y * multiplier)
            return f'{p}{new_y:.2f}{r}'

        return re.sub(r'(y=")([^"]+)(" )', scale_val, section)

    new_content, n = re.subn(pattern, scale_y, content)
    return new_content, n


# ============================================================
# ERS低档位限制修改（低档位限制ERS部署以保证操控）
# ============================================================
ERS_GEAR_MODIFIERS = {
    "medium": {
        1: 0.0, 2: 0.08, 3: 0.20, 4: 0.40,
        5: 0.55, 6: 0.60, 7: 0.55, 8: 0.50,
    },
    "overtake": {
        1: 0.0, 2: 0.15, 3: 0.35, 4: 0.55,
        5: 0.80, 6: 0.90, 7: 1.00, 8: 1.00,
    },
    "hotlap": {
        1: 0.0, 2: 0.10, 3: 0.30, 4: 0.50,
        5: 0.75, 6: 0.85, 7: 0.80, 8: 0.75,
    },
}


def modify_ers_gear_limits(content):
    """修改ERS低档位部署限制（配合高功率ERS使用）"""
    changes = 0
    for mode_name, gear_vals in ERS_GEAR_MODIFIERS.items():
        mode_num = {"medium": 1, "overtake": 2, "hotlap": 3}[mode_name]
        pattern = rf'(<Mode name="{mode_num}">.*?<Name value="[^"]*" />)'
        m = re.search(pattern, content, re.DOTALL)
        if not m:
            continue

        header = m.group(1)
        old_modes = re.search(
            rf'{re.escape(header)}(.*?)</Mode>',
            content, re.DOTALL
        )
        if not old_modes:
            continue

        old_block = old_modes.group(0)
        new_lines = [f'    <Mode name="{mode_num}">']
        new_lines.append(f'      <Name value="{mode_name.capitalize()}" />')
        for gear in range(1, 9):
            val = gear_vals.get(gear, 0.0)
            gear_names = ["", "First", "Second", "Third", "Fourth",
                          "Fifth", "Sixth", "Seventh", "Eighth"]
            new_lines.append(f'      <{gear_names[gear]}GearModifier value="{val}" />')
        new_lines.append('    </Mode>')

        content = content.replace(old_block, '\n'.join(new_lines))
        changes += 1

    return content, changes


# ============================================================
# 主修改入口
# ============================================================

def apply_all_modifications(content, params):
    """按顺序应用所有修改，返回修改后的content和变更列表"""
    changes = []

    # 1. ThrottleMap (TC预设)
    if "throttle_maps_mode" in params and params["throttle_maps_mode"] != "stock":
        custom = params.get("throttle_custom_map")
        content, n = modify_throttle_maps(
            content, params["throttle_maps_mode"], custom
        )
        if n:
            changes.append(f"ThrottleMap({params['throttle_maps_mode']}): {n}张map")

    # 2. TC参数
    tc_params = {k: v for k, v in params.items()
                 if k.startswith("tc_") and k != "throttle_maps_mode"
                 and k != "throttle_custom_map"}
    if any(v != 1.0 and v != 0.033 for v in tc_params.values()):
        content, n = modify_tc_values(content, params)
        if n:
            changes.append(f"ATC参数: {n}项修改")

    # 3. ERS档位限制
    if params.get("ers_power", 1.0) > 1.0 or params.get("engine_power", 1.0) > 1.0:
        content, n = modify_ers_gear_limits(content)
        if n:
            changes.append(f"ERS档位限制: {n}个mode")

    # 4. 引擎功率
    ep = params.get("engine_power", 1.0)
    if ep != 1.0:
        content, n = modify_revs_power(content, ep)
        if n:
            changes.append(f"引擎功率×{ep} ({n}个采样点)")

    # 5. 油耗
    fm = params.get("fuel_mult", 1.0)
    if fm != 1.0:
        content, n = modify_fuel(content, fm)
        if n:
            changes.append(f"油耗×{fm}")

    # 6. ERS参数
    ers_keys = ["ers_power", "ers_harvest", "ers_deploy", "ers_store", "ers_harvest_eff"]
    if any(params.get(k, 1.0) != 1.0 for k in ers_keys):
        content, n = modify_ers_values(content, params)
        if n:
            changes.append(f"ERS参数: {n}项修改")

    # 7. DRS
    drs_keys = ["drs_speed", "drs_angle"]
    if any(k in params for k in drs_keys):
        content, n = modify_drs(content, params)
        if n:
            changes.append(f"DRS: {n}项修改")

    # 8. 后轮抓地力
    rg = params.get("rear_grip", 1.0)
    if rg != 1.0:
        content, n = modify_rear_grip(content, rg)
        if n:
            changes.append(f"后轮抓地力×{rg}")

    # 9. 车身阻力
    bd = params.get("body_drag", 1.0)
    if bd != 1.0:
        content, n = modify_body_drag(content, bd)
        if n:
            changes.append(f"车身阻力×{bd}")

    # 10. ABS
    abs_keys = ["abs_grip", "abs_peak_slip_front", "abs_peak_slip_rear", "abs_brake_scalar"]
    if any(params.get(k, 1.0) != 1.0 for k in abs_keys):
        content, n = modify_abs(content, params)
        if n:
            changes.append(f"ABS: {n}项修改")

    # 11. 碰撞
    cd = params.get("collision_damage", 1.0)
    if cd != 1.0:
        content, n = modify_collision(content, cd)
        if n:
            changes.append(f"碰撞损伤×{cd}")

    # 12. 底盘质量
    cm = params.get("chassis_mass", 0)
    if cm > 0:
        content, n = modify_chassis(content, cm)
        if n:
            changes.append(f"底盘质量{cm}kg")

    return content, changes


# ============================================================
# ERP注入
# ============================================================

def inject_erp(erp_source, xml_path, output_erp):
    """调用PowerShell inject_erp.ps1 注入修改"""
    if not os.path.exists(PS_INJECT):
        print(f"    [错误] 注入脚本不存在: {PS_INJECT}")
        return False
    if not all(os.path.exists(p) for p in [erp_source, xml_path]):
        print(f"    [错误] 源文件不存在")
        return False

    pwsh = shutil.which("pwsh") or shutil.which("pwsh.exe") or "pwsh"
    cmd = [pwsh, "-ExecutionPolicy", "Bypass", "-NoProfile", "-File",
           PS_INJECT, "-ErpPath", erp_source,
           "-XmlPath", xml_path,
           "-OutputPath", output_erp]

    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        for line in r.stdout.split('\n'):
            line = line.strip()
            if line and ("[OK]" in line or "Error" in line):
                print(f"    {line}")
        if r.returncode != 0:
            print(f"    [错误] ERP注入失败 (exit {r.returncode})")
            return False
        return True
    except subprocess.TimeoutExpired:
        print(f"    [错误] ERP注入超时")
        return False
    except Exception as e:
        print(f"    [错误] ERP注入异常: {e}")
        return False


# ============================================================
# 构建Mod
# ============================================================

def build_mod(mod_name, params, player_team=None, skip_erp_inject=False):
    """
    构建Mod
    - mod_name: 模组名（用于输出目录和ZIP文件名）
    - params: 参数字典
    - player_team: 玩家车队（None=所有车队）
    - skip_erp_inject: True=仅生成XML，不注入ERP(更快)
    """
    out_dir = os.path.join(BASE_DIR, mod_name)
    teams_out = os.path.join(out_dir, "F1 25", "2025_asset_groups",
                             "f1_2025_vehicle_package", "teams")

    # 清理旧输出
    if os.path.exists(out_dir):
        shutil.rmtree(out_dir)

    teams = sorted([
        d for d in os.listdir(FRESH_BASE)
        if os.path.isdir(os.path.join(FRESH_BASE, d))
    ])

    print(f"\n{'='*60}")
    print(f"  构建Mod: {mod_name}")
    print(f"  车队: {len(teams)}支" +
          (f" (玩家={player_team})" if player_team else " (全部)"))
    print(f"  ERP注入: {'跳过' if skip_erp_inject else '启用'}")
    print(f"{'='*60}")

    all_stats = {}
    erp_ok = erp_fail = 0
    processed = 0

    for team in teams:
        team_dir = os.path.join(FRESH_BASE, team, "wep")
        xml_files = glob.glob(os.path.join(team_dir, "*.vtf.xml"))
        if not xml_files:
            continue

        xml_path = xml_files[0]
        xml_basename = os.path.basename(xml_path)

        # 读XML
        with open(xml_path, "r", encoding="utf-8") as f:
            content = f.read()

        # 应用修改
        new_content, changes = apply_all_modifications(content, params)

        # 写修改后的XML
        team_out = os.path.join(teams_out, team, "wep")
        os.makedirs(team_out, exist_ok=True)
        out_xml = os.path.join(team_out, xml_basename)
        with open(out_xml, "w", encoding="utf-8") as f:
            f.write(new_content)

        # 处理ERP
        is_player = (player_team is None or team == player_team)
        erp_source_dir = GAME_ERP if os.path.exists(GAME_ERP) else FRESH_BASE

        wep_dir = os.path.join(erp_source_dir, team, "wep")
        erp_files = glob.glob(os.path.join(wep_dir, "*.erp"))

        for erp_file in erp_files:
            erp_basename = os.path.basename(erp_file)
            output_erp = os.path.join(team_out, erp_basename)

            if is_player and not skip_erp_inject:
                ok = inject_erp(erp_file, out_xml, output_erp)
                if ok:
                    erp_ok += 1
                else:
                    erp_fail += 1
                    shutil.copy2(erp_file, output_erp)
            else:
                shutil.copy2(erp_file, output_erp)

        processed += 1
        all_stats[team] = changes

        mark = " [修改+注入]" if is_player else " [原始]"
        status = f"  {team}{mark}: {len(changes)}项修改"
        if changes:
            short = ", ".join(c.split(":")[0][:50] for c in changes[:3])
            status += f" [{short}]"
        print(status)

    # 复制共享文件 （common.erp, common_fom.erp）
    game_teams_dir = GAME_ERP
    for shared in ["common.erp", "common_fom.erp"]:
        src = os.path.join(game_teams_dir, shared)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(teams_out, shared))

    # fom_car 目录
    fom_src = os.path.join(game_teams_dir, "fom_car")
    fom_dst = os.path.join(teams_out, "fom_car")
    if os.path.exists(fom_src) and not os.path.exists(fom_dst):
        shutil.copytree(fom_src, fom_dst)

    # 输出统计
    print(f"\n  处理: {processed}支车队")
    print(f"  ERP注入: {erp_ok}成功, {erp_fail}失败")
    print(f"  输出目录: {out_dir}")

    if not skip_erp_inject:
        all_c = [item for sublist in all_stats.values() for item in sublist]
        from collections import Counter
        stats = Counter(all_c)
        print(f"\n  修改统计:")
        for item, count in stats.most_common(15):
            print(f"    {item}: {count}次")

    # 打包ZIP
    zip_path = os.path.join(BASE_DIR, f"{mod_name}.zip")
    print(f"\n  打包ZIP: {zip_path}")
    _make_zip(out_dir, zip_path, mod_name)

    # 清理临时目录
    shutil.rmtree(out_dir)
    print(f"  临时目录已清理: {out_dir}")

    return zip_path


def _make_zip(source_dir, output_zip, arc_root):
    """将source_dir打包为ZIP，内部以 arc_root 为根目录"""
    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(source_dir):
            for file in files:
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, source_dir)
                arc_name = os.path.join(arc_root, rel_path)
                zf.write(full_path, arc_name)
    total_size = os.path.getsize(output_zip)
    print(f"  ZIP大小: {total_size / 1024 / 1024:.1f} MB")


# ============================================================
# 列出参数
# ============================================================

def list_params(params=None):
    """显示所有参数及其当前值"""
    if params is None:
        params = DEFAULT_PARAMS

    print(f"\n{'='*60}")
    print(f"  F1 25 Mod Editor - 可调参数")
    print(f"{'='*60}")
    print(f"  {'参数名':<25s} {'当前值':<15s} 说明")
    print(f"  {'-'*55}")

    for key, desc in PARAM_DESCRIPTIONS.items():
        val = params.get(key, DEFAULT_PARAMS.get(key, ""))
        if isinstance(val, float):
            val_str = f"{val:.3f}"
        elif isinstance(val, dict):
            val_str = "(dict)"
        else:
            val_str = str(val)
        print(f"  {key:<25s} {val_str:<15s} {desc}")

    print(f"\n  用法: python modder.py build --name <name> --<参数名> <值>")
    print(f"  示例: python modder.py build --name \"Boost\" --engine-power 1.45 --ers-power 2.0")


# ============================================================
# 命令行入口
# ============================================================

def build_parser():
    import argparse
    p = argparse.ArgumentParser(
        description="F1 25 Mod Editor Tool - 通过倍率调整生成Mod ZIP",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    sub = p.add_subparsers(dest="command", help="子命令")

    # --- list-params ---
    p_list = sub.add_parser("list-params", help="列出所有可调参数及当前默认值")

    # --- build ---
    p_build = sub.add_parser("build", help="构建Mod并打包ZIP")
    p_build.add_argument("--name", required=True, help="Mod名称（用于ZIP文件名）")
    p_build.add_argument("--player-team", default=None,
                         help="玩家车队名（仅修改该车队，AI保持原始）")
    p_build.add_argument("--no-erp", action="store_true",
                         help="跳过ERP注入（仅生成XML，更快）")

    # 所有调整参数
    g_params = p_build.add_argument_group("调整参数")
    g_params.add_argument("--engine-power", type=float, default=None,
                          help="引擎功率倍率 (1.45≈800kW)")
    g_params.add_argument("--ers-power", type=float, default=None,
                          help="ERS最大部署功率倍率")
    g_params.add_argument("--ers-harvest", type=float, default=None,
                          help="ERS回收限值倍率")
    g_params.add_argument("--ers-deploy", type=float, default=None,
                          help="ERS部署限值倍率")
    g_params.add_argument("--ers-store", type=float, default=None,
                          help="ERS储能容量倍率")
    g_params.add_argument("--ers-harvest-eff", type=float, default=None,
                          help="ERS回收效率倍率")
    g_params.add_argument("--drs-speed", type=float, default=None,
                          help="DRS打开速度 (km/h)")
    g_params.add_argument("--drs-angle", type=float, default=None,
                          help="DRS旋转角度弧度")
    g_params.add_argument("--body-drag", type=float, default=None,
                          help="车身阻力系数倍率 (<1=更低阻力)")
    g_params.add_argument("--fuel-mult", type=float, default=None,
                          help="油耗倍率")
    g_params.add_argument("--chassis-mass", type=int, default=None,
                          help="底盘质量kg (0=保持原始)")
    g_params.add_argument("--rear-grip", type=float, default=None,
                          help="后轮抓地力倍率")
    g_params.add_argument("--tc-strength-dry", type=float, default=None,
                          help="ATC干地强度倍率")
    g_params.add_argument("--tc-strength-wet", type=float, default=None,
                          help="ATC湿地强度倍率")
    g_params.add_argument("--tc-peak-slip", type=float, default=None,
                          help="ATC峰值滑移倍率")
    g_params.add_argument("--tc-grip-factor", type=float, default=None,
                          help="ATC抓地系数倍率")
    g_params.add_argument("--tc-deact-rate", type=float, default=None,
                          help="ATC去激活速率")
    g_params.add_argument("--abs-grip", type=float, default=None,
                          help="ABS抓地系数倍率")
    g_params.add_argument("--abs-peak-slip-front", type=float, default=None,
                          help="ABS前轮峰值滑移倍率")
    g_params.add_argument("--abs-peak-slip-rear", type=float, default=None,
                          help="ABS后轮峰值滑移倍率")
    g_params.add_argument("--abs-brake-scalar", type=float, default=None,
                          help="ABS制动力标量倍率")
    g_params.add_argument("--collision-damage", type=float, default=None,
                          help="碰撞轮胎损伤倍率")
    g_params.add_argument("--throttle-maps-mode", type=str, default=None,
                          choices=["stock", "better"],
                          help="ThrottleMap TC预设")

    # 配置文件
    g_cfg = p_build.add_argument_group("配置文件")
    g_cfg.add_argument("--load-config", type=str, default=None,
                       help="从JSON文件加载参数")

    # --- save-config ---
    p_save = sub.add_parser("save-config", help="保存当前参数到JSON配置文件")
    p_save.add_argument("path", help="配置文件路径 (.json)")
    p_save.add_argument("--engine-power", type=float, default=None)
    p_save.add_argument("--ers-power", type=float, default=None)
    p_save.add_argument("--ers-harvest", type=float, default=None)
    p_save.add_argument("--ers-deploy", type=float, default=None)
    p_save.add_argument("--ers-store", type=float, default=None)
    p_save.add_argument("--ers-harvest-eff", type=float, default=None)
    p_save.add_argument("--drs-speed", type=float, default=None)
    p_save.add_argument("--drs-angle", type=float, default=None)
    p_save.add_argument("--body-drag", type=float, default=None)
    p_save.add_argument("--fuel-mult", type=float, default=None)
    p_save.add_argument("--chassis-mass", type=int, default=None)
    p_save.add_argument("--rear-grip", type=float, default=None)
    p_save.add_argument("--tc-strength-dry", type=float, default=None)
    p_save.add_argument("--tc-strength-wet", type=float, default=None)
    p_save.add_argument("--tc-peak-slip", type=float, default=None)
    p_save.add_argument("--tc-grip-factor", type=float, default=None)
    p_save.add_argument("--tc-deact-rate", type=float, default=None)
    p_save.add_argument("--abs-grip", type=float, default=None)
    p_save.add_argument("--abs-peak-slip-front", type=float, default=None)
    p_save.add_argument("--abs-peak-slip-rear", type=float, default=None)
    p_save.add_argument("--abs-brake-scalar", type=float, default=None)
    p_save.add_argument("--collision-damage", type=float, default=None)
    p_save.add_argument("--throttle-maps-mode", type=str, default=None,
                        choices=["stock", "better"])

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "list-params" or args.command is None:
        list_params()
        return

    if args.command == "save-config":
        params = load_params_from_args(args)
        if not params:
            print("  未指定任何参数，保存默认配置（空对象）")
        save_params_to_file(params, args.path)
        return

    if args.command == "build":
        # 合并参数：先加载配置文件的，再用命令行覆盖
        params = {}
        if args.load_config:
            params.update(load_params_from_file(args.load_config))
        params.update(load_params_from_args(args))

        if not params:
            print("\n  未指定任何调整参数，将生成原始数据的副本")
            yn = input("  是否继续? (y/N): ")
            if yn.lower() != "y":
                print("  已取消")
                return

        zip_path = build_mod(
            mod_name=args.name,
            params=params,
            player_team=args.player_team,
            skip_erp_inject=args.no_erp,
        )
        if zip_path:
            print(f"\n  [OK] Mod已生成: {zip_path}")
            print(f"  [提示] 将ZIP文件解压到 F1 25 游戏目录即可使用")
        return


if __name__ == "__main__":
    main()
