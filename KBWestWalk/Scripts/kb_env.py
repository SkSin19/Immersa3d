"""Surroundings support for kb_build_level.py: facade + foliage materials, vegetation import, instancing.

Inputs (pipeline/out): env.glb is imported by the level script like the other parts; this module adds
  veg/*.glb + veg/*.png   (pipeline/tree_build.py)  -> /Game/KB/Geo/Veg, /Game/KB/Textures
  env_scatter.json        (pipeline/env_build.py)   -> one AKBTreeField (HISM) per mesh and shadow band
"""
import json, math, os
import unreal
import kb_materials

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
MP = unreal.MaterialProperty
MAT_ROOT = "/Game/KB/Materials"
MI_ROOT = "/Game/KB/Materials/Instances"
TEX_ROOT = "/Game/KB/Textures"
VEG = "/Game/KB/Geo/Veg"
FOCUS = (66.0, 74.0)          # model metres
SHADOW_R = 260.0
# leaf albedo boost: the generated leaf colours are physically dark (~0.05-0.1); under 75k-lux sun with
# canopy self-shadowing they read black-grey, so lift them to a healthy sunlit green
LEAF_TINTS = {"MI_ENV_Leaves": (0.95, 0.9, 0.7), "MI_ENV_LeavesDark": (0.75, 0.8, 0.62), "MI_ENV_Frond": (0.95, 0.92, 0.72)}              # trees nearer than this cast shadows; the far ones do not (cheap)


def log(msg):
    unreal.log(f"KB: env {msg}")


def _new_material(name):
    path = f"{MAT_ROOT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    return kb_materials.flag_usage(AT.create_asset(name, MAT_ROOT, unreal.Material, unreal.MaterialFactoryNew()))


def _expr(m, cls, x, y, **props):
    e = MEL.create_material_expression(m, cls, x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def _param(m, cls, name, x, y, value=None):
    e = MEL.create_material_expression(m, cls, x, y)
    e.set_editor_property("parameter_name", name)
    if value is not None:
        e.set_editor_property("default_value", value)
    return e


def _op(m, cls, a, b, x, y, ain="A", bin_="B", aout="", bout=""):
    e = MEL.create_material_expression(m, cls, x, y)
    MEL.connect_material_expressions(a, aout, e, ain)
    MEL.connect_material_expressions(b, bout, e, bin_)
    return e


def _lerp(m, a, b, alpha, x, y, aout="", bout="", alphaout=""):
    e = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, x, y)
    MEL.connect_material_expressions(a, aout, e, "A")
    MEL.connect_material_expressions(b, bout, e, "B")
    MEL.connect_material_expressions(alpha, alphaout, e, "Alpha")
    return e


def _mask(m, src, ch, x, y, out=""):
    e = MEL.create_material_expression(m, unreal.MaterialExpressionComponentMask, x, y)
    for c in "rgba":
        e.set_editor_property(c, c == ch)
    MEL.connect_material_expressions(src, out, e, "")
    return e


def _const(m, v, x, y):
    return _expr(m, unreal.MaterialExpressionConstant, x, y, r=float(v))


def _c3(m, rgb, x, y):
    return _expr(m, unreal.MaterialExpressionConstant3Vector, x, y, constant=unreal.LinearColor(*rgb, 1))


# ---------------------------------------------------------------- facade
FACADE_HLSL = """
float3 n = abs(N);
float roof = n.z > 0.7 ? 1.0 : 0.0;
float2 uv = (n.x >= n.y) ? P.yz : P.xz;
uv.x += VA * 977.0;
float2 t = uv / float2(BW, FH);
float2 f = frac(t);
float2 id = floor(t);
float2 w = max(fwidth(t), 0.0001);
float x0 = (1.0 - WX) * 0.5, x1 = (1.0 + WX) * 0.5, y0 = 0.32, y1 = 0.32 + WY;
float wx = smoothstep(x0 - w.x, x0 + w.x, f.x) * (1.0 - smoothstep(x1 - w.x, x1 + w.x, f.x));
float wy = smoothstep(y0 - w.y, y0 + w.y, f.y) * (1.0 - smoothstep(y1 - w.y, y1 + w.y, f.y));
float win = wx * wy;
float band = 1.0 - smoothstep(0.07 - w.y, 0.07 + w.y, f.y);
// far away the grid is smaller than a pixel: blend to its average so it never shimmers (no moire)
float fade = saturate(max(w.x, w.y) * 3.0 - 0.3);
win = lerp(win, WX * WY, fade) * (1.0 - roof);
band = lerp(band, 0.07, fade) * (1.0 - roof);
float r = frac(sin(dot(id + VA * 37.0, float2(12.9898, 78.233))) * 43758.5453);
return float4(win, r, roof, band);
"""


def build_facade():
    m = _new_material("M_KB_Facade")
    ce = _expr(m, unreal.MaterialExpressionCustom, -1200, 0, code=FACADE_HLSL,
               output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4, description="KBFacade")
    ins = []
    for nm in ("P", "N", "VA", "BW", "FH", "WX", "WY"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        ins.append(ci)
    ce.set_editor_property("inputs", ins)
    MEL.connect_material_expressions(_expr(m, unreal.MaterialExpressionWorldPosition, -1500, -100), "", ce, "P")
    MEL.connect_material_expressions(_expr(m, unreal.MaterialExpressionVertexNormalWS, -1500, -30), "", ce, "N")
    vc = _expr(m, unreal.MaterialExpressionVertexColor, -1500, 40)
    MEL.connect_material_expressions(vc, "A", ce, "VA")   # per-building random (vertex alpha)
    for i, (nm, v) in enumerate((("BayW", 320.0), ("FloorH", 300.0), ("WinW", 0.42), ("WinH", 0.48))):
        p = _param(m, unreal.MaterialExpressionScalarParameter, nm, -1500, 120 + i * 70, v)
        MEL.connect_material_expressions(p, "", ce, ("BW", "FH", "WX", "WY")[i])
    win = _mask(m, ce, "r", -950, -100)
    rnd = _mask(m, ce, "g", -950, 0)
    roof = _mask(m, ce, "b", -950, 100)
    band = _mask(m, ce, "a", -950, 200)

    # wall: per-building vertex tint x plaster texture
    wat = unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture")
    to = _param(m, unreal.MaterialExpressionTextureObjectParameter, "WallTex", -1500, -400)
    to.set_editor_property("texture", unreal.load_asset(f"{TEX_ROOT}/plastered_wall_diff"))
    to.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    call = _expr(m, unreal.MaterialExpressionMaterialFunctionCall, -1250, -400, material_function=wat)
    MEL.connect_material_expressions(to, "", call, "TextureObject")
    MEL.connect_material_expressions(_param(m, unreal.MaterialExpressionScalarParameter, "WallTile", -1500, -300, 400.0), "", call, "TextureSize")
    vrgb = _mask(m, vc, "r", -1250, -250)   # vertex colour RGB = per-building wall tint
    vrgb.set_editor_property("g", True)
    vrgb.set_editor_property("b", True)
    wall = _op(m, unreal.MaterialExpressionMultiply, call, vrgb, -1000, -350, aout="XYZ Texture")
    wall = _op(m, unreal.MaterialExpressionMultiply, wall, _const(m, 1.25, -1000, -250), -850, -350)
    roofc = _c3(m, (0.32, 0.32, 0.31), -850, -250)
    wall = _lerp(m, wall, roofc, roof, -700, -350)
    # slab band per floor: slightly darker
    dark = _op(m, unreal.MaterialExpressionMultiply, wall, _const(m, 0.72, -700, -250), -550, -300)
    wall = _lerp(m, wall, dark, band, -420, -350)
    # glass: dark, slightly blue, random per pane (curtains / blinds)
    g0 = _c3(m, (0.018, 0.024, 0.032), -700, -150)
    g1 = _c3(m, (0.07, 0.075, 0.08), -700, -80)
    glass = _lerp(m, g0, g1, rnd, -550, -120)
    base = _lerp(m, wall, glass, win, -250, -250)
    rough = _lerp(m, _const(m, 0.85, -420, 50), _const(m, 0.07, -420, 110), win, -250, 60)
    spec = _lerp(m, _const(m, 0.4, -420, 170), _const(m, 1.0, -420, 230), win, -250, 180)
    MEL.connect_material_property(base, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(spec, "", MP.MP_SPECULAR)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("built M_KB_Facade")


def apply_facade(mi, bay, floor_h, win_w, win_h):
    MEL.set_material_instance_scalar_parameter_value(mi, "BayW", float(bay))
    MEL.set_material_instance_scalar_parameter_value(mi, "FloorH", float(floor_h))
    MEL.set_material_instance_scalar_parameter_value(mi, "WinW", float(win_w))
    MEL.set_material_instance_scalar_parameter_value(mi, "WinH", float(win_h))


# ---------------------------------------------------------------- foliage
def build_foliage():
    m = _new_material("M_KB_Foliage")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    # one-sided: the cards carry real back faces with the same outward canopy normals (tree_build.py).
    # A two-sided material flips the normal on the back of each card, which turned half the leaves inward
    m.set_editor_property("two_sided", False)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    m.set_editor_property("opacity_mask_clip_value", 0.4)
    tex = _param(m, unreal.MaterialExpressionTextureSampleParameter2D, "LeafTex", -900, 0)
    tex.set_editor_property("texture", unreal.load_asset(f"{TEX_ROOT}/leaf_atlas"))
    tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    tint = _param(m, unreal.MaterialExpressionVectorParameter, "Tint", -900, -200, unreal.LinearColor(1, 1, 1, 1))
    pir = _expr(m, unreal.MaterialExpressionPerInstanceRandom, -900, 250)
    var = _lerp(m, _const(m, 0.78, -700, 200), _const(m, 1.15, -700, 260), pir, -550, 220)
    base = _op(m, unreal.MaterialExpressionMultiply, tex, tint, -600, -100)   # first output (unnamed) = RGB
    base = _op(m, unreal.MaterialExpressionMultiply, base, var, -400, -50)
    sss = _op(m, unreal.MaterialExpressionMultiply, base, _c3(m, (0.55, 0.7, 0.25), -400, 80), -250, 80)
    MEL.connect_material_property(base, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(tex, "A", MP.MP_OPACITY_MASK)
    MEL.connect_material_property(sss, "", MP.MP_SUBSURFACE_COLOR)
    MEL.connect_material_property(_const(m, 0.7, -250, 180), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(_const(m, 0.3, -250, 240), "", MP.MP_SPECULAR)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("built M_KB_Foliage")


CARPAINT_HLSL = """
// realistic Indian street mix: mostly white / silver / grey, some black, a few colours
float r = R;
if (r < 0.34) return float3(0.80, 0.80, 0.79);
if (r < 0.56) return float3(0.42, 0.43, 0.44);
if (r < 0.70) return float3(0.12, 0.12, 0.125);
if (r < 0.82) return float3(0.015, 0.015, 0.017);
if (r < 0.89) return float3(0.40, 0.02, 0.02);
if (r < 0.95) return float3(0.02, 0.06, 0.22);
return float3(0.45, 0.36, 0.24);
"""


def build_carpaint():
    """Clear-coat car paint; colour picked per instance (PerInstanceRandom) from a street palette."""
    m = _new_material("M_KB_CarPaint")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
    ce = _expr(m, unreal.MaterialExpressionCustom, -600, 0, code=CARPAINT_HLSL,
               output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, description="KBCarPalette")
    ci = unreal.CustomInput()
    ci.set_editor_property("input_name", "R")
    ce.set_editor_property("inputs", [ci])
    MEL.connect_material_expressions(_expr(m, unreal.MaterialExpressionPerInstanceRandom, -850, 0), "", ce, "R")
    MEL.connect_material_property(ce, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_const(m, 0.35, -300, 100), "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(_const(m, 0.4, -300, 160), "", MP.MP_METALLIC)
    def _mp(*keys):   # enum spelling differs between engine versions (MP_CUSTOM_DATA0 / MP_CLEAR_COAT ...)
        names = [n for n in dir(MP) if n.startswith("MP_")]
        for k in keys:
            for n in names:
                if n.replace("_", "").upper() == k:
                    return getattr(MP, n)
        unreal.log_warning("KB: material property %s not found in %s" % (keys, names))
        return None
    cc, ccr = _mp("MPCUSTOMDATA0", "MPCLEARCOAT"), _mp("MPCUSTOMDATA1", "MPCLEARCOATROUGHNESS")
    if cc is not None:
        MEL.connect_material_property(_const(m, 1.0, -300, 220), "", cc)      # clear coat
    if ccr is not None:
        MEL.connect_material_property(_const(m, 0.05, -300, 280), "", ccr)    # clear coat roughness
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log("built M_KB_CarPaint")


def _mi(name, parent):
    path = f"{MI_ROOT}/{name}"
    mi = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset(
        name, MI_ROOT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, unreal.load_asset(f"{MAT_ROOT}/{parent}"))
    return mi


def _surface_mi(name, rgb, rough, metal):
    mi = _mi(name, "M_KB_Surface")
    MEL.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*rgb, 1))
    MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", float(rough))
    MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", float(metal))
    EAL.save_loaded_asset(mi)
    return mi


def _foliage_mi(name, tex, tint):
    mi = _mi(name, "M_KB_Foliage")
    MEL.set_material_instance_texture_parameter_value(mi, "LeafTex", unreal.load_asset(f"{TEX_ROOT}/{tex}"))
    MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(*tint, 1))
    EAL.save_loaded_asset(mi)
    return mi


# ---------------------------------------------------------------- vegetation assets
def import_veg(pipe_out):
    vdir = os.path.join(pipe_out, "veg")
    if not os.path.isdir(vdir):
        log("no veg folder (run pipeline/tree_build.py)")
        return {}
    # textures
    tasks = []
    for png in ("leaf_atlas", "palm_frond"):
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", os.path.join(vdir, f"{png}.png"))
        t.set_editor_property("destination_path", TEX_ROOT)
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", False)
        tasks.append(t)
    AT.import_asset_tasks(tasks)
    for png in ("leaf_atlas", "palm_frond"):
        tex = unreal.load_asset(f"{TEX_ROOT}/{png}")
        tex.set_editor_property("srgb", True)
        tex.set_editor_property("virtual_texture_streaming", False)
        # never stream: a full streaming pool left only the 32x32 mip resident -> grey square cards.
        # alpha coverage: distant mips keep the same leaf coverage instead of blurring into solid squares
        for prop, val in (("never_stream", True), ("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD),
                          ("do_scale_mips_for_alpha_coverage", True),
                          ("alpha_coverage_thresholds", unreal.Vector4(0, 0, 0, 0.4))):
            try:
                tex.set_editor_property(prop, val)
            except Exception as e:
                log(f"note: {prop}: {e}")
        EAL.save_loaded_asset(tex)
    build_foliage()
    # meshes
    meshes = {}
    for f in sorted(os.listdir(vdir)):
        if not f.endswith(".glb"):
            continue
        name = f[:-4]
        dest = f"{VEG}/{name}"
        if EAL.does_directory_exist(dest):
            EAL.delete_directory(dest)
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", os.path.join(vdir, f))
        t.set_editor_property("destination_path", dest)
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", True)
        AT.import_asset_tasks([t])
        sm = None
        for p in EAL.list_assets(dest, recursive=True, include_folder=False):
            a = unreal.load_asset(p)
            if isinstance(a, unreal.StaticMesh):
                sm = a
                break
        if sm is None:
            log(f"WARNING no static mesh from {f}")
            continue
        meshes[name] = sm
    # materials
    bark = _surface_mi("MI_ENV_Bark", (0.10, 0.08, 0.06), 0.95, 0.0)
    palm_bark = _surface_mi("MI_ENV_PalmBark", (0.30, 0.26, 0.21), 0.9, 0.0)
    metal = _surface_mi("MI_ENV_StreetLight", (0.16, 0.17, 0.18), 0.45, 0.7)
    leaf = _foliage_mi("MI_ENV_Leaves", "leaf_atlas", LEAF_TINTS["MI_ENV_Leaves"])
    leaf_dark = _foliage_mi("MI_ENV_LeavesDark", "leaf_atlas", LEAF_TINTS["MI_ENV_LeavesDark"])
    frond = _foliage_mi("MI_ENV_Frond", "palm_frond", LEAF_TINTS["MI_ENV_Frond"])
    build_carpaint()
    paint = _mi("MI_ENV_CarPaint", "M_KB_CarPaint")
    EAL.save_loaded_asset(paint)
    car_dark = _surface_mi("MI_ENV_CarDark", (0.015, 0.016, 0.02), 0.12, 0.0)
    mat_for = {"tree_round_leaves": leaf, "tree_column_leaves": leaf_dark, "tree_palm_leaves": frond,
               "shrub_leaves": leaf_dark, "hedge_leaves": leaf_dark, "tree_palm_trunk": palm_bark,
               "street_light": metal, "car_body": paint, "car_dark": car_dark}
    for name, sm in meshes.items():
        mi = mat_for.get(name, bark)
        for i in range(len(sm.static_materials)):
            sm.set_material(i, mi)
        ns = sm.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)        # small masked meshes: classic HISM path is cheaper
        sm.set_editor_property("nanite_settings", ns)
        try:   # keep the authored canopy normals (soft volumetric shading)
            ss = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
            ss.set_lod_build_settings(sm, 0, _build_settings(ss.get_lod_build_settings(sm, 0)))
        except Exception as e:
            log(f"note: build settings {name}: {e}")
        EAL.save_loaded_asset(sm)
    log(f"veg meshes: {sorted(meshes)}")
    return meshes


def _build_settings(bs):
    bs.set_editor_property("recompute_normals", False)
    bs.set_editor_property("recompute_tangents", True)
    return bs


# ---------------------------------------------------------------- instancing
def spawn_scatter(pipe_out, meshes):
    path = os.path.join(pipe_out, "env_scatter.json")
    if not os.path.exists(path) or not meshes:
        log("no scatter / meshes")
        return
    scatter = json.load(open(path))
    parts = {"tree_round": ("tree_round_leaves", "tree_round_trunk"),
             "tree_column": ("tree_column_leaves", "tree_column_trunk"),
             "tree_palm": ("tree_palm_leaves", "tree_palm_trunk"),
             "shrub": ("shrub_leaves",),
             "street_light": ("street_light",),
             "car": ("car_body", "car_dark"),
             "hedge": ("hedge_leaves",)}
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    total = 0
    for kind, items in scatter.items():
        bands = {"near": [], "far": []}
        for x, y, z, s, yaw in items:
            near = math.hypot(x - FOCUS[0], y - FOCUS[1]) < SHADOW_R
            # model metres Z-up -> UE cm (ue_map: sx=1, sy=-1); yaw flips with the mirrored Y axis
            tf = unreal.Transform(location=unreal.Vector(x * 100.0, -y * 100.0, z * 100.0),
                                  rotation=unreal.Rotator(pitch=0.0, yaw=-yaw, roll=0.0),
                                  scale=unreal.Vector(s, s, s))
            bands["near" if near else "far"].append(tf)
        for band, tfs in bands.items():
            if not tfs:
                continue
            for mesh_name in parts.get(kind, ()):
                sm = meshes.get(mesh_name)
                if sm is None:
                    continue
                a = eas.spawn_actor_from_class(unreal.KBTreeField, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
                a.set_actor_label(f"Veg_{mesh_name}_{band}")
                a.set_folder_path("KB/Env")
                cull = {"shrub": 30000.0, "hedge": 35000.0, "car": 45000.0}.get(kind, 90000.0 if band == "near" else 150000.0)
                a.set_instances(sm, tfs, cull, band == "near" and kind not in ("shrub", "hedge"))
                total += len(tfs)
    log(f"instances placed: {total}")


# ---------------------------------------------------------------- boutique support
def build_picture(pipe_out):
    """Import the generated art panels and build M_KB_Picture (UV image, satin finish)."""
    bdir = os.path.join(pipe_out, "boutique")
    tasks = []
    for f in sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []:
        if f.endswith(".png"):
            t = unreal.AssetImportTask()
            t.set_editor_property("filename", os.path.join(bdir, f))
            t.set_editor_property("destination_path", TEX_ROOT)
            t.set_editor_property("automated", True)
            t.set_editor_property("replace_existing", True)
            t.set_editor_property("save", True)
            tasks.append(t)
    if tasks:
        AT.import_asset_tasks(tasks)
    for t in tasks:
        name = os.path.splitext(os.path.basename(t.get_editor_property("filename")))[0]
        tex = unreal.load_asset(f"{TEX_ROOT}/{name}")
        if tex:
            tex.set_editor_property("never_stream", True)
            EAL.save_loaded_asset(tex)
    m = _new_material("M_KB_Picture")
    tp = _param(m, unreal.MaterialExpressionTextureSampleParameter2D, "Pic", -600, 0)
    first = next((os.path.splitext(os.path.basename(t.get_editor_property("filename")))[0] for t in tasks), None)
    if first:
        tp.set_editor_property("texture", unreal.load_asset(f"{TEX_ROOT}/{first}"))
    tp.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    MEL.connect_material_property(tp, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(_const(m, 0.55, -300, 120), "", MP.MP_ROUGHNESS)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    log(f"built M_KB_Picture ({len(tasks)} images)")


def apply_picture(mi, name):
    tex = unreal.load_asset(f"{TEX_ROOT}/{name}")
    if tex:
        MEL.set_material_instance_texture_parameter_value(mi, "Pic", tex)


def spawn_lights(pipe_out):
    """Warm interior point lights for the boutique (no shadows: cheap, and no flicker)."""
    path = os.path.join(pipe_out, "boutique_lights.json")
    if not os.path.exists(path):
        return
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for i, L in enumerate(json.load(open(path))):
        a = eas.spawn_actor_from_class(unreal.PointLight, unreal.Vector(L["x"] * 100, -L["y"] * 100, L["z"] * 100),
                                       unreal.Rotator(0, 0, 0))
        a.set_actor_label(f"BoutiqueLight_{i}")
        a.set_folder_path("KB/Boutique")
        c = a.get_component_by_class(unreal.PointLightComponent)
        c.set_editor_property("intensity_units", unreal.LightUnits.LUMENS)
        c.set_editor_property("intensity", float(L["lumens"]))
        c.set_editor_property("attenuation_radius", float(L["radius_cm"]))
        c.set_editor_property("use_temperature", True)
        c.set_editor_property("temperature", float(L["kelvin"]))
        c.set_editor_property("cast_shadows", False)
        c.set_editor_property("source_radius", 8.0)
    log("boutique lights placed")
