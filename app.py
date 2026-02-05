import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, desc
from datetime import datetime as _dt


app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///data.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key')

db = SQLAlchemy(app)


def timeago(dt): # this makes it so its like 3 seconds ago, 5 minutes ago, 2 days ago, ect
    if not dt:
        return ''
    # ensure naive datetimes are compared in UTC
    now = _dt.utcnow()
    if hasattr(dt, 'tzinfo') and dt.tzinfo is not None:
        try:
            now = _dt.now(dt.tzinfo)
        except Exception:
            now = _dt.utcnow()

    diff = now - dt
    seconds = diff.total_seconds()
    if seconds >= 0:
        if seconds < 60:
            return 'just now'
        if seconds < 3600:
            m = int(seconds / 60)
            return f"{m} minute{'s' if m != 1 else ''} ago"
        if seconds < 86400:
            h = int(seconds / 3600)
            return f"{h} hour{'s' if h != 1 else ''} ago"
        d = int(seconds / 86400)
        return f"{d} day{'s' if d != 1 else ''} ago"
    else:
        seconds = abs(seconds)
        if seconds < 60:
            return 'in a few seconds'
        if seconds < 3600:
            m = int(seconds / 60)
            return f"in {m} minute{'s' if m != 1 else ''}"
        if seconds < 86400:
            h = int(seconds / 3600)
            return f"in {h} hour{'s' if h != 1 else ''}"
        d = int(seconds / 86400)
        return f"in {d} day{'s' if d != 1 else ''}"


# register timeago filter/ dw about it
app.template_filter('timeago')(timeago)


# -----------------
# Helper functions
# -----------------


def find_or_create_person(name: str):
    """Return existing Person by case-insensitive name, or create one.

    Simple: searches for the name, and makes a new record if there isn't one.
    """
    if not name:
        return None
    p = Person.query.filter(Person.name.ilike(name)).first()
    if p:
        return p
    p = Person(name=name)
    db.session.add(p)
    db.session.commit()
    return p


def compute_leaderboard(limit=10):
    """Return top people by points (highest score first).

    Returns a list of Person sorted by points descending.
    """
    return Person.query.filter(Person.points > 0).order_by(Person.points.desc()).limit(limit).all()


def get_pending_and_recent():
    """Return pending tasks and recent done tasks and people list.

    Keeps the index route compact.
    """
    recent_done = Task.query.filter_by(done=True).order_by(Task.updated_at.desc()).limit(20).all()
    pending = Task.query.filter_by(done=False).order_by(Task.due.asc().nullsfirst()).all()
    people = Person.query.order_by(Person.name).all()
    return pending, recent_done, people


def create_task_from_form(form):
    """Create a Task from a submitted form (same fields as before).
    
    Can assign to existing person_id OR create new person with new_person_name.
    """
    title = form.get('title', '').strip()
    description = form.get('description', '').strip()
    due_raw = form.get('due', '').strip()
    person_id = form.get('person_id')
    new_person_name = form.get('new_person_name', '').strip()
    
    if not title:
        return None, 'Title required'
    due = None
    if due_raw:
        try:
            due = datetime.fromisoformat(due_raw)
        except Exception:
            due = None

    t = Task(title=title, description=description, due=due)
    
    # assign to existing person
    if person_id:
        try:
            t.person_id = int(person_id)
        except Exception:
            t.person_id = None
    # or create new person and assign
    elif new_person_name:
        person = find_or_create_person(new_person_name)
        if person:
            t.person_id = person.id
    
    db.session.add(t)
    db.session.commit()
    return t, None


def add_comment_to_task(task, author, text):
    """Attach a comment to a Task (keeps route code short)."""
    c = Comment(author=author if author else None, text=text, created_at=datetime.utcnow(), task=task)
    db.session.add(c)
    db.session.commit()
    return c


def claim_task_for_name(task, name: str):
    """Claim a task on behalf of `name` and record the Claim.

    If the person does not exist, it will be created.
    """
    person = find_or_create_person(name)
    claim = Claim(person_id=person.id, task_id=task.id)
    task.person_id = person.id
    db.session.add(claim)
    db.session.commit()
    return claim, person


def compute_points_for_task(task, person):
    """Return the integer points that would be (or were) awarded for this task.

    Uses the same rules as `award_points_for_task` but does not commit or modify state.
    """
    if not person:
        return 0
    points = 1
    claim = Claim.query.filter_by(task_id=task.id, person_id=person.id).first()
    if claim:
        points += 4
    if task.due:
        days_overdue = (_dt.utcnow() - task.due).days
        if days_overdue > 0:
            points -= days_overdue
    return points


def award_points_for_task(task):
    """Calculate and award points when a task is marked done.

    Stores awarded points and the person who received them on the task
    (if the DB has the columns) so they can be reversed on undo.
    """
    if not task.person:
        return  # no person assigned, no points

    person = task.person
    points = compute_points_for_task(task, person)

    # add to person
    person.points = (person.points or 0) + points

    # store awarded points on the task if the model has those attributes
    try:
        task.awarded_points = points
        task.awarded_to = person.id
    except Exception:
        # if the ORM mapping doesn't include these columns, ignore
        pass

    db.session.commit()



class Person(db.Model): # dont worry about this database stuff is so hard
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    tasks = db.relationship('Task', backref='person', lazy=True)
    points = db.Column(db.Integer, default=0) # keep track of team member scores

    def __repr__(self):
        return f"<Person {self.name}>"


class Task(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    due = db.Column(db.DateTime)
    done = db.Column(db.Boolean, default=False)
    comment = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    person_id = db.Column(db.Integer, db.ForeignKey('person.id'))
    comments = db.relationship('Comment', backref='task', lazy=True, cascade='all, delete-orphan')

    # store awarded points so undos can reverse them
    awarded_points = db.Column(db.Integer, default=0)
    awarded_to = db.Column(db.Integer)

    def mark_done(self, comment=None):
        self.done = True
        self.comment = comment
        self.updated_at = datetime.utcnow()



class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    author = db.Column(db.String(120))
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))

    def __repr__(self):
        return f"<Comment {self.id} by {self.author}>"



class Claim(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    person_id = db.Column(db.Integer, db.ForeignKey('person.id'))
    task_id = db.Column(db.Integer, db.ForeignKey('task.id'))
    claimed_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<Claim {self.id} person={self.person_id} task={self.task_id}>"


@app.route('/')
def index():
    # optional search query to highlight a person
    highlight = request.args.get('q', '').strip()
    pending, recent_done, people = get_pending_and_recent()
    leaderboard = compute_leaderboard()
    return render_template('index.html', recent_done=recent_done, pending=pending, people=people, highlight_name=highlight, leaderboard=leaderboard)


@app.route('/find', methods=['GET', 'POST'])
def find():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        if not name:
            flash('Enter a name', 'warning')
            return redirect(url_for('find'))
        person = Person.query.filter(Person.name.ilike(name)).first()
        if not person:
            flash(f'No person named "{name}" found. You can create them below.', 'info')
            return render_template('person.html', person=None, name=name)
        return render_template('person.html', person=person, name=person.name)
    return render_template('find.html')


@app.route('/person/create', methods=['POST'])
def create_person():
    name = request.form.get('name', '').strip()
    if not name:
        flash('Name required', 'warning')
        return redirect(url_for('find'))
    existing = Person.query.filter(Person.name.ilike(name)).first()
    if existing:
        flash('Person already exists', 'info')
        return redirect(url_for('find'))
    p = Person(name=name)
    db.session.add(p)
    db.session.commit()
    flash('Person created', 'success')
    return redirect(url_for('find'))



@app.route('/task/create', methods=['GET', 'POST'])
def create_task():
    if request.method == 'POST':
        t, err = create_task_from_form(request.form)
        if err:
            flash(err, 'warning')
            return redirect(url_for('create_task'))
        flash('Task created', 'success')
        return redirect(url_for('index'))

    people = Person.query.order_by(Person.name).all()
    return render_template('create_task.html', people=people)


@app.route('/task/<int:task_id>/done', methods=['POST'])
def task_done(task_id):
    task = Task.query.get_or_404(task_id)
    task.mark_done()
    db.session.commit()
    award_points_for_task(task)
    flash('Task marked done', 'success')
    return redirect(request.referrer or url_for('index'))


@app.route('/task/<int:task_id>/undo', methods=['POST'])
def task_undo(task_id):
    task = Task.query.get_or_404(task_id)

    # reverse awarded points if this task awarded any
    if task.done:
        # prefer stored awarded values (safer); fallback to recomputing
        awarded = getattr(task, 'awarded_points', 0) or 0
        awarded_to = getattr(task, 'awarded_to', None)
        if awarded and awarded_to:
            person = Person.query.get(awarded_to)
            if person:
                person.points = (person.points or 0) - int(awarded)
        else:
            # fallback: compute based on current assignment
            if task.person:
                pts = compute_points_for_task(task, task.person)
                task.person.points = (task.person.points or 0) - int(pts)

    task.done = False
    task.comment = None
    task.updated_at = datetime.utcnow()

    # clear stored award fields if present
    try:
        task.awarded_points = 0
        task.awarded_to = None
    except Exception:
        pass

    db.session.commit()
    flash('Task marked undone', 'info')
    return redirect(request.referrer or url_for('index'))



@app.route('/task/<int:task_id>/comment', methods=['POST'])
def add_comment(task_id):
    author = request.form.get('author', '').strip()
    text = request.form.get('comment', '').strip()
    if not text:
        flash('Comment cannot be empty', 'warning')
        return redirect(request.referrer or url_for('index'))
    task = Task.query.get_or_404(task_id)
    add_comment_to_task(task, author, text)
    flash('Comment added', 'success')
    return redirect(request.referrer or url_for('index'))



@app.route('/task/<int:task_id>/claim', methods=['POST'])
def claim_task(task_id):
    name = request.form.get('name', '').strip()
    if not name:
        flash('Name required to claim', 'warning')
        return redirect(request.referrer or url_for('index'))
    task = Task.query.get_or_404(task_id)
    claim, person = claim_task_for_name(task, name)
    flash(f'Task claimed by {person.name}', 'success')
    return redirect(request.referrer or url_for('index'))


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0')
