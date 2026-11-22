
from pathlib import Path

from core.ollama_client import OllamaClient


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PERSONALITY_FILE = PROJECT_ROOT / "config" / "personality.txt"


def load_personality():
    if not PERSONALITY_FILE.exists():
        raise FileNotFoundError(
            f"Personality file not found: {PERSONALITY_FILE}"
        )

    return PERSONALITY_FILE.read_text(encoding="utf-8")


def main():
    client = OllamaClient()

    if not client.is_available():
        print("KenBot: Ollama is unavailable. Please start Ollama.")
        return

    try:
        personality = load_personality()
    except FileNotFoundError as error:
        print(f"KenBot Error: {error}")
        return

    print("\n================================")
    print("          KEN BOT")
    print("================================")
    print("Local AI assistant is ready.")
    print("Type 'exit' to end the conversation.\n")

    conversation = []

    while True:
        user_message = input("You: ").strip()

        if user_message.lower() in ("exit", "quit"):
            print("KenBot: Goodbye, bro!")
            break

        if not user_message:
            continue

        conversation.append(f"User: {user_message}")
        prompt = "\n".join(conversation)

        try:
            response = client.generate(
                prompt,
                system=personality
            )

            print(f"\nKenBot: {response}\n")
            conversation.append(f"KenBot: {response}")

        except RuntimeError as error:
            print(f"\nKenBot Error: {error}\n")


if __name__ == "__main__":
    main()
