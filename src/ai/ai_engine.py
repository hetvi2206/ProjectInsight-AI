import os
import json
import logging
from typing import Optional, Type, Dict, Any
from google import genai
from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger("ProjectHealthAgent.AIEngine")

class AIEngine:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY")
        self.model_name = os.environ.get("CHAT_MODEL")
        self._client = None
        
        if self.api_key:
            # Initializes using the modern Google GenAI SDK wrapper
            self._client = genai.Client(api_key=self.api_key)
        else:
            logger.warning("GEMINI_API_KEY missing from environment. AI features will fallback to deterministic rules.")

    @property
    def is_available(self) -> bool:
        return self._client is not None

    def generate_structured_json(
        self, 
        system_instruction: str, 
        prompt: str, 
        response_schema: Type[BaseModel]
    ) -> Optional[Dict[str, Any]]:
        """
        Queries Gemini to return a guaranteed JSON object matching the provided Pydantic schema.
        Falls back smoothly to None on network issues, API errors, or configuration gaps.
        """
        if not self.is_available:
            return None

        try:
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.2,
                seed=42,
                response_mime_type="application/json",
                response_schema=response_schema,
            )

            response = self._client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config
            )
            
            if response.text:
                return json.loads(response.text)
            return None

        except Exception as e:
            logger.error(f"Gemini API call failed: {e}. Gracefully falling back.")
            return None