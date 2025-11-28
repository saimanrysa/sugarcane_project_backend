-- SUGARCANE HARVESTING SYSTEM SCHEMA FOR POSTGRESQL

-- 1. USERS table (Required for 'farmer_id', 'owner_id', and machine assignments)
CREATE TABLE IF NOT EXISTS users (
    user_id SERIAL PRIMARY KEY,
    full_name VARCHAR(255) NOT NULL,
    user_type VARCHAR(50) NOT NULL, -- 'farmer', 'machine_owner'
    location VARCHAR(255)
);

-- Seed test users (Farmers 1-5, Owners 6-8 used in test_system.py)
INSERT INTO users (user_id, full_name, user_type, location) VALUES
(1, 'Test Farmer 1', 'farmer', 'North Zone'),
(2, 'Test Farmer 2', 'farmer', 'North Zone'),
(3, 'Test Farmer 3', 'farmer', 'North Zone'),
(4, 'Test Farmer 4', 'farmer', 'South Zone'),
(5, 'Test Farmer 5', 'farmer', 'South Zone'),
(6, 'Owner Six', 'machine_owner', 'North Zone'),
(7, 'Owner Seven', 'machine_owner', 'North Zone'),
(8, 'Owner Eight', 'machine_owner', 'South Zone')
ON CONFLICT (user_id) DO NOTHING;


-- 2. FACTORIES table (Required by /factories, get_factory_capacity(), dashboard)
CREATE TABLE IF NOT EXISTS factories (
    factory_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    location VARCHAR(255) NOT NULL,
    -- 'daily_capacity' is specifically queried
    daily_capacity INT NOT NULL 
);

-- Seed data for Factory IDs 1, 2, 3
INSERT INTO factories (factory_id, name, location, daily_capacity) VALUES
(1, 'Factory Alpha', 'North Zone', 500000), -- 500 tonnes in kg
(2, 'Factory Beta', 'South Zone', 750000),
(3, 'Factory Gamma', 'East Zone', 600000)
ON CONFLICT (factory_id) DO NOTHING;


-- 3. FARMER_APPLICATIONS table (Required for farmer registration and assignment logic)
CREATE TABLE IF NOT EXISTS farmer_applications (
    application_id SERIAL PRIMARY KEY,
    farmer_id INT REFERENCES users(user_id) NOT NULL, 
    acres DECIMAL(10, 2) NOT NULL,
    factory_id INT REFERENCES factories(factory_id) NOT NULL,
    planting_date DATE,
    submission_date DATE,
    status VARCHAR(50) DEFAULT 'pending',
    -- Tonnage estimate is used in your init_load_farmer_applications logic
    tonnage_estimate DECIMAL(10, 2) DEFAULT 0 
);


-- 4. MACHINE_LOGS table (Required for machine registration and availability)
CREATE TABLE IF NOT EXISTS machine_logs (
    machine_id SERIAL PRIMARY KEY,
    owner_id INT REFERENCES users(user_id) NOT NULL, 
    factory_id INT REFERENCES factories(factory_id) NOT NULL,
    status VARCHAR(50) DEFAULT 'idle',
    registered_date DATE,
    machine_type VARCHAR(100), -- Used in machine/register endpoint
    registration_number VARCHAR(100) UNIQUE,
    -- capacity_tonnes_per_day is used in previous schemas, keeping for completeness
    capacity_tonnes_per_day INT DEFAULT 50 
);


-- 5. APPROVED_ASSIGNMENTS table (The table where assignments are persisted)
CREATE TABLE IF NOT EXISTS approved_assignments (
    assignment_id SERIAL PRIMARY KEY,
    factory_id INT REFERENCES factories(factory_id) NOT NULL,
    farmer_id INT REFERENCES users(user_id) NOT NULL,
    machine_id INT REFERENCES machine_logs(machine_id) NOT NULL,
    assigned_date DATE NOT NULL,
    production DECIMAL(10, 2), 
    predicted_cutting_date DATE,
    status VARCHAR(50) DEFAULT 'assigned'
);


-- 6. NOTIFICATIONS table (Used by all notification functions)
CREATE TABLE IF NOT EXISTS notifications (
    notification_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    user_type VARCHAR(50) NOT NULL,
    message TEXT NOT NULL,
    sent_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);


-- 7. Dummy table (Not strictly required by endpoints but added in your previous code)
CREATE TABLE IF NOT EXISTS crop_types (
    type_id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL
);