
import json
import urllib.error
import urllib.request


class OllamaClient:
    def __init__(
        self,
        base_url="http://localhost:11434",
        model="gemma4:e4b",
        timeout=900,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

        self.last_done_reason = None
        self.last_generation_truncated = False

    def is_available(self):
        """Check whether the local Ollama server is reachable."""
        try:
            request = urllib.request.Request(
                f"{self.base_url}/api/tags"
            )

            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status == 200

        except (urllib.error.URLError, TimeoutError):
            return False

    def list_models(self):
        """Return models currently installed in Ollama."""
        request = urllib.request.Request(
            f"{self.base_url}/api/tags"
        )

        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))

        return [
            model["name"]
            for model in data.get("models", [])
        ]

    def generate(self, prompt, system=None, max_tokens=None, think=None):
        """Generate a response using the selected Ollama model."""

        self.last_done_reason = None
        self.last_generation_truncated = False

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }

        if system:
            payload["system"] = system

        if max_tokens is not None:
            payload["options"] = {
                "num_predict": max_tokens
            }

        if think is not None:
            payload["think"] = think

        request = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=self.timeout,
            ) as response:
                data = json.loads(
                    response.read().decode("utf-8")
                )

            self.last_done_reason = data.get("done_reason")

            self.last_generation_truncated = (
                self.last_done_reason == "length"
            )

            result = data.get("response", "")

            if not isinstance(result, str) or not result.strip():
                thinking = data.get("thinking", "")

                raise RuntimeError(
                    "Ollama returned an empty response. "
                    f"Completion reason: {self.last_done_reason}. "
                    f"Thinking characters: {len(thinking)}. "
                    f"Generated tokens: {data.get('eval_count')}. "
                    f"Prompt tokens: {data.get('prompt_eval_count')}."
                )

            return result.strip()

        except urllib.error.HTTPError as error:
            details = error.read().decode(
                "utf-8",
                errors="replace",
            )

            raise RuntimeError(
                f"Ollama returned HTTP {error.code}: {details}"
            ) from error

        except (urllib.error.URLError, TimeoutError) as error:
            raise RuntimeError(
                f"Could not communicate with Ollama: {error}"
            ) from error
