from backend import create_app

app = create_app()

if __name__ == '__main__':
    # 0.0.0.0 so the ESP32 pill boxes on the same Wi-Fi can reach the server.
    # Keep the reloader on: the reminder scheduler starts in the reloader's serving process.
    app.run(host='0.0.0.0', port=5000, debug=app.config['DEBUG'])
