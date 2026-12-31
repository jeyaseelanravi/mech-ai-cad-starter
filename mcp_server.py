from pathlib import Path
import math
import pint
from fastmcp import FastMCP
from build123d import (
    Align,
    BuildPart,
    BuildSketch,
    Circle,
    Compound,
    Cylinder,
    GeomType,
    Locations,
    Mode,
    Plane,
    PolarLocations,
    Pos,
    Rectangle,
    RegularPolygon,
    Rot,
    export_step,
    export_stl,
    extrude,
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

ISO_CLEARANCE_HOLES_MM = {
    6.0: 6.6,
    8.0: 8.4,
    10.0: 10.5,
    12.0: 13.0,
}

FASTENER_DENSITY_G_CM3 = 7.87  # Alloy/carbon steel fasteners
GASKET_DENSITY_G_CM3 = 1.25    # Nitrile/neoprene elastomer gasket


def _build_coupling_half(
    flange_od: float,
    hub_od: float,
    half_length: float,
    flange_thickness: float,
    bore_dia: float,
    bolt_circle_dia: float,
    num_bolts: int,
    bolt_hole_dia: float,
    z_flange_start: float,
    z_hub_start: float,
    label: str,
):
    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_flange_start)):
            Circle(flange_od / 2.0)
        extrude(amount=flange_thickness)

        with BuildSketch(Plane.XY.offset(z_hub_start)):
            Circle(hub_od / 2.0)
        extrude(amount=half_length)

        with BuildSketch(Plane.XY.offset(z_hub_start - 1.0)):
            Circle(bore_dia / 2.0)
        extrude(amount=half_length + 2.0, mode=Mode.SUBTRACT)

        with BuildSketch(Plane.XY.offset(z_flange_start - 1.0)):
            with PolarLocations(bolt_circle_dia / 2.0, num_bolts):
                Circle(bolt_hole_dia / 2.0)
        extrude(amount=flange_thickness + 2.0, mode=Mode.SUBTRACT)

    part = bp.part
    part.label = label
    return part


def _build_fastener(
    x: float,
    y: float,
    flange_thickness: float,
    gasket_thickness: float,
    bolt_nominal_dia: float,
    hex_af: float,
    label: str,
):
    head_h = round(0.65 * bolt_nominal_dia, 2)
    nut_h = round(0.80 * bolt_nominal_dia, 2)
    thread_stickout = 3.0
    z_head_start = -flange_thickness - head_h
    z_nut_start = gasket_thickness + flange_thickness
    # Start shank 0.5 mm inside bolt head to guarantee a single watertight solid
    z_shank_start = -flange_thickness - 0.5
    shank_len = (2.0 * flange_thickness) + gasket_thickness + nut_h + thread_stickout + 0.5

    with BuildPart() as bp:
        with BuildSketch(Plane.XY.offset(z_head_start)):
            with Locations((x, y)):
                RegularPolygon(radius=hex_af / 2.0, side_count=6, major_radius=False)
        extrude(amount=head_h)

        with BuildSketch(Plane.XY.offset(z_shank_start)):
            with Locations((x, y)):
                Circle(bolt_nominal_dia / 2.0)
        extrude(amount=shank_len)

        with BuildSketch(Plane.XY.offset(z_nut_start)):
            with Locations((x, y)):
                RegularPolygon(radius=hex_af / 2.0, side_count=6, major_radius=False)
        extrude(amount=nut_h)

    part = bp.part
    part.label = label
    return part


def _extract_bolt_hole_centers(
    part, expected_hole_dia: float, tol: float = 0.05
) -> list[tuple[float, float]]:
    target_r = expected_hole_dia / 2.0
    centers: list[tuple[float, float]] = []
    for face in part.faces():
        if face.geom_type == GeomType.CYLINDER and face.radius is not None:
            if abs(face.radius - target_r) <= tol:
                axis = face.axis_of_rotation
                if axis is not None:
                    pos = axis.position
                    # Exclude central bore at (0, 0) and deduplicate split cylindrical faces
                    if math.hypot(pos.X, pos.Y) > 1.0:
                        if not any(math.hypot(pos.X - cx, pos.Y - cy) < 0.1 for cx, cy in centers):
                            centers.append((pos.X, pos.Y))
    centers.sort(key=lambda pt: math.atan2(pt[1], pt[0]))
    return centers


@mcp.tool
def generate_coupled_assembly(
    flange_od: float = 110.0,
    hub_od: float = 55.0,
    half_length: float = 45.0,
    flange_thickness: float = 14.0,
    bore_a_dia: float = 22.0,
    bore_b_dia: float = 22.0,
    bolt_circle_dia: float = 84.0,
    num_bolts: int = 4,
    bolt_nominal_dia: float = 8.0,
    gasket_thickness: float = 2.0,
    material: str = "ss304",
    output_name: str = "coupled_assembly_mcp",
) -> dict:
    """Generate a mated multi-body flanged coupling assembly with gasket and fasteners.

    Performs analytical DFM checks (including hex-head-to-hub clearance), B-rep bolt-circle
    coaxiality auditing, and 3D solid interference verification before exporting STEP/STL.
    All dimensions are in millimeters (mm). Supported materials: al6061, steel_1018, ss304.
    """
    mat_key = material.lower().strip()
    if mat_key not in DENSITIES_G_CM3:
        return {
            "status": "REJECTED",
            "errors": [f"Unknown material '{material}'. Choose from: {list(DENSITIES_G_CM3)}"],
        }

    # 1. Analytical DFM & Bolt-Circle Safety Gate
    errors = []
    if bore_a_dia <= 0 or bore_b_dia <= 0:
        errors.append("Both shaft bore diameters must be greater than 0 mm.")
    if bolt_nominal_dia < 4.0:
        errors.append(f"Bolt nominal diameter {bolt_nominal_dia} mm is below M4 minimum (4.0 mm).")
    if not (3 <= num_bolts <= 12):
        errors.append(f"Bolt count {num_bolts} must be between 3 and 12.")
    if flange_thickness < 6.0:
        errors.append(f"Flange thickness {flange_thickness} mm is below 6.0 mm minimum.")
    if half_length < flange_thickness + 8.0:
        errors.append(
            f"Half length {half_length} mm must exceed flange thickness + 8.0 mm hub projection "
            f"(min {flange_thickness + 8.0:.1f} mm)."
        )
    if gasket_thickness < 0.0 or gasket_thickness > 20.0:
        errors.append(f"Gasket thickness {gasket_thickness} mm must be between 0.0 and 20.0 mm.")

    max_bore = max(bore_a_dia, bore_b_dia)
    hub_wall = (hub_od - max_bore) / 2.0
    if hub_wall < 4.0:
        errors.append(
            f"Hub wall thickness {hub_wall:.2f} mm around {max_bore} mm bore is below 4.0 mm minimum."
        )

    bolt_hole_dia = ISO_CLEARANCE_HOLES_MM.get(
        round(bolt_nominal_dia, 1), round(bolt_nominal_dia + 0.6, 2)
    )
    hex_af = round(1.6 * bolt_nominal_dia, 2)
    hex_ac = hex_af * 2.0 / math.sqrt(3.0)

    hub_to_head_clearance = (bolt_circle_dia - hub_od) / 2.0 - (hex_ac / 2.0)
    outer_hole_margin = (flange_od - bolt_circle_dia) / 2.0 - (bolt_hole_dia / 2.0)
    outer_head_margin = (flange_od - bolt_circle_dia) / 2.0 - (hex_ac / 2.0)
    bolt_chord = bolt_circle_dia * math.sin(math.pi / max(num_bolts, 3))
    bolt_to_bolt_clearance = bolt_chord - hex_ac

    if hub_to_head_clearance < 2.0:
        errors.append(
            f"Bolt hex head (across-corners {hex_ac:.2f} mm) clashes or lacks wrench clearance "
            f"against {hub_od} mm hub OD (clearance {hub_to_head_clearance:.2f} mm < 2.0 mm). "
            f"Increase bolt_circle_dia or reduce hub_od."
        )
    if outer_hole_margin < 4.0:
        errors.append(
            f"Bolt holes too close to flange OD (edge margin {outer_hole_margin:.2f} mm < 4.0 mm). "
            f"Increase flange_od or reduce bolt_circle_dia."
        )
    if outer_head_margin < 0.0:
        errors.append(
            f"Bolt hex head overhangs flange OD by {abs(outer_head_margin):.2f} mm. "
            f"Increase flange_od or reduce bolt_circle_dia."
        )
    if bolt_to_bolt_clearance < 4.0:
        errors.append(
            f"Adjacent bolt heads are too close (gap {bolt_to_bolt_clearance:.2f} mm < 4.0 mm). "
            f"Reduce num_bolts or increase bolt_circle_dia."
        )

    if errors:
        return {"status": "REJECTED", "errors": errors}

    # 2. Build Multi-Body Assembly (Mating Plane at Z = 0)
    half_a = _build_coupling_half(
        flange_od=flange_od,
        hub_od=hub_od,
        half_length=half_length,
        flange_thickness=flange_thickness,
        bore_dia=bore_a_dia,
        bolt_circle_dia=bolt_circle_dia,
        num_bolts=num_bolts,
        bolt_hole_dia=bolt_hole_dia,
        z_flange_start=-flange_thickness,
        z_hub_start=-half_length,
        label="Driving_Half_A",
    )

    half_b = _build_coupling_half(
        flange_od=flange_od,
        hub_od=hub_od,
        half_length=half_length,
        flange_thickness=flange_thickness,
        bore_dia=bore_b_dia,
        bolt_circle_dia=bolt_circle_dia,
        num_bolts=num_bolts,
        bolt_hole_dia=bolt_hole_dia,
        z_flange_start=gasket_thickness,
        z_hub_start=gasket_thickness,
        label="Driven_Half_B",
    )

    children = [half_a, half_b]

    gasket = None
    if gasket_thickness > 0.0:
        gasket_id = max_bore + 2.0
        with BuildPart() as gp:
            with BuildSketch(Plane.XY):
                Circle(flange_od / 2.0)
                Circle(gasket_id / 2.0, mode=Mode.SUBTRACT)
                with PolarLocations(bolt_circle_dia / 2.0, num_bolts):
                    Circle(bolt_hole_dia / 2.0, mode=Mode.SUBTRACT)
            extrude(amount=gasket_thickness)
        gasket = gp.part
        gasket.label = "Gasket"
        children.append(gasket)

    fasteners = []
    for i in range(num_bolts):
        angle = 2.0 * math.pi * i / num_bolts
        fx = (bolt_circle_dia / 2.0) * math.cos(angle)
        fy = (bolt_circle_dia / 2.0) * math.sin(angle)
        fastener = _build_fastener(
            x=fx,
            y=fy,
            flange_thickness=flange_thickness,
            gasket_thickness=gasket_thickness,
            bolt_nominal_dia=bolt_nominal_dia,
            hex_af=hex_af,
            label=f"Fastener_{i + 1}",
        )
        fasteners.append(fastener)
        children.append(fastener)

    assembly = Compound(label=output_name, children=children)

    # 3. Kernel-Level Bolt-Circle Coaxiality & 3D Interference Verification
    invalid_parts = [c.label for c in children if not c.is_valid]
    if invalid_parts:
        return {
            "status": "FAILED_VERIFICATION",
            "errors": [f"Non-watertight solids detected: {invalid_parts}"],
        }

    holes_a = _extract_bolt_hole_centers(half_a, bolt_hole_dia)
    holes_b = _extract_bolt_hole_centers(half_b, bolt_hole_dia)
    if len(holes_a) != num_bolts or len(holes_b) != num_bolts:
        return {
            "status": "FAILED_VERIFICATION",
            "errors": [
                f"Bolt hole extraction mismatch: expected {num_bolts}, "
                f"found half_a={len(holes_a)}, half_b={len(holes_b)}."
            ],
        }

    max_coaxial_err = max(
        math.hypot(pa[0] - pb[0], pa[1] - pb[1]) for pa, pb in zip(holes_a, holes_b)
    )
    max_bcd_err = max(
        max(abs(math.hypot(px, py) - bolt_circle_dia / 2.0) for px, py in holes_a),
        max(abs(math.hypot(px, py) - bolt_circle_dia / 2.0) for px, py in holes_b),
    )

    clash_detected, clash_pair, clash_vol = assembly.do_children_intersect(tolerance=1e-4)
    has_real_clash = bool(clash_detected and clash_vol > 1e-2)

    if max_coaxial_err > 0.01 or max_bcd_err > 0.01 or has_real_clash:
        pair_labels = [getattr(p, "label", "unknown") for p in clash_pair if p is not None]
        return {
            "status": "FAILED_VERIFICATION",
            "max_coaxial_error_mm": round(max_coaxial_err, 4),
            "max_bcd_error_mm": round(max_bcd_err, 4),
            "clash_detected": has_real_clash,
            "clashing_parts": pair_labels,
            "clash_volume_mm3": round(float(clash_vol), 4),
        }

    # 4. Unit-Safe BOM Mass Calculation (pint)
    def _mass_g(volume_mm3: float, density_g_cm3: float) -> float:
        vol_q = volume_mm3 * (ureg.mm ** 3)
        dens_q = density_g_cm3 * ureg.gram / (ureg.cm ** 3)
        return round((vol_q * dens_q).to(ureg.gram).magnitude, 2)

    mat_density = DENSITIES_G_CM3[mat_key]
    mass_a = _mass_g(half_a.volume, mat_density)
    mass_b = _mass_g(half_b.volume, mat_density)
    mass_gasket = _mass_g(gasket.volume, GASKET_DENSITY_G_CM3) if gasket is not None else 0.0
    mass_fasteners = _mass_g(sum(f.volume for f in fasteners), FASTENER_DENSITY_G_CM3)
    total_mass = round(mass_a + mass_b + mass_gasket + mass_fasteners, 2)

    # 5. Export Multi-Body STEP Assembly + Preview STL
    step_file = f"{output_name}.step"
    stl_file = f"{output_name}.stl"
    export_step(assembly, step_file)
    export_stl(assembly, stl_file)

    bbox = assembly.bounding_box()
    return {
        "status": "PASS",
        "material": mat_key,
        "assembly_bounding_box_mm": [
            round(bbox.size.X, 2),
            round(bbox.size.Y, 2),
            round(bbox.size.Z, 2),
        ],
        "bolt_circle_audit": {
            "bolt_hole_dia_mm": bolt_hole_dia,
            "holes_half_a": len(holes_a),
            "holes_half_b": len(holes_b),
            "max_coaxial_error_mm": round(max_coaxial_err, 4),
            "max_bcd_error_mm": round(max_bcd_err, 4),
            "hub_to_hex_head_clearance_mm": round(hub_to_head_clearance, 2),
            "aligned": True,
        },
        "interference_audit": {
            "clash_detected": False,
            "clash_volume_mm3": 0.0,
            "checked_components": len(children),
        },
        "bom_mass_g": {
            "driving_half_a": mass_a,
            "driven_half_b": mass_b,
            "gasket": mass_gasket,
            "fasteners_total": mass_fasteners,
            "assembly_total": total_mass,
        },
        "files": [step_file, stl_file],
    }

if __name__ == "__main__":
    mcp.run()
