from dotenv import load_dotenv
import os
import json
import re
from groq import Groq
from datetime import datetime

load_dotenv()

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.1-8b-instant"


# ── DIFFICULTY TIER LOGIC ─────────────────────────────────────────────────────

def get_difficulty_tier(minutes_elapsed: int) -> dict:
    """
    Maps how early the user broke focus to a difficulty tier.
    Earlier break = harder re-engagement task.

    Args:
        minutes_elapsed (int): how many minutes into the Pomodoro before breaking

    Returns:
        dict: tier info with label, difficulty score, and task guidance
    """
    if minutes_elapsed <= 5:
        return {
            "tier": "hard",
            "label": "Hard",
            "score": 5,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus very early (first 5 minutes). "
                "Their mind never settled. Give a cognitively demanding task "
                "that forces full engagement: multi-step arithmetic, a memory grid recall, "
                "a lateral thinking riddle, or reverse-typing. Must take 90–180 seconds."
            )
        }
    elif minutes_elapsed <= 12:
        return {
            "tier": "medium_hard",
            "label": "Medium-Hard",
            "score": 4,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus early (6–12 minutes). Partial focus was lost. "
                "Give a moderately challenging task: anagram (7–8 letter word), "
                "word analogy, percentage calculation, or exact sentence retyping. "
                "Must take 60–90 seconds."
            )
        }
    elif minutes_elapsed <= 20:
        return {
            "tier": "medium",
            "label": "Medium",
            "score": 3,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user broke focus mid-session (13–20 minutes). Decent effort made. "
                "Give a moderate task: short anagram (5–6 letters), odd-one-out from a word list, "
                "simple arithmetic chain, or fix-the-sentence. Must take 45–75 seconds."
            )
        }
    elif minutes_elapsed <= 25:
        return {
            "tier": "easy_medium",
            "label": "Easy-Medium",
            "score": 2,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user was nearly through the session (21–25 minutes). Light nudge needed. "
                "Give an easy task: simple riddle, 3-item sequence recall, "
                "quick 4-letter anagram, or a true/false logic question. Must take 30–45 seconds."
            )
        }
    else:
        return {
            "tier": "easy",
            "label": "Easy",
            "score": 1,
            "broke_at": f"{minutes_elapsed} min",
            "guidance": (
                "The user was almost done (26–29 minutes). Minimal friction needed. "
                "Give a very easy re-entry task: a micro-commitment sentence they type out, "
                "a single true/false question, or a 1-step arithmetic problem. "
                "Must take 20–35 seconds."
            )
        }


# ── FALLBACK TASK BANK ────────────────────────────────────────────────────────
# Used if Groq call fails — ensures app never breaks

FALLBACK_TASKS = {
    "hard": {
        "task_type": "memory_grid",
        "title": "Memory Grid Recall",
        "instruction": "Memorize this sequence: 8, 3, 7, 1, 5, 9, 2. Now close your eyes and type it back in order.",
        "answer": "8317592",
        "verify_type": "exact_match",
        "time_limit_seconds": 120,
        "hint": "Chunk the numbers into pairs: 83 | 71 | 59 | 2"
    },
    "medium_hard": {
        "task_type": "anagram",
        "title": "Unscramble the Word",
        "instruction": "Unscramble this: F O C S U E D",
        "answer": "FOCUSED",
        "verify_type": "exact_match",
        "time_limit_seconds": 90,
        "hint": "It's something you're trying to be right now."
    },
    "medium": {
        "task_type": "odd_one_out",
        "title": "Odd One Out",
        "instruction": "Which word doesn't belong? → Apple, Mango, Carrot, Banana",
        "answer": "Carrot",
        "verify_type": "exact_match",
        "time_limit_seconds": 60,
        "hint": "Think about which category each belongs to."
    },
    "easy_medium": {
        "task_type": "riddle",
        "title": "Quick Riddle",
        "instruction": "I have hands but cannot clap. What am I?",
        "answer": "A clock",
        "verify_type": "contains",
        "time_limit_seconds": 45,
        "hint": "Think about something that tells time."
    },
    "easy": {
        "task_type": "micro_commitment",
        "title": "Re-entry Commitment",
        "instruction": "Type this out: 'I will return to my task and work for the remaining time without stopping.'",
        "answer": None,
        "verify_type": "submitted",
        "time_limit_seconds": 30,
        "hint": None
    }
}


# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────

BREAK_TASK_SYSTEM_PROMPT = """
You are a focus recovery assistant inside FocusGrow, a behavioral productivity app.

The user just broke a Pomodoro focus session early. Your job is to generate a 
re-engagement micro-task that snaps their brain back into focus mode before 
they resume their work.

TASK TYPES you can choose from:
  - "arithmetic"        : math calculation with clear numeric answer
  - "sequence"          : find the missing number/letter in a pattern
  - "anagram"           : unscramble a given set of letters into a real word
  - "memory_recall"     : memorize a short list, then recall it from memory
  - "odd_one_out"       : identify which item doesn't belong in a list
  - "analogy"           : complete a word analogy (e.g. hot:cold :: fast:?)
  - "fix_sentence"      : spot and correct the deliberate error in a sentence
  - "riddle"            : short lateral thinking riddle with a clear answer
  - "typing_accuracy"   : retype a given sentence exactly as shown
  - "true_false"        : answer true or false to a logic/fact statement
  - "micro_commitment"  : user types out a re-entry intention sentence

Return ONLY a valid JSON object with EXACTLY these keys:
  - "task_type"           : one of the types listed above
  - "title"               : short display title, max 5 words
  - "instruction"         : the full task shown to the user, clear and unambiguous
  - "answer"              : the correct answer string (null for micro_commitment)
  - "verify_type"         : "exact_match" | "contains" | "numeric" | "submitted"
  - "time_limit_seconds"  : integer, how long the user has (20–180 seconds)
  - "hint"                : a one-line hint string, or null if no hint needed

STRICT RULES:
  - Return ONLY a valid JSON object. No explanation, no markdown, no code fences.
  - The task must be completable on a screen in the given time — no physical actions.
  - The answer must be objectively verifiable — no opinion-based tasks.
  - Match difficulty EXACTLY to the guidance provided by the user context.
  - Make the instruction friendly but direct. No fluff.
"""


# ── CORE FUNCTION ─────────────────────────────────────────────────────────────

def generate_break_task(minutes_elapsed: int, task_name: str = "your task") -> dict:
    """
    Main function. Call this when a user breaks a Pomodoro session.

    Args:
        minutes_elapsed (int): how many minutes into the 30-min session before breaking
        task_name (str): the name of the Pomodoro task they were working on (for context)

    Returns:
        dict: full structured response with tier info + the micro-task
    """

    # clamp to valid Pomodoro range
    minutes_elapsed = max(0, min(minutes_elapsed, 29))

    tier_info = get_difficulty_tier(minutes_elapsed)

    user_context = (
        f"The user was working on: '{task_name}'. "
        f"They broke focus at {minutes_elapsed} minutes into a 30-minute Pomodoro. "
        f"Difficulty tier: {tier_info['label']}. "
        f"Task generation guidance: {tier_info['guidance']}"
    )

    # ── GROQ CALL ─────────────────────────────────────────────────────────────
    try:
        response = client.chat.completions.create(
            model=MODEL,
            temperature=0.7,           # slightly higher for task variety
            messages=[
                {"role": "system", "content": BREAK_TASK_SYSTEM_PROMPT},
                {"role": "user",   "content": user_context},
            ]
        )

        raw = response.choices[0].message.content.strip()

        # ── SAFE JSON PARSE ───────────────────────────────────────────────────
        try:
            task = json.loads(raw)
        except json.JSONDecodeError:
            cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
            task = json.loads(cleaned)

        generation_source = "ai"

    except Exception as e:
        # ── FALLBACK TO STATIC BANK ───────────────────────────────────────────
        print(f"[FocusGrow] Groq call failed, using fallback task. Error: {e}")
        task = FALLBACK_TASKS[tier_info["tier"]]
        generation_source = "fallback"

    # ── ASSEMBLE FINAL RESPONSE ───────────────────────────────────────────────
    return {
        "feature": "focus_break_task",
        "timestamp": datetime.utcnow().isoformat(),
        "session_context": {
            "task_name": task_name,
            "minutes_elapsed": minutes_elapsed,
            "pomodoro_duration": 30,
            "broke_at_percent": round((minutes_elapsed / 30) * 100, 1)
        },
        "difficulty": {
            "tier": tier_info["tier"],
            "label": tier_info["label"],
            "score": tier_info["score"]
        },
        "break_task": task,
        "generation_source": generation_source
    }


# ── VERIFY USER ANSWER ────────────────────────────────────────────────────────

def verify_answer(break_task: dict, user_answer: str) -> dict:
    """
    Verifies the user's answer against the break task.

    Args:
        break_task (dict): the full response from generate_break_task()
        user_answer (str): what the user typed/submitted

    Returns:
        dict: result with passed bool + feedback message
    """

    task = break_task.get("break_task", {})
    verify_type = task.get("verify_type", "submitted")
    correct_answer = task.get("answer")

    user_answer_clean = user_answer.strip().lower()

    if verify_type == "submitted":
        passed = len(user_answer.strip()) > 0
        message = "Good. Now get back to it." if passed else "Please complete the task to continue."

    elif verify_type == "exact_match":
        passed = user_answer_clean == str(correct_answer).strip().lower()
        message = "Correct. Focus mode re-engaged." if passed else f"Not quite. The answer was: {correct_answer}"

    elif verify_type == "contains":
        passed = str(correct_answer).strip().lower() in user_answer_clean
        message = "Correct. Focus mode re-engaged." if passed else f"Not quite. The answer was: {correct_answer}"

    elif verify_type == "numeric":
        try:
            passed = abs(float(user_answer_clean) - float(correct_answer)) < 0.01
            message = "Correct. Focus mode re-engaged." if passed else f"Not quite. The answer was: {correct_answer}"
        except ValueError:
            passed = False
            message = "Please enter a numeric answer."

    else:
        passed = True
        message = "Recorded."

    return {
        "passed": passed,
        "message": message,
        "verify_type": verify_type,
        "user_answer": user_answer,
        "correct_answer": correct_answer
    }


# ── CLI TEST RUNNER ───────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n── FocusGrow Feature 5: Focus Break Adaptive Task Generator ──\n")

    try:
        minutes = int(input("Minutes elapsed before break (0–29): "))
    except ValueError:
        minutes = 10

    task_name = input("What were you working on? (press Enter to skip): ").strip()
    if not task_name:
        task_name = "your task"

    result = generate_break_task(minutes_elapsed=minutes, task_name=task_name)

    print("\n✅ Break Task Generated:\n")
    print(json.dumps(result, indent=2))

    print("\n── Answer Verification ──")
    user_ans = input(f"\nTask: {result['break_task']['instruction']}\nYour answer: ")
    verification = verify_answer(result, user_ans)

    print("\n✅ Verification Result:\n")
    print(json.dumps(verification, indent=2))