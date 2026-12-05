-- ScholarFlow Relational SQL Schema
-- Compatible with SQLite (local dev) and PostgreSQL (Render production)

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(255) NOT NULL UNIQUE,
    full_name VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'student', -- student | institute_verifier | department_approver | admin
    institution VARCHAR(255) NOT NULL DEFAULT 'SR Group of Institutions',
    department VARCHAR(255) NOT NULL DEFAULT 'Computer Science',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS student_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    roll_number VARCHAR(64) NOT NULL DEFAULT '',
    phone VARCHAR(32) NOT NULL DEFAULT '',
    institution VARCHAR(255) NOT NULL DEFAULT '',
    course VARCHAR(120) NOT NULL DEFAULT '',
    semester VARCHAR(32) NOT NULL DEFAULT '',
    category VARCHAR(64) NOT NULL DEFAULT 'General',
    annual_income REAL NOT NULL DEFAULT 0,
    academic_percentage REAL NOT NULL DEFAULT 0,
    bank_account_last4 VARCHAR(8) NOT NULL DEFAULT '',
    bank_ifsc VARCHAR(24) NOT NULL DEFAULT '',
    id_document_ref VARCHAR(64) NOT NULL DEFAULT '',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS schemes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code VARCHAR(64) NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    provider_name VARCHAR(255) NOT NULL,
    provider_type VARCHAR(64) NOT NULL, -- Institution | Foundation | CSR | Government-Linked
    category VARCHAR(64) NOT NULL,
    description TEXT NOT NULL,
    award_amount REAL NOT NULL,
    max_income REAL NOT NULL DEFAULT 800000,
    min_percentage REAL NOT NULL DEFAULT 60,
    eligible_categories_json TEXT NOT NULL DEFAULT '["All"]',
    required_documents_json TEXT NOT NULL DEFAULT '["Income Certificate","Academic Marksheet","Institute ID Card","Bank Passbook"]',
    deadline VARCHAR(32) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reference_no VARCHAR(64) NOT NULL UNIQUE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    status VARCHAR(64) NOT NULL DEFAULT 'submitted',
    statement_of_purpose TEXT NOT NULL DEFAULT '',
    submitted_snapshot_json TEXT NOT NULL DEFAULT '{}',
    precheck_results_json TEXT NOT NULL DEFAULT '{}',
    has_eligibility_flag BOOLEAN NOT NULL DEFAULT 0,
    has_duplicate_flag BOOLEAN NOT NULL DEFAULT 0,
    institute_remarks TEXT NOT NULL DEFAULT '',
    department_remarks TEXT NOT NULL DEFAULT '',
    rejection_reason TEXT NOT NULL DEFAULT '',
    submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doc_type VARCHAR(120) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    mime_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
    size_bytes INTEGER NOT NULL DEFAULT 0,
    verified_status VARCHAR(32) NOT NULL DEFAULT 'pending',
    uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    actor_name VARCHAR(255) NOT NULL,
    actor_role VARCHAR(64) NOT NULL,
    action VARCHAR(120) NOT NULL,
    from_status VARCHAR(64) NOT NULL DEFAULT '',
    to_status VARCHAR(64) NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL UNIQUE REFERENCES applications(id) ON DELETE CASCADE,
    reference_no VARCHAR(64) NOT NULL,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheme_id INTEGER NOT NULL REFERENCES schemes(id) ON DELETE CASCADE,
    sanctioned_amount REAL NOT NULL,
    batch_code VARCHAR(64) NOT NULL DEFAULT '',
    utr_number VARCHAR(120) NOT NULL DEFAULT '',
    status VARCHAR(64) NOT NULL DEFAULT 'sanctioned',
    remarks TEXT NOT NULL DEFAULT '',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS grievances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_no VARCHAR(64) NOT NULL UNIQUE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    application_id INTEGER REFERENCES applications(id) ON DELETE SET NULL,
    subject VARCHAR(255) NOT NULL,
    category VARCHAR(64) NOT NULL DEFAULT 'Status Delay',
    description TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'open',
    resolution_note TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    message TEXT NOT NULL,
    level VARCHAR(32) NOT NULL DEFAULT 'info',
    is_read BOOLEAN NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);
