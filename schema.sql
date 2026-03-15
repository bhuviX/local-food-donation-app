CREATE DATABASE IF NOT EXISTS local_food_donation_app;
USE local_food_donation_app;

CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('donor', 'ngo', 'volunteer', 'admin') NOT NULL,
    auth_provider VARCHAR(20) NOT NULL DEFAULT 'local',
    google_uid VARCHAR(255) UNIQUE,
    organization_name VARCHAR(150),
    address VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS donations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    donor_id INT NOT NULL,
    accepted_ngo_id INT NULL,
    food_name VARCHAR(150) NOT NULL,
    meal_category VARCHAR(30) NOT NULL DEFAULT 'mixed',
    food_features VARCHAR(255) NULL,
    quantity VARCHAR(100) NOT NULL,
    meal_count INT NOT NULL DEFAULT 0,
    pickup_time DATETIME NOT NULL,
    expiry_time DATETIME NOT NULL,
    location VARCHAR(255) NOT NULL,
    description TEXT,
    status ENUM('available', 'accepted', 'collected', 'delivered', 'expired', 'removed') DEFAULT 'available',
    requested_at DATETIME NULL,
    collected_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_donations_donor
        FOREIGN KEY (donor_id) REFERENCES users(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_donations_ngo
        FOREIGN KEY (accepted_ngo_id) REFERENCES users(id)
        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS requests (
    id INT AUTO_INCREMENT PRIMARY KEY,
    donation_id INT NULL,
    ngo_id INT NOT NULL,
    request_type ENUM('collection', 'emergency') DEFAULT 'collection',
    title VARCHAR(150) NOT NULL,
    details TEXT,
    quantity_needed VARCHAR(100) NOT NULL,
    location VARCHAR(255) NOT NULL,
    status ENUM('pending', 'accepted', 'collected', 'closed', 'cancelled') DEFAULT 'pending',
    priority ENUM('normal', 'high', 'urgent') DEFAULT 'normal',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_requests_donation
        FOREIGN KEY (donation_id) REFERENCES donations(id)
        ON DELETE SET NULL,
    CONSTRAINT fk_requests_ngo
        FOREIGN KEY (ngo_id) REFERENCES users(id)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS deliveries (
    id INT AUTO_INCREMENT PRIMARY KEY,
    request_id INT NOT NULL,
    volunteer_id INT NULL,
    pickup_status ENUM('open', 'assigned', 'picked_up', 'on_the_way', 'delivered') DEFAULT 'open',
    live_location VARCHAR(255) NULL,
    location_updated_at TIMESTAMP NULL,
    delivery_notes TEXT,
    accepted_at DATETIME NULL,
    delivered_at DATETIME NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_deliveries_request
        FOREIGN KEY (request_id) REFERENCES requests(id)
        ON DELETE CASCADE,
    CONSTRAINT fk_deliveries_volunteer
        FOREIGN KEY (volunteer_id) REFERENCES users(id)
        ON DELETE SET NULL
);
