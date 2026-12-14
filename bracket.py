import math
import pint
from build123d import (
    Align,
    BuildPart,
    BuildSketch,
    Cylinder,
    Locations,
    Mode,
    Plane,
    Pos,
    Rectangle,
    Rot,
    export_step,
    export_stl,
    extrude,
)

# 1. Parametric dimensions (mm)
LENGTH = 80.0
WIDTH = 50.0
HEIGHT = 50.0
THICKNESS = 8.0
BASE_HOLE_DIA = 6.6  # M6 clearance
BORE_DIA = 16.0      # Central flange bore

# 2. Build L-bracket solid
with BuildPart() as bp:
    with BuildSketch(Plane.XZ):
        Rectangle(LENGTH, THICKNESS, align=(Align.MIN, Align.MIN))
        Rectangle(THICKNESS, HEIGHT, align=(Align.MIN, Align.MIN))
    extrude(amount=WIDTH / 2, both=True)

    # Two M6 base mounting holes
    with Locations((50.0, -14.0, THICKNESS / 2), (50.0, 14.0, THICKNESS / 2)):
        Cylinder(radius=BASE_HOLE_DIA / 2, height=THICKNESS + 2, mode=Mode.SUBTRACT)

    # Central bore through the vertical flange
    with Locations(Pos(THICKNESS / 2, 0.0, 30.0) * Rot(0, 90, 0)):
        Cylinder(radius=BORE_DIA / 2, height=THICKNESS + 2, mode=Mode.SUBTRACT)

bracket = bp.part

# 3. Deterministic geometry verification (the AI-CAD safety gate)
bbox = bracket.bounding_box()
gross_vol = (LENGTH * THICKNESS + (HEIGHT - THICKNESS) * THICKNESS) * WIDTH
hole_vol = (2 * math.pi * (BASE_HOLE_DIA / 2) ** 2 * THICKNESS) + (
    math.pi * (BORE_DIA / 2) ** 2 * THICKNESS
)
expected_vol = gross_vol - hole_vol

assert bracket.is_valid, "FAIL: Solid is not watertight/valid"
assert abs(bbox.size.X - LENGTH) < 1e-3, f"FAIL: X size {bbox.size.X}"
assert abs(bbox.size.Y - WIDTH) < 1e-3, f"FAIL: Y size {bbox.size.Y}"
assert abs(bbox.size.Z - HEIGHT) < 1e-3, f"FAIL: Z size {bbox.size.Z}"
assert abs(bracket.volume - expected_vol) < 1e-1, (
    f"FAIL: Volume {bracket.volume:.2f} != {expected_vol:.2f}"
)

# 4. Unit-safe mass check (Aluminum 6061-T6)
ureg = pint.UnitRegistry()
vol_q = bracket.volume * (ureg.mm ** 3)
density = 2.70 * ureg.gram / (ureg.cm ** 3)
mass_g = (vol_q * density).to(ureg.gram)

# 5. Export industrial STEP + browser-previewable STL
export_step(bracket, "bracket_v1.step")
export_stl(bracket, "bracket_v1.stl")

print("PASS: All geometry and physics checks succeeded!")
print(f"Bounding Box : {bbox.size.X:.1f} x {bbox.size.Y:.1f} x {bbox.size.Z:.1f} mm")
print(f"Volume       : {bracket.volume:.2f} mm^3 (expected {expected_vol:.2f} mm^3)")
print(f"Mass (6061)  : {mass_g:.2f}")
print("Exported     : bracket_v1.step, bracket_v1.stl")