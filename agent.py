import difflib, json, os, subprocess, sys, time
from pathlib import Path
from openai import OpenAI, RateLimitError

MODEL = "openai/gpt-oss-120b"
ROOT = Path("../MCP1").resolve()
SKIP = {".git", "node_modules", "venv", ".venv", "__pycache__", ".pytest_cache"}
SECRET_NAMES = ("secret", "credential", "id_rsa", "id_ed25519", ".pem", ".key")


def blocked(path):
    parts = [p.lower() for p in path.relative_to(ROOT).parts]
    return any(p in SKIP or p.startswith(".env") or any(s in p for s in SECRET_NAMES)
               for p in parts)


def safe(p):
    full = (ROOT / p).resolve()
    if not full.is_relative_to(ROOT):
        raise ValueError("Path is outside the project")
    if blocked(full):
        raise ValueError("Access to this file or folder is blocked")
    return full


def project_files():
    for folder, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for name in names:
            f = Path(folder) / name
            if f.resolve().is_relative_to(ROOT) and not blocked(f) and not blocked(f.resolve()):
                yield f


def list_files(path="."):
    return "\n".join(x.name + ("/" if x.is_dir() else "")
                     for x in sorted(safe(path).iterdir()) if not blocked(x)) or "(empty)"


def search_code(query):
    hits = []
    for f in project_files():
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for n, line in enumerate(lines, 1):
            if query.lower() in line.lower():
                hits.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()[:200]}")
    return "\n".join(hits[:50]) or "No matches"


def read_file(path):
    text = safe(path).read_text(encoding="utf-8")
    return text if len(text) <= 30000 else text[:30000] + "\n...(cut off)"


def show_diff(path, old, new):
    for line in difflib.unified_diff(old.splitlines(), new.splitlines(), path, path, lineterm=""):
        color = "\033[32m" if line.startswith("+") else "\033[31m" if line.startswith("-") else ""
        print(f"{color}{line}\033[0m")


def approve(question):
    return input(f"{question} [y/N] ").strip().lower() == "y"


def replace_text(path, old_text, new_text):
    f = safe(path)
    content = f.read_text(encoding="utf-8")
    if not old_text or content.count(old_text) != 1:
        return f"Error: old_text must match exactly once (found {content.count(old_text) if old_text else 0})"
    updated = content.replace(old_text, new_text)
    show_diff(path, content, updated)
    if not approve("Apply this change?"):
        return "User denied this change."
    f.write_text(updated, encoding="utf-8")
    return "Saved"


def create_file(path, content):
    f = safe(path)
    if f.exists():
        return "Error: file exists, use replace_text"
    show_diff(path, "", content)
    if not approve("Create this file?"):
        return "User denied this change."
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")
    return "Created"


def run_tests():
    env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    return f"exit code {r.returncode}\n" + (r.stdout + r.stderr)[-4000:]


FUNCS = {f.__name__: f for f in
         (list_files, search_code, read_file, replace_text, create_file, run_tests)}
ASKS_ITSELF = {"replace_text", "create_file"}  # these show a diff, then ask


def schema(name, *params):
    return {"type": "function", "function": {"name": name, "parameters": {
        "type": "object", "properties": {p: {"type": "string"} for p in params},
        "required": list(params)}}}


TOOLS = [schema("list_files", "path"), schema("search_code", "query"),
         schema("read_file", "path"), schema("replace_text", "path", "old_text", "new_text"),
         schema("create_file", "path", "content"), schema("run_tests")]


def run_tool(name, arguments):
    try:
        args = json.loads(arguments or "{}")
        if name not in ASKS_ITSELF:
            print(f"\nAgent wants: {name} {args}")
            if not approve("Allow?"):
                return "User denied this action."
        return str(FUNCS[name](**args))
    except Exception as e:
        return f"Error: {e}"


def ask_model(client, messages):
    for wait in (15, 30, 60):
        try:
            return client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS, reasoning_effort="low")
        except RateLimitError:
            print(f"Rate limited, retrying in {wait}s...")
            time.sleep(wait)
    return client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS, reasoning_effort="low")


def main():
    os.system("")  # enables colors on Windows
    if not ROOT.is_dir():
        sys.exit(f"Project folder not found: {ROOT}")
    client = OpenAI(api_key=os.environ["GROQ_API_KEY"],
                base_url="https://api.groq.com/openai/v1",
                max_retries=0)
    messages = [{"role": "system", "content":
        "You fix bugs. Search and read relevant files, explain the cause, make a small "
        "fix with replace_text, then run tests."},
        {"role": "user", "content": input("Describe the bug: ")}]
    for _ in range(25):
        msg = ask_model(client, messages).choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        if msg.content:
            print("\n" + msg.content)
        if not msg.tool_calls:
            return
        for call in msg.tool_calls:
            result = run_tool(call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
    print("Stopped after 25 steps.")


if __name__ == "__main__":
    main()