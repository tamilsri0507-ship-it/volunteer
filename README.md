# VolunteerConnect – Live Shift Planner

VolunteerConnect – Live Shift Planner is a full-stack Django + Bootstrap 5 web application for coordinating community events, volunteer shifts, real-time slot availability, overlap-free scheduling, attendance tracking, and audit logging.

---

## Key Features

- **Modern Responsive UI**: Clean white and light-blue interface with navy/sky-blue accents, rounded cards, Bootstrap 5 responsive sidebar navigation, and mobile off-canvas drawer.
- **Professional Landing Page**: Features hero banner (*"Make a Difference, One Shift at a Time."*), live upcoming shift preview, platform capabilities, 3-step workflow, and footer.
- **Role-Based Access Control (4 Roles)**:
  - **Volunteer**: Discover and filter live shifts, register/withdraw safely, view personal shifts, track attendance & logged hours.
  - **Organizer**: Create events and shifts, manage capacity, inspect registered volunteers, update schedules, and publish announcements.
  - **Zone Lead**: Monitor assigned zones, track live shift capacity, inspect schedule updates, and mark volunteer attendance.
  - **Administrator**: System-wide KPIs and Chart.js analytics, user & role management, zone configuration, and full audit history.
- **Live Shift Management**:
  - Live AJAX polling (`Live • Connected` indicator and last updated timestamp)
  - Atomic database transactions (`transaction.atomic()` + `select_for_update()`) for concurrent-safe registrations
  - Automatic overlapping shift prevention on the same date
  - Capacity enforcement with automatic `OPEN` / `FULL` status synchronization and capacity-full notifications
- **Search & Filter**: Filter live shifts by event/keyword, date, zone/location, availability, and shift status.
- **Notifications & Audit History**: In-app notification center for new shifts, registrations, withdrawals, schedule changes, full capacity alerts, and attendance updates, paired with a before/after `AuditLog`.

---

## Project Structure

```
volunteerconnect/
    manage.py
    config/
    volunteers/
    events/
    shifts/
    attendance/
    notifications/
    templates/
    static/
        css/
        js/
        images/
    requirements.txt
    README.md
    .env.example
```

---

## Setup & Installation

1. **Navigate to the project directory**:
   ```bash
   cd volunteerconnect
   ```

2. **Install dependencies**:
   ```bash
   python -m pip install -r requirements.txt
   ```

3. **Configure environment (optional for local SQLite development)**:
   ```bash
   copy .env.example .env
   ```

4. **Apply database migrations**:
   ```bash
   python manage.py migrate
   ```

5. **Seed sample demonstration data**:
   ```bash
   python manage.py seed_demo
   ```

6. **Run automated tests**:
   ```bash
   python manage.py test
   ```

7. **Start the development server**:
   ```bash
   python manage.py runserver
   ```
   Open http://127.0.0.1:8000/ in your browser.

---

## Demo Accounts

All seeded demo accounts use the password **`DemoPass123!`** (also available via 1-click fill buttons on the Sign In page):

| Role | Username | Password |
|---|---|---|
| Volunteer | `volunteer1` | `DemoPass123!` |
| Organizer | `organizer1` | `DemoPass123!` |
| Zone Lead | `zonelead1` | `DemoPass123!` |
| Administrator | `admin1` | `DemoPass123!` |
