import json
import time

from django.conf import settings
from django.core.cache import cache
from pydantic import BaseModel


class Unavailable(Exception):
    pass


class Analyst:
    def __init__(self, owner):
        self.enabled = bool(settings.GEMINI_API_KEY)
        self.owner = owner
        self.tokens = 0
        self.failed = False

    def ask(self, system: str, data: dict, schema: type[BaseModel]):
        if not self.enabled:
            raise Unavailable
        from google import genai
        from google.genai import errors, types

        key = f"gemini:{self.owner}:{int(time.time() / 60)}"
        cache.add(key, 0, timeout=65)
        if cache.incr(key) > 20:
            raise Unavailable
        try:
            with genai.Client(
                api_key=settings.GEMINI_API_KEY, http_options=types.HttpOptions(timeout=15000)
            ) as client:
                for attempt in range(3):
                    try:
                        result = client.models.generate_content(
                            model=settings.GEMINI_MODEL,
                            contents=json.dumps(data, default=str)[:24000],
                            config=types.GenerateContentConfig(
                                system_instruction=system,
                                temperature=0,
                                response_mime_type="application/json",
                                response_schema=schema,
                                max_output_tokens=1800,
                            ),
                        )
                        self.tokens += getattr(result.usage_metadata, "total_token_count", 0) or 0
                        return schema.model_validate_json(result.text)
                    except errors.APIError as exc:
                        if attempt == 2 or exc.code not in [429, 500, 502, 503, 504]:
                            raise
                        time.sleep(0.5 * 2**attempt)
        except Exception as exc:
            self.failed = True
            raise Unavailable from exc
