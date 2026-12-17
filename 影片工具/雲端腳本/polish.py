# -*- coding: utf-8 -*-
"""介紹影片：正式片的近景補強。算圖時才加上去，不改原本的 .blend（render.py 加 --polish 才會用到）。
全部是「示意」，尺寸和樣子都是假設，不是照實物建：
1. trees    樹從單一六角錐改成三層疊起來的針葉樹（每層下緣深色、尖端帶雪）。
2. snow     雪面加細起伏（只改打光的凹凸，不動地形高度）；離鏡頭越遠越淡，遠景才不會閃。
3. windows  建築牆面加一排排深色窗（從屋頂往下排）。
4. ribbon   近看時滑道色帶的顏色調淡（S7 跟拍那一段色帶太搶眼）。
"""
import bpy, math
import numpy as np

# 每一層：(底在樹高的幾成, 半徑是原本的幾成, 尖端在樹高的幾成)。深雪會埋住最下面的枝，所以最下層直接從雪面長出來。
TIERS = [(0.00, 1.00, 0.52), (0.28, 0.78, 0.78), (0.56, 0.54, 1.00)]
SIDES = 6
SNOW_TIP = (0.74, 0.80, 0.86)          # 每層尖端的雪色（原本是 0.50, 0.57, 0.63，近看太灰）
WIN = dict(row=3.4, top=1.0, row_fill=0.42, col=2.6, col_fill=0.58)     # 窗：層高、離屋頂、窗高比例、柱距、窗寬比例（m）
GLASS = (0.07, 0.10, 0.15)


def trees():
    ob = bpy.data.objects.get('樹')
    if ob is None or ob.data.name.startswith('樹_三層'):
        return 0
    me = ob.data; per = SIDES + 1; nv = len(me.vertices); nt = nv // per
    assert nv % per == 0, '樹的頂點數不是 %d 的倍數' % per
    co = np.empty(nv * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(nt, per, 3).astype(np.float64)
    col = np.empty(nv * 4, np.float32); me.color_attributes['Col'].data.foreach_get('color', col); col = col.reshape(nt, per, 4)
    apex = co[:, SIDES]; z0 = co[:, 0, 2]; h = apex[:, 2] - z0
    dx = co[:, :SIDES, 0] - apex[:, None, 0]; dy = co[:, :SIDES, 1] - apex[:, None, 1]
    rng = np.random.default_rng(11); K = len(TIERS)
    V = np.empty((nt, K, per, 3)); C = np.empty((nt, K, per, 4), np.float32)
    for k, (a, rk, c) in enumerate(TIERS):
        ang = k * math.pi / SIDES; ca, sa = math.cos(ang), math.sin(ang)
        jit = rk * rng.uniform(0.90, 1.10, nt)[:, None]
        V[:, k, :SIDES, 0] = apex[:, None, 0] + (dx * ca - dy * sa) * jit
        V[:, k, :SIDES, 1] = apex[:, None, 1] + (dx * sa + dy * ca) * jit
        V[:, k, :SIDES, 2] = (z0 + h * a)[:, None]
        V[:, k, SIDES, 0] = apex[:, 0]; V[:, k, SIDES, 1] = apex[:, 1]; V[:, k, SIDES, 2] = z0 + h * c
        C[:, k] = col
        C[:, k, SIDES, :3] = np.array(SNOW_TIP, np.float32) * (0.80 + 0.10 * k)      # 越上層雪越白
    n2 = nt * K * per; nf = nt * K * SIDES
    base = (np.arange(nt * K) * per)[:, None]; j = np.arange(SIDES)[None, :]
    F = np.stack([base + j, base + (j + 1) % SIDES, base + SIDES + 0 * j], axis=2).reshape(-1)
    me2 = bpy.data.meshes.new('樹_三層')
    me2.vertices.add(n2); me2.loops.add(nf * 3); me2.polygons.add(nf)
    me2.vertices.foreach_set('co', V.reshape(-1).astype(np.float32))
    me2.loops.foreach_set('vertex_index', F.astype(np.int32))
    me2.polygons.foreach_set('loop_start', (np.arange(nf) * 3).astype(np.int32))
    try:
        me2.polygons.foreach_set('loop_total', np.full(nf, 3, np.int32))
    except Exception:
        pass                                    # 新版 Blender 這一欄是唯讀，由 loop_start 推出來
    me2.update(calc_edges=True)
    ca = me2.color_attributes.new(name='Col', type='FLOAT_COLOR', domain='POINT')
    ca.data.foreach_set('color', C.reshape(-1))
    for m in me.materials:
        me2.materials.append(m)
    assert len(me2.polygons) == nf and len(me2.polygons[nf - 1].vertices) == 3, '樹的面沒建對'
    ob.data = me2
    return nt


def snow(strength=0.6):
    m = bpy.data.materials.get('地形_冬季')
    if m is None or m.node_tree.nodes.get('片_雪面'):
        return False
    nt = m.node_tree; N = nt.nodes; L = nt.links
    bsdf = N['Principled BSDF']
    geo = N.new('ShaderNodeNewGeometry')
    big = N.new('ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 0.030; big.inputs['Detail'].default_value = 3.0
    fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 0.22; fine.inputs['Detail'].default_value = 2.0
    L.new(geo.outputs['Position'], big.inputs['Vector']); L.new(geo.outputs['Position'], fine.inputs['Vector'])
    mixh = N.new('ShaderNodeMath'); mixh.operation = 'MULTIPLY_ADD'          # 大起伏 + 0.12 × 細起伏
    L.new(fine.outputs[0], mixh.inputs[0]); mixh.inputs[1].default_value = 0.12; L.new(big.outputs[0], mixh.inputs[2])
    cam = N.new('ShaderNodeCameraData')
    fade = N.new('ShaderNodeMapRange'); fade.name = '片_雪面'
    fade.inputs['From Min'].default_value = 120.0; fade.inputs['From Max'].default_value = 1200.0
    fade.inputs['To Min'].default_value = strength; fade.inputs['To Max'].default_value = strength * 0.12
    L.new(cam.outputs['View Distance'], fade.inputs['Value'])
    bump = N.new('ShaderNodeBump'); bump.inputs['Distance'].default_value = 6.0
    L.new(fade.outputs['Result'], bump.inputs['Strength']); L.new(mixh.outputs[0], bump.inputs['Height'])
    L.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return True


def _math(N, L, op, a, b=None, c=None):
    n = N.new('ShaderNodeMath'); n.operation = op
    for i, v in enumerate((a, b, c)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            L.new(v, n.inputs[i])
    return n.outputs[0]


def windows():
    base = bpy.data.materials.get('建築牆'); coll = bpy.data.collections.get('建築'); done = 0
    if base is None or coll is None:
        return 0
    for ob in coll.objects:
        if ob.type != 'MESH' or '建築牆' not in [m.name for m in ob.data.materials if m]:
            continue
        ztop = max((ob.matrix_world @ v.co).z for v in ob.data.vertices)
        m = base.copy(); m.name = '片_牆_' + ob.name
        N = m.node_tree.nodes; L = m.node_tree.links; bsdf = N['Principled BSDF']
        wall = tuple(bsdf.inputs['Base Color'].default_value)
        geo = N.new('ShaderNodeNewGeometry')
        sp = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Position'], sp.inputs[0])
        sn = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['True Normal'], sn.inputs[0])
        # 沿著牆面走的水平座標 t = P·(−Ny, Nx)
        t = _math(N, L, 'SUBTRACT', _math(N, L, 'MULTIPLY', sp.outputs['Y'], sn.outputs['X']),
                  _math(N, L, 'MULTIPLY', sp.outputs['X'], sn.outputs['Y']))
        fc = _math(N, L, 'FRACT', _math(N, L, 'DIVIDE', t, WIN['col']))
        colm = _math(N, L, 'LESS_THAN', _math(N, L, 'ABSOLUTE', _math(N, L, 'SUBTRACT', fc, 0.5)), WIN['col_fill'] / 2)
        zrel = _math(N, L, 'SUBTRACT', ztop - WIN['top'], sp.outputs['Z'])          # 從屋頂往下量
        fr = _math(N, L, 'FRACT', _math(N, L, 'DIVIDE', zrel, WIN['row']))
        rowm = _math(N, L, 'MULTIPLY', _math(N, L, 'LESS_THAN', fr, WIN['row_fill']), _math(N, L, 'GREATER_THAN', zrel, 0.0))
        vert = _math(N, L, 'LESS_THAN', _math(N, L, 'ABSOLUTE', sn.outputs['Z']), 0.5)   # 只有直立的牆面才有窗
        mask = _math(N, L, 'MULTIPLY', _math(N, L, 'MULTIPLY', colm, rowm), vert)
        mix = N.new('ShaderNodeMix'); mix.data_type = 'RGBA'
        mix.inputs['A'].default_value = wall; mix.inputs['B'].default_value = (*GLASS, 1.0)
        L.new(mask, mix.inputs['Factor']); L.new(mix.outputs['Result'], bsdf.inputs['Base Color'])
        ro = N.new('ShaderNodeMapRange'); ro.inputs['To Min'].default_value = bsdf.inputs['Roughness'].default_value
        ro.inputs['To Max'].default_value = 0.22; L.new(mask, ro.inputs['Value']); L.new(ro.outputs['Result'], bsdf.inputs['Roughness'])
        for i, s in enumerate(ob.data.materials):
            if s and s.name == '建築牆':
                ob.data.materials[i] = m
        done += 1
    return done


def ribbon(keep):
    """近看時把滑道色帶的顏色往雪白調淡（keep＝保留幾成原色）。仍然不透明：
    試過半透明，EEVEE 會跳「Shadow buffer full」、影子缺塊又變慢，所以不用。S2、S3 有自己的淡入淡出，不套這個。"""
    n = 0; white = (0.86, 0.90, 0.95)
    for mn in ('滑道_初級', '滑道_中級', '滑道_上級'):
        m = bpy.data.materials.get(mn)
        if m is None or m.get('片_調淡'):
            continue
        bsdf = m.node_tree.nodes['Principled BSDF']
        for key in ('Base Color', 'Emission Color', 'Emission'):
            inp = bsdf.inputs.get(key)
            if inp is None or inp.is_linked or not hasattr(inp.default_value, '__len__'):
                continue
            c = tuple(inp.default_value)
            inp.default_value = tuple(c[i] * keep + white[i] * (1 - keep) for i in range(3)) + (1.0,)
        es = bsdf.inputs.get('Emission Strength')
        if es is not None:
            es.default_value = es.default_value * keep * 0.5
        m['片_調淡'] = keep; n += 1
    return n


RIBBON_KEEP = {'S7': 0.55}


def apply(shot_key, what=('trees', 'snow', 'windows', 'ribbon'), ribbon_keep=None):
    """ribbon_keep：這一段的色帶保留幾成原色（shots.py 給的；沒給就照 RIBBON_KEEP 的老規矩）。"""
    rep = {}
    if 'trees' in what:
        rep['trees'] = trees()
    if 'snow' in what:
        rep['snow'] = snow()
    if 'windows' in what:
        rep['windows'] = windows()
    keep = ribbon_keep if ribbon_keep is not None else RIBBON_KEEP.get(shot_key)
    if 'ribbon' in what and keep is not None:
        rep['ribbon'] = ribbon(keep)
    print('POLISH', shot_key, rep, flush=True)
    return rep
