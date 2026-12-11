"""Translate caption words to English with Gemini, keeping them on the same timeline."""
import asyncio
import os
from typing import Any, Dict, List, Optional

from backend.services.llm_json import parse_json_object
from backend.video.caption_fx import retime_words

__all__ = ["retime_words", "translate_words_to_english"]


async def translate_words_to_english(
    words: List[Dict[str, Any]],
    api_key: str = "",
) -> Dict[str, Any]:
    """Return {words, translated, warning}. On any failure the original words come back."""
    original = list(words or [])
    if not original:
        return {"words": [], "translated": False, "warning": ""}
    key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key or key.lower() == "mock":
        return {
            "words": original,
            "translated": False,
            "warning": "Isi kunci Gemini dulu kalau mau caption bahasa Inggris.",
        }
    phrases = [str(w.get("word") or "").strip() for w in original]
    prompt = (
        "Translate these spoken caption words into natural English. "
        "Return JSON {\"words\": [\"...\"]} with one English word or short token per item. "
        "Keep the same number of items when you can. Do not add timestamps.\n"
        + "\n".join(f"{i + 1}. {text}" for i, text in enumerate(phrases))
    )
    try:
        from google import genai
        from google.genai import types
        import backend.services.gemini_quota as gemini_quota
        from backend.services.ai_service import list_available_gemini_models

        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=60000))
        models = list_available_gemini_models(key) or ["gemini-2.0-flash"]
        data = None
        for model in gemini_quota.available(models):
            config_kwargs: Dict[str, Any] = {
                "response_mime_type": "application/json",
                "temperature": 0.2,
                "max_output_tokens": 2048,
            }
            if "2.5" in model or "thinking" in model:
                config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(
                        client.models.generate_content,
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(**config_kwargs),
                    ),
                    timeout=45,
                )
            except Exception as exc:
                err = str(exc)
                if gemini_quota.is_quota_error(err):
                    gemini_quota.mark_exhausted(model, err)
                    continue
                continue
            data = parse_json_object(getattr(resp, "text", "") or "")
            if data:
                break
        texts = []
        if isinstance(data, dict):
            raw = data.get("words") or data.get("translation") or []
            if isinstance(raw, list):
                texts = [str(item) for item in raw]
        if not texts:
            return {
                "words": original,
                "translated": False,
                "warning": "Terjemahan tidak kembali dari Gemini. Caption tetap bahasa asli.",
            }
        return {"words": retime_words(original, texts), "translated": True, "warning": ""}
    except Exception:
        return {
            "words": original,
            "translated": False,
            "warning": "Terjemahan gagal. Caption tetap bahasa asli.",
        }
