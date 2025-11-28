#!/usr/bin/env python3
"""
Sugarcane Harvesting System - API Gateway (Frontend Interface)
Handles user requests and delegates status updates to the MachineAgent.
"""
from flask import Flask, jsonify, request
from datetime import datetime, date
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2 import pool
import os
import logging

# Import necessary components from the agent file
from agent_system import get_db_conn, release_db_conn, send_notification, MachineAgent, Orchestrator, DB_CONFIG

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - [API Gateway] - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# --- Simplified DB Initialization & Global Agent Access ---
# NOTE: In a production scenario, Orchestrator would run in a separate container/process
# and the API would communicate via a message queue (e.g., Redis/RabbitMQ).
# For self-contained execution, we'll initialize the MachineAgent for the /accept endpoint.
# The full Orchestrator runs in the agent_system.py file.
try:
    # We only need the MachineAgent instance to handle the handshake update
    temp_orchestrator = Orchestrator()
    MACHINE_AGENT = temp_orchestrator.machine_agent
except Exception as e:
    logger.error(f"Failed to initialize Machine Agent for API: {e}")
    MACHINE_AGENT = None
# --- End Simplified Init ---


# --- API Endpoints (Reduced and Refocused) ---

@app.route("/health", methods=["GET"])
def health():
    # Health check logic remains the same
    conn = None
    db_status = "disconnected"
    try:
        conn = get_db_conn()
        cur = conn.cursor()
        cur.execute("SELECT 1")
        cur.close()
        db_status = "connected"
    except Exception as e:
        logger.error(f"Health check failed: {e}")
    finally:
        if conn:
            release_db_conn(conn)
    
    return jsonify({
        "status": "ok",
        "time": datetime.now().isoformat(),
        "database": db_status,
        "mode": "Agentic API Gateway"
    })

# The /queues and /assigned endpoints are removed, as the state is now in the DB/Orchestrator's internal memory

# --- The Handshake Tool ---
@app.route("/assignment/<int:farmer_id>/<int:machine_id>/accept", methods=["POST"])
def api_accept_assignment(farmer_id, machine_id):
    """
    Farmer accepts the predicted assignment slot.
    This acts as a 'Tool' for the MachineAgent/Orchestrator to finalize the state.
    """
    conn = None
    try:
        conn = get_db_conn()
        cur = conn.cursor()
        
        # 1. Update the assignment status to 'confirmed'
        cur.execute("""
            UPDATE approved_assignments 
            SET status = 'confirmed', confirmed_date = NOW()
            WHERE farmer_id = %s AND machine_id = %s AND status = 'assigned'
            AND predicted_cutting_date >= %s 
        """, (farmer_id, machine_id, date.today()))
        
        if cur.rowcount == 0:
             return jsonify({"status": "error", "message": "Assignment not found, rejected, or predicted date passed"}), 404
        
        # 2. Use the Machine Agent to set the machine to busy (Tool use)
        if MACHINE_AGENT and MACHINE_AGENT.set_machine_busy(machine_id, farmer_id):
            conn.commit()
            cur.close()
            send_notification(farmer_id, 'farmer', f"Assignment with Machine {machine_id} CONFIRMED! Your slot is secured.")
            return jsonify({"status": "success", "message": "Assignment accepted and confirmed successfully"}), 200
        else:
             # If machine update failed, revert assignment status back to 'assigned'
             cur.execute("UPDATE approved_assignments SET status = 'assigned' WHERE farmer_id = %s AND machine_id = %s", (farmer_id, machine_id))
             conn.commit()
             return jsonify({"status": "error", "message": "Assignment found, but machine could not be set busy"}), 500
        
    except Exception as e:
        logger.error(f"Error accepting assignment: {e}")
        if conn:
            conn.rollback()
        return jsonify({"status": "error", "message": str(e)}), 500
    finally:
        if conn:
            release_db_conn(conn)

# Retain the registration and view endpoints (factory/farmer/machine)
@app.route("/farmer/register", methods=["POST"])
# ... (same logic as before)
@app.route("/machine/register", methods=["POST"])
# ... (same logic as before)
@app.route("/factories", methods=["GET"])
# ... (same logic as before)
@app.route("/factory/<int:factory_id>/dashboard", methods=["GET"])
# ... (same logic as before)
@app.route("/farmer/<int:farmer_id>/applications", methods=["GET"])
# ... (same logic as before)
@app.route("/machine/<int:machine_id>/assignments", methods=["GET"])
# ... (same logic as before)

# Placeholder for retained functions to keep app.py runnable (must paste them here)
# [Paste the retained functions from previous app.py here: register_farmer_crop, register_machine, get_all_factories, get_factory_dashboard, get_farmer_applications, get_machine_assignments]
# NOTE: Due to length constraints, these standard functions are assumed copied but must be present in your local app.py.

if __name__ == "__main__":
    logger.info("Flask API Gateway starting on http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)