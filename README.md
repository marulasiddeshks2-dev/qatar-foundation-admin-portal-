# Qatar Foundation — Admin Portal Backend

> **Tech Stack:** Python · Flask · SQLAlchemy (SQLite)  
> Built for the CertifyMe Full Stack Intern Assessment

---

## Project Structure

```
qatar_portal/
├── app.py               ← Flask application (all routes + models)
├── requirements.txt     ← Python dependencies
├── qatar_portal.db      ← SQLite database (auto-created on first run)
└── templates/
    ├── base.html        ← Shared layout
    ├── login.html       ← US-1.2
    ├── signup.html      ← US-1.1
    ├── forgot_password.html  ← US-1.3
    ├── reset_password.html   ← US-1.3
    └── dashboard.html   ← US-2.1 → US-2.6
```

---

## Quick Start

```bash
# 1. Clone the repo and navigate to the backend folder
cd qatar_portal

# 2. Create and activate a virtual environment
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the server
python app.py
# → Listening on http://127.0.0.1:5000
```

The SQLite database (`qatar_portal.db`) and all tables are created automatically on first run — no migrations needed.

---

## Integrating with the Existing UI

The repository already ships a complete Admin UI (HTML/CSS/JS).  
The backend provides **two integration points**:

### Option A — Templates (default)
Flask serves the HTML pages directly from the `templates/` folder.  
Simply place the existing HTML files inside `templates/` and update
the Jinja2 `{% extends %}` / `{% block %}` directives if needed.

### Option B — Static Hosting + API
If the UI is served statically (e.g. via GitHub Pages, Nginx, or a
separate dev server), configure CORS:

```python
# Add to app.py
from flask_cors import CORS
CORS(app, supports_credentials=True,
     origins=["http://localhost:3000"])  # adjust as needed
```
Then point all fetch calls in the UI JavaScript to `http://localhost:5000/api/...`.

---

## API Reference

All endpoints accept and return `application/json`.

### Authentication

| Method | Route | Description |
|--------|-------|-------------|
| POST | `/api/auth/signup` | Register a new admin (US-1.1) |
| POST | `/api/auth/login` | Login + start session (US-1.2) |
| POST | `/api/auth/logout` | End session |
| GET  | `/api/auth/me` | Return current admin info |
| POST | `/api/auth/forgot-password` | Request reset link (US-1.3) |
| POST | `/api/auth/reset-password` | Consume token + set new password |

#### POST `/api/auth/signup`
```json
// Request
{
  "name": "Jane Doe",
  "email": "jane@example.com",
  "password": "supersecret",
  "confirm_password": "supersecret"
}

// 201 Success
{ "success": true, "message": "Account created. Please log in." }

// 400 Validation error
{ "success": false, "errors": ["Password must be at least 8 characters."] }

// 409 Duplicate email
{ "success": false, "errors": ["An account with this email already exists."] }
```

#### POST `/api/auth/login`
```json
// Request
{
  "email": "jane@example.com",
  "password": "supersecret",
  "remember_me": true
}

// 200 Success
{ "success": true, "admin": { "id": 1, "name": "Jane Doe", "email": "jane@example.com" } }

// 401 Bad credentials (generic — does not reveal which field is wrong)
{ "success": false, "error": "Invalid email or password." }
```

#### POST `/api/auth/forgot-password`
```json
// Request
{ "email": "jane@example.com" }

// 200 — always the same response (privacy protection per US-1.3)
{
  "success": true,
  "message": "If this email is registered, a password reset link has been sent."
}
```
The generated reset URL is **logged to the server console** (no email sent at this stage).  
Token expires after **1 hour**.

#### POST `/api/auth/reset-password`
```json
// Request
{
  "token": "<token from URL>",
  "password": "newpassword123",
  "confirm_password": "newpassword123"
}

// 200 Success
{ "success": true, "message": "Password reset successfully. Please log in." }

// 400 Expired
{ "success": false, "error": "This reset link has expired. Please request a new one." }
```

---

### Opportunities

All opportunity routes require an active session (401 returned otherwise).

| Method | Route | Description |
|--------|-------|-------------|
| GET    | `/api/opportunities` | List all opportunities for logged-in admin (US-2.1) |
| POST   | `/api/opportunities` | Create new opportunity (US-2.2) |
| GET    | `/api/opportunities/<id>` | Get one opportunity (US-2.4) |
| PUT    | `/api/opportunities/<id>` | Edit an opportunity (US-2.5) |
| DELETE | `/api/opportunities/<id>` | Delete an opportunity (US-2.6) |

#### Opportunity Payload (POST / PUT)
```json
{
  "name":                 "Full Stack Internship",
  "duration":             "3 months",
  "start_date":           "2025-09-01",
  "description":          "Build real-world web applications…",
  "skills":               "React, Python, Flask, PostgreSQL",
  "category":             "Technology",
  "future_opportunities": "Full-time role or advanced internship",
  "max_applicants":       50          // optional — omit or set null for unlimited
}
```

**Valid categories:** `Technology`, `Business`, `Design`, `Marketing`, `Data Science`, `Other`

#### GET `/api/opportunities` — Response
```json
{
  "success": true,
  "opportunities": [
    {
      "id": 1,
      "name": "Full Stack Internship",
      "category": "Technology",
      "duration": "3 months",
      "start_date": "2025-09-01",
      "description": "…",
      "skills": "React, Python, Flask, PostgreSQL",
      "future_opportunities": "…",
      "max_applicants": 50,
      "created_at": "2025-05-05T10:00:00"
    }
  ]
}
```

---

## Security Notes

- Passwords are stored as **bcrypt hashes** (Werkzeug's `generate_password_hash`).
- Sessions use a **random secret key** (set `SECRET_KEY` env var in production).
- Each admin can **only read / edit / delete their own opportunities** — enforced at the database query level.
- Password reset tokens are **single-use** and expire after **1 hour**.
- The login endpoint returns a **generic error** for wrong credentials (US-1.2).
- The forgot-password endpoint returns the **same success response** regardless of whether the email exists (US-1.3).

---

## User Story Checklist

| ID | Title | Status |
|----|-------|--------|
| US-1.1 | Admin Sign Up | ✅ |
| US-1.2 | Admin Login | ✅ |
| US-1.3 | Forgot Password | ✅ |
| US-2.1 | View All Opportunities | ✅ |
| US-2.2 | Add a New Opportunity | ✅ |
| US-2.3 | Opportunities Persist After Login | ✅ (SQLite DB) |
| US-2.4 | View Opportunity Details | ✅ |
| US-2.5 | Edit an Opportunity | ✅ |
| US-2.6 | Delete an Opportunity | ✅ |
