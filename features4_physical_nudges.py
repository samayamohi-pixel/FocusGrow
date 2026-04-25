import random
from datetime import datetime
from prompts.physical_promt import DEFAULT_NUDGES
 
 
# ── STAGE LOGIC ───────────────────────────────────────────────────────────────
def get_task_stage(progress: float) -> str:
    """
    Converts task progress into stage.
    progress: 0.0 to 1.0
    """
    if progress <= 0.05:
        return "start"
    elif progress < 0.7:
        return "mid"
    else:
        return "end"
 
 
# ── CALLABLE FUNCTION ─────────────────────────────────────────────────────────
def generate_physical_nudge(task_type: str, progress: float = 0.0) -> dict:
    """
    Generates contextual nudges for physical tasks.
 
    Args:
        task_type (str): fitness | errands | study | work | general
        progress (float): 0 to 1 representing task completion
 
    Returns:
        dict: structured nudge response
    """
    stage = get_task_stage(progress)
 
    if task_type not in DEFAULT_NUDGES:
        task_type = "general"
 
    if stage not in DEFAULT_NUDGES[task_type]:
        stage = "start"
 
    message = random.choice(DEFAULT_NUDGES[task_type][stage])
 
    return {
        "task_type": task_type,
        "stage": stage,
        "progress": progress,
        "timestamp": datetime.utcnow().isoformat(),
        "nudge": message
    }
 
 
# ── TIMED NUDGE HELPER ────────────────────────────────────────────────────────
def timed_nudge(task_type: str, minutes_elapsed: int, total_minutes: int) -> dict:
    progress = min(minutes_elapsed / total_minutes, 1.0)
    return generate_physical_nudge(task_type, progress)
 
 
# ── CLI ENTRY POINT ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    task_type = input("Task type (fitness/study/work/errands/general): ").strip()
    progress = float(input("Progress (0.0 to 1.0): ").strip())
    result = generate_physical_nudge(task_type, progress)
    print("\n💪 Nudge:\n")
    print(result)
 