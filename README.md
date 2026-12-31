# mech-ai-cad-starter

**Deterministic Headless CAD & DFM Self-Healing Pipeline via FastMCP, `build123d`, and Local LLMs**

An open-source Model Context Protocol (MCP) server and local agentic harness for parametric mechanical design. Built on a strict engineering separation of concerns: **AI agents reason over design parameters, deterministic B-rep kernels compute geometry, and automated physics/DFM gates decide pass or fail** before any `.STEP` file is released.

---

## System Architecture

```mermaid
flowchart LR
    A["AI Agent / MCP Client<br/>(Ollama Qwen3 · Cline · Antigravity)"] -->|"JSON-RPC Tool Call"| B["FastMCP CAD Server<br/>(mcp_server.py)"]
    B --> C{"Stage 1: Analytical<br/>DFM Pre-Gate"}
    C -->|"REJECTED + Exact Clearance Errors"| A
    C -->|"PASS"| D["Stage 2: Headless B-Rep Kernel<br/>(build123d / OpenCASCADE)"]
    D --> E{"Stage 3: Kernel & Physics Audit<br/>(Coaxiality · 3D Clash · Pint Mass)"}
    E -->|"FAILED_VERIFICATION"| A
    E -->|"PASS"| F["Verified Artifacts<br/>(.STEP Assembly · .STL · BOM JSON)"]
```

### Why Deterministic Guardrails Matter
* **Zero silent geometry failures:** Wall thickness, edge margins, bore clearances, and hex-head-to-hub wrench clearances are validated analytically before invoking the CAD kernel.
* **Kernel-level assembly auditing:** Multi-body assemblies extract cylindrical bolt-hole axes directly from generated OpenCASCADE faces to verify coaxial alignment (`<= 0.01 mm`) and run 3D solid intersection checks (`do_children_intersect`) to guarantee `0.0 mm³` volumetric clash.
* **Unit-safe mass properties:** All volumetric-to-mass conversions use `pint` dimensional analysis (`mm³ × g/cm³ -> g`) to eliminate silent unit-mismatch bugs.
* **Zero-quota local self-healing loop:** `local_cad_agent.py` connects a local Ollama model (`qwen3:1.7b`) to the MCP server in a 5-turn feedback loop—reading structured DFM rejections, correcting dimensions automatically, and converging to verified `.STEP` exports without external API spend.

---

## Exposed MCP Toolbox (`mcp_server.py`)

| MCP Tool | Scope | Automated Engineering & DFM Checks | Exports |
| :--- | :--- | :--- | :--- |
| `generate_l_bracket` | Parametric machined L-bracket | Min wall thickness (`>= 3.0 mm`), hole-to-edge & hole-to-hole webs, flange bore margins, analytical vs. B-rep volume check, `pint` mass | `.step`, `.stl` |
| `generate_flanged_coupling` | Single-half flanged shaft coupling | Hub wall thickness, flange proportions, ISO bolt clearance holes, watertight B-rep & mass verification | `.step`, `.stl` |
| `inspect_step_model` | Independent `.STEP` geometry auditor | Imports neutral `.STEP` files to audit center of mass (CoM), bounding box, volume, and minimum feature clearances | Audit JSON |
| `generate_coupled_assembly` | 7+ body mated shaft coupling assembly (2 halves, gasket, ISO hex fasteners) | Analytical hub-to-hex-head wrench clearance (`>= 2.0 mm`), bolt-to-bolt spacing, B-rep coaxiality extraction (`0.0 mm` err), 3D solid interference check (`0.0 mm³`), multi-material BOM mass breakdown | Multi-body `.step`, `.stl` |

---

## Verified Build Benchmarks & 3D Previews

*(Click any `.stl` file below to rotate and inspect the code-generated geometry in GitHub's built-in 3D viewer. Exported `.step` assemblies retain labeled component trees in FreeCAD 1.1+ and SOLIDWORKS.)*

| Artifact | Material | Key Envelope / Specs | Verification Result | Verified Mass | 3D Preview |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **L-Bracket (`bracket_v1`)** | Al 6061-T6 | `80 × 50 × 50 mm`, 8 mm wall, 2× M6 + Ø16 mm bore | Watertight B-rep, `46,644.11 mm³` exact match | `125.94 g` | [bracket_v1.stl](./bracket_v1.stl) |
| **Heavy L-Bracket (`bracket_steel_v2`)** | Steel 1018 | `100 × 60 × 70 mm`, 10 mm wall | Passed FastMCP DFM gate, `93,305.14 mm³` | `734.31 g` | [bracket_steel_v2.stl](./bracket_steel_v2.stl) |
| **Flanged Coupling (`coupling_mcp`)** | SS 304 | `Ø110 × 45 mm`, Ø22 mm bore, 4× Ø8.4 mm bolts | Audited via `inspect_step_model`: CoM `[0.0, 0.0, 13.94] mm`, `9.8 mm` min clearance | `1,304.21 g` | [coupling_mcp.stl](./coupling_mcp.stl) |
| **Mated Reducer Coupling Assembly (`coupled_assembly_mcp`)** | SS 304 + Elastomer + Steel Fasteners | `110 × 110 × 92 mm`, Ø22 / Ø25 mm bores, 2 mm gasket, 4× M8 bolts on Ø84 mm BCD | **7 components audited**: `0.0 mm` coaxial error, `7.11 mm` wrench clearance, `0.0 mm³` clash | `3,069.74 g` total *(Half A: 1,491.90 g, Half B: 1,452.04 g, Gasket: 21.77 g, Fasteners: 104.03 g)* | [coupled_assembly_mcp.stl](./coupled_assembly_mcp.stl) |

---

## Proof of Verification: Catching a Real Assembly Clash

Even when a bolt hole clears a hub wall, the **hex head across-corners diameter** can clash during wrenching. Passing a tight `66.0 mm` bolt circle on a `55.0 mm` hub triggers an immediate structured rejection before geometry generation:

```json
{
  "status": "REJECTED",
  "errors": [
    "Bolt hex head (across-corners 14.78 mm) clashes or lacks wrench clearance against 55.0 mm hub OD (clearance -1.89 mm < 2.0 mm). Increase bolt_circle_dia or reduce hub_od."
  ]
}
```

Adjusting `bolt_circle_dia` to `84.0 mm` passes all three verification gates:

```json
{
  "status": "PASS",
  "material": "ss304",
  "assembly_bounding_box_mm": [110.0, 110.0, 92.0],
  "bolt_circle_audit": {
    "bolt_hole_dia_mm": 8.4,
    "holes_half_a": 4,
    "holes_half_b": 4,
    "max_coaxial_error_mm": 0.0,
    "max_bcd_error_mm": 0.0,
    "hub_to_hex_head_clearance_mm": 7.11,
    "aligned": true
  },
  "interference_audit": {
    "clash_detected": false,
    "clash_volume_mm3": 0.0,
    "checked_components": 7
  },
  "bom_mass_g": {
    "driving_half_a": 1491.9,
    "driven_half_b": 1452.04,
    "gasket": 21.77,
    "fasteners_total": 104.03,
    "assembly_total": 3069.74
  }
}
```

---

## Quickstart (GitHub Codespaces or Linux)

This repository includes a `.devcontainer/devcontainer.json` configuration for reproducible headless CAD execution with OpenCASCADE (`libgl1`), `build123d`, `pint`, `fastmcp`, and `git-lfs`.

```bash
# 1. Install Python dependencies (OpenGL libs pre-configured in devcontainer)
pip install -r requirements.txt

# 2. Run single-part FastMCP tests (L-bracket PASS + DFM REJECT)
python3 test_mcp.py

# 3. Run multi-body assembly & clash-detection audit
python3 test_assembly_mcp.py

# 4. Run the local Ollama self-healing CAD agent (requires ollama serve + qwen3:1.7b)
python3 local_cad_agent.py
```

---

## Roadmap
- [x] Headless parametric B-rep generation & `pint` mass verification (`build123d`)
- [x] FastMCP tool server with deterministic DFM pre-gates & `.STEP` geometry auditing
- [x] Multi-turn local LLM self-healing CAD loop (`Ollama` + `Qwen3`)
- [x] Multi-body assembly builder with coaxiality and 3D volumetric clash verification
- [ ] Commercial SOLIDWORKS API (`pywin32` / C#) batch automation bridge with cycle-time benchmarks
- [ ] Interactive browser UI (FastAPI + live 3D STL preview + DFM report card)