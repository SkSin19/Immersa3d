"""First-look screenshots of KB_Main (run inside the UE editor; quits when done with -KBQuit).

Writes KBWestWalk/Saved/KBShots/<name>.png from a few fixed cameras:
exterior aerials, ground-floor cutaway (KB_Above hidden), atrium eye level.
"""
import json, math, os
import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
OUT = os.path.join(PROJECT, "Saved", "KBShots")
os.makedirs(OUT, exist_ok=True)
LEVEL = "/Game/KB/Maps/KB_Main"
RES = (1600, 900)

data = json.load(open(os.path.join(PROJECT, "Content", "Data", "shops.json")))
um = data.get("ue_map", {})
SX, SY = um.get("sx", 1), um.get("sy", -1)
OFF = um.get("offset_cm", [0, 0, 0])


def ue(x, y, z):
    return unreal.Vector(x * SX * 100 + OFF[0], y * SY * 100 + OFF[1], z * 100 + OFF[2])


# name, eye (model m), target (model m), hide upper building
VIEWS = [
    ("ext_se", (150, -25, 110), (66, 74, 20), False),
    ("ext_nw", (-15, 175, 90), (66, 74, 20), False),
    ("ext_street", (66, 0, 1.7), (66, 40, 10), False),
    ("gf_cutaway", (120, 10, 75), (66, 74, 0), True),
    ("gf_top", (66, 74.5, 160), (66, 75, 0), True),
    ("atrium_eye", (72, 54, 2.1), (66, 74, 2.5), True),
]

les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les.load_level(LEVEL)
above = [a for a in eas.get_all_level_actors() if unreal.Name("KB_Above") in a.tags]
unreal.log(f"KB: shots - {len(above)} upper-building actors")

state = {"i": -1, "wait": 600, "cam": None, "pending": None, "ticks": 0}
world = unreal.EditorLevelLibrary.get_editor_world()
RT = unreal.RenderingLibrary.create_render_target2d(world, RES[0], RES[1],
                                                    unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB)


def look_rot(eye, tgt):
    return unreal.MathLibrary.find_look_at_rotation(eye, tgt)


def start_view(i):
    name, eye, tgt, hide = VIEWS[i]
    for a in above:
        a.set_is_temporarily_hidden_in_editor(hide)
        a.set_actor_hidden_in_game(hide)
    e, t = ue(*eye), ue(*tgt)
    if state["cam"]:
        eas.destroy_actor(state["cam"])
    cam = eas.spawn_actor_from_class(unreal.SceneCapture2D, e, look_rot(e, t))
    sc = cam.capture_component2d
    sc.set_editor_property("fov_angle", 70.0 if "eye" in name or "street" in name else 50.0)
    sc.set_editor_property("texture_target", RT)
    sc.set_editor_property("capture_source", unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR)
    sc.set_editor_property("capture_every_frame", True)
    sc.set_editor_property("always_persist_rendering_state", True)
    state["cam"] = cam
    unreal.EditorLevelLibrary.set_level_viewport_camera_info(e, look_rot(e, t))
    return name


def tick(dt):
    state["ticks"] += 1
    if state["wait"] > 0:
        state["wait"] -= 1
        return
    if state["pending"]:
        name, path = state["pending"]
        state["cam"].capture_component2d.capture_scene()
        unreal.RenderingLibrary.export_render_target(world, RT, OUT, f"{name}.png")
        state["pending"] = None
        unreal.log(f"KB: shot {name} exported")
        state["wait"] = 5
        return
    state["i"] += 1
    if state["i"] >= len(VIEWS):
        unreal.unregister_slate_post_tick_callback(handle)
        for a in above:
            a.set_is_temporarily_hidden_in_editor(False)
            a.set_actor_hidden_in_game(False)
        if state["cam"]:
            eas.destroy_actor(state["cam"])
        unreal.log("KB: shots done")
        if "-kbquit" in unreal.SystemLibrary.get_command_line().lower():
            unreal.SystemLibrary.quit_editor()
        return
    name = start_view(state["i"])
    path = os.path.join(OUT, f"{name}.png")
    if os.path.exists(path):
        os.remove(path)
    # let Lumen / VSM / streaming settle, then capture
    state["wait"] = 240
    state["pending"] = (name, path)


handle = unreal.register_slate_post_tick_callback(tick)
