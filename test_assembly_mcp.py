import asyncio
from fastmcp import Client
from mcp_server import mcp


async def main():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        print("Exposed MCP Tools:", [t.name for t in tools])

        print("\n--- Test 1: Valid SS304 Mated Reducer Coupling Assembly ---")
        res_ok = await client.call_tool(
            "generate_coupled_assembly",
            {
                "flange_od": 110.0,
                "hub_od": 55.0,
                "half_length": 45.0,
                "flange_thickness": 14.0,
                "bore_a_dia": 22.0,
                "bore_b_dia": 25.0,
                "bolt_circle_dia": 84.0,
                "num_bolts": 4,
                "bolt_nominal_dia": 8.0,
                "gasket_thickness": 2.0,
                "material": "ss304",
                "output_name": "coupled_assembly_mcp",
            },
        )
        print(getattr(res_ok, "data", res_ok.content[0].text))

        print("\n--- Test 2: Invalid Bolt Circle (Hex Head Clashes With Hub) ---")
        res_bad = await client.call_tool(
            "generate_coupled_assembly",
            {
                "flange_od": 110.0,
                "hub_od": 55.0,
                "bolt_circle_dia": 66.0,
                "num_bolts": 4,
                "bolt_nominal_dia": 8.0,
                "material": "ss304",
            },
        )
        print(getattr(res_bad, "data", res_bad.content[0].text))


if __name__ == "__main__":
    asyncio.run(main())