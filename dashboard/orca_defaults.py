ORCA_FIELD_SPECS = [
    # Tab 1: Filament (exakte OrcaSlicer-Reihenfolge)
    ("filament_flow_ratio", "0.98", False, "Flow Ratio", "filament"),
    ("filament_density", "1.24", False, "Density (g/cm³)", "filament"),
    ("filament_diameter", "1.75", False, "Diameter (mm)", "filament"),
    ("filament_cost", "20", False, "Cost per kg", "filament"),
    ("filament_shrink", "100%", False, "Shrinkage XY (%)", "filament"),
    ("filament_shrinkage_compensation_z", "100%", False, "Shrinkage Z (%)", "filament"),
    ("enable_pressure_advance", "1", True, "Enable Pressure Advance", "filament"),
    ("pressure_advance", "0.04", False, "Pressure Advance (K-value)", "filament"),
    ("adaptive_pressure_advance", "0", True, "Enable Adaptive Pressure Advance (Beta)", "filament"),
    ("chamber_temperature", "0", False, "Chamber Temperature (°C)", "filament"),
    ("min_chamber_temperature", "0", False, "Min Chamber Temperature (°C)", "filament"),
    ("nozzle_temperature_initial_layer", "220", False, "Nozzle 1st Layer (°C)", "filament"),
    ("nozzle_temperature", "220", False, "Nozzle Other Layers (°C)", "filament"),
    ("nozzle_temperature_range_low", "190", False, "Nozzle Min (°C)", "filament"),
    ("nozzle_temperature_range_high", "240", False, "Nozzle Max (°C)", "filament"),
    ("supertack_plate_temp_initial_layer", "35", False, "Cool Plate (SuperTack) 1st Layer (°C)", "filament"),
    ("supertack_plate_temp", "35", False, "Cool Plate (SuperTack) (°C)", "filament"),
    ("cool_plate_temp_initial_layer", "35", False, "Cool Plate 1st Layer (°C)", "filament"),
    ("cool_plate_temp", "35", False, "Cool Plate (°C)", "filament"),
    ("textured_cool_plate_temp_initial_layer", "40", False, "Textured Cool Plate 1st Layer (°C)", "filament"),
    ("textured_cool_plate_temp", "40", False, "Textured Cool Plate (°C)", "filament"),
    ("eng_plate_temp_initial_layer", "60", False, "Engineering Plate 1st Layer (°C)", "filament"),
    ("eng_plate_temp", "60", False, "Engineering Plate (°C)", "filament"),
    ("hot_plate_temp_initial_layer", "60", False, "Smooth PEI Plate / High Temp Plate 1st Layer (°C)", "filament"),
    ("hot_plate_temp", "60", False, "Smooth PEI Plate / High Temp Plate (°C)", "filament"),
    ("textured_plate_temp_initial_layer", "60", False, "Textured PEI Plate 1st Layer (°C)", "filament"),
    ("textured_plate_temp", "60", False, "Textured PEI Plate (°C)", "filament"),
    ("filament_max_volumetric_speed", "18", False, "Max Volumetric Speed (mm³/s)", "filament"),

    # Tab 2: Cooling (Kühlung)
    ("fan_min_speed", "60", False, "Fan Min Speed (%)", "cooling"),
    ("fan_max_speed", "100", False, "Fan Max Speed (%)", "cooling"),
    ("close_fan_the_first_x_layers", "1", False, "Disable Fan First X Layers", "cooling"),
    ("full_fan_speed_layer", "3", False, "Full Fan Speed Layer", "cooling"),
    ("overhang_fan_speed", "100", False, "Overhang Fan Speed (%)", "cooling"),
    ("overhang_fan_threshold", "50%", False, "Overhang Threshold (%)", "cooling"),
    ("fan_cooling_layer_time", "60", False, "Fan Cooling Layer Time (s)", "cooling"),
    ("slow_down_layer_time", "8", False, "Slow Down Layer Time (s)", "cooling"),
    ("slow_down_for_layer_cooling", "1", True, "Slow Down for Layer Cooling", "cooling"),
    ("slow_down_min_speed", "20", False, "Min Print Speed (mm/s)", "cooling"),
    ("additional_cooling_fan_speed", "70", False, "Aux Fan Speed (%)", "cooling"),
    ("reduce_fan_stop_start_freq", "1", True, "Reduce Fan Stop/Start Freq", "cooling"),

    # Tab 3: Setting Overrides (Überschreiben der Einstellungen)
    ("filament_retraction_length", "nil", False, "Retraction Length (mm / nil)", "overrides"),
    ("filament_retraction_speed", "nil", False, "Retraction Speed (mm/s / nil)", "overrides"),
    ("filament_deretraction_speed", "nil", False, "Deretraction Speed (mm/s / nil)", "overrides"),
    ("filament_retraction_minimum_travel", "nil", False, "Min Travel for Retract (mm)", "overrides"),
    ("filament_retract_when_changing_layer", "nil", False, "Retract on Layer Change", "overrides"),
    ("filament_wipe", "nil", False, "Enable Wipe (0/1/nil)", "overrides"),
    ("filament_wipe_distance", "nil", False, "Wipe Distance (mm / nil)", "overrides"),
    ("filament_z_hop", "nil", False, "Z-Hop Height (mm / nil)", "overrides"),
    ("filament_z_hop_types", "nil", False, "Z-Hop Type", "overrides"),

    # Tab 4: Advanced (Erweiterte Einstellungen)
    ("filament_start_gcode", "", False, "Filament Start G-code", "advanced"),
    ("filament_end_gcode", "", False, "Filament End G-code", "advanced"),
]

ORCA_TYPE_TEMPLATES = {
    "PLA": {
        "nozzle_temperature": "220", "nozzle_temperature_initial_layer": "220",
        "nozzle_temperature_range_low": "190", "nozzle_temperature_range_high": "240",
        "textured_plate_temp": "55", "textured_plate_temp_initial_layer": "55",
        "hot_plate_temp": "55", "hot_plate_temp_initial_layer": "55",
        "cool_plate_temp": "35", "cool_plate_temp_initial_layer": "35",
        "eng_plate_temp": "55", "eng_plate_temp_initial_layer": "55",
        "filament_flow_ratio": "0.98", "filament_density": "1.24",
        "filament_max_volumetric_speed": "20", "enable_pressure_advance": "1", "pressure_advance": "0.04",
        "fan_min_speed": "60", "fan_max_speed": "100", "overhang_fan_speed": "100",
        "close_fan_the_first_x_layers": "1", "full_fan_speed_layer": "3",
        "additional_cooling_fan_speed": "70",
    },
    "PLA-CF": {
        "nozzle_temperature": "225", "nozzle_temperature_initial_layer": "225",
        "nozzle_temperature_range_low": "200", "nozzle_temperature_range_high": "240",
        "textured_plate_temp": "60", "textured_plate_temp_initial_layer": "60",
        "hot_plate_temp": "60", "hot_plate_temp_initial_layer": "60",
        "cool_plate_temp": "40", "cool_plate_temp_initial_layer": "40",
        "eng_plate_temp": "60", "eng_plate_temp_initial_layer": "60",
        "filament_flow_ratio": "0.96", "filament_density": "1.22",
        "filament_max_volumetric_speed": "15", "enable_pressure_advance": "1", "pressure_advance": "0.035",
        "fan_min_speed": "60", "fan_max_speed": "100", "additional_cooling_fan_speed": "60",
    },
    "PETG": {
        "nozzle_temperature": "245", "nozzle_temperature_initial_layer": "245",
        "nozzle_temperature_range_low": "230", "nozzle_temperature_range_high": "265",
        "textured_plate_temp": "75", "textured_plate_temp_initial_layer": "75",
        "hot_plate_temp": "75", "hot_plate_temp_initial_layer": "75",
        "cool_plate_temp": "0", "cool_plate_temp_initial_layer": "0",
        "eng_plate_temp": "75", "eng_plate_temp_initial_layer": "75",
        "filament_flow_ratio": "0.95", "filament_density": "1.27",
        "filament_max_volumetric_speed": "13", "enable_pressure_advance": "1", "pressure_advance": "0.05",
        "fan_min_speed": "20", "fan_max_speed": "50", "overhang_fan_speed": "80",
        "close_fan_the_first_x_layers": "3", "full_fan_speed_layer": "4",
        "fan_cooling_layer_time": "30", "slow_down_min_speed": "15",
        "additional_cooling_fan_speed": "0",
    },
    "PETG-CF": {
        "nozzle_temperature": "255", "nozzle_temperature_initial_layer": "255",
        "nozzle_temperature_range_low": "240", "nozzle_temperature_range_high": "270",
        "textured_plate_temp": "80", "textured_plate_temp_initial_layer": "80",
        "hot_plate_temp": "80", "hot_plate_temp_initial_layer": "80",
        "filament_flow_ratio": "0.95", "filament_density": "1.25",
        "filament_max_volumetric_speed": "12", "enable_pressure_advance": "1", "pressure_advance": "0.045",
        "fan_min_speed": "15", "fan_max_speed": "40", "close_fan_the_first_x_layers": "3",
        "additional_cooling_fan_speed": "0",
    },
}

ORCA_TYPE_TEMPLATES.update({
    "ABS": {
        "nozzle_temperature": "265", "nozzle_temperature_initial_layer": "265",
        "nozzle_temperature_range_low": "240", "nozzle_temperature_range_high": "280",
        "textured_plate_temp": "100", "textured_plate_temp_initial_layer": "100",
        "hot_plate_temp": "100", "hot_plate_temp_initial_layer": "100",
        "cool_plate_temp": "0", "cool_plate_temp_initial_layer": "0",
        "eng_plate_temp": "100", "eng_plate_temp_initial_layer": "100",
        "chamber_temperature": "45", "filament_flow_ratio": "0.95", "filament_density": "1.05",
        "filament_shrink": "99.5%", "filament_shrinkage_compensation_z": "99.7%",
        "filament_max_volumetric_speed": "16", "enable_pressure_advance": "1", "pressure_advance": "0.035",
        "fan_min_speed": "10", "fan_max_speed": "30", "overhang_fan_speed": "60",
        "close_fan_the_first_x_layers": "3", "full_fan_speed_layer": "5",
        "fan_cooling_layer_time": "20", "slow_down_layer_time": "7",
        "slow_down_min_speed": "15", "additional_cooling_fan_speed": "0",
    },
    "ASA": {
        "nozzle_temperature": "265", "nozzle_temperature_initial_layer": "265",
        "nozzle_temperature_range_low": "240", "nozzle_temperature_range_high": "280",
        "textured_plate_temp": "100", "textured_plate_temp_initial_layer": "100",
        "hot_plate_temp": "100", "hot_plate_temp_initial_layer": "100",
        "eng_plate_temp": "100", "eng_plate_temp_initial_layer": "100",
        "chamber_temperature": "45", "filament_flow_ratio": "0.95", "filament_density": "1.07",
        "filament_shrink": "99.5%", "filament_shrinkage_compensation_z": "99.7%",
        "filament_max_volumetric_speed": "15", "enable_pressure_advance": "1", "pressure_advance": "0.035",
        "fan_min_speed": "10", "fan_max_speed": "30", "overhang_fan_speed": "60",
        "close_fan_the_first_x_layers": "3", "additional_cooling_fan_speed": "0",
    },
    "TPU": {
        "nozzle_temperature": "225", "nozzle_temperature_initial_layer": "225",
        "nozzle_temperature_range_low": "210", "nozzle_temperature_range_high": "240",
        "textured_plate_temp": "45", "textured_plate_temp_initial_layer": "45",
        "hot_plate_temp": "45", "hot_plate_temp_initial_layer": "45",
        "cool_plate_temp": "35", "cool_plate_temp_initial_layer": "35",
        "eng_plate_temp": "45", "eng_plate_temp_initial_layer": "45",
        "filament_flow_ratio": "1.02", "filament_density": "1.21",
        "filament_max_volumetric_speed": "3.5", "enable_pressure_advance": "0", "pressure_advance": "0.12",
        "fan_min_speed": "50", "fan_max_speed": "80", "overhang_fan_speed": "90",
        "close_fan_the_first_x_layers": "2", "additional_cooling_fan_speed": "0",
        "filament_retraction_length": "1.5", "filament_retraction_speed": "25",
    },
    "PA": {
        "nozzle_temperature": "275", "nozzle_temperature_initial_layer": "275",
        "nozzle_temperature_range_low": "250", "nozzle_temperature_range_high": "295",
        "textured_plate_temp": "100", "textured_plate_temp_initial_layer": "100",
        "hot_plate_temp": "100", "hot_plate_temp_initial_layer": "100",
        "eng_plate_temp": "100", "eng_plate_temp_initial_layer": "100",
        "chamber_temperature": "45", "filament_flow_ratio": "0.96", "filament_density": "1.14",
        "filament_shrink": "99.2%", "filament_max_volumetric_speed": "10",
        "enable_pressure_advance": "1", "pressure_advance": "0.04",
        "fan_min_speed": "0", "fan_max_speed": "20", "close_fan_the_first_x_layers": "4",
        "additional_cooling_fan_speed": "0",
    },
    "PA-CF": {
        "nozzle_temperature": "285", "nozzle_temperature_initial_layer": "285",
        "nozzle_temperature_range_low": "265", "nozzle_temperature_range_high": "300",
        "textured_plate_temp": "100", "textured_plate_temp_initial_layer": "100",
        "hot_plate_temp": "100", "hot_plate_temp_initial_layer": "100",
        "eng_plate_temp": "100", "eng_plate_temp_initial_layer": "100",
        "chamber_temperature": "45", "filament_flow_ratio": "0.96", "filament_density": "1.24",
        "filament_max_volumetric_speed": "10", "enable_pressure_advance": "1", "pressure_advance": "0.035",
        "fan_min_speed": "0", "fan_max_speed": "20", "close_fan_the_first_x_layers": "4",
        "additional_cooling_fan_speed": "0",
    },
    "PC": {
        "nozzle_temperature": "275", "nozzle_temperature_initial_layer": "275",
        "nozzle_temperature_range_low": "260", "nozzle_temperature_range_high": "295",
        "textured_plate_temp": "105", "textured_plate_temp_initial_layer": "105",
        "hot_plate_temp": "105", "hot_plate_temp_initial_layer": "105",
        "eng_plate_temp": "105", "eng_plate_temp_initial_layer": "105",
        "chamber_temperature": "50", "filament_flow_ratio": "0.96", "filament_density": "1.20",
        "filament_max_volumetric_speed": "12", "enable_pressure_advance": "1", "pressure_advance": "0.04",
        "fan_min_speed": "0", "fan_max_speed": "20", "close_fan_the_first_x_layers": "4",
        "additional_cooling_fan_speed": "0",
    },
})

def _match_template_key(mtype):
    u = str(mtype or "PLA").strip().upper()
    for k in ("PLA-CF", "PLA-GF", "PETG-CF", "PETG-GF", "PA-CF", "PA6-CF", "PA12-CF", "PA-GF"):
        if u.startswith(k):
            return k.replace("-GF", "-CF").replace("PA6-", "PA-").replace("PA12-", "PA-")
    for k in ("PLA", "PETG", "PCTG", "ABS", "ASA", "TPU", "TPE", "PA", "PC"):
        if u.startswith(k):
            return "PETG" if k == "PCTG" else ("TPU" if k == "TPE" else k)
    return "PLA"

def get_orca_defaults_for_type(mtype):
    base = {k: d for k, d, _, _, _ in ORCA_FIELD_SPECS}
    tkey = _match_template_key(mtype)
    base.update(ORCA_TYPE_TEMPLATES.get(tkey, ORCA_TYPE_TEMPLATES["PLA"]))
    return base

def normalize_orca_settings(mtype, raw_settings=None, k1c_item=None):
    merged = get_orca_defaults_for_type(mtype)
    if isinstance(k1c_item, dict):
        b = k1c_item.get("base") or {}
        kv = k1c_item.get("kvParam") or {}
        if b.get("density") not in (None, ""):
            merged["filament_density"] = str(b["density"])
        if b.get("minTemp") not in (None, ""):
            merged["nozzle_temperature_range_low"] = str(b["minTemp"])
        if b.get("maxTemp") not in (None, ""):
            merged["nozzle_temperature_range_high"] = str(b["maxTemp"])
        for k in list(merged.keys()):
            if k in kv and kv[k] not in (None, "", [], [""]):
                v = kv[k]
                merged[k] = str(v[0]) if isinstance(v, list) and v else str(v)
    if isinstance(raw_settings, dict):
        for k, v in raw_settings.items():
            if v is None:
                continue
            val = v[0] if isinstance(v, list) and v else v
            if val != "" or k in ("filament_start_gcode", "filament_end_gcode"):
                merged[k] = str(val)
    return merged
