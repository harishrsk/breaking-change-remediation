const modelsByProvider = {
    gemini: [
        { value: "gemini-3.5-flash", text: "gemini-3.5-flash (Default)" },
        { value: "gemini-1.5-flash", text: "gemini-1.5-flash" },
        { value: "gemini-1.5-pro", text: "gemini-1.5-pro" }
    ],
    openai: [
        { value: "gpt-4o", text: "gpt-4o" },
        { value: "gpt-4o-mini", text: "gpt-4o-mini" },
        { value: "o1-mini", text: "o1-mini" }
    ],
    anthropic: [
        { value: "claude-3-5-sonnet-latest", text: "Claude 3.5 Sonnet" },
        { value: "claude-3-5-haiku-latest", text: "Claude 3.5 Haiku" },
        { value: "claude-3-opus-latest", text: "Claude 3 Opus" }
    ]
};

document.addEventListener("DOMContentLoaded", () => {
    const providerSelect = document.getElementById("provider");
    const modelSelect = document.getElementById("model");
    const apiKeyInput = document.getElementById("api_key");
    const workspaceInput = document.getElementById("workspace");
    const errorLogTextarea = document.getElementById("error-log");
    const btnRemediate = document.getElementById("btn-remediate");
    const consoleOutput = document.getElementById("console-output");
    const statusBadge = document.getElementById("status-badge");
    const dropZone = document.getElementById("drop-zone");
    const fileInput = document.getElementById("file-input");

    // Populate models on provider change
    function updateModels() {
        const provider = providerSelect.value;
        const models = modelsByProvider[provider] || [];
        modelSelect.innerHTML = "";
        models.forEach(m => {
            const option = document.createElement("option");
            option.value = m.value;
            option.textContent = m.text;
            modelSelect.appendChild(option);
        });

        // Set default placeholder for API key based on provider
        if (provider === "gemini") {
            apiKeyInput.placeholder = "Enter Gemini API Key (or set GEMINI_API_KEY environment var)...";
        } else if (provider === "openai") {
            apiKeyInput.placeholder = "Enter OpenAI API Key (sk-...)";
        } else if (provider === "anthropic") {
            apiKeyInput.placeholder = "Enter Anthropic API Key (sk-ant-...)";
        }
    }

    providerSelect.addEventListener("change", updateModels);
    updateModels(); // Initial run

    // Drag and Drop File Upload
    dropZone.addEventListener("click", () => fileInput.click());

    dropZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropZone.classList.add("drag-over");
    });

    dropZone.addEventListener("dragleave", () => {
        dropZone.classList.remove("drag-over");
    });

    dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropZone.classList.remove("drag-over");
        if (e.dataTransfer.files.length > 0) {
            handleFile(e.dataTransfer.files[0]);
        }
    });

    fileInput.addEventListener("change", (e) => {
        if (e.target.files.length > 0) {
            handleFile(e.target.files[0]);
        }
    });

    function handleFile(file) {
        const reader = new FileReader();
        reader.onload = (e) => {
            errorLogTextarea.value = e.target.result;
            appendLog(`System`, `Loaded file: ${file.name} (${file.size} bytes)`, "system");
        };
        reader.readAsText(file);
    }

    // Helper to append lines to the console
    function appendLog(prefix, text, className = "log") {
        const line = document.createElement("div");
        line.className = `console-line ${className}`;
        
        const timestamp = new Date().toLocaleTimeString();
        line.innerHTML = `<span style="color: var(--primary-hover)">[${timestamp}]</span> <strong>${prefix}:</strong> ${escapeHTML(text)}`;
        
        consoleOutput.appendChild(line);
        consoleOutput.scrollTop = consoleOutput.scrollHeight;
    }

    function escapeHTML(str) {
        return str.replace(/[&<>'"]/g, 
            tag => ({
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                "'": '&#39;',
                '"': '&quot;'
            }[tag] || tag)
        );
    }

    // Trigger Remediation
    btnRemediate.addEventListener("click", async () => {
        const errorLog = errorLogTextarea.value.trim();
        const workspace = workspaceInput.value.trim();
        const provider = providerSelect.value;
        const apiKey = apiKeyInput.value.trim();
        const model = modelSelect.value;

        if (!errorLog) {
            alert("Please paste or upload a build error log first!");
            return;
        }

        if (!workspace) {
            alert("Please specify the local workspace path!");
            return;
        }

        // Gemini allows reading from environment variable if API key is not entered
        if (provider !== "gemini" && !apiKey) {
            alert(`An API Key is required for ${providerSelect.options[providerSelect.selectedIndex].text}`);
            return;
        }

        // Reset Console
        consoleOutput.innerHTML = "";
        appendLog("System", "Initializing remediation session...", "system");
        
        statusBadge.className = "status-indicator running";
        statusBadge.textContent = "Running";
        btnRemediate.disabled = true;

        try {
            // We use fetch to start the SSE stream
            const response = await fetch("/api/remediate", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    error_log: errorLog,
                    workspace: workspace,
                    provider: provider,
                    api_key: apiKey,
                    model: model
                })
            });

            if (!response.ok) {
                const errText = await response.text();
                throw new Error(errText || "Request failed");
            }

            // Read the stream
            const reader = response.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";

            while (true) {
                const { value, done } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                
                // Keep the last partial line in the buffer
                buffer = lines.pop();

                for (const line of lines) {
                    if (line.startsWith("data: ")) {
                        const rawData = line.slice(6).trim();
                        if (!rawData) continue; // Heartbeat keepalive

                        try {
                            const data = JSON.parse(rawData);
                            
                            if (data.log) {
                                appendLog("Agent", data.log);
                            }
                            
                            if (data.status === "success") {
                                statusBadge.className = "status-indicator success";
                                statusBadge.textContent = "Success";
                                appendLog("System", data.message, "success");
                            } else if (data.status === "error") {
                                statusBadge.className = "status-indicator error";
                                statusBadge.textContent = "Failed";
                                appendLog("System", data.message, "error");
                            }
                        } catch (e) {
                            console.error("Failed to parse log payload:", line, e);
                        }
                    }
                }
            }
        } catch (error) {
            statusBadge.className = "status-indicator error";
            statusBadge.textContent = "Error";
            appendLog("System", `Connection error: ${error.message}`, "error");
        } finally {
            btnRemediate.disabled = false;
        }
    });
});
