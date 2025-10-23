# app.py - Updated with Modern Frontend Integration
from flask import Flask, render_template, render_template_string, request, redirect, jsonify, session, url_for, send_from_directory, abort, flash
import json, os, datetime, threading
from werkzeug.utils import secure_filename

# Keep this import if you have admin_dashboard.py; otherwise it's safely handled later
try:
    from admin_dashboard import admin_bp
except Exception:
    admin_bp = None

app = Flask(__name__)
app.secret_key = "babaji_babaji_manne_heer_maargyi"

# Files & storage
BASE_DIR = os.path.dirname(__file__)
DATA_FILE = os.path.join(BASE_DIR, "data.json")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXT = {"pdf", "doc", "docx", "txt"}

# In-memory containers (will be loaded from disk)
students = []
internships = []
blogs = []

# --- Persistence helpers ---------------------------------------------------
def load_data():
    global students, internships, blogs
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            students = d.get("students", [])
            internships = d.get("internships", [])
            blogs = d.get("blogs", [])

            # ✅ AUTO-FIX: convert string skills to list
            for s in students:
                if isinstance(s.get("skills"), str):
                    s["skills"] = [x.strip() for x in s["skills"].split(",") if x.strip()]
            for it in internships:
                if isinstance(it.get("skills"), str):
                    it["skills"] = [x.strip() for x in it["skills"].split(",") if x.strip()]

        except Exception as e:
            print("Failed to load data.json:", e)
            students, internships, blogs = [], [], []
    else:
        students, internships, blogs = [], [], []


def save_data():
    tmp = DATA_FILE + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"students": students, "internships": internships, "blogs": blogs}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, DATA_FILE)
    except Exception as e:
        print("Failed to save data.json:", e)

_save_lock = threading.Lock()
def schedule_save():
    with _save_lock:
        save_data()

# --- Helpers --------------------------------------------------------------
def student_by_id(sid):
    try:
        sid = int(sid)
    except:
        return None
    for s in students:
        try:
            if int(s.get("id")) == sid:
                return s
        except:
            continue
    return None

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT

def all_known_skills():
    skills = set()
    for s in students:
        for sk in s.get("skills", []):
            skills.add(sk)
    for it in internships:
        for sk in it.get("skills", []):
            skills.add(sk)
    return sorted(skills)

def now_iso():
    return datetime.datetime.utcnow().isoformat()

def send_notification_to_student(sid, msg):
    st = student_by_id(sid)
    if not st:
        return False
    n = {"id": f"n{int(datetime.datetime.utcnow().timestamp()*1000)}", "msg": msg, "time": now_iso(), "read": False}
    st.setdefault("notifications", []).append(n)
    st["notifications_unread"] = st.get("notifications_unread", 0) + 1
    schedule_save()
    return True

def broadcast_notification(msg):
    for s in students:
        n = {"id": f"n{int(datetime.datetime.utcnow().timestamp()*1000)}", "msg": msg, "time": now_iso(), "read": False}
        s.setdefault("notifications", []).append(n)
        s["notifications_unread"] = s.get("notifications_unread", 0) + 1
    schedule_save()

# --- Template filter for convenience
@app.template_filter('intersect')
def intersect_filter(a, b):
    return list(set(a) & set(b))

# --- Context Processor for Modern Frontend
@app.context_processor
def inject_globals():
    """Inject global variables for all templates"""
    current_sid = session.get("current_student_id")
    current_student = student_by_id(current_sid) if current_sid else None
    
    unread_count = 0
    if current_student:
        unread_count = current_student.get("notifications_unread", 0)
    
    return {
        'current_user': current_student,
        'unread_notifications_count': unread_count
    }

# --- Routes ---------------------------------------------------------------
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    safe = os.path.basename(filename)
    path = os.path.join(UPLOAD_FOLDER, safe)
    if not os.path.exists(path):
        abort(404)
    return send_from_directory(UPLOAD_FOLDER, safe, as_attachment=True)

@app.route("/")
def home():
    current_sid = session.get("current_student_id")
    current_student = student_by_id(current_sid) if current_sid else None
    prefilter = request.args.get("skill", "")

    template = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Internship Hub</title>
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
  <style>
    body { margin: 0; background:#FFFBF5; }
    .sidebar { min-height:100vh; background: linear-gradient(180deg, #7743DB, #C3ACD0); color: #ffffff; padding: 1rem; top:0;left:0;font-weight:500}
    .sidebar a { color: #cbd5e1; text-decoration: none; display:block; padding:8px 6px; border-radius:6px; }
    .sidebar a:hover { background: rgba(255,255,255,0.03); color: #fff; }
    .card-job { transition: transform .06s ease, box-shadow .12s ease;background:#F7EFE5;border-color:#F7EFE5; box-shadow:0 4px 10px rgba(0, 0, 0, 0.2)}
    .card-job:hover { transform: translateY(-4px); box-shadow: 0 6px 24px rgba(16,24,40,.08); }
    .skill-badge { font-size: .78rem; margin-right:6px; margin-bottom:6px; }
    .main-content {margin-left: 250px;padding: 20px;position: relative;overflow-x: hidden;width: calc(100% - 250px);box-sizing: border-box;}
    .btn-primary {background-color: #FFFF5C; border-color:#FFFCB8;color:#000000;font-weight:500}
    .notif-bubble { background:#ff4757; color:#fff; font-size:.8rem; padding:2px 6px; border-radius:999px; }
    .search-suggestions { position: absolute; z-index: 2000; width: 100%; background: #fff; border: 1px solid #ddd; max-height:200px; overflow:auto; color:black;}
    .search-suggestions div { padding:6px 8px; cursor:pointer; }
    .search-suggestions div:hover { background:#f1f1f1; }
    .notif-list { max-height: 50vh; overflow:auto; }
    .section-header {background: linear-gradient(90deg, #7743DB, #C3ACD0);padding: 16px 24px;border-radius: 8px;margin-bottom: 20px;box-shadow: 0 4px 10px rgba(0, 0, 0, 0.5);display: flex;justify-content: space-between;align-items: center;width: 100%;box-sizing: border-box;}
    .section-header h1 {font-weight: 600;color: #ffffff;}
  </style>
</head>
<body>

<!-- Notification Centre Modal -->
<div class="modal fade" id="notifModal" tabindex="-1" aria-hidden="true">
  <div class="modal-dialog modal-dialog-scrollable">
    <div class="modal-content">
      <div class="modal-header">
        <h5 class="modal-title">Notifications</h5>
        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
      </div>
      <div class="modal-body">
        <div id="notifContent" class="notif-list">
          <div class="text-center text-muted">Loading…</div>
        </div>
      </div>
      <div class="modal-footer">
        <button id="markAllBtn" class="btn btn-sm btn-outline-primary">Mark all as read</button>
        <button class="btn btn-sm btn-link" data-bs-dismiss="modal">Close</button>
      </div>
    </div>
  </div>
</div>

<!-- Startup modal -->
<div class="modal fade" id="startupModal" tabindex="-1" aria-hidden="true">
  <div class="modal-dialog modal-dialog-centered">
    <div class="modal-content">
      <div class="modal-header">
        <h5 class="modal-title">Welcome to Internship Hub</h5>
        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
      </div>
      <div class="modal-body">
        <p>Register now to apply for internships. You can also cancel and just browse the site.</p>
      </div>
      <div class="modal-footer">
        <a href="/student/register" class="btn btn-primary">Register as Student</a>
        <a href="/admin" class="btn btn-outline-secondary">Admin Dashboard</a>
        <button class="btn btn-link" data-bs-dismiss="modal">Cancel</button>
      </div>
    </div>
  </div>
</div>

<div class="container-fluid">
<div class="row g-0">

  <!-- Sidebar -->
  <div class="col-md-3 col-lg-2 sidebar position-fixed start-0 top-0 h-100 overflow-y-auto">
    <h3 class="mb-3">Internship Hub</h3>

    <div class="mb-3">
      <strong>Student</strong>
      <div class="mt-2">
        {% if current_student %}
          <div class="mb-2">
            Logged in as <br><b>{{ current_student['name'] }}</b>
            <div class="mt-2">
              <a href="#" id="logoutStudent" class="btn btn-sm btn-warning">Logout</a>
            </div>
            <div class="mt-2">
              <a href="#" id="openNotif" class="btn btn-sm btn-light">Notifications
              <span id="notifBubbleHolder">
              {% set unread = current_student.get('notifications_unread', 0) %}
              {% if unread and unread > 0 %}
                <span id="notifBubble" class="notif-bubble">{{ unread }}</span>
              {% else %}
                <span id="notifBubble" class="d-none notif-bubble">0</span>
              {% endif %}
              </span>
              </a>
            </div>
            <div class="mt-2">
              <a href="/profile" class="btn btn-sm btn-light">Profile</a>
            </div>
            <div class="mt-2 small text-muted">Education: {{ current_student.get('education','—') }}</div>
          </div>
        {% else %}
          <div>
            <label class="form-label text-muted">Quick login</label>
            <form id="quickLoginForm">
              <select id="quickLoginSelect" class="form-select form-select-sm mb-2" required>
                <option value=""> — select student — </option>
                {% for s in students %}
                  <option value="{{ s['id'] }}">{{ s['id'] }} — {{ s['name'] }}</option>
                {% endfor %}
              </select>
              <button class="btn btn-sm btn-primary w-100" type="submit">Login</button>
            </form>
            <div class="mt-2">
              <a class="btn btn-sm btn-outline-light w-100" href="/student/register">+ Register Student</a>
            </div>
          </div>
        {% endif %}
      </div>
    </div>

    <hr style="border-color: rgba(255,255,255,0.06)">

    <div class="mb-2">
      <a href="/">Home</a>
      <a href="/internships">Internships</a>
      <a href="/students">Students</a>
      <a href="/companies">Companies</a>
      <a href="/learn">Learn Skills</a>
      <a href="/blog">Blog</a>
      <a href="/ai_dashboard">AI Matching Dashboard</a>
      <a href="/recommendations">Recommendations</a>
      <a href="/leaderboard">Leaderboard</a>
    </div>

    <div class="mt-4">
      <small class="text-muted">Tip: Use quick login to apply as a student. Apply buttons update instantly.</small>
    </div>

    <hr style="border-color: rgba(255,255,255,0.06)">
    <div class="mt-3">
      <label class="form-label text-light">Search internships by skill</label>
      <div style="position:relative;">
        <input id="skillSearch" class="form-control form-control-sm" placeholder="Type a skill (autocomplete)..." autocomplete="off" value="{{ prefilter|e }}">
        <div id="searchSug" class="search-suggestions d-none"></div>
      </div>
      <div class="mt-2">
        <button id="searchBtn" class="btn btn-sm btn-light w-100">Filter</button>
        <button id="clearFilter" class="btn btn-sm btn-outline-light w-100 mt-1">Clear</button>
      </div>
    </div>

  </div>

  <!-- Main content -->
  <div class="main-content">
    <div class="section-header">
      <h1>Available Internships</h1>
      <div>
        <a class="btn btn-light btn-sm" href="/admin">Admin Dashboard</a>
      </div>
    </div>

    {% if internships %}
      <div class="row" id="internshipList">
        {% for it in internships %}
          <div class="col-md-6 col-lg-4 mb-4 internship-card" data-skills="{{ (it['skills']|join(',')).lower() }}">
            <div class="card card-job h-100">
              <div class="card-body d-flex flex-column">
                <div class="d-flex justify-content-between">
                  <div>
                    <h5 class="card-title mb-1">{{ it['title'] }}</h5>
                    <div class="text-muted small">{{ it['company'] }}</div>
                  </div>
                  <div class="text-end">
                    <div class="small text-muted">Openings</div>
                    <div><strong>{{ it['openings'] }}</strong></div>
                  </div>
                </div>

                <p class="mt-3 mb-1"><strong>Skills:</strong></p>
                <div class="mb-3">
                  {% for sk in it['skills'] %}
                    <span class="badge bg-light text-dark skill-badge">{{ sk }}</span>
                  {% endfor %}
                </div>

                <div class="mt-auto">
                  {% set applied_ids = it.get('app_ids', []) %}
                  {% set is_applied = current_student and (current_student['id'] in applied_ids) %}
                  <div class="d-grid gap-2">
                    <button class="btn {% if is_applied %}btn-success{% else %}btn-primary{% endif %} apply-btn"
                            data-iid="{{ loop.index0 }}" id="apply-btn-{{ loop.index0 }}">
                      {% if is_applied %}Applied{% else %}Apply{% endif %}
                    </button>
                    <a href="/allocate/{{ loop.index0 }}" class="btn btn-outline-dark">Allocation Results</a>
                  </div>

                  <div class="mt-3 small text-muted">
                    Applicants: {{ it.get('apps')|length }}
                  </div>
                </div>
              </div>
            </div>
          </div>
        {% endfor %}
      </div>
    {% else %}
      <div class="alert alert-info">No internships available. Create one from the sidebar or "Add Internship".</div>
    {% endif %}
  </div>

</div>
</div>

<script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js"></script>
<script>
  function jsonFetch(url, opts) {
    opts = opts || {};
    opts.headers = Object.assign({"Content-Type": "application/json"}, opts.headers || {});
    return fetch(url, opts).then(r => {
      if (!r.ok) throw new Error("Network error");
      return r.json();
    });
  }

  document.addEventListener("DOMContentLoaded", function() {
    if (!sessionStorage.getItem("seenStartupModal")) {
      var modalEl = document.getElementById('startupModal');
      var modal = new bootstrap.Modal(modalEl);
      modal.show();
      sessionStorage.setItem("seenStartupModal", "1");
    }

    var qform = document.getElementById('quickLoginForm');
    if (qform) {
      qform.addEventListener('submit', function(e) {
        e.preventDefault();
        var sel = document.getElementById('quickLoginSelect');
        if (!sel.value) return alert('Select a student to login.');
        fetch('/login_student', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({sid: sel.value})
        }).then(r => r.json()).then(j => {
          if (j.ok) location.reload();
        }).catch(err => alert('Login failed'));
      });
    }

    var outBtn = document.getElementById('logoutStudent');
    if (outBtn) {
      outBtn.addEventListener('click', function(e) {
        e.preventDefault();
        fetch('/logout_student', {method:'POST'}).then(r=>r.json()).then(j=>{ if(j.ok) location.reload(); });
      });
    }

    document.querySelectorAll('.apply-btn').forEach(function(btn) {
      btn.addEventListener('click', function() {
        var iid = btn.dataset.iid;
        fetch('/apply_ajax', {
          method: 'POST',
          headers: {'Content-Type':'application/json'},
          body: JSON.stringify({iid: iid})
        }).then(r => r.json()).then(j => {
          if (j.status === 'not_logged_in') {
            if (confirm('You are not logged in as a student. Register now?')) {
              window.location.href = '/student/register';
            }
            return;
          }
          if (j.status === 'ok') {
            btn.classList.remove('btn-primary');
            btn.classList.add('btn-success');
            btn.innerText = 'Applied';
            setTimeout(() => location.reload(), 500);
          } else if (j.status === 'already') {
            btn.classList.remove('btn-primary');
            btn.classList.add('btn-success');
            btn.innerText = 'Applied';
          } else {
            alert('Failed to apply: ' + (j.message || 'unknown'));
          }
        }).catch(err => {
          alert('Apply failed');
        });
      });
    });

    var skillInput = document.getElementById('skillSearch');
    var sugBox = document.getElementById('searchSug');
    var searchBtn = document.getElementById('searchBtn');
    var clearBtn = document.getElementById('clearFilter');

    function showSuggestions(list) {
      if (!list || list.length === 0) { sugBox.classList.add('d-none'); return; }
      sugBox.innerHTML = '';
      list.forEach(function(it) {
        var div = document.createElement('div');
        div.innerText = it;
        div.addEventListener('click', function(){ skillInput.value = it; sugBox.classList.add('d-none'); });
        sugBox.appendChild(div);
      });
      sugBox.classList.remove('d-none');
    }

    skillInput && skillInput.addEventListener('input', function(e) {
      var q = skillInput.value.trim();
      if (q.length === 0) { sugBox.classList.add('d-none'); return; }
      fetch('/skill_suggest?q='+encodeURIComponent(q)).then(r=>r.json()).then(j=>{
        showSuggestions(j.suggestions || []);
      }).catch(()=>{ sugBox.classList.add('d-none'); });
    });

    document.addEventListener('click', function(ev){
      if (!document.getElementById('skillSearch').contains(ev.target) && !sugBox.contains(ev.target)) {
        sugBox.classList.add('d-none');
      }
    });

    function applyFilter(skill) {
      var cards = document.querySelectorAll('.internship-card');
      if (!skill) { cards.forEach(c=>c.style.display='block'); return; }
      var q = skill.toLowerCase();
      cards.forEach(function(c){
        var sks = c.dataset.skills || "";
        if (sks.indexOf(q) !== -1) c.style.display='block'; else c.style.display='none';
      });
    }

    searchBtn.addEventListener('click', function(){ applyFilter(skillInput.value.trim()); });
    clearBtn.addEventListener('click', function(){ skillInput.value=''; applyFilter(''); });

    var prefilter = "{{ prefilter|e }}";
    if (prefilter) {
      skillInput.value = prefilter;
      applyFilter(prefilter);
    }

    // Notifications behaviour
    var notifModalEl = document.getElementById('notifModal');
    var notifModal = notifModalEl ? new bootstrap.Modal(notifModalEl) : null;
    var openNotifBtn = document.getElementById('openNotif');
    var notifContent = document.getElementById('notifContent');
    var markAllBtn = document.getElementById('markAllBtn');
    var notifBubble = document.getElementById('notifBubble');

    function updateUnreadBubble() {
      fetch('/api/notifications/unread_count').then(r=>r.json()).then(j=>{
        var c = j.unread || 0;
        if (notifBubble) {
          if (c > 0) { notifBubble.classList.remove('d-none'); notifBubble.innerText = c; }
          else { notifBubble.classList.add('d-none'); notifBubble.innerText = 0; }
        }
      }).catch(()=>{});
    }

    function loadNotifications() {
      notifContent.innerHTML = '<div class="text-center text-muted">Loading…</div>';
      fetch('/api/notifications/list').then(r=>r.json()).then(j=>{
        var arr = j.notifications || [];
        if (!arr.length) {
          notifContent.innerHTML = '<div class="text-center text-muted">No notifications.</div>';
          return;
        }
        notifContent.innerHTML = '';
        arr.forEach(function(n){
          var card = document.createElement('div');
          card.className = 'card mb-2 ' + (n.read ? '' : 'border-primary');
          card.innerHTML = '<div class="card-body d-flex justify-content-between align-items-start"><div><div>'+n.msg+'</div><div class="text-muted small mt-1">'+n.time.split('T')[0]+'</div></div><div style="min-width:120px;text-align:right"><button class="btn btn-sm btn-outline-secondary mark-read" data-id="'+n.id+'">'+(n.read ? 'Mark unread' : 'Mark read')+'</button><div class="mt-1"><button class="btn btn-sm btn-link text-danger del-notif" data-id="'+n.id+'">Delete</button></div></div></div>';
          notifContent.appendChild(card);
        });
        document.querySelectorAll('.mark-read').forEach(function(b){
          b.addEventListener('click', function(){
            var id = this.dataset.id;
            fetch('/api/notifications/toggle_read', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id:id})})
              .then(r=>r.json()).then(()=>{ loadNotifications(); updateUnreadBubble(); });
          });
        });
        document.querySelectorAll('.del-notif').forEach(function(b){
          b.addEventListener('click', function(){
            if (!confirm('Delete this notification?')) return;
            var id = this.dataset.id;
            fetch('/api/notifications/delete', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id:id})})
              .then(r=>r.json()).then(()=>{ loadNotifications(); updateUnreadBubble(); });
          });
        });
      }).catch(()=>{ notifContent.innerHTML = '<div class="text-center text-danger">Failed to load.</div>'; });
    }

    if (openNotifBtn) {
      openNotifBtn.addEventListener('click', function(e){
        e.preventDefault();
        if (!notifModal) return;
        loadNotifications();
        notifModal.show();
      });
    }

    if (markAllBtn) {
      markAllBtn.addEventListener('click', function(){
        fetch('/api/notifications/mark_all', {method:'POST'}).then(r=>r.json()).then(()=>{ loadNotifications(); updateUnreadBubble(); });
      });
    }

    updateUnreadBubble();
    setInterval(updateUnreadBubble, 10000);

  });
</script>

</body>
</html>
"""
    return render_template_string(template, internships=internships, students=students, current_student=current_student, prefilter=prefilter)


# ----------------------------
# Modern Frontend Routes
# ----------------------------
@app.route("/internships")
def internship_listings():
    """Modern internship listings page"""
    return render_template('internship_listings.html', internships=internships)

@app.route("/notifications")  
def notifications_page():
    """Modern notifications page"""
    current_sid = session.get("current_student_id")
    if not current_sid:
        flash('Please login to view notifications', 'warning')
        return redirect(url_for('home'))
    
    current_student = student_by_id(current_sid)
    if not current_student:
        return redirect(url_for('home'))
    
    return render_template('notifications.html', student=current_student)

@app.route("/profile")
def user_profile():
    """Modern user profile page"""
    current_sid = session.get("current_student_id")
    if not current_sid:
        flash('Please login to view your profile', 'warning')
        return redirect(url_for('home'))
    
    current_student = student_by_id(current_sid)
    if not current_student:
        return redirect(url_for('home'))
    
    # Calculate stats
    applications_count = sum(1 for it in internships if current_student['id'] in it.get('app_ids', []))
    selected_count = sum(1 for it in internships if current_student['id'] in it.get('selected_ids', []))
    profile_views = 247  # Mock data
    
    return render_template('user_profile.html',
                         student=current_student,
                         applications_count=applications_count,
                         selected_count=selected_count,
                         profile_views=profile_views)

@app.route("/profile/edit", methods=["POST"])
def profile_edit():
    """Handle profile updates"""
    current_sid = session.get("current_student_id")
    if not current_sid:
        return jsonify({"ok": False}), 401
    
    student = student_by_id(current_sid)
    if not student:
        return jsonify({"ok": False}), 404
    
    # Update fields
    if 'firstName' in request.form and 'lastName' in request.form:
        student['name'] = f"{request.form['firstName']} {request.form['lastName']}"
    if 'education' in request.form:
        student['education'] = request.form['education'].strip()
    if 'email' in request.form:
        student['email'] = request.form['email'].strip()
    
    schedule_save()
    flash('Profile updated successfully!', 'success')
    return redirect(url_for('user_profile'))


# ----------------------------
# Register / Company Routes
# ----------------------------
@app.route("/student/register", methods=["GET", "POST"])
def student_register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        education = request.form.get("education", "").strip()
        skills = request.form.get("skills", "").strip()
        skills = [s.strip() for s in skills.split(",") if s.strip()]
        sid = (max([int(s.get("id", 0)) for s in students]) + 1) if students else 1

        resume_filename = None
        if 'resume' in request.files:
            f = request.files['resume']
            if f and f.filename:
                if allowed_file(f.filename):
                    fname = f"{sid}_" + secure_filename(f.filename)
                    save_path = os.path.join(UPLOAD_FOLDER, fname)
                    f.save(save_path)
                    resume_filename = fname

        student_obj = {
            "id": sid,
            "name": name,
            "education": education,
            "skills": skills,
            "resume": resume_filename,
            "notifications": [],
            "notifications_unread": 0
        }
        students.append(student_obj)
        schedule_save()
        session['current_student_id'] = sid
        flash('Registration successful! Welcome to the portal.', 'success')
        return redirect("/")
    return render_template_string("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Register Student</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet"></head>
<body class="bg-light"><div class="container py-4"><div class="row"><div class="col-md-8 offset-md-2"><div class="card shadow-sm"><div class="card-body">
<h4 class="card-title">Register Student</h4>
<form method="post" enctype="multipart/form-data">
<div class="mb-3"><label class="form-label">Name</label><input name="name" class="form-control" required></div>
<div class="mb-3"><label class="form-label">Education</label><input name="education" class="form-control" required></div>
<div class="mb-3"><label class="form-label">Skills (comma-separated)</label><input name="skills" class="form-control" placeholder="e.g. Python, Flask, SQL" required></div>
<div class="mb-3"><label class="form-label">Upload resume (optional)</label><input type="file" name="resume" class="form-control"><small class="text-muted">Allowed: pdf, doc, docx, txt</small></div>
<button class="btn btn-primary">Save & Login</button> <a href="/" class="btn btn-link">Cancel</a>
</form></div></div><p class="text-muted mt-2 small">After registering you'll be automatically logged in as the student.</p></div></div></div></body></html>""")


@app.route("/company/register", methods=["GET", "POST"])
def company_register():
    if request.method == "POST":
        cname = request.form.get("name", "").strip()
        title = request.form.get("title", "").strip()
        skills_raw = request.form.get("skills", "").strip()
        skills = [s.strip() for s in skills_raw.split(",") if s.strip()]
        openings_raw = request.form.get("openings", "1")
        try:
            openings = int(openings_raw)
            if openings < 1:
                openings = 1
        except:
            openings = 1

        internships.insert(0, {"company": cname, "title": title, "skills": skills, "openings": openings, "apps": [], "app_ids": [], "selected_ids": [], "created_at": datetime.datetime.utcnow().isoformat()})
        schedule_save()
        flash('Internship posted successfully!', 'success')
        return redirect("/")
    return render_template_string("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Register Company</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet"></head>
<body class="bg-light"><div class="container py-4"><div class="row"><div class="col-md-8 offset-md-2"><div class="card shadow-sm"><div class="card-body">
<h4 class="card-title">Register Company & Internship</h4>
<form method="post">
<div class="mb-3"><label class="form-label">Company Name</label><input name="name" class="form-control" required></div>
<div class="mb-3"><label class="form-label">Internship Title</label><input name="title" class="form-control" required></div>
<div class="mb-3"><label class="form-label">Required Skills (comma-separated)</label><input name="skills" class="form-control" placeholder="e.g. Python, ML, Docker" required></div>
<div class="mb-3"><label class="form-label">Openings</label><input type="number" name="openings" class="form-control" value="1" required></div>
<button class="btn btn-primary">Save Internship</button> <a href="/" class="btn btn-link">Cancel</a>
</form></div></div><p class="text-muted mt-2 small">Internships will appear on the homepage for students to apply.</p></div></div></div></body></html>""")

# ----------------------------
# Apply endpoints
# ----------------------------
@app.route("/apply", methods=["POST"])
def apply_form():
    try:
        sid = int(request.form.get("sid", ""))
        iid = int(request.form.get("iid", ""))
    except:
        return redirect("/")
    s = student_by_id(sid)
    if s and 0 <= iid < len(internships):
        it = internships[iid]
        it.setdefault("app_ids", [])
        if s["id"] not in it["app_ids"]:
            it.setdefault("apps", []).append(s)
            it["app_ids"].append(s["id"])
            schedule_save()
    return redirect("/")


@app.route("/apply_ajax", methods=["POST"])
def apply_ajax():
    data = request.get_json() or {}
    try:
        iid = int(data.get("iid"))
    except:
        return jsonify({"status":"error", "message":"invalid internship id"}), 400

    if 'current_student_id' not in session:
        return jsonify({"status":"not_logged_in"}), 200

    s = student_by_id(session.get('current_student_id'))
    if not s:
        return jsonify({"status":"not_logged_in"}), 200

    if iid < 0 or iid >= len(internships):
        return jsonify({"status":"error", "message":"internship not found"}), 404

    it = internships[iid]
    it.setdefault('app_ids', [])
    if s["id"] in it['app_ids']:
        return jsonify({"status":"already", "message":"already applied"}), 200

    it.setdefault('apps', []).append(s)
    it['app_ids'].append(s["id"])
    schedule_save()
    return jsonify({"status":"ok", "message":"applied"}), 200

# ----------------------------
# Login endpoints
# ----------------------------
@app.route("/login_student", methods=["POST"])
def login_student():
    data = request.get_json() or {}
    try:
        sid = int(data.get("sid"))
    except:
        return jsonify({"ok": False}), 400
    if student_by_id(sid):
        session['current_student_id'] = sid
        return jsonify({"ok": True})
    return jsonify({"ok": False}), 404

@app.route("/logout_student", methods=["POST"])
def logout_student():
    session.pop('current_student_id', None)
    return jsonify({"ok": True})

# ----------------------------
# Allocation + persist selected_ids
# ----------------------------
@app.route("/allocate/<int:iid>", methods=["GET", "POST"])
def allocate(iid):
    if iid < 0 or iid >= len(internships):
        return "Internship not found", 404

    it = internships[iid]
    req_skills = set(it.get("skills", []))
    scored = sorted(it.get("apps", []), key=lambda s: len(req_skills & set(s.get("skills", []))), reverse=True)
    selected = scored[:it.get("openings", 1)]
    rejected = scored[it.get("openings", 1):]

    # persist selection to internship so leaderboard can use it
    it['selected_ids'] = [int(s['id']) for s in selected]
    # ensure selected_ids unique
    it['selected_ids'] = list(dict.fromkeys(it.get('selected_ids', [])))

    # send notifications to selected & rejected
    for s in selected:
        st = student_by_id(s["id"])
        if st is not None:
            msg = f"Congratulations — you were ACCEPTED for '{it['title']}' at {it['company']}."
            send_notification_to_student(st["id"], msg)
    for s in rejected:
        st = student_by_id(s["id"])
        if st is not None:
            msg = f"Update — you were NOT selected for '{it['title']}' at {it['company']}."
            send_notification_to_student(st["id"], msg)

    schedule_save()

    if request.method == "POST":
        feedback_data = request.form.get("feedback", "").strip()
        student_name = request.form.get("student_name")
        if feedback_data and student_name:
            it.setdefault("feedbacks", []).append({"student": student_name, "feedback": feedback_data})
        return redirect(url_for("allocate", iid=iid))

    total_selected = len(selected)
    total_rejected = len(rejected)
    total_applied = len(it.get('apps', []))
    total_not_applied = max(total_applied - total_selected - total_rejected, 0)

    return render_template_string("""
<!doctype html><html lang="en"><head>
<meta charset="utf-8">
<title>Learn Skills</title>
<link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
</head>
<body class="bg-light p-4">
  <div class="container">
    <h3 class="mb-3">Learn New Skills</h3>
    <a href="/" class="btn btn-link mb-3">← Back to Home</a>
    <div class="row">
      {% for r in resources %}
        <div class="col-md-6 mb-3">
          <div class="card h-100 shadow-sm">
            <div class="card-body d-flex flex-column">
              <h5>{{ r.name }}</h5>
              <p class="flex-grow-1">{{ r.desc }}</p>
              <a href="{{ r.link }}" target="_blank" class="btn btn-sm btn-primary mt-auto">Visit Resource</a>
            </div>
          </div>
        </div>
      {% endfor %}
    </div>
  </div>
</body></html>
""", resources=resources)

# ----------------------------
# Register admin blueprint if available
# ----------------------------
if admin_bp:
    try:
        app.register_blueprint(admin_bp)
    except Exception as ex:
        print("Failed to register admin_bp:", ex)

# ----------------------------
# Startup
# ----------------------------
if __name__ == "__main__":
    load_data()
    # seed sample data if empty
    if not students:
        students.append({"id": 1, "name": "Alice", "education": "B.Tech - CS", "skills": ["Python", "Flask"], "resume": None, "notifications": [], "notifications_unread": 0})
        students.append({"id": 2, "name": "Bob", "education": "B.Sc - IT", "skills": ["Java", "SQL"], "resume": None, "notifications": [], "notifications_unread": 0})
    if not internships:
        internships.append({"company": "DataWorks", "title": "Data Analyst Intern", "skills": ["SQL", "Pandas"], "openings": 2, "apps": [], "app_ids": [], "selected_ids": [], "created_at": now_iso()})
        internships.insert(0, {"company": "Acme Corp", "title": "Backend Intern", "skills": ["Python", "Flask"], "openings": 1, "apps": [], "app_ids": [], "selected_ids": [], "created_at": now_iso()})
    if not blogs:
        blogs.append({"title":"Welcome","body":"This is the platform blog. Share internship tips and news here.","author":"Admin","time":now_iso()})
    save_data()
    app.run(debug=True) 