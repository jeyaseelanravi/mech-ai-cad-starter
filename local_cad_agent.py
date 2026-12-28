import asyncio
import json
from pathlib import Path
from fastmcp import Client
from openai import AsyncOpenAI


async def run_local_cad_agent(user_prompt: str) -> None:
    llm = AsyncOpenAI(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
    )

    async with Client(Path("mcp_server.py")) as mcp_client:
        mcp_tools = await mcp_client.list_tools()
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": t.inputSchema,
                },
            }
            for t in mcp_tools
        ]

        response = await llm.chat.completions.create(
            model="qwen3:1.7b",
            messages=[
                {
                    "role": "system",
                    "content": "You are a mechanical CAD automation assistant. Call the provided MCP tool to generate and validate the requested 3D part.",
                },
                {"role": "user", "content": user_prompt},
            ],
            tools=openai_tools,
            tool_choice="auto",
        )

        msg = response.choices[0].message
        if not msg.tool_calls:
            print("Model response (no tool called):", msg.content)
            return

        for call in msg.tool_calls:
            args = json.loads(call.function.arguments)
            print(f"Calling MCP tool: {call.function.name}({args})")
            result = await mcp_client.call_tool(call.function.name, args)
            print("MCP Tool Output:\n", result)


if __name__ == "__main__":
    prompt = (
        "Generate an aluminum_6061 L-bracket with base hole diameter 6.6 mm, "
        "flange bore diameter 16.0 mm, and output name 'bracket_local_v3'."
    )
    asyncio.run(run_local_cad_agent(prompt))
