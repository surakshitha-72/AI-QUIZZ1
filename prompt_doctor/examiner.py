"""Examiner prompt + grading call — YOU BUILD THIS.

The examiner is a strict, fair LLM-as-judge that grades the student's prompt
against the principles for the current level.
"""

import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

# A capable judge model — consistent grading is critical
JUDGE_MODEL = "openai/gpt-4o-mini"  # good balance of quality & speed


# ──────────────────────────────────────────────
#  THE EXAMINER SYSTEM PROMPT
# ──────────────────────────────────────────────
EXAMINER_SYSTEM_TEMPLATE = """You are the Examiner: a strict but fair prompt-engineering assessor.

You are grading STUDENT_PROMPT against the principles for LEVEL {level}.

PRINCIPLES TO JUDGE (and ONLY these):
{principles_text}

RULES:
1. Judge each principle in your OWN words — be specific, not generic.
2. For each failed principle, quote the exact weak phrase from the student's prompt (or name exactly what is missing).
3. For each failed principle, ask EXACTLY ONE pointed question that leads the student toward the fix.
4. For each failed principle, provide ONE actionable tip that would help fix it (but NEVER write the full corrected prompt).
5. NEVER write, rewrite, or give an example of a corrected prompt. Diagnose only.
6. Think step by step internally, then output ONLY valid JSON — no commentary before or after.

STUDENT_PROMPT:
---
{student_prompt}
---

Now judge it. Return ONLY valid JSON matching this schema:
{{
  "level": {level},
  "principles": [
    {{
      "name": "<principle_name>",
      "pass": true/false,
      "weakness": "<if failed: quote weak phrase or name what's missing>",
      "question": "<if failed: one pointed question>",
      "tip": "<if failed: one actionable tip to fix this principle>"
    }}
  ],
  "ran_ok": true,
  "verdict": "revise",  // or "pass" if every principle passes
  "overall_tips": "<if verdict is revise: 2-3 general tips to improve the prompt overall. If pass: empty string>"
}}"""


def build_examiner_prompt(student_prompt: str, level_num: int, principles: list[str]) -> str:
    """Build the examiner system prompt with injected values."""
    principles_text = "\n".join(f"- {p}" for p in principles)
    return EXAMINER_SYSTEM_TEMPLATE.format(
        level=level_num,
        principles_text=principles_text,
        student_prompt=student_prompt,
    )


def call_examiner(examiner_prompt: str) -> dict:
    """
    Send the examiner prompt to OpenRouter and parse the verdict.
    
    Args:
        examiner_prompt: The full examiner system prompt (with student prompt embedded).
        
    Returns:
        dict with the parsed JSON verdict, or an error dict.
    """
    if not OPENROUTER_API_KEY or OPENROUTER_API_KEY == "your_openrouter_api_key_here":
        return {"error": True, "message": "OpenRouter API key is not configured. Set OPENROUTER_API_KEY in .env file."}

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8501",
        "X-Title": "Prompt Doctor Examiner",
    }

    payload = {
        "model": JUDGE_MODEL,
        "messages": [
            {"role": "system", "content": examiner_prompt},
            {"role": "user", "content": "Grade the above student prompt against the given principles."},
        ],
        "temperature": 0.1,  # very low temp for consistent grading
        "max_tokens": 1500,
    }

    try:
        response = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()

        if "choices" not in data or len(data["choices"]) == 0:
            return {"error": True, "message": f"Empty choices in API response: {json.dumps(data)}"}

        content = data["choices"][0]["message"]["content"].strip()

        # Try to parse JSON — handle markdown code fences if present
        if content.startswith("```"):
            # Extract JSON from markdown code block
            lines = content.split("\n")
            json_lines = []
            in_code_block = False
            for line in lines:
                if line.strip().startswith("```"):
                    in_code_block = not in_code_block
                    continue
                if in_code_block:
                    json_lines.append(line)
            if json_lines:
                content = "\n".join(json_lines)

        verdict = json.loads(content)

        # Validate basic structure
        if "principles" not in verdict or "verdict" not in verdict:
            return {"error": True, "message": f"Verdict missing required fields: {json.dumps(verdict)}"}

        verdict["ran_ok"] = True
        return verdict

    except json.JSONDecodeError as e:
        return {"error": True, "message": f"Failed to parse examiner JSON verdict: {str(e)}. Raw output: {content[:500] if 'content' in locals() else 'N/A'}"}
    except requests.exceptions.Timeout:
        return {"error": True, "message": "Examiner request timed out after 60 seconds."}
    except requests.exceptions.HTTPError as e:
        status_code = e.response.status_code if e.response else "unknown"
        error_body = e.response.text if e.response else ""
        return {"error": True, "message": f"Examiner HTTP {status_code}: {error_body}"}
    except requests.exceptions.RequestException as e:
        return {"error": True, "message": f"Examiner request failed: {str(e)}"}
    except Exception as e:
        return {"error": True, "message": f"Unexpected examiner error: {str(e)}"}


def grade_prompt(student_prompt: str, level_num: int, principles: list[str]) -> dict:
    """
    Full grading pipeline: build prompt -> call examiner -> return verdict.
    
    This is the main entry point called by app.py.
    """
    examiner_prompt = build_examiner_prompt(student_prompt, level_num, principles)
    result = call_examiner(examiner_prompt)
    return result