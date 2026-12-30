"""Shared constants, allowed enum values, and input length limits."""

ALLOWED_TASK_TYPES = frozenset({"static", "physical"})
ALLOWED_TASK_STATUSES = frozenset({"pending", "completed", "skipped"})
ALLOWED_INPUT_METHODS = frozenset({"manual", "ramble"})
ALLOWED_PRIORITIES = frozenset({"High", "Medium", "Low"})
ALLOWED_QUADRANTS = frozenset({"Do First", "Schedule", "Delegate", "Eliminate"})
ALLOWED_REFLECTION_CATEGORIES = frozenset({"Social", "Physical", "Emotional", "Mental", "Spiritual"})
ALLOWED_NOTIFICATION_EVENTS = frozenset({"session_start", "mid_session", "ten_min_warning", "session_end"})
ALLOWED_PHYSICAL_TASK_TYPES = frozenset({"fitness", "errands", "study", "work", "general"})
ALLOWED_BREAK_TASK_TYPES = frozenset(
    {
        "arithmetic",
        "sequence",
        "anagram",
        "memory_grid",
        "memory_recall",
        "odd_one_out",
        "analogy",
        "fix_sentence",
        "riddle",
        "typing_accuracy",
        "true_false",
        "micro_commitment",
    }
)
ALLOWED_VERIFY_TYPES = frozenset({"exact_match", "contains", "numeric", "submitted"})

# Maximum lengths for user-supplied and AI-supplied text fields
MAX_USER_NAME_LEN = 80
MAX_GOALS_LEN = 300
MAX_TASK_TITLE_LEN = 120
MAX_TASK_DETAILS_LEN = 500
MAX_REFLECTION_TEXT_LEN = 2000
MAX_CHAT_MESSAGE_LEN = 1000
MAX_APP_NAME_LEN = 80
MAX_AI_INPUT_LEN = 2000
MAX_SESSION_ID_LEN = 128

# Safe numeric bounds
MAX_ESTIMATED_MINS = 480
MAX_ACTUAL_MINS = 720
MAX_AGE = 120
MAX_BREAK_TIME_LIMIT_SECS = 180
MIN_BREAK_TIME_LIMIT_SECS = 20
DEFAULT_XP_REWARD = 50
DEFAULT_HP_PENALTY = 10

# Chatbot session bounds
MAX_CHAT_HISTORY_MESSAGES = 20
CHAT_SESSION_TTL_SECONDS = 60 * 60 * 24  # 24 hours
