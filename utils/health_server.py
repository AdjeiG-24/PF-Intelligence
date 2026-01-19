"""
Health check server for ProFeed Intelligence System.

Provides HTTP endpoint for UptimeRobot monitoring.
"""

from flask import Flask, jsonify
import threading
import time
import os

app = Flask(__name__)

# Global state (thread-safe for our use case)
last_poll_time = time.time()
start_time = time.time()


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint for UptimeRobot."""
    uptime = time.time() - start_time
    time_since_last_poll = time.time() - last_poll_time

    # Consider unhealthy if no poll in last 2 minutes (120 seconds)
    is_healthy = time_since_last_poll < 120

    status = {
        "status": "healthy" if is_healthy else "unhealthy",
        "uptime_seconds": int(uptime),
        "last_poll_seconds_ago": int(time_since_last_poll),
        "timestamp": time.time()
    }

    # Return 200 if healthy, 503 if unhealthy
    status_code = 200 if is_healthy else 503

    return jsonify(status), status_code


def update_last_poll():
    """
    Update the last poll timestamp.

    Call this from the main loop after each successful poll.
    """
    global last_poll_time
    last_poll_time = time.time()


def start_health_server():
    """
    Start Flask health check server in background thread.

    Uses PORT environment variable (for Render.com) or defaults to 8080.
    """
    # Use Render's PORT env var if available, otherwise default to 8080
    port = int(os.environ.get('PORT', 8080))

    def run():
        # Disable Flask's default logging for cleaner output
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)

        app.run(host='0.0.0.0', port=port, debug=False)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    print(f"🏥 Health check server started on port {port}")
    print(f"   Access at: http://localhost:{port}/health")


if __name__ == '__main__':
    # Test health server
    print("Starting health check server...")
    start_health_server(8080)

    print("\n✅ Server is running!")
    print("   Visit http://localhost:8080/health to test")
    print("\nSimulating polling...")

    try:
        for i in range(10):
            print(f"\n[{i+1}/10] Simulating poll...")
            update_last_poll()
            print(f"  Last poll updated to: {time.strftime('%H:%M:%S')}")
            time.sleep(5)

        print("\n⏰ Waiting 2+ minutes to trigger unhealthy status...")
        time.sleep(130)
        print("\n  Visit http://localhost:8080/health now - should show unhealthy!")

        input("\nPress Enter to exit...")

    except KeyboardInterrupt:
        print("\n\n⛔ Stopped")
