# -*- coding: utf-8 -*-
"""
F1 25 Mod Editor - 图形界面版
==============================
基于官方原始数据(.erp)，通过图形界面调整倍率参数，一键生成Mod ZIP包。

用法:
  python modder_gui.py

说明:
  - 所有默认值已写死在程序内，无需读取游戏数据即可编辑
  - 修改后点击"构建Mod → ZIP"生成可直接使用的ZIP包
  - 支持保存/加载参数配置(.json)
"""

import os, sys, re, json, math, shutil, glob, zipfile, subprocess, threading
from collections import Counter
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext
except ImportError:
    print("错误: 需要 tkinter 支持。Python 安装时需包含 tkinter 模块。")
    sys.exit(1)


# ============================================================
# 路径配置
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
# 默认参数（写死在文件中，不读取游戏数据）
# ============================================================
DEFAULT_PARAMS = {
    "engine_power":       1.0,      # 引擎功率倍率
    "ers_power":          1.0,      # ERS部署功率倍率
    "ers_harvest":        1.0,      # ERS回收限值倍率
    "ers_deploy":         1.0,      # ERS部署限值倍率
    "ers_store":          1.0,      # ERS储能容量倍率
    "ers_harvest_eff":    1.0,      # ERS回收效率倍率
    "drs_speed":         13.0,      # DRS打开速度(km/h)
    "drs_angle":          0.646,    # DRS旋转角度(弧度)
    "body_drag":          1.0,      # 车身阻力系数倍率
    "fuel_mult":          1.0,      # 油耗倍率
    "chassis_mass":         0,      # 底盘质量kg(0=原始)
    "rear_grip":          1.0,      # 后轮抓地力倍率
    "tc_strength_dry":    1.0,      # ATC干地强度倍率
    "tc_strength_wet":    1.0,      # ATC湿地强度倍率
    "tc_peak_slip":       1.0,      # ATC峰值滑移倍率
    "tc_grip_factor":     1.0,      # ATC抓地系数倍率
    "tc_deact_rate":      0.033,    # ATC去激活速率
    "abs_grip":           1.0,      # ABS抓地系数倍率
    "abs_peak_slip_front":1.0,      # ABS前轮峰值滑移倍率
    "abs_peak_slip_rear": 1.0,      # ABS后轮峰值滑移倍率
    "abs_brake_scalar":   1.0,      # ABS制动力标量倍率
    "collision_damage":   1.0,      # 碰撞轮胎损伤倍率
    "throttle_maps_mode": "stock",  # ThrottleMap预设
}

# ============================================================
# 参数定义（分组 + 中文名 + 说明 + 步长）
# ============================================================
PARAM_GROUPS = [
    ("引擎", [
        ("engine_power",    "引擎功率倍率",    "RevsPowerSpline y值倍率, 1.45≈800kW", 0.05),
    ]),
    ("ERS 混动系统", [
        ("ers_power",       "ERS部署功率倍率",  "MaxDeployPower倍率, 2.0≈252kW", 0.1),
        ("ers_harvest",     "ERS回收限值倍率",  "HarvestLimitMGUK, 原始2.0e6J", 0.1),
        ("ers_deploy",      "ERS部署限值倍率",  "DeployLimitMGUK, 原始4.0e6J", 0.1),
        ("ers_store",       "ERS储能容量倍率",  "EnergyStoreCapacity, 原始4.0e6J", 0.1),
        ("ers_harvest_eff", "ERS回收效率倍率",  "MGUK/MGUH回收效率, 原始0.95", 0.05),
    ]),
    ("DRS 空气动力", [
        ("drs_speed",       "DRS打开速度",     "km/h, 越小越早打开, 原始13", 1),
        ("drs_angle",       "DRS旋转角度",     "弧度, 越大减阻越多, 原始0.646", 0.01),
        ("body_drag",       "车身阻力系数",     "倍率, <1=更低阻力, 0.90≈-10%", 0.01),
    ]),
    ("燃油/底盘", [
        ("fuel_mult",       "油耗倍率",        ">1=更耗油, <1=更省油", 0.05),
        ("chassis_mass",    "底盘质量(kg)",     "0=保持原始, 620=轻量化", 10),
    ]),
    ("轮胎/抓地力", [
        ("rear_grip",       "后轮抓地力倍率",  "原始1.0, 1.08≈+8%", 0.01),
    ]),
    ("ATC 牵引力控制", [
        ("tc_strength_dry", "ATC干地强度倍率",  "曲线y值倍率, <1=更少干预", 0.05),
        ("tc_strength_wet", "ATC湿地强度倍率",  "曲线y值倍率, <1=更少干预", 0.05),
        ("tc_peak_slip",    "ATC峰值滑移倍率",  "y值倍率, 越大允许更多打滑", 0.05),
        ("tc_grip_factor",  "ATC抓地系数倍率",  "原始0.994, >1=更多TC补偿", 0.01),
        ("tc_deact_rate",   "ATC去激活速率",    "越大TC退出越快, 原始0.033", 0.005),
    ]),
    ("ABS 防抱死", [
        ("abs_grip",            "ABS抓地系数倍率",    "原始0.990", 0.01),
        ("abs_peak_slip_front", "ABS前轮峰值滑移倍率","原始1.55, 越大越晚介入", 0.05),
        ("abs_peak_slip_rear",  "ABS后轮峰值滑移倍率","原始0.90", 0.05),
        ("abs_brake_scalar",    "ABS制动力标量倍率",  "原始1.00, >1=更强刹车", 0.05),
    ]),
    ("碰撞", [
        ("collision_damage", "碰撞轮胎损伤倍率", "0=无损伤, 1=原始, 2=双倍损伤", 0.1),
    ]),
]

# ============================================================
# ThrottleMap TC预设
# ============================================================
THROTTLE_PRESETS = {
    "better": {
        # ThrottleMap 5-8: Better TC and ABS 优化值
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

# ERS档位限制预设
ERS_GEAR_MODIFIERS = {
    "medium":   {1: 0.0, 2: 0.08, 3: 0.20, 4: 0.40, 5: 0.55, 6: 0.60, 7: 0.55, 8: 0.50},
    "overtake": {1: 0.0, 2: 0.15, 3: 0.35, 4: 0.55, 5: 0.80, 6: 0.90, 7: 1.00, 8: 1.00},
    "hotlap":   {1: 0.0, 2: 0.10, 3: 0.30, 4: 0.50, 5: 0.75, 6: 0.85, 7: 0.80, 8: 0.75},
}

TEAMS = [
    ("全部车队", None),
    ("ferrari (法拉利)", "ferrari"),
    ("force_india (印度力量)", "force_india"),
    ("haas (哈斯)", "haas"),
    ("lotus (莲花)", "lotus"),
    ("mclaren (迈凯伦)", "mclaren"),
    ("mercedes (梅赛德斯)", "mercedes"),
    ("myteam_ferrari (自建-法拉利)", "myteam_ferrari"),
    ("myteam_honda (自建-本田)", "myteam_honda"),
    ("myteam_mercedes (自建-梅赛德斯)", "myteam_mercedes"),
    ("myteam_renault (自建-雷诺)", "myteam_renault"),
    ("redbull (红牛)", "redbull"),
    ("sauber (索伯)", "sauber"),
    ("toro_rosso (红牛二队)", "toro_rosso"),
    ("williams (威廉姆斯)", "williams"),
]

THROTTLE_MODES = [
    ("stock (原始)", "stock"),
    ("better (TC+ABS优化)", "better"),
]


# ============================================================
# XML 修改引擎 (移植自 modder.py)
# ============================================================
class ModEngine:
    @staticmethod
    def apply_revs_power(content, mult):
        m = re.search(r'(<RevsPowerSpline[^>]*>.*?</RevsPowerSpline>)', content, re.DOTALL)
        if not m: return content, 0
        section = m.group(1)
        def scale(m2):
            return f'{m2.group(1)}{int(float(m2.group(2)) * mult)}{m2.group(4)}'
        new_sec = re.sub(r'(<SplineElement x="[^"]*" y=")(\d+)(\.?\d*)(" op=)', scale, section)
        content = content.replace(section, new_sec)
        return content, section.count('<SplineElement')

    @staticmethod
    def apply_ers(content, params):
        c = 0
        if "ers_power" in params and params["ers_power"] != 1.0:
            m = re.search(r'(<MaxDeployPower value=")([^"]+)(" />)', content)
            if m:
                new_v = int(float(m.group(2)) * params["ers_power"])
                content = content.replace(m.group(0), f'<MaxDeployPower value="{new_v}" />')
                c += 1
        for key, tag in [("ers_harvest","HarvestLimitMGUK"),("ers_deploy","DeployLimitMGUK"),
                          ("ers_store","EnergyStoreCapacity")]:
            if key in params and params[key] != 1.0:
                m = re.search(rf'(<{tag} value=")([^"]+)(" />)', content)
                if m:
                    new_v = float(m.group(2)) * params[key]
                    content = content.replace(m.group(0), f'<{tag} value="{new_v:.1e}" />')
                    c += 1
        if "ers_harvest_eff" in params and params["ers_harvest_eff"] != 1.0:
            for tag in ["EnergyHarvestEfficencyMGUK","EnergyHarvestEfficencyMGUH"]:
                m = re.search(rf'(<{tag} value=")([^"]+)(" />)', content)
                if m:
                    new_v = float(m.group(2)) * params["ers_harvest_eff"]
                    content = content.replace(m.group(0), f'<{tag} value="{new_v:.2f}" />')
                    c += 1
        return content, c

    @staticmethod
    def apply_drs(content, params):
        c = 0
        if "drs_speed" in params:
            m = re.search(r'(<DRSOpenCloseSpeed value=")([^"]+)(" />)', content)
            if m:
                content = content.replace(m.group(0), f'<DRSOpenCloseSpeed value="{params["drs_speed"]}" />')
                c += 1
        if "drs_angle" in params:
            m = re.search(r'(<DRSRotationAngleRadians value=")([^"]+)(" />)', content)
            if m:
                content = content.replace(m.group(0), f'<DRSRotationAngleRadians value="{params["drs_angle"]}" />')
                c += 1
        return content, c

    @staticmethod
    def apply_body_drag(content, mult):
        def scale(m):
            return f'{m.group(1)}{float(m.group(2))*mult:.6f}{m.group(3)}'
        new_c, n = re.subn(r'(<BodyDragCoeffMin value=")([^"]+)(" />)', scale, content)
        return new_c, n

    @staticmethod
    def apply_fuel(content, mult):
        c = 0
        for tag in ["FuelBsfcMin","FuelBsfcMax"]:
            def scale(m, _t=tag):
                return f'{m.group(1)}{float(m.group(2))*mult:.3E}{m.group(3)}'
            new_c, n = re.subn(rf'(<{tag} value=")([^"]+)(" />)', scale, content, count=1)
            if n: content, c = new_c, c+1
        return content, c

    @staticmethod
    def apply_chassis(content, mass):
        if mass <= 0: return content, 0
        m = re.search(r'(<Chassis>\s*<Mass value=")(\d+)(" />\s*<MOIX value=")(\d+)(" />\s*<MOIY value=")(\d+)(" />\s*<MOIZ value=")(\d+)', content)
        if not m: return content, 0
        ratio = (mass / float(m.group(2))) ** 2
        new_moi = lambda v: max(10, int(int(v)*ratio))
        old = m.group(0)
        new = f'<Chassis>\n    <Mass value="{mass}" />\n    <MOIX value="{new_moi(m.group(4))}" />\n    <MOIY value="{new_moi(m.group(6))}" />\n    <MOIZ value="{new_moi(m.group(8))}"'
        content = content.replace(old, new, 1)
        return content, 1

    @staticmethod
    def apply_rear_grip(content, mult):
        pat = (r'(<TyreWidth value="0\.456" />\s*<TyreRadius value="[^"]*" />\s*<AlloyRadius value="[^"]*" />'
               r'\s*<MinGripMultiplier value=")([^"]+)(" />\s*<MaxGripMultiplier value="[^"]*" />\s*<GripMultiplier value=")([^"]+)')
        def scale(m):
            return m.group(1) + str(round(float(m.group(2))*mult,2)) + m.group(3) + str(round(float(m.group(4))*mult,3))
        new_c, n = re.subn(pat, scale, content, count=1)
        return new_c, n

    @staticmethod
    def apply_tc(content, params):
        c = 0
        if "tc_grip_factor" in params and params["tc_grip_factor"] != 1.0:
            mult = params["tc_grip_factor"]
            for tag in ["ATCMediumGripFactorPlayer","ATCMediumGripFactorPlayerWet"]:
                m = re.search(rf'(<{tag} value=")([^"]+)(" />)', content)
                if m:
                    content = content.replace(m.group(0), f'<{tag} value="{float(m.group(2))*mult:.3f}" />')
                    c += 1
        if "tc_deact_rate" in params:
            m = re.search(r'(<ATCDeActivationRate value=")([^"]+)(" />)', content)
            if m:
                content = content.replace(m.group(0), f'<ATCDeActivationRate value="{params["tc_deact_rate"]}" />')
                c += 1
        def scale_spline(content, tag, mult):
            pat = rf'(<{tag}[^>]*>.*?</{tag}>)'
            m = re.search(pat, content, re.DOTALL)
            if not m: return content, 0
            sec = m.group(1)
            def sc(m2): return f'{m2.group(1)}{float(m2.group(2))*mult:.2f}{m2.group(3)}'
            new_sec = re.sub(r'(y=")([^"]+)(" )', sc, sec)
            content = content.replace(sec, new_sec)
            return content, 1
        if "tc_strength_dry" in params and params["tc_strength_dry"] != 1.0:
            content, n = scale_spline(content, "ATCStrengthThrottleFactorSpline", params["tc_strength_dry"])
            c += n
        if "tc_strength_wet" in params and params["tc_strength_wet"] != 1.0:
            content, n = scale_spline(content, "ATCStrengthThrottleFactorSplineWet", params["tc_strength_wet"])
            c += n
        if "tc_peak_slip" in params and params["tc_peak_slip"] != 1.0:
            for tag in ["SpeedATCPeakSlipFactorSpline","SpeedATCPeakSlipFactorSplineWet"]:
                content, n = scale_spline(content, tag, params["tc_peak_slip"])
                c += n
        return content, c

    @staticmethod
    def apply_abs(content, params):
        c = 0
        if "abs_grip" in params and params["abs_grip"] != 1.0:
            mult = params["abs_grip"]
            for tag in ["ABSOnGripFactorPlayer","ABSOnGripFactorPlayerWet"]:
                m = re.search(rf'(<{tag} value=")([^"]+)(" />)', content)
                if m:
                    content = content.replace(m.group(0), f'<{tag} value="{float(m.group(2))*mult:.3f}" />')
                    c += 1
        def scale_spline(content, tag, mult):
            pat = rf'(<{tag}[^>]*>.*?</{tag}>)'
            m = re.search(pat, content, re.DOTALL)
            if not m: return content, 0
            sec = m.group(1)
            def sc(m2): return f'{m2.group(1)}{float(m2.group(2))*mult:.2f}{m2.group(3)}'
            new_sec = re.sub(r'(y=")([^"]+)(" )', sc, sec)
            content = content.replace(sec, new_sec)
            return content, 1
        if "abs_peak_slip_front" in params and params["abs_peak_slip_front"] != 1.0:
            content, n = scale_spline(content, "SpeedABSPeakSlipFactorSplineFront", params["abs_peak_slip_front"])
            c += n
        if "abs_peak_slip_rear" in params and params["abs_peak_slip_rear"] != 1.0:
            content, n = scale_spline(content, "SpeedABSPeakSlipFactorSplineRear", params["abs_peak_slip_rear"])
            c += n
        if "abs_brake_scalar" in params and params["abs_brake_scalar"] != 1.0:
            content, n = scale_spline(content, "SpeedABSMaxBrakingScalarSpline", params["abs_brake_scalar"])
            c += n
        return content, c

    @staticmethod
    def apply_collision(content, mult):
        def sc(m):
            sec = m.group(1)
            def s2(m2): return f'{m2.group(1)}{min(1.0, float(m2.group(2))*mult):.2f}{m2.group(3)}'
            return re.sub(r'(y=")([^"]+)(" )', s2, sec)
        new_c, n = re.subn(r'(<CollisionSpeedTyreDamageRateSpline[^>]*>.*?</CollisionSpeedTyreDamageRateSpline>)', sc, content, flags=re.DOTALL)
        return new_c, n

    @staticmethod
    def apply_throttle_maps(content, mode):
        if mode == "stock": return content, 0
        presets = THROTTLE_PRESETS.get(mode, {})
        if not presets: return content, 0
        c2 = presets.pop("_copy_to_9_14", False) if isinstance(presets, dict) else False
        changes = 0
        for map_num, repls in presets.items():
            if not isinstance(map_num, int): continue
            lines = content.split('\n')
            in_t = False; nl = []; found = False
            for line in lines:
                s = line.strip()
                if f'<ThrottleMap{map_num} ' in s and 'numVertices' in s:
                    in_t = True; nl.append(line); continue
                if in_t:
                    if '<SplineElement' in s:
                        ml = line
                        for oy, ny in repls.items():
                            if f'y="{oy}"' in ml:
                                ml = ml.replace(f'y="{oy}"', f'y="{ny}"', 1)
                                found = True; break
                        nl.append(ml)
                    elif '</ThrottleMap' in s:
                        in_t = False; nl.append(line)
                    else: nl.append(line)
                else: nl.append(line)
            if found: content = '\n'.join(nl); changes += 1
        if c2:
            def get_y(content, mn):
                m = re.search(rf'<ThrottleMap{mn}\s+numVertices="(\d+)".*?</ThrottleMap{mn}>', content, re.DOTALL)
                if not m: return None, []
                return int(m.group(1)), re.findall(r'y="([^"]+)"', m.group(0))
            nv, y5 = get_y(content, 5)
            if y5:
                for dm in range(9,15):
                    nvd, _ = get_y(content, dm)
                    if nvd and nvd == nv:
                        m = re.search(rf'<ThrottleMap{dm}\s+numVertices="{nvd}"(.*?)</ThrottleMap{dm}>', content, re.DOTALL)
                        if m:
                            xv = re.findall(r'x="([^"]+)"', m.group(1))
                            nl2 = [f'    <ThrottleMap{dm} numVertices="{nv}">']
                            for i in range(nv): nl2.append(f'      <SplineElement x="{xv[i]}" y="{y5[i]}" op="=" />')
                            nl2.append(f'    </ThrottleMap{dm}>')
                            content = content.replace(m.group(0), '\n'.join(nl2))
                            changes += 1
        return content, changes

    @staticmethod
    def apply_ers_gear_limits(content):
        changes = 0
        for mode_name, gv in ERS_GEAR_MODIFIERS.items():
            mn = {"medium":1,"overtake":2,"hotlap":3}[mode_name]
            pat = rf'(<Mode name="{mn}">.*?<Name value="[^"]*" />)'
            m = re.search(pat, content, re.DOTALL)
            if not m: continue
            hdr = m.group(1)
            om = re.search(rf'{re.escape(hdr)}(.*?)</Mode>', content, re.DOTALL)
            if not om: continue
            gn = ["","First","Second","Third","Fourth","Fifth","Sixth","Seventh","Eighth"]
            nl = [f'    <Mode name="{mn}">', f'      <Name value="{mode_name.capitalize()}" />']
            for g in range(1,9): nl.append(f'      <{gn[g]}GearModifier value="{gv.get(g,0)}" />')
            nl.append('    </Mode>')
            content = content.replace(om.group(0), '\n'.join(nl))
            changes += 1
        return content, changes


# ============================================================
# 修改入口
# ============================================================
def apply_mods(content, params):
    changes = []

    # ThrottleMap
    tm = params.get("throttle_maps_mode", "stock")
    if tm != "stock":
        content, n = ModEngine.apply_throttle_maps(content, tm)
        if n: changes.append(f"ThrottleMap({tm}): {n}张map")

    # TC
    tc_p = {k:v for k,v in params.items() if k.startswith("tc_") and k!="throttle_maps_mode"}
    if any(v != 1.0 and v != 0.033 for v in tc_p.values()):
        content, n = ModEngine.apply_tc(content, params)
        if n: changes.append(f"ATC参数: {n}项")

    # ERS低档位
    if params.get("ers_power",1.0) > 1.0 or params.get("engine_power",1.0) > 1.0:
        content, n = ModEngine.apply_ers_gear_limits(content)
        if n: changes.append(f"ERS档位限制: {n}个mode")

    # 引擎
    ep = params.get("engine_power",1.0)
    if ep != 1.0:
        content, n = ModEngine.apply_revs_power(content, ep)
        if n: changes.append(f"引擎功率x{ep} ({n}点)")

    # 油耗
    fm = params.get("fuel_mult",1.0)
    if fm != 1.0:
        content, n = ModEngine.apply_fuel(content, fm)
        if n: changes.append(f"油耗x{fm}")

    # ERS
    if any(params.get(k,1.0) != 1.0 for k in ["ers_power","ers_harvest","ers_deploy","ers_store","ers_harvest_eff"]):
        content, n = ModEngine.apply_ers(content, params)
        if n: changes.append(f"ERS: {n}项")

    # DRS
    if any(k in params for k in ["drs_speed","drs_angle"]):
        content, n = ModEngine.apply_drs(content, params)
        if n: changes.append(f"DRS: {n}项")

    # 后轮抓地
    rg = params.get("rear_grip",1.0)
    if rg != 1.0:
        content, n = ModEngine.apply_rear_grip(content, rg)
        if n: changes.append(f"后轮抓地x{rg}")

    # 车身阻力
    bd = params.get("body_drag",1.0)
    if bd != 1.0:
        content, n = ModEngine.apply_body_drag(content, bd)
        if n: changes.append(f"车身阻力x{bd}")

    # ABS
    if any(params.get(k,1.0)!=1.0 for k in ["abs_grip","abs_peak_slip_front","abs_peak_slip_rear","abs_brake_scalar"]):
        content, n = ModEngine.apply_abs(content, params)
        if n: changes.append(f"ABS: {n}项")

    # 碰撞
    cd = params.get("collision_damage",1.0)
    if cd != 1.0:
        content, n = ModEngine.apply_collision(content, cd)
        if n: changes.append(f"碰撞损伤x{cd}")

    # 底盘
    cm = params.get("chassis_mass",0)
    if cm > 0:
        content, n = ModEngine.apply_chassis(content, cm)
        if n: changes.append(f"底盘{cm}kg")

    return content, changes


# ============================================================
# ERP注入
# ============================================================
def inject_erp(erp_src, xml_path, out_erp, log_fn=print):
    if not os.path.exists(PS_INJECT):
        log_fn(f"  [错误] 找不到注入脚本: {PS_INJECT}")
        return False
    pwsh = shutil.which("pwsh") or shutil.which("pwsh.exe") or "pwsh"
    cmd = [pwsh, "-ExecutionPolicy","Bypass","-NoProfile","-File",
           PS_INJECT, "-ErpPath",erp_src, "-XmlPath",xml_path, "-OutputPath",out_erp]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        for line in r.stdout.split('\n'):
            if line.strip() and ("[OK]" in line or "Error" in line):
                log_fn(f"    {line.strip()}")
        return r.returncode == 0
    except Exception as e:
        log_fn(f"  [错误] ERP注入异常: {e}")
        return False


# ============================================================
# GUI 主界面
# ============================================================
class ModderGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("F1 25 Mod Editor - 模组编辑器")
        self.root.geometry("920x760")
        self.root.minsize(800, 640)

        # 设置窗口图标
        try:
            self.root.iconbitmap(default="")
        except: pass

        # 当前参数值
        self.params = dict(DEFAULT_PARAMS)

        # 控件字典: key -> (label_widget, entry_widget, default_label)
        self.entries = {}

        # 日志颜色标签
        self.root.option_add("*TButton*HighlightThickness", 0)
        style = ttk.Style()
        style.theme_use("vista" if "vista" in style.theme_names() else "clam")

        self._build_ui()
        self._update_all_displays()

    def _build_ui(self):
        # ----- 顶部标题 -----
        header = ttk.Frame(self.root)
        header.pack(fill=tk.X, padx=10, pady=(8,2))
        ttk.Label(header, text="F1 25 模组编辑器", font=("微软雅黑",16,"bold")).pack(side=tk.LEFT)
        ttk.Label(header, text=f"v{datetime.now().strftime('%Y.%m.%d')}", font=("微软雅黑",9)).pack(side=tk.LEFT, padx=8)

        # ----- 主区域: 左侧参数 + 右侧控制 -----
        main_pane = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

        # === 左侧: 参数列表 (滚动) ===
        left_frame = ttk.Frame(main_pane)
        main_pane.add(left_frame, weight=3)

        # 顶部提示
        ttk.Label(left_frame, text="拖动滑块或直接输入值调整参数 (1.0=不改)", foreground="#555").pack(anchor=tk.W, padx=4)

        # 滚动框架
        canvas = tk.Canvas(left_frame, highlightthickness=0, borderwidth=0)
        scrollbar = ttk.Scrollbar(left_frame, orient=tk.VERTICAL, command=canvas.yview)
        self.scroll_frame = ttk.Frame(canvas)

        self.scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0,0), window=self.scroll_frame, anchor=tk.NW)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        # 鼠标滚轮滚动
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # 构建参数控件
        self._build_param_widgets()

        # === 右侧: 控制面板 ===
        right_frame = ttk.Frame(main_pane, width=260)
        main_pane.add(right_frame, weight=1)
        self._build_control_panel(right_frame)

        # === 底部: 日志 ===
        log_frame = ttk.LabelFrame(self.root, text="构建日志", padding=4)
        log_frame.pack(fill=tk.BOTH, expand=False, padx=10, pady=(0,8))

        self.log_text = scrolledtext.ScrolledText(log_frame, height=8, font=("Consolas",9),
                                                    bg="#1e1e1e", fg="#d4d4d4", wrap=tk.WORD)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log_text.insert(tk.END, "就绪。调整参数后点击「构建Mod → ZIP」\n")
        self.log_text.see(tk.END)

    def _build_param_widgets(self):
        """在滚动框架内构建所有参数控件"""
        row = 0
        for group_name, params in PARAM_GROUPS:
            # 分组标题
            sep = ttk.Separator(self.scroll_frame, orient=tk.HORIZONTAL)
            sep.grid(row=row, column=0, columnspan=4, sticky=tk.EW, pady=(10,2))
            row += 1
            lbl = ttk.Label(self.scroll_frame, text=f"▸ {group_name}", font=("微软雅黑",10,"bold"))
            lbl.grid(row=row, column=0, columnspan=4, sticky=tk.W, padx=4, pady=(0,2))
            row += 1

            # 表头
            ttk.Label(self.scroll_frame, text="参数名", font=("",8), foreground="#888").grid(row=row, column=0, sticky=tk.W, padx=4)
            ttk.Label(self.scroll_frame, text="当前值", font=("",8), foreground="#888").grid(row=row, column=1, sticky=tk.W, padx=4)
            ttk.Label(self.scroll_frame, text="默认", font=("",8), foreground="#888").grid(row=row, column=2, sticky=tk.W, padx=4)
            ttk.Label(self.scroll_frame, text="说明", font=("",8), foreground="#888").grid(row=row, column=3, sticky=tk.W, padx=4)
            row += 1

            for key, cn_name, hint, step in params:
                default_val = DEFAULT_PARAMS.get(key, 0)

                # 参数名
                lbl = ttk.Label(self.scroll_frame, text=cn_name, font=("微软雅黑",9))
                lbl.grid(row=row, column=0, sticky=tk.W, padx=4, pady=2)

                # 值输入框
                entry_var = tk.StringVar(value=str(default_val))
                entry = ttk.Entry(self.scroll_frame, textvariable=entry_var, width=12, font=("Consolas",9))
                entry.grid(row=row, column=1, padx=2, pady=2, sticky=tk.W)

                # 默认值标签
                def_lbl = ttk.Label(self.scroll_frame, text=str(default_val),
                                     font=("Consolas",8), foreground="#999")
                def_lbl.grid(row=row, column=2, padx=2, pady=2)

                # 重置按钮
                reset_btn = ttk.Button(self.scroll_frame, text="↺", width=3,
                                       command=lambda k=key, dv=default_val, ev=entry_var, dl=def_lbl: self._reset_param(k, dv, ev, dl))
                reset_btn.grid(row=row, column=2, sticky=tk.E, padx=(40,0), pady=1)

                # 说明 + 步长标注
                hint_text = hint
                hint_lbl = ttk.Label(self.scroll_frame, text=hint_text, font=("",8), foreground="#666")
                hint_lbl.grid(row=row, column=3, sticky=tk.W, padx=4, pady=2)

                # 存引用
                self.entries[key] = (entry, entry_var, default_val, step)

                # 回车时更新
                entry.bind("<Return>", lambda e, k=key: self._param_changed(k))
                entry.bind("<FocusOut>", lambda e, k=key: self._param_changed(k))

                # 步进按钮
                step_frame = ttk.Frame(self.scroll_frame)
                step_frame.grid(row=row, column=1, sticky=tk.E, padx=(75,0))
                minus_btn = ttk.Button(step_frame, text="−", width=3,
                                       command=lambda k=key, s=step: self._step_param(k, -s))
                minus_btn.pack(side=tk.LEFT, padx=1)
                plus_btn = ttk.Button(step_frame, text="+", width=3,
                                      command=lambda k=key, s=step: self._step_param(k, s))
                plus_btn.pack(side=tk.LEFT, padx=1)

                row += 1

        # ThrottleMap模式 (特殊控件)
        sep = ttk.Separator(self.scroll_frame, orient=tk.HORIZONTAL)
        sep.grid(row=row, column=0, columnspan=4, sticky=tk.EW, pady=(10,2))
        row += 1
        lbl = ttk.Label(self.scroll_frame, text="▸ TC预设 (覆盖ThrottleMap)", font=("微软雅黑",10,"bold"))
        lbl.grid(row=row, column=0, columnspan=4, sticky=tk.W, padx=4)
        row += 1

        ttk.Label(self.scroll_frame, text="ThrottleMap预设", font=("微软雅黑",9)).grid(row=row, column=0, sticky=tk.W, padx=4)
        self.tc_mode_var = tk.StringVar(value="stock")
        tc_combo = ttk.Combobox(self.scroll_frame, textvariable=self.tc_mode_var, state="readonly", width=14)
        tc_combo["values"] = [f"{l}" for l,_ in THROTTLE_MODES]
        tc_combo.grid(row=row, column=1, padx=2, sticky=tk.W, pady=4)
        tc_combo.bind("<<ComboboxSelected>>", lambda e: self._tc_mode_changed())
        # 显示实际值
        self.tc_val_label = ttk.Label(self.scroll_frame, text="stock", font=("Consolas",8), foreground="#999")
        self.tc_val_label.grid(row=row, column=1, sticky=tk.W, padx=(120,0))
        ttk.Label(self.scroll_frame, text="stock=原始  medium=中TC  best=全TC", font=("",8), foreground="#666").grid(row=row, column=3, sticky=tk.W, padx=4)
        row += 1

        # 底部占位
        self.scroll_frame.grid_rowconfigure(row, weight=1)

    def _build_control_panel(self, parent):
        """右侧控制面板"""
        # Mod名称
        grp = ttk.LabelFrame(parent, text="模组设置", padding=8)
        grp.pack(fill=tk.X, padx=4, pady=4)

        ttk.Label(grp, text="模组名称:", font=("微软雅黑",9)).pack(anchor=tk.W)
        self.mod_name_var = tk.StringVar(value="MyMod")
        ttk.Entry(grp, textvariable=self.mod_name_var, font=("微软雅黑",9)).pack(fill=tk.X, pady=(0,8))

        ttk.Label(grp, text="目标车队:", font=("微软雅黑",9)).pack(anchor=tk.W)
        self.team_var = tk.StringVar(value="全部车队")
        team_combo = ttk.Combobox(grp, textvariable=self.team_var, state="readonly")
        team_combo["values"] = [l for l,_ in TEAMS]
        team_combo.pack(fill=tk.X, pady=(0,8))
        team_combo.bind("<<ComboboxSelected>>", lambda e: None)

        self.skip_erp_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(grp, text="跳过ERP注入 (快速模式)", variable=self.skip_erp_var).pack(anchor=tk.W, pady=4)

        # 操作按钮
        grp2 = ttk.LabelFrame(parent, text="操作", padding=8)
        grp2.pack(fill=tk.X, padx=4, pady=8)

        self.build_btn = ttk.Button(grp2, text="🚀 构建Mod → ZIP", command=self._on_build, style="Accent.TButton")
        self.build_btn.pack(fill=tk.X, pady=3, ipady=4)

        ttk.Button(grp2, text="💾 保存配置到JSON", command=self._on_save_config).pack(fill=tk.X, pady=3)
        ttk.Button(grp2, text="📂 从JSON加载配置", command=self._on_load_config).pack(fill=tk.X, pady=3)

        # 快速预设
        grp3 = ttk.LabelFrame(parent, text="快速预设 (一键填充)", padding=8)
        grp3.pack(fill=tk.X, padx=4, pady=4)

        ttk.Button(grp3, text="Booster级加速",
                   command=lambda: self._apply_preset("booster")).pack(fill=tk.X, pady=2)
        ttk.Button(grp3, text="Better TC+ABS",
                   command=lambda: self._apply_preset("better_tc_abs")).pack(fill=tk.X, pady=2)
        ttk.Button(grp3, text="重置所有参数",
                   command=self._reset_all).pack(fill=tk.X, pady=2)

        # 数据源提示
        grp4 = ttk.LabelFrame(parent, text="数据源", padding=8)
        grp4.pack(fill=tk.X, padx=4, pady=8)

        src_text = (f"XML模板:\n  {FRESH_BASE}\n\n"
                    f"ERP源:\n  {GAME_ERP}\n\n"
                    f"注入脚本:\n  {PS_INJECT}")
        ttk.Label(grp4, text=src_text, font=("Consolas",7), foreground="#888", wraplength=240).pack(anchor=tk.W)

    # ---- 参数操作 ----

    def _param_changed(self, key):
        """参数值变更时更新内部状态"""
        entry, var, default, step = self.entries[key]
        try:
            raw = var.get().strip()
            if key == "chassis_mass":
                val = int(float(raw))
            else:
                val = float(raw)
            self.params[key] = val
            # 如果值未变回默认，显示为不同颜色
            if abs(val - default) < 1e-9:
                entry.configure(foreground="")
            else:
                entry.configure(foreground="#d4872c")
        except ValueError:
            pass

    def _step_param(self, key, delta):
        """步进调整"""
        entry, var, default, step = self.entries[key]
        try:
            cur = float(var.get())
            new_val = cur + delta
            if key == "chassis_mass":
                new_val = int(max(0, round(new_val)))
                var.set(str(new_val))
            elif isinstance(step, float) and step < 1:
                # 浮点步长: 保留3位小数
                var.set(f"{new_val:.3f}")
            else:
                # 整数步长: 显示为整数
                var.set(str(int(round(new_val))))
            self._param_changed(key)
        except ValueError:
            pass

    def _reset_param(self, key, default_val, entry_var, def_label):
        """重置为默认值"""
        if key == "chassis_mass":
            entry_var.set(str(default_val))
        elif isinstance(default_val, float):
            entry_var.set(f"{default_val:.3f}")
        else:
            entry_var.set(str(default_val))
        self._param_changed(key)
        entry, _, _, _ = self.entries[key]
        entry.configure(foreground="")

    def _tc_mode_changed(self):
        """TC预设变更"""
        selected = self.tc_mode_var.get()
        for label, val in THROTTLE_MODES:
            if label == selected:
                self.params["throttle_maps_mode"] = val
                self.tc_val_label.configure(text=val)
                break

    def _update_all_displays(self):
        """同步所有控件显示当前参数值"""
        for key, (entry, var, default, step) in self.entries.items():
            val = self.params.get(key, default)
            if key == "chassis_mass":
                var.set(str(val))
            elif isinstance(val, float):
                display = f"{val:.3f}".rstrip("0").rstrip(".")
                var.set(display)
            else:
                var.set(str(val))
            if abs(val - default) < 1e-9:
                entry.configure(foreground="")
            else:
                entry.configure(foreground="#d4872c")
        # TC模式
        tm = self.params.get("throttle_maps_mode", "stock")
        for label, val in THROTTLE_MODES:
            if val == tm:
                self.tc_mode_var.set(label)
                self.tc_val_label.configure(text=val)
                break

    def _collect_params(self):
        """从控件收集所有参数"""
        for key in self.entries:
            self._param_changed(key)
        self._tc_mode_changed()
        return dict(self.params)

    def _apply_preset(self, preset):
        """应用快速预设"""
        if preset == "booster":
            self.params = dict(DEFAULT_PARAMS)
            self.params.update({
                "engine_power": 1.45,
                "ers_power": 2.0,
                "drs_speed": 8.0,
                "drs_angle": 0.775,
                "body_drag": 0.90,
                "throttle_maps_mode": "best",
            })
            self.log("已加载预设: Booster级加速 (引擎x1.45, ERSx2, DRS优化, 减阻10%)")
        elif preset == "better_tc_abs":
            self.params = dict(DEFAULT_PARAMS)
            self.params["throttle_maps_mode"] = "better"
            self.log("已加载预设: Better TC+ABS (油门响应优化 + ABS平衡优化)")
        self._update_all_displays()

    def _reset_all(self):
        self.params = dict(DEFAULT_PARAMS)
        self._update_all_displays()
        self.log("已重置所有参数为默认值")

    # ---- 配置I/O ----

    def _on_save_config(self):
        path = filedialog.asksaveasfilename(
            title="保存配置",
            defaultextension=".json",
            filetypes=[("JSON配置","*.json"),("所有文件","*.*")],
            initialdir=BASE_DIR
        )
        if not path: return
        params = self._collect_params()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(params, f, indent=2, ensure_ascii=False)
        self.log(f"配置已保存: {os.path.basename(path)}")

    def _on_load_config(self):
        path = filedialog.askopenfilename(
            title="加载配置",
            filetypes=[("JSON配置","*.json"),("所有文件","*.*")],
            initialdir=BASE_DIR
        )
        if not path: return
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            self.params.update(loaded)
            self._update_all_displays()
            self.log(f"配置已加载: {os.path.basename(path)} ({len(loaded)}项)")
        except Exception as e:
            messagebox.showerror("加载失败", f"无法加载配置文件:\n{e}")
            self.log(f"[错误] 加载配置失败: {e}")

    # ---- 构建 ----

    def _on_build(self):
        params = self._collect_params()
        mod_name = self.mod_name_var.get().strip()
        if not mod_name:
            messagebox.showwarning("缺少名称", "请输入模组名称")
            return

        # 确定玩家车队
        team_label = self.team_var.get()
        player_team = None
        for label, val in TEAMS:
            if label == team_label:
                player_team = val
                break

        skip_erp = self.skip_erp_var.get()

        # 检查数据源
        if not os.path.exists(FRESH_BASE):
            messagebox.showerror("数据缺失", f"找不到 fresh_base 数据:\n{FRESH_BASE}")
            return
        if not skip_erp and not os.path.exists(GAME_ERP):
            ret = messagebox.askyesno("ERP源缺失",
                f"游戏ERP目录不存在:\n{GAME_ERP}\n\n是否以--no-erp模式继续?")
            if ret:
                skip_erp = True
            else:
                return

        # 检查是否有实际修改
        has_mods = any(
            abs(params.get(k, DEFAULT_PARAMS.get(k, 0)) - DEFAULT_PARAMS.get(k, 0)) > 1e-9
            for k in DEFAULT_PARAMS
        ) or params.get("throttle_maps_mode", "stock") != "stock"

        if not has_mods:
            ret = messagebox.askyesno("无修改", "所有参数均为默认值(未做任何修改)，仍继续构建?")
            if not ret: return

        # 禁用按钮，后台线程构建
        self.build_btn.configure(state=tk.DISABLED, text="构建中...")
        self.log_text.delete(1.0, tk.END)
        self.log(f"开始构建 Mod: {mod_name}")
        self.log(f"车队模式: {'全部' if player_team is None else '仅 ' + player_team}")
        self.log(f"ERP注入: {'跳过' if skip_erp else '启用'}")
        self.log("")

        t = threading.Thread(target=self._build_thread,
                             args=(mod_name, params, player_team, skip_erp),
                             daemon=True)
        t.start()

    def _build_thread(self, mod_name, params, player_team, skip_erp):
        """后台构建线程"""
        try:
            ok = self._do_build(mod_name, params, player_team, skip_erp)
            self.root.after(0, lambda: self._build_done(ok, mod_name))
        except Exception as e:
            self.log(f"\n[错误] 构建异常: {e}")
            import traceback
            self.log(traceback.format_exc())
            self.root.after(0, lambda: self._build_done(False, mod_name))

    def log(self, msg):
        """向日志区追加消息 (线程安全)"""
        def _append():
            self.log_text.insert(tk.END, msg + "\n")
            self.log_text.see(tk.END)
            self.root.update_idletasks()
        if threading.current_thread() is threading.main_thread():
            _append()
        else:
            self.root.after(0, _append)

    def _do_build(self, mod_name, params, player_team, skip_erp):
        """实际构建逻辑"""
        out_dir = os.path.join(BASE_DIR, mod_name)
        teams_out = os.path.join(out_dir, "F1 25", "2025_asset_groups",
                                 "f1_2025_vehicle_package", "teams")

        if os.path.exists(out_dir):
            shutil.rmtree(out_dir)

        teams = sorted([d for d in os.listdir(FRESH_BASE)
                        if os.path.isdir(os.path.join(FRESH_BASE, d))])

        self.log(f"XML源: fresh_base ({len(teams)}支车队)")
        self.log(f"ERP源: {'跳过' if skip_erp else GAME_ERP}")

        erp_ok = erp_fail = 0
        processed = 0
        all_stats = {}

        for team in teams:
            team_dir = os.path.join(FRESH_BASE, team, "wep")
            xml_files = glob.glob(os.path.join(team_dir, "*.vtf.xml"))
            if not xml_files:
                continue

            xml_path = xml_files[0]
            with open(xml_path, "r", encoding="utf-8") as f:
                content = f.read()

            new_content, changes = apply_mods(content, params)

            team_out = os.path.join(teams_out, team, "wep")
            os.makedirs(team_out, exist_ok=True)
            out_xml = os.path.join(team_out, os.path.basename(xml_path))
            with open(out_xml, "w", encoding="utf-8") as f:
                f.write(new_content)

            is_player = (player_team is None or team == player_team)

            if not skip_erp:
                erp_src_dir = GAME_ERP if os.path.exists(GAME_ERP) else FRESH_BASE
                wep_dir = os.path.join(erp_src_dir, team, "wep")
                erp_files = glob.glob(os.path.join(wep_dir, "*.erp"))
                for erp_file in erp_files:
                    out_erp = os.path.join(team_out, os.path.basename(erp_file))
                    if is_player:
                        ok = inject_erp(erp_file, out_xml, out_erp, log_fn=self.log)
                        if ok: erp_ok += 1
                        else:
                            erp_fail += 1
                            shutil.copy2(erp_file, out_erp)
                    else:
                        shutil.copy2(erp_file, out_erp)
            else:
                # 直接复制ERP
                wep_dir = os.path.join(GAME_ERP if os.path.exists(GAME_ERP) else FRESH_BASE, team, "wep")
                erp_files = glob.glob(os.path.join(wep_dir, "*.erp"))
                for erp_file in erp_files:
                    shutil.copy2(erp_file, os.path.join(team_out, os.path.basename(erp_file)))

            processed += 1
            all_stats[team] = changes
            mark = " [P]" if is_player else " [A]"
            info = f"  {mark} {team}: {len(changes)}项修改"
            self.log(info)

        # 复制共享文件
        game_dir = GAME_ERP if os.path.exists(GAME_ERP) else FRESH_BASE
        for shared in ["common.erp", "common_fom.erp"]:
            src = os.path.join(game_dir, shared)
            if os.path.exists(src):
                shutil.copy2(src, os.path.join(teams_out, shared))
        fom_src = os.path.join(game_dir, "fom_car")
        fom_dst = os.path.join(teams_out, "fom_car")
        if os.path.exists(fom_src) and not os.path.exists(fom_dst):
            shutil.copytree(fom_src, fom_dst)

        # 统计
        self.log(f"")
        self.log(f"处理: {processed}支车队")
        if not skip_erp:
            self.log(f"ERP注入: {erp_ok}成功, {erp_fail}失败")

        all_c = [item for sublist in all_stats.values() for item in sublist]
        if all_c:
            stats = Counter(all_c)
            self.log(f"修改统计:")
            for item, count in stats.most_common(10):
                self.log(f"  {item}: {count}次")

        # 打包ZIP
        zip_path = os.path.join(BASE_DIR, f"{mod_name}.zip")
        self.log(f"")
        self.log(f"打包ZIP: {zip_path}")

        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(out_dir):
                for file in files:
                    fp = os.path.join(root, file)
                    rp = os.path.relpath(fp, out_dir)
                    zf.write(fp, os.path.join(mod_name, rp))

        size_mb = os.path.getsize(zip_path) / 1024 / 1024
        self.log(f"ZIP大小: {size_mb:.1f} MB")

        # 清理临时目录
        shutil.rmtree(out_dir)
        self.log(f"临时目录已清理")

        return zip_path

    def _build_done(self, ok, mod_name):
        """构建完成回调"""
        self.build_btn.configure(state=tk.NORMAL, text="构建Mod → ZIP")
        if ok:
            zip_path = os.path.join(BASE_DIR, f"{mod_name}.zip")
            if os.path.exists(zip_path):
                self.log(f"\n[完成] 模组已生成: {zip_path}")
                self.log(f"[提示] 将ZIP解压到 F1 25 游戏根目录即可")
                messagebox.showinfo("构建完成",
                    f"模组已生成:\n{zip_path}\n\n"
                    f"将ZIP文件解压到 F1 25 游戏根目录即可使用")
            else:
                self.log(f"\n[错误] ZIP文件未生成")
                messagebox.showerror("构建失败", "ZIP文件未生成，请查看日志")
        else:
            self.log(f"\n[错误] 构建失败，请查看日志")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    app = ModderGUI()
    app.run()
