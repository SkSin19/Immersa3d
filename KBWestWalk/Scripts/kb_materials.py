"""Create the KB master materials (run inside the UE editor, Python).

  M_KB_Surface   opaque PBR: BaseColor / Roughness / Metallic / Specular params,
                 optional world-aligned detail texture blend (DetailTex, DetailScale, DetailAmount)
  M_KB_Glass     translucent (Surface Translucency Volume), tint / opacity / roughness
  M_StatusVolume translucent unlit two-sided: Color, Opacity, Glow (used by C++ shop volumes)
  M_KB_Emissive  unlit emissive: Color, Intensity (sign bands, light panels)
"""
import unreal

MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
EAL = unreal.EditorAssetLibrary
ROOT = "/Game/KB/Materials"
MP = unreal.MaterialProperty



def flag_usage(m):
    """Mark usage up front: in -game a material that was never compiled for instanced meshes renders as the
    grey default material (trees and cars on HISMs, Nanite roads and facades hit exactly this)."""
    for prop in ("used_with_instanced_static_meshes", "used_with_nanite", "used_with_static_lighting"):
        try:
            m.set_editor_property(prop, True)
        except Exception:
            pass
    return m


def fresh_material(name):
    path = f"{ROOT}/{name}"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    return flag_usage(AT.create_asset(name, ROOT, unreal.Material, unreal.MaterialFactoryNew()))


def scalar(m, name, val, x, y):
    e = MEL.create_material_expression(m, unreal.MaterialExpressionScalarParameter, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("default_value", val)
    return e


def vector(m, name, val, x, y):
    e = MEL.create_material_expression(m, unreal.MaterialExpressionVectorParameter, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("default_value", unreal.LinearColor(*val))
    return e


def build_surface():
    m = fresh_material("M_KB_Surface")
    base = vector(m, "BaseColor", (0.6, 0.6, 0.6, 1), -900, -300)
    rough = scalar(m, "Roughness", 0.6, -900, 0)
    metal = scalar(m, "Metallic", 0.0, -900, 100)
    spec = scalar(m, "Specular", 0.5, -900, 200)

    # world-aligned detail texture (triplanar), multiplied into base colour
    tex = MEL.create_material_expression(m, unreal.MaterialExpressionTextureObjectParameter, -1500, -600)
    tex.set_editor_property("parameter_name", "DetailTex")
    tex.set_editor_property("texture", unreal.load_asset("/Engine/EngineMaterials/DefaultWhiteGrid"))
    size = scalar(m, "DetailScale", 200.0, -1500, -450)  # cm per tile
    wat = MEL.create_material_expression(m, unreal.MaterialExpressionMaterialFunctionCall, -1200, -550)
    wat.set_editor_property("material_function", unreal.load_asset("/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture"))
    MEL.connect_material_expressions(tex, "", wat, "TextureObject")
    MEL.connect_material_expressions(size, "", wat, "TextureSize")
    amount = scalar(m, "DetailAmount", 0.0, -1200, -350)
    white = MEL.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -1200, -250)
    white.set_editor_property("constant", unreal.LinearColor(1, 1, 1, 1))
    lerp = MEL.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -700, -450)
    MEL.connect_material_expressions(white, "", lerp, "A")
    MEL.connect_material_expressions(wat, "XYZ Texture", lerp, "B")
    MEL.connect_material_expressions(amount, "", lerp, "Alpha")
    mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -450, -350)
    MEL.connect_material_expressions(base, "", mul, "A")
    MEL.connect_material_expressions(lerp, "", mul, "B")

    MEL.connect_material_property(mul, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(metal, "", MP.MP_METALLIC)
    MEL.connect_material_property(spec, "", MP.MP_SPECULAR)
    m.set_editor_property("two_sided", True)
    MEL.recompile_material(m)
    return m


def build_glass():
    m = fresh_material("M_KB_Glass")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE)
    m.set_editor_property("two_sided", True)
    tint = vector(m, "Tint", (0.55, 0.65, 0.68, 1), -600, -200)
    op = scalar(m, "Opacity", 0.35, -600, 0)
    rough = scalar(m, "Roughness", 0.04, -600, 100)
    metal = scalar(m, "Metallic", 0.2, -600, 200)
    spec = scalar(m, "Specular", 1.0, -600, 300)
    MEL.connect_material_property(tint, "", MP.MP_BASE_COLOR)
    MEL.connect_material_property(op, "", MP.MP_OPACITY)
    MEL.connect_material_property(rough, "", MP.MP_ROUGHNESS)
    MEL.connect_material_property(metal, "", MP.MP_METALLIC)
    MEL.connect_material_property(spec, "", MP.MP_SPECULAR)
    MEL.recompile_material(m)
    return m


def exposure_comp(m, src, x, y, fallback=6000.0):
    """Multiply src so it displays at the same brightness whatever the camera exposure is.
    Uses EyeAdaptationInverse when this engine has it, else a fixed daylight-level boost."""
    mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, x, y)
    MEL.connect_material_expressions(src, "", mul, "A")
    cls = getattr(unreal, "MaterialExpressionEyeAdaptationInverse", None)
    if cls is not None:
        eai = MEL.create_material_expression(m, cls, x - 200, y + 120)
        MEL.connect_material_expressions(eai, "", mul, "B")
        unreal.log("KB: emissive uses EyeAdaptationInverse")
    else:
        mul.set_editor_property("const_b", fallback)
        unreal.log("KB: emissive uses fixed boost")
    return mul


def build_status():
    m = fresh_material("M_StatusVolume")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    col = vector(m, "Color", (0.1, 0.8, 0.3, 1), -700, -100)
    op = scalar(m, "Opacity", 0.3, -700, 150)
    glow = scalar(m, "Glow", 0.5, -700, 50)
    # brighter at the edges (fresnel) so the volumes read as glassy blocks
    fres = MEL.create_material_expression(m, unreal.MaterialExpressionFresnel, -700, 300)
    add = MEL.create_material_expression(m, unreal.MaterialExpressionAdd, -450, 200)
    MEL.connect_material_expressions(op, "", add, "A")
    fmul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -550, 330)
    MEL.connect_material_expressions(fres, "", fmul, "A")
    fmul.set_editor_property("const_b", 0.35)
    MEL.connect_material_expressions(fmul, "", add, "B")
    mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -400, -50)
    MEL.connect_material_expressions(col, "", mul, "A")
    MEL.connect_material_expressions(glow, "", mul, "B")
    MEL.connect_material_property(exposure_comp(m, mul, -250, -50), "", MP.MP_EMISSIVE_COLOR)
    MEL.connect_material_property(add, "", MP.MP_OPACITY)
    MEL.recompile_material(m)
    return m


def build_emissive():
    m = fresh_material("M_KB_Emissive")
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    col = vector(m, "Color", (1, 0.9, 0.75, 1), -600, -100)
    inten = scalar(m, "Intensity", 1.5, -600, 50)
    mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -350, 0)
    MEL.connect_material_expressions(col, "", mul, "A")
    MEL.connect_material_expressions(inten, "", mul, "B")
    MEL.connect_material_property(exposure_comp(m, mul, -200, 0), "", MP.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    return m


def run():
    EAL.make_directory(ROOT)
    for f in (build_surface, build_glass, build_status, build_emissive):
        m = f()
        EAL.save_loaded_asset(m)
        unreal.log(f"KB: built {m.get_name()}")


if __name__ == "__main__":
    run()
