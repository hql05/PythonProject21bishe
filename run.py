import webbrowser
import threading

from app import create_app, db
from app.routes import init_categories
from app.chat import socketio

app = create_app()

with app.app_context():
    db.create_all()
    init_categories()


def open_browser():
    webbrowser.open_new("http://127.0.0.1:5000")


if __name__ == '__main__':
    threading.Timer(1.5, open_browser).start()
    socketio.run(app, debug=True, host='127.0.0.1', port=5000, allow_unsafe_werkzeug=True)
