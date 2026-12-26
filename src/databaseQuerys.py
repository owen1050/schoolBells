import sqlite3, os, shutil
from datetime import date

DB_FILE = 'prod.db'


def get_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    if os.path.exists(DB_FILE):
        shutil.copy2(DB_FILE, "backup.db")

    with get_connection() as conn:
        c = conn.cursor()

        # Base tables
        c.execute('''
            CREATE TABLE IF NOT EXISTS schools (
                id INTEGER PRIMARY KEY,
                name TEXT,
                password TEXT
            )
        ''')

        c.execute('''
            CREATE TABLE IF NOT EXISTS schedules (
                id INTEGER PRIMARY KEY,
                school_id INTEGER,
                name TEXT
            )
        ''')

        c.execute('''
            CREATE TABLE IF NOT EXISTS periods (
                id INTEGER PRIMARY KEY,
                schedule_id INTEGER,
                name TEXT,
                start_time TEXT,
                end_time TEXT
            )
        ''')

        c.execute('''
            CREATE TABLE IF NOT EXISTS active_schedules (
                school_id INTEGER,
                date TEXT,
                schedule_id INTEGER,
                PRIMARY KEY(school_id, date)
            )
        ''')

        c.execute('''
            CREATE TABLE IF NOT EXISTS weekday_schedules (
                school_id INTEGER,
                day_of_week INTEGER,
                schedule_id INTEGER,
                PRIMARY KEY(school_id, day_of_week)
            )
        ''')

        # ---------------------------------------------------------
        # Database migrations
        # ---------------------------------------------------------

        # Add offset_seconds to schools if it doesn't already exist
        school_columns = [
            row['name']
            for row in c.execute("PRAGMA table_info(schools)").fetchall()
        ]

        if 'offset_seconds' not in school_columns:
            c.execute('''
                ALTER TABLE schools
                ADD COLUMN offset_seconds INTEGER DEFAULT 0
            ''')

        # Add end_of_school to schedules if it doesn't already exist
        schedule_columns = [
            row['name']
            for row in c.execute("PRAGMA table_info(schedules)").fetchall()
        ]

        if 'end_of_school' not in schedule_columns:
            c.execute('''
                ALTER TABLE schedules
                ADD COLUMN end_of_school TEXT DEFAULT ''
            ''')

        school_columns = [
            row['name']
            for row in c.execute("PRAGMA table_info(schools)").fetchall()
        ]

        if 'default_bg_color' not in school_columns:
            c.execute('''
                ALTER TABLE schools
                ADD COLUMN default_bg_color TEXT DEFAULT ''
            ''')

        if 'default_text_color' not in school_columns:
            c.execute('''
                ALTER TABLE schools
                ADD COLUMN default_text_color TEXT DEFAULT ''
            ''')

        if 'default_font_family' not in school_columns:
            c.execute('''
                ALTER TABLE schools
                ADD COLUMN default_font_family TEXT DEFAULT ''
            ''')

        if 'default_border_color' not in school_columns:
            c.execute('''
                ALTER TABLE schools
                ADD COLUMN default_border_color TEXT DEFAULT ''
            ''')

        conn.commit()


def get_school_theme(school_id):
    with get_connection() as conn:
        row = conn.execute(
            'SELECT default_bg_color, default_text_color, default_font_family, default_border_color FROM schools WHERE id = ?',
            (int(school_id),)
        ).fetchone()

        if not row:
            return {"bg_color": "", "text_color": "", "font_family": "", "border_color": ""}

        return {
            "bg_color": row['default_bg_color'] or "",
            "text_color": row['default_text_color'] or "",
            "font_family": row['default_font_family'] or "",
            "border_color": row['default_border_color'] or ""
        }


def update_school_theme(school_id, bg_color, text_color, font_family, border_color=''):
    with get_connection() as conn:
        conn.execute(
            '''
            UPDATE schools
            SET default_bg_color = ?, default_text_color = ?, default_font_family = ?, default_border_color = ?
            WHERE id = ?
            ''',
            (bg_color, text_color, font_family, border_color, int(school_id))
        )
        conn.commit()


def get_all_schools():
    with get_connection() as conn:
        return [
            dict(row)
            for row in conn.execute(
                'SELECT id, name FROM schools'
            ).fetchall()
        ]


def verify_admin(school_id, password):
    with get_connection() as conn:
        school = conn.execute(
            'SELECT * FROM schools WHERE id = ? AND password = ?',
            (school_id, password)
        ).fetchone()

        return school is not None


def get_school_offset(school_id):
    with get_connection() as conn:
        row = conn.execute(
            'SELECT offset_seconds FROM schools WHERE id = ?',
            (school_id,)
        ).fetchone()

        if not row:
            return 0

        return row['offset_seconds'] or 0


def update_school_offset(school_id, offset_seconds):
    with get_connection() as conn:
        conn.execute(
            '''
            UPDATE schools
            SET offset_seconds = ?
            WHERE id = ?
            ''',
            (offset_seconds, school_id)
        )

        conn.commit()


def get_todays_schedule(school_id):
    today = date.today()
    today_str = today.isoformat()
    day_of_week = today.weekday()

    with get_connection() as conn:

        # Check if there's a specific schedule set for today
        active = conn.execute(
            '''
            SELECT schedule_id
            FROM active_schedules
            WHERE school_id = ? AND date = ?
            ''',
            (school_id, today_str)
        ).fetchone()

        schedule_id = None
        if active:
            schedule_id = active['schedule_id']
        else:
            # Check weekday default schedule
            weekday_sched = conn.execute(
                '''
                SELECT schedule_id
                FROM weekday_schedules
                WHERE school_id = ? AND day_of_week = ?
                ''',
                (school_id, day_of_week)
            ).fetchone()

            if weekday_sched and weekday_sched['schedule_id']:
                schedule_id = weekday_sched['schedule_id']
            else:
                # Fallback to the first schedule
                fallback = conn.execute(
                    '''
                    SELECT id AS schedule_id
                    FROM schedules
                    WHERE school_id = ?
                    LIMIT 1
                    ''',
                    (school_id,)
                ).fetchone()

                if fallback:
                    schedule_id = fallback['schedule_id']

        if not schedule_id:
            return None

        schedule_info = conn.execute(
            '''
            SELECT name, end_of_school
            FROM schedules
            WHERE id = ?
            ''',
            (schedule_id,)
        ).fetchone()

        if not schedule_info:
            return None

        periods = conn.execute(
            '''
            SELECT name, start_time, end_time
            FROM periods
            WHERE schedule_id = ?
            ORDER BY start_time
            ''',
            (schedule_id,)
        ).fetchall()

        offset_seconds = get_school_offset(school_id)
        school_theme = get_school_theme(school_id)

        return {
            "schedule_name": schedule_info['name'],
            "end_of_school": schedule_info['end_of_school'] or "",
            "offset_seconds": offset_seconds,
            "default_bg_color": school_theme["bg_color"],
            "default_text_color": school_theme["text_color"],
            "default_font_family": school_theme["font_family"],
            "default_border_color": school_theme["border_color"],
            "periods": [dict(p) for p in periods]
        }


def get_weekday_schedules(school_id):
    with get_connection() as conn:
        rows = conn.execute(
            '''
            SELECT day_of_week, schedule_id
            FROM weekday_schedules
            WHERE school_id = ?
            ''',
            (school_id,)
        ).fetchall()
        return {row['day_of_week']: row['schedule_id'] for row in rows}


def update_weekday_schedules(school_id, schedules_map):
    with get_connection() as conn:
        for day_of_week, schedule_id in schedules_map.items():
            if schedule_id is not None and schedule_id != '':
                conn.execute(
                    '''
                    REPLACE INTO weekday_schedules
                    (school_id, day_of_week, schedule_id)
                    VALUES (?, ?, ?)
                    ''',
                    (school_id, int(day_of_week), int(schedule_id))
                )
            else:
                conn.execute(
                    '''
                    DELETE FROM weekday_schedules
                    WHERE school_id = ? AND day_of_week = ?
                    ''',
                    (school_id, int(day_of_week))
                )
        conn.commit()


def get_school_schedules(school_id):
    with get_connection() as conn:
        return [
            dict(row)
            for row in conn.execute(
                '''
                SELECT id, name, end_of_school
                FROM schedules
                WHERE school_id = ?
                ''',
                (school_id,)
            ).fetchall()
        ]


def create_schedule(school_id, name):
    with get_connection() as conn:
        c = conn.cursor()

        c.execute(
            '''
            INSERT INTO schedules (school_id, name, end_of_school)
            VALUES (?, ?, ?)
            ''',
            (school_id, name, '')
        )

        conn.commit()

        return c.lastrowid


def set_todays_schedule(school_id, schedule_id):
    today_str = date.today().isoformat()

    with get_connection() as conn:
        conn.execute(
            '''
            REPLACE INTO active_schedules
            (school_id, date, schedule_id)
            VALUES (?, ?, ?)
            ''',
            (school_id, today_str, schedule_id)
        )

        conn.commit()


def update_schedule_settings(schedule_id, end_of_school):
    with get_connection() as conn:
        conn.execute(
            '''
            UPDATE schedules
            SET end_of_school = ?
            WHERE id = ?
            ''',
            (end_of_school, schedule_id)
        )

        conn.commit()


def update_schedule_periods(schedule_id, periods_list):
    with get_connection() as conn:
        c = conn.cursor()

        # Clear old periods
        c.execute(
            'DELETE FROM periods WHERE schedule_id = ?',
            (schedule_id,)
        )

        # Insert periods
        for i in range(len(periods_list)):
            name = periods_list[i]['name']
            start_time = periods_list[i]['start_time']

            # The end time is the start time of the next period.
            # The final period gets an empty end time.
            end_time = (
                periods_list[i + 1]['start_time']
                if i + 1 < len(periods_list)
                else ""
            )

            c.execute(
                '''
                INSERT INTO periods
                (schedule_id, name, start_time, end_time)
                VALUES (?, ?, ?, ?)
                ''',
                (schedule_id, name, start_time, end_time)
            )

        conn.commit()


def get_schedule_periods(schedule_id):
    with get_connection() as conn:
        rows = conn.execute(
            '''
            SELECT name, start_time, end_time
            FROM periods
            WHERE schedule_id = ?
            ORDER BY start_time
            ''',
            (schedule_id,)
        ).fetchall()

        schedule = conn.execute(
            '''
            SELECT end_of_school
            FROM schedules
            WHERE id = ?
            ''',
            (schedule_id,)
        ).fetchone()

        return {
            "periods": [dict(r) for r in rows],
            "end_of_school": (
                schedule['end_of_school']
                if schedule and schedule['end_of_school']
                else ""
            )
        }