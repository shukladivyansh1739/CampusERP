# CampusERP — Student Attendance Management System

A full-stack campus attendance and student management web application built with **Flask**, **SQLite**, **Bootstrap 5**, **ReportLab**, and **FullCalendar.js**.

## Key Features

- **Role-Based Access Control:** Separate login flows and portals for Administrators and Students.
- **Student & Subject Management:** Add, edit, search, delete, and bulk-import students via CSV, plus manage academic subjects.
- **Attendance Tracking & Reports:** Record and edit subject-wise attendance, view individual student summaries, and export reports to **CSV** or **PDF**.
- **Defaulter Tiering & Warnings:** Categorizes students into *Safe* (≥85%), *Warning* (75%–84.99%), and *Critical Risk* (<75%) tiers with warning dispatch actions.
- **Leave Workflow:** Students can submit leave requests, and admins can approve or reject them.
- **Student Portal & Eligibility Predictor:** Shows overall and subject-wise attendance percentages, skip/recovery class calculations for the 75% threshold, and an interactive **FullCalendar.js** monthly/weekly attendance grid.
- **Notices, Notification Bell & Dark Mode:** Publish notices with file attachments (PDF, PNG, JPG, JPEG), view recent updates in a navbar bell dropdown, and toggle between light and dark themes.

## Tech Stack

- **Backend:** Python, Flask
- **Database:** SQLite
- **Frontend:** HTML, CSS, Bootstrap 5, FullCalendar.js, Font Awesome
- **PDF Export:** ReportLab

## Setup & Run Locally

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd <your-project-folder>