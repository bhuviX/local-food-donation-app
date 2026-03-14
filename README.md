# Local Food Donation App

A beginner-friendly full stack web application built with Flask, MySQL, HTML, CSS, Bootstrap, and JavaScript.

The goal of the project is to connect:

- Donors such as restaurants and event organizers
- NGOs that collect food and distribute it
- Volunteers who handle delivery and coordination
- Admin who monitors the whole system

## Main Features

### 1. User Authentication

- Register and login system
- Roles: `donor`, `ngo`, `volunteer`
- Separate admin account creation using `create_admin.py`

### 2. Donor Features

- Donor dashboard
- Post food donation
- Add food name, quantity, meal count, pickup time, expiry time, and location
- Live food expiry timer using JavaScript
- Track donation status

### 3. NGO Features

- NGO dashboard
- View available donations
- Accept donation requests
- Mark food as collected
- Create emergency food requests

### 4. Volunteer Features

- Volunteer dashboard
- View delivery requests
- Accept delivery
- Update delivery status
- Volunteer leaderboard

### 5. Admin Panel

- View all users
- View donations
- Remove invalid donations
- Dashboard showing total meals donated and other statistics

### 6. Extra Features

- Emergency food request system
- Volunteer leaderboard
- Donation impact dashboard
- Google login support via Firebase Authentication
- Optional Supabase PostgreSQL support for deployment

## Project Folder Structure

```text
local-food-donation-app/
|-- app.py
|-- db.py
|-- schema.sql
|-- create_admin.py
|-- requirements.txt
|-- README.md
|-- static/
|   |-- css/
|   |   `-- style.css
|   `-- js/
|       `-- app.js
`-- templates/
    |-- base.html
    |-- index.html
    |-- login.html
    |-- register.html
    |-- post_donation.html
    |-- donor_dashboard.html
    |-- ngo_dashboard.html
    |-- volunteer_dashboard.html
    |-- admin_dashboard.html
    |-- leaderboard.html
    `-- impact_dashboard.html
```

## Database Tables Used

The project uses these required tables:

- `users`
- `donations`
- `requests`
- `deliveries`

The complete MySQL schema is available in `schema.sql`.
If you want to run the deployed app on Supabase PostgreSQL, use `supabase_schema.sql`.

## Important Routes

### Authentication Routes

- `/` - Landing page
- `/register` - Register user
- `/login` - Login user
- `/auth/firebase-login` - Google login token exchange
- `/logout` - Logout user
- `/dashboard` - Redirect to role dashboard

### Donor Routes

- `/donor/dashboard`
- `/donor/donation/new`

### NGO Routes

- `/ngo/dashboard`
- `/ngo/donations/<donation_id>/accept`
- `/ngo/requests/<request_id>/collect`
- `/ngo/emergency-request`

### Volunteer Routes

- `/volunteer/dashboard`
- `/volunteer/deliveries/<delivery_id>/accept`
- `/volunteer/deliveries/<delivery_id>/update`

### Admin Routes

- `/admin/dashboard`
- `/admin/donations/<donation_id>/remove`

### Extra Routes

- `/leaderboard`
- `/impact-dashboard`

## Step-by-Step Run Instructions

### 1. Open the project folder

```powershell
cd c:\Users\ASUS\Documents\PROJECTS\local-food-donation-app
```

### 2. Create a virtual environment

```powershell
py -m venv venv
```

### 3. Activate the virtual environment

```powershell
venv\Scripts\activate
```

### 4. Install Python packages

```powershell
pip install -r requirements.txt
```

### 5. Create the MySQL database

Open MySQL command line or MySQL Workbench and run the SQL file:

```sql
SOURCE c:/Users/ASUS/Documents/PROJECTS/local-food-donation-app/schema.sql;
```

If `SOURCE` does not work in your setup, simply copy and run the contents of `schema.sql` manually.

### 6. Set your MySQL configuration

Set these environment variables in PowerShell before running the app:

```powershell
$env:MYSQL_HOST="localhost"
$env:MYSQL_PORT="3306"
$env:MYSQL_USER="root"
$env:MYSQL_PASSWORD="your_mysql_password"
$env:MYSQL_DATABASE="local_food_donation_app"
$env:SECRET_KEY="your_secret_key"
```

### 7. Create an admin account

Run:

```powershell
py create_admin.py
```

Then enter admin details when prompted.

### 8. Start the Flask application

```powershell
py app.py
```

### 9. Open the application in the browser

Visit:

```text
http://127.0.0.1:5000
```

## Quick Start and Stop

If you want one-click scripts for this project, use:

```powershell
.\start-app.cmd
```

This starts the local MariaDB server and Flask app for the project.

To stop both:

```powershell
.\stop-app.cmd
```

## Firebase Google Login Setup

This project now supports Google login using Firebase Authentication on the frontend and Flask session login on the backend.

Required environment variables are listed in `.env.example`.

Important notes:

- `FIREBASE_SERVICE_ACCOUNT_JSON` must be added as an environment variable in Vercel. Do not commit the service account JSON file.
- Add your Vercel domain and `localhost` inside Firebase Authentication authorized domains.
- Google sign-in uses the selected role only on the first login. Existing users keep their saved role.

## Vercel and Supabase Deployment

This project can now run in two database modes:

- `MySQL` for local development or any hosted MySQL provider
- `PostgreSQL` for Supabase deployment

How the app decides:

- If `DB_PROVIDER=postgres` or a `DATABASE_URL` / `SUPABASE_DB_URL` is present, it uses PostgreSQL.
- Otherwise, it keeps using MySQL.

Files added for deployment:

- `vercel.json` for routing all requests to Flask on Vercel
- `supabase_schema.sql` for creating the PostgreSQL tables in Supabase
- `.env.example` for the required Vercel environment variables

Suggested production steps:

1. Push the project to GitHub.
2. Import the repository into Vercel.
3. Add all required environment variables in Vercel Project Settings.
4. If using Supabase, run `supabase_schema.sql` in the Supabase SQL Editor.
5. Redeploy the project after adding environment variables.

Important:

- Supabase is PostgreSQL, so it does not use the MySQL `schema.sql` file.
- Vercel environment variable changes only apply after a new deployment.
- Google login needs both the Firebase web config variables and the `FIREBASE_SERVICE_ACCOUNT_JSON` backend secret.

## Suggested Testing Flow

1. Register one donor account.
2. Register one NGO account.
3. Register one volunteer account.
4. Login as donor and post a food donation.
5. Login as NGO and accept the donation.
6. Login as volunteer and accept the delivery.
7. Update the volunteer delivery status to delivered.
8. Login as admin and review users, donations, and statistics.

## Notes for BCA Project Viva

- Passwords are stored securely using hashing from Werkzeug.
- Session-based authentication is used in Flask.
- Bootstrap is used for responsive design.
- JavaScript is used for the expiry countdown timer.
- MySQL stores users, donations, requests, and deliveries.
- Admin account is created separately for security and better control.

## Future Improvements

- Add email notifications
- Add Google Maps integration
- Add file upload for food images
- Add report export in PDF or Excel
- Deploy online using Vercel
- Add a custom domain
