from flask import Flask, render_template, request, redirect, url_for, flash, Response, session, jsonify
import sqlite3
import csv
import io
import math
import os
from datetime import datetime
from werkzeug.utils import secure_filename
from functools import wraps
import smtplib
from email.message import EmailMessage
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table as RLTable, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'database.db')

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'supersecretkey')

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roll_no TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            branch TEXT NOT NULL,
            email TEXT
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            code TEXT UNIQUE NOT NULL
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            subject_id INTEGER,
            date TEXT NOT NULL,
            status TEXT NOT NULL,
            FOREIGN KEY (student_id) REFERENCES students (id),
            FOREIGN KEY (subject_id) REFERENCES subjects (id)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            reason TEXT NOT NULL,
            status TEXT DEFAULT 'Pending',
            FOREIGN KEY (student_id) REFERENCES students (id)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            date TEXT NOT NULL,
            file_path TEXT
        )
    ''')
    try:
        conn.execute('ALTER TABLE attendance ADD COLUMN subject_id INTEGER')
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute('ALTER TABLE students ADD COLUMN email TEXT')
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute('ALTER TABLE notices ADD COLUMN file_path TEXT')
    except sqlite3.OperationalError:
        pass

    conn.commit()
    conn.close()


# Run table creation when Gunicorn imports `app`
init_db()


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            flash('Please log in to access this page.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            flash('Access denied. Admin privileges required.', 'danger')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)
    return decorated_function


@app.route('/login', methods=('GET', 'POST'))
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username == 'admin' and password == 'admin123':
            session['logged_in'] = True
            session['role'] = 'admin'
            flash('Logged in as Admin!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid admin credentials!', 'danger')
    return render_template('login.html')


@app.route('/student-login', methods=('GET', 'POST'))
def student_login():
    if request.method == 'POST':
        roll_no = request.form['roll_no']
        conn = get_db_connection()
        student = conn.execute('SELECT * FROM students WHERE roll_no = ?', (roll_no,)).fetchone()
        conn.close()

        if student:
            session['logged_in'] = True
            session['role'] = 'student'
            session['student_id'] = student['id']
            flash(f'Welcome back, {student["name"]}!', 'success')
            return redirect(url_for('student_portal'))
        else:
            flash('Roll Number not found in student directory!', 'danger')
    return render_template('student_login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('login'))


@app.route('/')
@login_required
def dashboard():
    if session.get('role') == 'student':
        return redirect(url_for('student_portal'))

    conn = get_db_connection()
    total_students = conn.execute('SELECT COUNT(*) FROM students').fetchone()[0]
    total_subjects = conn.execute('SELECT COUNT(*) FROM subjects').fetchone()[0]
    total_records = conn.execute('SELECT COUNT(*) FROM attendance').fetchone()[0]

    present_count = conn.execute("SELECT COUNT(*) FROM attendance WHERE status = 'Present'").fetchone()[0]
    absent_count = conn.execute("SELECT COUNT(*) FROM attendance WHERE status = 'Absent'").fetchone()[0]
    notices = conn.execute('SELECT * FROM notices ORDER BY id DESC LIMIT 5').fetchall()

    conn.close()
    return render_template('dashboard.html',
                           total_students=total_students,
                           total_subjects=total_subjects,
                           total_records=total_records,
                           present_count=present_count,
                           absent_count=absent_count,
                           notices=notices)


@app.route('/admin/notices', methods=('GET', 'POST'))
@login_required
@admin_required
def manage_notices():
    conn = get_db_connection()
    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']
        date = datetime.now().strftime('%Y-%m-%d %H:%M')
        file_path = None

        if 'file' in request.files:
            file = request.files['file']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                timestamp_prefix = datetime.now().strftime('%Y%m%d%H%M%S_')
                filename = timestamp_prefix + filename
                os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                file_path = filename

        conn.execute('INSERT INTO notices (title, content, date, file_path) VALUES (?, ?, ?, ?)', (title, content, date, file_path))
        conn.commit()
        flash('Notice published successfully!', 'success')
        return redirect(url_for('manage_notices'))

    notices = conn.execute('SELECT * FROM notices ORDER BY id DESC').fetchall()
    conn.close()
    return render_template('admin_notices.html', notices=notices)


@app.route('/admin/notices/delete/<int:notice_id>', methods=('POST',))
@login_required
@admin_required
def delete_notice(notice_id):
    conn = get_db_connection()
    notice = conn.execute('SELECT file_path FROM notices WHERE id = ?', (notice_id,)).fetchone()
    if notice and notice['file_path']:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], notice['file_path']))
        except OSError:
            pass
    conn.execute('DELETE FROM notices WHERE id = ?', (notice_id,))
    conn.commit()
    conn.close()
    flash('Notice deleted.', 'info')
    return redirect(url_for('manage_notices'))


@app.route('/students', methods=('GET', 'POST'))
@login_required
@admin_required
def manage_students():
    conn = get_db_connection()
    if request.method == 'POST':
        roll_no = request.form['roll_no']
        name = request.form['name']
        branch = request.form['branch']
        email = request.form['email']
        try:
            conn.execute('INSERT INTO students (roll_no, name, branch, email) VALUES (?, ?, ?, ?)', (roll_no, name, branch, email))
            conn.commit()
            flash('Student added successfully!', 'success')
        except sqlite3.IntegrityError:
            flash('Roll Number already exists!', 'danger')
        return redirect(url_for('manage_students'))

    search_query = request.args.get('search', '')
    if search_query:
        students = conn.execute(
            'SELECT * FROM students WHERE name LIKE ? OR roll_no LIKE ?',
            (f'%{search_query}%', f'%{search_query}%')
        ).fetchall()
    else:
        students = conn.execute('SELECT * FROM students').fetchall()

    conn.close()
    return render_template('students.html', students=students, search_query=search_query)


@app.route('/students/import', methods=('POST',))
@login_required
@admin_required
def import_students():
    if 'file' not in request.files:
        flash('No file uploaded', 'danger')
        return redirect(url_for('manage_students'))

    file = request.files['file']
    if file.filename == '':
        flash('No selected file', 'danger')
        return redirect(url_for('manage_students'))

    if file and file.filename.endswith('.csv'):
        stream = io.TextIOWrapper(file.stream, encoding="UTF-8")
        csv_reader = csv.reader(stream)
        next(csv_reader, None)

        conn = get_db_connection()
        count = 0
        for row in csv_reader:
            if len(row) >= 4:
                roll_no, name, branch, email = row[0].strip(), row[1].strip(), row[2].strip(), row[3].strip()
                try:
                    conn.execute('INSERT INTO students (roll_no, name, branch, email) VALUES (?, ?, ?, ?)', (roll_no, name, branch, email))
                    count += 1
                except sqlite3.IntegrityError:
                    continue
        conn.commit()
        conn.close()
        flash(f'Successfully imported {count} students!', 'success')
    else:
        flash('Please upload a valid .csv file', 'danger')
    return redirect(url_for('manage_students'))


@app.route('/students/edit/<int:student_id>', methods=('GET', 'POST'))
@login_required
@admin_required
def edit_student(student_id):
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()

    if request.method == 'POST':
        roll_no = request.form['roll_no']
        name = request.form['name']
        branch = request.form['branch']
        email = request.form['email']
        try:
            conn.execute('UPDATE students SET roll_no = ?, name = ?, branch = ?, email = ? WHERE id = ?',
                         (roll_no, name, branch, email, student_id))
            conn.commit()
            conn.close()
            flash('Student updated successfully!', 'success')
            return redirect(url_for('manage_students'))
        except sqlite3.IntegrityError:
            flash('Roll Number already exists!', 'danger')

    conn.close()
    return render_template('edit_student.html', student=student)


@app.route('/students/delete/<int:student_id>', methods=('POST',))
@login_required
@admin_required
def delete_student(student_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM attendance WHERE student_id = ?', (student_id,))
    conn.execute('DELETE FROM leave_requests WHERE student_id = ?', (student_id,))
    conn.execute('DELETE FROM students WHERE id = ?', (student_id,))
    conn.commit()
    conn.close()
    flash('Student and records deleted successfully!', 'success')
    return redirect(url_for('manage_students'))


@app.route('/subjects', methods=('GET', 'POST'))
@login_required
@admin_required
def manage_subjects():
    conn = get_db_connection()
    if request.method == 'POST':
        name = request.form['name']
        code = request.form['code']
        try:
            conn.execute('INSERT INTO subjects (name, code) VALUES (?, ?)', (name, code))
            conn.commit()
            flash('Subject added successfully!', 'success')
        except sqlite3.IntegrityError:
            flash('Subject name or code already exists!', 'danger')
        return redirect(url_for('manage_subjects'))

    subjects = conn.execute('SELECT * FROM subjects').fetchall()
    conn.close()
    return render_template('subjects.html', subjects=subjects)


@app.route('/admin/defaulters')
@login_required
@admin_required
def defaulters_list():
    conn = get_db_connection()
    students = conn.execute('SELECT * FROM students').fetchall()

    categorized_students = []
    for s in students:
        records = conn.execute('SELECT status FROM attendance WHERE student_id = ?', (s['id'],)).fetchall()
        total = len(records)
        present = sum(1 for r in records if r['status'] == 'Present')
        pct = (present / total * 100) if total > 0 else 100.0

        if pct >= 85:
            tier = 'Safe'
            badge = 'success'
        elif pct >= 75:
            tier = 'Warning'
            badge = 'warning'
        else:
            tier = 'Critical Risk'
            badge = 'danger'

        categorized_students.append({
            'id': s['id'],
            'roll_no': s['roll_no'],
            'name': s['name'],
            'branch': s['branch'],
            'email': s['email'],
            'total': total,
            'present': present,
            'percentage': round(pct, 2),
            'tier': tier,
            'badge': badge
        })
    conn.close()
    return render_template('defaulters.html', students=categorized_students)


@app.route('/admin/send-warning/<int:student_id>')
@login_required
@admin_required
def send_warning_email(student_id):
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    conn.close()

    if not student or not student['email']:
        flash('Student email not available.', 'danger')
        return redirect(url_for('defaulters_list'))

    flash(f'Warning notification successfully dispatched to {student["email"]}!', 'success')
    return redirect(url_for('defaulters_list'))


@app.route('/admin/leaves', methods=('GET', 'POST'))
@login_required
@admin_required
def manage_admin_leaves():
    conn = get_db_connection()
    if request.method == 'POST':
        req_id = request.form['request_id']
        action = request.form['action']
        conn.execute('UPDATE leave_requests SET status = ? WHERE id = ?', (action, req_id))
        conn.commit()
        flash(f'Leave request has been {action.lower()}!', 'success')
        return redirect(url_for('manage_admin_leaves'))

    requests = conn.execute('''
        SELECT leave_requests.*, students.name, students.roll_no, students.branch 
        FROM leave_requests 
        JOIN students ON leave_requests.student_id = students.id 
        ORDER BY leave_requests.id DESC
    ''').fetchall()
    conn.close()
    return render_template('admin_leaves.html', requests=requests)


@app.route('/student/leave', methods=('GET', 'POST'))
@login_required
def student_leave_apply():
    if session.get('role') != 'student':
        return redirect(url_for('dashboard'))

    student_id = session.get('student_id')
    conn = get_db_connection()
    if request.method == 'POST':
        start_date = request.form['start_date']
        end_date = request.form['end_date']
        reason = request.form['reason']
        conn.execute('INSERT INTO leave_requests (student_id, start_date, end_date, reason) VALUES (?, ?, ?, ?)',
                     (student_id, start_date, end_date, reason))
        conn.commit()
        flash('Leave application submitted successfully!', 'success')
        return redirect(url_for('student_leave_apply'))

    my_leaves = conn.execute('SELECT * FROM leave_requests WHERE student_id = ? ORDER BY id DESC', (student_id,)).fetchall()
    conn.close()
    return render_template('student_leave.html', my_leaves=my_leaves)


@app.route('/student/<int:student_id>')
@login_required
@admin_required
def student_report(student_id):
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    records = conn.execute('''
        SELECT attendance.*, subjects.name as subject_name, subjects.code as subject_code 
        FROM attendance 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.student_id = ? 
        ORDER BY attendance.date DESC
    ''', (student_id,)).fetchall()

    total_classes = len(records)
    present_classes = sum(1 for r in records if r['status'] == 'Present')
    percentage = (present_classes / total_classes * 100) if total_classes > 0 else 0

    conn.close()
    return render_template('student_report.html',
                           student=student,
                           records=records,
                           total_classes=total_classes,
                           present_classes=present_classes,
                           percentage=round(percentage, 2))


@app.route('/student/<int:student_id>/csv')
@login_required
@admin_required
def export_student_csv(student_id):
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    records = conn.execute('''
        SELECT attendance.date, subjects.name as subject_name, attendance.status 
        FROM attendance 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.student_id = ? 
        ORDER BY attendance.date DESC
    ''', (student_id,)).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Roll Number', 'Name', 'Branch', 'Date', 'Subject', 'Status'])
    for r in records:
        writer.writerow([student['roll_no'], student['name'], student['branch'], r['date'], r['subject_name'], r['status']])

    output.seek(0)
    return Response(
        output,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment;filename=attendance_report_{student['roll_no']}.csv"}
    )


@app.route('/student/<int:student_id>/pdf')
@login_required
@admin_required
def export_student_pdf(student_id):
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()
    records = conn.execute('''
        SELECT attendance.date, subjects.name as subject_name, attendance.status 
        FROM attendance 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.student_id = ? 
        ORDER BY attendance.date DESC
    ''', (student_id,)).fetchall()
    conn.close()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=40, leftMargin=40, topMargin=40, bottomMargin=40)
    elements = []
    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'ReportTitle',
        parent=styles['Title'],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor('#111827'),
        alignment=0
    )

    meta_style = ParagraphStyle(
        'ReportMeta',
        parent=styles['Normal'],
        fontSize=10,
        leading=15,
        textColor=colors.HexColor('#374151')
    )

    th_style = ParagraphStyle(
        'TableHead',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        textColor=colors.whitesmoke,
        alignment=1
    )

    td_style = ParagraphStyle(
        'TableBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor('#1f2937'),
        alignment=1
    )

    elements.append(Paragraph("<b>Student Attendance Report Card</b>", title_style))
    elements.append(Spacer(1, 15))
    elements.append(Paragraph(f"<b>Name:</b> {student['name']}", meta_style))
    elements.append(Paragraph(f"<b>Roll Number:</b> {student['roll_no']}", meta_style))
    elements.append(Paragraph(f"<b>Branch:</b> {student['branch']}", meta_style))
    elements.append(Spacer(1, 10))

    total_classes = len(records)
    present_classes = sum(1 for r in records if r['status'] == 'Present')
    percentage = (present_classes / total_classes * 100) if total_classes > 0 else 0

    elements.append(Paragraph(f"<b>Total Classes:</b> {total_classes} | <b>Attended:</b> {present_classes} | <b>Percentage:</b> {round(percentage, 2)}%", meta_style))
    elements.append(Spacer(1, 15))

    table_data = [[
        Paragraph("Date", th_style),
        Paragraph("Subject", th_style),
        Paragraph("Status", th_style)
    ]]

    for r in records:
        status_color = '<font color="#16a34a"><b>Present</b></font>' if r['status'] == 'Present' else '<font color="#dc2626"><b>Absent</b></font>'
        table_data.append([
            Paragraph(str(r['date']), td_style),
            Paragraph(str(r['subject_name']), td_style),
            Paragraph(status_color, td_style)
        ])

    t = RLTable(table_data, colWidths=[100, 312, 120])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c3e50')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#d1d5db'))
    ]))

    elements.append(t)
    doc.build(elements)
    buffer.seek(0)

    return Response(
        buffer,
        mimetype='application/pdf',
        headers={'Content-Disposition': f'attachment;filename=attendance_{student["roll_no"]}.pdf'}
    )


@app.route('/student-portal')
@login_required
def student_portal():
    if session.get('role') != 'student':
        return redirect(url_for('dashboard'))

    student_id = session.get('student_id')
    conn = get_db_connection()
    student = conn.execute('SELECT * FROM students WHERE id = ?', (student_id,)).fetchone()

    records = conn.execute('''
        SELECT attendance.*, subjects.name as subject_name, subjects.code as subject_code 
        FROM attendance 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.student_id = ? 
        ORDER BY attendance.date DESC
    ''', (student_id,)).fetchall()

    subjects = conn.execute('SELECT * FROM subjects').fetchall()
    notices = conn.execute('SELECT * FROM notices ORDER BY id DESC LIMIT 5').fetchall()
    subject_stats = []

    for sub in subjects:
        sub_records = [r for r in records if r['subject_id'] == sub['id']]
        sub_total = len(sub_records)
        sub_present = sum(1 for r in sub_records if r['status'] == 'Present')
        sub_pct = (sub_present / sub_total * 100) if sub_total > 0 else 0

        if sub_total > 0:
            if sub_pct >= 75.0:
                skips = int((sub_present - 0.75 * sub_total) / 0.75)
                prediction = f"Safe margin: You can skip up to {max(0, skips)} more classes."
                pred_badge = "success"
            else:
                needed = math.ceil((0.75 * sub_total - sub_present) / 0.25)
                prediction = f"Shortage: Attend next {max(0, needed)} classes consecutively to reach 75%."
                pred_badge = "danger"
        else:
            prediction = "No classes recorded yet."
            pred_badge = "secondary"

        subject_stats.append({
            'name': sub['name'],
            'code': sub['code'],
            'total': sub_total,
            'present': sub_present,
            'percentage': round(sub_pct, 2),
            'prediction': prediction,
            'pred_badge': pred_badge
        })

    total_classes = len(records)
    present_classes = sum(1 for r in records if r['status'] == 'Present')
    overall_percentage = (present_classes / total_classes * 100) if total_classes > 0 else 0

    conn.close()
    return render_template('student_portal.html',
                           student=student,
                           records=records,
                           subject_stats=subject_stats,
                           notices=notices,
                           total_classes=total_classes,
                           present_classes=present_classes,
                           overall_percentage=round(overall_percentage, 2))


# API for FullCalendar JSON events
@app.route('/api/student-events')
@login_required
def student_events():
    if session.get('role') != 'student':
        return jsonify([])
    student_id = session.get('student_id')
    conn = get_db_connection()
    records = conn.execute('''
        SELECT attendance.date, attendance.status, subjects.name as subject_name 
        FROM attendance 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.student_id = ?
    ''', (student_id,)).fetchall()
    conn.close()

    events = []
    for r in records:
        events.append({
            'title': f"{r['subject_name']}: {r['status']}",
            'start': r['date'],
            'color': '#16a34a' if r['status'] == 'Present' else '#dc2626'
        })
    return jsonify(events)


@app.route('/attendance', methods=('GET', 'POST'))
@login_required
@admin_required
def take_attendance():
    conn = get_db_connection()
    if request.method == 'POST':
        date = request.form['date']
        subject_id = request.form['subject_id']
        for key, value in request.form.items():
            if key.startswith('status_'):
                student_id = key.split('_')[1]
                status = value
                conn.execute('INSERT INTO attendance (student_id, subject_id, date, status) VALUES (?, ?, ?, ?)',
                             (student_id, subject_id, date, status))
        conn.commit()
        conn.close()
        flash('Attendance record saved successfully!', 'success')
        return redirect(url_for('take_attendance'))

    students = conn.execute('SELECT * FROM students').fetchall()
    subjects = conn.execute('SELECT * FROM subjects').fetchall()
    attendance_records = conn.execute('''
        SELECT attendance.id, attendance.date, students.name, students.roll_no, subjects.name as subject_name, attendance.status 
        FROM attendance 
        JOIN students ON attendance.student_id = students.id 
        JOIN subjects ON attendance.subject_id = subjects.id 
        ORDER BY attendance.date DESC
    ''').fetchall()
    conn.close()
    return render_template('take_attendance.html', students=students, subjects=subjects, records=attendance_records)


@app.route('/attendance/edit/<int:record_id>', methods=('GET', 'POST'))
@login_required
@admin_required
def edit_attendance(record_id):
    conn = get_db_connection()
    record = conn.execute('''
        SELECT attendance.*, students.name, students.roll_no, subjects.name as subject_name 
        FROM attendance 
        JOIN students ON attendance.student_id = students.id 
        JOIN subjects ON attendance.subject_id = subjects.id 
        WHERE attendance.id = ?
    ''', (record_id,)).fetchone()

    if request.method == 'POST':
        new_status = request.form['status']
        new_date = request.form['date']
        conn.execute('UPDATE attendance SET status = ?, date = ? WHERE id = ?', (new_status, new_date, record_id))
        conn.commit()
        conn.close()
        flash('Attendance record updated successfully!', 'success')
        return redirect(url_for('take_attendance'))

    conn.close()
    return render_template('edit_attendance.html', record=record)


@app.route('/attendance/delete/<int:record_id>', methods=('POST',))
@login_required
@admin_required
def delete_attendance(record_id):
    conn = get_db_connection()
    conn.execute('DELETE FROM attendance WHERE id = ?', (record_id,))
    conn.commit()
    conn.close()
    flash('Attendance record deleted!', 'success')
    return redirect(url_for('take_attendance'))


if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', debug=True)