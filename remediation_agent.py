import sys
import argparse
from google.antigravity import Agent, LocalAgentConfig
from google.antigravity.tools import FileSystem, BashExecution

def main():
    parser = argparse.ArgumentParser(description="Breaking-Change Remediation Agent")
    parser.add_argument("--error-log", required=True, help="Path to the error log file")
    parser.add_argument("--workspace", default=".", help="Local workspace directory")
    args = parser.parse_args()

    try:
        with open(args.error_log, 'r') as f:
            error_content = f.read()
    except Exception as e:
        print(f"Failed to read error log: {e}")
        sys.exit(1)

    system_instruction = (
        "You are an automated breaking-change remediation agent. "
        "Your task is to read the error log, find the failing frontend components, "
        "rewrite the code to fix syntax changes from dependency updates, and save the files."
    )

    # Configure strictly limited tools restricting file access and bash execution
    fs_tool = FileSystem(allowed_paths=[args.workspace])
    bash_tool = BashExecution(
        allowed_commands=[
            "npm install",
            "npm run build",
            "eslint",
            "npx eslint"
        ]
    )

    config = LocalAgentConfig(
        model="gemini-3.5-flash",
        system_instruction=system_instruction,
        tools=[fs_tool, bash_tool]
    )

    agent = Agent(config=config)

    prompt = f"Please fix the following build errors:\n\n{error_content}"

    print("Running remediation agent...")
    try:
        response = agent.run(prompt)
        print("Agent run completed successfully.")
        print(response)
    except TimeoutError:
        print("Error: Agent run timed out.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: Agent run failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
