import asyncio
import json
from pathlib import Path
from fastmcp import Client
from openai import AsyncOpenAI


async def run_local_cad_agent(user_prompt: str, max_turns: int = 5) -> None:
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
                    "parameters": t.input_schema,
                },
            }
            for t in mcp_tools
        ]

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a mechanical CAD automation assistant. Call the provided MCP tool "
                    "to generate and validate 3D parts. If a tool returns REJECTED with errors, "
                    "fix the arguments based on the error message (DECREASE hole or bore diameters when margin or web clearance is too small; INCREASE thickness when below minimum wall) and call the tool again."
                ),
            },
            {"role": "user", "content": user_prompt},
        ]

        for turn in range(1, max_turns + 1):
            response = await llm.chat.completions.create(
                model="qwen3:1.7b",
                messages=messages,
                tools=openai_tools,
                tool_choice="auto",
                extra_body={"think": False},
            )

            msg = response.choices[0].message
            messages.append(msg.model_dump(exclude_none=True))

            if not msg.tool_calls:
                print(f"\n[Turn {turn}] Agent finished:\n{msg.content}")
                return

            for call in msg.tool_calls:
                args = json.loads(call.function.arguments)
                print(f"[Turn {turn}] Calling {call.function.name}({args})")
                result = await mcp_client.call_tool(call.function.name, args)
                tool_output = result.content[0].text if result.content else str(result)
                print(f"[Turn {turn}] MCP Output: {tool_output}")

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": tool_output,
                    }
                )


if __name__ == "__main__":
    prompt = (
        "Generate an aluminum_6061 L-bracket with base hole diameter 6.6 mm, "
        "flange bore diameter 16.0 mm, and output name 'bracket_local_v3'."
    )
    asyncio.run(run_local_cad_agent(prompt))
