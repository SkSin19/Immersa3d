"""Log what KB_Main contains (actor classes, lights, mesh bounds). Diagnostics only."""
import collections
import unreal

les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les.load_level("/Game/KB/Maps/KB_Main")
actors = eas.get_all_level_actors()
cnt = collections.Counter(a.get_class().get_name() for a in actors)
unreal.log(f"KB: inspect {len(actors)} actors: {dict(cnt)}")
world = unreal.EditorLevelLibrary.get_editor_world()
unreal.log(f"KB: inspect world={world.get_name()} map={world.get_path_name()}")
lo = [1e18] * 3; hi = [-1e18] * 3
for a in actors:
    cls = a.get_class().get_name()
    if cls == "DirectionalLight":
        c = a.get_component_by_class(unreal.DirectionalLightComponent)
        unreal.log(f"KB: inspect sun int={c.get_editor_property('intensity')} rot={a.get_actor_rotation()} "
                   f"visible={c.is_visible()} atm={c.get_editor_property('atmosphere_sun_light')} mob={c.mobility}")
    elif cls == "SkyLight":
        c = a.get_component_by_class(unreal.SkyLightComponent)
        unreal.log(f"KB: inspect skylight int={c.get_editor_property('intensity')} rtc={c.get_editor_property('real_time_capture')}")
    elif cls == "PostProcessVolume":
        s = a.settings
        unreal.log(f"KB: inspect ppv unbound={a.get_editor_property('unbound')} "
                   f"minB={s.get_editor_property('auto_exposure_min_brightness')} maxB={s.get_editor_property('auto_exposure_max_brightness')} "
                   f"method={s.get_editor_property('auto_exposure_method')}")
    elif cls == "StaticMeshActor":
        o, e = a.get_actor_bounds(False)
        for i, (oc, ec) in enumerate(((o.x, e.x), (o.y, e.y), (o.z, e.z))):
            lo[i] = min(lo[i], oc - ec); hi[i] = max(hi[i], oc + ec)
unreal.log(f"KB: inspect mesh bounds lo={[round(v) for v in lo]} hi={[round(v) for v in hi]}")
ws = world.get_world_settings()
unreal.log(f"KB: inspect worldsettings gamemode={ws.get_editor_property('default_game_mode')}")
