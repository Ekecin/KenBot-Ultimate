
"""Safely integrate persistent research memory into KenBot."""

import ast
import shutil
from pathlib import Path

CHAT = Path("app/chat.py")
BACKUP = Path("app/chat.before_auto_research_memory.bak")

IMPORT = (
    "from core.research_memory_commands import (\n"
    "    save_research_pages,\n"
    "    retrieve_cached_research,\n"
    "    build_cached_research_prompt,\n"
    ")\n"
)

OFFLINE_HANDLER = '''
def handle_local_research_command(message, client, personality):
    """Answer using saved sources without making web requests."""
    parts = message.split(" ", 1)
    if parts[0].lower() != "/research-local":
        return False

    question = parts[1].strip() if len(parts) > 1 else ""

    if not question:
        print("Usage: /research-local your question\\\\n")
        return True

    try:
        sources = retrieve_cached_research(question, limit=5)
    except (sqlite3.Error, OSError, ValueError, TypeError) as error:
        print(f"KenBot: Cached research unavailable: {error}\\\\n")
        return True

    if not sources:
        print("KenBot: No matching cached research found.\\\\n")
        return True

    print(
        f"KenBot: Using {len(sources)} cached source(s). "
        "No live web search was performed.\\\\n"
    )

    prompt = build_cached_research_prompt(question, sources)

    try:
        answer = client.generate(prompt, system=personality)
        print(f"\\\\nKenBot: {answer}\\\\n")
        print("Cached sources (not freshly verified):")

        for index, source in enumerate(sources, start=1):
            print(f"[{index}] {source.get('title') or 'Untitled'}")
            print(source["url"])
            print(
                "Retrieved: "
                + str(source.get("retrieved_at") or "Unknown")
            )

    except RuntimeError as error:
        print(f"KenBot Error: {error}\\\\n")

    return True
'''


def find_function(tree, name):
    return next(
        (
            node for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == name
        ),
        None,
    )


def main():
    if not CHAT.is_file():
        raise RuntimeError("app/chat.py was not found.")

    source = CHAT.read_text(encoding="utf-8")
    tree = ast.parse(source)

    research = find_function(tree, "handle_research_command")
    main_function = find_function(tree, "main")

    if research is None or main_function is None:
        raise RuntimeError(
            "Expected KenBot functions are missing. No changes made."
        )

    if find_function(tree, "handle_local_research_command"):
        raise RuntimeError(
            "Offline research is already integrated. No changes made."
        )

    if "from core.research_memory_commands import" in source:
        raise RuntimeError(
            "Research-memory imports already exist. No changes made."
        )

    lines = source.splitlines(keepends=True)

    # Restrict changes to the existing research handler.
    research_lines = lines[
        research.lineno - 1:research.end_lineno
    ]
    research_source = "".join(research_lines)

    save_marker = "    source_material = []\n"

    if research_source.count(save_marker) != 1:
        raise RuntimeError(
            "Could not uniquely identify research saving point."
        )

    research_source = research_source.replace(
        save_marker,
        "    save_research_pages(pages, question)\n\n"
        + save_marker,
        1,
    )

    lines[
        research.lineno - 1:research.end_lineno
    ] = research_source.splitlines(keepends=True)

    updated = "".join(lines)

    routing_marker = (
        "            if handle_research_command(\n"
    )

    if updated.count(routing_marker) != 1:
        raise RuntimeError(
            "Could not uniquely identify research command routing."
        )

    local_routing = (
        "            if handle_local_research_command(\n"
        "                user_message,\n"
        "                client,\n"
        "                personality,\n"
        "            ):\n"
        "                continue\n\n"
    )

    updated = updated.replace(
        routing_marker,
        local_routing + routing_marker,
        1,
    )

    help_marker = (
        '"/read, /research, /categorize, /forget"'
    )

    if updated.count(help_marker) != 1:
        raise RuntimeError(
            "Command-help text differs from expected structure."
        )

    updated = updated.replace(
        help_marker,
        '"/read, /research, /research-local, "'
        '"/categorize, /forget"',
        1,
    )

    # Insert the offline handler immediately before main().
    updated_tree = ast.parse(updated)
    updated_main = find_function(updated_tree, "main")

    updated_lines = updated.splitlines(keepends=True)

    updated_lines.insert(
        updated_main.lineno - 1,
        OFFLINE_HANDLER + "\n\n",
    )

    result = IMPORT + "".join(updated_lines)

    # Validate the entire updated module before writing anything.
    ast.parse(result)
    compile(result, str(CHAT), "exec")

    if BACKUP.exists():
        raise RuntimeError(
            "Integration backup already exists. No changes made."
        )

    shutil.copy2(CHAT, BACKUP)

    # Write only after all checks have passed.
    CHAT.write_text(result, encoding="utf-8")

    print("PASS: Research-memory integration applied.")
    print("Backup:", BACKUP)
    print("Added: automatic research saving")
    print("Added: /research-local")


if __name__ == "__main__":
    main()
