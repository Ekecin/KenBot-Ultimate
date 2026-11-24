
import json
import urllib.error
import urllib.request


class OllamaClient:
    def __init__(
        self,
        base_url="http://localhost:11434",
        model="qwen2.5:3b",
        timeout=300,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def is_available(self):
        """Check whether the local Ollama server is reachable."""
        try:
            request = urllib.request.Request(
                f"{self.base_url}/api/tags"
            )

            with urllib.request.urlopen(
                request, timeout=5
            ) as response:
                return response.status == 200

        except (urllib.error.URLError, TimeoutError):
            return False

    def list_models(self):
        """Return models currently installed in Ollama."""
        request = urllib.request.Request(
            f"{self.base_url}/api/tags"
        )

        with urllib.request.urlopen(
            request, timeout=10
        ) as response:
            data = json.loads(response.read().decode("utf-8"))

        return [
            model["name"]
            for model in data.get("models", [])
        ]

    def generate(self, prompt, system=None):
        """Send a prompt to the selected local model."""
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }

        if system:
            payload["system"] = system

        request = urllib.request.Request(
            f"{self.base_url}/api/generate",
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

            return data.get("response", "")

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
