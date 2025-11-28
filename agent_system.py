#!/usr/bin/env python3
"""
Sugarcane Harvesting System - Multi-Agent System Core
Runs the autonomous allocation and status management.
"""

import logging
import os
from datetime import date, timedelta
from time import sleep

import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2 import pool
from collections import deque


DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "database": os.getenv("DB_NAME", "sugarcane_harvest"),
    "user": os.getenv("DB_USER", "sugarcane_user"),
    "password": os.getenv("DB_PASSWORD", "secure_password_123"),
    "port": int(os.getenv("DB_PORT", 5432))
}
FACTORY_IDS = list(range(1, 3))
MATURITY_DAYS = 300


logging.basicConfig(level=logging.INFO, format='%(asctime)s - [Agent:%(name)s] - %(levelname)s - %(message)s')


db_pool = pool.SimpleConnectionPool(1, 10, **DB_CONFIG)

def get_db_conn():
    return db_pool.getconn()

def release_db_conn(conn):
    db_pool.putconn(conn)

def send_notification(user_id, user_type, message):
    """Log notification to DB (Simulating external messaging)"""
    conn = None
    try:
        conn = get_db_conn()
        cur = conn.cursor()
        if user_type == 'machine_owner':
            # Look up owner_id from machine_id if necessary, but here we assume user_id is the final recipient ID
            pass
        cur.execute("""
            INSERT INTO notifications (user_id, user_type, message, sent_at)
            VALUES (%s, %s, %s, NOW())
        """, (user_id, user_type, message))
        conn.commit()
        cur.close()
        logging.getLogger(user_type.capitalize() + "Agent").info(f"Notification Sent to {user_type} {user_id}: {message}")
    except Exception as e:
        logging.getLogger("NotificationAgent").error(f"Failed to log notification: {e}")
    finally:
        if conn:
            release_db_conn(conn)


# --- AGENT DEFINITIONS ---

class MaturityAgent:
    """Monitors farmer applications and promotes mature crops to the 'Ready' queue."""
    def __init__(self):
        self.logger = logging.getLogger("MaturityAgent")

    def run_check(self) -> list:
        """
        Retrieves all pending applications where the crop is mature.
        Returns a list of farmer application records (dicts).
        """
        self.logger.info("Checking for newly mature crops...")
        conn = None
        ready_crops = []
        today = date.today()
        
        try:
            conn = get_db_conn()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            
        
            cur.execute("""
                SELECT application_id, farmer_id, acres, factory_id, planting_date, submission_date
                FROM farmer_applications
                WHERE status = 'pending' AND (
                    (EXTRACT(epoch FROM (%s::date - planting_date)) / 86400) >= %s
                )
            """, (today, MATURITY_DAYS))
            
            ready_crops = cur.fetchall()
            self.logger.info(f"Found {len(ready_crops)} applications ready for harvest.")
            cur.close()
        except Exception as e:
            self.logger.error(f"Error checking maturity: {e}")
        finally:
            if conn:
                release_db_conn(conn)
        
        return ready_crops


class MachineAgent:
    """Manages the status of harvesting machines."""
    def __init__(self, assigned_jobs):
        self.logger = logging.getLogger("MachineAgent")
        self.assigned_jobs = assigned_jobs # Shared memory of pending assignments
    
    def get_idle_machines(self) -> dict:
        """Returns a dict {factory_id: [machine_id, ...]} of idle machines."""
        conn = None
        idle_machines = {fid: deque() for fid in FACTORY_IDS}
        try:
            conn = get_db_conn()
            cur = conn.cursor(cursor_factory=RealDictCursor)
            cur.execute("SELECT machine_id, factory_id FROM machine_logs WHERE status = 'idle'")
            rows = cur.fetchall()
            
            for r in rows:
                fid = int(r['factory_id'])
                if fid in idle_machines:
                    idle_machines[fid].append(int(r['machine_id']))
            
            self.logger.info(f"Loaded {sum(len(q) for q in idle_machines.values())} idle machines.")
            cur.close()
        except Exception as e:
            self.logger.error(f"Error loading machines: {e}")
        finally:
            if conn:
                release_db_conn(conn)
        
        return idle_machines
    
    def set_machine_busy(self, machine_id, farmer_id):
        """Called by Orchestrator on farmer acceptance."""
        conn = None
        try:
            conn = get_db_conn()
            cur = conn.cursor()
            cur.execute("""
                UPDATE machine_logs 
                SET status = 'busy' 
                WHERE machine_id = %s AND status = 'idle'
            """, (machine_id,))
            conn.commit()
            if cur.rowcount > 0:
                self.logger.info(f"Machine {machine_id} status set to BUSY for Farmer {farmer_id}.")
                send_notification(machine_id, 'machine_owner', f"Assignment with Farmer {farmer_id} CONFIRMED! Machine is now BUSY.")
                return True
            else:
                self.logger.warning(f"Machine {machine_id} could not be set busy (already busy or nonexistent).")
                return False
        except Exception as e:
            self.logger.error(f"Error setting machine busy: {e}")
            if conn: conn.rollback()
            return False
        finally:
            if conn: release_db_conn(conn)


class AllocationAgent:
    """Performs the optimal matching of farmers and machines based on constraints."""
    def __init__(self, assigned_jobs):
        self.logger = logging.getLogger("AllocationAgent")
        self.assigned_jobs = assigned_jobs # Shared memory for pending assignments

    def get_factory_capacity(self, factory_id):
        conn = None
        try:
            conn = get_db_conn()
            cur = conn.cursor()
            cur.execute("SELECT daily_capacity FROM factories WHERE factory_id = %s", (factory_id,))
            result = cur.fetchone()
            cur.close()
            return result[0] if result else 50000
        except Exception as e:
            self.logger.error(f"Error getting factory capacity: {e}")
            return 50000
        finally:
            if conn: release_db_conn(conn)

    def match_and_assign(self, ready_crops: list, idle_machines: dict) -> list:
        """
        The core optimization logic (currently FCFS/Capacity, can be ML-driven).
        Returns a list of requested assignments.
        """
        requested_assignments = []
        daily_intake = {fid: 0 for fid in FACTORY_IDS}

        # 1. Prioritize crops by submission date (FCFS for mature crops)
        ready_crops.sort(key=lambda x: x['submission_date'])

        for crop in ready_crops:
            fid = int(crop['factory_id'])
            production = float(crop['acres']) * 1000 # Simplistic Yield (ML improvement here)
            capacity = self.get_factory_capacity(fid)
            
            if fid not in idle_machines or not idle_machines[fid]:
                continue
            
            if daily_intake[fid] + production > capacity:
                continue

            # 2. MATCH (Optimal step)
            machine_id = idle_machines[fid].popleft() # FCFS Machine selection
            
            daily_intake[fid] += production
            
            assignment = {
                "factory_id": fid,
                "farmer_id": int(crop['farmer_id']),
                "machine_id": machine_id,
                "assigned_date": date.today(),
                "production": production,
                "predicted_cutting_date": date.today() + timedelta(days=7),
                "application_id": crop['application_id']
            }
            requested_assignments.append(assignment)
            self.logger.info(f"REQUESTED: Farmer {assignment['farmer_id']} → Machine {machine_id} (Factory {fid})")

        return requested_assignments

    def persist_requests(self, requests_list: list):
        """Persist assignment requests and notify parties."""
        conn = None
        try:
            conn = get_db_conn()
            cur = conn.cursor()
            
            for req in requests_list:
                # Insert assignment with 'assigned' status (Pending Confirmation)
                cur.execute("""
                    INSERT INTO approved_assignments 
                    (factory_id, farmer_id, machine_id, assigned_date, production, predicted_cutting_date, status)
                    VALUES (%s, %s, %s, %s, %s, %s, 'assigned')
                """, (req['factory_id'], req['farmer_id'], req['machine_id'], 
                      req['assigned_date'], req['production'], req['predicted_cutting_date']))
                
                # Update farmer application status to 'approved'
                cur.execute("""
                    UPDATE farmer_applications 
                    SET status = 'approved' 
                    WHERE application_id = %s
                """, (req['application_id'],))
                
                # 3. Store in Orchestrator's shared memory for the Handshake Agent (implicitly handled by the orchestrator loop)
                self.assigned_jobs[(req['farmer_id'], req['machine_id'])] = {
                    "request_time": datetime.now(),
                    "status": "assigned"
                }

                # Notify farmer
                send_notification(
                    req['farmer_id'], 
                    'farmer', 
                    f"Assignment Slot Requested! Machine {req['machine_id']} matched. Expected cutting: {req['predicted_cutting_date']}. Please CONFIRM via the app."
                )
                
                # Notify machine owner (MachineAgent will handle setting to busy upon confirmation)
                send_notification(
                    req['machine_id'], 
                    'machine_owner', 
                    f"New PENDING Assignment REQUEST: Farmer {req['farmer_id']} at Factory {req['factory_id']}. Await Farmer Confirmation."
                )
                
            conn.commit()
            cur.close()
        except Exception as e:
            self.logger.error(f"DB persist error: {e}")
            if conn: conn.rollback()
        finally:
            if conn: release_db_conn(conn)


class Orchestrator:
    """The central component managing agent execution and shared state."""
    def __init__(self):
        self.logger = logging.getLogger("Orchestrator")
        # Shared state for tracking assignments pending handshake
        self.assigned_jobs = {} # Key: (farmer_id, machine_id)
        self.maturity_agent = MaturityAgent()
        self.machine_agent = MachineAgent(self.assigned_jobs)
        self.allocation_agent = AllocationAgent(self.assigned_jobs)
        self.HANDSHAKE_TIMEOUT = timedelta(hours=24)
        

    def run_agent_cycle(self):
        """The main autonomous loop (replaces the daily cron job)."""
        self.logger.info("--- Starting Autonomous Agent Cycle ---")

        # 1. Maturity Agent: Senses the environment (DB) for ready tasks
        ready_crops = self.maturity_agent.run_check()
        
        # 2. Machine Agent: Senses available resources
        idle_machines = self.machine_agent.get_idle_machines()

        if not ready_crops or sum(len(q) for q in idle_machines.values()) == 0:
            self.logger.info("No new assignments possible. Skipping Allocation.")
        else:
            # 3. Allocation Agent: Plans and Acts (matches)
            requested_assignments = self.allocation_agent.match_and_assign(
                ready_crops, idle_machines
            )
            
            if requested_assignments:
                # 4. Persistence and Notification (Action)
                self.allocation_agent.persist_requests(requested_assignments)
        
        # 5. Handshake Agent (Integrated): Monitors and self-corrects based on time
        self._check_handshake_timeouts()
        
        self.logger.info("--- Agent Cycle Complete ---")

    def _check_handshake_timeouts(self):
        """Handshake agent logic: checks for assignments past the 24h confirmation window."""
        now = datetime.now()
        timed_out_jobs = []
        conn = None

        # Identify timed-out jobs from the internal state
        for (f_id, m_id), job_data in list(self.assigned_jobs.items()):
            if job_data['status'] == 'assigned' and now - job_data['request_time'] > self.HANDSHAKE_TIMEOUT:
                timed_out_jobs.append((f_id, m_id))

        if not timed_out_jobs:
            return

        self.logger.warning(f"Found {len(timed_out_jobs)} assignments that timed out.")
        
        # Database transaction for cleanup
        try:
            conn = get_db_conn()
            cur = conn.cursor()
            
            for f_id, m_id in timed_out_jobs:
                # 1. Update assignment status to 'rejected'
                cur.execute("""
                    UPDATE approved_assignments 
                    SET status = 'rejected' 
                    WHERE farmer_id = %s AND machine_id = %s AND status = 'assigned'
                """, (f_id, m_id))
                
                # 2. Find the original farmer application and revert to 'pending'
                cur.execute("""
                    SELECT application_id FROM farmer_applications 
                    WHERE farmer_id = %s AND status = 'approved' 
                    ORDER BY submission_date DESC LIMIT 1
                """, (f_id,))
                app_id = cur.fetchone()
                
                if app_id:
                    cur.execute("""
                        UPDATE farmer_applications 
                        SET status = 'pending' 
                        WHERE application_id = %s
                    """, (app_id[0],))
                
                # 3. Notify farmer of rejection
                send_notification(f_id, 'farmer', f"Assignment for Machine {m_id} expired due to no confirmation (24h timeout). You are back in the pending queue.")
                # 4. Remove from internal tracking
                del self.assigned_jobs[(f_id, m_id)]
            
            conn.commit()
            cur.close()
        except Exception as e:
            self.logger.error(f"Error processing timeouts: {e}")
            if conn: conn.rollback()
        finally:
            if conn: release_db_conn(conn)

    def start_scheduler(self):
        """Starts the periodic execution of the agent cycle."""
        from apscheduler.schedulers.background import BackgroundScheduler
        from datetime import datetime
        
        sched = BackgroundScheduler()
        # The agents will run the full cycle every 5 minutes for demonstration
        sched.add_job(
            self.run_agent_cycle, 
            'interval', 
            minutes=5, 
            next_run_time=datetime.now() + timedelta(seconds=10)
        )
        sched.start()
        self.logger.info("Agent Orchestrator started - Cycle running every 5 minutes.")
        
        # Keep the main thread alive for the scheduler
        while True:
            sleep(1)


if __name__ == "__main__":
    orchestrator = Orchestrator()
    orchestrator.start_scheduler()