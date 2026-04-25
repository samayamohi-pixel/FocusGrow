from dotenv import load_dotenv
import os
import json
import re
from groq import Groq
 
load_dotenv()
 
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"
 
# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────
TASK_SYSTEM_PROMPT = """
You are a productivity assistant inside an app called FocusGrow.
The user gives you a messy brain-dump of things on their mind.
 
Convert it into a structured JSON task list.
 
For EACH task return an object with EXACTLY these keys:
  - "task"      : clean action title, starts with a verb, max 6 words
  - "priority"  : "High" | "Medium" | "Low"
  - "time_est"  : realistic estimate e.g. "30 min"
  - "quadrant"  : one of these four ONLY:
                    "Do First"   (Urgent + Important)
                    "Schedule"   (Not Urgent + Important)
                    "Delegate"   (Urgent + Not Important)
                    "Eliminate"  (Not Urgent + Not Important)
  - "type"      : classify as static or physical task.
  - "reason"    : one sentence why you chose that quadrant, max 12 words
 
STRICT RULES:
  - Return ONLY a valid JSON array. No explanation, no markdown, no code fences.
  - If input has duplicates, merge them into one task.
  - If something is vague, make a sensible assumption.
  - Give the time_est in multiples of 30 min
"""
 
# ── CALLABLE FUNCTION ─────────────────────────────────────────────────────────
def generate_tasks(user_input: str) -> list:
    response = client.chat.completions.create(
        model=MODEL,
        temperature=0.3,
        messages=[
            {"role": "system", "content": TASK_SYSTEM_PROMPT},
            {"role": "user",   "content": user_input},
        ]
    )
 
    raw = response.choices[0].message.content.strip()
 
    try:
        tasks = json.loads(raw)
    except json.JSONDecodeError:
        cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
        tasks = json.loads(cleaned)
 
    return tasks
 
 
# ── CLI ENTRY POINT ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    user_input = input("Enter your thoughts: ")
    tasks = generate_tasks(user_input)
    print("\n✅ Structured Tasks:\n")
    print(json.dumps(tasks, indent=2))