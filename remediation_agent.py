import sys
import argparse
import asyncio
from google.antigravity import Agent, LocalAgentConfig
from google.antigravity.hooks import policy

async def run_agent(error_log_path, workspace_path, model_name):
    try:
        with open(error_log_path, 'r') as f:
            error_content = f.read()
    except Exception as e:
        print(f"Failed to read error log: {e}")
        sys.exit(1)

    system_instruction = (
        "You are an automated breaking-change remediation agent. "
        "Your task is to read the error log, find the failing frontend components, "
        "rewrite the code to fix syntax changes from dependency updates, and save the files."
    )

    # Safety Policy: Restrict run_command to a specific whitelist of commands
    allowed_commands = [
        "npm install",
        "npm run build",
        "eslint",
        "npx eslint"
    ]

    def check_command(args) -> bool:
        cmd = args.get("CommandLine", "").strip()
        # Returns True to trigger deny if the command is NOT in the whitelist
        return not (cmd in allowed_commands or cmd.startswith("npm install "))

    policies = [
        # Deny run_command if it's not one of our allowed commands
        policy.deny("run_command", when=check_command, name="restrict_commands"),
        # Allow all other tools (file tools will be restricted to workspace below)
        policy.allow_all()
    ]

    # Configure the agent
    # Setting `workspaces=[workspace_path]` automatically restricts file system operations
    # to the workspace folder by prepending the `policy.workspace_only()` hooks.
    config = LocalAgentConfig(
        model=model_name,
        system_instructions=system_instruction,
        policies=policies,
        workspaces=[workspace_path]
    )

    prompt = f"Please fix the following build errors:\n\n{error_content}"

    print("Running remediation agent...")
    try:
        # Agent uses async context manager
        async with Agent(config=config) as agent:
            response = await agent.chat(prompt)
            print("Agent run completed successfully.")
            print(await response.text())
    except asyncio.TimeoutError:
        print("Error: Agent run timed out.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: Agent run failed: {e}")
        sys.exit(1)

def main():
    parser = argparse.ArgumentParser(description="Breaking-Change Remediation Agent")
    parser.add_argument("--error-log", required=True, help="Path to the error log file")
    parser.add_argument("--workspace", default=".", help="Local workspace directory")
    parser.add_argument("--model", default="gemini-3.5-flash", help="Gemini model name (e.g. gemini-1.5-flash)")
    args = parser.parse_args()

    asyncio.run(run_agent(args.error_log, args.workspace, args.model))

if __name__ == "__main__":
    main()
