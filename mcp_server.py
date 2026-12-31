from pathlib import Path
import math
import pint
from fastmcp import FastMCP
from build123d import (
    Align,
    BuildPart,
    BuildSketch,
    Cylinder,
    GeomType,
    Vector,
    Locations,
    Mode,
    Plane,
    PolarLocations,
    Pos,
    Rectangle,
    Rot,
    export_step,
    export_stl,
    extrude,
    import_step,
)

mcp = FastMCP("mech-ai-cad-server")

DENSITIES_G_CM3 = {
    "al6061": 2.70,
    "steel_1018": 7.87,
    "ss304": 8.00,
}

ureg = pint.UnitRegistry()


@mcp.tool
def generate_l_bracket(
    length: float = 80.0,
    width: float = 50.0,
    height: float = 50.0,
    thickness: float = 8.0,
    base_hole_dia: float = 6.6,
    bore_dia: float = 16.0,
    material: str = "al6061",
    output_name: str = "bracket_mcp",
) -> dict:
    """Generate a DFM-checked parametric L-bracket and export STEP/STL files.

    All dimensions are in millimeters (mm). Supported materials: al6061, steel_1018, ss304.
    """
    mat_key = material.lower().strip()
    if mat_key not in DENSITIES_G_CM3:
        return {
            "status": "REJECTED",
            "errors": [f"Unknown material '{material}'. Choose from: {list(DENSITIES_G_CM3)}"],
        }

    # 1. Deterministic DFM & geometry safety gate
    errors = []
    min_wall = 3.0
    min_edge_margin = 3.0

    if thickness < min_wall:
        errors.append(f"Thickness {thickness} mm is below minimum machinable wall ({min_wall} mm).")

    y_offset = width * 0.28
    base_edge_margin = (width / 2 - y_offset) - (base_hole_dia / 2)
    base_hole_web = (2 * y_offset) - base_hole_dia
    base_x_margin = (length - thickness) / 2 - (base_hole_dia / 2)
    bore_z_margin = (height - thickness) / 2 - (bore_dia / 2)
    bore_y_margin = (width / 2) - (bore_dia / 2)

    if base_edge_margin < min_edge_margin:
        errors.append(f"Base holes too close to outer edge (margin {base_edge_margin:.2f} mm < {min_edge_margin} mm).")
    if base_hole_web < min_edge_margin:
        errors.append(f"Base holes too close to each other (web {base_hole_web:.2f} mm < {min_edge_margin} mm).")
    if base_x_margin < min_edge_margin:
        errors.append(f"Base leg too short for {base_hole_dia} mm holes (margin {base_x_margin:.2f} mm).")
    if bore_z_margin < min_edge_margin or bore_y_margin < min_edge_margin:
        errors.append(
            f"Flange bore ({bore_dia} mm) violates flange edge clearance "
            f"(Z margin {bore_z_margin:.2f} mm, Y margin {bore_y_margin:.2f} mm)."
        )

    if errors:
        return {"status": "REJECTED", "errors": errors}

    # 2. Build parametric B-rep solid
    base_hole_x = thickness + (length - thickness) / 2.0
    bore_z = thickness + (height - thickness) / 2.0

    with BuildPart() as bp:
        with BuildSketch(Plane.XZ):
            Rectangle(length, thickness, align=(Align.MIN, Align.MIN))
            Rectangle(thickness, height, align=(Align.MIN, Align.MIN))
        extrude(amount=width / 2, both=True)

        with Locations((base_hole_x, -y_offset, thickness / 2), (base_hole_x, y_offset, thickness / 2)):
            Cylinder(radius=base_hole_dia / 2, height=thickness + 2, mode=Mode.SUBTRACT)

        with Locations(Pos(thickness / 2, 0.0, bore_z) * Rot(0, 90, 0)):
            Cylinder(radius=bore_dia / 2, height=thickness + 2, mode=Mode.SUBTRACT)

    part = bp.part

    # 3. Post-build geometric & volumetric verification
    bbox = part.bounding_box()
    gross_vol = (length * thickness + (height - thickness) * thickness) * width
    hole_vol = (2 * math.pi * (base_hole_dia / 2) ** 2 * thickness) + (
        math.pi * (bore_dia / 2) ** 2 * thickness
    )
    expected_vol = gross_vol - hole_vol

    if not part.is_valid or abs(part.volume - expected_vol) > 1e-1:
        return {
            "status": "FAILED_VERIFICATION",
            "is_valid": bool(part.is_valid),
            "actual_volume_mm3": round(part.volume, 2),
            "expected_volume_mm3": round(expected_vol, 2),
        }

    # 4. Unit-safe mass calculation
    vol_q = part.volume * (ureg.mm ** 3)
    density_q = DENSITIES_G_CM3[mat_key] * ureg.gram / (ureg.cm ** 3)
    mass_g = (vol_q * density_q).to(ureg.gram).magnitude

    step_file = f"{output_name}.step"
    stl_file = f"{output_name}.stl"
    export_step(part, step_file)
    export_stl(part, stl_file)

    return {
        "status": "PASS",
        "material": mat_key,
        "bounding_box_mm": [round(bbox.size.X, 2), round(bbox.size.Y, 2), round(bbox.size.Z, 2)],
        "volume_mm3": round(part.volume, 2),
        "mass_g": round(mass_g, 2),
        "files": [step_file, stl_file],
    }


@mcp.tool
def generate_flanged_coupling(
    flange_od: float = 100.0,
    flange_thickness: float = 10.0,
    hub_od: float = 50.0,
    total_length: float = 40.0,
    bore_dia: float = 20.0,
    pcd: float = 75.0,
    bolt_hole_dia: float = 8.4,
    num_bolts: int = 4,
    material: str = "steel_1018",
    output_name: str = "coupling_mcp",
) -> dict:
    """Generate a DFM-checked parametric flanged shaft coupling with a circular bolt pattern.

    All dimensions are in millimeters (mm). Supported materials: al6061, steel_1018, ss304.
    """
    mat_key = material.lower().strip()
    if mat_key not in DENSITIES_G_CM3:
        return {
            "status": "REJECTED",
            "errors": [f"Unknown material '{material}'. Choose from: {list(DENSITIES_G_CM3)}"],
        }

    # 1. Deterministic DFM & radial clearance checks
    errors = []
    min_wall = 3.0
    min_edge_margin = 3.0
    hub_length = total_length - flange_thickness

    if flange_thickness < min_wall:
        errors.append(f"Flange thickness {flange_thickness} mm is below minimum wall ({min_wall} mm).")
    if hub_length < 5.0:
        errors.append(f"Hub protrusion {hub_length:.2f} mm must be at least 5.0 mm (increase total_length).")

    hub_wall = (hub_od - bore_dia) / 2.0
    if hub_wall < min_wall:
        errors.append(f"Hub radial wall ({hub_wall:.2f} mm) is below minimum ({min_wall} mm); reduce bore_dia or increase hub_od.")

    outer_rim_margin = (flange_od / 2.0) - (pcd / 2.0) - (bolt_hole_dia / 2.0)
    hub_bolt_margin = (pcd / 2.0) - (hub_od / 2.0) - (bolt_hole_dia / 2.0)

    if outer_rim_margin < min_edge_margin:
        errors.append(f"Bolt holes too close to flange outer edge (margin {outer_rim_margin:.2f} mm < {min_edge_margin} mm).")
    if hub_bolt_margin < min_edge_margin:
        errors.append(f"Bolt holes collide with hub OD (clearance {hub_bolt_margin:.2f} mm < {min_edge_margin} mm).")

    if num_bolts < 2 or num_bolts > 12:
        errors.append(f"num_bolts ({num_bolts}) must be between 2 and 12.")
    else:
        bolt_chord = pcd * math.sin(math.pi / num_bolts)
        bolt_web = bolt_chord - bolt_hole_dia
        if bolt_web < min_edge_margin:
            errors.append(f"Adjacent bolt holes too close (web {bolt_web:.2f} mm < {min_edge_margin} mm).")

    if errors:
        return {"status": "REJECTED", "errors": errors}

    # 2. Build parametric B-rep solid
    with BuildPart() as bp:
        Cylinder(radius=flange_od / 2.0, height=flange_thickness, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, flange_thickness)):
            Cylinder(radius=hub_od / 2.0, height=hub_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
        with Locations((0.0, 0.0, -1.0)):
            Cylinder(
                radius=bore_dia / 2.0,
                height=total_length + 2.0,
                align=(Align.CENTER, Align.CENTER, Align.MIN),
                mode=Mode.SUBTRACT,
            )
            with PolarLocations(radius=pcd / 2.0, count=num_bolts):
                Cylinder(
                    radius=bolt_hole_dia / 2.0,
                    height=flange_thickness + 2.0,
                    align=(Align.CENTER, Align.CENTER, Align.MIN),
                    mode=Mode.SUBTRACT,
                )

    part = bp.part

    # 3. Post-build geometric & volumetric verification
    bbox = part.bounding_box()
    gross_vol = (
        math.pi * (flange_od / 2.0) ** 2 * flange_thickness
        + math.pi * (hub_od / 2.0) ** 2 * hub_length
    )
    hole_vol = (
        math.pi * (bore_dia / 2.0) ** 2 * total_length
        + num_bolts * math.pi * (bolt_hole_dia / 2.0) ** 2 * flange_thickness
    )
    expected_vol = gross_vol - hole_vol

    if not part.is_valid or abs(part.volume - expected_vol) > 1e-1:
        return {
            "status": "FAILED_VERIFICATION",
            "is_valid": bool(part.is_valid),
            "actual_volume_mm3": round(part.volume, 2),
            "expected_volume_mm3": round(expected_vol, 2),
        }

    # 4. Unit-safe mass calculation
    vol_q = part.volume * (ureg.mm ** 3)
    density_q = DENSITIES_G_CM3[mat_key] * ureg.gram / (ureg.cm ** 3)
    mass_g = (vol_q * density_q).to(ureg.gram).magnitude

    step_file = f"{output_name}.step"
    stl_file = f"{output_name}.stl"
    export_step(part, step_file)
    export_stl(part, stl_file)

    return {
        "status": "PASS",
        "material": mat_key,
        "bounding_box_mm": [round(bbox.size.X, 2), round(bbox.size.Y, 2), round(bbox.size.Z, 2)],
        "volume_mm3": round(part.volume, 2),
        "mass_g": round(mass_g, 2),
        "files": [step_file, stl_file],
    }



@mcp.tool
def inspect_step_model(
    step_path: str,
    material: str | None = None,
    min_clearance_mm: float = 3.0,
) -> dict:
    """Inspect an existing STEP file and return B-rep geometry, center of mass, hole diameters, and DFM clearance."""
    path = Path(step_path)
    if not path.exists():
        return {"status": "ERROR", "error": f"STEP file not found: {step_path}"}

    shape = import_step(str(path))
    solids = shape.solids()
    is_valid = all(s.is_valid for s in solids) if solids else bool(shape.is_valid)
    bbox = shape.bounding_box()
    com = shape.center()

    # Identify internal cylindrical holes/bores via inward normal ray check
    hole_faces = []
    for f in shape.faces():
        if f.geom_type == GeomType.CYLINDER:
            pt = f.center()
            normal = f.normal_at(pt)
            opposite_pt = pt + normal * (2.0 * f.radius)
            if f.distance_to(Vector(opposite_pt)) < 1e-3:
                hole_faces.append(f)

    hole_diameters_mm = sorted({round(f.radius * 2.0, 2) for f in hole_faces})

    # Compute minimum 3D clearance from each hole to non-adjacent boundary faces
    all_faces = shape.faces()
    min_hole_clearance = None
    for hf in hole_faces:
        for other in all_faces:
            if other is hf or hf.distance_to(other) <= 1e-4:
                continue
            dist = hf.distance_to(other)
            if min_hole_clearance is None or dist < min_hole_clearance:
                min_hole_clearance = dist

    dfm_warnings = []
    if min_hole_clearance is not None and min_hole_clearance < min_clearance_mm:
        dfm_warnings.append(
            f"Minimum hole-to-wall/edge clearance ({min_hole_clearance:.2f} mm) is below {min_clearance_mm} mm."
        )

    result = {
        "status": "PASS" if (is_valid and not dfm_warnings) else "WARNING",
        "file": str(path),
        "solid_count": len(solids),
        "is_valid_brep": is_valid,
        "bounding_box_mm": [round(bbox.size.X, 2), round(bbox.size.Y, 2), round(bbox.size.Z, 2)],
        "volume_mm3": round(shape.volume, 2),
        "surface_area_mm2": round(shape.area, 2),
        "center_of_mass_mm": [round(com.X, 2), round(com.Y, 2), round(com.Z, 2)],
        "detected_hole_diameters_mm": hole_diameters_mm,
        "min_hole_clearance_mm": round(min_hole_clearance, 2) if min_hole_clearance is not None else None,
        "dfm_warnings": dfm_warnings,
    }

    if material:
        mat_key = material.lower().strip()
        if mat_key in DENSITIES_G_CM3:
            vol_q = shape.volume * (ureg.mm ** 3)
            density_q = DENSITIES_G_CM3[mat_key] * ureg.gram / (ureg.cm ** 3)
            result["material"] = mat_key
            result["mass_g"] = round((vol_q * density_q).to(ureg.gram).magnitude, 2)
        else:
            result["material_warning"] = f"Unknown material '{material}'; mass skipped."

    return result


if __name__ == "__main__":
    mcp.run()
