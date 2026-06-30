import os
import sys
import json
import asyncio
import logging
import webbrowser
import httpx
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Create FastAPI app
app = FastAPI(title="Breaking-Change Remediation GUI")

# Setup static directory
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

class RemediateRequest(BaseModel):
    error_log: str
    workspace: str
    provider: str
    api_key: str
    model: str

# In-memory queue to capture logs for streaming
log_queue = asyncio.Queue()

class QueueLoggingHandler(logging.Handler):
    def __init__(self, loop):
        super().__init__()
        self.loop = loop

    def emit(self, record):
        msg = self.format(record)
        # Safely push log to the queue from any thread/task
        self.loop.call_soon_threadsafe(log_queue.put_nowait, msg)

@app.get("/")
async def read_index():
    return FileResponse("static/index.html")

# Raw HTTP client logic for OpenAI
async def run_openai_remediation(request: RemediateRequest, yield_log):
    headers = {
        "Authorization": f"Bearer {request.api_key}",
        "Content-Type": "application/json"
    }
    client = httpx.AsyncClient(timeout=60.0)

    try:
        await yield_log("Analyzing error log to find relevant files...")
        
        # Step 1: Identify files
        system_prompt = (
            "You are a Senior Developer. Analyze the error log and return a JSON list of files "
            "(relative paths from the workspace root) that need to be read/modified to fix the build error. "
            "Return ONLY a JSON array, e.g. [\"src/App.jsx\"]."
        )
        
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json={
                "model": request.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Workspace structure: (look in local files)\nError log:\n{request.error_log}"}
                ],
                "temperature": 0.1
            }
        )
        
        if response.status_code != 200:
            raise Exception(f"OpenAI API error: {response.text}")

        res_data = response.json()
        raw_files = res_data["choices"][0]["message"]["content"].strip()
        
        # Clean markdown formatting if present
        if raw_files.startswith("```json"):
            raw_files = raw_files.split("```json")[1].split("```")[0].strip()
        elif raw_files.startswith("```"):
            raw_files = raw_files.split("```")[1].split("```")[0].strip()

        try:
            files_to_fix = json.loads(raw_files)
        except Exception:
            # Fallback regex search or standard check
            files_to_fix = []
            for word in raw_files.replace("[", "").replace("]", "").replace('"', '').split(","):
                w = word.strip()
                if w: files_to_fix.append(w)

        await yield_log(f"Identified files to inspect: {files_to_fix}")

        # Read files
        file_contents = {}
        for file_rel in files_to_fix:
            file_abs = os.path.join(request.workspace, file_rel)
            if os.path.exists(file_abs):
                with open(file_abs, "r", encoding="utf-8") as f:
                    file_contents[file_rel] = f.read()
                await yield_log(f"Read file: {file_rel} ({len(file_contents[file_rel])} bytes)")
            else:
                await yield_log(f"Warning: file not found: {file_rel}")

        if not file_contents:
            raise Exception("No files could be found to modify based on the error log.")

        # Step 2: Refactor files
        await yield_log("Sending file content to OpenAI for refactoring...")
        
        refactor_system = (
            "You are a Senior Frontend Developer. Fix the breaking changes in the files provided. "
            "Return a JSON object where the keys are the relative file paths and the values are the complete, "
            "updated file contents. Return ONLY the JSON block. Do not include markdown code block syntax."
        )
        
        prompt_content = f"Error Log:\n{request.error_log}\n\nFiles Content:\n"
        for path, content in file_contents.items():
            prompt_content += f"--- FILE: {path} ---\n{content}\n\n"

        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers=headers,
            json={
                "model": request.model,
                "messages": [
                    {"role": "system", "content": refactor_system},
                    {"role": "user", "content": prompt_content}
                ],
                "temperature": 0.2
            }
        )

        if response.status_code != 200:
            raise Exception(f"OpenAI API error: {response.text}")

        res_data = response.json()
        raw_fix = res_data["choices"][0]["message"]["content"].strip()

        # Clean JSON blocks
        if raw_fix.startswith("```json"):
            raw_fix = raw_fix.split("```json")[1].split("```")[0].strip()
        elif raw_fix.startswith("```"):
            raw_fix = raw_fix.split("```")[1].split("```")[0].strip()

        fix_data = json.loads(raw_fix)
        
        # Step 3: Write files back
        for rel_path, new_code in fix_data.items():
            abs_path = os.path.join(request.workspace, rel_path)
            # Create directories if missing
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, "w", encoding="utf-8") as f:
                f.write(new_code)
            await yield_log(f"Successfully remediated: {rel_path}")

    finally:
        await client.aclose()

# Raw HTTP client logic for Anthropic
async def run_anthropic_remediation(request: RemediateRequest, yield_log):
    headers = {
        "x-api-key": request.api_key,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json"
    }
    client = httpx.AsyncClient(timeout=60.0)

    try:
        await yield_log("Analyzing error log to find relevant files...")
        
        # Step 1: Identify files
        system_prompt = (
            "You are a Senior Developer. Analyze the error log and return a JSON list of files "
            "(relative paths from the workspace root) that need to be read/modified to fix the build error. "
            "Return ONLY a JSON array, e.g. [\"src/App.jsx\"]."
        )
        
        response = await client.post(
            "https://api.openai.com/v1/messages",
            headers=headers,
            json={
                "model": request.model,
                "max_tokens": 1000,
                "system": system_prompt,
                "messages": [
                    {"role": "user", "content": f"Workspace structure: (look in local files)\nError log:\n{request.error_log}"}
                ],
                "temperature": 0.1
            }
        )
        
        if response.status_code != 200:
            raise Exception(f"Anthropic API error: {response.text}")

        res_data = response.json()
        raw_files = res_data["content"][0]["text"].strip()
        
        if raw_files.startswith("```json"):
            raw_files = raw_files.split("```json")[1].split("```")[0].strip()
        elif raw_files.startswith("```"):
            raw_files = raw_files.split("```")[1].split("```")[0].strip()

        try:
            files_to_fix = json.loads(raw_files)
        except Exception:
            files_to_fix = []
            for word in raw_files.replace("[", "").replace("]", "").replace('"', '').split(","):
                w = word.strip()
                if w: files_to_fix.append(w)

        await yield_log(f"Identified files to inspect: {files_to_fix}")

        # Read files
        file_contents = {}
        for file_rel in files_to_fix:
            file_abs = os.path.join(request.workspace, file_rel)
            if os.path.exists(file_abs):
                with open(file_abs, "r", encoding="utf-8") as f:
                    file_contents[file_rel] = f.read()
                await yield_log(f"Read file: {file_rel} ({len(file_contents[file_rel])} bytes)")
            else:
                await yield_log(f"Warning: file not found: {file_rel}")

        if not file_contents:
            raise Exception("No files could be found to modify based on the error log.")

        # Step 2: Refactor files
        await yield_log("Sending file content to Anthropic for refactoring...")
        
        refactor_system = (
            "You are a Senior Frontend Developer. Fix the breaking changes in the files provided. "
            "Return a JSON object where the keys are the relative file paths and the values are the complete, "
            "updated file contents. Return ONLY the JSON block. Do not include markdown code block syntax."
        )
        
        prompt_content = f"Error Log:\n{request.error_log}\n\nFiles Content:\n"
        for path, content in file_contents.items():
            prompt_content += f"--- FILE: {path} ---\n{content}\n\n"

        response = await client.post(
            "https://api.openai.com/v1/messages",
            headers=headers,
            json={
                "model": request.model,
                "max_tokens": 4000,
                "system": refactor_system,
                "messages": [
                    {"role": "user", "content": prompt_content}
                ],
                "temperature": 0.2
            }
        )

        if response.status_code != 200:
            raise Exception(f"Anthropic API error: {response.text}")

        res_data = response.json()
        raw_fix = res_data["content"][0]["text"].strip()

        if raw_fix.startswith("```json"):
            raw_fix = raw_fix.split("```json")[1].split("```")[0].strip()
        elif raw_fix.startswith("```"):
            raw_fix = raw_fix.split("```")[1].split("```")[0].strip()

        fix_data = json.loads(raw_fix)
        
        # Step 3: Write files back
        for rel_path, new_code in fix_data.items():
            abs_path = os.path.join(request.workspace, rel_path)
            os.makedirs(os.path.dirname(abs_path), exist_ok=True)
            with open(abs_path, "w", encoding="utf-8") as f:
                f.write(new_code)
            await yield_log(f"Successfully remediated: {rel_path}")

    finally:
        await client.aclose()

# Antigravity Agent logic for Gemini
async def run_gemini_remediation(request: RemediateRequest, yield_log):
    # Set the key in environment variable for the SDK to read
    os.environ["GEMINI_API_KEY"] = request.api_key

    from google.antigravity import Agent, LocalAgentConfig
    from google.antigravity.hooks import policy

    # Restrict run_command safety policy
    allowed_commands = ["npm install", "npm run build", "eslint", "npx eslint"]
    def check_command(args) -> bool:
        cmd = args.get("CommandLine", "").strip()
        return not (cmd in allowed_commands or cmd.startswith("npm install "))

    policies = [
        policy.deny("run_command", when=check_command, name="restrict_commands"),
        policy.allow_all()
    ]

    config = LocalAgentConfig(
        model=request.model,
        system_instructions=(
            "You are an automated breaking-change remediation agent. "
            "Your task is to read the error log, find the failing frontend components, "
            "rewrite the code to fix syntax changes from dependency updates, and save the files."
        ),
        policies=policies,
        workspaces=[request.workspace]
    )

    prompt = f"Please fix the following build errors:\n\n{request.error_log}"

    # Setup the logger capturing for the queue
    loop = asyncio.get_running_loop()
    handler = QueueLoggingHandler(loop)
    handler.setFormatter(logging.Formatter("[Antigravity] %(message)s"))
    
    ag_logger = logging.getLogger("google.antigravity")
    ag_logger.addHandler(handler)
    ag_logger.setLevel(logging.INFO)

    try:
        await yield_log("Starting Antigravity Agent...")
        async with Agent(config=config) as agent:
            response = await agent.chat(prompt)
            await yield_log("Agent run completed successfully.")
            await yield_log(await response.text())
    finally:
        ag_logger.removeHandler(handler)

@app.post("/api/remediate")
async def remediate(req: RemediateRequest):
    # Drain the log queue first
    while not log_queue.empty():
        log_queue.get_nowait()

    async def event_generator():
        async def yield_log(message: str):
            payload = json.dumps({"log": message})
            await log_queue.put(payload)

        # Start the remediation process in a background task
        if req.provider == "gemini":
            remediate_task = asyncio.create_task(run_gemini_remediation(req, yield_log))
        elif req.provider == "openai":
            remediate_task = asyncio.create_task(run_openai_remediation(req, yield_log))
        elif req.provider == "anthropic":
            remediate_task = asyncio.create_task(run_anthropic_remediation(req, yield_log))
        else:
            await yield_log(f"Error: Unknown provider: {req.provider}")
            yield f"data: {json.dumps({'error': 'Unknown provider'})}\n\n"
            return

        # Poll the queue and yield data to the EventSource
        while not remediate_task.done() or not log_queue.empty():
            try:
                # Wait for logs from the queue
                log_data = await asyncio.wait_for(log_queue.get(), timeout=0.5)
                yield f"data: {log_data}\n\n"
            except asyncio.TimeoutError:
                # Send a keep-alive heartbeat if there are no logs
                yield "data: {}\n\n"

        # Check for task completion status
        try:
            await remediate_task
            yield f"data: {json.dumps({'status': 'success', 'message': 'Remediation completed successfully!'})}\n\n"
        except Exception as e:
            error_msg = f"Remediation failed: {str(e)}"
            yield f"data: {json.dumps({'status': 'error', 'message': error_msg})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

def main():
    import uvicorn
    # Automatically open the browser to the web app
    port = 8000
    
    # Simple check to open browser
    def open_browser():
        webbrowser.open(f"http://localhost:{port}")

    # Set up uvicorn to run our FastAPI server
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # Schedule the browser open shortly after startup
    loop.call_later(1.5, open_browser)
    
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info")
    server = uvicorn.Server(config)
    loop.run_until_complete(server.serve())

if __name__ == "__main__":
    main()
