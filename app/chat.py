
from core.ollama_client import OllamaClient


def main():
    client = OllamaClient()

    if not client.is_available():
        print("KenBot: Ollama is unavailable. Please start Ollama.")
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
                system="You are KenBot, a helpful personal AI assistant. "
                       "Be clear, intelligent, and conversational."
            )

            print(f"\nKenBot: {response}\n")

            conversation.append(f"KenBot: {response}")

        except RuntimeError as error:
            print(f"\nKenBot Error: {error}\n")


if __name__ == "__main__":
    main()
