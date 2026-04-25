# run.py
import sys
import os

# THIS MUST BE FIRST — before any other imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, send_from_directory
from flask_cors import CORS
from database import init_db

from backend.routes.tasks         import tasks_bp
from backend.routes.reflection    import reflection_bp
from backend.routes.notification import notifications_bp
from backend.routes.physical      import physical_bp
from backend.routes.distraction   import distraction_bp
from backend.routes.chatbot       import chatbot_bp

app = Flask(__name__)
CORS(app)

app.register_blueprint(tasks_bp,         url_prefix="/api/tasks")
app.register_blueprint(reflection_bp,    url_prefix="/api/reflection")
app.register_blueprint(notifications_bp, url_prefix="/api/notifications")
app.register_blueprint(physical_bp,      url_prefix="/api/physical")
app.register_blueprint(distraction_bp,   url_prefix="/api/distraction")
app.register_blueprint(chatbot_bp,       url_prefix="/api/chatbot")

@app.route("/")
def index():
    return send_from_directory(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'frontend'),
        'index.html'
    )

if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)