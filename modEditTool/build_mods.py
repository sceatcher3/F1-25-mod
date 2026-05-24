#!/usr/bin/env python3
"""
F1 25 Mod Builder
=================
基于官方最新版游戏文件(fresh_base)构建性能mod，支持ERP注入（修改直接写入.erp文件）。

用法:
  python build_mods.py booster                    # 全部车队Booster
  python build_mods.py booster --player-team haas # 仅Haas车队Booster（AI无修改）
  python build_mods.py better_tc_abs              # Better TC and ABS
  python build_mods.py all                        # 构建全部mod

车队名: ferrari, force_india, haas, lotus, mclaren, mercedes,
        myteam_ferrari, myteam_honda, myteam_mercedes, myteam_renault,
        redbull, sauber, toro_rosso, williams
"""

import os
import re
import sys
import glob
import shutil
import subprocess
import zipfile
from collections import Counter
from datetime import datetime

# ============================================================
# 路径配置
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRESH_BASE  = os.path.join(BASE_DIR, 'fresh_base', 'teams')
# 可被 --source 参数覆盖，指定源文件teams/目录
SOURCE_DIR  = FRESH_BASE
GAME_ERP    = r"C:\Game\Steam\steamapps\common\F1 25\2025_asset_groups\f1_2025_vehicle_package\teams"
OUT_ROOT    = r"C:\sceatcher3\Code\F1 mod output"


# ERP注入脚本路径（build_mods.py同目录）
PS_INJECT_SCRIPT = os.path.join(BASE_DIR, 'inject_erp.ps1')

# ============================================================
# Mod: Medium TC
# 目的: 中TC设定，减少TC干预，更快油门响应
# 基于官方新版基线重写
# ============================================================

MEDIUM_TC_THROTTLE = {
    5: {0.066: 0.090, 0.156: 0.190, 0.230: 0.290, 0.332: 0.390,
        0.443: 0.500, 0.547: 0.600, 0.674: 0.710, 0.800: 0.810, 0.890: 0.910},
    6: {0.065: 0.085, 0.146: 0.185, 0.216: 0.285, 0.313: 0.385,
        0.418: 0.490, 0.518: 0.590, 0.640: 0.700, 0.775: 0.800, 0.875: 0.900},
    7: {0.060: 0.080, 0.135: 0.180, 0.202: 0.280, 0.296: 0.380,
        0.398: 0.480, 0.496: 0.580, 0.616: 0.690, 0.745: 0.790, 0.865: 0.890},
    8: {0.056: 0.075, 0.127: 0.175, 0.192: 0.275, 0.285: 0.375,
        0.385: 0.475, 0.485: 0.575, 0.605: 0.680, 0.730: 0.780, 0.860: 0.880},
}

# Full TC 独立 ThrottleMap 9-14（比 Medium 5-8 更激进，各档独立优化）
FULL_TC_THROTTLE = {
    9:  {0.066: 0.110, 0.156: 0.220, 0.230: 0.330, 0.332: 0.430,
         0.443: 0.540, 0.547: 0.640, 0.674: 0.740, 0.800: 0.830, 0.890: 0.920},
    10: {0.065: 0.105, 0.146: 0.215, 0.216: 0.325, 0.313: 0.425,
         0.418: 0.530, 0.518: 0.630, 0.640: 0.730, 0.775: 0.820, 0.875: 0.910},
    11: {0.060: 0.100, 0.135: 0.210, 0.202: 0.320, 0.296: 0.420,
         0.398: 0.520, 0.496: 0.620, 0.616: 0.720, 0.745: 0.810, 0.865: 0.900},
    12: {0.056: 0.095, 0.127: 0.205, 0.192: 0.315, 0.285: 0.415,
         0.385: 0.515, 0.485: 0.615, 0.605: 0.710, 0.730: 0.800, 0.860: 0.890},
    13: {0.056: 0.100, 0.127: 0.210, 0.192: 0.320, 0.285: 0.420,
         0.385: 0.520, 0.485: 0.620, 0.605: 0.720, 0.730: 0.810, 0.860: 0.900},
    14: {0.056: 0.110, 0.127: 0.220, 0.192: 0.330, 0.285: 0.430,
         0.385: 0.530, 0.485: 0.630, 0.605: 0.730, 0.730: 0.820, 0.860: 0.920},
}


# 新版基线: ATCMediumGripFactorPlayer=0.994, ATCDeActivationRate=0.033
MEDIUM_TC_ATC = {
    # 抓地系数: 新基线0.994 → 提高抓地补偿
    '<ATCMediumGripFactorPlayer value="0.994" />':
    '<ATCMediumGripFactorPlayer value="1.030" />',
    '<ATCMediumGripFactorPlayerWet value="0.995" />':
    '<ATCMediumGripFactorPlayerWet value="1.055" />',
    # 激活速率不变，去激活更快
    '<ATCDeActivationRate value="0.033" />':
    '<ATCDeActivationRate value="0.080" />',
}

# 新版基线: ATC强度曲线 dry=(0.48, 0.82), wet=(0.49, 0.90)
MEDIUM_TC_STRENGTH_DRY_OLD = (
    '<ATCStrengthThrottleFactorSpline numVertices="3">\n'
    '      <SplineElement x="0.0" y="0.0" op="=" />\n'
    '      <SplineElement x="0.5" y="0.48" op="=" />\n'
    '      <SplineElement x="1" y="0.82" op="=" />\n'
    '    </ATCStrengthThrottleFactorSpline>'
)
MEDIUM_TC_STRENGTH_DRY_NEW = (
    '<ATCStrengthThrottleFactorSpline numVertices="3">\n'
    '      <SplineElement x="0.0" y="0.0" op="=" />\n'
    '      <SplineElement x="0.5" y="0.40" op="=" />\n'
    '      <SplineElement x="1" y="0.65" op="=" />\n'
    '    </ATCStrengthThrottleFactorSpline>'
)

MEDIUM_TC_STRENGTH_WET_OLD = (
    '<ATCStrengthThrottleFactorSplineWet numVertices="3">\n'
    '      <SplineElement x="0.0" y="0.0" op="=" />\n'
    '      <SplineElement x="0.5" y="0.49" op="=" />\n'
    '      <SplineElement x="1" y="0.9" op="=" />\n'
    '    </ATCStrengthThrottleFactorSplineWet>'
)
MEDIUM_TC_STRENGTH_WET_NEW = (
    '<ATCStrengthThrottleFactorSplineWet numVertices="3">\n'
    '      <SplineElement x="0.0" y="0.0" op="=" />\n'
    '      <SplineElement x="0.5" y="0.55" op="=" />\n'
    '      <SplineElement x="1" y="0.80" op="=" />\n'
    '    </ATCStrengthThrottleFactorSplineWet>'
)

# 新版基线: 前3个点为 2.3, 2.3, 1.01
MEDIUM_TC_PEAK_SLIP_OLD = (
    '<SpeedATCPeakSlipFactorSpline numVertices="6">\n'
    '      <SplineElement x="0" y="2.3" op="=" />\n'
    '      <SplineElement x="16" y="2.3" op="=" />\n'
    '      <SplineElement x="40" y="1.01" op="=" />\n'
    '      <SplineElement x="100" y="0.962151349" op="=" />\n'
    '      <SplineElement x="100" y="0.97" op="=" />\n'
    '      <SplineElement x="100" y="0.98" op="=" />\n'
    '    </SpeedATCPeakSlipFactorSpline>'
)
MEDIUM_TC_PEAK_SLIP_NEW = (
    '<SpeedATCPeakSlipFactorSpline numVertices="5">\n'
    '      <SplineElement x="0" y="2.3" op="=" />\n'
    '      <SplineElement x="16" y="2.3" op="=" />\n'
    '      <SplineElement x="40" y="1.01" op="=" />\n'
    '      <SplineElement x="70" y="0.97" op="=" />\n'
    '      <SplineElement x="100" y="0.94" op="=" />\n'
    '    </SpeedATCPeakSlipFactorSpline>'
)

# 新版基线湿滑峰值滑移
MEDIUM_TC_PEAK_SLIP_WET_OLD = (
    '<SpeedATCPeakSlipFactorSplineWet numVertices="5">\n'
    '      <SplineElement x="0" y="1.8" op="=" />\n'
    '      <SplineElement x="17" y="1.8" op="=" />\n'
    '      <SplineElement x="33" y="1.05" op="=" />\n'
    '      <SplineElement x="52" y="0.9" op="=" />\n'
    '      <SplineElement x="100" y="0.8" op="=" />\n'
    '    </SpeedATCPeakSlipFactorSplineWet>'
)
MEDIUM_TC_PEAK_SLIP_WET_NEW = (
    '<SpeedATCPeakSlipFactorSplineWet numVertices="5">\n'
    '      <SplineElement x="0" y="1.8" op="=" />\n'
    '      <SplineElement x="17" y="1.8" op="=" />\n'
    '      <SplineElement x="33" y="1.05" op="=" />\n'
    '      <SplineElement x="52" y="0.93" op="=" />\n'
    '      <SplineElement x="100" y="0.82" op="=" />\n'
    '    </SpeedATCPeakSlipFactorSplineWet>'
)

# 碰撞损伤 (两台车共用，没变)
COLLISION_OLD = (
    '<CollisionSpeedTyreDamageRateSpline numVertices="4">\n'
    '        <SplineElement x="0" y="0" op="=" />\n'
    '        <SplineElement x="10.0" y="0.0" op="=" />\n'
    '        <SplineElement x="20.0" y="0.0" op="=" />\n'
    '        <SplineElement x="30.0" y="1.0" op="=" />\n'
    '      </CollisionSpeedTyreDamageRateSpline>'
)
COLLISION_NEW = (
    '<CollisionSpeedTyreDamageRateSpline numVertices="4">\n'
    '        <SplineElement x="0" y="0" op="=" />\n'
    '        <SplineElement x="10.0" y="0.25" op="=" />\n'
    '        <SplineElement x="20.0" y="0.60" op="=" />\n'
    '        <SplineElement x="30.0" y="1.0" op="=" />\n'
    '      </CollisionSpeedTyreDamageRateSpline>'
)

# ============================================================
# Mod: Booster
# 目的: 加速+极速 - 1000kW ICE, 500kW MGU-K, 更强ERS, 更快DRS
# 不修改: 底盘/齿轮/刹车/转向/涡轮/差速器/换档速度
# ============================================================

BOOSTER_REGEX_REPLACEMENTS = [
    # === 引擎: 功率×1.82 (550kW→1000kW) ===
    (r'(<SplineElement x="[^"]*" y=")(\d+)(\.?\d*)(" op=)', 1.82, 'RevsPower*1.82'),

    # === ERS/MGU-K: 500kW deploy, ×2 Harvest/Deploy/Store ===
    (r'(<MaxDeployPower value=")126\.3e3(" />)', r'\g<1>200e3\g<2>', 'MaxDeployPower=200e3'),
    (r'(<HarvestLimitMGUK value=")2\.0e6(" />)', r'\g<1>4.0e6\g<2>', 'HarvestLimitMGUK=4e6'),
    (r'(<DeployLimitMGUK value=")4\.0e6(" />)', r'\g<1>8.0e6\g<2>', 'DeployLimitMGUK=8e6'),
    (r'(<EnergyStoreCapacity value=")4\.0e6(" />)', r'\g<1>8.0e6\g<2>', 'EnergyStoreCapacity=8e6'),

    # === DRS: 更快打开 + 更大角度（减少直道阻力） ===
    (r'(<DRSOpenCloseSpeed value=")13(" />)', r'\g<1>8\g<2>', 'DRSOpen=8'),
    (r'(<DRSRotationAngleRadians value=")0\.646(" />)', r'\g<1>0.775\g<2>', 'DRSangle=0.775'),

    # === 减阻: BodyDragCoeffMin ×0.90 ===
    (r'(<BodyDragCoeffMin value=")([^"]+)(" />)', 'drag_min_fn', 'BodyDragMin×0.90'),
]


# ============================================================
# 工具函数
# ============================================================

def parse_y(val):
    """将y值字符串转为float"""
    val = val.strip().strip('"')
    try:
        return float(val)
    except ValueError:
        return None


def replace_throttle_map(content, map_num, replacements):
    """替换指定ThrottleMap中的y值"""
    lines = content.split('\n')
    in_target = False
    new_lines = []
    replaced = False

    for line in lines:
        stripped = line.strip()
        if '<ThrottleMap{} '.format(map_num) in stripped and 'numVertices' in stripped:
            in_target = True
            new_lines.append(line)
            continue
        if in_target:
            if '<SplineElement' in stripped:
                modified = line
                for old_y, new_y in replacements.items():
                    old_str = 'y="{}"'.format(old_y)
                    new_str = 'y="{}"'.format(new_y)
                    if old_str in modified:
                        modified = modified.replace(old_str, new_str, 1)
                        replaced = True
                        break
                new_lines.append(modified)
            elif '</ThrottleMap' in stripped:
                in_target = False
                new_lines.append(line)
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    if replaced:
        return '\n'.join(new_lines), ['ThrottleMap{}'.format(map_num)]
    return content, []


def apply_revs_power_boost(content, factor):
    """将RevsPowerSpline中所有SplineElement的y值乘以factor"""
    def boost_y(match):
        prefix = match.group(1)   # 到 y=" 为止
        y_str = match.group(2)    # 数字部分（可能带小数）
        rest = match.group(4)     # " op=
        y_val = float(y_str)
        new_y = int(y_val * factor)
        return '{}{}{}'.format(prefix, new_y, rest)

    # 找到RevsPowerSpline段落
    pattern = r'(<RevsPowerSpline[^>]*>.*?</RevsPowerSpline>)'
    m = re.search(pattern, content, re.DOTALL)
    if not m:
        return content, []

    section = m.group(1)
    new_section = re.sub(
        r'(<SplineElement x="[^"]*" y=")(\d+)(\.?\d*)(" op=)',
        boost_y,
        section
    )

    content = content.replace(section, new_section)
    return content, ['RevsPower×{}'.format(factor)]


def apply_body_drag_min(content):
    """将BodyDragCoeffMin乘以0.90（所有车队不同值）"""
    def reduce_drag(m):
        prefix = m.group(1)
        val = float(m.group(2))
        rest = m.group(3)
        new_val = val * 0.90
        return '{}{:.6f}{}'.format(prefix, new_val, rest)

    new_content, n = re.subn(
        r'(<BodyDragCoeffMin value=")([^"]+)(" />)',
        reduce_drag,
        content
    )
    if n > 0:
        return new_content, ['BodyDragMin×0.90']
    return content, []


def apply_chassis_lightweight(content):
    """将Chassis段落的Mass改为620，MOI按比例缩小"""
    # 匹配完整的Chassis段落
    pattern = r'(<Chassis>\s*<Mass value=")(\d+)(" />\s*<MOIX value=")(\d+)(" />\s*<MOIY value=")(\d+)(" />\s*<MOIZ value=")(\d+)'
    m = re.search(pattern, content)
    if not m:
        return content, []

    old_mass = float(m.group(2))
    ratio = (620.0 / old_mass) ** 2  # MOI ∝ mass × r²

    new_moi_x = int(1408 * ratio)
    new_moi_y = int(1638 * ratio)
    new_moi_z = int(193 * ratio)

    old_block = m.group(0)
    new_block = (
        '<Chassis>\n'
        '    <Mass value="620" />\n'
        '    <MOIX value="{}" />\n'
        '    <MOIY value="{}" />\n'
        '    <MOIZ value="{}" />\n'
    ).format(new_moi_x, new_moi_y, new_moi_z)

    # 保留后面的部分 (COM, FFB, TyrePhysics等)
    rest_start = m.end()
    rest_end = content.index('</Chassis>', rest_start)
    rest_block = content[rest_start:rest_end]
    new_block += rest_block + '\n  </Chassis>'

    full_old = content[m.start():rest_end + len('</Chassis>')]
    content = content.replace(full_old, new_block, 1)

    return content, ['Chassis 620kg (MOI×{:.3f})'.format(ratio)]


def adjust_tyre_grip(content):
    """提升后轮抓地力：GripMultiplier 1.0→1.08，MinGripMultiplier 0.55→0.60"""
    # 后轮特征：TyreWidth value="0.456"（前轮=0.361）
    # 匹配后轮段落的 MinGripMultiplier 和 GripMultiplier
    pattern = (r'(<TyreWidth value="0\.456" />\s*<TyreRadius value="[^"]*" />'
               r'\s*<AlloyRadius value="[^"]*" />\s*<MinGripMultiplier value=")0\.55'
               r'(" />\s*<MaxGripMultiplier value="[^"]*" />\s*<GripMultiplier value=")1\.000000')
    repl = r'\g<1>0.60\g<2>1.080'
    new_content, n = re.subn(pattern, repl, content, count=1)
    if n > 0:
        return new_content, ['RearGrip×1.08']
    return content, []


def adjust_ers_harvest_efficiency(content):
    """ERS回收效率翻倍：EnergyHarvestEfficencyMGUK/MGUH 0.95→1.90"""
    changes = []

    old = '<EnergyHarvestEfficencyMGUK value="0.95" />'
    new = '<EnergyHarvestEfficencyMGUK value="1.90" />'
    if old in content:
        content = content.replace(old, new)
        changes.append('ERS_HarvestEffMGUK×2')
    else:
        print("    [警告] 未找到 EnergyHarvestEfficencyMGUK")

    old = '<EnergyHarvestEfficencyMGUH value="0.95" />'
    new = '<EnergyHarvestEfficencyMGUH value="1.90" />'
    if old in content:
        content = content.replace(old, new)
        changes.append('ERS_HarvestEffMGUH×2')
    else:
        print("    [警告] 未找到 EnergyHarvestEfficencyMGUH")

    return content, changes


def adjust_fuel_consumption(content):
    """引擎功率×1.45后，将FuelBsfcMin/Max也除以1.45，保持油耗速度不变"""
    changes = []

    def div_145(m):
        prefix = m.group(1)
        val = float(m.group(2))
        rest = m.group(3)
        new_val = val / 1.45
        return '{}{:.3E}{}'.format(prefix, new_val, rest)

    # count=1 确保只改base段（第一个匹配），不改upgrade段的multiplier
    new_content, n = re.subn(
        r'(<FuelBsfcMin value=")([^"]+)(" />)',
        div_145,
        content,
        count=1
    )
    if n > 0:
        content = new_content
        changes.append('FuelBsfcMin÷1.45')

    new_content, n = re.subn(
        r'(<FuelBsfcMax value=")([^"]+)(" />)',
        div_145,
        content,
        count=1
    )
    if n > 0:
        content = new_content
        changes.append('FuelBsfcMax÷1.45')

    return content, changes


def adjust_abs(content):
    """缩短刹车距离：提高ABS抓地系数+峰值滑移+最大制动力标量"""
    changes = []

    # 1. ABSOnGripFactorPlayer: 0.990→1.050
    old = '<ABSOnGripFactorPlayer value="0.990" />'
    new = '<ABSOnGripFactorPlayer value="1.050" />'
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSOnGripPlayer×1.06')

    # 2. ABSOnGripFactorPlayerWet: 0.997→1.080
    old = '<ABSOnGripFactorPlayerWet value="0.997" />'
    new = '<ABSOnGripFactorPlayerWet value="1.080" />'
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSOnGripWet×1.08')

    # 3. SpeedABSPeakSlipFactorSplineFront: 峰值滑移提高
    old = ('<SpeedABSPeakSlipFactorSplineFront numVertices="4">\n'
           '      <SplineElement x="0" y="1.55" op="=" />\n'
           '      <SplineElement x="30" y="1.55" op="=" />\n'
           '      <SplineElement x="63" y="0.7" op="=" />\n'
           '      <SplineElement x="100" y="0.65" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineFront>')
    new = ('<SpeedABSPeakSlipFactorSplineFront numVertices="4">\n'
           '      <SplineElement x="0" y="1.70" op="=" />\n'
           '      <SplineElement x="30" y="1.70" op="=" />\n'
           '      <SplineElement x="63" y="0.85" op="=" />\n'
           '      <SplineElement x="100" y="0.80" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineFront>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSPeakSlipFront+')

    # 4. SpeedABSPeakSlipFactorSplineRear: 峰值滑移提高
    old = ('<SpeedABSPeakSlipFactorSplineRear numVertices="4">\n'
           '      <SplineElement x="0" y="0.9" op="=" />\n'
           '      <SplineElement x="30" y="0.85" op="=" />\n'
           '      <SplineElement x="63" y="0.7" op="=" />\n'
           '      <SplineElement x="100" y="0.65" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineRear>')
    new = ('<SpeedABSPeakSlipFactorSplineRear numVertices="4">\n'
           '      <SplineElement x="0" y="1.05" op="=" />\n'
           '      <SplineElement x="30" y="1.00" op="=" />\n'
           '      <SplineElement x="63" y="0.85" op="=" />\n'
           '      <SplineElement x="100" y="0.80" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineRear>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSPeakSlipRear+')

    # 5. SpeedABSMaxBrakingScalarSpline: 最大制动力标量提高15%
    old = ('<SpeedABSMaxBrakingScalarSpline numVertices="4">\n'
           '      <SplineElement x="0" y="1.00" op="=" />\n'
           '      <SplineElement x="65" y="1" op="=" />\n'
           '      <SplineElement x="75" y="0.99" op="=" />\n'
           '      <SplineElement x="100" y="0.99" op="=" />\n'
           '    </SpeedABSMaxBrakingScalarSpline>')
    new = ('<SpeedABSMaxBrakingScalarSpline numVertices="4">\n'
           '      <SplineElement x="0" y="1.15" op="=" />\n'
           '      <SplineElement x="65" y="1.15" op="=" />\n'
           '      <SplineElement x="75" y="1.10" op="=" />\n'
           '      <SplineElement x="100" y="1.05" op="=" />\n'
           '    </SpeedABSMaxBrakingScalarSpline>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSMaxBrake×1.15')

    return content, changes


def adjust_abs_logic(content):
    """ABS逻辑优化：不修改抓地系数，只提高峰值滑移阈值和刹车标量，让ABS更晚干预、刹车更强劲"""
    changes = []

    # 1. SpeedABSPeakSlipFactorSplineFront: 峰值滑移提高（ABS更晚干预 = 可更强劲刹车）
    old = ('<SpeedABSPeakSlipFactorSplineFront numVertices="4">\n'
           '      <SplineElement x="0" y="1.55" op="=" />\n'
           '      <SplineElement x="30" y="1.55" op="=" />\n'
           '      <SplineElement x="63" y="0.7" op="=" />\n'
           '      <SplineElement x="100" y="0.65" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineFront>')
    new = ('<SpeedABSPeakSlipFactorSplineFront numVertices="4">\n'
           '      <SplineElement x="0" y="1.75" op="=" />\n'
           '      <SplineElement x="30" y="1.75" op="=" />\n'
           '      <SplineElement x="63" y="0.90" op="=" />\n'
           '      <SplineElement x="100" y="0.85" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineFront>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSPeakSlipFront++')

    # 2. SpeedABSPeakSlipFactorSplineRear
    old = ('<SpeedABSPeakSlipFactorSplineRear numVertices="4">\n'
           '      <SplineElement x="0" y="0.9" op="=" />\n'
           '      <SplineElement x="30" y="0.85" op="=" />\n'
           '      <SplineElement x="63" y="0.7" op="=" />\n'
           '      <SplineElement x="100" y="0.65" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineRear>')
    new = ('<SpeedABSPeakSlipFactorSplineRear numVertices="4">\n'
           '      <SplineElement x="0" y="1.10" op="=" />\n'
           '      <SplineElement x="30" y="1.05" op="=" />\n'
           '      <SplineElement x="63" y="0.90" op="=" />\n'
           '      <SplineElement x="100" y="0.85" op="=" />\n'
           '    </SpeedABSPeakSlipFactorSplineRear>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSPeakSlipRear++')

    # 3. SpeedABSMaxBrakingScalarSpline
    old = ('<SpeedABSMaxBrakingScalarSpline numVertices="4">\n'
           '      <SplineElement x="0" y="1.00" op="=" />\n'
           '      <SplineElement x="65" y="1" op="=" />\n'
           '      <SplineElement x="75" y="0.99" op="=" />\n'
           '      <SplineElement x="100" y="0.99" op="=" />\n'
           '    </SpeedABSMaxBrakingScalarSpline>')
    new = ('<SpeedABSMaxBrakingScalarSpline numVertices="4">\n'
           '      <SplineElement x="0" y="1.15" op="=" />\n'
           '      <SplineElement x="65" y="1.15" op="=" />\n'
           '      <SplineElement x="75" y="1.10" op="=" />\n'
           '      <SplineElement x="100" y="1.08" op="=" />\n'
           '    </SpeedABSMaxBrakingScalarSpline>')
    if old in content:
        content = content.replace(old, new)
        changes.append('ABSMaxBrake\u00d71.15')

    return content, changes


def process_medium_tc(content):
    """应用Medium TC修改"""
    changes = []

    # 1. ThrottleMap 5-8
    for map_num in [5, 6, 7, 8]:
        replacements = MEDIUM_TC_THROTTLE[map_num]
        content, c = replace_throttle_map(content, map_num, replacements)
        changes.extend(c)

    # 2. ATC参数
    for old_str, new_str in MEDIUM_TC_ATC.items():
        if old_str in content:
            content = content.replace(old_str, new_str)
            tag = old_str.split('"')[0].split('<')[-1].split(' ')[0]
            changes.append(tag)
        else:
            print("    [警告] 未找到: {}".format(old_str[:60]))

    # 3. ATC强度曲线
    if MEDIUM_TC_STRENGTH_DRY_OLD in content:
        content = content.replace(MEDIUM_TC_STRENGTH_DRY_OLD, MEDIUM_TC_STRENGTH_DRY_NEW)
        changes.append('ATCStrengthDry')
    else:
        print("    [警告] 未找到ATCStrengthThrottleFactorSpline(干地)")

    if MEDIUM_TC_STRENGTH_WET_OLD in content:
        content = content.replace(MEDIUM_TC_STRENGTH_WET_OLD, MEDIUM_TC_STRENGTH_WET_NEW)
        changes.append('ATCStrengthWet')
    else:
        print("    [警告] 未找到ATCStrengthThrottleFactorSplineWet(湿地)")

    # 4. Peak滑移曲线
    if MEDIUM_TC_PEAK_SLIP_OLD in content:
        content = content.replace(MEDIUM_TC_PEAK_SLIP_OLD, MEDIUM_TC_PEAK_SLIP_NEW)
        changes.append('ATCPeakSlip')
    else:
        print("    [警告] 未找到SpeedATCPeakSlipFactorSpline")

    if MEDIUM_TC_PEAK_SLIP_WET_OLD in content:
        content = content.replace(MEDIUM_TC_PEAK_SLIP_WET_OLD, MEDIUM_TC_PEAK_SLIP_WET_NEW)
        changes.append('ATCPeakSlipWet')
    else:
        print("    [警告] 未找到SpeedATCPeakSlipFactorSplineWet")

    # 5. 碰撞损伤
    count = content.count(COLLISION_OLD)
    if count == 2:
        content = content.replace(COLLISION_OLD, COLLISION_NEW)
        changes.append('CollisionDamage x2')
    elif count > 0:
        print("    [警告] 碰撞损伤匹配数({})!=2，仍替换".format(count))
        content = content.replace(COLLISION_OLD, COLLISION_NEW)
        changes.append('CollisionDamage x{}'.format(count))
    else:
        print("    [警告] 未找到CollisionSpeedTyreDamageRateSpline")

    return content, changes


def process_full_tc(content):
    """应用Full TC = Medium TC优化(ThrottleMap 5-8) + Full TC独立优化(ThrottleMap 9-14)"""
    changes = []

    # 1. Medium TC优化应用到5-8
    content, c1 = process_medium_tc(content)
    changes.extend(c1)

    # 2. Full TC独立优化应用到9-14（比Medium更激进，各档独立）
    for map_num in [9, 10, 11, 12, 13, 14]:
        content, c = replace_throttle_map(content, map_num, FULL_TC_THROTTLE[map_num])
        changes.extend(c)

    return content, changes


def process_better_tc_abs(content):
    """Better TC and ABS = 逻辑优化版TC + 逻辑优化版ABS
    不修改抓地系数，只修改TC和ABS的生效逻辑让整体更快"""
    changes = []

    # 1. Full TC 全部优化（ThrottleMap 5-14 + ATC + 碰撞）
    content, c = process_full_tc(content)
    changes.extend(c)

    # 2. ABS 逻辑优化（无抓地系数修改，只峰值滑移+刹车标量）
    content, c = adjust_abs_logic(content)
    changes.extend(c)

    return content, changes


def apply_ers_gear_limits(content):
    """ERS低档位限制：每个档位使用500kW的不同比例"""
    # Mode 0 (None): 不变
    # Mode 1 (Medium): 渐进部署
    medium_old = (
        '    <Mode name="1">\n'
        '      <Name value="Medium" />\n'
        '      <FirstGearModifier value="0.0" />\n'
        '      <SecondGearModifier value="0.2" />\n'
        '      <ThirdGearModifier value="0.3" />\n'
        '      <FourthGearModifier value="0.7" />\n'
        '      <FifthGearModifier value="0.7" />\n'
        '      <SixthGearModifier value="0.7" />\n'
        '      <SeventhGearModifier value="0.7" />\n'
        '      <EighthGearModifier value="0.7" />\n'
        '    </Mode>'
    )
    medium_new = (
        '    <Mode name="1">\n'
        '      <Name value="Medium" />\n'
        '      <FirstGearModifier value="0.0" />\n'
        '      <SecondGearModifier value="0.08" />\n'
        '      <ThirdGearModifier value="0.20" />\n'
        '      <FourthGearModifier value="0.40" />\n'
        '      <FifthGearModifier value="0.55" />\n'
        '      <SixthGearModifier value="0.60" />\n'
        '      <SeventhGearModifier value="0.55" />\n'
        '      <EighthGearModifier value="0.50" />\n'
        '    </Mode>'
    )

    # Mode 2 (Overtake): 激进部署
    overtake_old = (
        '    <Mode name="2">\n'
        '      <Name value="Overtake" />\n'
        '      <FirstGearModifier value="0.0" />\n'
        '      <SecondGearModifier value="0.3" />\n'
        '      <ThirdGearModifier value="0.6" />\n'
        '      <FourthGearModifier value="1" />\n'
        '      <FifthGearModifier value="1" />\n'
        '      <SixthGearModifier value="1" />\n'
        '      <SeventhGearModifier value="1" />\n'
        '      <EighthGearModifier value="1" />\n'
        '    </Mode>'
    )
    overtake_new = (
        '    <Mode name="2">\n'
        '      <Name value="Overtake" />\n'
        '      <FirstGearModifier value="0.0" />\n'
        '      <SecondGearModifier value="0.15" />\n'
        '      <ThirdGearModifier value="0.35" />\n'
        '      <FourthGearModifier value="0.55" />\n'
        '      <FifthGearModifier value="0.80" />\n'
        '      <SixthGearModifier value="0.90" />\n'
        '      <SeventhGearModifier value="1.00" />\n'
        '      <EighthGearModifier value="1.00" />\n'
        '    </Mode>'
    )

    # Mode 3 (Hotlap): 排位模式
    hotlap_old = (
        '    <Mode name="3">\n'
        '      <Name value="Hotlap" />\n'
        '      <FirstGearModifier value="0" />\n'
        '      <SecondGearModifier value="0.25" />\n'
        '      <ThirdGearModifier value="0.45" />\n'
        '      <FourthGearModifier value="0.9" />\n'
        '      <FifthGearModifier value="1.0" />\n'
        '      <SixthGearModifier value="1.0" />\n'
        '      <SeventhGearModifier value="0.9" />\n'
        '      <EighthGearModifier value="0.9" />\n'
        '    </Mode>'
    )
    hotlap_new = (
        '    <Mode name="3">\n'
        '      <Name value="Hotlap" />\n'
        '      <FirstGearModifier value="0.0" />\n'
        '      <SecondGearModifier value="0.10" />\n'
        '      <ThirdGearModifier value="0.30" />\n'
        '      <FourthGearModifier value="0.50" />\n'
        '      <FifthGearModifier value="0.75" />\n'
        '      <SixthGearModifier value="0.85" />\n'
        '      <SeventhGearModifier value="0.80" />\n'
        '      <EighthGearModifier value="0.75" />\n'
        '    </Mode>'
    )

    changes = []
    for label, old, new in [('ERS_Medium', medium_old, medium_new),
                              ('ERS_Overtake', overtake_old, overtake_new),
                              ('ERS_Hotlap', hotlap_old, hotlap_new)]:
        count = content.count(old)
        if count == 1:
            content = content.replace(old, new)
            changes.append(label)
        else:
            print("    [警告] {}匹配数({})!=1".format(label, count))

    return content, changes


def process_booster(content):
    """Booster完整版：动力(process_booster_power) + TC(process_full_tc) + ABS(adjust_abs)"""
    changes = []

    # 1. 动力部分：引擎/ERS/DRS/减阻
    content, c = process_booster_power(content)
    changes.extend(c)

    # 2. TC优化：ThrottleMap 5-14 + ATC + 碰撞
    content, c = process_full_tc(content)
    changes.extend(c)

    # 3. ABS优化：抓地系数+峰值滑移+制动力标量
    content, c = adjust_abs(content)
    changes.extend(c)

    return content, changes


def process_booster_power(content):
    """Booster动力部分：发动机/ERS/DRS/减阻，不含TC/ABS"""
    changes = []

    # 1. ERS低档位限制
    content, ers_changes = apply_ers_gear_limits(content)
    changes.extend(ers_changes)

    # 2. ERS回收效率翻倍
    content, c = adjust_ers_harvest_efficiency(content)
    changes.extend(c)

    # 3. 引擎功率×1.45
    content, c = apply_revs_power_boost(content, 1.45)
    changes.extend(c)

    # 4. 降低BSFC保持油耗速度不变
    content, c = adjust_fuel_consumption(content)
    changes.extend(c)

    # 5. 后轮抓地力+8%
    content, c = adjust_tyre_grip(content)
    changes.extend(c)

    # 6. 应用regex替换（ERS/MGU-K/DRS/减阻）
    for item in BOOSTER_REGEX_REPLACEMENTS:
        pattern = item[0]
        if item[2] == 'BodyDragMin×0.90':
            content, c = apply_body_drag_min(content)
            changes.extend(c)
            continue
        if callable(item[1]):
            newc, n = re.subn(pattern, item[1], content)
            if n > 0:
                content = newc
                changes.append('{} (x{})'.format(item[2], n))
            else:
                print("    [警告] 未匹配: {}".format(item[2]))
            continue
        replacement = item[1]
        label = item[2]
        if isinstance(replacement, (int, float)):
            continue
        newc, n = re.subn(pattern, replacement, content)
        if n > 0:
            content = newc
            changes.append('{} (x{})'.format(label, n))
        else:
            print("    [警告] 未匹配: {}".format(label))

    return content, changes

# ============================================================
# 主流程
# ============================================================


# ============================================================
# Mod: spec2026 (2026 Technical Regulations)
# 基于2026赛季技术规则变更
# ============================================================


def apply_spec2026_chassis_mass(content):
    """车重-30kg + MOI同比缩放"""
    pattern = r'(<Chassis>\s*<Mass value=")(\d+)(" />)'
    m = re.search(pattern, content)
    if not m:
        return content, []

    old_mass = float(m.group(2))
    new_mass = old_mass - 30
    mass_ratio = new_mass / old_mass

    moi_match = re.search(
        r'<MOIX value="(\d+)" />\s*<MOIY value="(\d+)" />\s*<MOIZ value="(\d+)" />',
        content
    )
    if not moi_match:
        return content, []

    old_moi_x, old_moi_y, old_moi_z = (
        int(moi_match.group(1)), int(moi_match.group(2)), int(moi_match.group(3))
    )
    new_moi_x = max(1, int(old_moi_x * mass_ratio))
    new_moi_y = max(1, int(old_moi_y * mass_ratio))
    new_moi_z = max(1, int(old_moi_z * mass_ratio))

    old_block = (
        '<Chassis>\n'
        '    <Mass value="{}" />\n'
        '    <MOIX value="{}" />\n'
        '    <MOIY value="{}" />\n'
        '    <MOIZ value="{}" />'
    ).format(int(old_mass), old_moi_x, old_moi_y, old_moi_z)

    new_block = (
        '<Chassis>\n'
        '    <Mass value="{}" />\n'
        '    <MOIX value="{}" />\n'
        '    <MOIY value="{}" />\n'
        '    <MOIZ value="{}" />'
    ).format(int(new_mass), new_moi_x, new_moi_y, new_moi_z)

    if old_block in content:
        content = content.replace(old_block, new_block, 1)
        return content, [
            'ChassisMass {:.0f}->{:.0f} (-30kg)'.format(old_mass, new_mass),
            'MOIx{:.4f}'.format(mass_ratio)
        ]
    return content, []


def apply_spec2026_tyre_spec(content):
    """轮胎：前305->280mm, 后405->375mm, 窄胎降抓地"""
    changes = []

    # Rear
    rear_width = 0.456 * 375.0 / 405.0
    rear_grip = 0.980
    rear_block_old = (
        '<Tyre name="Rear">\n'
        '      <TyreLoadMax value="20000" />\n'
        '      <Mass value="37" />\n'
        '      <Inertia value="2.1" />\n'
        '      <TyreWidth value="0.456" />\n'
        '      <TyreRadius value="0.36" />\n'
        '      <AlloyRadius value="0.2477" />\n'
        '      <MinGripMultiplier value="0.55" />\n'
        '      <MaxGripMultiplier value="1.000000" />\n'
        '      <GripMultiplier value="1.000000" />'
    )
    rear_block_new = (
        '<Tyre name="Rear">\n'
        '      <TyreLoadMax value="20000" />\n'
        '      <Mass value="37" />\n'
        '      <Inertia value="2.1" />\n'
        '      <TyreWidth value="{:.3f}" />\n'
        '      <TyreRadius value="0.36" />\n'
        '      <AlloyRadius value="0.2477" />\n'
        '      <MinGripMultiplier value="0.55" />\n'
        '      <MaxGripMultiplier value="1.000000" />\n'
        '      <GripMultiplier value="{:.3f}" />'
    ).format(rear_width, rear_grip)

    if rear_block_old in content:
        content = content.replace(rear_block_old, rear_block_new)
        changes.append('RearTyre 405->375mm, Gripx{:.3f}'.format(rear_grip))
    else:
        print("    [警告] 未找到后轮Tyre段落")

    # Front
    front_width = 0.361 * 280.0 / 305.0
    front_grip = 0.975
    front_block_old = (
        '<Tyre name="Front">\n'
        '      <TyreLoadMax value="20000" />\n'
        '      <Mass value="30" />\n'
        '      <Inertia value="1.8" />\n'
        '      <TyreWidth value="0.361" />\n'
        '      <TyreRadius value="0.36" />\n'
        '      <AlloyRadius value="0.2477" />\n'
        '      <MinGripMultiplier value="0.55" />\n'
        '      <MaxGripMultiplier value="1.000000" />\n'
        '      <GripMultiplier value="1.000000" />'
    )
    front_block_new = (
        '<Tyre name="Front">\n'
        '      <TyreLoadMax value="20000" />\n'
        '      <Mass value="30" />\n'
        '      <Inertia value="1.8" />\n'
        '      <TyreWidth value="{:.3f}" />\n'
        '      <TyreRadius value="0.36" />\n'
        '      <AlloyRadius value="0.2477" />\n'
        '      <MinGripMultiplier value="0.55" />\n'
        '      <MaxGripMultiplier value="1.000000" />\n'
        '      <GripMultiplier value="{:.3f}" />'
    ).format(front_width, front_grip)

    if front_block_old in content:
        content = content.replace(front_block_old, front_block_new)
        changes.append('FrontTyre 305->280mm, Gripx{:.3f}'.format(front_grip))
    else:
        print("    [警告] 未找到前轮Tyre段落")

    return content, changes


def apply_spec2026_mgu_k(content):
    """MGU-K: 120kW->350kW, ERS容量x3"""
    changes = []

    if '<MaxDeployPower value="126.3e3" />' in content:
        content = content.replace(
            '<MaxDeployPower value="126.3e3" />',
            '<MaxDeployPower value="350e3" />'
        )
        changes.append('MGUK 126kW->350kW')
    else:
        print("    [警告] 未找到 MaxDeployPower")

    for param, old_val, new_val in [
        ('HarvestLimitMGUK', '2.0e6', '6.0e6'),
        ('DeployLimitMGUK', '4.0e6', '12.0e6'),
        ('EnergyStoreCapacity', '4.0e6', '12.0e6'),
    ]:
        old_str = '<{} value="{}" />'.format(param, old_val)
        new_str = '<{} value="{}" />'.format(param, new_val)
        if old_str in content:
            content = content.replace(old_str, new_str)
            changes.append('{} {:.0e}->{:.0e}'.format(param, float(old_val), float(new_val)))
        else:
            print("    [警告] 未找到 {}".format(param))

    return content, changes


def process_spec2026(content):
    """应用2026技术规格修改"""
    changes = []

    # 1. 车重-30kg + MOI缩放
    content, c = apply_spec2026_chassis_mass(content)
    changes.extend(c)

    # 2. ICE功率降低: 530kW->400kW (x0.755)
    content, c = apply_revs_power_boost(content, 0.755)
    changes.extend(c)

    # 3. MGU-K增强: 120kW->350kW, ERS容量x3
    content, c = apply_spec2026_mgu_k(content)
    changes.extend(c)

    # 4. 轮胎变窄 + 抓地力适配
    content, c = apply_spec2026_tyre_spec(content)
    changes.extend(c)

    return content, changes

MOD_CONFIGS = {
    'better_tc_abs': {
        'name': 'Better TC and ABS',
        'out_dir': 'Better TC and ABS',
        'process_fn': process_better_tc_abs,
        'needs_erp_from': FRESH_BASE,
    },
    'booster': {
        'name': 'Booster',
        'out_dir': 'Booster',
        'process_fn': process_booster,
        'process_fn_power': process_booster_power,
        'process_fn_tcabs': process_better_tc_abs,
        'dual_output': True,
        'needs_erp_from': GAME_ERP,
    },

    'spec2026': {
        'name': '2026 Spec',
        'out_dir': '2026',
        'process_fn': process_spec2026,
        'needs_erp_from': FRESH_BASE,
    },
}





def build_mod(mod_key, player_team=None):
    """构建mod。支持双输出：若mod配置了dual_output，同时生成动力版和动力+TCABS版。
    Args:
        mod_key: mod名称 (booster, better_tc_abs)
        player_team: 玩家车队名
    """
    if mod_key not in MOD_CONFIGS:
        print("未知mod: {}".format(mod_key))
        return

    config = MOD_CONFIGS[mod_key]
    mod_name = config['name']
    erp_source = config['needs_erp_from']
    is_dual = config.get('dual_output', False)

    if is_dual:
        variants = [
            (config['process_fn_power'], config['out_dir']),
            (config['process_fn_tcabs'], config['out_dir'] + '+TCABS'),
        ]
    else:
        variants = [(config['process_fn'], config['out_dir'])]

    for process_fn, variant_dir in variants:
        _build_single(mod_name, variant_dir, process_fn, erp_source, player_team)


def _build_single(mod_name, out_dir_name, process_fn, erp_source, player_team):
    """构建单一版本的mod输出"""
    print("\n" + "="*70)
    print(" 构建: {} (→ {})".format(mod_name, out_dir_name))
    if player_team:
        print(" 玩家车队: {} (仅该车队ERP注入修改)".format(player_team))
    else:
        print(" 全部车队ERP注入修改")
    print("="*70)

    teams = sorted([d for d in os.listdir(SOURCE_DIR)
                    if os.path.isdir(os.path.join(FRESH_BASE, d))])

    out_root = os.path.join(OUT_ROOT, out_dir_name, 'F1 25', '2025_asset_groups', 'f1_2025_vehicle_package', 'teams')

    all_changes = {}
    processed = 0
    erp_inject_ok = 0
    erp_inject_fail = 0

    for team in teams:
        team_dir = os.path.join(SOURCE_DIR, team, 'wep')
        xml_files = glob.glob(os.path.join(team_dir, '*.vtf.xml'))

        if not xml_files:
            continue

        xml_path = xml_files[0]
        team_out = os.path.join(out_root, team, 'wep')
        os.makedirs(team_out, exist_ok=True)

        with open(xml_path, 'r', encoding='utf-8') as f:
            content = f.read()

        new_content, changes = process_fn(content)

        out_xml = os.path.join(team_out, os.path.basename(xml_path))
        with open(out_xml, 'w', encoding='utf-8') as f:
            f.write(new_content)

        wep_dir = os.path.join(erp_source, team, 'wep')
        erp_files = glob.glob(os.path.join(wep_dir, '*.erp'))

        is_player = (player_team and team == player_team) or (not player_team)

        for erp_file in erp_files:
            erp_basename = os.path.basename(erp_file)
            output_erp = os.path.join(team_out, erp_basename)

            if is_player:
                ok = inject_erp(erp_file, out_xml, output_erp)
                if ok:
                    erp_inject_ok += 1
                else:
                    erp_inject_fail += 1
                    shutil.copy2(erp_file, output_erp)
                    print("    [回退] 使用原始ERP: {}".format(erp_basename))
            else:
                shutil.copy2(erp_file, output_erp)

        processed += 1
        all_changes[team] = changes

        inject_mark = " [ERP注入]" if is_player else ""
        status = "  {}{}: {}项修改".format(team, inject_mark, len(changes))
        if len(changes) < 15:
            status += " [{}]".format(', '.join(changes[:5]))
            if len(changes) > 5:
                status += "..."
        print(status)

    teams_out = out_root
    game_teams_dir = GAME_ERP
    for shared_file in ['common.erp', 'common_fom.erp']:
        src = os.path.join(game_teams_dir, shared_file)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(teams_out, shared_file))

    fom_car_src = os.path.join(game_teams_dir, 'fom_car')
    fom_car_dst = os.path.join(teams_out, 'fom_car')
    if os.path.exists(fom_car_src) and not os.path.exists(fom_car_dst):
        shutil.copytree(fom_car_src, fom_car_dst)

    print("\n  处理: {}支车队".format(processed))
    print("  ERP注入: {}成功, {}失败".format(erp_inject_ok, erp_inject_fail))
    print("  输出: {}".format(os.path.join(OUT_ROOT, out_dir_name)))

    all_c = [item for sublist in all_changes.values() for item in sublist]
    from collections import Counter
    stats = Counter(all_c)
    print("\n  修改统计 (Top 20):")
    for item, count in stats.most_common(20):
        print("    {}: {}".format(item, count))

    # === 自动打包 + 移动到工作区 ===
    _archive_and_cleanup(out_dir_name)


def _archive_and_cleanup(out_dir_name):
    """将构建好的mod目录打包为.zip，然后移动目录到工作区(BASE_DIR)，
    输出目录只保留.zip文件。"""
    mod_dir_path = os.path.join(OUT_ROOT, out_dir_name)
    zip_path = os.path.join(OUT_ROOT, out_dir_name + '.zip')

    if not os.path.isdir(mod_dir_path):
        print("    [警告] 模目录不存在，无法打包: {}".format(mod_dir_path))
        return

    # 打包 zip
    try:
        if os.path.exists(zip_path):
            os.remove(zip_path)
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for root, dirs, files in os.walk(mod_dir_path):
                for fn in files:
                    abs_path = os.path.join(root, fn)
                    arc_name = os.path.relpath(abs_path, os.path.dirname(mod_dir_path))
                    zf.write(abs_path, arc_name)
        print("    [打包] {} ({:.1f}MB)".format(zip_path, os.path.getsize(zip_path) / 1e6))
    except Exception as e:
        print("    [警告] 打包失败: {}".format(e))
        return

    # 移动目录到工作区（覆盖已有）
    dest_dir = os.path.join(BASE_DIR, out_dir_name)
    try:
        if os.path.exists(dest_dir):
            shutil.rmtree(dest_dir)
        shutil.move(mod_dir_path, dest_dir)
        print("    [移动] {} → {}".format(out_dir_name, BASE_DIR))
    except Exception as e:
        print("    [警告] 移动失败: {}".format(e))

    # 确保输出目录只有 zip
    print("    [清理] {} 只保留 .zip".format(OUT_ROOT))


def inject_erp(erp_source_path, xml_path, output_erp_path):
    """调用PowerShell将修改后的XML注入到ERP中"""
    if not os.path.exists(PS_INJECT_SCRIPT):
        print("    [错误] 未找到注入脚本: {}".format(PS_INJECT_SCRIPT))
        return False

    if not os.path.exists(erp_source_path):
        print("    [错误] ERP源文件不存在: {}".format(erp_source_path))
        return False

    if not os.path.exists(xml_path):
        print("    [错误] XML文件不存在: {}".format(xml_path))
        return False

    # 使用pwsh (PowerShell 7) 而不是 powershell (5.1)，因为EgoEngineLibrary需要.NET 6
    pwsh_path = shutil.which('pwsh') or shutil.which('pwsh.exe') or 'pwsh'
    cmd = [
        pwsh_path, '-ExecutionPolicy', 'Bypass', '-NoProfile', '-File',
        PS_INJECT_SCRIPT,
        '-ErpPath', erp_source_path,
        '-XmlPath', xml_path,
        '-OutputPath', output_erp_path
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        # 过滤输出，只显示关键行
        for line in result.stdout.split('\n'):
            line = line.strip()
            if line and ('[OK]' in line or 'Error' in line):
                print("    " + line)
        if result.returncode != 0:
            print("    [错误] ERP注入失败 (exit code {})".format(result.returncode))
            if result.stderr:
                for line in result.stderr.split('\n')[-3:]:
                    if line.strip():
                        print("    stderr: " + line.strip())
            return False
        return True
    except subprocess.TimeoutExpired:
        print("    [错误] ERP注入超时")
        return False
    except Exception as e:
        print("    [错误] ERP注入异常: {}".format(e))
        return False


def main():
    global SOURCE_DIR
    if len(sys.argv) < 2:
        print(__doc__)
        return

    mode = sys.argv[1].lower()
    player_team = None

    # 解析 --player-team 参数
    if '--player-team' in sys.argv:
        idx = sys.argv.index('--player-team')
        if idx + 1 < len(sys.argv):
            player_team = sys.argv[idx + 1].lower()

    # 解析 --source 参数：指定源文件目录（teams/级别）
    if '--source' in sys.argv:
        idx = sys.argv.index('--source')
        if idx + 1 < len(sys.argv):
            src = os.path.abspath(sys.argv[idx + 1])
            if os.path.isdir(src):
                SOURCE_DIR = src
                print("[源目录] {}".format(SOURCE_DIR))
            else:
                print("[警告] 源目录不存在，使用默认: {}".format(FRESH_BASE))

    if mode == 'all':
        for key in MOD_CONFIGS:
            build_mod(key, player_team)
    elif mode in MOD_CONFIGS:
        build_mod(mode, player_team)
    else:
        print("未知模式: {}".format(mode))
        print("可用模式: all, booster, better_tc_abs, spec2026")
        print("可选参数: --player-team <车队名> (如 haas, myteam_ferrari)")
        print("          --source <路径> (指定源文件teams/目录，默认 fresh_base/teams)")

if __name__ == '__main__':
    main()
