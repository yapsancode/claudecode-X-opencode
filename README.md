# Claude Code + OpenCode Go Bridge

Run **Claude Code** with open models for **$10/month** via **OpenCode Go** — no PostgreSQL, no Docker, just a lightweight Python bridge.

## How it works

```
Claude Code  -->  bridge.py (Anthropic->OpenAI)  -->  OpenCode Go API  -->  open models
```

Claude Code speaks the Anthropic API format. OpenCode Go's models need the OpenAI format. This bridge handles the translation — including **tools, streaming, system prompts, and multi-turn conversations**.

## Prerequisites

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) installed
- Python 3.9+ with `litellm`, `fastapi`, `uvicorn` installed
- An [OpenCode Go](https://opencode.ai/go) subscription ($5 first month, $10/month after)

## Quick start

### 1. Subscribe and get your API key

Go to [opencode.ai/go](https://opencode.ai/go), sign up, and copy your API key.

### 2. Set your API key

**Windows (PowerShell):**
```powershell
[Environment]::SetEnvironmentVariable("OPENCODE_GO_API_KEY", "your-api-key-here", "User")
```
Close and reopen your terminal.

**macOS / Linux:**
```bash
echo 'export OPENCODE_GO_API_KEY="your-api-key-here"' >> ~/.zshrc
source ~/.zshrc
```

### 3. Clone this repo

```bash
git clone <repo-url> bridge
cd bridge
```

### 4. Install dependencies

```bash
pip install litellm fastapi uvicorn
```

### 5. Start the bridge

```bash
python bridge.py
```

You'll see:
```
INFO:     Uvicorn running on http://0.0.0.0:38765
```

### 6. Launch Claude Code

**Windows (PowerShell):**
```powershell
$env:ANTHROPIC_BASE_URL="http://localhost:38765"
$env:ANTHROPIC_API_KEY="dummy"
claude --model glm-5
```

**macOS / Linux:**
```bash
ANTHROPIC_BASE_URL=http://localhost:38765 ANTHROPIC_API_KEY=dummy claude --model glm-5
```

## Available models

| Model | Command | Quality | Notes |
|-------|---------|---------|-------|
| GLM-5 | `--model glm-5` | High | Good all-rounder |
| GLM-5.1 | `--model glm-5.1` | High | |
| GLM-5.2 | `--model glm-5.2` | High | Latest GLM |
| DeepSeek V4 Pro | `--model deepseek-v4-pro` | High | Strong reasoning |
| DeepSeek V4 Flash | `--model deepseek-v4-flash` | Good | Faster |
| Kimi K2.5 | `--model kimi-k2.5` | High | |
| Kimi K2.6 | `--model kimi-k2.6` | High | |
| Grok 4.5 | `--model grok-4.5` | High | |
| MiniMax M2.5 | `--model minimax-m2.5` | Good | Best volume (~100k req/mo) |
| MiniMax M2.7 | `--model minimax-m2.7` | Better | |
| MiniMax M3 | `--model minimax-m3` | Best | Latest MiniMax |

**Recommendations:**
- **Quality-focused tasks**: `glm-5`, `deepseek-v4-pro`, `kimi-k2.5`
- **Maximum volume/throughput**: `minimax-m2.5`

## Convenience aliases

Add these to your shell profile (`~/.zshrc`, `~/.bashrc`, or PowerShell profile):

**macOS / Linux:**
```bash
alias cc-glm='ANTHROPIC_BASE_URL=http://localhost:38765 ANTHROPIC_API_KEY=dummy claude --model glm-5'
alias cc-deepseek='ANTHROPIC_BASE_URL=http://localhost:38765 ANTHROPIC_API_KEY=dummy claude --model deepseek-v4-pro'
alias cc-kimi='ANTHROPIC_BASE_URL=http://localhost:38765 ANTHROPIC_API_KEY=dummy claude --model kimi-k2.5'
alias cc-minimax='ANTHROPIC_BASE_URL=http://localhost:38765 ANTHROPIC_API_KEY=dummy claude --model minimax-m2.5'
```

**Windows (PowerShell $PROFILE):**
```powershell
function cc-glm { $env:ANTHROPIC_BASE_URL="http://localhost:38765"; $env:ANTHROPIC_API_KEY="dummy"; claude --model glm-5 }
function cc-deepseek { $env:ANTHROPIC_BASE_URL="http://localhost:38765"; $env:ANTHROPIC_API_KEY="dummy"; claude --model deepseek-v4-pro }
function cc-kimi { $env:ANTHROPIC_BASE_URL="http://localhost:38765"; $env:ANTHROPIC_API_KEY="dummy"; claude --model kimi-k2.5 }
function cc-minimax { $env:ANTHROPIC_BASE_URL="http://localhost:38765"; $env:ANTHROPIC_API_KEY="dummy"; claude --model minimax-m2.5 }
```

Then just: `cc-kimi`

## Using with the Claude Code desktop app (Not tested yet)

The [Claude Code desktop app](https://docs.anthropic.com/en/docs/desktop) can also use the bridge, but since it's a GUI app, it needs system-wide environment variables:

**Enable bridge mode:**
```powershell
# Windows
[Environment]::SetEnvironmentVariable("ANTHROPIC_BASE_URL", "http://localhost:38765", "User")
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", "dummy", "User")
```

```bash
# macOS / Linux — add to ~/.zshrc, then launch the app from terminal
launchctl setenv ANTHROPIC_BASE_URL http://localhost:38765
launchctl setenv ANTHROPIC_API_KEY dummy
```

**Switch back to normal Anthropic API:**
```powershell
# Windows
[Environment]::SetEnvironmentVariable("ANTHROPIC_BASE_URL", $null, "User")
[Environment]::SetEnvironmentVariable("ANTHROPIC_API_KEY", $null, "User")
```

```bash
# macOS / Linux
launchctl unsetenv ANTHROPIC_BASE_URL
launchctl unsetenv ANTHROPIC_API_KEY
```

Restart the desktop app after changing env vars. The bridge's API key (`dummy`) is just a placeholder — your real key lives in `OPENCODE_GO_API_KEY` on the bridge side.

## Using with VS Code extension

Same as the desktop app — the VS Code extension also reads system environment variables. Set them with the commands above, then restart VS Code.

## Model selection guide

Not all models are equally good at everything. Choose based on your task:

| Task type | Recommended model | Why |
|-----------|-------------------|-----|
| Complex code changes (multi-file, tool-heavy) | `deepseek-v4-pro` | Best tool use and reasoning |
| General coding & Q&A | `glm-5`, `kimi-k2.5` | Good all-rounders |
| High volume / simple tasks | `minimax-m2.5` | ~100k requests/month, fast |
| Best quality | `deepseek-v4-pro`, `minimax-m3` | Strongest models |

**Tip:** If a model seems stuck or gives duplicate responses, switch to `deepseek-v4-pro` — it handles tool calls most reliably.

## How the bridge works

The bridge is a FastAPI server on port 38765 that:

1. **Receives** Anthropic-format requests from Claude Code (`/v1/messages`)
2. **Converts** them to OpenAI format:
   - System prompts (Anthropic top-level -> OpenAI system message)
   - Messages with content blocks -> OpenAI messages
   - Tool definitions (Anthropic `input_schema` -> OpenAI `parameters`)
   - Tool choice mapping
3. **Calls** OpenCode Go via the `litellm` library
4. **Converts** the response back to Anthropic format:
   - OpenAI `choices[0].message.content` -> Anthropic text content blocks
   - Tool calls -> Anthropic `tool_use` blocks
   - Finish reasons -> Anthropic `stop_reason`
   - Streaming with SSE events
5. **Returns** the Anthropic-formatted response to Claude Code

## Usage limits

OpenCode Go limits are dollar-value based (cheaper models = more requests):

| Model | Requests/week (approx) | Requests/month (approx) |
|-------|----------------------|------------------------|
| GLM-5 | 2,880 | 5,750 |
| Kimi K2.5 | 4,630 | 9,250 |
| MiniMax M2.7 | 35,000 | 70,000 |
| MiniMax M2.5 | 50,000 | 100,000 |

## Troubleshooting

**"No module named 'litellm'"**
```bash
pip install litellm fastapi uvicorn
```

**"OPENCODE_GO_API_KEY not found"**
Make sure you set the env var and restarted your terminal.

**Model returns errors / empty responses**
Some models in the config may not be available on OpenCode Go's current lineup. Stick to the models listed in the table above.

**Port 38765 in use**
```bash
# Find what's using it
netstat -ano | findstr 38765  # Windows
lsof -i :38765                 # macOS/Linux
```

## Credits

Based on the approach from [Shawrup K Suter's guide](https://medium.com/@shawrup.k.suter/use-claude-code-with-open-models-for-10-month-opencode-go-litellm-proxy-ce3588bae3ea) — simplified to avoid the PostgreSQL/Docker dependency by using a direct bridge instead of the full LiteLLM proxy.
