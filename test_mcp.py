import asyncio
from fastmcp import Client
from mcp_server import mcp


async def main():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        print("Exposed MCP Tools:", [t.name for t in tools])

        print("\n--- Test 1: Valid Steel 1018 Bracket ---")
        res_ok = await client.call_tool(
            "generate_l_bracket",
            {
                "length": 100.0,
                "width": 60.0,
                "height": 70.0,
                "thickness": 10.0,
                "material": "steel_1018",
                "output_name": "bracket_steel_v2",
            },
        )
        print(getattr(res_ok, "data", res_ok.content[0].text))

        print("\n--- Test 2: Invalid DFM Dimensions (Should Reject) ---")
        res_bad = await client.call_tool(
            "generate_l_bracket",
            {
                "length": 60.0,
                "width": 40.0,
                "height": 30.0,
                "thickness": 2.0,
                "bore_dia": 25.0,
            },
        )
        print(getattr(res_bad, "data", res_bad.content[0].text))


if __name__ == "__main__":
    asyncio.run(main())
