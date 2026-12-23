# TravelGo — Cloud-Based Travel Booking Platform

**Team Name:** Pathbreakers  
**Project Type:** B.Tech CSE College Project (Full-Stack Web App + AWS Cloud Architecture)

> **Demo Disclaimer:** TravelGo uses sample travel catalogs and does **not** process real payments or send real tickets. In local mode, notifications are simulated and written to `data/notifications.log` (no real email/SMS is sent).

---

## 1. Project Introduction

Travellers today have to juggle multiple websites just to plan one trip — one site for buses, another for trains, another for flights, and another for hotels. **TravelGo** brings all four travel services together into a single, modern, responsive, and cloud-ready web application.

The backend is intentionally kept inside one clean, well-commented **`app.py`** file so beginners can understand, debug, and explain every single line confidently during college demonstrations and viva exams.

---

## 2. Problem Statement

Travellers waste time switching between disconnected platforms to register, search schedules, compare prices, book tickets, and manage cancellations. TravelGo solves this by offering one unified booking platform with:
- Single user account & dashboard across all travel categories.
- Distinct, intuitive color themes for every service.
- Seamless dual-mode architecture: **Local Persistent Mode** for offline development and **AWS Cloud Mode** (DynamoDB, SNS, EC2, IAM) for cloud deployment.

---

## 3. Objectives

1. Provide a unified booking platform for **Buses, Flights, Trains, and Hotels**.
2. Implement secure authentication (password hashing, session protection, CSRF validation, ownership checks).
3. Persist user accounts and bookings across server restarts.
4. Support easy migration to AWS without hardcoding secret keys.
5. Keep the codebase clean, modular, responsive, and beginner-friendly.

---

## 4. Technologies Used

| Layer | Technology |
| --- | --- |
| Backend | Python 3.12, Flask 3.x, Werkzeug |
| Frontend | HTML5, CSS3, JavaScript (Vanilla), Bootstrap 5, Bootstrap Icons |
| Local Persistence | Atomic JSON files in `data/` |
| AWS SDK | Boto3 |
| Cloud Services | Amazon DynamoDB, Amazon SNS, Amazon EC2, AWS IAM |
| Config | `python-dotenv` (`.env`) |
| Production WSGI | Gunicorn (Linux EC2) |

---

## 5. Key Features & Color Themes

- **Homepage (`/`):** Hero banner, tabbed quick search widget (Bus/Flight/Train/Hotel), 4 category cards, featured destinations, and AWS stack overview.
- **User Authentication (`/register`, `/login`, `/logout`):**
  - Full validation (name, email, 10-digit phone, password ≥ 6 chars, confirm password).
  - Duplicate email prevention.
  - Secure password hashing via `werkzeug.security`.
  - CSRF token validation on every POST request.
- **Buses (`/buses` — Red Theme):** Search by city/date/passengers, sort options, boarding/dropping points, and an **interactive seat map** (`A1–D6`) that prevents double-booking and frees seats on cancellation.
- **Flights (`/flights` — Blue Theme):** Airline name, flight code, aircraft type, stops, cabin & check-in baggage info, and cabin class fare multiplier (`Economy`, `Premium Economy`, `Business`).
- **Trains (`/trains` — Green Theme):** Train number & name, running days, duration, and clickable class cards (`SL`, `2S`, `3A`, `2A`, `1A`, `CC`, `EC`).
- **Hotels (`/hotels` — Purple Theme):** Destination search, check-in/out night calculation, **Luxury / Budget** filter pills, ratings, custom local SVG illustrations, and live room availability tracking.
- **Checkout & Confirmation (`/book/...`, `/booking/confirmation/<id>`):**
  - Server-side fare calculation (never trusts browser-submitted prices).
  - 5% demo GST breakdown.
  - Unique Booking IDs (`TG-BUS-XXXXXX`, `TG-FLT-XXXXXX`, `TG-TRN-XXXXXX`, `TG-HTL-XXXXXX`).
  - Print-friendly confirmation receipt.
- **My Bookings & Cancellation (`/my-bookings`):** Category/status filters, booking ownership checks, and one-click cancellation that updates status to `Cancelled` and logs/publishes a cancellation notification.
- **User Dashboard (`/dashboard`):** Summary KPIs (total, confirmed, cancelled, demo spend), quick category links, and recent bookings.
- **Health Check (`/health`):** JSON status endpoint for EC2/monitoring checks.

---

## 6. Project Folder Structure

```text
TravelGo/
├── app.py                   # Single-file Flask backend (Local + AWS modes)
├── requirements.txt         # Python dependencies
├── README.md                # Full project & AWS deployment guide
├── .env.example             # Environment variable template (safe to commit)
├── .gitignore               # Ignores .env, .venv, __pycache__, runtime logs
│
├── templates/
│   ├── base.html            # Shared navbar, flash alerts, footer
│   ├── index.html           # Homepage
│   ├── register.html        # Registration page
│   ├── login.html           # Login page
│   ├── dashboard.html       # Logged-in dashboard
│   ├── buses.html           # Red-themed bus search & seat picker
│   ├── flights.html         # Blue-themed flight search
│   ├── trains.html          # Green-themed train search & class picker
│   ├── hotels.html          # Purple-themed hotel search & filters
│   ├── booking.html         # Checkout & confirmation receipt
│   ├── my_bookings.html     # Booking history & cancellation
│   └── error.html           # Styled 404 / 500 error pages
│
├── static/
│   ├── css/
│   │   └── style.css        # White/blue theme + category color systems
│   ├── js/
│   │   └── script.js        # Seat map, live fare calc, tabs, validation
│   └── images/              # Local SVG travel, destination & hotel artwork
│
└── data/
    ├── trips.json           # Sample bus, flight & train catalog (committed)
    ├── hotels.json          # Sample luxury & budget hotels (committed)
    ├── users.json           # Registered users (auto-created, gitignored)
    ├── bookings.json        # Saved demo bookings (auto-created, gitignored)
    └── notifications.log    # Local notification simulation log (gitignored)
```

---

## 7. Local Setup & Run Instructions (Windows PowerShell)

### Step 1: Open the Project Folder
```powershell
cd c:\Users\user\Desktop\TravelGo
```

### Step 2: Create & Activate a Virtual Environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
*(If PowerShell blocks script execution, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or run `.\.venv\Scripts\python.exe` directly.)*

### Step 3: Install Dependencies
```powershell
pip install -r requirements.txt
```

### Step 4: Create `.env` (Optional for Local Mode)
```powershell
Copy-Item .env.example .env
```
By default, `APP_MODE=local`, so TravelGo runs completely offline with zero AWS configuration required.

### Step 5: Run the App
```powershell
python app.py
```
Open your browser and visit: **`http://127.0.0.1:5000`**

---

## 8. Pushing TravelGo to Your GitHub Repository

1. Install **Git** (from https://git-scm.com/downloads) if not already installed.
2. Create a new empty repository named **`TravelGo`** on GitHub.
3. Run these commands inside your `TravelGo` folder:
   ```powershell
   git init
   git add .
   git commit -m "Initial commit: TravelGo by Team Pathbreakers"
   git branch -M main
   git remote add origin https://github.com/<YOUR-USERNAME>/TravelGo.git
   git push -u origin main
   ```
> `.gitignore` automatically protects `.env`, `data/.secret_key`, `.venv/`, `data/users.json`, `data/bookings.json`, and `data/notifications.log` so no secrets or personal test data are uploaded.

---

## 9. AWS Cloud Architecture

```mermaid
flowchart LR
    User["Traveller Browser"] -->|HTTP/HTTPS| EC2["Amazon EC2 (Ubuntu + Nginx + Gunicorn + Flask app.py)"]
    EC2 -->|Instance Profile Role| IAM["AWS IAM Role (Least Privilege)"]
    IAM -->|Read/Write| DDB["Amazon DynamoDB (4 Tables)"]
    IAM -->|Publish Alerts| SNS["Amazon SNS Topic"]
    SNS -->|Email / SMS Subscription| Email["Subscribed Email"]

    subgraph Tables["DynamoDB Tables"]
      T1["TravelGoUsers (PK: email)"]
      T2["TravelGoTrips (PK: trip_id)"]
      T3["TravelGoHotels (PK: hotel_id)"]
      T4["TravelGoBookings (PK: booking_id)"]
    end
    DDB --- Tables
```

---

## 10. Amazon DynamoDB Setup

Open **AWS Console → DynamoDB → Create table** in your chosen region (recommended: **`ap-south-1` Mumbai**) and create these 4 tables (On-demand capacity is cheapest for college demos):

| Table Name | Partition Key | Type |
| --- | --- | --- |
| `TravelGoUsers` | `email` | String |
| `TravelGoTrips` | `trip_id` | String |
| `TravelGoHotels` | `hotel_id` | String |
| `TravelGoBookings` | `booking_id` | String |

After creating the tables and launching EC2 with the IAM role attached, seed the sample catalog with **one command**:
```bash
APP_MODE=aws AWS_REGION=ap-south-1 python app.py --seed-aws
```

---

## 11. Amazon SNS Setup

1. Open **AWS Console → Amazon SNS → Topics → Create topic**.
2. Choose **Standard**, name it `TravelGoNotifications`.
3. Copy the **Topic ARN** (e.g., `arn:aws:sns:ap-south-1:123456789012:TravelGoNotifications`).
4. Click **Create subscription** → Protocol: **Email** → enter your email address.
5. Open your inbox and click **Confirm subscription**.
6. Put the Topic ARN into `SNS_TOPIC_ARN` in `.env` on EC2.

---

## 12. AWS IAM Role (Least Privilege — No Hardcoded Keys!)

**Do NOT hardcode `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` anywhere in your code or `.env`.**

1. Go to **IAM → Policies → Create policy → JSON** and paste (replace `<REGION>` and `<ACCOUNT_ID>`):

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "TravelGoDynamoDBAccess",
      "Effect": "Allow",
      "Action": [
        "dynamodb:GetItem",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
        "dynamodb:Scan",
        "dynamodb:BatchWriteItem"
      ],
      "Resource": [
        "arn:aws:dynamodb:<REGION>:<ACCOUNT_ID>:table/TravelGoUsers",
        "arn:aws:dynamodb:<REGION>:<ACCOUNT_ID>:table/TravelGoTrips",
        "arn:aws:dynamodb:<REGION>:<ACCOUNT_ID>:table/TravelGoHotels",
        "arn:aws:dynamodb:<REGION>:<ACCOUNT_ID>:table/TravelGoBookings"
      ]
    },
    {
      "Sid": "TravelGoSNSPublish",
      "Effect": "Allow",
      "Action": ["sns:Publish"],
      "Resource": "arn:aws:sns:<REGION>:<ACCOUNT_ID>:TravelGoNotifications"
    }
  ]
}
```

2. Go to **IAM → Roles → Create role → AWS Service → EC2**.
3. Attach the policy you just created and name the role **`TravelGoEC2Role`**.
4. Attach **`TravelGoEC2Role`** to your EC2 instance under **Actions → Security → Modify IAM role**.

---

## 13. Amazon EC2 Deployment Steps (Ubuntu 22.04 / 24.04)

1. **Launch EC2 Instance:**
   - AMI: Ubuntu Server LTS (Free Tier `t2.micro` or `t3.micro`).
   - Security Group inbound rules:
     - SSH (`22`) — My IP
     - HTTP (`80`) — Anywhere (`0.0.0.0/0`)
     - (Optional testing) Custom TCP (`5000`) — My IP
   - Attach IAM Role: `TravelGoEC2Role`.

2. **SSH into EC2 & Install Dependencies:**
   ```bash
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y python3 python3-venv python3-pip git nginx
   git clone https://github.com/<YOUR-USERNAME>/TravelGo.git
   cd TravelGo
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configure `.env` for AWS Mode:**
   ```bash
   cp .env.example .env
   nano .env
   ```
   Set:
   ```env
   APP_MODE=aws 
   SECRET_KEY=<generate-with: python3 -c "import secrets; print(secrets.token_hex(32))">
   FLASK_HOST=127.0.0.1
   FLASK_PORT=5000
   FLASK_DEBUG=false
   SESSION_COOKIE_SECURE=false
   AWS_REGION=ap-south-1
   DYNAMODB_USERS_TABLE=TravelGoUsers
   DYNAMODB_TRIPS_TABLE=TravelGoTrips
   DYNAMODB_HOTELS_TABLE=TravelGoHotels
   DYNAMODB_BOOKINGS_TABLE=TravelGoBookings
   SNS_TOPIC_ARN=arn:aws:sns:ap-south-1:<ACCOUNT_ID>:TravelGoNotifications
   ```
   *(Change `SESSION_COOKIE_SECURE=true` once you enable HTTPS with Certbot/SSL.)*

4. **Seed DynamoDB Tables:**
   ```bash
   python app.py --seed-aws
   ```

5. **Run with Gunicorn + systemd (`/etc/systemd/system/travelgo.service`):**
   ```ini
   [Unit]
   Description=TravelGo Flask Application
   After=network.target

   [Service]
   User=ubuntu
   WorkingDirectory=/home/ubuntu/TravelGo
   EnvironmentFile=/home/ubuntu/TravelGo/.env
   ExecStart=/home/ubuntu/TravelGo/.venv/bin/gunicorn --workers 2 --bind 127.0.0.1:5000 app:app
   Restart=always

   [Install]
   WantedBy=multi-user.target
   ```
   Enable and start:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now travelgo
   sudo systemctl status travelgo
   ```

6. **Configure Nginx Reverse Proxy (`/etc/nginx/sites-available/travelgo`):**
   ```nginx
   server {
       listen 80;
       server_name _;

       location / {
           proxy_pass http://127.0.0.1:5000;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
       }
   }
   ```
   Enable Nginx:
   ```bash
   sudo ln -s /etc/nginx/sites-available/travelgo /etc/nginx/sites-enabled/
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t && sudo systemctl restart nginx
   ```
   Visit `http://<YOUR-EC2-PUBLIC-IP>` in your browser!

---

## 14. Screenshots

Add your project demo screenshots here before submitting your college report:
- `docs/homepage.png` — Homepage with tabbed search bar & category cards
- `docs/buses-seats.png` — Red-themed Bus search & interactive seat map
- `docs/flights.png` — Blue-themed Flight search results
- `docs/trains.png` — Green-themed Train class selection
- `docs/hotels.png` — Purple-themed Hotel cards with Luxury/Budget filters
- `docs/confirmation.png` — Printable Booking Confirmation & My Bookings

---

## 15. Team Information

- **Project Name:** TravelGo
- **Team Name:** Pathbreakers
- **Course:** B.Tech Computer Science & Engineering
