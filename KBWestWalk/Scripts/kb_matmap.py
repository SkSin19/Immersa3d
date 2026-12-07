"""Map the SketchUp model's materials to realistic UE looks (pure python, no unreal import).

The model uses SketchUp colour swatches (Jade_Sprout, Deep_Teal, ...) as placeholders. Their roles were
measured from the geometry (area, horizontal fraction, height band - see pipeline notes) and mapped to:
  ("tex", texset, tint|None, tile_cm|None)   -> M_KB_Textured with a Poly Haven set
  ("col", (r,g,b), roughness, metallic)      -> M_KB_Surface flat PBR
  ("glass",)                                  -> M_KB_Glass
  ("emis", (r,g,b), intensity)               -> M_KB_Emissive (light strips; exposure-compensated)
  ("pic", texture_name)                       -> M_KB_Picture: UV-mapped image (art panels)
  ("facade", bay_cm, floor_cm, win_w, win_h)  -> M_KB_Facade: procedural windows, per-building tint from vertex colour
  ("tile", texset, tint, tex_tile_cm, tile_w, tile_h, grout_cm, grout_rgb, rough_scale)
                                              -> M_KB_Tiled: texture + procedural tile/grout grid
resolve(name, info) returns one of these.
"""
import re

# exact-name overrides, from the role analysis
OVERRIDES = {
    # --- fashion boutique fit-out, GF-11 (pipeline/boutique_build.py) ---
    "BOU_Floor": ("tile", "marble_01", (0.95, 0.93, 0.89), 180, 90, 90, 0.08, (0.62, 0.6, 0.57), 0.22),
    "BOU_Rug": ("tex", "fabric_twill", (0.09, 0.085, 0.08), 3),
    "BOU_Walnut": ("tex", "oak_veneer_01", (0.42, 0.27, 0.17), 110),
    "BOU_Plaster": ("tex", "plastered_wall", (0.9, 0.87, 0.82), 200),
    "BOU_Brass": ("col", (0.8, 0.6, 0.32), 0.22, 1.0),
    "BOU_Mirror": ("col", (0.92, 0.92, 0.92), 0.02, 1.0),
    "BOU_ShelfGlass": ("col", (0.75, 0.8, 0.78), 0.05, 0.0),
    "BOU_MarbleTop": ("tex", "marble_01", (1.0, 0.99, 0.97), 90),
    "BOU_Velvet": ("tex", "fabric_twill", (0.03, 0.09, 0.06), 2),
    "BOU_Mannequin": ("col", (0.82, 0.8, 0.77), 0.45, 0.0),
    "BOU_Ceiling": ("col", (0.86, 0.84, 0.8), 0.9, 0.0),
    "BOU_CeilingCeil": ("col", (0.86, 0.84, 0.8), 0.9, 0.0),
    "BOU_LightStrip": ("emis", (1.0, 0.86, 0.66), 2.2),
    "BOU_LightStripCeil": ("emis", (1.0, 0.86, 0.66), 2.2),
    "BOU_FabricCamel": ("tex", "fabric_twill", (0.42, 0.27, 0.15), 6),
    "BOU_FabricBlack": ("tex", "fabric_twill", (0.018, 0.018, 0.02), 6),
    "BOU_FabricIvory": ("tex", "fabric_twill", (0.78, 0.74, 0.66), 6),
    "BOU_FabricOlive": ("tex", "fabric_twill", (0.13, 0.14, 0.07), 6),
    "BOU_FabricBurgundy": ("tex", "fabric_twill", (0.22, 0.03, 0.05), 6),
    "BOU_FabricNavy": ("tex", "fabric_twill", (0.03, 0.045, 0.1), 6),
    "BOU_LeatherCamel": ("col", (0.378, 0.243, 0.135), 0.38, 0.0),
    "BOU_LeatherBlack": ("col", (0.016, 0.016, 0.018), 0.38, 0.0),
    "BOU_LeatherIvory": ("col", (0.702, 0.666, 0.594), 0.38, 0.0),
    "BOU_LeatherOlive": ("col", (0.117, 0.126, 0.063), 0.38, 0.0),
    "BOU_LeatherBurgundy": ("col", (0.198, 0.027, 0.045), 0.38, 0.0),
    "BOU_LeatherNavy": ("col", (0.027, 0.041, 0.09), 0.38, 0.0),
    # --- surroundings (pipeline/env_build.py) ---
    "ENV_Road": ("tex", "asphalt_02", (0.55, 0.55, 0.55), 600),
    "ENV_Marking": ("col", (0.75, 0.75, 0.72), 0.55, 0.0),
    "ENV_Footpath": ("tile", "concrete_floor_02", (0.72, 0.6, 0.54), 400, 40, 20, 0.35, (0.36, 0.33, 0.3), 1.0),
    "ENV_Kerb": ("tex", "concrete_floor_02", (0.72, 0.72, 0.7), 200),
    "ENV_Median": ("tex", "aerial_grass_rock", (0.45, 0.55, 0.35), 600),
    "ENV_Pad": ("tile", "concrete_floor_02", (0.72, 0.71, 0.69), 500, 100, 100, 0.8, (0.45, 0.44, 0.42), 1.0),
    "ENV_FacadeRes": ("facade", 320, 300, 0.42, 0.48),       # bay cm, floor cm, window width/height fraction
    "ENV_FacadeOffice": ("facade", 150, 380, 0.92, 0.72),
    "ENV_FacadeHouse": ("facade", 400, 320, 0.38, 0.45),
    "ENV_Roof": ("tex", "concrete_floor_02", (0.55, 0.55, 0.54), 400),
    # --- site / ground floor (below the cut) ---
    # ground-floor interior (generated from the plan): porcelain / marble tiles, tiled walls
    "GF_ShopFloor": ("tile", "marble_01", (0.93, 0.89, 0.82), 200, 60, 60, 0.25, (0.62, 0.6, 0.56), 0.45),
    "GF_CorridorFloor": ("tile", "marble_01", (0.97, 0.96, 0.94), 240, 80, 80, 0.2, (0.7, 0.69, 0.66), 0.35),
    "GF_Wall": ("tile", "plastered_wall", (0.95, 0.94, 0.92), 300, 60, 120, 0.2, (0.78, 0.77, 0.75), 0.6),
    "GF_Column": ("tile", "marble_01", (0.9, 0.88, 0.85), 200, 60, 120, 0.15, (0.7, 0.69, 0.66), 0.4),
    "Concrete_06_1K": ("tile", "concrete_floor_02", (0.8, 0.78, 0.74), 500, 60, 60, 0.6, (0.42, 0.41, 0.39), 1.0),  # plaza pavers
    "A08_Garnet_Shadow": ("tile", "marble_01", (0.96, 0.95, 0.93), 240, 80, 80, 0.2, (0.7, 0.69, 0.66), 0.35),  # GF corridor slab
    "G06_Jade_Sprout": ("tex", "aerial_grass_rock", None, None),                 # lawns
    "G08_Forest_Moss": ("col", (0.05, 0.11, 0.035), 0.9, 0.0),                    # planter greenery
    "D07_Ochre_Flame": ("tile", "concrete_floor_02", (0.84, 0.76, 0.64), 400, 30, 60, 0.5, (0.4, 0.37, 0.33), 1.0),  # warm pavers
    "L06_Crimson_Glow": ("tex", "marble_01", (0.97, 0.96, 0.95), 160),          # podium walkway
    "M05_Graphite_Haze": ("tex", "asphalt_02", None, None),                       # roads
    "auto": ("tex", "asphalt_02", (0.7, 0.7, 0.7), None),                         # driveways
    "auto_9": ("tex", "asphalt_02", None, None),
    "auto_1": ("tex", "aerial_grass_rock", None, None),
    "I02_Moonlit_Azure": ("tex", "plastered_wall", (0.8, 0.8, 0.79), None),     # ramp/retaining walls
    "J03_Orchid_Glow": ("tex", "plastered_wall", (0.78, 0.77, 0.75), None),
    "D08_Bronzed_Mustard": ("tex", "concrete_floor_02", (0.7, 0.7, 0.7), None),  # basement floor
    "L07_Raspberry_Rush": ("tex", "concrete_tiles_02", (0.75, 0.72, 0.7), None),
    "mat1": ("tex", "plastered_wall", (0.93, 0.93, 0.92), 400),   # soffits / podium roof
    "C04_Amber_Sunshine": ("tex", "concrete_floor_02", (0.9, 0.9, 0.9), None),   # floor slabs
    "Plywood_01_1K": ("col", (0.82, 0.81, 0.79), 0.9, 0.0),                       # ceilings
    "Plywood_08_1K": ("col", (0.82, 0.81, 0.79), 0.9, 0.0),
    # --- facade (above the cut): neutral ACP / plaster palette instead of swatch colours ---
    "H07_Deep_Teal": ("col", (0.42, 0.43, 0.45), 0.35, 0.6),       # light-grey ACP, main cladding
    "H08_Emerald_Abyss": ("col", (0.06, 0.065, 0.07), 0.35, 0.6),  # dark-grey ACP bands
    "J08_Twilight_Plum": ("col", (0.30, 0.22, 0.14), 0.35, 0.7),   # champagne/bronze accents
    "I03_Bluebell_Mist": ("col", (0.20, 0.21, 0.22), 0.35, 0.6),   # GF shopfront fascia
    "I08_Inkstorm": ("col", (0.03, 0.03, 0.035), 0.4, 0.5),
    "H02_Aqua_Frost": ("tex", "plastered_wall", (0.88, 0.84, 0.78), None),
    "B08_Burnt_Sienna": ("tex", "oak_veneer_01", (0.8, 0.7, 0.6), 120),   # timber louvres
    "B03_Apricot_Glow": ("tex", "concrete_tiles_02", (0.85, 0.82, 0.78), None),  # balcony floors
    "B01_Ivory_Dust": ("tex", "plastered_wall", None, None),
    "B04_Peach_Ember": ("tex", "plastered_wall", (0.9, 0.85, 0.78), None),
    "A03_Pink_Ember": ("tex", "plastered_wall", (0.86, 0.8, 0.74), None),
    "A03_Pink_Ember1": ("tex", "plastered_wall", (0.86, 0.8, 0.74), None),
    "A02_Rose_Quartz": ("tex", "concrete_tiles_02", (0.85, 0.8, 0.76), None),
    "C03_Honey_Glow": ("tex", "plastered_wall", (0.9, 0.82, 0.68), None),
    "C01_Vanilla_Cream": ("tex", "plastered_wall", None, None),
    "C08_Toffee_Ember": ("col", (0.22, 0.13, 0.06), 0.35, 0.8),
    "M08_Obsidian_Black": ("col", (0.03, 0.03, 0.03), 0.35, 0.6),
    "M09_Shadow_Night": ("col", (0.02, 0.02, 0.02), 0.4, 0.5),
    "0135_DarkGray": ("col", (0.06, 0.06, 0.06), 0.4, 0.5),
    "auto_4": ("tex", "plastered_wall", None, None),
    "mat2": ("tex", "plastered_wall", None, None),
    "Image1": ("col", (0.02, 0.025, 0.03), 0.15, 0.0),   # picture planes -> dark glazing look
    "Image2": ("col", (0.02, 0.025, 0.03), 0.15, 0.0),
    "Image3": ("col", (0.02, 0.025, 0.03), 0.15, 0.0),
    "Image4": ("col", (0.02, 0.025, 0.03), 0.15, 0.0),
    "Metal_10_1K1": ("col", (0.55, 0.5, 0.42), 0.3, 1.0),
    "Metal_10_1K": ("col", (0.55, 0.4, 0.25), 0.3, 1.0),
    "Asphalt_06_1K": ("tex", "concrete_tiles_02", (0.8, 0.78, 0.74), None),  # terrace roofs
    "Asphalt_01_1K": ("tex", "concrete_floor_02", (0.7, 0.7, 0.7), None),
    "Color_A05": ("col", (0.35, 0.35, 0.36), 0.6, 0.0),
    "121": ("col", (0.35, 0.35, 0.36), 0.6, 0.0),
    "118": ("col", (0.25, 0.25, 0.26), 0.6, 0.0),
    "Selant_color": ("col", (0.1, 0.1, 0.1), 0.6, 0.0),
    "Brick_10_1K1": ("col", (0.45, 0.22, 0.12), 0.9, 0.0),
    "Brick_21_1K": ("col", (0.35, 0.2, 0.12), 0.9, 0.0),
}

SWATCH = re.compile(r"^[A-M]\d\d_|^auto|^Color_[A-Z]\d\d$|^\d+$")


def _desat(rgb, amount=0.85, lo=0.08, hi=0.6):
    r, g, b = rgb
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    y = min(hi, max(lo, y))
    return tuple(round(y + (c - y) * (1 - amount), 4) for c in (r, g, b))


def resolve(name, info, texset_for):
    """texset_for: kb_textures.texset_for (keyword rules for real-named materials)."""
    if info.get("kind") == "glass":
        return ("glass",)
    if name in OVERRIDES:
        return OVERRIDES[name]
    if name.startswith("BOU_Art_"):
        return ("pic", name[len("BOU_Art_"):])
    ts = texset_for(name)
    if ts:
        return ("tex", ts, None, None)
    col = info.get("color", [0.7, 0.7, 0.7, 1])[:3]
    if SWATCH.search(name):
        return ("col", _desat(col), 0.6, 0.0)
    return None  # caller falls back to guess_surface (name-based roughness, original colour)
