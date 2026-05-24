#!/usr/bin/env python3
"""F1 25 Mod Builder — 数据驱动版（~580行，原~1740行）
用法:
  python build_mods.py booster
  python build_mods.py booster --player-team haas
  python build_mods.py better_tc_abs
  python build_mods.py booster --tcabs-from-existing Booster
"""

import os, re, sys, glob, shutil, subprocess, zipfile
from collections import Counter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRESH_BASE = os.path.join(BASE_DIR, 'fresh_base', 'teams')
SOURCE_DIR = FRESH_BASE
GAME_ERP = r"C:\Game\Steam\steamapps\common\F1 25\2025_asset_groups\f1_2025_vehicle_package\teams"
OUT_ROOT = r"C:\sceatcher3\Code\F1 mod output"
PS_INJECT = os.path.join(BASE_DIR, 'inject_erp.ps1')

# ── XML 生成/替换工具 ────────────────────────────────────────

GEAR_NAMES = ['First','Second','Third','Fourth','Fifth','Sixth','Seventh','Eighth']

def _spline(tag, pts, indent=4):
    i = ' ' * (indent + 2)
    inner = '\n'.join(f'{i}<SplineElement x="{x}" y="{y}" op="=" />' for x, y in pts)
    return f'<{tag} numVertices="{len(pts)}">\n{inner}\n{" " * indent}</{tag}>'

def _ers_block(mid, name, gears):
    gs = ''.join(f'      <{GEAR_NAMES[i-1]}GearModifier value="{g}" />\n' for i, g in enumerate(gears, 1))
    return f'    <Mode name="{mid}">\n      <Name value="{name}" />\n{gs}    </Mode>'

def _tyre_block(name, width, grip, mass=37, inertia=2.1):
    if name == 'Front': mass, inertia = 30, 1.8
    return (f'<Tyre name="{name}">\n      <TyreLoadMax value="20000" />\n      <Mass value="{mass}" />\n      <Inertia value="{inertia}" />\n      <TyreWidth value="{width:.3f}" />\n      <TyreRadius value="0.36" />\n      <AlloyRadius value="0.2477" />\n      <MinGripMultiplier value="0.55" />\n      <MaxGripMultiplier value="1.000000" />\n      <GripMultiplier value="{grip:.6f}" />')

def _apply_spline(content, tag, pts, count=1):
    """替换 <tag>...</tag> 内的 SplineElement 点集（自动保持缩进）"""
    n = 0
    for _ in range(count):
        m = re.search(rf'<{tag}\b[^>]*>', content)
        if not m: break
        et = f'</{tag}>'
        try: e = content.index(et, m.end()) + len(et)
        except ValueError: break
        block = content[m.start():e]
        im = re.search(r'\n(\s*)<SplineElement', block)
        si = im.group(1) if im else '      '
        bol = content.rfind('\n', 0, m.start()) + 1
        oi = content[bol:m.start()]
        lines = [f'{oi}<{tag} numVertices="{len(pts)}">']
        for x, y in pts:
            lines.append(f'{si}<SplineElement x="{x}" y="{y}" op="=" />')
        lines.append(f'{oi}</{tag}>')
        content = content[:bol] + '\n'.join(lines) + content[e:]
        n += 1
    return content, n

def _replace_ers_modes(content, modes):
    """modes: [(mid, name, [8 gears_old], [8 gears_new]), ...]"""
    ch = []
    for mid, name, og, ng in modes:
        old, new = _ers_block(mid, name, og), _ers_block(mid, name, ng)
        if old in content:
            content = content.replace(old, new); ch.append(f'ERS{mid}')
        else: print(f"    [警告] 未找到ERS Mode {mid}")
    return content, ch

def _repl_throttle(content, num, repls):
    """替换 ThrottleMap{N} 的 y 值: repls {old_y: new_y, ...}"""
    tag = f'ThrottleMap{num}'
    m = re.search(rf'<{tag}\b[^>]*>', content)
    if not m: return content, []
    et = f'</{tag}>'
    try: e = content.index(et, m.end()) + len(et)
    except ValueError: return content, []
    old = content[m.start():e]; new = old
    for oy, ny in repls.items():
        new = new.replace(f'y="{oy}"', f'y="{ny}"')
    if new == old: return content, []
    return content[:m.start()] + new + content[e:], [f'TM{num}']

def _swap(content, old, new, label):
    if old not in content: return content, []
    return content.replace(old, new), [label]

# ── Mod 参数数据（紧凑格式） ──────────────────────────────────

MEDIUM_TC_TM = {
    5: {0.066:0.090, 0.156:0.190, 0.230:0.290, 0.332:0.390, 0.443:0.500, 0.547:0.600, 0.674:0.710, 0.800:0.810, 0.890:0.910},
    6: {0.065:0.085, 0.146:0.185, 0.216:0.285, 0.313:0.385, 0.418:0.490, 0.518:0.590, 0.640:0.700, 0.775:0.800, 0.875:0.900},
    7: {0.060:0.080, 0.135:0.180, 0.202:0.280, 0.296:0.380, 0.398:0.480, 0.496:0.580, 0.616:0.690, 0.745:0.790, 0.865:0.890},
    8: {0.056:0.075, 0.127:0.175, 0.192:0.275, 0.285:0.375, 0.385:0.475, 0.485:0.575, 0.605:0.680, 0.730:0.780, 0.860:0.880},
}
FULL_TC_TM = {
    9:  {0.066:0.110, 0.156:0.220, 0.230:0.330, 0.332:0.430, 0.443:0.540, 0.547:0.640, 0.674:0.740, 0.800:0.830, 0.890:0.920},
    10: {0.065:0.105, 0.146:0.215, 0.216:0.325, 0.313:0.425, 0.418:0.530, 0.518:0.630, 0.640:0.730, 0.775:0.820, 0.875:0.910},
    11: {0.060:0.100, 0.135:0.210, 0.202:0.320, 0.296:0.420, 0.398:0.520, 0.496:0.620, 0.616:0.720, 0.745:0.810, 0.865:0.900},
    12: {0.056:0.095, 0.127:0.205, 0.216:0.315, 0.285:0.415, 0.385:0.515, 0.485:0.615, 0.605:0.710, 0.730:0.800, 0.860:0.890},
    13: {0.056:0.100, 0.127:0.210, 0.192:0.320, 0.285:0.420, 0.385:0.520, 0.485:0.620, 0.605:0.720, 0.730:0.810, 0.860:0.900},
    14: {0.056:0.110, 0.127:0.220, 0.192:0.330, 0.285:0.430, 0.385:0.530, 0.485:0.630, 0.605:0.730, 0.730:0.820, 0.860:0.920},
}

# 曲线点集: (tag, [(x,y),...])
ATC_STR_DRY = ('ATCStrengthThrottleFactorSpline', [(0,0),(0.5,0.40),(1,0.65)])
ATC_STR_WET = ('ATCStrengthThrottleFactorSplineWet', [(0,0),(0.5,0.55),(1,0.80)])
ATC_PEAK    = ('SpeedATCPeakSlipFactorSpline', [(0,2.3),(16,2.3),(40,1.01),(70,0.97),(100,0.94)])
ATC_PEAK_WET= ('SpeedATCPeakSlipFactorSplineWet', [(0,1.8),(17,1.8),(33,1.05),(52,0.93),(100,0.82)])
ABS_FRONT   = ('SpeedABSPeakSlipFactorSplineFront', [(0,1.70),(30,1.70),(63,0.85),(100,0.80)])
ABS_REAR    = ('SpeedABSPeakSlipFactorSplineRear', [(0,1.05),(30,1.00),(63,0.85),(100,0.80)])
ABS_BRAKE   = ('SpeedABSMaxBrakingScalarSpline', [(0,1.15),(65,1.15),(75,1.10),(100,1.05)])
ABS_FRONT_L = ('SpeedABSPeakSlipFactorSplineFront', [(0,1.75),(30,1.75),(63,0.90),(100,0.85)])
ABS_REAR_L  = ('SpeedABSPeakSlipFactorSplineRear', [(0,1.10),(30,1.05),(63,0.90),(100,0.85)])
ABS_BRAKE_L = ('SpeedABSMaxBrakingScalarSpline', [(0,1.15),(65,1.15),(75,1.10),(100,1.08)])
COLLISION   = ('CollisionSpeedTyreDamageRateSpline', [(0,0),(10,0.25),(20,0.60),(30,1.0)])

# ERS 档位 (mid, name, old_8gears, new_8gears)
ERS_MODES = [
    ('1','Medium',  ['0.0','0.2','0.3','0.7','0.7','0.7','0.7','0.7'],
                    ['0.0','0.08','0.20','0.40','0.55','0.60','0.55','0.50']),
    ('2','Overtake',['0.0','0.3','0.6','1','1','1','1','1'],
                    ['0.0','0.15','0.35','0.55','0.80','0.90','1.00','1.00']),
    ('3','Hotlap',  ['0','0.25','0.45','0.9','1.0','1.0','0.9','0.9'],
                    ['0.0','0.10','0.30','0.50','0.75','0.85','0.80','0.75']),
]

# 轮胎规格 (name, old_w, new_w, old_g, new_g)
TYRE_SPECS = [
    ('Rear',  0.456, 0.456*375/405, 1.0, 0.980),
    ('Front', 0.361, 0.361*280/305, 1.0, 0.975),
]

# Booster regex 替换
BOOSTER_REGEX = [
    (r'(<MaxDeployPower value=")126\.3e3(" />)', r'\g<1>200e3\g<2>'),
    (r'(<HarvestLimitMGUK value=")2\.0e6(" />)', r'\g<1>4.0e6\g<2>'),
    (r'(<DeployLimitMGUK value=")4\.0e6(" />)', r'\g<1>8.0e6\g<2>'),
    (r'(<EnergyStoreCapacity value=")4\.0e6(" />)', r'\g<1>8.0e6\g<2>'),
    (r'(<DRSOpenCloseSpeed value=")13(" />)', r'\g<1>8\g<2>'),
    (r'(<DRSRotationAngleRadians value=")0\.646(" />)', r'\g<1>0.775\g<2>'),
]

# spec2026 MGU-K (param, old_val, new_val)
SPEC2026_MGUK = [
    ('MaxDeployPower', '126.3e3', '350e3'),
    ('HarvestLimitMGUK', '2.0e6', '16.0e6'),
    ('DeployLimitMGUK', '4.0e6', '12.0e6'),
    ('EnergyStoreCapacity', '4.0e6', '12.0e6'),
    ('EnergyHarvestEfficencyMGUH', '0.95', '2.55'),
]

# ── Mod 处理函数 ──────────────────────────────────────────────

def _boost_revs(content, factor):
    m = re.search(r'(<RevsPowerSpline[^>]*>.*?</RevsPowerSpline>)', content, re.DOTALL)
    if not m: return content, []
    sec = m.group(1)
    ns = re.sub(r'(<SplineElement x="[^"]*" y=")(\d+)(\.?\d*)(" op=)',
                lambda m2: f'{m2.group(1)}{int(float(m2.group(2))*factor)}{m2.group(4)}', sec)
    return content.replace(sec, ns), [f'Revs×{factor}']

def _body_drag_min(content):
    c, n = re.subn(r'(<BodyDragCoeffMin value=")([^"]+)(" />)',
                   lambda m: f'{m.group(1)}{float(m.group(2))*0.90:.6f}{m.group(3)}', content)
    return c, n

def _chassis_mass(content, delta=0, factor=0):
    m = re.search(r'(<Chassis>\s*<Mass value=")(\d+)(" />)', content)
    if not m: return content, []
    om = int(m.group(2))
    nm = int(om * factor) if factor else int(om + delta)
    r = nm / om
    mi = re.search(r'<MOIX value="(\d+)" />\s*<MOIY value="(\d+)" />\s*<MOIZ value="(\d+)" />', content)
    if not mi: return content, []
    ob = f'<Chassis>\n    <Mass value="{om}" />\n    <MOIX value="{mi.group(1)}" />\n    <MOIY value="{mi.group(2)}" />\n    <MOIZ value="{mi.group(3)}" />'
    if ob not in content: return content, []
    nb = f'<Chassis>\n    <Mass value="{nm}" />\n    <MOIX value="{max(1,int(int(mi.group(1))*r))}" />\n    <MOIY value="{max(1,int(int(mi.group(2))*r))}" />\n    <MOIZ value="{max(1,int(int(mi.group(3))*r))}" />'
    return content.replace(ob, nb, 1), [f'Chassis {om}→{nm}kg']

def _fuel_bsfc(content, factor=1.45):
    c, n = content, 0
    for p in ['FuelBsfcMin', 'FuelBsfcMax']:
        c, k = re.subn(rf'(<{p} value=")([^"]+)(" />)',
                       lambda m, _p=p: f'{m.group(1)}{float(m.group(2))/factor:.3E}{m.group(3)}', c, count=1)
        n += k
    return (c, [f'FuelBsfc÷{factor}']) if n else (c, [])

def _apply_splines(content, specs):
    """批量替换 spline。specs: [(tag, pts, count?), ...]"""
    c, ch = content, []
    for item in specs:
        tag, pts = item[0], item[1]
        cnt = item[2] if len(item) > 2 else 1
        c, n = _apply_spline(c, tag, pts, cnt)
        if n: ch.append(tag)
    return c, ch

def _apply_atc(content):
    c, ch = content, []
    for n in [5,6,7,8]:
        c, cc = _repl_throttle(c, n, MEDIUM_TC_TM[n]); ch += cc
    for old, new, lbl in [
        ('<ATCMediumGripFactorPlayer value="0.994" />','<ATCMediumGripFactorPlayer value="1.030" />','ATCGrip'),
        ('<ATCMediumGripFactorPlayerWet value="0.995" />','<ATCMediumGripFactorPlayerWet value="1.055" />','ATCGripWet'),
        ('<ATCDeActivationRate value="0.033" />','<ATCDeActivationRate value="0.080" />','ATCDeAct'),
    ]:
        c, cc = _swap(c, old, new, lbl); ch += cc
    for tag, pts in [ATC_STR_DRY, ATC_STR_WET, ATC_PEAK, ATC_PEAK_WET]:
        c, n = _apply_spline(c, tag, pts)
        if n: ch.append(tag)
    c, n = _apply_spline(c, COLLISION[0], COLLISION[1], 2)
    if n: ch.append('Collision')
    return c, ch

def _apply_abs(content, front, rear, brake, grip_items=None):
    c, ch = content, []
    for tag, pts in [front, rear, brake]:
        c, n = _apply_spline(c, tag, pts)
        if n: ch.append(tag)
    if grip_items:
        for old, new, lbl in grip_items:
            c, cc = _swap(c, old, new, lbl); ch += cc
    return c, ch

def _tyre_grip(content):
    c, n = re.subn(
        r'(<TyreWidth value="0\.456" />\s*<TyreRadius value="[^"]*" />\s*<AlloyRadius value="[^"]*" />\s*<MinGripMultiplier value=")0\.55'
        r'(" />\s*<MaxGripMultiplier value="[^"]*" />\s*<GripMultiplier value=")1\.000000',
        r'\g<1>0.60\g<2>1.080', content, count=1)
    return (c, ['RearGrip×1.08']) if n else (content, [])

def _apply_mguk_params(content, params):
    ch = []
    for p, ov, nv in params:
        old, new = f'<{p} value="{ov}" />', f'<{p} value="{nv}" />'
        if old in content:
            content = content.replace(old, new); ch.append(p)
    return content, ch

def _body_drag_both(content, factor=0.92):
    ch = []
    for p in ['BodyDragCoeffMin','BodyDragCoeffMax']:
        c, n = re.subn(rf'(<{p} value=")([^"]+)(" />)',
                       lambda m: f'{m.group(1)}{float(m.group(2))*factor:.6f}{m.group(3)}', content)
        if n: content, ch = c, ch + [p]
    return content, ch

# ── Mod 入口函数 ──────────────────────────────────────────────

def process_booster_power(content):
    c, ch = content, []
    c, cc = _replace_ers_modes(c, ERS_MODES); ch += cc
    c, cc = _boost_revs(c, 1.45); ch += cc
    c, cc = _fuel_bsfc(c); ch += cc
    c, cc = _apply_mguk_params(c, [('EnergyHarvestEfficencyMGUK','0.95','1.90'),('EnergyHarvestEfficencyMGUH','0.95','1.90')]); ch += cc
    cc, n = _body_drag_min(c); c = cc
    if n: ch.append('BodyDragMin×0.90')
    c, cc = _tyre_grip(c); ch += cc
    for pat, repl in BOOSTER_REGEX:
        c, n = re.subn(pat, repl, c)
        if n: ch.append('BoosterRegex')
    return c, ch

def process_booster(content):
    c, ch = process_booster_power(content)
    c, cc = _apply_atc(c); ch += cc
    for n in [9,10,11,12,13,14]:
        c, cc = _repl_throttle(c, n, FULL_TC_TM[n]); ch += cc
    c, cc = _apply_abs(c, ABS_FRONT, ABS_REAR, ABS_BRAKE, [
        ('<ABSOnGripFactorPlayer value="0.990" />','<ABSOnGripFactorPlayer value="1.050" />','ABS_GripPlayer'),
        ('<ABSOnGripFactorPlayerWet value="0.997" />','<ABSOnGripFactorPlayerWet value="1.080" />','ABS_GripWet'),
    ]); ch += cc
    return c, ch

def process_better_tc_abs(content):
    c, ch = _apply_atc(content)
    for n in [9,10,11,12,13,14]:
        c, cc = _repl_throttle(c, n, FULL_TC_TM[n]); ch += cc
    c, cc = _apply_abs(c, ABS_FRONT_L, ABS_REAR_L, ABS_BRAKE_L); ch += cc
    return c, ch

def process_spec2026(content):
    c, ch = content, []
    c, cc = _chassis_mass(c, -30); ch += cc
    c, cc = _boost_revs(c, 0.755); ch += cc
    c, cc = _apply_mguk_params(c, SPEC2026_MGUK); ch += cc
    for name, ow, nw, og, ng in TYRE_SPECS:
        old, new = _tyre_block(name, ow, og), _tyre_block(name, nw, ng)
        if old in c: c = c.replace(old, new); ch.append(f'{name}Tyre')
    c, cc = _body_drag_both(c); ch += cc
    c, cc = _replace_ers_modes(c, ERS_MODES); ch += cc
    return c, ch

def process_spec2026_tcabs(content):
    return process_better_tc_abs(content)

# ── Better Performance ───────────────────────────────────────

def _boost_revs_rpm(content, factor):
    """缩放 RevsPowerSpline 的 x 值（RPM）"""
    m = re.search(r'(<RevsPowerSpline[^>]*>.*?</RevsPowerSpline>)', content, re.DOTALL)
    if not m: return content, []
    sec = m.group(1)
    ns = re.sub(r'(x=")([\d.]+)(")',
                lambda m2: f'x="{float(m2.group(2))*factor}"', sec)
    return content.replace(sec, ns), [f'RPMx{factor}']

def _scale_gears(content, factor):
    """GearRatio1st-8th × factor"""
    ch = []
    for g in range(1, 9):
        c, n = re.subn(rf'(<GearRatio{g}\w+ value=")([\d.]+)(" />)',
                       lambda m: f'{m.group(1)}{float(m.group(2))*factor:.3f}{m.group(3)}', content)
        if n: content, ch = c, ch + [f'GR{g}']
    return content, ch

def _boost_all_tyre_grip(content, factor):
    """前后轮 GripMultiplier × factor"""
    ch = []
    for tyre in ['Front','Rear']:
        c, n = re.subn(
            rf'(<Tyre name="{tyre}">.*?<GripMultiplier value=")([\d.]+)(" />)',
            lambda m: f'{m.group(1)}{float(m.group(2))*factor:.6f}{m.group(3)}',
            content, count=1, flags=re.DOTALL)
        if n: content, ch = c, ch + [f'{tyre}Gripx{factor}']
    return content, ch

# spec2026 已用 ERS_MODES，Better Performance 用 240kW 适配的 ERS
BP_ERS_MODES = [
    ('1','Medium',  ['0.0','0.2','0.3','0.7','0.7','0.7','0.7','0.7'],
                    ['0.0','0.10','0.25','0.45','0.60','0.65','0.60','0.55']),
    ('2','Overtake',['0.0','0.3','0.6','1','1','1','1','1'],
                    ['0.0','0.20','0.45','0.65','0.85','1.0','1.0','1.0']),
    ('3','Hotlap',  ['0','0.25','0.45','0.9','1.0','1.0','0.9','0.9'],
                    ['0.0','0.15','0.35','0.55','0.80','0.90','0.85','0.80']),
]

def process_better_performance(content):
    """实验室级性能提升：模拟自然吸气+电能对决"""
    c, ch = content, []

    # 1. ICE: 功率×1.19, RPM×1.2 (550→654kW, 15000→18000rpm)
    c, cc = _boost_revs(c, 1.19); ch += cc
    c, cc = _boost_revs_rpm(c, 1.2); ch += cc
    # 限速器随RPM提升
    c, n = re.subn(r'(<LimiterRotationRate value=")([\d.]+)(" />)',
                   lambda m: f'{m.group(1)}{float(m.group(2))*1.2}{m.group(3)}', c)
    if n: ch.append('LimiterRPMx1.2')

    # 2. 油耗降低至80%
    c, cc = _fuel_bsfc(c, factor=1.25); ch += cc  # ×0.8 = ÷1.25

    # 3. ERS: 240kW输出, 4MJ回收, 6MJ部署
    c, cc = _apply_mguk_params(c, [
        ('MaxDeployPower', '126.3e3', '240e3'),
        ('HarvestLimitMGUK', '2.0e6', '4.0e6'),
        ('DeployLimitMGUK', '4.0e6', '6.0e6'),
    ]); ch += cc
    # ERS 档位适配 240kW
    c, cc = _replace_ers_modes(c, BP_ERS_MODES); ch += cc

    # 4. 空力: 下压力+20%
    for w in ['FrontWing','RearWing']:
        for coeff in ['CoL0','CoL1']:
            c, n = re.subn(rf'(<{w}{coeff} value=")([\d.]+)(" />)',
                           lambda m: f'{m.group(1)}{float(m.group(2))*1.2}{m.group(3)}', c)
            if n: ch.append(f'{w}{coeff}x1.2')

    # 5. 减阻: BodyDragCoeffMin/Max ×0.9
    c, cc = _body_drag_both(c, 0.9); ch += cc

    # 6. 车重: chassis ×0.9 (约 798→718kg)
    c, cc = _chassis_mass(c, factor=0.9); ch += cc

    # 7. DRS效果增强: 角度×1.5
    c, n = re.subn(r'(<DRSRotationAngleRadians value=")([\d.]+)(" />)',
                   lambda m: f'{m.group(1)}{float(m.group(2))*1.5:.3f}{m.group(3)}', c)
    if n: ch.append('DRSanglex1.5')

    # 8. 轮胎抓地力×1.1
    c, cc = _boost_all_tyre_grip(c, 1.1); ch += cc

    # 9. 齿比缩短: ×0.92
    c, cc = _scale_gears(c, 0.92); ch += cc

    return c, ch

# ── Mod 配置 ──────────────────────────────────────────────────

MOD_CONFIGS = {
    'better_tc_abs': {'name':'Better TC&ABS','out_dir':'Better TC&ABS',
        'process_fn':process_better_tc_abs,'dual_output':True,
        'process_fn_power':_apply_atc,'process_fn_tcabs':process_better_tc_abs,
        'needs_erp_from':FRESH_BASE},
    'better_performance': {'name':'Better Performance','out_dir':'Better Performance',
        'process_fn':process_better_performance,'dual_output':True,
        'process_fn_power':process_better_performance,'process_fn_tcabs':process_better_tc_abs,
        'needs_erp_from':FRESH_BASE},
    'booster': {'name':'Booster','out_dir':'Booster',
        'process_fn':process_booster,'dual_output':True,
        'process_fn_power':process_booster_power,'process_fn_tcabs':process_better_tc_abs,
        'needs_erp_from':GAME_ERP},
    'spec2026': {'name':'2026 Spec','out_dir':'2026',
        'process_fn':process_spec2026,'dual_output':True,
        'process_fn_power':process_spec2026,'process_fn_tcabs':process_spec2026_tcabs,
        'needs_erp_from':FRESH_BASE},
}

# ── ERP 注入 ──────────────────────────────────────────────────

def inject_erp(erp_src, xml_path, out_erp):
    if not os.path.exists(PS_INJECT): print(f"    [错误] 未找到注入脚本: {PS_INJECT}"); return False
    for p in [erp_src, xml_path]:
        if not os.path.exists(p): print(f"    [错误] 文件不存在: {p}"); return False
    pwsh = shutil.which('pwsh') or shutil.which('pwsh.exe') or 'pwsh'
    r = subprocess.run([pwsh,'-ExecutionPolicy','Bypass','-NoProfile','-File',PS_INJECT,
        '-ErpPath',erp_src,'-XmlPath',xml_path,'-OutputPath',out_erp],
        capture_output=True, text=True, timeout=120)
    for l in r.stdout.split('\n'):
        if l.strip() and ('[OK]' in l or 'Error' in l): print(f"    {l.strip()}")
    if r.returncode != 0: print(f"    [错误] ERP注入失败 ({r.returncode})"); return False
    return True

# ── 打包 ──────────────────────────────────────────────────────

def _archive(out_name):
    mp = os.path.join(OUT_ROOT, out_name)
    if not os.path.isdir(mp): return
    zp = os.path.join(OUT_ROOT, out_name + '.zip')
    if os.path.exists(zp): os.remove(zp)
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(mp):
            for fn in files:
                ap = os.path.join(root, fn)
                zf.write(ap, os.path.relpath(ap, os.path.dirname(mp)))
    print(f"    [打包] {zp} ({os.path.getsize(zp)/1e6:.1f}MB)")
    dst = os.path.join(BASE_DIR, out_name)
    if os.path.exists(dst): shutil.rmtree(dst)
    shutil.move(mp, dst)
    print(f"    [移动] {out_name} → {BASE_DIR}")

def _copy_shared(to):
    for f in ['common.erp','common_fom.erp']:
        s = os.path.join(GAME_ERP, f)
        if os.path.exists(s): shutil.copy2(s, os.path.join(to, f))
    fc = os.path.join(GAME_ERP, 'fom_car')
    fd = os.path.join(to, 'fom_car')
    if os.path.exists(fc) and not os.path.exists(fd): shutil.copytree(fc, fd)

# ── 构建函数 ──────────────────────────────────────────────────

def _build_dual_single_pass(mod_name, config, player_team):
    pfn, tfn = config['process_fn_power'], config['process_fn_tcabs']
    pd, td = config['out_dir'], config['out_dir']+'+TCABS'
    es = config['needs_erp_from']
    teams = sorted(d for d in os.listdir(SOURCE_DIR) if os.path.isdir(os.path.join(SOURCE_DIR, d)))
    po = os.path.join(OUT_ROOT, pd, 'F1 25','2025_asset_groups','f1_2025_vehicle_package','teams')
    to = os.path.join(OUT_ROOT, td, 'F1 25','2025_asset_groups','f1_2025_vehicle_package','teams')
    print(f"\n{'='*70}\n  构建: {mod_name} → {pd} + {td}\n{'='*70}")
    ps, ts = {}, {}; p_ok=p_fail=t_ok=t_fail=pr=0
    for team in teams:
        xmls = glob.glob(os.path.join(SOURCE_DIR, team, 'wep', '*.vtf.xml'))
        if not xmls: continue
        xp = xmls[0]
        with open(xp, encoding='utf-8') as f: c = f.read()
        pc, pch = pfn(c); tc, tch = tfn(pc)
        ppo = os.path.join(po, team, 'wep'); os.makedirs(ppo, exist_ok=True)
        tpo = os.path.join(to, team, 'wep'); os.makedirs(tpo, exist_ok=True)
        with open(os.path.join(ppo, os.path.basename(xp)), 'w', encoding='utf-8') as f: f.write(pc)
        with open(os.path.join(tpo, os.path.basename(xp)), 'w', encoding='utf-8') as f: f.write(tc)
        is_pl = (player_team and team == player_team) or (not player_team)
        for ef in glob.glob(os.path.join(es, team, 'wep', '*.erp')):
            bn = os.path.basename(ef)
            if is_pl:
                if inject_erp(ef, os.path.join(ppo, os.path.basename(xp)), os.path.join(ppo, bn)): p_ok += 1
                else: p_fail += 1; shutil.copy2(ef, os.path.join(ppo, bn))
            else: shutil.copy2(ef, os.path.join(ppo, bn))
            if is_pl:
                if inject_erp(ef, os.path.join(tpo, os.path.basename(xp)), os.path.join(tpo, bn)): t_ok += 1
                else: t_fail += 1; shutil.copy2(ef, os.path.join(tpo, bn))
            else: shutil.copy2(os.path.join(ppo, bn), os.path.join(tpo, bn))
        pr += 1; ps[team]=pch; ts[team]=tch
        pm = " [注入]" if is_pl else ""
        print(f"  [P] {team}{pm}: {len(pch)}项\n  [T] {team}{pm}: {len(tch)}项")
    _copy_shared(po); _copy_shared(to)
    print(f"\n  处理: {pr}车队\n  [P] ERP: {p_ok}成功/{p_fail}失败\n  [T] ERP: {t_ok}成功/{t_fail}失败")
    for stats, label in [(ps, pd), (ts, td)]:
        ac = [i for sl in stats.values() for i in sl]
        if ac:
            print(f"\n  {label} Top15:")
            for i, c in Counter(ac).most_common(15): print(f"    {i}: {c}")
    _archive(pd); _archive(td)

def _build_tcabs_from_existing(mod_name, config, src_dir, player_team):
    tfn, td = config['process_fn_tcabs'], config['out_dir']+'+TCABS'
    es = config['needs_erp_from']
    if not os.path.isabs(src_dir): src_dir = os.path.join(OUT_ROOT, src_dir)
    print(f"\n{'='*70}\n  衍生+TCABS: {os.path.basename(src_dir)} → {td}\n{'='*70}")
    st = os.path.join(src_dir, 'F1 25','2025_asset_groups','f1_2025_vehicle_package','teams')
    if not os.path.isdir(st): print("  [错误] 源 teams 不存在"); return
    tfd = os.path.join(OUT_ROOT, td)
    tto = os.path.join(tfd, 'F1 25','2025_asset_groups','f1_2025_vehicle_package','teams')
    if os.path.exists(tfd): shutil.rmtree(tfd)
    os.makedirs(os.path.dirname(tto), exist_ok=True); shutil.copytree(st, tto)
    teams = sorted(d for d in os.listdir(tto) if os.path.isdir(os.path.join(tto,d)) and d != 'fom_car')
    mod = erp_ok = erp_fail = 0
    for team in teams:
        tw = os.path.join(tto, team, 'wep')
        if not os.path.isdir(tw): continue
        xmls = glob.glob(os.path.join(tw, '*.vtf.xml'))
        if not xmls: continue
        xp = xmls[0]
        with open(xp, encoding='utf-8') as f: c = f.read()
        nc, ch = tfn(c)
        if not ch: continue
        with open(xp, 'w', encoding='utf-8') as f: f.write(nc)
        is_pl = (player_team and team == player_team) or (not player_team)
        if is_pl:
            sw = os.path.join(es, team, 'wep')
            efs = glob.glob(os.path.join(sw, '*.erp')) if os.path.isdir(sw) else glob.glob(os.path.join(tw, '*.erp'))
            for ef in efs:
                ok = inject_erp(ef, xp, os.path.join(tw, os.path.basename(ef)))
                if ok: erp_ok += 1
                else: erp_fail += 1
        mod += 1
        print(f"  {team}: {len(ch)}项")
    _copy_shared(tto)
    print(f"\n  完成: {mod}车队, ERP {erp_ok}成功/{erp_fail}失败")
    _archive(td)

def _build_single(mod_name, out_name, fn, es, player_team):
    teams = sorted(d for d in os.listdir(SOURCE_DIR) if os.path.isdir(os.path.join(SOURCE_DIR, d)))
    o = os.path.join(OUT_ROOT, out_name, 'F1 25','2025_asset_groups','f1_2025_vehicle_package','teams')
    print(f"\n{'='*70}\n  构建: {mod_name} → {out_name}\n{'='*70}")
    ac, pr, ok_, fail_ = {}, 0, 0, 0
    for team in teams:
        xmls = glob.glob(os.path.join(SOURCE_DIR, team, 'wep', '*.vtf.xml'))
        if not xmls: continue
        xp = xmls[0]
        to = os.path.join(o, team, 'wep'); os.makedirs(to, exist_ok=True)
        with open(xp, encoding='utf-8') as f: c = f.read()
        nc, ch = fn(c)
        with open(os.path.join(to, os.path.basename(xp)), 'w', encoding='utf-8') as f: f.write(nc)
        is_pl = (player_team and team == player_team) or (not player_team)
        for ef in glob.glob(os.path.join(es, team, 'wep', '*.erp')):
            bn = os.path.basename(ef)
            if is_pl:
                if inject_erp(ef, os.path.join(to, os.path.basename(xp)), os.path.join(to, bn)): ok_ += 1
                else: fail_ += 1; shutil.copy2(ef, os.path.join(to, bn))
            else: shutil.copy2(ef, os.path.join(to, bn))
        pr += 1; ac[team] = ch
        print(f"  {team}: {len(ch)}项")
    _copy_shared(o)
    print(f"\n  处理: {pr}车队, ERP {ok_}成功/{fail_}失败")
    ac2 = [i for sl in ac.values() for i in sl]
    if ac2:
        print("\n  Top20:")
        for i, c in Counter(ac2).most_common(20): print(f"    {i}: {c}")
    _archive(out_name)

def build_mod(key, player_team=None, tcabs_from_existing=None):
    if key not in MOD_CONFIGS: print(f"未知mod: {key}"); return
    cfg = MOD_CONFIGS[key]
    if tcabs_from_existing:
        if not cfg.get('dual_output'): print(f"  {key} 不支持双输出"); return
        return _build_tcabs_from_existing(cfg['name'], cfg, tcabs_from_existing, player_team)
    if cfg.get('dual_output'):
        return _build_dual_single_pass(cfg['name'], cfg, player_team)
    _build_single(cfg['name'], cfg['out_dir'], cfg['process_fn'], cfg['needs_erp_from'], player_team)

def main():
    global SOURCE_DIR
    if len(sys.argv) < 2: print(__doc__); return
    mode = sys.argv[1].lower()
    pt = sys.argv[sys.argv.index('--player-team')+1].lower() if '--player-team' in sys.argv else None
    if '--source' in sys.argv:
        i = sys.argv.index('--source')
        if i+1 < len(sys.argv):
            s = os.path.abspath(sys.argv[i+1])
            if os.path.isdir(s): SOURCE_DIR = s; print(f"[源目录] {SOURCE_DIR}")
    tfe = sys.argv[sys.argv.index('--tcabs-from-existing')+1] if '--tcabs-from-existing' in sys.argv else None
    if mode == 'all':
        for k in MOD_CONFIGS: build_mod(k, pt)
    elif mode in MOD_CONFIGS:
        build_mod(mode, pt, tcabs_from_existing=tfe)
    else:
        print(f"未知模式: {mode}\n可用: {', '.join(MOD_CONFIGS)}")

if __name__ == '__main__':
    main()
