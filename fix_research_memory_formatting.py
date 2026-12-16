
"""Fix escaped newline formatting in KenBot's offline research handler."""

import ast
import shutil
from pathlib import Path

CHAT = Path("app/chat.py")
BACKUP = Path("app/chat.before_formatting_fix.bak")


def main():
    source = CHAT.read_text(encoding="utf-8")
    tree = ast.parse(source)

    handler = next(
        (
            node
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name == "handle_local_research_command"
        ),
        None,
    )

    if handler is None:
        raise RuntimeError("Offline research handler not found.")

    lines = source.splitlines(keepends=True)

    start = handler.lineno - 1
    end = handler.end_lineno

    original = "".join(lines[start:end])

    # Replace double-escaped newlines with actual newline escapes
    # only inside the offline research handler.
    corrected = original.replace(
        "\\\\n",
        "\\n",
    )

    if corrected == original:
        raise RuntimeError(
            "No formatting issue detected. No changes made."
        )

    lines[start:end] = corrected.splitlines(keepends=True)
    result = "".join(lines)

    ast.parse(result)
    compile(result, str(CHAT), "exec")

    if BACKUP.exists():
        raise RuntimeError(
            "Formatting backup already exists. No changes made."
        )

    shutil.copy2(CHAT, BACKUP)
    CHAT.write_text(result, encoding="utf-8")

    print("PASS: Offline research newline formatting corrected.")
    print("Backup:", BACKUP)


if __name__ == "__main__":
    main()
