# Bug-fixing agent

A terminal agent that searches your project, finds bugs and fixes them, asking for your approval before each action.

## Requirements

- Python 3.10+
- A Gemini or Groq API key
- `pip install openai pytest`

## Setup

1. Put `agent.py` next to a folder named `my_project` that holds your code.
2. Set your key.

```bash
# Windows PowerShell
$env:GEMINI_API_KEY="your_key"

# macOS / Linux
export GEMINI_API_KEY="your_key"
```

3. Run `python agent.py`, describe the bug, and type `y` to approve each step.

## Using Groq (faster)

In `agent.py`:

- Set `MODEL = "openai/gpt-oss-120b"`.
- In `main()`, use `os.environ["GROQ_API_KEY"]` and `base_url="https://api.groq.com/openai/v1"`.
- In `run_tests`, change `"GEMINI_API_KEY"` to `"GROQ_API_KEY"`.
- Set the `GROQ_API_KEY` environment variable.

## What it can do

| Tool | Purpose |
|---|---|
| `list_files` | List a folder |
| `search_code` | Find text across the project |
| `read_file` | Read a file |
| `replace_text` | Edit a snippet, after showing a diff |
| `create_file` | Create a new file, after showing it |
| `run_tests` | Run pytest |

## Safety

- Its file tools work only inside `my_project`.
- `.env`, key files and names containing "secret" or "credential" are blocked. Secrets written inside other files can still be sent to the API provider.
- Running tests executes real code on your computer, so check each change first.
- Use Git so you can undo changes.

## Troubleshooting

| Problem | Fix |
|---|---|
| `429` rate limit | Wait, or give a more specific bug report |
| `503` server error | Retry later or switch models |
| Slow replies | Use Groq, or `gemini-3.8-flash` |
| Request too large | Lower the `30000` limit in `read_file` |
| `KeyError` for the API key | Set the environment variable in the same terminal |