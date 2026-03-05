import sqlite3
from contextlib import closing
from datetime import datetime

import pandas as pd
import streamlit as st
import altair as alt

# ------------------------------------------------------------
# PAGE CONFIG + THEME
# ------------------------------------------------------------
st.set_page_config(page_title="Student Course Registration System", page_icon="🎓", layout="wide")

st.markdown(
    """
<style>
.stApp {
    background: linear-gradient(180deg, #FFFFFF 0%, #FFF3E8 100%);
    color: #0B0F18;
}
h1, h2, h3, h4 { color: #FF6B00; }

label, p, div, span, li, small {
    color: #0B0F18 !important;
    font-weight: 800 !important;
}

[data-testid="stSidebar"]{
    background: #FFF7ED;
    border-right: 1px solid rgba(255,107,0,0.25);
}

.stButton>button{
    background: #FF6B00;
    color: #FFFFFF;
    border: none;
    border-radius: 12px;
    padding: 10px 16px;
    font-weight: 900;
}
.stButton>button:hover{ background: #E85C00; }

.stTextInput input, .stNumberInput input, .stTextArea textarea {
    border-radius: 12px !important;
}

.block-container { padding-top: 1.25rem; }
</style>
""",
    unsafe_allow_html=True,
)

DB_PATH = "registration.db"

# ------------------------------------------------------------
# DATABASE UTILITIES
# ------------------------------------------------------------
def get_conn():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def init_db():
    """Create tables and seed admin/students/courses (predefined login)."""
    with closing(get_conn()) as conn:
        cur = conn.cursor()

        cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin','student'))
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS courses (
            course_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            credits INTEGER NOT NULL,
            capacity INTEGER NOT NULL CHECK(capacity >= 1)
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS enrollments (
            user_id TEXT NOT NULL,
            course_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, course_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
        )
        """)

        # Required admin account
        cur.execute("SELECT COUNT(*) FROM users WHERE user_id='admin'")
        if cur.fetchone()[0] == 0:
            cur.execute(
                "INSERT INTO users(user_id,password,role) VALUES(?,?,?)",
                ("admin", "password", "admin")
            )

        # Predefined student accounts (allowed by assignment)
        for sid, pw in [("st001", "1234"), ("st002", "abcd"), ("st003", "pass1")]:
            cur.execute("SELECT COUNT(*) FROM users WHERE user_id=?", (sid,))
            if cur.fetchone()[0] == 0:
                cur.execute(
                    "INSERT INTO users(user_id,password,role) VALUES(?,?,?)",
                    (sid, pw, "student")
                )

        # Seed courses
        seeds = [
            ("CSC101", "Introduction to Computer Science", "Basics of computing and programming concepts.", 3, 2),
            ("MAT201", "Discrete Mathematics", "Logic, sets, relations, and combinatorics.", 3, 3),
        ]
        for c in seeds:
            cur.execute("SELECT COUNT(*) FROM courses WHERE course_id=?", (c[0],))
            if cur.fetchone()[0] == 0:
                cur.execute(
                    "INSERT INTO courses(course_id,title,description,credits,capacity) VALUES(?,?,?,?,?)",
                    c
                )

        conn.commit()

def auth_user(user_id: str, password: str):
    """Return role if credentials are valid, else None."""
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT role FROM users WHERE user_id=? AND password=?", (user_id, password))
        row = cur.fetchone()
        return row[0] if row else None

def list_courses_df():
    with closing(get_conn()) as conn:
        return pd.read_sql_query("""
        SELECT c.course_id, c.title, c.description, c.credits, c.capacity,
               (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=c.course_id) AS enrolled
        FROM courses c
        ORDER BY c.course_id
        """, conn)

def course_exists(course_id: str) -> bool:
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM courses WHERE course_id=?", (course_id,))
        return cur.fetchone() is not None

def add_course(course_id, title, description, credits, capacity):
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO courses(course_id,title,description,credits,capacity) VALUES(?,?,?,?,?)",
            (course_id, title, description, credits, capacity)
        )
        conn.commit()

def remove_course(course_id):
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM courses WHERE course_id=?", (course_id,))
        conn.commit()

def update_course(course_id, title, description, credits, capacity):
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM enrollments WHERE course_id=?", (course_id,))
        enrolled = cur.fetchone()[0]
        if capacity < enrolled:
            raise ValueError(f"Capacity cannot be less than current enrollment ({enrolled}).")

        cur.execute(
            "UPDATE courses SET title=?, description=?, credits=?, capacity=? WHERE course_id=?",
            (title, description, credits, capacity, course_id)
        )
        conn.commit()

def search_courses(keyword: str):
    kw = f"%{keyword.lower()}%"
    with closing(get_conn()) as conn:
        return pd.read_sql_query("""
        SELECT c.course_id, c.title, c.description, c.credits, c.capacity,
               (SELECT COUNT(*) FROM enrollments e WHERE e.course_id=c.course_id) AS enrolled
        FROM courses c
        WHERE lower(c.course_id) LIKE ? OR lower(c.title) LIKE ?
        ORDER BY c.course_id
        """, conn, params=(kw, kw))

def list_students_in_course(course_id: str):
    with closing(get_conn()) as conn:
        return pd.read_sql_query("""
        SELECT e.user_id, e.created_at
        FROM enrollments e
        JOIN users u ON u.user_id=e.user_id
        WHERE e.course_id=? AND u.role='student'
        ORDER BY e.user_id
        """, conn, params=(course_id,))

def list_courses_for_student(student_id: str):
    with closing(get_conn()) as conn:
        return pd.read_sql_query("""
        SELECT c.course_id, c.title, c.credits, e.created_at
        FROM enrollments e
        JOIN courses c ON c.course_id=e.course_id
        WHERE e.user_id=?
        ORDER BY c.course_id
        """, conn, params=(student_id,))

def list_student_credentials():
    with closing(get_conn()) as conn:
        return pd.read_sql_query("""
        SELECT user_id, password
        FROM users
        WHERE role='student'
        ORDER BY user_id
        """, conn)

def enroll(student_id: str, course_id: str):
    with closing(get_conn()) as conn:
        cur = conn.cursor()

        cur.execute("SELECT 1 FROM users WHERE user_id=? AND role='student'", (student_id,))
        if cur.fetchone() is None:
            raise ValueError("Student not found.")

        cur.execute("SELECT capacity FROM courses WHERE course_id=?", (course_id,))
        row = cur.fetchone()
        if row is None:
            raise ValueError("Course not found.")
        capacity = row[0]

        cur.execute("SELECT COUNT(*) FROM enrollments WHERE course_id=?", (course_id,))
        enrolled_count = cur.fetchone()[0]
        if enrolled_count >= capacity:
            raise ValueError("Course is FULL.")

        cur.execute("SELECT 1 FROM enrollments WHERE user_id=? AND course_id=?", (student_id, course_id))
        if cur.fetchone() is not None:
            raise ValueError("You are already registered for this course.")

        cur.execute(
            "INSERT INTO enrollments(user_id,course_id,created_at) VALUES(?,?,?)",
            (student_id, course_id, datetime.now().isoformat(timespec="seconds"))
        )
        conn.commit()

def drop(student_id: str, course_id: str):
    with closing(get_conn()) as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM enrollments WHERE user_id=? AND course_id=?", (student_id, course_id))
        if cur.rowcount == 0:
            raise ValueError("You are not registered for this course.")
        conn.commit()

# ------------------------------------------------------------
# SESSION STATE + INIT
# ------------------------------------------------------------
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "role" not in st.session_state:
    st.session_state.role = None

init_db()

# ------------------------------------------------------------
# UI HELPERS
# ------------------------------------------------------------
def top_bar():
    c1, c2 = st.columns([0.72, 0.28])
    with c1:
        st.title("🎓 Student Course Registration System")
        st.caption("White + Orange theme • Bold Black text • SQLite • Charts • CSV Export")
    with c2:
        if st.session_state.user_id:
            st.markdown(f"**Logged in:** `{st.session_state.user_id}` ({st.session_state.role})")
            if st.button("Logout"):
                st.session_state.user_id = None
                st.session_state.role = None
                st.rerun()

def show_all_courses():
    df = list_courses_df()
    if df.empty:
        st.info("No courses available.")
        return
    df["status"] = df.apply(
        lambda r: "FULL" if r["enrolled"] >= r["capacity"] else f"Seats left: {r['capacity'] - r['enrolled']}",
        axis=1
    )
    st.subheader("All Courses (Full / Not Full)")
    st.dataframe(df[["course_id","title","credits","capacity","enrolled","status"]], use_container_width=True)

def show_chart():
    df = list_courses_df()
    if df.empty:
        return
    chart_df = df[["course_id", "enrolled", "capacity"]].copy()
    chart_df["seats_left"] = chart_df["capacity"] - chart_df["enrolled"]

    st.subheader("Enrollment Chart")
    chart = alt.Chart(chart_df).mark_bar().encode(
        x=alt.X("course_id:N", title="Course ID"),
        y=alt.Y("enrolled:Q", title="Enrolled Students"),
        tooltip=["course_id", "enrolled", "capacity", "seats_left"]
    )
    st.altair_chart(chart, use_container_width=True)

# ------------------------------------------------------------
# PAGES
# ------------------------------------------------------------
def page_login():
    top_bar()
    st.markdown("### Login")

    with st.container(border=True):
        user_id = st.text_input("User ID", placeholder="admin or st001 ...").strip()
        password = st.text_input("Password", type="password", placeholder="password").strip()

        if st.button("Login"):
            role = auth_user(user_id, password)
            if role:
                st.session_state.user_id = user_id
                st.session_state.role = role
                st.success("Login successful!")
                st.rerun()
            else:
                st.error("Invalid ID or password.")

    st.info("Admin: admin/password | Students: st001/1234, st002/abcd, st003/pass1")

def page_admin():
    top_bar()
    st.sidebar.header("Admin Menu")

    choice = st.sidebar.radio(
        "Choose",
        ["Dashboard", "Add Course", "Remove Course", "Update Course", "Search Courses", "Reports", "Export CSV"],
    )

    if choice == "Dashboard":
        show_all_courses()
        show_chart()

    elif choice == "Add Course":
        st.subheader("Add New Course")
        with st.form("add_course"):
            course_id = st.text_input("Course ID (e.g., CSC101)").strip().upper()
            title = st.text_input("Title").strip()
            description = st.text_area("Description").strip()
            credits = st.number_input("Credits", min_value=1, max_value=10, value=3, step=1)
            capacity = st.number_input("Capacity", min_value=1, value=30, step=1)
            submit = st.form_submit_button("Add Course")

        if submit:
            if not course_id or not title or not description:
                st.error("Course ID, Title and Description cannot be empty.")
            elif course_exists(course_id):
                st.error("That course ID already exists.")
            else:
                add_course(course_id, title, description, int(credits), int(capacity))
                st.success(f"Course {course_id} added.")
                st.rerun()

    elif choice == "Remove Course":
        st.subheader("Remove Course")
        df = list_courses_df()
        if df.empty:
            st.info("No courses to remove.")
        else:
            cid = st.selectbox("Select course", df["course_id"].tolist())
            if st.button("Remove Selected Course"):
                remove_course(cid)
                st.success(f"Removed {cid}.")
                st.rerun()

    elif choice == "Update Course":
        st.subheader("Update Course")
        df = list_courses_df()
        if df.empty:
            st.info("No courses to update.")
        else:
            cid = st.selectbox("Select course", df["course_id"].tolist())
            row = df[df["course_id"] == cid].iloc[0]

            with st.form("update_course"):
                title = st.text_input("Title", value=row["title"]).strip()
                description = st.text_area("Description", value=row["description"]).strip()
                credits = st.number_input("Credits", min_value=1, max_value=10, value=int(row["credits"]), step=1)
                capacity = st.number_input("Capacity", min_value=1, value=int(row["capacity"]), step=1)
                submit = st.form_submit_button("Update Course")

            if submit:
                try:
                    update_course(cid, title, description, int(credits), int(capacity))
                    st.success("Course updated.")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

    elif choice == "Search Courses":
        st.subheader("Search Courses")
        kw = st.text_input("Search by course ID or title keyword").strip()
        if kw:
            res = search_courses(kw)
            if res.empty:
                st.warning("No courses found.")
            else:
                res["status"] = res.apply(
                    lambda r: "FULL" if r["enrolled"] >= r["capacity"] else f"Seats left: {r['capacity'] - r['enrolled']}",
                    axis=1
                )
                st.dataframe(res[["course_id","title","credits","capacity","enrolled","status"]], use_container_width=True)
        else:
            st.info("Type something to search.")

    elif choice == "Reports":
        st.subheader("Reports")
        t1, t2, t3 = st.tabs(["Students in Course", "Courses for Student", "Student IDs & Passwords"])

        with t1:
            df = list_courses_df()
            if df.empty:
                st.info("No courses available.")
            else:
                cid = st.selectbox("Choose course", df["course_id"].tolist(), key="rep_course")
                st.dataframe(list_students_in_course(cid), use_container_width=True)

        with t2:
            students = list_student_credentials()["user_id"].tolist()
            if not students:
                st.info("No student accounts.")
            else:
                sid = st.selectbox("Choose student", students, key="rep_student")
                st.dataframe(list_courses_for_student(sid), use_container_width=True)

        with t3:
            st.warning("This is required by your rubric but would be insecure in real systems.")
            st.dataframe(list_student_credentials(), use_container_width=True)

    elif choice == "Export CSV":
        st.subheader("CSV Downloads")

        df_courses = list_courses_df()
        st.download_button(
            "Download All Courses (CSV)",
            data=df_courses.to_csv(index=False).encode("utf-8"),
            file_name="all_courses.csv",
            mime="text/csv",
        )

        st.markdown("### Download Students in a Course (CSV)")
        if df_courses.empty:
            st.info("No courses available.")
        else:
            cid = st.selectbox("Choose course to export", df_courses["course_id"].tolist(), key="export_course")
            df_students = list_students_in_course(cid)
            st.download_button(
                f"Download Students for {cid} (CSV)",
                data=df_students.to_csv(index=False).encode("utf-8"),
                file_name=f"students_in_{cid}.csv",
                mime="text/csv",
            )

def page_student():
    top_bar()
    uid = st.session_state.user_id

    st.sidebar.header("Student Menu")
    choice = st.sidebar.radio("Choose", ["Dashboard", "Register", "Drop", "My Courses", "Export CSV"])

    if choice == "Dashboard":
        show_all_courses()
        show_chart()
        my = list_courses_for_student(uid)
        st.metric("My Registered Courses", int(len(my)))

    elif choice == "Register":
        st.subheader("Register for a Course")
        df = list_courses_df()
        if df.empty:
            st.info("No courses available.")
            return

        my_ids = set(list_courses_for_student(uid)["course_id"].tolist())
        df["is_full"] = df["enrolled"] >= df["capacity"]
        available = df[(~df["is_full"]) & (~df["course_id"].isin(my_ids))]

        if available.empty:
            st.warning("No available courses (either FULL or you already registered).")
            return

        cid = st.selectbox("Choose course", available["course_id"].tolist())
        info = available[available["course_id"] == cid].iloc[0]
        with st.container(border=True):
            st.markdown(f"**{info['course_id']} — {info['title']}**")
            st.write(info["description"])
            st.write(f"Credits: **{info['credits']}** | Capacity: **{info['capacity']}** | Enrolled: **{info['enrolled']}**")

        if st.button("Register Now"):
            try:
                enroll(uid, cid)
                st.success(f"Registered for {cid}.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    elif choice == "Drop":
        st.subheader("Drop a Course")
        my = list_courses_for_student(uid)
        if my.empty:
            st.info("You are not registered for any course.")
            return

        cid = st.selectbox("Choose course to drop", my["course_id"].tolist())
        if st.button("Drop Now"):
            try:
                drop(uid, cid)
                st.success(f"Dropped {cid}.")
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    elif choice == "My Courses":
        st.subheader("My Registered Courses")
        st.dataframe(list_courses_for_student(uid), use_container_width=True)

    elif choice == "Export CSV":
        st.subheader("Download My Courses (CSV)")
        my = list_courses_for_student(uid)
        st.download_button(
            "Download My Courses (CSV)",
            data=my.to_csv(index=False).encode("utf-8"),
            file_name=f"{uid}_my_courses.csv",
            mime="text/csv",
        )

# ------------------------------------------------------------
# ROUTER
# ------------------------------------------------------------
if st.session_state.user_id is None:
    page_login()
else:
    if st.session_state.role == "admin":
        page_admin()
    else:
        page_student()