import json
import urllib.error
import urllib.request


class EmbeddingClient:
    def __init__(
        self,
        base_url="http://localhost:11434",
        model="nomic-embed-text:latest",
        timeout=120,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def embed(self, text):
        if not text.strip():
            raise ValueError("Text cannot be empty.")

        payload = {
            "model": self.model,
            "input": text,
        }

        request = urllib.request.Request(
            f"{self.base_url}/api/embed",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout
            ) as response:
                data = json.loads(
                    response.read().decode("utf-8")
                )

            embeddings = data.get("embeddings", [])

            if not embeddings:
                raise RuntimeError("Ollama returned no embedding.")

            return embeddings[0]

        except urllib.error.HTTPError as error:
            details = error.read().decode(
                "utf-8", errors="replace"
            )
            raise RuntimeError(
                f"Ollama returned HTTP {error.code}: {details}"
            ) from error

        except (urllib.error.URLError, TimeoutError) as error:
            raise RuntimeError(
                f"Could not communicate with Ollama: {error}"
            ) from error