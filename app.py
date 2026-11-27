import os
from backend import create_app

app = create_app()

if __name__ == '__main__':
    # Use host 0.0.0.0 so the app is reachable from other devices on the network
    app.run(host='0.0.0.0', port=5000, debug=app.config.get('DEBUG', True))
