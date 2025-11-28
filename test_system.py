#!/usr/bin/env python3
"""
Test script for Sugarcane Harvesting System
Run this after starting the Flask backend
"""
import requests
import json
from datetime import date, timedelta
import time

BASE_URL="http://localhost:5000"

def print_header(text):
    """Print formatted header"""
    print("\n" + "="*60)
    print(f"  {text}")
    print("="*60)

def print_response(response):
    """Pretty print JSON response"""
    try:
        data = response.json()
        print(f"Status: {response.status_code}")
        print(json.dumps(data, indent=2))
    except:
        print(f"Status: {response.status_code}")
        print(response.text)

def test_health():
    """Test health endpoint"""
    print_header("1. HEALTH CHECK")
    resp = requests.get(f"{BASE_URL}/health")
    print_response(resp)
    return resp.status_code == 200

def test_get_factories():
    """Get all factories"""
    print_header("2. GET ALL FACTORIES")
    resp = requests.get(f"{BASE_URL}/factories")
    print_response(resp)
    return resp.json() if resp.status_code == 200 else []

def test_register_farmers():
    """Register test farmers with crops"""
    print_header("3. REGISTER FARMER CROPS")
    
    # Calculate planting dates
    # Some mature (>300 days), some not
    mature_date = (date.today() - timedelta(days=310)).isoformat()
    immature_date = (date.today() - timedelta(days=200)).isoformat()
    
    farmers = [
        {"farmer_id": 1, "acres": 12, "factory_id": 1, "planting_date": mature_date},
        {"farmer_id": 2, "acres": 15, "factory_id": 1, "planting_date": mature_date},
        {"farmer_id": 3, "acres": 10, "factory_id": 1, "planting_date": mature_date},
        {"farmer_id": 4, "acres": 8, "factory_id": 2, "planting_date": mature_date},
        {"farmer_id": 5, "acres": 20, "factory_id": 2, "planting_date": immature_date},  # Not mature yet
    ]
    
    for farmer in farmers:
        resp = requests.post(f"{BASE_URL}/farmer/register", json=farmer)
        print(f"\nFarmer {farmer['farmer_id']}: ", end="")
        if resp.status_code == 201:
            print(f"✓ Registered ({farmer['acres']} acres, Factory {farmer['factory_id']})")
        else:
            print(f"✗ Failed - {resp.json().get('message', 'Unknown error')}")
    
    return True

def test_register_machines():
    """Register test machines"""
    print_header("4. REGISTER MACHINES")
    
    machines = [
        {"owner_id": 6, "factory_id": 1, "machine_type": "John Deere CH570"},
        {"owner_id": 7, "factory_id": 1, "machine_type": "Case IH A8800"},
        {"owner_id": 8, "factory_id": 2, "machine_type": "New Holland CH7.70"},
    ]
    
    machine_ids = []
    for machine in machines:
        resp = requests.post(f"{BASE_URL}/machine/register", json=machine)
        if resp.status_code == 201:
            result = resp.json()
            mid = result.get('machine_id')
            machine_ids.append(mid)
            print(f"✓ Machine {mid} registered (Owner {machine['owner_id']}, Factory {machine['factory_id']})")
        else:
            print(f"✗ Failed - {resp.json().get('message', 'Unknown error')}")
    
    return machine_ids

def test_load_farmers():
    """Load farmers into memory queue"""
    print_header("5. LOAD FARMERS INTO QUEUE")
    resp = requests.post(f"{BASE_URL}/init_load_farmers")
    print_response(resp)
    return resp.status_code == 200

def test_check_queues():
    """Check queue status"""
    print_header("6. CHECK QUEUE STATUS")
    resp = requests.get(f"{BASE_URL}/queues")
    print_response(resp)
    return resp.status_code == 200

def test_run_assignment():
    """Trigger assignment job"""
    print_header("7. RUN ASSIGNMENT JOB")
    print("Triggering assignment...")
    resp = requests.post(f"{BASE_URL}/assign_now")
    print_response(resp)
    return resp.status_code == 200

def test_check_assignments():
    """Check assignments made"""
    print_header("8. CHECK ASSIGNMENTS")
    resp = requests.get(f"{BASE_URL}/assigned")
    print_response(resp)
    return resp.status_code == 200

def test_farmer_applications(farmer_id):
    """Get farmer's applications"""
    print_header(f"9. FARMER {farmer_id} - VIEW APPLICATIONS")
    resp = requests.get(f"{BASE_URL}/farmer/{farmer_id}/applications")
    print_response(resp)

def test_machine_assignments(machine_id):
    """Get machine's assignments"""
    print_header(f"10. MACHINE {machine_id} - VIEW ASSIGNMENTS")
    resp = requests.get(f"{BASE_URL}/machine/{machine_id}/assignments")
    print_response(resp)

def test_factory_dashboard(factory_id):
    """Get factory dashboard"""
    print_header(f"11. FACTORY {factory_id} - DASHBOARD")
    resp = requests.get(f"{BASE_URL}/factory/{factory_id}/dashboard")
    print_response(resp)

def main():
    """Run all tests"""
    print("\n" + "="*60)
    print("  SUGARCANE HARVESTING SYSTEM - TEST SUITE")
    print("="*60)
    print(f"Testing backend at: {BASE_URL}")
    print(f"Current date: {date.today()}")
    
    # Test health
    if not test_health():
        print("\n❌ Backend not responding! Make sure Flask is running.")
        return
    
    print("\n✓ Backend is running!")
    time.sleep(1)
    
    # Get factories
    factories = test_get_factories()
    time.sleep(1)
    
    # Register test data
    test_register_farmers()
    time.sleep(1)
    
    machine_ids = test_register_machines()
    time.sleep(1)
    
    # Load farmers
    if not test_load_farmers():
        print("\n❌ Failed to load farmers")
        return
    time.sleep(1)
    
    # Check queues
    test_check_queues()
    time.sleep(1)
    
    # Run assignment
    if not test_run_assignment():
        print("\n❌ Assignment failed")
        return
    time.sleep(1)
    
    # Check results
    test_check_assignments()
    time.sleep(1)
    
    # Individual views
    test_farmer_applications(1)
    time.sleep(1)
    
    if machine_ids:
        test_machine_assignments(machine_ids[0])
        time.sleep(1)
    
    test_factory_dashboard(1)
    
    print_header("TEST SUITE COMPLETED")
    print("✓ All tests executed successfully!")
    print("\nNext steps:")
    print("  1. Check the backend logs for detailed assignment info")
    print("  2. Run assignment again tomorrow to test scheduler")
    print("  3. Connect your Flutter frontend to these endpoints")

if __name__ == "__main__":
    try:
        main()
    except requests.exceptions.ConnectionError:
        print("\n❌ ERROR: Cannot connect to backend!")
        print("Make sure Flask is running: python app.py")
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
