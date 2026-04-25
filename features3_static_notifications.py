from dotenv import load_dotenv
import os
import json
import re
from groq import Groq
from prompts.static_prompt import STATIC_NOTIFICATION_PROMPT
 
load_dotenv()
 
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"
 
 
# ── CALLABLE FUNCTION ─────────────────────────────────────────────────────────
def generate_notification(task_name: str, event: str = "session_start",
                           priority: str = "High", quadrant: str = "Do First",
                           time_est: str = "30 min") -> dict:
    """
    Generates a Pomodoro-style notification for a task.
 
    Args:
        task_name (str): the task the user is working on
        event (str): session_start | mid_session | ten_min_warning | session_end
        priority (str): High | Medium | Low
        quadrant (str): Eisenhower quadrant from Feature 1
        time_est (str): estimated time e.g. "30 min"
 
    Returns:
        dict: structured notification
    """
    prompt = STATIC_NOTIFICATION_PROMPT.format(
        task=task_name,
        priority=priority,
        quadrant=quadrant,
        time_est=time_est
    )
 
    response = client.chat.completions.create(
        model=MODEL,
        temperature=0.5,
        messages=[
            {"role": "user", "content": prompt}
        ]
    )
 
    raw = response.choices[0].message.content.strip()
 
    try:
        result = json.loads(raw)
    except json.JSONDecodeError:
        cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
        result = json.loads(cleaned)
 
    return result
 
 
# ── CLI ENTRY POINT ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    task = "Study for exam"
    priority = "High"
    quadrant = "Do First"
    time_est = "2 hrs"
 
    notifications = generate_notification(
        task_name=task,
        priority=priority,
        quadrant=quadrant,
        time_est=time_est
    )
 
    print("\n🔔 Static Notifications:\n")
    print(json.dumps(notifications, indent=2))