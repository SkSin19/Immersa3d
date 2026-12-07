"""Build the KB_Main level from pipeline outputs (run inside the UE editor).

  UnrealEditor-Cmd.exe KBWestWalk.uproject -run=pythonscript -script="Scripts/kb_build_level.py"
or from the editor: File > Execute Python Script.

Steps: materials -> import GLBs -> Nanite + material instances -> new level ->
place meshes (tag upper building KB_Above) -> sky/sun/fog/post -> copy shops.json -> save.
Safe to re-run: assets are re-imported in place and the level is rebuilt.
"""
import json, os, shutil, sys
import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
PIPE_OUT = os.path.normpath(os.path.join(PROJECT, "..", "pipeline", "out"))
sys.path.insert(0, HERE)
import kb_materials  # noqa: E402
import kb_textures  # noqa: E402
import kb_matmap  # noqa: E402
import kb_env  # noqa: E402

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
LEVEL = "/Game/KB/Maps/KB_Main"
GEO = "/Game/KB/Geo"
MI_ROOT = "/Game/KB/Materials/Instances"

# GLB file -> (content folder, tag)
PARTS = [
    ("below.glb", "Below", None),
    ("above.glb", "Above", "KB_Above"),
    ("gf_arch.glb", "GFArch", None),
    ("env.glb", "Env", None),        # roads, footpaths, neighbour buildings (pipeline/env_build.py)
    ("boutique.glb", "Boutique", None),                   # GF-11 fashion boutique fit-out
    ("boutique_ceiling.glb", "BoutiqueCeil", "KB_Above"),  # its ceiling hides with the cutaway
]


def log(msg):
    unreal.log(f"KB: {msg}")


# ---------------------------------------------------------------- import
def import_glb(path, dest):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", path)
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    AT.import_asset_tasks([task])
    return list(task.get_editor_property("imported_object_paths") or [])


def meshes_in(folder):
    out = []
    for p in EAL.list_assets(folder, recursive=True, include_folder=False):
        a = EAL.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            out.append(a)
    return out


# ---------------------------------------------------------------- materials
def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def guess_surface(name, col):
    """Return (base rgb, roughness, metallic) from SketchUp material name + colour."""
    n = name.lower()
    r, g, b = col[:3]  # glTF baseColorFactor is already linear
    rough, metal = 0.65, 0.0
    if "concrete" in n or "cinder" in n or "plaster" in n or "stucco" in n:
        rough = 0.85
    elif "metal" in n or "steel" in n or "alumin" in n or "seamed" in n:
        rough, metal = 0.35, 1.0
    elif "marble" in n:
        rough = 0.18
    elif "tile" in n:
        rough = 0.35
    elif "wood" in n or "veneer" in n or "plywood" in n:
        rough = 0.55
    elif "asphalt" in n or "soil" in n or "roof" in n:
        rough = 0.95
    elif "brick" in n:
        rough = 0.9
    return (r, g, b), rough, metal


def make_instance(mat_name, info):
    path = f"{MI_ROOT}/MI_{mat_name}"
    kind = info.get("kind", "surface")
    look = kb_matmap.resolve(mat_name, info, kb_textures.texset_for)
    texset = look[1] if look and look[0] in ("tex", "tile") else None
    tiled = bool(look) and look[0] == "tile"
    if kind == "glass":
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Glass")
    elif tiled:
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Tiled")
    elif look and look[0] == "facade":
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Facade")
    elif look and look[0] == "emis":
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Emissive")
    elif look and look[0] == "pic":
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Picture")
    elif texset:
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Textured")
    else:
        parent = unreal.load_asset("/Game/KB/Materials/M_KB_Surface")
    if EAL.does_asset_exist(path):
        mi = unreal.load_asset(path)
    else:
        mi = AT.create_asset(f"MI_{mat_name}", MI_ROOT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL = unreal.MaterialEditingLibrary
    MEL.set_material_instance_parent(mi, parent)
    col = info.get("color", [0.7, 0.7, 0.7, 1])
    if kind == "glass":
        MEL.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(*col[:3], 1))
        MEL.set_material_instance_scalar_parameter_value(mi, "Opacity", max(0.2, min(0.6, col[3] if col[3] < 0.95 else 0.35)))
    elif texset:
        kb_textures.apply_texset(mi, texset, look[2], look[3])
        if tiled:
            kb_textures.apply_tiles(mi, look[4], look[5], look[6], look[7])
            MEL.set_material_instance_scalar_parameter_value(mi, "RoughScale", float(look[8]))
            MEL.set_material_instance_scalar_parameter_value(mi, "MacroMix", 0.15)
    elif look and look[0] == "facade":
        kb_env.apply_facade(mi, *look[1:5])
    elif look and look[0] == "emis":
        MEL.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*look[1], 1))
        MEL.set_material_instance_scalar_parameter_value(mi, "Intensity", float(look[2]))
    elif look and look[0] == "pic":
        kb_env.apply_picture(mi, look[1])
    elif look and look[0] == "col":
        MEL.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*look[1], 1))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", look[2])
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", look[3])
    else:
        rgb, rough, metal = guess_surface(mat_name, col)
        MEL.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*rgb, 1))
        MEL.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
        MEL.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
    EAL.save_loaded_asset(mi)
    return mi


def setup_mesh(mesh, table):
    # mesh names come from the GLB node names: M_<material>
    name = mesh.get_name()
    import re as _re
    mm = _re.search(r"M_(.+)$", name)
    mat_name = mm.group(1) if mm else name
    info = table.get(mat_name, {"kind": "surface", "color": [0.7, 0.7, 0.7, 1]})
    mi = make_instance(mat_name, info)
    for i in range(len(mesh.static_materials)):
        mesh.set_material(i, mi)
    ns = mesh.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", info.get("kind") != "glass")
    mesh.set_editor_property("nanite_settings", ns)
    EAL.save_loaded_asset(mesh)


# ---------------------------------------------------------------- level
def new_level():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if EAL.does_asset_exist(LEVEL):
        EAL.delete_asset(LEVEL)
    EAL.make_directory("/Game/KB/Maps")
    les.new_level(LEVEL)
    return les


def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0), label=None):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    # unreal.Rotator positional order is (roll, pitch, yaw): always use keywords
    a = eas.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(pitch=rot[0], yaw=rot[1], roll=rot[2]))
    if label:
        a.set_actor_label(label)
    return a


def place_mesh(mesh, tag, folder):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    a = eas.spawn_actor_from_object(mesh, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
    a.set_actor_label(mesh.get_name())
    a.set_folder_path(folder)
    if tag:
        a.tags = [unreal.Name(tag)]
    smc = a.static_mesh_component
    # the cutaway only hides the upper building (no movement): static is cheapest and casts stable shadows
    smc.set_mobility(unreal.ComponentMobility.STATIC)
    if folder == "KB/Env":
        no_lumen(smc)
    return a


def no_lumen(smc):
    """Keep big, far-away context (neighbour blocks, outer grass) out of Lumen's scene: it still receives
    GI, but no longer overflows the surface cache, whose constant reshuffling made surfaces flicker."""
    try_set(smc, ("affect_distance_field_lighting", "b_affect_distance_field_lighting"), False)
    try_set(smc, ("affect_dynamic_indirect_lighting", "b_affect_dynamic_indirect_lighting"), False)


def try_set(obj, names, value):
    """Set the first property name that exists (names differ between engine versions)."""
    for n in names:
        try:
            obj.set_editor_property(n, value)
            return True
        except Exception:
            pass
    log(f"note: none of {names} on {obj.get_class().get_name()}")
    return False


def lighting():
    sun = spawn(unreal.DirectionalLight, (0, 0, 5000), (-38, 125, 0), "Sun")
    lc = sun.get_component_by_class(unreal.DirectionalLightComponent)
    # physical units (extended luminance range): clear-sky sun ~ 75,000 lux
    try_set(lc, ("intensity",), 75000.0)
    try_set(lc, ("atmosphere_sun_light",), True)
    try_set(lc, ("light_source_angle",), 0.6)
    try_set(lc, ("use_temperature",), True)
    try_set(lc, ("temperature",), 5600.0)   # warm late-morning sun
    try_set(lc, ("cast_volumetric_shadow",), False)
    lc.set_mobility(unreal.ComponentMobility.MOVABLE)
    spawn(unreal.SkyAtmosphere, label="SkyAtmosphere")
    sky = spawn(unreal.SkyLight, (0, 0, 3000), label="SkyLight")
    sc = sky.get_component_by_class(unreal.SkyLightComponent)
    try_set(sc, ("real_time_capture",), True)
    try_set(sc, ("intensity",), 1.3)      # a little more sky fill: softer, less inky shade
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    fog = spawn(unreal.ExponentialHeightFog, (0, 0, 0), label="HeightFog")
    fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
    try_set(fc, ("fog_density",), 0.02)
    try_set(fc, ("fog_height_falloff",), 0.05)  # haze hugs the ground and blends the horizon
    # volumetric fog is costly on a 4 GB card and adds temporal noise; plain height fog gives the haze
    try_set(fc, ("volumetric_fog", "enable_volumetric_fog", "b_enable_volumetric_fog"), False)
    try:
        spawn(unreal.VolumetricCloud, label="Clouds")
    except Exception:
        pass
    ppv = spawn(unreal.PostProcessVolume, label="PostProcess")
    ppv.set_editor_property("unbound", True)
    s = ppv.settings
    # auto exposure stays on (extended luminance range is enabled in DefaultEngine.ini)
    # exposure range in EV100: ~14 sunny exterior, ~7 shop interiors under daylight
    try_set(s, ("override_auto_exposure_min_brightness",), True)
    try_set(s, ("auto_exposure_min_brightness",), 6.5)
    try_set(s, ("override_auto_exposure_max_brightness",), True)
    try_set(s, ("auto_exposure_max_brightness",), 14.5)
    try_set(s, ("override_auto_exposure_bias",), True)
    try_set(s, ("auto_exposure_bias",), 0.0)
    try_set(s, ("override_bloom_intensity",), True)
    try_set(s, ("bloom_intensity",), 0.3)
    try_set(s, ("override_vignette_intensity",), True)
    try_set(s, ("vignette_intensity",), 0.25)
    # local exposure: lifts deep shade and tames hot highlights (reads like a real camera, no harsh black shadows)
    try_set(s, ("override_local_exposure_shadow_contrast_scale",), True)
    try_set(s, ("local_exposure_shadow_contrast_scale",), 0.75)
    try_set(s, ("override_local_exposure_highlight_contrast_scale",), True)
    try_set(s, ("local_exposure_highlight_contrast_scale",), 0.8)
    try_set(s, ("override_auto_exposure_speed_up",), True)
    try_set(s, ("auto_exposure_speed_up",), 1.5)
    try_set(s, ("override_auto_exposure_speed_down",), True)
    try_set(s, ("auto_exposure_speed_down",), 1.5)
    # subtle filmic finish
    try_set(s, ("override_scene_fringe_intensity",), True)
    try_set(s, ("scene_fringe_intensity",), 0.0)
    try_set(s, ("override_film_grain_intensity",), True)
    try_set(s, ("film_grain_intensity",), 0.0)
    # colour grade: slightly warm, a touch more contrast and colour - reads as a graded architectural render
    try_set(s, ("override_white_temp",), True)
    try_set(s, ("white_temp",), 6100.0)
    try_set(s, ("override_color_saturation",), True)
    try_set(s, ("color_saturation",), unreal.Vector4(1.1, 1.1, 1.1, 1.0))
    try_set(s, ("override_color_contrast",), True)
    try_set(s, ("color_contrast",), unreal.Vector4(1.06, 1.06, 1.06, 1.0))
    try_set(s, ("override_color_gain_highlights",), True)
    try_set(s, ("color_gain_highlights",), unreal.Vector4(1.0, 0.99, 0.96, 1.0))
    try_set(s, ("override_color_saturation_shadows",), True)
    try_set(s, ("color_saturation_shadows",), unreal.Vector4(0.95, 0.97, 1.04, 1.0))   # cool, clean shade
    try_set(s, ("override_lumen_final_gather_quality",), True)
    try_set(s, ("lumen_final_gather_quality",), 2.0)
    try_set(s, ("override_lumen_scene_lighting_quality",), True)
    try_set(s, ("lumen_scene_lighting_quality",), 2.0)
    try_set(s, ("override_lumen_reflection_quality",), True)
    try_set(s, ("lumen_reflection_quality",), 2.0)
    ppv.set_editor_property("settings", s)


def ground_frame(below_actors):
    """Grass/soil out to the horizon: four big planes framing the site (the site itself keeps
    its own paving, and the basement ramps stay open)."""
    lo = [1e18, 1e18]; hi = [-1e18, -1e18]
    for a in below_actors:
        o, e = a.get_actor_bounds(False)
        lo = [min(lo[0], o.x - e.x), min(lo[1], o.y - e.y)]
        hi = [max(hi[0], o.x + e.x), max(hi[1], o.y + e.y)]
    if lo[0] > hi[0]:
        return
    mi_path = f"{MI_ROOT}/MI_KB_Ground"
    mi = unreal.load_asset(mi_path) if EAL.does_asset_exist(mi_path) else AT.create_asset(
        "MI_KB_Ground", MI_ROOT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    unreal.MaterialEditingLibrary.set_material_instance_parent(mi, unreal.load_asset("/Game/KB/Materials/M_KB_Textured"))
    kb_textures.apply_texset(mi, "aerial_grass_rock", (0.42, 0.5, 0.33), 1800)
    unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(mi, "MacroMix", 0.55)
    EAL.save_loaded_asset(mi)
    plane = unreal.load_asset("/Engine/BasicShapes/Plane")
    # one continuous plane just under the site paving (the site outline is irregular, a frame
    # left holes); it also caps the basement ramp pits, which read as flat ground from above
    R = 1000000.0  # 10 km: no visible edge from aerial views
    cx, cy = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    a = eas.spawn_actor_from_object(plane, unreal.Vector(cx, cy, -25.0), unreal.Rotator(0, 0, 0))
    a.set_actor_scale3d(unreal.Vector(2 * R / 100.0, 2 * R / 100.0, 1))
    a.set_actor_label("Ground")
    a.set_folder_path("KB/Ground")
    a.static_mesh_component.set_material(0, mi)
    a.static_mesh_component.set_mobility(unreal.ComponentMobility.STATIC)
    no_lumen(a.static_mesh_component)
    log("ground frame placed")


def copy_data():
    src = os.path.join(PIPE_OUT, "shops.json")
    dst_dir = os.path.join(PROJECT, "Content", "Data")
    os.makedirs(dst_dir, exist_ok=True)
    if os.path.exists(src):
        shutil.copy2(src, os.path.join(dst_dir, "shops.json"))
        log("copied shops.json")
    else:
        log("WARNING no shops.json in pipeline/out")


def run():
    kb_materials.run()
    kb_textures.run()
    kb_env.build_facade()
    veg = kb_env.import_veg(PIPE_OUT)
    kb_env.build_picture(PIPE_OUT)
    table = {}
    rep = os.path.join(PIPE_OUT, "split_report.json")
    if os.path.exists(rep):
        table = json.load(open(rep)).get("materials", {})
    gf_rep = os.path.join(PIPE_OUT, "gf_arch_materials.json")
    if os.path.exists(gf_rep):
        table.update(json.load(open(gf_rep)))

    imported = []
    stamp_path = os.path.join(PROJECT, "Saved", "kb_import_stamps.json")
    stamps = json.load(open(stamp_path)) if os.path.exists(stamp_path) else {}
    if not stamps:  # first run with stamps: treat what is already imported as current
        for fname, sub, tag in PARTS:
            pth = os.path.join(PIPE_OUT, fname)
            if os.path.exists(pth) and fname != "gf_arch.glb":
                stamps[fname] = round(os.path.getmtime(pth))
    for fname, sub, tag in PARTS:
        path = os.path.join(PIPE_OUT, fname)
        if not os.path.exists(path):
            log(f"skip missing {fname}")
            continue
        dest = f"{GEO}/{sub}"
        ms = meshes_in(dest)
        mtime = round(os.path.getmtime(path))
        changed = stamps.get(fname) != mtime
        if not ms or changed or "-kbreimport" in unreal.SystemLibrary.get_command_line().lower():
            log(f"importing {fname}" + (" (file changed)" if ms and changed else ""))
            if ms:  # drop the old meshes so removed parts do not linger
                EAL.delete_directory(dest)
            import_glb(path, dest)
            ms = meshes_in(dest)
            stamps[fname] = mtime
            json.dump(stamps, open(stamp_path, "w"), indent=1)
        else:
            log(f"reusing imported {fname} (unchanged)")
        for m in ms:
            setup_mesh(m, table)
        imported.append((ms, tag, sub))
        log(f"{fname}: {len(ms)} meshes")

    new_level()
    below_actors = []
    for ms, tag, sub in imported:
        for m in ms:
            a = place_mesh(m, tag, f"KB/{sub}")
            if sub == "Below":
                below_actors.append(a)
    ground_frame(below_actors)
    kb_env.spawn_scatter(PIPE_OUT, veg)
    kb_env.spawn_lights(PIPE_OUT)
    lighting()
    copy_data()
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    log("level built and saved")
    if "-kbquit" in unreal.SystemLibrary.get_command_line().lower():
        unreal.SystemLibrary.quit_editor()


if __name__ == "__main__":
    run()
