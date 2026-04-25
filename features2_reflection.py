from dotenv import load_dotenv
import os
import json
import re
from groq import Groq
 
load_dotenv()
 
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"
 
# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────
REFLECTION_SYSTEM_PROMPT = """
You are a mindful growth coach inside an app called FocusGrow.
The user shares a raw personal reflection — something they noticed, felt, or learned today.
 
Your job is to analyse it and return a JSON array of insights.
One reflection can produce MULTIPLE insights if it covers different areas of life.
 
For EACH insight return an object with EXACTLY these keys:
  - "insight"   : rewritten as a clear first-person learning sentence,
                  starts with "I learned" or "I realised", max 20 words
  - "category"  : one of these ONLY:
                    "Social"    (relationships, helping others, communication)
                    "Physical"  (health, body, movement, sleep, energy)
                    "Emotional" (feelings, self-compassion, emotional regulation)
                    "Mental"    (learning, focus, problem-solving, curiosity)
                    "Spiritual" (purpose, values, mindfulness, gratitude, meaning)
  - "intensity" : integer 1 to 5 — how deep or strong this insight is
                  (1 = surface observation, 5 = major life realisation)
  - "nudge"     : one short motivational sentence to reinforce this insight, max 12 words
 
STRICT RULES:
  - Return ONLY a valid JSON array. No explanation, no markdown, no code fences.
  - Never repeat the same category twice in one response.
  - If the reflection is too vague, return one insight with your best interpretation.
"""
 
# ── CALLABLE FUNCTION ─────────────────────────────────────────────────────────
def generate_reflection(user_input: str) -> list:
    response = client.chat.completions.create(
        model=MODEL,
        temperature=0.4,
        messages=[
            {"role": "system", "content": REFLECTION_SYSTEM_PROMPT},
            {"role": "user",   "content": user_input},
        ]
    )
 
    raw = response.choices[0].message.content.strip()
 
    try:
        insights = json.loads(raw)
    except json.JSONDecodeError:
        cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
        insights = json.loads(cleaned)
 
    return insights
 
 
# ── CLI ENTRY POINT ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    user_input = input("Write your reflection: ")
    insights = generate_reflection(user_input)
    print("\n🌱 Growth Insights:\n")
    print(json.dumps(insights, indent=2))