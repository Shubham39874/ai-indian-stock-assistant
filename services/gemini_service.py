import json
from google import genai
from google.genai import types
from utils.config import get_gemini_api_key, get_gemini_model
from prompts.stock_analyst_prompt import SYSTEM_PROMPT

def generate_research_analysis(user_query: str, structured_context: dict) -> str:
    """Calls the official Google GenAI SDK with grounded market context."""
    api_key = get_gemini_api_key()
    if not api_key:
        return (
            "⚠️ **Gemini API Key Missing:** Please enter your `GEMINI_API_KEY` in the sidebar "
            "or configure it in your `.env` / `.streamlit/secrets.toml` file."
        )

    try:
        client = genai.Client(api_key=api_key)
        model_id = get_gemini_model()

        prompt_payload = (
            f"USER QUESTION:\n{user_query}\n\n"
            f"VERIFIED CURRENT MARKET & RESEARCH DATA (JSON):\n"
            f"```json\n{json.dumps(structured_context, indent=2, default=str)}\n```\n\n"
            f"Follow the system instructions strictly. Base all numbers exclusively on the JSON above."
        )

        response = client.models.generate_content(
            model=model_id,
            contents=prompt_payload,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
            ),
        )
        return response.text or "No analysis generated."
    except Exception as e:
        return f"❌ **Gemini API Error:** {str(e)}\n\nPlease verify your API key, quota, or internet connection."