from database import create_user
from flask import Blueprint, request, jsonify
import re


from features1_tasks import generate_tasks
from database import create_task, get_tasks_for_user, complete_task, skip_task

tasks_bp = Blueprint('tasks', __name__)


# ── GENERATE TASKS FROM BRAIN DUMP (Groq AI) ──────────────────────────────────
@tasks_bp.route('/generate', methods=['POST'])
@tasks_bp.route("/generate", methods=["POST"])
def generate_tasks_route():
    data = request.get_json()
    text = data.get("text", "")
    result = generate_tasks(text)   # your features1 function
    return jsonify({"tasks": result}), 200


# ── SAVE TASKS TO DB ───────────────────────────────────────────────────────────
@tasks_bp.route('/save', methods=['POST'])
def save():
    """
    After user confirms AI-generated tasks,
    frontend sends them to be saved in DB.
    """
    data    = request.get_json()
    user_id = data.get('user_id')
    tasks   = data.get('tasks', [])

    if not user_id or not tasks:
        return jsonify({"error": "user_id and tasks required"}), 400

    saved_ids = []
    for t in tasks:
        task_id = create_task(
            user_id       = user_id,
            title         = t.get('task'),
            details       = t.get('reason', ''),
            due_date      = t.get('due_date', None),
            input_method  = 'ramble',
            task_type     = t.get('type', 'static'),
            quadrant      = t.get('quadrant', ''),
            estimated_mins= _parse_mins(t.get('time_est', '30 min')),
            xp_reward     = 50,
            hp_penalty    = 10
        )
        saved_ids.append(task_id)

    return jsonify({"message": "Tasks saved!", "task_ids": saved_ids}), 201


# ── GET ALL TASKS FOR A USER ───────────────────────────────────────────────────
@tasks_bp.route('/user/<int:user_id>', methods=['GET'])
def get_tasks(user_id):
    """
    Returns all tasks for a user.
    Optional query param: ?status=pending
    """
    status = request.args.get('status', None)
    tasks  = get_tasks_for_user(user_id, status)
    return jsonify({"tasks": tasks}), 200


# ── COMPLETE A TASK ────────────────────────────────────────────────────────────
@tasks_bp.route('/complete/<int:task_id>', methods=['POST'])
def complete(task_id):
    """
    Marks task as completed, awards XP.
    Body: { "actual_mins": 45 }
    """
    data        = request.get_json()
    actual_mins = data.get('actual_mins', 0)
    result      = complete_task(task_id, actual_mins)
    return jsonify(result), 200


# ── SKIP A TASK ────────────────────────────────────────────────────────────────
@tasks_bp.route('/skip/<int:task_id>', methods=['POST'])
def skip(task_id):
    """
    Marks task as skipped, deducts HP.
    """
    result = skip_task(task_id)
    return jsonify(result), 200


# ── HELPER ─────────────────────────────────────────────────────────────────────
def _parse_mins(time_est: str) -> int:
    """Converts '30 min' or '1.5 hr' to integer minutes."""
    time_est = time_est.lower()
    try:
        if 'hr' in time_est or 'hour' in time_est:
            num = float(re.search(r'[\d.]+', time_est).group())
            return int(num * 60)
        else:
            num = float(re.search(r'[\d.]+', time_est).group())
            return int(num)
    except:
        return 30

@tasks_bp.route("/create-user", methods=["POST"])
def create_user_route():
    data = request.get_json()
    name = data.get("name", "User")
    age  = data.get("age", 0)
    goals = data.get("goals", "")

    try:
        user_id = create_user(name, age, goals)
        return jsonify({"user_id": user_id, "message": "User created!"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@tasks_bp.route('/get-user', methods=['GET'])
def get_user():
    user_id = request.args.get('user_id', 1)
    # query your DB for user, challenge, learnings
    # return json with user, challenge, learnings keys