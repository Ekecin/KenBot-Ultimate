
import re
from pathlib import Path

from core.ollama_client import OllamaClient
from core.memory import MemoryManager


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PERSONALITY_FILE = PROJECT_ROOT / "config" / "personality.txt"

STOP_WORDS = {
    "the", "and", "for", "are", "was", "were", "what",
    "when", "where", "who", "why", "how", "can", "could",
    "would", "should", "does", "did", "with", "from",
    "this", "that", "have", "has", "had", "you", "your",
    "my", "our", "about", "tell", "me", "please"
}


def load_personality():
    if not PERSONALITY_FILE.exists():
        raise FileNotFoundError(
            f"Personality file not found: {PERSONALITY_FILE}"
        )

    return PERSONALITY_FILE.read_text(encoding="utf-8")


def retrieve_relevant_memories(message, memory):
    return memory.search_relevant(message, limit=5)


def handle_memory_command(message, memory):
    parts = message.split(" ", 1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) > 1 else ""

    if command == "/remember":
        if not argument:
            print("Usage: /remember Your memory here")
            return True

        memory_id = memory.save(argument)
        print(f"KenBot: Memory saved successfully. ID: {memory_id}\n")
        return True

    if command == "/memories":
        memories = memory.list_all()

        if not memories:
            print("KenBot: You have no saved memories yet.\n")
        else:
            print("\nYour saved memories:")
            for item in memories:
                print(
    f"[{item['id']}] "
    f"[{item['category']}] "
    f"{item['content']}"
)
            print()

        return True

    if command == "/search":
        if not argument:
            print("Usage: /search keyword")
            return True

        results = memory.search(argument)

        if not results:
            print("KenBot: No matching memories found.\n")
        else:
            for item in results:
                print(f"[{item['id']}] "f"[{item['category']}] "f"{item['content']}"
)
            print()

        return True

    if command == "/categorize":
        parts = argument.split(" ", 1)

        if len(parts) != 2 or not parts[0].isdigit():
            print("Usage: /categorize memory_id category")
            return True

        memory_id = int(parts[0])
        category = parts[1].strip()

        try:
            updated = memory.update_category(memory_id, category)

            if updated:
                print("KenBot: Memory category updated.\n")
            else:
                print("KenBot: Memory not found.\n")

        except ValueError as error:
            print(f"KenBot: {error}\n")

        return True
    
    if command == "/forget":
        if not argument.isdigit():
            print("Usage: /forget memory_id")
            return True

        deleted = memory.delete(int(argument))

        if deleted:
            print("KenBot: Memory deleted.\n")
        else:
            print("KenBot: Memory not found.\n")

        return True

    return False


def main():
    client = OllamaClient()
    memory = MemoryManager()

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
    print("Commands: /remember, /memories, /search, /categorize, /forget")
    print("Type 'exit' to end the conversation.\n")

    conversation = []

    while True:
        user_message = input("You: ").strip()

        if user_message.lower() in ("exit", "quit"):
            print("KenBot: Goodbye, bro!")
            break

        if not user_message:
            continue

        if user_message.startswith("/"):
            if handle_memory_command(user_message, memory):
                continue

            print("KenBot: Unknown command.\n")
            continue

        relevant_memories = retrieve_relevant_memories(
            user_message, memory
        )
        print("\n[DEBUG] Retrieved memories:")

        for item in relevant_memories:
            print(
                f"ID: {item['id']} | "
                f"Category: {item['category']} | "
                f"Content: {item['content']}"
            )

        print()
        
        memory_context = ""

        if relevant_memories:
            memory_context = (
                "\n\nIMPORTANT: RETRIEVED USER MEMORIES\n"
                "The following information was explicitly saved "
                "from previous interactions with the user.\n"
                "Treat it as the primary source when answering "
                "questions about the user's preferences, plans, "
                "projects, hardware, and previously stated requirements.\n"
                "If the user asks what they previously requested, "
                "specified, planned, or wanted, answer from these "
                "memories rather than inventing a new list.\n"
                "Do not replace saved requirements with generic suggestions.\n"
                "When a relevant user preference is retrieved, actively apply it "
                "to your response rather than merely treating it as background information.\n"
                "For concise technical explanations, provide a short explanation "
                "and one relevant practical example. Expand only when necessary "
                "or when the user requests more detail.\n"
                "When answering, judge the complexity of the user's question before "
                "choosing the response length.\n"
                "For simple questions, give a direct and brief answer.\n"
                "For technical explanations, provide enough detail to make the concept "
                "understandable without unnecessary repetition.\n"
                "For complex questions or requests for full tutorials, provide a "
                "structured and detailed explanation.\n"
                "Do not make every response a tutorial. Let the user's actual request "
                "determine the level of detail.\n"
                "Do not claim that information is unknown if it appears "
                "in the retrieved memories.\n"
                "If the memories do not contain the answer, say so honestly.\n\n"
                + "\n".join(
                    f"- Category: {item['category']} | "
                    f"Memory: {item['content']}"
                    for item in relevant_memories
                )
                + "\n\nEND OF RETRIEVED USER MEMORIES\n"
            )

        conversation.append(f"User: {user_message}")

        prompt = (
            memory_context
            + "\n\nConversation:\n"
            + "\n".join(conversation)
        )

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
