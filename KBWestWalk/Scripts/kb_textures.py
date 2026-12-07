"""Import the Poly Haven texture sets and build M_KB_Textured (run inside the UE editor).

M_KB_Textured: world-aligned (triplanar) diffuse * Tint, roughness * RoughScale, world-aligned normal.
Params: DiffTex, RoughTex, NormTex (texture objects), TileCm, Tint, RoughScale, NormalStrength, Metallic.
Also exposes TEXSETS and texset_for(material_name) for kb_build_level.py.
"""
import os
import unreal
import kb_materials

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.normpath(os.path.join(HERE, "..", "RawTextures"))
TEX_ROOT = "/Game/KB/Textures"
MAT_ROOT = "/Game/KB/Materials"
EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
MP = unreal.MaterialProperty

# texture set -> default tile size (cm) and tint
TEXSETS = {
    "concrete_wall_003": (300, (0.92, 0.91, 0.88)),
    "concrete_floor_02": (250, (1, 1, 1)),
    "marble_01": (160, (1, 1, 1)),
    "interior_tiles": (120, (1, 1, 1)),
    "concrete_tiles_02": (200, (0.95, 0.93, 0.9)),
    "asphalt_02": (400, (0.8, 0.8, 0.8)),
    "aerial_grass_rock": (600, (0.85, 1.0, 0.8)),
    "metal_plate": (120, (1, 1, 1)),
    "oak_veneer_01": (150, (1, 1, 1)),
    "plastered_wall": (250, (0.97, 0.96, 0.94)),
    "fabric_twill": (6, (1, 1, 1)),          # generated (pipeline/boutique_build.py): garment weave
}

# keyword rules: first match wins (lower-case material name)
RULES = [
    ("gf_corridorfloor", "marble_01"), ("gf_shopfloor", "concrete_floor_02"), ("gf_wall", "plastered_wall"), ("gf_column", "plastered_wall"),
    ("polished concrete", "concrete_floor_02"), ("polished_concrete", "concrete_floor_02"),
    ("tile_exterior", "concrete_tiles_02"), ("paving", "concrete_tiles_02"),
    ("tile", "interior_tiles"), ("marble", "marble_01"),
    ("asphalt", "asphalt_02"), ("road", "asphalt_02"),
    ("soil", "aerial_grass_rock"), ("grass", "aerial_grass_rock"), ("landscape", "aerial_grass_rock"),
    ("wood", "oak_veneer_01"), ("veneer", "oak_veneer_01"), ("plywood", "oak_veneer_01"),
    ("plaster", "plastered_wall"), ("stucco", "plastered_wall"), ("cinder", "plastered_wall"),
    ("concrete", "plastered_wall"),  # concrete_wall_003 reads as grimy/stained: not for a sales demo
]


def texset_for(name):
    n = name.lower()
    for key, ts in RULES:
        if key in n:
            return ts
    return None


def import_textures():
    EAL.make_directory(TEX_ROOT)
    tasks = []
    for ts in TEXSETS:
        d = os.path.join(RAW, ts)
        for short in ("diff", "rough", "nor"):
            f = os.path.join(d, f"{ts}_{short}.jpg")
            if not os.path.exists(f):
                continue
            if EAL.does_asset_exist(f"{TEX_ROOT}/{ts}_{short}"):
                continue
            t = unreal.AssetImportTask()
            t.set_editor_property("filename", f)
            t.set_editor_property("destination_path", TEX_ROOT)
            t.set_editor_property("automated", True)
            t.set_editor_property("replace_existing", True)
            t.set_editor_property("save", False)
            tasks.append(t)
    if tasks:
        AT.import_asset_tasks(tasks)
    for ts in TEXSETS:
        for short in ("diff", "rough", "nor"):
            p = f"{TEX_ROOT}/{ts}_{short}"
            if not EAL.does_asset_exist(p):
                continue
            tex = unreal.load_asset(p)
            if short == "nor":
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                tex.set_editor_property("srgb", False)
            elif short == "rough":
                # WorldAlignedTexture only accepts Color samplers: keep roughness as an sRGB colour
                # texture and undo the gamma in the material (Power 1/2.2)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)
                tex.set_editor_property("srgb", True)
            tex.set_editor_property("virtual_texture_streaming", False)
            EAL.save_loaded_asset(tex)
    unreal.log(f"KB: textures ready ({len(tasks)} imported)")


def _p(m, cls, name, x, y):
    e = MEL.create_material_expression(m, cls, x, y)
    e.set_editor_property("parameter_name", name)
    return e


# procedural tile grid (HLSL): returns (grout mask, per-tile random 0..1). Picks the projection plane from the
# normal, so it works on floors and walls. Grout edges are anti-aliased with fwidth -> no shimmering.
TILE_HLSL = """
float3 n = abs(N);
float2 uv = (n.z >= n.x && n.z >= n.y) ? P.xy : ((n.x >= n.y) ? P.yz : P.xz);
float2 sz = float2(TW, TH);
float2 t = uv / sz;
float2 f = frac(t);
float2 id = floor(t);
float2 e = min(f, 1.0 - f) * sz;
float2 w = max(fwidth(uv), 0.0001);
float2 a = smoothstep(G * 0.5 - w, G * 0.5 + w, e);
float g = 1.0 - a.x * a.y;
// far away the grout lines get thinner than a pixel and would shimmer: fade to their average coverage
float avg = 1.0 - (1.0 - G / TW) * (1.0 - G / TH);
float fade = saturate(max(w.x, w.y) / max(G, 0.01) - 0.5);
g = lerp(g, avg, fade);
float r = frac(sin(dot(id, float2(12.9898, 78.233))) * 43758.5453);
return float2(g, r);
"""


def build_pbr(name, tiled=False):
    """World-aligned PBR material. tiled=True adds a procedural tile/grout grid on top.
    Params: DiffTex RoughTex NormTex TileCm Tint RoughScale NormalStrength Metallic MacroMix
            (+ tiled: TileW TileH Grout GroutColor TileVar GroutRough)."""
    path = f"{MAT_ROOT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = kb_materials.flag_usage(AT.create_asset(name, MAT_ROOT, unreal.Material, unreal.MaterialFactoryNew()))
    m.set_editor_property("two_sided", True)
    wat = unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture")
    wan = unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedNormal")
    grid = unreal.load_asset("/Engine/EngineMaterials/DefaultWhiteGrid")
    flat = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal")
    # a texture-object parameter's default must match its sampler type, else the material fails to compile
    rough_default = unreal.load_asset(f"{TEX_ROOT}/concrete_floor_02_rough") or grid
    diff_default = unreal.load_asset(f"{TEX_ROOT}/concrete_floor_02_diff") or grid

    def scal(pname, val, x, y):
        e = _p(m, unreal.MaterialExpressionScalarParameter, pname, x, y)
        e.set_editor_property("default_value", float(val))
        return e

    def vec(pname, val, x, y):
        e = _p(m, unreal.MaterialExpressionVectorParameter, pname, x, y)
        e.set_editor_property("default_value", unreal.LinearColor(*val, 1))
        return e

    def op(cls, a, b, x, y, ain="A", bin_="B", aout="", bout=""):
        e = MEL.create_material_expression(m, cls, x, y)
        MEL.connect_material_expressions(a, aout, e, ain)
        MEL.connect_material_expressions(b, bout, e, bin_)
        return e

    def mask(src, ch, x, y, out=""):
        e = MEL.create_material_expression(m, unreal.MaterialExpressionComponentMask, x, y)
        for c in "rgba":
            e.set_editor_property(c, c == ch)
        MEL.connect_material_expressions(src, out, e, "")
        return e

    tile = scal("TileCm", 250, -2000, 200)
    macro_k = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -2000, 300)
    macro_k.set_editor_property("r", 5.3)
    tile_big = op(unreal.MaterialExpressionMultiply, tile, macro_k, -1850, 260)

    def tex_obj(pname, default):
        to = _p(m, unreal.MaterialExpressionTextureObjectParameter, pname, -2000, {"DiffTex": -600, "RoughTex": -100, "NormTex": 450}[pname])
        to.set_editor_property("texture", default)
        to.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL if pname == "NormTex"
                               else unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
        return to

    def call(fn, to, size, x, y):
        c = MEL.create_material_expression(m, unreal.MaterialExpressionMaterialFunctionCall, x, y)
        c.set_editor_property("material_function", fn)
        MEL.connect_material_expressions(to, "", c, "TextureObject")
        MEL.connect_material_expressions(size, "", c, "TextureSize")
        return c

    dto, rto, nto = tex_obj("DiffTex", diff_default), tex_obj("RoughTex", rough_default), tex_obj("NormTex", flat)
    d1 = call(wat, dto, tile, -1600, -650)
    d2 = call(wat, dto, tile_big, -1600, -500)       # same texture 5.3x larger: breaks visible repetition
    mix = scal("MacroMix", 0.3, -1600, -380)
    dmix = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -1350, -580)
    MEL.connect_material_expressions(d1, "XYZ Texture", dmix, "A")
    MEL.connect_material_expressions(d2, "XYZ Texture", dmix, "B")
    MEL.connect_material_expressions(mix, "", dmix, "Alpha")
    tint = vec("Tint", (1, 1, 1), -1350, -720)
    base = op(unreal.MaterialExpressionMultiply, dmix, tint, -1150, -650)

    rc = call(wat, rto, tile, -1600, -150)
    rr = mask(rc, "r", -1400, -150, out="XYZ Texture")
    rexp = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -1400, -60)
    rexp.set_editor_property("r", 0.4545)   # roughness is stored as an sRGB colour texture: undo the gamma
    rpow = op(unreal.MaterialExpressionPower, rr, rexp, -1250, -120, ain="Base", bin_="Exp")
    rough = op(unreal.MaterialExpressionMultiply, rpow, scal("RoughScale", 1.0, -1400, 20), -1100, -100)

    nc = call(wan, nto, tile, -1600, 450)
    flatn = MEL.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -1400, 600)
    flatn.set_editor_property("constant", unreal.LinearColor(0, 0, 1, 1))
    normal = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -1150, 480)
    MEL.connect_material_expressions(flatn, "", normal, "A")
    MEL.connect_material_expressions(nc, "XYZ Texture", normal, "B")
    MEL.connect_material_expressions(scal("NormalStrength", 1.0, -1400, 700), "", normal, "Alpha")

    if tiled:
        ce = MEL.create_material_expression(m, unreal.MaterialExpressionCustom, -1350, 950)
        ce.set_editor_property("code", TILE_HLSL)
        ce.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT2)
        ce.set_editor_property("description", "KBTileGrid")
        ins = []
        for nm in ("P", "N", "TW", "TH", "G"):
            ci = unreal.CustomInput()
            ci.set_editor_property("input_name", nm)
            ins.append(ci)
        ce.set_editor_property("inputs", ins)
        wp = MEL.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -1600, 850)
        vn = MEL.create_material_expression(m, unreal.MaterialExpressionVertexNormalWS, -1600, 920)
        MEL.connect_material_expressions(wp, "", ce, "P")
        MEL.connect_material_expressions(vn, "", ce, "N")
        MEL.connect_material_expressions(scal("TileW", 60, -1600, 990), "", ce, "TW")
        MEL.connect_material_expressions(scal("TileH", 60, -1600, 1060), "", ce, "TH")
        MEL.connect_material_expressions(scal("Grout", 0.3, -1600, 1130), "", ce, "G")
        g = mask(ce, "r", -1150, 900)
        rnd = mask(ce, "g", -1150, 1000)
        # per-tile brightness variation: base * (1 + (rnd - 0.5) * TileVar)
        half = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -1150, 1080)
        half.set_editor_property("r", 0.5)
        centred = op(unreal.MaterialExpressionSubtract, rnd, half, -1000, 1020)
        var = op(unreal.MaterialExpressionMultiply, centred, scal("TileVar", 0.12, -1150, 1150), -880, 1050)
        one = MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -880, 1150)
        one.set_editor_property("r", 1.0)
        fac = op(unreal.MaterialExpressionAdd, var, one, -760, 1080)
        tile_col = op(unreal.MaterialExpressionMultiply, base, fac, -650, -650)
        base = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -500, -600)
        MEL.connect_material_expressions(tile_col, "", base, "A")
        MEL.connect_material_expressions(vec("GroutColor", (0.55, 0.54, 0.52), -700, -500), "", base, "B")
        MEL.connect_material_expressions(g, "", base, "Alpha")
        r2 = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -800, -100)
        MEL.connect_material_expressions(rough, "", r2, "A")
        MEL.connect_material_expressions(scal("GroutRough", 0.85, -1000, 0), "", r2, "B")
        MEL.connect_material_expressions(g, "", r2, "Alpha")
        rough = r2

    MEL.connect_material_property(base, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(normal, "", MP.MP_NORMAL)
    MEL.connect_material_property(scal("Metallic", 0.0, -800, 200), "", MP.MP_METALLIC)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    unreal.log(f"KB: built {name}")
    return m


def build_textured():
    return build_pbr("M_KB_Textured", tiled=False)


def build_tiled():
    return build_pbr("M_KB_Tiled", tiled=True)


def apply_texset(mi, ts, tint_override=None, tile_override=None):
    tile, tint = TEXSETS[ts]
    tint = tint_override or tint
    tile = tile_override or tile
    for short, pname in (("diff", "DiffTex"), ("rough", "RoughTex"), ("nor", "NormTex")):
        p = f"{TEX_ROOT}/{ts}_{short}"
        if EAL.does_asset_exist(p):
            MEL.set_material_instance_texture_parameter_value(mi, pname, unreal.load_asset(p))
    MEL.set_material_instance_scalar_parameter_value(mi, "TileCm", float(tile))
    MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(*tint, 1))
    if ts == "metal_plate":
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", 1.0)
    if ts in ("marble_01", "interior_tiles", "concrete_floor_02"):
        MEL.set_material_instance_scalar_parameter_value(mi, "RoughScale", 0.6)


def apply_tiles(mi, tile_w, tile_h, grout_cm=0.3, grout_rgb=(0.55, 0.54, 0.52), tile_var=0.12):
    MEL.set_material_instance_scalar_parameter_value(mi, "TileW", float(tile_w))
    MEL.set_material_instance_scalar_parameter_value(mi, "TileH", float(tile_h))
    MEL.set_material_instance_scalar_parameter_value(mi, "Grout", float(grout_cm))
    MEL.set_material_instance_vector_parameter_value(mi, "GroutColor", unreal.LinearColor(*grout_rgb, 1))
    MEL.set_material_instance_scalar_parameter_value(mi, "TileVar", float(tile_var))


def run():
    import_textures()
    build_textured()
    build_tiled()


if __name__ == "__main__":
    run()
