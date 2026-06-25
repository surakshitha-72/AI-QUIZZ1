"""Runs the student's prompt on the level's sample input via OpenRouter."""

import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# Default model for running student prompts
STUDENT_MODEL = "openai/gpt-3.5-turbo"  # fast & cheap for running student prompts


def run_prompt(student_prompt: str, sample_input: str, level_num: int = 1) -> dict:
    """
    Run the student's prompt against the sample input using OpenRouter.
    
    The student's prompt is treated as a system message, and the sample input
    is passed as the user message.
    
    Returns:
        dict with keys:
        - "success": bool
        - "output": str (the model's response text)
        - "error": str (if success is False)
    """
    if not OPENROUTER_API_KEY or OPENROUTER_API_KEY == "your_openrouter_api_key_here":
        return {
            "success": False,
            "output": "",
            "error": "OpenRouter API key is not configured. Set OPENROUTER_API_KEY in .env file."
        }

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8501",  # Required by OpenRouter
        "X-Title": "Prompt Doctor",               # Optional but recommended
    }

    payload = {
        "model": STUDENT_MODEL,
        "messages": [
            {"role": "system", "content": student_prompt},
            {"role": "user", "content": sample_input},
        ],
        "temperature": 0.3,  # low temp for consistent grading
        "max_tokens": 2000,
    }

    try:
        response = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        
        if "choices" in data and len(data["choices"]) > 0:
            output = data["choices"][0]["message"]["content"]
            return {"success": True, "output": output, "error": ""}
        else:
            return {"success": False, "output": "", "error": f"Unexpected API response: {json.dumps(data)}"}
    
    except requests.exceptions.Timeout:
        return {"success": False, "output": "", "error": "Request timed out after 60 seconds."}
    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if e.response else "unknown"
        error_body = e.response.text if e.response else ""
        return {"success": False, "output": "", "error": f"HTTP {status_code}: {error_body}"}
    except requests.exceptions.RequestException as e:
        return {"success": False, "output": "", "error": f"Request failed: {str(e)}"}
    except json.JSONDecodeError as e:
        return {"success": False, "output": "", "error": f"Failed to parse API response: {str(e)}"}
    except Exception as e:
        return {"success": False, "output": "", "error": f"Unexpected error: {str(e)}"}