# ---------------------------------------------------------------
# app.py — Main Flask application entry point
# Run: python app.py
# ---------------------------------------------------------------
from flask import Flask, send_from_directory
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(
    __name__,
    static_folder="frontend/static",
    template_folder="frontend/templates"
)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

# ---------------------------------------------------------------
# Register all route blueprints
# ---------------------------------------------------------------
from backend.routes.sensor    import sensor_bp
from backend.routes.dashboard import dashboard_bp
from backend.routes.analytics import analytics_bp
from backend.routes.meals     import meals_bp
from backend.routes.timetable import timetable_bp
from backend.routes.alerts    import alerts_bp
from backend.routes.settings  import settings_bp
from backend.routes.export    import export_bp

app.register_blueprint(sensor_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(analytics_bp)
app.register_blueprint(meals_bp)
app.register_blueprint(timetable_bp)
app.register_blueprint(alerts_bp)
app.register_blueprint(settings_bp)
app.register_blueprint(export_bp)


# ---------------------------------------------------------------
# Serve the single-page frontend
# All non-API routes return index.html (SPA routing)
# ---------------------------------------------------------------
@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_frontend(path):
    # If it's a static file, serve it directly
    static_file = os.path.join(app.static_folder, path)
    if path and os.path.exists(static_file):
        return send_from_directory(app.static_folder, path)
    # Otherwise serve the SPA shell
    return send_from_directory(app.template_folder, "index.html")


# ---------------------------------------------------------------
# Global error handlers — return JSON for API errors
# ---------------------------------------------------------------
@app.errorhandler(404)
def not_found(e):
    return {"error": "Not found"}, 404


@app.errorhandler(500)
def server_error(e):
    return {"error": "Internal server error", "detail": str(e)}, 500


if __name__ == "__main__":
    # debug=True gives helpful error pages during development
    app.run(debug=True, host="0.0.0.0", port=5000)
